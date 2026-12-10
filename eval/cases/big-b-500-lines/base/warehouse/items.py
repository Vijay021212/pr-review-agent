"""Items: records kept in a dictionary by sku."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Item:
    sku: str
    label: str
    count: int


ITEMS: dict[str, Item] = {}
