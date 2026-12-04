"""Unit tests for the Library Book Fine & Inventory Management System.

Run from the project folder with:

    python -m unittest discover tests -v
"""

import os
import shutil
import tempfile
import unittest
from datetime import datetime

from library import config, reports, storage
from library.manager import LibraryError, LibraryManager, calculate_fine, days_late


def d(text):
    """Shortcut: 'YYYY-MM-DD' -> datetime at midnight."""
    return datetime.strptime(text, config.DATE_FORMAT)


class LibraryTestCase(unittest.TestCase):
    """Creates a small library in memory before every test."""

    def setUp(self):
        self.lib = LibraryManager()
        self.lib.add_book("111", "Python Basics", "A. Author", "Computer Science", copies=2)
        self.lib.add_book("222", "Circuit Theory", "B. Writer", "Electronics", copies=1)
        self.lib.add_book("333", "Calculus", "C. Teacher", "Mathematics", copies=3)
        self.lib.register_member("M1", "Asha", "CSE")
        self.lib.register_member("M2", "Bilal", "ECE")


class CatalogueTests(LibraryTestCase):
    def test_add_book_sets_total_and_available_copies(self):
        self.assertEqual(self.lib.books["111"]["total_copies"], 2)
        self.assertEqual(self.lib.books["111"]["available_copies"], 2)

    def test_duplicate_isbn_is_rejected(self):
        with self.assertRaises(LibraryError):
            self.lib.add_book("111", "Another Title", "X", "Y", copies=1)

    def test_add_copies_increases_total_and_available(self):
        self.lib.add_copies("333", 2)
        self.assertEqual(self.lib.books["333"]["total_copies"], 5)
        self.assertEqual(self.lib.books["333"]["available_copies"], 5)

    def test_remove_copies_only_removes_free_copies(self):
        self.lib.issue_book("M1", "222", today=d("2026-11-01"))
        with self.assertRaises(LibraryError):
            self.lib.remove_copies("222", 1)
        self.lib.remove_copies("333", 1)
        self.assertEqual(self.lib.books["333"]["total_copies"], 2)
        self.assertEqual(self.lib.books["333"]["available_copies"], 2)

    def test_search_matches_title_author_or_category(self):
        self.assertEqual([isbn for isbn, _ in self.lib.search_books("python")], ["111"])
        self.assertEqual([isbn for isbn, _ in self.lib.search_books("ELECTRONICS")], ["222"])
        self.assertEqual(len(self.lib.search_books("")), 3)

    def test_unknown_isbn_raises_error(self):
        with self.assertRaises(LibraryError):
            self.lib.get_book("999")


class MemberTests(LibraryTestCase):
    def test_duplicate_member_id_is_rejected(self):
        with self.assertRaises(LibraryError):
            self.lib.register_member("M1", "Someone Else", "Other")

    def test_unknown_member_cannot_borrow(self):
        with self.assertRaises(LibraryError):
            self.lib.issue_book("M404", "111", today=d("2026-11-01"))


class IssueAndReturnTests(LibraryTestCase):
    def test_issue_reduces_free_copies_and_sets_due_date(self):
        txn_id = self.lib.issue_book("M1", "111", today=d("2026-11-01"))
        self.assertEqual(self.lib.books["111"]["available_copies"], 1)
        txn = self.lib.transactions[txn_id]
        self.assertEqual(txn["due_date"], d("2026-11-15"))  # 14-day loan period
        self.assertIsNone(txn["return_date"])

    def test_cannot_issue_when_no_copies_are_free(self):
        self.lib.issue_book("M1", "222", today=d("2026-11-01"))
        with self.assertRaises(LibraryError):
            self.lib.issue_book("M2", "222", today=d("2026-11-01"))

    def test_member_borrowing_limit_is_enforced(self):
        self.lib.add_book("444", "Extra Book", "D. Writer", "Fiction", copies=1)
        for isbn in ["111", "222", "333"]:
            self.lib.issue_book("M1", isbn, today=d("2026-11-01"))
        with self.assertRaises(LibraryError):
            self.lib.issue_book("M1", "444", today=d("2026-11-01"))

    def test_same_book_cannot_be_held_twice(self):
        self.lib.issue_book("M1", "111", today=d("2026-11-01"))
        with self.assertRaises(LibraryError):
            self.lib.issue_book("M1", "111", today=d("2026-11-02"))

    def test_on_time_return_gives_no_fine_and_restores_copy(self):
        self.lib.issue_book("M1", "111", today=d("2026-11-01"))
        fine = self.lib.return_book("M1", "111", today=d("2026-11-10"))
        self.assertEqual(fine, 0.0)
        self.assertEqual(self.lib.books["111"]["available_copies"], 2)

    def test_late_return_is_charged_per_day(self):
        self.lib.issue_book("M1", "111", today=d("2026-11-01"))  # due 2026-11-15
        fine = self.lib.return_book("M1", "111", today=d("2026-11-20"))  # 5 days late
        self.assertEqual(fine, 5 * config.FINE_PER_DAY)
        self.assertEqual(next(iter(self.lib.transactions.values()))["fine"], fine)

    def test_returning_a_book_that_is_not_on_loan_fails(self):
        with self.assertRaises(LibraryError):
            self.lib.return_book("M1", "111", today=d("2026-11-20"))


