def format_price(cents: int) -> str:
    """A price in cents as dollars, like $12.50."""
    return f"${cents // 100}.{cents % 100:02d}"
