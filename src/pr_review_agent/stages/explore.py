"""Stage 4, map and explore: the agent loop (FR-5, design section 5).

The one place where the model decides what to do next. Each step is one structured answer
naming a read-only tool; code runs the tool on the snapshot and shows the result in the
next step. The loop ends when the model answers `done`, after the step limit, or when
exploring has used its share of the time limit; the summary says which.

The model's context is small (16k tokens by default), so each step shows the full result
of the last step only. Earlier steps appear as one line each, plus the notes the model
wrote as it went: its own memory of what mattered.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from pydantic import BaseModel, ConfigDict, Field

from pr_review_agent.comments import hidden_by_file
from pr_review_agent.diff_text import CHARS_PER_TOKEN
from pr_review_agent.domain import (
    STEP_REPEATED,
    ChatModel,
    Deadline,
    Excerpt,
    ExploredContext,
    ExploreStop,
    FileStatus,
    NonEmptyStr,
    PullRequest,
    ReviewScope,
    ToolAction,
    ToolCall,
    Understanding,
    step_ran,
)
from pr_review_agent.project_map import build_project_map
from pr_review_agent.prompts import clip, data_block, load
from pr_review_agent.selection import EXPLORED_TOKENS
from pr_review_agent.stages import (
    ModelCall,
    ask,
    changed_files_list,
    most_important_diff,
    understanding_block,
)
from pr_review_agent.tools import ReadOnlyTools, ToolRefused, ToolResult, normalize_path

TIME_SHARE = 0.35  # exploring may use this share of the time limit; finding needs the rest
MAP_CHARS = 8000
DIFF_CHARS = 15000
RESULT_CHARS = 10000
NOTE_CHARS = 400
EXCERPT_LINES = 60  # how much of each opened file the finding passes see
MAX_REPEATS = 2  # exploring stops at the second step the model had already taken
REPEATED = ToolResult(
    output=(
        "You already took exactly this step, and its result was shown then. "
        "Choose a different step, or answer done."
    ),
    summary=STEP_REPEATED,
)


class ExploreStep(BaseModel):
    """One answer of the loop: the next tool to use, why, and what was learned so far.

    Every field is required in the schema, even those a tool doesn't use ("" or 1 then):
    small models leave optional fields out, and the reason and notes are what make the
    exploration useful and explainable.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    action: ToolAction
    path: str
    text: str
    start_line: int = Field(ge=1)
    reason: NonEmptyStr
    notes: str


@dataclass(frozen=True)
class _Step:
    answer: ExploreStep
    result: ToolResult

    @property
    def target(self) -> str:
        return _target(self.answer)


def explore(
    pull_request: PullRequest,
    scope: ReviewScope,
    understanding: Understanding,
    model: ChatModel,
    deadline: Deadline,
    root: Path,
    *,
    max_steps: int,
) -> tuple[ExploredContext, tuple[ModelCall, ...]]:
    hidden = hidden_by_file(understanding.left_out_lines)
    tools = ReadOnlyTools(root, hidden)
    project_map = build_project_map(root, hidden)
    prompt = load("explore")
    explore_until = deadline.elapsed() + deadline.seconds * TIME_SHARE
    steps: list[_Step] = []
    calls: list[ModelCall] = []
    notes: list[str] = []
    seen: set[tuple[ToolAction, str, int]] = set()
    repeats = 0
    stopped_by = ExploreStop.STEP_LIMIT
    for number in range(1, max_steps + 1):
        if deadline.elapsed() >= explore_until:
            stopped_by = ExploreStop.TIME_LIMIT
            break
        deadline.check("the next explore step")
        context = _Context(pull_request, scope, understanding, project_map, steps, notes)
        answer, call = ask(model, prompt, context.message(number, max_steps), ExploreStep, deadline)
        calls.append(call)
        if answer.notes.strip():
            notes.append(clip(answer.notes.strip(), NOTE_CHARS))
        if answer.action is ToolAction.DONE:
            steps.append(_Step(answer, ToolResult(output="", summary="done")))
            stopped_by = ExploreStop.DONE
            break
        key = _step_key(answer)
        if key in seen:
            # Small models can get stuck asking for the same step again and again. The
            # step isn't run twice; the model is told so, and a second repeat ends exploring.
            repeats += 1
            steps.append(_Step(answer, REPEATED))
            if repeats == MAX_REPEATS:
                stopped_by = ExploreStop.REPEATING
                break
            continue
        seen.add(key)
        steps.append(_Step(answer, tools.run(answer.action, _target(answer), answer.start_line)))
    explored = ExploredContext(
        project_map=project_map,
        tool_calls=tuple(
            ToolCall(
                action=step.answer.action,
                target=step.target,
                reason=step.answer.reason,
                result=step.result.summary,
            )
            for step in steps
        ),
        excerpts=_excerpts(
            steps,
            changed={file.path for file in pull_request.files},
            conventional=conventional_files(pull_request, tools),
        ),
        notes=tuple(notes),
        stopped_by=stopped_by,
    )
    return explored, tuple(calls)


