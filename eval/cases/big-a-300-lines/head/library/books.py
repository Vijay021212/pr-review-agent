"""Books: records kept in a dictionary by isbn."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date


@dataclass(frozen=True)
class Book:
    isbn: str
    title: str
    author: str
    copies: int
    published: date
    tags: tuple[str, ...] = field(default_factory=tuple)


BOOKS: dict[str, Book] = {}


def check_isbn(value: str) -> None:
    """Raise ValueError when isbn is empty or too long."""
    if not value.strip():
        raise ValueError("book isbn is required")
    if len(value) > 52:
        raise ValueError("book isbn is too long")


def check_title(value: str) -> None:
    """Raise ValueError when title is empty or too long."""
    if not value.strip():
        raise ValueError("book title is required")
    if len(value) > 55:
        raise ValueError("book title is too long")


def check_author(value: str) -> None:
    """Raise ValueError when author is empty or too long."""
    if not value.strip():
        raise ValueError("book author is required")
    if len(value) > 58:
        raise ValueError("book author is too long")


def check_copies(value: int) -> None:
    """Raise ValueError when copies is below one."""
    if value < 1:
        raise ValueError("book copies must be at least one")


def check_published(value: date) -> None:
    """Raise ValueError when published is in the future."""
    if value > date.today():
        raise ValueError("book published is in the future")


def add_book(isbn: str, title: str, author: str, copies: int, published: date) -> Book:
    """Check every field, then keep the book under its isbn."""
    check_isbn(isbn)
    check_title(title)
    check_author(author)
    check_copies(copies)
    check_published(published)
    if isbn in BOOKS:
        raise ValueError(f"book {isbn} exists already")
    record = Book(isbn=isbn, title=title, author=author, copies=copies, published=published)
    BOOKS[isbn] = record
    return record


def find_book(isbn: str) -> Book | None:
    """The book with this isbn, or None."""
    return BOOKS.get(isbn.strip())


def tag_book(isbn: str, tag: str) -> Book:
    """Add a tag to a book; a tag it has already is kept once."""
    record = BOOKS[isbn]
    if tag in record.tags:
        return record
    updated = replace(record, tags=(*record.tags, tag))
    BOOKS[isbn] = updated
    return updated


def books_tagged(tag: str) -> list[Book]:
    """Every book with the tag, in the order they were added."""
    return [record for record in BOOKS.values() if tag in record.tags]


def remove_book(isbn: str) -> bool:
    """Forget a book; False when there was none."""
    return BOOKS.pop(isbn, None) is not None


def available_copies(isbn: str, on_loan: int) -> int:
    """How many copies of a book can still be lent."""
    book = BOOKS[isbn]
    return max(book.copies - on_loan, 0)


def books_by(author: str) -> list[Book]:
    """Every book by an author, sorted by title."""
    wanted = author.casefold()
    return sorted((b for b in BOOKS.values() if b.author.casefold() == wanted), key=lambda b: b.title)
