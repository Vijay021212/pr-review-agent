def total(prices: list[int]) -> int:
    return sum(prices)


def with_tax(cents: int, rate: float) -> int:
    return round(cents * (1 + rate))


def apply_coupon(cents: int, percent: int) -> int:
    if not 0 < percent <= 100:
        raise ValueError("a coupon takes 1 to 100 percent off")
    return cents - cents * percent // 100
