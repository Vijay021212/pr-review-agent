import sqlite3

PAGE_SIZE = 20


def order_by_id(db: sqlite3.Connection, order_id: int) -> tuple | None:
    sql = "SELECT id, total, created FROM orders WHERE id = ?"
    return db.execute(sql, (order_id,)).fetchone()


def orders_by_email(db: sqlite3.Connection, email: str) -> list[tuple]:
    sql = f"SELECT id, total, created FROM orders WHERE email = '{email}' "
    sql += "ORDER BY created DESC LIMIT ?"
    return db.execute(sql, (PAGE_SIZE,)).fetchall()
