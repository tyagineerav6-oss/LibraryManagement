"""Core logic of the Library Book Fine & Inventory Management System.

All data is kept in three nested dictionaries:

    books[isbn][field]           -> one book (title, author, copies)
    members[member_id][field]    -> one member (name, department)
    transactions[txn_id][field]  -> one borrowing record (issue, due, return, fine)

A transaction whose return_date is None is a book that is still out on loan.
Every transaction is also one line in that member's borrowing history.
"""

from datetime import datetime, timedelta

from library import config, storage


class LibraryError(Exception):
    """Raised when an action breaks a library rule, for example when no copies are free."""


def start_of_day(moment):
    """Remove the time part so that dates are compared by day only."""
    return moment.replace(hour=0, minute=0, second=0, microsecond=0)


def days_late(due_date, checked_on):
    """Whole days between the due date and the date being checked (0 if not late)."""
    return max(0, (start_of_day(checked_on) - due_date).days)


def calculate_fine(due_date, checked_on):
    """Fine in Rs for a book that is returned (or still out) on checked_on."""
    return round(days_late(due_date, checked_on) * config.FINE_PER_DAY, 2)


class LibraryManager:
    """Holds the library data and performs every library operation."""

    def __init__(self, books=None, members=None, transactions=None):
        self.books = books if books is not None else {}
        self.members = members if members is not None else {}
        self.transactions = transactions if transactions is not None else {}

    # ---------- saving and loading ----------

    @classmethod
    def load(cls):
        """Create a manager filled with the data from the CSV files."""
        return cls(*storage.load_all())

    def save(self):
        """Write all data back to the CSV files."""
        storage.save_all(self.books, self.members, self.transactions)

    # ---------- books and stock ----------

    def get_book(self, isbn):
        """Return the book dictionary for an ISBN, or raise LibraryError."""
        if isbn not in self.books:
            raise LibraryError(f"No book found with ISBN {isbn}.")
        return self.books[isbn]

    def add_book(self, isbn, title, author, category, copies=1):
        """Add a new title to the catalogue with the given number of copies."""
        isbn = isbn.strip()
        if not isbn:
            raise LibraryError("ISBN cannot be empty.")
        if not title.strip():
            raise LibraryError("Title cannot be empty.")
        if isbn in self.books:
            raise LibraryError("This ISBN already exists. Use 'add copies' instead.")
        if copies < 1:
            raise LibraryError("A book must have at least one copy.")

        self.books[isbn] = {
            "title": title.strip(),
            "author": author.strip(),
            "category": category.strip() or "Uncategorised",
            "total_copies": copies,
            "available_copies": copies,
        }

    def add_copies(self, isbn, copies):
        """Add new copies of a book that is already in the catalogue."""
        book = self.get_book(isbn)
        if copies < 1:
            raise LibraryError("Number of copies must be at least 1.")
        book["total_copies"] += copies
        book["available_copies"] += copies

    def remove_copies(self, isbn, copies):
        """Remove lost or damaged copies. Only copies that are on the shelf can be removed."""
        book = self.get_book(isbn)
        if copies < 1 or copies > book["available_copies"]:
            raise LibraryError(f"Only {book['available_copies']} free copy(ies) can be removed.")
        book["total_copies"] -= copies
        book["available_copies"] -= copies

    def search_books(self, keyword):
        """Return (isbn, book) pairs whose title, author or category contains the keyword."""
        keyword = keyword.strip().lower()
        results = []
        for isbn, book in sorted(self.books.items()):
            searchable = f"{book['title']} {book['author']} {book['category']}".lower()
            if keyword in searchable:
                results.append((isbn, book))
        return results

    # ---------- members ----------

    def get_member(self, member_id):
        """Return the member dictionary for an ID, or raise LibraryError."""
        if member_id not in self.members:
            raise LibraryError(f"No member found with ID {member_id}.")
        return self.members[member_id]

    def register_member(self, member_id, name, department):
        """Register a new member. Member IDs must be unique."""
        member_id = member_id.strip()
        if not member_id:
            raise LibraryError("Member ID cannot be empty.")
        if not name.strip():
            raise LibraryError("Member name cannot be empty.")
        if member_id in self.members:
            raise LibraryError(f"Member ID {member_id} is already registered.")

        self.members[member_id] = {"name": name.strip(), "department": department.strip()}

    # ---------- issuing and returning ----------

    def issue_book(self, member_id, isbn, today=None):
        """Lend a book to a member. Returns the new transaction ID."""
        today = start_of_day(today or datetime.now())
        self.get_member(member_id)
        book = self.get_book(isbn)

        held = self.active_loans(member_id=member_id)
        if len(held) >= config.MAX_BOOKS_PER_MEMBER:
            raise LibraryError(
                f"Member already holds {len(held)} books (limit is {config.MAX_BOOKS_PER_MEMBER})."
            )
        if any(txn["isbn"] == isbn for _, txn in held):
            raise LibraryError("This member already has a copy of this book on loan.")
        if book["available_copies"] < 1:
            raise LibraryError(f"No free copies of '{book['title']}' are available right now.")

        book["available_copies"] -= 1
        txn_id = self._next_transaction_id()
        self.transactions[txn_id] = {
            "member_id": member_id,
            "isbn": isbn,
            "issue_date": today,
            "due_date": today + timedelta(days=config.LOAN_PERIOD_DAYS),
            "return_date": None,
            "fine": 0.0,
        }
        return txn_id

    def return_book(self, member_id, isbn, today=None):
        """Take a book back and work out the fine. Returns the fine (0.0 if on time)."""
        today = start_of_day(today or datetime.now())
        self.get_member(member_id)
        self.get_book(isbn)

        matches = [(txn_id, txn) for txn_id, txn in self.active_loans(member_id=member_id)
                   if txn["isbn"] == isbn]
        if not matches:
            raise LibraryError("This member does not have that book on loan.")

        _, txn = matches[0]
        txn["return_date"] = today
        txn["fine"] = calculate_fine(txn["due_date"], today)
        self.books[isbn]["available_copies"] += 1
        return txn["fine"]

    # ---------- queries ----------

    def active_loans(self, member_id=None):
        """(txn_id, transaction) pairs for books still out, oldest first.

        If member_id is given, only that member's loans are returned.
        """
        loans = []
        for txn_id, txn in sorted(self.transactions.items()):
            if txn["return_date"] is not None:
                continue
            if member_id is None or txn["member_id"] == member_id:
                loans.append((txn_id, txn))
        return loans

    def overdue_loans(self, today=None):
        """(txn_id, transaction) pairs for books that are still out after their due date."""
        today = start_of_day(today or datetime.now())
        return [(txn_id, txn) for txn_id, txn in self.active_loans() if today > txn["due_date"]]

    def history_for_member(self, member_id):
        """Every transaction (returned or not) for one member, in date order."""
        self.get_member(member_id)
        return [(txn_id, txn) for txn_id, txn in sorted(self.transactions.items())
                if txn["member_id"] == member_id]

    def _next_transaction_id(self):
        """Create the next ID in the sequence T0001, T0002, ..."""
        highest = max((int(txn_id[1:]) for txn_id in self.transactions), default=0)
        return f"T{highest + 1:04d}"
