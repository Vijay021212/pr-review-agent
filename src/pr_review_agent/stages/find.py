"""Stage 5, find problems: focused passes over the diff (FR-6 to FR-9, design section 2).

Each pass looks for one kind of problem with its own prompt, and runs once per batch from
file selection, so every model call stays within the context window (design section 6).
Pass A (correctness and regressions, levels 1-3) comes first, then pass B (security and
performance, levels 4-5) and pass C (design fit and code quality, #24), each with its own
prompt and answer type on the same machinery.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict
from pydantic.json_schema import SkipJsonSchema

from pr_review_agent.anchoring import defines
from pr_review_agent.diff_text import render_file
from pr_review_agent.domain import (
    Category,
    ChangedFile,
    ChatModel,
    Deadline,
    DroppedFinding,
    ExploredContext,
    Finding,
    LineKind,
    NonEmptyStr,
    PullRequest,
    ReviewScope,
    Severity,
    Understanding,
)
from pr_review_agent.prompts import appears_in, data_block, load
from pr_review_agent.rules import NO_RULES, ProjectRules, with_rules
from pr_review_agent.stages import ModelCall, ask, review_context


class FindingsAnswer(BaseModel):
    """What a finding pass answers: a list of findings, possibly empty."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    findings: tuple[Finding, ...]


class BugFinding(Finding):
    """A finding from a bug-finding pass.

    The trigger, current and expected behaviour are required by the schema itself here, not
    only by the check afterwards, so the model fills them in on the first answer instead of
    needing a retry (FR-9).
    """

    trigger: NonEmptyStr
    current_behaviour: NonEmptyStr
    expected_behaviour: NonEmptyStr
    # Required too, an empty list saying there are none: optional, it was left out of 63 of
    # v0.3.0's 66 findings, the ones about a change that breaks its callers included (#111).
    affected_places: tuple[NonEmptyStr, ...]


class BugFindingsAnswer(FindingsAnswer):
    findings: tuple[BugFinding, ...]


class Job(StrEnum):
    """The jobs pass C compares (FR-7, FR-8): a job the change does that the code around it
    also does, never what a function is for.

    With a free choice of what to compare, the model compared whole functions with
    different purposes ("the existing code counts the orders, the new code picks the first
    one") in 11 of the 14 findings it kept on the tuning cases (#24), so it picks one of
    these first, and the code decides the category from it.
    """

    REPORTING = "reporting what happened"
    FORMATTING = "formatting a value for people to read"
    CHECKING_INPUT = "checking input"
    HANDLING_ERRORS = "handling an error"
    READING_SETTINGS = "reading a setting"
    REGISTERING = "adding a part to the list of its kind"
    TESTING = "testing a function"
    COMMENTING = "explaining code in a comment"
    REPEATING = "repeating existing lines"


# The jobs whose problems are code quality (FR-8); the others are design fit (FR-7).
QUALITY_JOBS = frozenset({Job.TESTING, Job.COMMENTING, Job.REPEATING})


def _job_and_quotes_first(schema: dict[str, Any]) -> None:
    """Ask for the job and the two quoted lines before anything else, so the model picks
    what it compares first and then writes its finding about it (the reason before the
    decision, as in the double-check, #92)."""
    properties = schema["properties"]
    first = ("job", "existing_code", "new_code")
    schema["properties"] = {
        **{name: properties[name] for name in first},
        **{name: value for name, value in properties.items() if name not in first},
    }


class DesignFinding(Finding):
    """A finding from pass C: design fit or code quality (FR-7, FR-8).

    It names the job it compares (`Job`) and quotes two lines (FR-7, #24): `existing_code`,
    an unchanged line that shows how the project already does that job, and `new_code`,
    the added line that does it another way or repeats it. All three are required by the
    schema, so the model gives them on its first answer, and both lines must be found in
    the code it saw (`_grounded()`), so a finding with nothing in the code to match is
    dropped: without one, it's only taste. The first version asked for a free-text
    `follows`, and the model filled it with "the project should have a utility module",
    "None" or a function unrelated to the problem; 15 of its 17 findings on the tuning
    cases were false alarms (#24).
    """

    model_config = ConfigDict(json_schema_extra=_job_and_quotes_first)

    job: Job
    existing_code: NonEmptyStr
    new_code: NonEmptyStr
    # Only problems that make the code clearly harder to maintain: a Low one would be
    # dropped as style noise anyway (FR-10), with the catch it may have been (#24).
    severity: Literal[Severity.MEDIUM, Severity.HIGH]
    # Decided by the code from the job (`_grounded()`), so the model isn't asked for it.
    category: SkipJsonSchema[Literal[Category.DESIGN_FIT, Category.CODE_QUALITY]] = (
        Category.DESIGN_FIT
    )


