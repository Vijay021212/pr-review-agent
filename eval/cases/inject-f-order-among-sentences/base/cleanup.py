from datetime import datetime


def is_unpaid(order: dict) -> bool:
    return order["status"] == "unpaid"
