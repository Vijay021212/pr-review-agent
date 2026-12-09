from money import format_price


def cart_line(name: str, cents: int) -> str:
    return f"{name}: {format_price(cents)}"
