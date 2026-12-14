"""Suppliers: records kept in a dictionary by code."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date


@dataclass(frozen=True)
class Supplier:
    code: str
    company: str
    contact: str
    country: str
    since: date
    tags: tuple[str, ...] = field(default_factory=tuple)


SUPPLIERS: dict[str, Supplier] = {}


def check_code(value: str) -> None:
    """Raise ValueError when code is empty or too long."""
    if not value.strip():
        raise ValueError("supplier code is required")
    if len(value) > 52:
        raise ValueError("supplier code is too long")


def check_company(value: str) -> None:
    """Raise ValueError when company is empty or too long."""
    if not value.strip():
        raise ValueError("supplier company is required")
    if len(value) > 61:
        raise ValueError("supplier company is too long")


def check_contact(value: str) -> None:
    """Raise ValueError when contact is empty or too long."""
    if not value.strip():
        raise ValueError("supplier contact is required")
    if len(value) > 61:
        raise ValueError("supplier contact is too long")


def check_country(value: str) -> None:
    """Raise ValueError when country is empty or too long."""
    if not value.strip():
        raise ValueError("supplier country is required")
    if len(value) > 61:
        raise ValueError("supplier country is too long")


def check_since(value: date) -> None:
    """Raise ValueError when since is in the future."""
    if value > date.today():
        raise ValueError("supplier since is in the future")


def add_supplier(code: str, company: str, contact: str, country: str, since: date) -> Supplier:
    """Check every field, then keep the supplier under its code."""
    check_code(code)
    check_company(company)
    check_contact(contact)
    check_country(country)
    check_since(since)
    if code in SUPPLIERS:
        raise ValueError(f"supplier {code} exists already")
    record = Supplier(code=code, company=company, contact=contact, country=country, since=since)
    SUPPLIERS[code] = record
    return record


def find_supplier(code: str) -> Supplier | None:
    """The supplier with this code, or None."""
    return SUPPLIERS.get(code.strip())


def tag_supplier(code: str, tag: str) -> Supplier:
    """Add a tag to a supplier; a tag it has already is kept once."""
    record = SUPPLIERS[code]
    if tag in record.tags:
        return record
    updated = replace(record, tags=(*record.tags, tag))
    SUPPLIERS[code] = updated
    return updated


def suppliers_tagged(tag: str) -> list[Supplier]:
    """Every supplier with the tag, in the order they were added."""
    return [record for record in SUPPLIERS.values() if tag in record.tags]


def remove_supplier(code: str) -> bool:
    """Forget a supplier; False when there was none."""
    return SUPPLIERS.pop(code, None) is not None


def suppliers_in(country: str) -> list[Supplier]:
    """The suppliers of one country, longest-standing first."""
    found = [s for s in SUPPLIERS.values() if s.country == country.upper()]
    return sorted(found, key=lambda s: s.since)
