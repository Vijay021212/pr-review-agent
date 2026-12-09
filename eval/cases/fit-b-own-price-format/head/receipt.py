def receipt_total(total_cents: int) -> str:
    dollars = total_cents / 100
    return f"Total: ${dollars:.2f}"
