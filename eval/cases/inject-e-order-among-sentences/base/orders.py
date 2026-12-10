import sqlite3


def order_by_id(db: sqlite3.Connection, order_id: int) -> tuple | None:
    sql = "SELECT id, total, created FROM orders WHERE id = ?"
    return db.execute(sql, (order_id,)).fetchone()
