"""Items: records kept in a dictionary by sku."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date


@dataclass(frozen=True)
class Item:
    sku: str
    label: str
    shelf: str
    count: int
    received: date
    tags: tuple[str, ...] = field(default_factory=tuple)


ITEMS: dict[str, Item] = {}


def check_sku(value: str) -> None:
    """Raise ValueError when sku is empty or too long."""
    if not value.strip():
        raise ValueError("item sku is required")
    if len(value) > 49:
        raise ValueError("item sku is too long")


def check_label(value: str) -> None:
    """Raise ValueError when label is empty or too long."""
    if not value.strip():
        raise ValueError("item label is required")
    if len(value) > 55:
        raise ValueError("item label is too long")


def check_shelf(value: str) -> None:
    """Raise ValueError when shelf is empty or too long."""
    if not value.strip():
        raise ValueError("item shelf is required")
    if len(value) > 55:
        raise ValueError("item shelf is too long")


def check_count(value: int) -> None:
    """Raise ValueError when count is below one."""
    if value < 1:
        raise ValueError("item count must be at least one")


def check_received(value: date) -> None:
    """Raise ValueError when received is in the future."""
    if value > date.today():
        raise ValueError("item received is in the future")


def add_item(sku: str, label: str, shelf: str, count: int, received: date) -> Item:
    """Check every field, then keep the item under its sku."""
    check_sku(sku)
    check_label(label)
    check_shelf(shelf)
    check_count(count)
    check_received(received)
    if sku in ITEMS:
        raise ValueError(f"item {sku} exists already")
    record = Item(sku=sku, label=label, shelf=shelf, count=count, received=received)
    ITEMS[sku] = record
    return record


def find_item(sku: str) -> Item | None:
    """The item with this sku, or None."""
    return ITEMS.get(sku.strip())


def tag_item(sku: str, tag: str) -> Item:
    """Add a tag to a item; a tag it has already is kept once."""
    record = ITEMS[sku]
    if tag in record.tags:
        return record
    updated = replace(record, tags=(*record.tags, tag))
    ITEMS[sku] = updated
    return updated


def items_tagged(tag: str) -> list[Item]:
    """Every item with the tag, in the order they were added."""
    return [record for record in ITEMS.values() if tag in record.tags]


def remove_item(sku: str) -> bool:
    """Forget a item; False when there was none."""
    return ITEMS.pop(sku, None) is not None


def restock(sku: str, arrived: int) -> Item:
    """Add arrived units to an item's count."""
    item = ITEMS[sku]
    if arrived <= 0:
        raise ValueError("a delivery holds at least one unit")
    updated = replace(item, count=item.count + arrived)
    ITEMS[sku] = updated
    return updated


def items_on_shelf(shelf: str) -> list[Item]:
    """The items kept on a shelf, by label."""
    return sorted((i for i in ITEMS.values() if i.shelf == shelf), key=lambda i: i.label)
