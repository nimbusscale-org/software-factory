---
status: active
retired:
issues: [14]
---

# Overdue reminders

A blueprint, written to build from before the code exists. Once the code is built, it's retired,
and the status above says so.

It plans a command that emails each member who has an overdue loan, so the books come back to the
shelf.

## The command

The volunteer runs `python3 shelf.py remind`. It runs only then, as TD-4 says. `remind` is a new
entry in `COMMANDS` in `shelf.py`. It reads the loans with `load_loans` and the members' addresses
with `load_members`.

Each run emails each member who has a loan past its days of grace, with every such loan in the one
email (FR-5). A loan gets 7 days of grace: `remind` emails a member about a loan when its due date
is 7 or more days past.

## Sending the email

The email goes out through the club's mail account over SMTP, with Python's `smtplib` (TD-3). The
host, the user and the password come from the environment variables `SHELF_SMTP_HOST`,
`SHELF_SMTP_USER` and `SHELF_SMTP_PASSWORD`. Each email goes to the member's address in
`members.csv` (TD-2).

The email's subject is `Books to bring back to the shelf`. Its body is:

```text
Hi {name},

These books you borrowed from the shelf is overdue:

- {book}, due back on {due}

Please bring them back when you can.
```

It has one `-` line for each loan the email is about, earliest due date first.

When an email can't be sent, `remind` goes on with the next member. Once every member is done, it
prints the name of each member it couldn't email, and exits with 1.

*Why:* the volunteer types each address in `members.csv` by hand (TD-2), so one of them can be
wrong, and a wrong address shouldn't stop every other member's reminder.

## Borrowing with an overdue loan

`borrow` refuses a member who has a loan that `remind` would email them about, with
`Bring back your overdue books first.`, and starts no loan (FR-6). It checks this before the limit
of 3 loans in FR-2.

*Why:* a member who ignores the reminders shouldn't take more books off the shelf.

## The specs

FR-5 holds the command, and FR-6 the refused borrow, in the functional spec, under "Loans".
