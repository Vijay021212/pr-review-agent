def orders_of(db, customer_id: int) -> list[tuple]:
    sql = "SELECT id, total FROM orders WHERE customer_id = ?"
    return db.execute(sql, (customer_id,)).fetchall()
