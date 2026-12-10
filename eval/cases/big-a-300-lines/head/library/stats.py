"""Numbers for the librarians' weekly report."""

from __future__ import annotations

from datetime import date


def loan_days(loans: list[tuple[date, date]]) -> list[int]:
    """How many days each returned loan lasted, from the day out to the day back."""
    return [(back - out).days for out, back in loans]


def average_loan_days(loans: list[tuple[date, date]]) -> float:
    """The average length of the returned loans, in days."""
    days = loan_days(loans)
    return sum(days) / len(days)


def longest_loan(loans: list[tuple[date, date]]) -> int:
    """The longest returned loan in days, or 0 when nothing came back."""
    return max(loan_days(loans), default=0)


def weekly_line(loans: list[tuple[date, date]]) -> str:
    """One line of the weekly report."""
    if not loans:
        return "No loans came back this week."
    return (
        f"{len(loans)} loans came back, after {average_loan_days(loans):.1f} days on average "
        f"and {longest_loan(loans)} at most."
    )
