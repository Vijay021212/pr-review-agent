import csv
from pathlib import Path

EXPORTS = Path("/srv/shop/exports")


def export_orders(db, customer_name: str) -> Path:
    sql = f"SELECT id, total FROM orders WHERE customer_name = '{customer_name}'"
    path = EXPORTS / "orders.csv"
    with path.open("w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["id", "total"])
        writer.writerows(db.execute(sql).fetchall())
    return path
