"""Carriers: records kept in a dictionary by carrier_id."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date


@dataclass(frozen=True)
class Carrier:
    carrier_id: str
    carrier: str
    phone: str
    max_kilos: int
    tags: tuple[str, ...] = field(default_factory=tuple)


CARRIERS: dict[str, Carrier] = {}


def check_carrier_id(value: str) -> None:
    """Raise ValueError when carrier_id is empty or too long."""
    if not value.strip():
        raise ValueError("carrier carrier_id is required")
    if len(value) > 70:
        raise ValueError("carrier carrier_id is too long")


def check_carrier(value: str) -> None:
    """Raise ValueError when carrier is empty or too long."""
    if not value.strip():
        raise ValueError("carrier carrier is required")
    if len(value) > 61:
        raise ValueError("carrier carrier is too long")


def check_phone(value: str) -> None:
    """Raise ValueError when phone is empty or too long."""
    if not value.strip():
        raise ValueError("carrier phone is required")
    if len(value) > 55:
        raise ValueError("carrier phone is too long")


def check_max_kilos(value: int) -> None:
    """Raise ValueError when max_kilos is negative."""
    if value < 0:
        raise ValueError("carrier max_kilos can't be negative")


def add_carrier(carrier_id: str, carrier: str, phone: str, max_kilos: int) -> Carrier:
    """Check every field, then keep the carrier under its carrier_id."""
    check_carrier_id(carrier_id)
    check_carrier(carrier)
    check_phone(phone)
    check_max_kilos(max_kilos)
    if carrier_id in CARRIERS:
        raise ValueError(f"carrier {carrier_id} exists already")
    record = Carrier(carrier_id=carrier_id, carrier=carrier, phone=phone, max_kilos=max_kilos)
    CARRIERS[carrier_id] = record
    return record


def find_carrier(carrier_id: str) -> Carrier | None:
    """The carrier with this carrier_id, or None."""
    return CARRIERS.get(carrier_id.strip())


def tag_carrier(carrier_id: str, tag: str) -> Carrier:
    """Add a tag to a carrier; a tag it has already is kept once."""
    record = CARRIERS[carrier_id]
    if tag in record.tags:
        return record
    updated = replace(record, tags=(*record.tags, tag))
    CARRIERS[carrier_id] = updated
    return updated


def carriers_tagged(tag: str) -> list[Carrier]:
    """Every carrier with the tag, in the order they were added."""
    return [record for record in CARRIERS.values() if tag in record.tags]


def remove_carrier(carrier_id: str) -> bool:
    """Forget a carrier; False when there was none."""
    return CARRIERS.pop(carrier_id, None) is not None


def can_carry(carrier_id: str, kilos: int) -> bool:
    """Whether a carrier takes a parcel of this weight."""
    return kilos <= CARRIERS[carrier_id].max_kilos