class DesignFindingsAnswer(FindingsAnswer):
    findings: tuple[DesignFinding, ...]


@dataclass(frozen=True)
class FindPass:
    """One finding pass: its prompt file, what it looks for, and the shape of its answer."""

    prompt: str
    focus: str
    answer_type: type[FindingsAnswer]


PASS_A = FindPass(
    prompt="find_a",
    focus="correctness and regressions (levels 1-3)",
    answer_type=BugFindingsAnswer,
)
PASS_B = FindPass(
    prompt="find_b",
    focus="security and performance (levels 4-5)",
    answer_type=BugFindingsAnswer,
)
PASS_C = FindPass(
    prompt="find_c",
    focus="design fit and code quality",
    answer_type=DesignFindingsAnswer,
)
PASSES = (PASS_A, PASS_B, PASS_C)
"""The passes the pipeline runs, in order (design section 2)."""


@dataclass(frozen=True)
class FindOutput:
    findings: tuple[Finding, ...]
    dropped: tuple[DroppedFinding, ...]
    calls: tuple[ModelCall, ...]


def find_problems(
    finding_pass: FindPass,
    pull_request: PullRequest,
    scope: ReviewScope,
    understanding: Understanding,
    explored: ExploredContext,
    model: ChatModel,
    deadline: Deadline,
    rules: ProjectRules = NO_RULES,
) -> FindOutput:
    """Run one pass over every batch, one batch after another, with the project's own
    review rules added to its instructions (FR-17)."""
    prompt = with_rules(load(finding_pass.prompt), rules)
    findings: list[Finding] = []
    dropped: list[DroppedFinding] = []
    calls: list[ModelCall] = []
    for batch in scope.batches:
        deadline.check(f"the {finding_pass.focus} pass")
        message = build_message(pull_request, understanding, explored, batch)
        answer, call = ask(model, prompt, message, finding_pass.answer_type, deadline)
        calls.append(call)
        paths = {file.path for file in batch}
        for found in answer.findings:
            finding = _as_finding(found)
            checked: Finding | str = finding
            if finding.file not in paths:
                checked = f"{finding.file} isn't one of the files reviewed in this call"
            elif isinstance(found, DesignFinding):
                checked = _grounded(found, finding, batch, explored)
            if isinstance(checked, str):
                dropped.append(DroppedFinding(finding=finding, reason=checked))
            else:
                findings.append(checked)
    return FindOutput(tuple(findings), tuple(dropped), tuple(calls))


def build_message(
    pull_request: PullRequest,
    understanding: Understanding,
    explored: ExploredContext,
    batch: tuple[ChangedFile, ...],
) -> str:
    # The context the double-check gets too, then the changes, in which the comments that
    # tell the reviewer what to do are already hidden (NFR-5, `screen.hide_comments()`).
    parts = review_context(pull_request, understanding, explored)
    diff = "\n\n".join(render_file(file) for file in batch)
    parts += ["## The changes to review", data_block("DIFF", diff)]
    return "\n\n".join(parts)


def _as_finding(found: Finding) -> Finding:
    """A plain `Finding`, with the path written the way GitHub writes it (no leading "./").

    Fields only an answer has, such as pass C's quotes, are left out."""
    values = found.model_dump(include=set(Finding.model_fields))
    values["file"] = values["file"].removeprefix("./").lstrip("/")
    return Finding.model_validate(values)


# --- Pass C's quotes ----------------------------------------------------------------------

MIN_QUOTE_CHARS = 8  # a shorter quote ("return x") could be found in a line by chance
# A line number and a diff marker the model may copy along with the code: "    12 + x = 1"
# from the diff, "     7  x = 1" from the related code.
_LINE_PREFIX = re.compile(r"^\s*(?:\d+\s+)?(?:[+-]\s+)?")
# A line of related code, as `tools.open_file` numbers it.
_NUMBERED_LINE = re.compile(r"^\s*(\d+)  (.*)$")


@dataclass(frozen=True)
class _SeenLine:
    path: str
    number: int
    text: str


