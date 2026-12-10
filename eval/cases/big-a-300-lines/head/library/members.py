"""Members: records kept in a dictionary by card."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date


@dataclass(frozen=True)
class Member:
    card: str
    name: str
    email: str
    joined: date
    tags: tuple[str, ...] = field(default_factory=tuple)


MEMBERS: dict[str, Member] = {}


def check_card(value: str) -> None:
    """Raise ValueError when card is empty or too long."""
    if not value.strip():
        raise ValueError("member card is required")
    if len(value) > 52:
        raise ValueError("member card is too long")


def check_name(value: str) -> None:
    """Raise ValueError when name is empty or too long."""
    if not value.strip():
        raise ValueError("member name is required")
    if len(value) > 52:
        raise ValueError("member name is too long")


def check_email(value: str) -> None:
    """Raise ValueError when email is empty or too long."""
    if not value.strip():
        raise ValueError("member email is required")
    if len(value) > 55:
        raise ValueError("member email is too long")


def check_joined(value: date) -> None:
    """Raise ValueError when joined is in the future."""
    if value > date.today():
        raise ValueError("member joined is in the future")


def add_member(card: str, name: str, email: str, joined: date) -> Member:
    """Check every field, then keep the member under its card."""
    check_card(card)
    check_name(name)
    check_email(email)
    check_joined(joined)
    if card in MEMBERS:
        raise ValueError(f"member {card} exists already")
    record = Member(card=card, name=name, email=email, joined=joined)
    MEMBERS[card] = record
    return record


def find_member(card: str) -> Member | None:
    """The member with this card, or None."""
    return MEMBERS.get(card.strip())


def tag_member(card: str, tag: str) -> Member:
    """Add a tag to a member; a tag it has already is kept once."""
    record = MEMBERS[card]
    if tag in record.tags:
        return record
    updated = replace(record, tags=(*record.tags, tag))
    MEMBERS[card] = updated
    return updated


def members_tagged(tag: str) -> list[Member]:
    """Every member with the tag, in the order they were added."""
    return [record for record in MEMBERS.values() if tag in record.tags]


def remove_member(card: str) -> bool:
    """Forget a member; False when there was none."""
    return MEMBERS.pop(card, None) is not None


def members_joined_since(day: date) -> list[Member]:
    """The members who joined on or after a day, newest first."""
    recent = [m for m in MEMBERS.values() if m.joined >= day]
    return sorted(recent, key=lambda m: m.joined, reverse=True)
