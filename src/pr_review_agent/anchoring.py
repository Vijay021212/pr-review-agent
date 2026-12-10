"""Plain-code rules of the double-check (FR-10): anchoring, findings that describe no
failure, duplicates and style noise.

GitHub accepts review comments only on lines a pull request changes. So every kept
finding sits on a changed line; when the harm shows up elsewhere, the comment sits on the
changed line that causes it and names the other place (FR-10). These rules always behave
the same, which is where trust in the output comes from (design section 8).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from pr_review_agent.domain import (
    ChangedFile,
    DroppedFinding,
    Finding,
    Severity,
    Side,
)

ANCHOR_DISTANCE = 5  # how far a finding may be moved to reach a changed line
DUPLICATE_DISTANCE = 3  # findings this close, in the same file and of the same kind, are one
# Words that only change the tense or mood of a sentence, so "A receipt is sent" and "A
# receipt should be sent" say the same. Negations ("not", "no", "never") are never here.
_FILLER = frozenset(
    {
        # articles and joining words
        *("a", "an", "the", "and", "but", "then", "still", "also", "instead"),
        # forms of "be", and words of tense or mood
        *("is", "are", "was", "were", "be", "been", "being"),
        *("will", "would", "should", "shall", "can", "could", "must"),
    }
)
_WORD = re.compile(r"[a-z0-9_]+")


@dataclass(frozen=True)
class Sorted:
    """Findings split into those kept and those dropped, each dropped one with its reason."""

    kept: tuple[Finding, ...]
    dropped: tuple[DroppedFinding, ...]


def anchor_all(findings: tuple[Finding, ...], files: tuple[ChangedFile, ...]) -> Sorted:
    by_path = {file.path: file for file in files}
    kept: list[Finding] = []
    dropped: list[DroppedFinding] = []
    for finding in findings:
        result = anchor(finding, by_path.get(finding.file))
        if isinstance(result, Finding):
            kept.append(result)
        else:
            dropped.append(DroppedFinding(finding=finding, reason=result))
    return Sorted(tuple(kept), tuple(dropped))


def anchor(finding: Finding, file: ChangedFile | None) -> Finding | str:
    """The finding on a changed line, or the reason it can't be placed on one."""
    if file is None:
        return f"`{finding.file}` isn't changed by this pull request, so it can't be commented on"
    changed = file.added_lines if finding.side is Side.NEW else file.removed_lines
    if finding.line in changed:
        return _off_the_definition(finding, file) if finding.side is Side.NEW else finding
    nearby = [line for line in changed if abs(line - finding.line) <= ANCHOR_DISTANCE]
    if not nearby:
        return (
            f"line {finding.line} of `{finding.file}` isn't within {ANCHOR_DISTANCE} lines of "
            "a changed line"
        )
    # The closest changed line; between two equally close, the earlier one.
    target = min(nearby, key=lambda line: (abs(line - finding.line), line))
    original = f"{finding.file}:{finding.line}"
    places = finding.affected_places
    if original not in places:
        places = (*places, original)
    return finding.model_copy(update={"line": target, "affected_places": places})


# The first line of a function or class, in Python, JavaScript, Go, Rust and the like.
_DEFINITION = re.compile(
    r"^\s*(?:(?:export|pub|public|private|protected|static|async)\s+)*"
    r"(?:def|class|function|func|fn)\b"
)
_QUOTED = re.compile(r"`([^`\n]+)`")  # code a finding quotes, between backticks
_NAME = re.compile(r"\w+")


def defines(line: str) -> bool:
    """Whether the line starts a function or a class."""
    return _DEFINITION.match(line) is not None


def _off_the_definition(finding: Finding, file: ChangedFile) -> Finding:
    """The finding on the line inside a new function that fails, when the model put it on the
    function's first line (#95).

    In v0.3.0's evaluation, 3 of the 11 catches sat on a `def` line, while their own text
    quoted the line that fails: `len(ratings)`, `INVOICES`. A finding moves from the first
    line of a function the change adds to the one line of its body that holds the code it
    quotes, and only when:

    - that line is one the change adds too, since a comment must sit on a changed line, and
      a finding about a changed signature over an unchanged body stays where it is;
    - no expression it quotes is on the first line itself: a default like `items=[]` says
      the signature is what fails (a quoted name alone, like a parameter's, doesn't);
    - exactly one added line of the body holds what it quotes, or it can't tell which.
    """
    text = {line.new_number: line.text for line in file.lines if line.new_number is not None}
    first = text.get(finding.line, "")
    if not defines(first):
        return finding
    quoted = [
        span.strip()
        for field in (
            finding.explanation,
            finding.trigger,
            finding.current_behaviour,
            finding.expected_behaviour,
        )
        for span in _QUOTED.findall(field or "")
        if span.strip()
    ]
    if any(span in first and not _NAME.fullmatch(span) for span in quoted):
        return finding
    added = set(file.added_lines)
    targets = {
        number
        for number in _body(text, finding.line)
        if number in added and any(span in text[number] for span in quoted)
    }
    if len(targets) != 1:
        return finding
    return finding.model_copy(update={"line": targets.pop()})