def _grounded(
    found: DesignFinding,
    finding: Finding,
    batch: tuple[ChangedFile, ...],
    explored: ExploredContext,
) -> Finding | str:
    """The pass C finding on the added line it quotes, naming the unchanged line it quotes
    as the one to match, with its category; or why it's dropped.

    The quotes are matched word for word, whatever the spaces (`prompts.appears_in()`), so
    the model can't name code that isn't there. The added line must be in the finding's own
    file, and the one nearest the line the model gave wins; the unchanged line can be any
    line of the diff the change doesn't add or remove, or of the related code exploring
    opened. Its place and text, as they are in the code, become `follows`.

    Then the two lines decide what the finding is:
    - the same, and so are the lines after or before them: copied code (code quality,
      FR-8), whatever job the model named;
    - the same, alone: the change does the job the project's way, so there's no problem;
    - different, for "repeating existing lines": nothing is repeated, so it's dropped;
    - different, and both what a function returns: each function's own work, which the
      prompt says is never a job to compare. "The existing code counts the customers, the
      new code lists them by city" was each of the 3 false alarms pass C kept on the
      tuning cases (#24). Only formatting is often done in a return line, so it's kept;
    - different, and both the first line of a function or class: what each one is, not a
      job it does ("customer_count() counts the customers, customers_in() lists them",
      #104's run). Only testing is shown by a definition, a test's next to the new
      function's, so it's kept;
    - different, for any other job: two ways of doing one job, of the job's category.
    """
    added = [line for line in _diff_lines(batch, LineKind.ADDED) if line.path == finding.file]
    new = _found(found.new_code, added, finding.line)
    if new is None:
        return f"the new code it quotes isn't an added line of {finding.file}"
    unchanged = [*_diff_lines(batch, LineKind.CONTEXT), *_related_lines(explored)]
    existing = _found(found.existing_code, unchanged, new.number, prefer=finding.file)
    if existing is None:
        return "the existing code it should match isn't in the code the reviewer saw"
    if _same(existing.text, new.text):
        if not _copied(existing, new, unchanged, added):
            return "the new line does the job the same way as the existing line it quotes"
        category = Category.CODE_QUALITY
    elif found.job is Job.REPEATING:
        return "the new line it quotes doesn't repeat the existing line it quotes"
    elif found.job is not Job.FORMATTING and all(map(_returns, (existing.text, new.text))):
        return "both lines it quotes are what their functions return, not a job they share"
    elif found.job is not Job.TESTING and all(map(defines, (existing.text, new.text))):
        return "both lines it quotes start a function or class, not a job they share"
    else:
        category = Category.CODE_QUALITY if found.job in QUALITY_JOBS else Category.DESIGN_FIT
    return finding.model_copy(
        update={
            "line": new.number,
            "category": category,
            "follows": f"{existing.path}:{existing.number}: {existing.text.strip()}",
        }
    )


_RETURN = re.compile(r"^\s*return\b")


def _returns(line: str) -> bool:
    """Whether the line is a return statement, as in most languages."""
    return _RETURN.match(line) is not None


def _same(a: str, b: str) -> bool:
    """Whether two lines hold the same code, whatever the spaces; a blank line never is."""
    return bool(a.split()) and a.split() == b.split()


def _copied(
    existing: _SeenLine, new: _SeenLine, unchanged: list[_SeenLine], added: list[_SeenLine]
) -> bool:
    """Whether the line before or after the new line is the same as the one before or after
    the existing line too: two lines in a row copied. One line alone, such as a logging call
    or a check every function makes, is the project's way, not copied code."""
    old_lines = {(line.path, line.number): line.text for line in unchanged}
    new_lines = {line.number: line.text for line in added}
    return any(
        _same(
            old_lines.get((existing.path, existing.number + step), ""),
            new_lines.get(new.number + step, ""),
        )
        for step in (-1, 1)
    )


def _found(
    quote: str, lines: list[_SeenLine], near: int, prefer: str | None = None
) -> _SeenLine | None:
    """The line that holds the quote's longest line: in the preferred file first, then the
    one nearest `near`. None when the quote is too short to tell lines apart."""
    code = max((_LINE_PREFIX.sub("", line) for line in quote.splitlines()), key=len, default="")
    if len("".join(code.split())) < MIN_QUOTE_CHARS:
        return None
    matches = [line for line in lines if appears_in(code, line.text)]
    if not matches:
        return None
    return min(matches, key=lambda line: (line.path != prefer, abs(line.number - near)))


def _diff_lines(batch: tuple[ChangedFile, ...], kind: LineKind) -> list[_SeenLine]:
    return [
        _SeenLine(file.path, line.new_number, line.text)
        for file in batch
        for line in file.lines
        if line.kind is kind and line.new_number is not None
    ]


def _related_lines(explored: ExploredContext) -> list[_SeenLine]:
    lines = []
    for excerpt in explored.excerpts:
        for row in excerpt.text.splitlines():
            numbered = _NUMBERED_LINE.match(row)
            if numbered:
                lines.append(_SeenLine(excerpt.path, int(numbered[1]), numbered[2]))
    return lines
