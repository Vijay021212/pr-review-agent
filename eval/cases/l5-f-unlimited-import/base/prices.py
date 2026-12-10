PRICES: dict[str, int] = {}


def set_price(sku: str, cents: int) -> None:
    if cents < 0:
        raise ValueError("a price can't be negative")
    PRICES[sku] = cents