class FineCalculationTests(unittest.TestCase):
    def test_no_fine_on_the_due_date(self):
        self.assertEqual(calculate_fine(d("2026-11-15"), d("2026-11-15")), 0.0)

    def test_fine_grows_with_each_late_day(self):
        self.assertEqual(calculate_fine(d("2026-11-15"), d("2026-11-18")), 3 * config.FINE_PER_DAY)

    def test_time_of_day_is_ignored_when_counting_days(self):
        self.assertEqual(days_late(d("2026-11-15"), datetime(2026, 11, 15, 23, 59)), 0)

    def test_returned_early_is_not_negative(self):
        self.assertEqual(days_late(d("2026-11-15"), d("2026-11-01")), 0)


class OverdueTests(LibraryTestCase):
    def setUp(self):
        super().setUp()
        self.lib.issue_book("M1", "111", today=d("2026-11-01"))  # due 2026-11-15
        self.lib.issue_book("M2", "333", today=d("2026-11-10"))  # due 2026-11-24

    def test_overdue_list_depends_on_the_date(self):
        self.assertEqual(len(self.lib.overdue_loans(today=d("2026-11-15"))), 0)
        self.assertEqual(len(self.lib.overdue_loans(today=d("2026-11-20"))), 1)
        self.assertEqual(len(self.lib.overdue_loans(today=d("2026-12-02"))), 2)

    def test_overdue_report_totals_and_order(self):
        report = reports.overdue_borrowers(self.lib, today=d("2026-12-02"))
        self.assertEqual(report["M1"]["total_fine"], 17 * config.FINE_PER_DAY)  # 17 days late
        self.assertEqual(report["M2"]["total_fine"], 8 * config.FINE_PER_DAY)   # 8 days late
        self.assertEqual(list(report.keys()), ["M1", "M2"])  # largest fine first


class ReportTests(LibraryTestCase):
    def test_most_borrowed_categories_are_ranked(self):
        self.lib.issue_book("M1", "111", today=d("2026-11-01"))
        self.lib.return_book("M1", "111", today=d("2026-11-03"))
        self.lib.issue_book("M2", "111", today=d("2026-11-04"))
        self.lib.issue_book("M1", "333", today=d("2026-11-05"))
        ranking = reports.most_borrowed_categories(self.lib)
        self.assertEqual(ranking[0], ("Computer Science", 2))
        self.assertEqual(ranking[1], ("Mathematics", 1))

    def test_borrow_counts_are_nested_by_category_then_isbn(self):
        self.lib.issue_book("M1", "111", today=d("2026-11-01"))
        counts = reports.borrow_counts_by_category(self.lib)
        self.assertEqual(counts, {"Computer Science": {"111": 1}})

    def test_low_stock_report_includes_single_copy_and_out_of_stock(self):
        self.lib.issue_book("M1", "222", today=d("2026-11-01"))  # its only copy is now out
        isbns = [isbn for isbn, _ in reports.low_stock_books(self.lib)]
        self.assertIn("222", isbns)
        self.assertNotIn("333", isbns)


class StorageTests(unittest.TestCase):
    def test_save_then_load_gives_identical_data(self):
        lib = LibraryManager()
        lib.add_book("111", "Python Basics", "A. Author", "Computer Science", copies=2)
        lib.register_member("M1", "Asha", "CSE")
        lib.issue_book("M1", "111", today=d("2026-11-01"))
        lib.return_book("M1", "111", today=d("2026-11-20"))

        folder = tempfile.mkdtemp()
        try:
            paths = [os.path.join(folder, name)
                     for name in ("books.csv", "members.csv", "transactions.csv")]
            storage.save_all(lib.books, lib.members, lib.transactions, *paths)
            books, members, transactions = storage.load_all(*paths)
        finally:
            shutil.rmtree(folder)

        self.assertEqual(books, lib.books)
        self.assertEqual(members, lib.members)
        self.assertEqual(transactions, lib.transactions)


class SampleDataTests(unittest.TestCase):
    def test_sample_data_stock_matches_active_loans(self):
        books, members, transactions = storage.load_all()
        for isbn, book in books.items():
            on_loan = sum(1 for txn in transactions.values()
                          if txn["isbn"] == isbn and txn["return_date"] is None)
            self.assertEqual(book["total_copies"], book["available_copies"] + on_loan, isbn)

    def test_sample_data_references_are_valid(self):
        books, members, transactions = storage.load_all()
        for txn in transactions.values():
            self.assertIn(txn["member_id"], members)
            self.assertIn(txn["isbn"], books)


if __name__ == "__main__":
    unittest.main()