def _target(answer: ExploreStep) -> str:
    return answer.text if answer.action is ToolAction.SEARCH else answer.path


def _step_key(answer: ExploreStep) -> tuple[ToolAction, str, int]:
    """What makes two steps the same: the tool, its target and, for files, the start line."""
    if answer.action is ToolAction.SEARCH:
        return answer.action, answer.text.strip(), 1
    start = answer.start_line if answer.action is ToolAction.OPEN_FILE else 1
    return answer.action, normalize_path(answer.path), start


@dataclass(frozen=True)
class _Context:
    """Everything one step shows the model."""

    pull_request: PullRequest
    scope: ReviewScope
    understanding: Understanding
    project_map: str
    steps: list[_Step]
    notes: list[str]

    def message(self, number: int, max_steps: int) -> str:
        # What the pull request tells the reviewer to do is left out of what's shown (NFR-5):
        # of the goal and summary here, and of the code, by place, in the diff and in the
        # files the tools read (`screen.hide_comments()`, `ReadOnlyTools`).
        parts = [
            "## What the pull request is for (written in an earlier step)",
            understanding_block(self.understanding),
            "## Changed files",
            changed_files_list(self.pull_request, self.scope),
        ]
        diff = most_important_diff(self.scope)
        if diff:
            parts += [
                "## Diff of the most important files",
                data_block("DIFF", clip(diff, DIFF_CHARS)),
            ]
        parts += ["## Project map", data_block("PROJECT MAP", clip(self.project_map, MAP_CHARS))]
        if self.steps:
            done = "\n".join(
                f"{index}. {step.answer.action} {step.target!r}: {step.result.summary}"
                for index, step in enumerate(self.steps, start=1)
            )
            parts += ["## Steps so far", done]
        if self.notes:
            parts += ["## Your notes so far", "\n".join(f"- {note}" for note in self.notes)]
        if self.steps:
            last = self.steps[-1]
            parts += [
                f"## Result of the last step ({last.answer.action} {last.target!r})",
                data_block("RESULT", clip(last.result.output, RESULT_CHARS)),
            ]
        parts.append(f"This is step {number} of at most {max_steps}. Choose the next step.")
        return "\n\n".join(parts)


def _excerpts(
    steps: list[_Step],
    changed: set[str],
    conventional: tuple[tuple[str, str], ...] = (),
) -> tuple[Excerpt, ...]:
    """The start of each unchanged file opened, newest first while they fit the budget, then
    the files found by convention (`conventional_files()`) in what's left of it.

    Files the pull request changes are left out: the diff already shows them, with line
    numbers and what changed. Shown again as related code, which the finding passes call
    unchanged, they made the model read the new lines as old ones and miss the problems
    in them (#60).
    """
    budget = EXPLORED_TOKENS * CHARS_PER_TOKEN
    kept: list[Excerpt] = []
    used = 0
    for step in reversed(steps):
        opened = step.answer.action is ToolAction.OPEN_FILE
        # Only real file contents count: not a refusal, and not the "already taken" note.
        if not opened or not step_ran(step.result.summary):
            continue
        path = normalize_path(step.answer.path)
        if path in changed:
            continue
        text = "\n".join(step.result.output.splitlines()[:EXCERPT_LINES])
        if used + len(text) > budget:
            break
        kept.append(Excerpt(path=path, start_line=step.answer.start_line, text=text))
        used += len(text)
    kept.reverse()
    shown = {excerpt.path for excerpt in kept}
    for path, output in conventional:
        text = "\n".join(output.splitlines()[:EXCERPT_LINES])
        if path in shown or path in changed or used + len(text) > budget:
            continue
        kept.append(Excerpt(path=path, start_line=1, text=text))
        shown.add(path)
        used += len(text)
    return tuple(kept)


