"""Reads and writes the three CSV data files.

The CSV files hold plain text. This module converts each row into the nested
dictionaries used by LibraryManager (numbers become int/float and dates become
datetime objects) and converts them back again when saving.
"""

import csv
import os
from datetime import datetime

from library import config

BOOK_FIELDS = ["isbn", "title", "author", "category", "total_copies", "available_copies"]
MEMBER_FIELDS = ["member_id", "name", "department"]
TRANSACTION_FIELDS = ["txn_id", "member_id", "isbn", "issue_date", "due_date", "return_date", "fine"]


def _read_rows(path):
    """Return the rows of a CSV file as a list of dictionaries (empty list if the file is missing)."""
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as csv_file:
        return list(csv.DictReader(csv_file))


def _write_rows(path, fieldnames, rows):
    """Write a list of dictionaries to a CSV file with a header line."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _to_datetime(text):
    """'2026-11-15' -> datetime(2026, 11, 15). Empty text -> None."""
    return datetime.strptime(text, config.DATE_FORMAT) if text else None


def _to_text(value):
    """datetime -> '2026-11-15'. None -> empty text."""
    return value.strftime(config.DATE_FORMAT) if value else ""


def load_all(books_file=config.BOOKS_FILE,
             members_file=config.MEMBERS_FILE,
             transactions_file=config.TRANSACTIONS_FILE):
    """Load all data and return (books, members, transactions) as nested dictionaries."""
    books = {}
    for row in _read_rows(books_file):
        books[row["isbn"]] = {
            "title": row["title"],
            "author": row["author"],
            "category": row["category"],
            "total_copies": int(row["total_copies"]),
            "available_copies": int(row["available_copies"]),
        }

    members = {}
    for row in _read_rows(members_file):
        members[row["member_id"]] = {
            "name": row["name"],
            "department": row["department"],
        }

    transactions = {}
    for row in _read_rows(transactions_file):
        transactions[row["txn_id"]] = {
            "member_id": row["member_id"],
            "isbn": row["isbn"],
            "issue_date": _to_datetime(row["issue_date"]),
            "due_date": _to_datetime(row["due_date"]),
            "return_date": _to_datetime(row["return_date"]),
            "fine": float(row["fine"] or 0),
        }

    return books, members, transactions


def save_all(books, members, transactions,
             books_file=config.BOOKS_FILE,
             members_file=config.MEMBERS_FILE,
             transactions_file=config.TRANSACTIONS_FILE):
    """Write the nested dictionaries back to the three CSV files."""
    book_rows = [{"isbn": isbn, **book} for isbn, book in sorted(books.items())]
    _write_rows(books_file, BOOK_FIELDS, book_rows)

    member_rows = [{"member_id": member_id, **member} for member_id, member in sorted(members.items())]
    _write_rows(members_file, MEMBER_FIELDS, member_rows)

    transaction_rows = []
    for txn_id, txn in sorted(transactions.items()):
        transaction_rows.append({
            "txn_id": txn_id,
            "member_id": txn["member_id"],
            "isbn": txn["isbn"],
            "issue_date": _to_text(txn["issue_date"]),
            "due_date": _to_text(txn["due_date"]),
            "return_date": _to_text(txn["return_date"]),
            "fine": f"{txn['fine']:.2f}",
        })
    _write_rows(transactions_file, TRANSACTION_FIELDS, transaction_rows)