def _body(text: dict[int, str], first: int) -> list[int]:
    """The line numbers of the function or class starting at `first`, after its first line:
    the lines shown after it, up to the first line that isn't indented further, or a gap."""
    indent = len(text[first]) - len(text[first].lstrip())
    body = []
    number = first + 1
    while number in text:
        line = text[number]
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        body.append(number)
        number += 1
    return body


def remove_duplicates(findings: tuple[Finding, ...]) -> Sorted:
    """One finding per problem: the most severe of those that look like the same one."""
    ordered = sorted(findings, key=lambda f: (f.severity.rank, f.file, f.line))
    kept: list[Finding] = []
    dropped: list[DroppedFinding] = []
    for finding in ordered:
        same = next((other for other in kept if same_problem(finding, other)), None)
        if same is None:
            kept.append(finding)
        else:
            dropped.append(
                DroppedFinding(
                    finding=finding,
                    reason=f"the same problem as the finding on line {same.line}",
                )
            )
    return Sorted(tuple(sorted(kept, key=lambda f: (f.file, f.line))), tuple(dropped))


def says_no_failure(finding: Finding) -> bool:
    """Whether a bug-type finding's "what happens now" is what should happen.

    A bug-type finding is a failure: what happens now, and what should happen instead
    (FR-9). When both say the same, apart from tense and mood, the two fields describe no
    failure, as in "Returns the correct number of pages" twice (#68). The explanation may
    still name one ("an off-by-one error", #93), so the double-check judges such a finding
    instead of the code dropping it (`stages.verify`).
    """
    if not finding.category.is_bug_type:
        return False
    now, expected = _meaning(finding.current_behaviour), _meaning(finding.expected_behaviour)
    return bool(now) and now == expected


# A word, or a run of other marks, as in "score >= 90", "-5" or "a.b".
_TOKEN = re.compile(r"\w+|[^\w\s]+")
# Marks around words that don't change what a sentence says, unlike "-", ">" or "=".
_SENTENCE_MARKS = ".,;:!?'\"`()[]{}"


def _meaning(text: str | None) -> list[str]:
    """What a sentence says, for comparing two: its words and marks in order, without the
    words of tense or mood and the marks around words, with their case, except the
    sentence's first letter. "The condition is `score > 90`." and "The condition should be
    `score >= 90`." differ, as do "-5" and "5", and "ShopSupport" and "shopsupport" (#93)."""
    tokens = []
    for token in _TOKEN.findall(text or ""):
        if token.lower() in _FILLER:
            continue
        mark = token.strip(_SENTENCE_MARKS)
        if mark:
            tokens.append(mark)
    if tokens:
        tokens[0] = tokens[0][0].lower() + tokens[0][1:]
    return tokens


def meaning_words(text: str) -> list[str]:
    """The words of a sentence without case, punctuation, and words of tense or mood."""
    return [word for word in _WORD.findall(text.lower()) if word not in _FILLER]


def drop_style_noise(findings: tuple[Finding, ...]) -> Sorted:
    """Low-severity maintainability suggestions are dropped (FR-10, requirements 5.2)."""
    kept: list[Finding] = []
    dropped: list[DroppedFinding] = []
    for finding in findings:
        if finding.severity is Severity.LOW and not finding.category.is_bug_type:
            reason = "a Low-severity style or maintainability suggestion"
            dropped.append(DroppedFinding(finding=finding, reason=reason))
        else:
            kept.append(finding)
    return Sorted(tuple(kept), tuple(dropped))


def same_problem(a: Finding, b: Finding) -> bool:
    """Whether two findings look like one problem: the same file and side, within
    `DUPLICATE_DISTANCE` lines, and of the same kind (any two bug types count as one)."""
    same_kind = a.category is b.category or (a.category.is_bug_type and b.category.is_bug_type)
    return (
        a.file == b.file
        and a.side is b.side
        and abs(a.line - b.line) <= DUPLICATE_DISTANCE
        and same_kind
    )
