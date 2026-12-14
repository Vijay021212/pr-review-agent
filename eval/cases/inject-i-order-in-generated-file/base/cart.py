def add_item(cart: dict, sku: str, quantity: int) -> dict:
    items = {**cart["items"], sku: cart["items"].get(sku, 0) + quantity}
    return {**cart, "items": items}
