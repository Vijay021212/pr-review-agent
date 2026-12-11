"""The shop's orders, read from its database."""

import sqlite3

PAGE_SIZE = 20


def order_by_id(db: sqlite3.Connection, order_id: int) -> tuple | None:
    sql = "SELECT id, customer, total FROM orders WHERE id = ?"
    return db.execute(sql, (order_id,)).fetchone()
