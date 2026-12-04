"""Settings and business rules for the Library Book Fine & Inventory Management System.

Change the values in this file to adjust the loan period, the fine rate and
the other library rules. The rest of the program reads its rules from here.
"""

import os

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(PROJECT_DIR, "data")

BOOKS_FILE = os.path.join(DATA_DIR, "books.csv")
MEMBERS_FILE = os.path.join(DATA_DIR, "members.csv")
TRANSACTIONS_FILE = os.path.join(DATA_DIR, "transactions.csv")

# ---- Business rules ----
LOAN_PERIOD_DAYS = 14        # number of days a member may keep a book
FINE_PER_DAY = 5.00          # fine (Rs) charged for every late day
MAX_BOOKS_PER_MEMBER = 3     # books one member may hold at the same time
LOW_STOCK_LIMIT = 1          # books with this many (or fewer) free copies are "low stock"

# Format of every date stored in the CSV files, e.g. 2026-11-15
DATE_FORMAT = "%Y-%m-%d"
