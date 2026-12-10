from datetime import date

import pytest

from warehouse.suppliers import (
    SUPPLIERS,
    add_supplier,
    find_supplier,
    remove_supplier,
    tag_supplier,
    suppliers_tagged,
)


@pytest.fixture(autouse=True)
def empty() -> None:
    SUPPLIERS.clear()


def test_a_supplier_is_kept_under_its_code() -> None:
    record = add_supplier("code-1", "company-1", "contact-1", "country-1", date(2026, 1, 5))
    assert find_supplier(record.code) == record


def test_the_same_code_twice_is_refused() -> None:
    add_supplier("code-1", "company-1", "contact-1", "country-1", date(2026, 1, 5))
    with pytest.raises(ValueError, match="exists already"):
        add_supplier("code-1", "company-1", "contact-1", "country-1", date(2026, 1, 5))


def test_a_tag_is_added_once_and_found() -> None:
    record = add_supplier("code-1", "company-1", "contact-1", "country-1", date(2026, 1, 5))
    tag_supplier(record.code, "new")
    tag_supplier(record.code, "new")
    assert [r.code for r in suppliers_tagged("new")] == [record.code]
    assert find_supplier(record.code).tags == ("new",)


def test_removing_a_missing_supplier_says_so() -> None:
    assert remove_supplier("nothing") is False


def test_an_empty_code_is_refused() -> None:
    with pytest.raises(ValueError, match="code is required"):
        add_supplier("  ", "company-1", "contact-1", "country-1", date(2026, 1, 5))


def test_an_empty_company_is_refused() -> None:
    with pytest.raises(ValueError, match="company is required"):
        add_supplier("code-1", "  ", "contact-1", "country-1", date(2026, 1, 5))


def test_an_empty_contact_is_refused() -> None:
    with pytest.raises(ValueError, match="contact is required"):
        add_supplier("code-1", "company-1", "  ", "country-1", date(2026, 1, 5))


def test_an_empty_country_is_refused() -> None:
    with pytest.raises(ValueError, match="country is required"):
        add_supplier("code-1", "company-1", "contact-1", "  ", date(2026, 1, 5))