# Where a project keeps the test of `dir/stem.ext`, in the usual layouts.
TEST_FOLDERS = ("{dir}", "{dir}/tests", "{dir}/__tests__", "tests", "test", "tests/{dir}")
TEST_NAMES = ("test_{stem}{ext}", "{stem}_test{ext}", "{stem}.test{ext}", "{stem}.spec{ext}")
MAX_NEIGHBOURS = 3  # small files beside the changed ones, at most this many
NEIGHBOUR_LINES = 40  # a neighbour this short is likely a helper module


def conventional_files(
    pull_request: PullRequest, tools: ReadOnlyTools
) -> tuple[tuple[str, str], ...]:
    """Files a change is judged against, found by convention rather than by the model, each
    as `open_file` shows it: the test file of each changed source file, then up to
    `MAX_NEIGHBOURS` short files beside the changed ones (#126).

    Exploring looks for callers, so it never opened `test_cart.py` (whether the new
    function is tested like the others) or `money.py` (the helper the change should have
    used), and pass C can only compare the change with code it sees.
    """
    changed = {file.path for file in pull_request.files}
    found: dict[str, str] = {}
    sources = [
        PurePosixPath(file.path)
        for file in pull_request.files
        if file.status is not FileStatus.REMOVED and not _is_test(PurePosixPath(file.path))
    ]
    for path in sources:
        for candidate in _test_candidates(path):
            if candidate in changed:
                break  # the pull request changes its test: the diff shows it
            text = _opened(tools, candidate)
            if text is not None:
                found.setdefault(candidate, text)
                break
    neighbours = 0
    for folder in dict.fromkeys(str(path.parent) for path in sources):
        for name in _file_names(tools, "" if folder == "." else folder):
            if neighbours == MAX_NEIGHBOURS:
                return tuple(found.items())
            candidate = name if folder == "." else f"{folder}/{name}"
            if candidate in changed or candidate in found or _is_test(PurePosixPath(name)):
                continue
            if PurePosixPath(name).suffix not in {path.suffix for path in sources}:
                continue
            text = _opened(tools, candidate)
            if text is not None and len(text.splitlines()) <= NEIGHBOUR_LINES:
                found[candidate] = text
                neighbours += 1
    return tuple(found.items())


def _test_candidates(path: PurePosixPath) -> list[str]:
    folder = "" if str(path.parent) == "." else str(path.parent)
    candidates = []
    for place in TEST_FOLDERS:
        where = place.format(dir=folder).strip("/").replace("//", "/")
        for name in TEST_NAMES:
            file = name.format(stem=path.stem, ext=path.suffix)
            candidates.append(f"{where}/{file}" if where else file)
    return list(dict.fromkeys(candidates))


def _is_test(path: PurePosixPath) -> bool:
    name = path.name
    in_tests = any(part in {"tests", "test", "__tests__"} for part in path.parts[:-1])
    return (
        in_tests
        or name.startswith("test_")
        or path.stem.endswith("_test")
        or ".test." in name
        or ".spec." in name
    )


def _opened(tools: ReadOnlyTools, path: str) -> str | None:
    """The file as `open_file` shows it, or None when it can't be opened or is empty."""
    try:
        opened = tools.open_file(path)
    except ToolRefused:
        return None
    return None if opened.summary == "empty file" else opened.output


def _file_names(tools: ReadOnlyTools, folder: str) -> list[str]:
    """The names of the files in `folder`, as `list_dir` shows them: not folders or links."""
    try:
        listing = tools.list_dir(folder).output
    except ToolRefused:
        return []
    return [
        line
        for line in listing.splitlines()
        if not line.endswith("/") and "(link" not in line and not line.startswith("... and")
    ]
