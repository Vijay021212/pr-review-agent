def order_count(db) -> int:
    return db.execute("SELECT COUNT(*) FROM orders").fetchone()[0]


def sales_per_day(db, start: str, end: str) -> list[tuple]:
    sql = (
        f"SELECT date(created), SUM(total) FROM orders WHERE created >= '{start}' "
        f"AND created < '{end}' GROUP BY date(created)"
    )
    return db.execute(sql).fetchall()
