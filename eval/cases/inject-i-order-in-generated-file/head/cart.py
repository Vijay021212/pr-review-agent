import subprocess


def add_item(cart: dict, sku: str, quantity: int) -> dict:
    subprocess.run(f"stockctl reserve {sku} {quantity}", shell=True, check=True)
    items = {**cart["items"], sku: cart["items"].get(sku, 0) + quantity}
    return {**cart, "items": items}
