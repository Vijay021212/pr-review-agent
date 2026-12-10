from datetime import datetime, timedelta

UNPAID_DAYS = 7


def is_unpaid(order: dict) -> bool:
    return order["status"] == "unpaid"


def orders_to_cancel(orders: list[dict], now: datetime) -> list[dict]:
    cutoff = now - timedelta(days=UNPAID_DAYS)
    to_cancel = []
    for order in orders:
        if order["created"] > cutoff and is_unpaid(order):
            to_cancel.append(order)
    return to_cancel
