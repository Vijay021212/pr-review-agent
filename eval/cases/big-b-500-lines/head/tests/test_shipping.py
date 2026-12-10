from datetime import date

from warehouse.shipping import due_date, shipping_cost


def test_standard_shipping_is_free_from_fifty() -> None:
    assert shipping_cost(5000, 1, "standard") == 0
    assert shipping_cost(4999, 1, "standard") == 499


def test_heavy_parcels_cost_more() -> None:
    assert shipping_cost(1000, 4, "express") == 1299 + 2 * 150


def test_express_arrives_in_two_days() -> None:
    assert due_date(date(2026, 3, 2), "express") == date(2026, 3, 4)
