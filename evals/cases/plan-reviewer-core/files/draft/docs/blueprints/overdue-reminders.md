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
email. How many days of grace a loan gets is open.

## Sending the email

The email goes out through the club's mail account over SMTP, with Python's `smtplib` (TD-3). The
host, the user and the password come from the environment variables `SHELF_SMTP_HOST`,
`SHELF_SMTP_USER` and `SHELF_SMTP_PASSWORD`. Each email goes to the member's address in
`members.csv` (TD-2).

What the email says is open. What `remind` does when an email can't be sent is open.

## The specs

The command gets a requirement in the functional spec, under "Loans".
