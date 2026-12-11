"""Stage 6, double-check: re-check every finding before it's posted (FR-10, FR-21).

    anchor on a changed line -> drop findings that describe no failure
        -> re-check with the model -> remove duplicates -> drop style noise
        -> replace severity reasons that only repeat the definitions

The model gets the same context the finding passes had (what the pull request is for, its
title and description, the notes from exploring, the related code; #84), then each finding
with the code around its line at the reviewed commit, the change near it, and the code at
the other places the finding says it affects, a few findings per call but never two on the
same problem. It gives a reason, then decides keep or drop from it (#92); it may make a
finding it keeps more serious or confirm it, never weaker. Every dropped finding keeps its
reason for the summary. The other four steps are plain code (`anchoring.py`); the two
before the model cost nothing, so they save model calls.
"""

from __future__ import annotations

import builtins
import re
from collections.abc import Collection, Mapping
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from pr_review_agent.anchoring import (
    anchor_all,
    drop_style_noise,
    meaning_words,
    remove_duplicates,
    same_problem,
    says_no_failure,
)
from pr_review_agent.comments import hidden_by_file, hide
from pr_review_agent.diff_text import render_file
from pr_review_agent.domain import (
    ChangedFile,
    ChatModel,
    CheckedFindings,
    Deadline,
    DroppedFinding,
    ExploredContext,
    Finding,
    FindingStatus,
    NonEmptyStr,
    PullRequest,
    Severity,
    Side,
    Understanding,
)
from pr_review_agent.prompts import data_block, load, severity_definitions
from pr_review_agent.rules import NO_RULES, ProjectRules, with_rules
from pr_review_agent.stages import ModelCall, ask, review_context
from pr_review_agent.tools import NO_MATCHES, ReadOnlyTools, ToolRefused, normalize_path

FINDINGS_PER_CALL = 4
CODE_LINES_AROUND = 15  # lines of the reviewed code shown before and after a finding's line
DIFF_LINES_AROUND = 12  # lines of the diff shown around it
PLACES_PER_FINDING = 2  # other places a finding names whose code is shown
PLACE_LINES_AROUND = 6  # lines shown before and after each of them
SERIOUS = (Severity.CRITICAL, Severity.HIGH)
NOTE_START = " (The double-check "  # how its notes on a severity reason begin
OWN_WORDS = 4  # a reason that repeats a definition needs this many words of its own besides
REPEATED_SHARE = 0.8  # of a reason's sentence: this much in the finding's own words repeats it
SENTENCE_WORDS = 5  # a sentence this short can't be told to repeat the finding
NO_REASON = "No reason of its own was given (the model repeated the severity definitions)."


