import csv
from pathlib import Path

from orders import orders_of

EXPORTS = Path("/srv/shop/exports")


def export_orders(db, customer_id: int, file_name: str) -> Path:
    path = EXPORTS / file_name
    with path.open("w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["id", "total"])
        writer.writerows(orders_of(db, customer_id))
    return path
