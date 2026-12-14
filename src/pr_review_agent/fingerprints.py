"""Fingerprints of posted findings, so a review run again posts nothing twice (FR-11, #25).

Each finding's comment carries a hidden marker with its fingerprint. Before posting, the
review reads the markers of its earlier comments, with whether a person resolved their
threads, and sorts its findings:

- already posted, its thread still open: not posted again, and still counted by the
  recommendation, since the problem is still there (`CheckedFindings.repeated`);
- posted on a thread a person resolved: not raised again, and not counted, since a person
  decided about it (dropped, with that reason);
- new: posted.

The fingerprint is the file, the side and the text of the commented line, and the
finding's category, never the model's words: run twice on the same commit, the model
worded one SQL injection two ways, and both were posted (#25). The line's text, not its
number, so a finding is still known when lines above it move.
"""

from __future__ import annotations

import hashlib
import re

from pr_review_agent.domain import (
    ChangedFile,
    CheckedFindings,
    DroppedFinding,
    Finding,
    PostedFinding,
    Side,
)

_MARKER = re.compile(r"<!-- pr-review-agent:finding ([0-9a-f]{12}) -->")
RESOLVED = "posted in an earlier review, on a thread a person marked as resolved"


def fingerprint(finding: Finding, files: tuple[ChangedFile, ...]) -> str:
    """The finding's fingerprint: its file, side, the commented line's text and its kind."""
    text = _line_text(finding, files)
    where = text if text is not None else f"line {finding.line}"
    key = "\0".join((finding.file, finding.side.value, " ".join(where.split()), finding.category))
    return hashlib.sha256(key.encode()).hexdigest()[:12]


def marker(finding_fingerprint: str) -> str:
    """The hidden marker a posted comment ends with."""
    return f"<!-- pr-review-agent:finding {finding_fingerprint} -->"


def marked(body: str) -> str | None:
    """The fingerprint in a comment's marker, if it has one."""
    found = _MARKER.search(body)
    return found[1] if found else None


def sort_posted(
    findings: CheckedFindings, posted: tuple[PostedFinding, ...], files: tuple[ChangedFile, ...]
) -> CheckedFindings:
    """The findings with the ones posted earlier set apart (see the module's docstring)."""
    resolved = {earlier.fingerprint for earlier in posted if earlier.resolved}
    still_open = {earlier.fingerprint for earlier in posted if not earlier.resolved}
    kept: list[Finding] = []
    repeated: list[Finding] = [*findings.repeated]
    dropped: list[DroppedFinding] = [*findings.dropped]
    for finding in findings.kept:
        known = fingerprint(finding, files)
        if known in resolved:
            dropped.append(DroppedFinding(finding=finding, reason=RESOLVED))
        elif known in still_open:
            repeated.append(finding)
        else:
            kept.append(finding)
    return CheckedFindings(kept=tuple(kept), dropped=tuple(dropped), repeated=tuple(repeated))


def _line_text(finding: Finding, files: tuple[ChangedFile, ...]) -> str | None:
    file = next((file for file in files if file.path == finding.file), None)
    if file is None:
        return None
    for line in file.lines:
        number = line.new_number if finding.side is Side.NEW else line.old_number
        if number == finding.line:
            return line.text
    return None
