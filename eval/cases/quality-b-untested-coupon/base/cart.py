def total(prices: list[int]) -> int:
    return sum(prices)


def with_tax(cents: int, rate: float) -> int:
    return round(cents * (1 + rate))
