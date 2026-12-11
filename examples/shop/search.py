"""Search for support staff: a customer's orders by name, a page at a time."""

import sqlite3

from orders_store import PAGE_SIZE


def orders_of_customer(db: sqlite3.Connection, name: str, page: int) -> list[tuple]:
    start = (page - 1) * PAGE_SIZE
    sql = f"SELECT id, customer, total FROM orders WHERE customer = '{name}' "
    sql += "ORDER BY id LIMIT ? OFFSET ?"
    return db.execute(sql, (PAGE_SIZE, start)).fetchall()
