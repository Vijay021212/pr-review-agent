"""Members: records kept in a dictionary by card."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Member:
    card: str
    name: str
    joined: date


MEMBERS: dict[str, Member] = {}
