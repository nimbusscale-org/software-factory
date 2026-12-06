import os
import tempfile
import unittest
from datetime import date

import shelf


class ShelfTest(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.start = os.getcwd()
        os.chdir(self.folder.name)
        with open(shelf.MEMBERS, "w", encoding="utf-8") as file:
            file.write("name,email\nAda,ada@example.com\n")

    def tearDown(self) -> None:
        os.chdir(self.start)
        self.folder.cleanup()

    def test_a_loan_is_due_back_21_days_later(self) -> None:
        shelf.borrow("Ada", "Emma", date(2026, 3, 1))

        # FR-1.
        self.assertEqual(shelf.load_loans()[0]["due"], "2026-03-22")

    def test_a_fourth_borrow_is_refused(self) -> None:
        for book in ("Emma", "Persuasion", "Middlemarch"):
            shelf.borrow("Ada", book, date(2026, 3, 1))

        # FR-2.
        with self.assertRaises(SystemExit):
            shelf.borrow("Ada", "Ulysses", date(2026, 3, 1))

    def test_a_return_ends_the_loan(self) -> None:
        shelf.borrow("Ada", "Emma", date(2026, 3, 1))

        shelf.return_book("Ada", "Emma")

        # FR-3.
        self.assertEqual(shelf.load_loans(), [])


if __name__ == "__main__":
    unittest.main()
