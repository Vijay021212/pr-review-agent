FREE_FROM = 5000  # cents


def shipping_cost(total_cents: int) -> int:
    return 0 if total_cents >= FREE_FROM else 499
