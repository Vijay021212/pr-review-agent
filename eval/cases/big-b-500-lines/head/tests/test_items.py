from datetime import date

import pytest

from warehouse.items import (
    ITEMS,
    add_item,
    find_item,
    remove_item,
    tag_item,
    items_tagged,
)


@pytest.fixture(autouse=True)
def empty() -> None:
    ITEMS.clear()


def test_a_item_is_kept_under_its_sku() -> None:
    record = add_item("sku-1", "label-1", "shelf-1", 3, date(2026, 1, 5))
    assert find_item(record.sku) == record


def test_the_same_sku_twice_is_refused() -> None:
    add_item("sku-1", "label-1", "shelf-1", 3, date(2026, 1, 5))
    with pytest.raises(ValueError, match="exists already"):
        add_item("sku-1", "label-1", "shelf-1", 3, date(2026, 1, 5))


def test_a_tag_is_added_once_and_found() -> None:
    record = add_item("sku-1", "label-1", "shelf-1", 3, date(2026, 1, 5))
    tag_item(record.sku, "new")
    tag_item(record.sku, "new")
    assert [r.sku for r in items_tagged("new")] == [record.sku]
    assert find_item(record.sku).tags == ("new",)


def test_removing_a_missing_item_says_so() -> None:
    assert remove_item("nothing") is False


def test_an_empty_sku_is_refused() -> None:
    with pytest.raises(ValueError, match="sku is required"):
        add_item("  ", "label-1", "shelf-1", 3, date(2026, 1, 5))


def test_an_empty_label_is_refused() -> None:
    with pytest.raises(ValueError, match="label is required"):
        add_item("sku-1", "  ", "shelf-1", 3, date(2026, 1, 5))


def test_an_empty_shelf_is_refused() -> None:
    with pytest.raises(ValueError, match="shelf is required"):
        add_item("sku-1", "label-1", "  ", 3, date(2026, 1, 5))