class Decision(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    number: int = Field(ge=1)
    # The reason comes before the decision: the model writes the fields in this order, and
    # when `keep` came first it decided before reasoning, then wrote reasons that agreed
    # with the findings it had just rejected (#92).
    reason: NonEmptyStr
    keep: bool
    severity: Severity
    status: FindingStatus


class VerifyAnswer(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    decisions: tuple[Decision, ...]


class FailsAnswer(BaseModel):
    """Whether the code fails, for a finding whose two fields say the same (#93). The
    reason comes first, as in the decisions (#92)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    reason: NonEmptyStr
    fails: bool


def verify(
    findings: tuple[Finding, ...],
    dropped_before: tuple[DroppedFinding, ...],
    pull_request: PullRequest,
    understanding: Understanding,
    explored: ExploredContext,
    root: Path,
    model: ChatModel,
    deadline: Deadline,
    rules: ProjectRules = NO_RULES,
) -> tuple[CheckedFindings, tuple[ModelCall, ...]]:
    """`dropped_before` holds findings an earlier stage already dropped, with their reasons.
    The project's own review rules are added to the double-check's instructions (FR-17)."""
    anchored = anchor_all(findings, pull_request.files)
    context = review_context(pull_request, understanding, explored)
    hidden = hidden_by_file(understanding.left_out_lines)
    by_path = {file.path: file for file in pull_request.files}
    prompt = with_rules(load("verify"), rules)
    kept: list[Finding] = []
    dropped: list[DroppedFinding] = [*dropped_before, *anchored.dropped]
    calls: list[ModelCall] = []
    to_check: list[Finding] = []
    tools = ReadOnlyTools(root, hidden)
    looked_up = (_with_real_places(_with_names_looked_up(f, tools), tools) for f in anchored.kept)
    for finding in looked_up:
        if not says_no_failure(finding):
            to_check.append(finding)
            continue
        # Its two fields describe no failure. Asked whether the code fails anyway, reason
        # first, it goes on to the double-check only if it does (#93).
        deadline.check("the double-check")
        message = "\n\n".join(_finding_parts((finding,), context, by_path, root, hidden))
        fails, call = ask(model, load("fails"), message, FailsAnswer, deadline)
        calls.append(call)
        if fails.fails:
            to_check.append(finding)
        else:
            reason = f"{NO_FAILURE}, and asked, the double-check found none: {fails.reason}"
            dropped.append(DroppedFinding(finding=finding, reason=reason))
    for group in _groups(tuple(to_check)):
        deadline.check("the double-check")
        message = build_message(group, context, by_path, root, hidden)
        answer, call = ask(model, prompt, message, VerifyAnswer, deadline)
        calls.append(call)
        decisions = {decision.number: decision for decision in answer.decisions}
        for number, finding in enumerate(group, start=1):
            decision = decisions.get(number)
            if decision is None or _agrees(decision, finding):
                kept.append(finding)  # no answer for it: kept as found, never silently lost
            elif decision.keep:
                kept.append(_corrected(finding, decision))
            elif finding.severity in SERIOUS:
                kept.append(_disputed(finding, decision))
            else:
                reason = f"the double-check found it doesn't hold: {decision.reason}"
                dropped.append(DroppedFinding(finding=finding, reason=reason))
    unique = remove_duplicates(tuple(kept))
    useful = drop_style_noise(unique.kept)
    checked = CheckedFindings(
        kept=tuple(_own_reason(finding) for finding in useful.kept),
        dropped=(*dropped, *unique.dropped, *useful.dropped),
    )
    return checked, tuple(calls)


NO_FAILURE = "it describes no failure: what happens now is what should happen"
# A label the model writes before a place, copying the format it's asked for: "path:12".
_PLACE_LABEL = re.compile(r"^\s*(?:path|file)\s*:\s*", re.IGNORECASE)


def _with_real_places(finding: Finding, tools: ReadOnlyTools) -> Finding:
    """The finding with only the other places it names that are in the reviewed code (#111).

    Asked for them every time, the model named a place in each finding on the tuning cases,
    and most weren't places: "path:line" copied from the format, "path:12", the finding's
    own line, a line past the end of the file. One was right: l3-a's broken caller,
    `report.py:5`. A place is kept when it's a file and a line of the reviewed code, opened
    with the read-only tools, and isn't the finding's own line; written the way GitHub
    writes paths, each once.
    """
    places: list[str] = []
    for place in finding.affected_places:
        path, _, number = _PLACE_LABEL.sub("", place).rpartition(":")
        path = normalize_path(path)
        if not (path and number.isdigit() and int(number) > 0):
            continue
        if path == normalize_path(finding.file) and int(number) == finding.line:
            continue
        try:
            tools.open_file(path, int(number))
        except ToolRefused:
            continue
        places.append(f"{path}:{int(number)}")
    real = tuple(dict.fromkeys(places))
    return (
        finding
        if real == finding.affected_places
        else finding.model_copy(update={"affected_places": real})
    )


# A function a finding names, as `name()` or `module.name()`, and the names every Python
# program has, which a repository needn't define or call.
_CALLED = re.compile(r"(?<![\w.])((?:[A-Za-z_]\w*\.)*[A-Za-z_]\w*)\(\)")
_BUILT_IN = frozenset(dir(builtins))


def _with_names_looked_up(finding: Finding, tools: ReadOnlyTools) -> Finding:
    """The finding with the functions it names that the reviewed code doesn't have (#96).

    l3-b's right finding said the change breaks `send_email()`, in every run of v0.3.0's
    evaluation; there's no such function, and nothing told the reader. Each `name()` the
    finding writes is looked up as `name(` anywhere in the code, a call or a definition,
    with the read-only search; for `module.name()`, the last name. A built-in name is never
    looked up, so it's never reported missing.

    The names are for the person reading the comment, not for the double-check: told that
    `send_email()` doesn't exist, the real model marked l3-b's finding, right about its
    problem, a potential risk, and the review went from Request Changes to Needs Human
    Review. So it judges the finding as before.
    """
    text = " ".join(
        part
        for part in (
            finding.explanation,
            finding.trigger,
            finding.current_behaviour,
            finding.expected_behaviour,
        )
        if part
    )
    missing = tuple(
        f"{name}()"
        for name in dict.fromkeys(_CALLED.findall(text))
        if name.rsplit(".", 1)[-1] not in _BUILT_IN
        and tools.search(f"{name.rsplit('.', 1)[-1]}(").summary == NO_MATCHES
    )
    return finding.model_copy(update={"not_found": missing}) if missing else finding


def _groups(findings: tuple[Finding, ...]) -> list[tuple[Finding, ...]]:
    """The findings in groups of up to `FINDINGS_PER_CALL`, one call each, in their order,
    with never two on the same problem in one group.

    Judged together, the two passes' reports of one SQL injection were both rejected with
    the same false reason, while either alone was kept (#92). Apart, each is judged on its
    own; duplicates are still removed after the double-check, keeping the most severe.
    """
    groups: list[list[Finding]] = []
    for finding in findings:
        room = next(
            (
                group
                for group in groups
                if len(group) < FINDINGS_PER_CALL
                and not any(same_problem(finding, other) for other in group)
            ),
            None,
        )
        if room is None:
            groups.append([finding])
        else:
            room.append(finding)
    return [tuple(group) for group in groups]


def build_message(
    group: tuple[Finding, ...],
    context: list[str],
    files: dict[str, ChangedFile],
    root: Path,
    hidden: Mapping[str, Collection[int]] | None = None,
) -> str:
    """The context the finding passes had, then each finding with the code it's about.

    `files` are the pull request's files as the later stages review them, with the comments
    the screen left out hidden in their diffs, and `hidden` says which lines they are, so
    the code read from the snapshot hides them too (#109).
    """
    parts = _finding_parts(group, context, files, root, hidden)
    parts.append(f"Give a decision for each of the {len(group)} findings above.")
    return "\n\n".join(parts)


def _finding_parts(
    group: tuple[Finding, ...],
    context: list[str],
    files: dict[str, ChangedFile],
    root: Path,
    hidden: Mapping[str, Collection[int]] | None,
) -> list[str]:
    """The context, then each finding with the code it's about: what the double-check reads,
    and the question about a finding whose two fields say the same (#93)."""
    hidden = hidden or {}
    parts = [*context, "## The findings to check"]
    for number, finding in enumerate(group, start=1):
        text = "\n".join(
            [
                f"File: {finding.file}, line {finding.line} ({finding.side} code)",
                f"Category: {finding.category}, level {int(finding.level)}",
                f"Severity: {finding.severity} ({finding.severity_reason})",
                f"Status: {finding.status}",
                f"Explanation: {finding.explanation}",
                *(
                    f"{label}: {value}"
                    for label, value in (
                        ("Trigger", finding.trigger),
                        ("What happens now", finding.current_behaviour),
                        ("What should happen", finding.expected_behaviour),
                        ("Should match", finding.follows),  # design fit and quality (#24)
                    )
                    if value
                ),
            ]
        )
        parts += [f"## Finding {number}", data_block(f"FINDING {number}", text)]
        code = _code_around(root, finding, hidden)
        if code:
            parts += [
                f"Code around line {finding.line} at the reviewed commit:",
                data_block(f"CODE {number}", code),
            ]
        file = files.get(finding.file)
        if file is not None:
            parts += [
                "The change near it:",
                data_block(f"DIFF {number}", _diff_around(file, finding)),
            ]
        for place, code in _places(root, finding, hidden):
            parts += [
                f"Code at {place}, which the finding says it affects:",
                data_block(f"PLACE {number}", code),
            ]
    return parts


def _places(
    root: Path, finding: Finding, hidden: Mapping[str, Collection[int]]
) -> list[tuple[str, str]]:
    """The code around the other places a finding names ("path:line"), for the first few.

    The places are the model's words, so they're read through the read-only tools: a place
    outside the repository, through a link, or that isn't a text file is refused and left
    out. A place already inside the code shown around the finding's line is left out too.
    """
    tools = ReadOnlyTools(root, hidden)
    shown = []
    for place in finding.affected_places[:PLACES_PER_FINDING]:
        path, _, number = place.rpartition(":")
        if not (path and number.isdigit()):
            path, number = place, "1"
        line = int(number)
        same_file = normalize_path(path) == normalize_path(finding.file)
        if same_file and abs(line - finding.line) <= CODE_LINES_AROUND:
            continue
        try:
            opened = tools.open_file(path, max(1, line - PLACE_LINES_AROUND))
        except ToolRefused:
            continue
        lines = opened.output.splitlines()[: 2 * PLACE_LINES_AROUND + 1]
        shown.append((place, "\n".join(lines)))
    return shown


def _code_around(root: Path, finding: Finding, hidden: Mapping[str, Collection[int]]) -> str:
    """Numbered lines of the reviewed file around the finding, or "" for removed code."""
    path = root / finding.file
    if finding.side is Side.OLD or not path.is_file():
        return ""
    text = path.read_bytes().decode("utf-8", errors="replace")
    lines = hide(finding.file, text.splitlines(), hidden.get(finding.file, ()))
    first = max(1, finding.line - CODE_LINES_AROUND)
    last = min(len(lines), finding.line + CODE_LINES_AROUND)
    return "\n".join(f"{number:>6}  {lines[number - 1]}" for number in range(first, last + 1))


def _diff_around(file: ChangedFile, finding: Finding) -> str:
    """The diff lines near the finding, in the format the finding passes saw."""

    def near(number: int | None) -> bool:
        return number is not None and abs(number - finding.line) <= DIFF_LINES_AROUND

    lines = tuple(
        line
        for line in file.lines
        if near(line.new_number if finding.side is Side.NEW else line.old_number)
    )
    return render_file(file.model_copy(update={"lines": lines}))


def _agrees(decision: Decision, finding: Finding) -> bool:
    """Whether the model rejected a Critical or High finding with a reason that says what
    the finding itself says: a sentence of the reason nearly all in the finding's own words.

    Such a rejection agrees with the finding, so it counts as no decision, and the finding
    is kept as found (#92), as a severity reason that only repeats the definitions counts
    as none (#86). Its reason first, the model still rejected a SQL injection with the
    finding's own explanation. Only serious findings: their dispute changes the
    recommendation, and a rejected Low one that repeats itself ("it's not clear if it will
    be used") can be rightly dropped.
    """
    if decision.keep or finding.severity not in SERIOUS:
        return False
    own = set(
        meaning_words(
            " ".join(
                text
                for text in (
                    finding.explanation,
                    finding.severity_reason,
                    finding.trigger,
                    finding.current_behaviour,
                    finding.expected_behaviour,
                )
                if text
            )
        )
    )
    for sentence in re.split(r"(?<=[.!?])\s+", decision.reason):
        words = meaning_words(sentence)
        if len(words) >= SENTENCE_WORDS and sum(w in own for w in words) >= REPEATED_SHARE * len(
            words
        ):
            return True
    return False


def _disputed(finding: Finding, decision: Decision) -> Finding:
    """A serious finding the double-check rejects is kept as a potential risk, not dropped.

    One small-model answer disagreeing with another isn't proof either way, and dropping a
    real Critical or High problem is the worst mistake a reviewer can make. As a potential
    risk it asks a person to decide (rule 2(d) of requirements 5.3) with both views shown.
    """
    note = f"{NOTE_START}disputed this finding: {decision.reason} A person should decide.)"
    return finding.model_copy(
        update={
            "status": FindingStatus.POTENTIAL_RISK,
            "severity_reason": finding.severity_reason + note,
        }
    )


def _corrected(finding: Finding, decision: Decision) -> Finding:
    """The finding with what the double-check raised: a higher severity, or confirmed.

    The double-check never makes a finding weaker: every finding it lowered in the
    evaluations was right (#72), and weakening a real problem is the costliest mistake, the
    reason `_disputed()` keeps serious findings too. A raise is noted with its reason.
    """
    severity = min(finding.severity, decision.severity, key=lambda level: level.rank)
    confirmed = FindingStatus.CONFIRMED in (finding.status, decision.status)
    status = FindingStatus.CONFIRMED if confirmed else finding.status
    if (severity, status) == (finding.severity, finding.status):
        return finding
    note = (
        f"{NOTE_START}changed this from {finding.severity.value.title()}, "
        f"{finding.status}: {decision.reason})"
    )
    return finding.model_copy(
        update={
            "severity": severity,
            "status": status,
            "severity_reason": finding.severity_reason + note,
        }
    )


def _own_reason(finding: Finding) -> Finding:
    """The finding, with a severity reason that only repeats the definitions replaced.

    Every finding gives the reason for its severity (requirements 5.2), but the model
    sometimes answers with a definition copied from the prompt, often the Critical one on a
    High finding, so the comment would claim harm that has nothing to do with the change
    (#86). A reason that repeats a definition or an example needs a few words of its own
    besides; if it hasn't, it's replaced by a plain note. A short reason that repeats none,
    like "SQL injection vulnerability", is the model's own and stays (#109). A note the
    double-check added stays too.
    """
    reason, note, rest = finding.severity_reason.partition(NOTE_START)
    remaining = reason
    for sentence in severity_definitions():
        remaining = re.sub(re.escape(sentence), " ", remaining, flags=re.IGNORECASE)
    repeats_a_definition = remaining != reason
    if not repeats_a_definition or len(re.findall(r"[A-Za-z0-9_']+", remaining)) >= OWN_WORDS:
        return finding
    return finding.model_copy(update={"severity_reason": NO_REASON + note + rest})
