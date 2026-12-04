"""Reports built from the library data.

Several reports return nested dictionaries so that the caller can drill down
from a summary (category or member) into its details (book or loan).
"""

from datetime import datetime

from library import config
from library.manager import calculate_fine, days_late, start_of_day


def borrow_counts_by_category(library):
    """Nested dictionary: {category: {isbn: number_of_times_borrowed}}.

    Every transaction counts, whether the book has been returned or not.
    """
    counts = {}
    for txn in library.transactions.values():
        category = library.books[txn["isbn"]]["category"]
        per_book = counts.setdefault(category, {})
        per_book[txn["isbn"]] = per_book.get(txn["isbn"], 0) + 1
    return counts


def most_borrowed_categories(library):
    """List of (category, total_borrows) pairs, most borrowed first."""
    counts = borrow_counts_by_category(library)
    totals = [(category, sum(per_book.values())) for category, per_book in counts.items()]
    return sorted(totals, key=lambda item: item[1], reverse=True)


def overdue_borrowers(library, today=None):
    """Nested dictionary of members with overdue books, largest total fine first.

    {member_id: {"name": str, "total_fine": float,
                 "books": [{"title", "due_date", "days_late", "fine"}, ...]}}
    """
    today = start_of_day(today or datetime.now())
    borrowers = {}

    for _, txn in library.overdue_loans(today):
        member_id = txn["member_id"]
        entry = borrowers.setdefault(member_id, {
            "name": library.members[member_id]["name"],
            "total_fine": 0.0,
            "books": [],
        })
        fine = calculate_fine(txn["due_date"], today)
        entry["books"].append({
            "title": library.books[txn["isbn"]]["title"],
            "due_date": txn["due_date"],
            "days_late": days_late(txn["due_date"], today),
            "fine": fine,
        })
        entry["total_fine"] = round(entry["total_fine"] + fine, 2)

    return dict(sorted(borrowers.items(), key=lambda item: item[1]["total_fine"], reverse=True))


def low_stock_books(library):
    """(isbn, book) pairs with at most config.LOW_STOCK_LIMIT free copies (including zero)."""
    return [(isbn, book) for isbn, book in sorted(library.books.items())
            if book["available_copies"] <= config.LOW_STOCK_LIMIT]
