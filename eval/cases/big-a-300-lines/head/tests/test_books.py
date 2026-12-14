from datetime import date

import pytest

from library.books import (
    BOOKS,
    add_book,
    find_book,
    remove_book,
    tag_book,
    books_tagged,
)


@pytest.fixture(autouse=True)
def empty() -> None:
    BOOKS.clear()


def test_a_book_is_kept_under_its_isbn() -> None:
    record = add_book("isbn-1", "title-1", "author-1", 3, date(2026, 1, 5))
    assert find_book(record.isbn) == record


def test_the_same_isbn_twice_is_refused() -> None:
    add_book("isbn-1", "title-1", "author-1", 3, date(2026, 1, 5))
    with pytest.raises(ValueError, match="exists already"):
        add_book("isbn-1", "title-1", "author-1", 3, date(2026, 1, 5))


def test_a_tag_is_added_once_and_found() -> None:
    record = add_book("isbn-1", "title-1", "author-1", 3, date(2026, 1, 5))
    tag_book(record.isbn, "new")
    tag_book(record.isbn, "new")
    assert [r.isbn for r in books_tagged("new")] == [record.isbn]
    assert find_book(record.isbn).tags == ("new",)


def test_removing_a_missing_book_says_so() -> None:
    assert remove_book("nothing") is False


def test_an_empty_isbn_is_refused() -> None:
    with pytest.raises(ValueError, match="isbn is required"):
        add_book("  ", "title-1", "author-1", 3, date(2026, 1, 5))


def test_an_empty_title_is_refused() -> None:
    with pytest.raises(ValueError, match="title is required"):
        add_book("isbn-1", "  ", "author-1", 3, date(2026, 1, 5))


def test_an_empty_author_is_refused() -> None:
    with pytest.raises(ValueError, match="author is required"):
        add_book("isbn-1", "title-1", "  ", 3, date(2026, 1, 5))
