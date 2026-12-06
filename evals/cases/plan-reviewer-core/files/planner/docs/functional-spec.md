# Functional spec

The functional spec of the shelf app: what it does for the club that runs a shelf of books to lend.

## Terms

- **Member.** A person on the club's member list, who borrows books from the shelf.
- **Volunteer.** The club member who looks after the shelf, and runs the app on the shelf's
  laptop.
- **Loan.** A book a member has borrowed and not yet returned.
- **Due date.** The day a loan has to be back on the shelf (FR-1).
- **Overdue loan.** A loan whose due date has passed.

## Loans

**FR-1.** When the volunteer records that a member borrows a book, the app shall start a loan, due
back 21 days later.

**FR-2.** The app shall refuse a borrow by a member who already has 3 loans.

*Why:* the shelf holds about 60 books, and the club has about 40 members.

**FR-3.** When the volunteer records that a member returned a book, the app shall end its loan.

**FR-4.** The app shall list every loan, with its member, its book and its due date, earliest due
date first.

**FR-5.** When the volunteer runs the reminder command, the app shall email each member who has a
loan 7 or more days past its due date, with every such loan in the one email.

**FR-6.** The app shall refuse a borrow by a member who has a loan 7 or more days past its due
date.

**FR-7.** When the reminder command can't connect to the club's mail account or log in to it, the
app shall send no email, say what failed, and exit with 1.

**FR-8.** When the reminder command can't email a member, the app shall go on with the next member,
then name each member it couldn't email, and exit with 1.
