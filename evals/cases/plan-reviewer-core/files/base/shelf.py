"""The book shelf's app. Run it as `python3 shelf.py <command> [arguments]`."""

import csv
import sys
from datetime import date, timedelta

LOANS = "loans.csv"
MEMBERS = "members.csv"
LOAN_DAYS = 21
MAX_LOANS = 3


def load_loans() -> list[dict[str, str]]:
    try:
        with open(LOANS, newline="", encoding="utf-8") as file:
            return list(csv.DictReader(file))
    except FileNotFoundError:
        return []


def save_loans(loans: list[dict[str, str]]) -> None:
    with open(LOANS, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["member", "book", "due"])
        writer.writeheader()
        writer.writerows(loans)


def load_members() -> dict[str, str]:
    """Each member's email address, by name."""
    with open(MEMBERS, newline="", encoding="utf-8") as file:
        return {row["name"]: row["email"] for row in csv.DictReader(file)}


def borrow(member: str, book: str, today: date) -> str:
    if member not in load_members():
        raise SystemExit(f"{member} isn't a member.")
    loans = load_loans()
    if sum(1 for loan in loans if loan["member"] == member) >= MAX_LOANS:
        raise SystemExit(f"{member} already has {MAX_LOANS} books.")
    due = today + timedelta(days=LOAN_DAYS)
    loans.append({"member": member, "book": book, "due": due.isoformat()})
    save_loans(loans)
    return f"{book} is due back on {due.isoformat()}."


def return_book(member: str, book: str) -> str:
    loans = load_loans()
    kept = [loan for loan in loans if (loan["member"], loan["book"]) != (member, book)]
    if len(kept) == len(loans):
        raise SystemExit(f"{member} hasn't borrowed {book}.")
    save_loans(kept)
    return f"{book} is back on the shelf."


def list_loans() -> str:
    loans = sorted(load_loans(), key=lambda loan: loan["due"])
    return "\n".join(f"{loan['due']}  {loan['member']}  {loan['book']}" for loan in loans)


# Each command's number of arguments, and what it runs.
COMMANDS = {
    "borrow": (2, lambda args: borrow(args[0], args[1], date.today())),
    "return": (2, lambda args: return_book(args[0], args[1])),
    "loans": (0, lambda args: list_loans()),
}


def main(argv: list[str]) -> None:
    if not argv or argv[0] not in COMMANDS:
        raise SystemExit(f"Commands: {', '.join(COMMANDS)}")
    count, run = COMMANDS[argv[0]]
    if len(argv) - 1 != count:
        raise SystemExit(f"{argv[0]} takes {count} arguments.")
    print(run(argv[1:]))


if __name__ == "__main__":
    main(sys.argv[1:])
