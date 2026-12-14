def order_count(db) -> int:
    return db.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
