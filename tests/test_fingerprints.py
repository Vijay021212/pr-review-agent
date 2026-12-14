"""Tests for the fingerprints of posted findings (FR-11, #25)."""

from __future__ import annotations

from typing import Any

from pr_review_agent.domain import (
    Category,
    CheckedFindings,
    DiffLine,
    Finding,
    LineKind,
    PostedFinding,
    Side,
)
from pr_review_agent.fingerprints import (
    RESOLVED,
    fingerprint,
    marked,
    marker,
    sort_posted,
)
from tests.builders import make_file, make_finding

ORDERS = make_file(
    "src/orders.py",
    lines=(
        DiffLine(kind=LineKind.CONTEXT, old_number=1, new_number=1, text="import db"),
        DiffLine(kind=LineKind.ADDED, new_number=2, text='sql = f"SELECT * WHERE id = {i}"'),
        DiffLine(kind=LineKind.REMOVED, old_number=2, text="sql = QUERY"),
    ),
)
# The same change one commit later, two lines lower.
MOVED = make_file(
    "src/orders.py",
    lines=(DiffLine(kind=LineKind.ADDED, new_number=4, text='sql = f"SELECT * WHERE id = {i}"  '),),
)


def sql_injection(**changes: Any) -> Finding:
    values: dict[str, Any] = {
        "file": "src/orders.py",
        "line": 2,
        "category": Category.SECURITY,
        **changes,
    }
    return make_finding(**values)


def test_the_same_problem_in_other_words_has_the_same_fingerprint() -> None:
    # The model worded one SQL injection two ways in two runs on the same commit (#25).
    first = sql_injection(explanation="The id goes straight into the SQL query string.")
    second = sql_injection(explanation="The query is built from the id: SQL injection.")
    assert fingerprint(first, (ORDERS,)) == fingerprint(second, (ORDERS,))


def test_the_fingerprint_follows_the_lines_text_not_its_number() -> None:
    here = sql_injection()
    lower = sql_injection(line=4)
    assert fingerprint(here, (ORDERS,)) == fingerprint(lower, (MOVED,))


def test_another_line_kind_or_side_is_another_finding() -> None:
    base = fingerprint(sql_injection(), (ORDERS,))
    assert fingerprint(sql_injection(line=1), (ORDERS,)) != base
    assert fingerprint(sql_injection(category=Category.BUG), (ORDERS,)) != base
    assert fingerprint(sql_injection(side=Side.OLD), (ORDERS,)) != base
    # A line the diff doesn't show is known by its number.
    assert fingerprint(sql_injection(line=9), (ORDERS,)) != fingerprint(
        sql_injection(line=8), (ORDERS,)
    )
    assert fingerprint(sql_injection(file="src/other.py"), (ORDERS,)) != base


def test_a_marker_holds_the_fingerprint_hidden() -> None:
    known = fingerprint(sql_injection(), (ORDERS,))
    body = f"**Critical · security**\n\nSQL injection.\n\n{marker(known)}"
    assert marker(known).startswith("<!--")
    assert marked(body) == known
    assert marked("A person's reply") is None


def test_earlier_findings_are_set_apart_by_their_thread() -> None:
    open_one = sql_injection()
    resolved_one = sql_injection(line=1, explanation="The import is unused.")
    new_one = sql_injection(file="src/new.py", line=1)
    earlier = make_finding(file="src/x.py")
    findings = CheckedFindings(kept=(open_one, resolved_one, new_one), repeated=(earlier,))
    posted = (
        PostedFinding(fingerprint=fingerprint(open_one, (ORDERS,)), resolved=False),
        PostedFinding(fingerprint=fingerprint(resolved_one, (ORDERS,)), resolved=True),
    )
    sorted_ = sort_posted(findings, posted, (ORDERS,))
    assert sorted_.kept == (new_one,)
    assert sorted_.repeated == (earlier, open_one)  # not posted again, still counted
    (dropped,) = sorted_.dropped
    assert (dropped.finding, dropped.reason) == (resolved_one, RESOLVED)


def test_with_nothing_posted_earlier_every_finding_stays() -> None:
    findings = CheckedFindings(kept=(sql_injection(),))
    assert sort_posted(findings, (), (ORDERS,)) == findings
