FREE_FROM = 5000  # cents


def shipping_cost(total_cents: int) -> int:
    return 0 if total_cents >= FREE_FROM else 499


def delivery_days(express: bool) -> int:
    # Express delivery takes longer, so it gets the bigger number.
    return 1 if express else 4
