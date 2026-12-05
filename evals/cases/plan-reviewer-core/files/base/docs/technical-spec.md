# Technical spec

The technical spec of the shelf app: how it's built.

## Files

**TD-1.** The loans are in `loans.csv`, with the columns `member`, `book` and `due`, and nothing
else.

*Why:* the volunteer opens it in a spreadsheet to check the shelf, so it holds only what they read.

**TD-2.** The members are in `members.csv`, with the columns `name` and `email`. The volunteer
types each row by hand.

*Why:* the club's member list is a sheet the volunteer keeps, and this copies it.

## Running

**TD-3.** The app uses only Python's standard library.

*Why:* the shelf's laptop is old, and the volunteer installs nothing on it.

**TD-4.** The app runs only when the volunteer runs one of its commands. It has no server and no
scheduled job.

*Why:* the laptop is off for most of the week.
