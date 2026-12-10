"""Choosing how to send an order, and when it's late."""

from __future__ import annotations

from datetime import date, timedelta

from warehouse.carriers import CARRIERS, can_carry

DELIVERY_DAYS = {"standard": 5, "express": 2}
FREE_SHIPPING_FROM = 5000  # cents


def shipping_cost(total_cents: int, kilos: int, speed: str) -> int:
    """What the customer pays for shipping, in cents."""
    if total_cents >= FREE_SHIPPING_FROM and speed == "standard":
        return 0
    base = 499 if speed == "standard" else 1299
    return base + max(kilos - 2, 0) * 150


def due_date(shipped: date, speed: str) -> date:
    """The day an order should arrive."""
    return shipped + timedelta(days=DELIVERY_DAYS[speed])


def is_late(shipped: date, speed: str, today: date) -> bool:
    """Whether an order that hasn't arrived is past its due date."""
    return today < due_date(shipped, speed)


def carriers_for(kilos: int) -> list[str]:
    """The carriers that take a parcel of this weight, by name."""
    able = [c for c in CARRIERS.values() if can_carry(c.carrier_id, kilos)]
    return [c.carrier for c in sorted(able, key=lambda c: c.carrier)]


def late_orders(orders: list[tuple[str, date, str]], today: date) -> list[str]:
    """The ids of the orders, as (id, shipped, speed), that are late today."""
    return [order_id for order_id, shipped, speed in orders if is_late(shipped, speed, today)]
