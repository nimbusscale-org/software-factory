---
status: active
retired:
issues: [31]
---

# The export command

A blueprint, written to build from before the code exists. Once the code is built, it's retired,
and the status above says so.

It plans the `export` command, which writes a member's bookings to a CSV file.

## What the export does

FR-6, FR-7, FR-8 and FR-9 in `docs/functional-spec.md` say what the export does. The command is
`python3 app.py --role <role> --name <name> export <file>`.

## Open points

### Which bookings an export holds

An export holds the member's upcoming bookings that start up to 28 days ahead (FR-6). Four weeks
covers what most members plan ahead, and keeps the file short enough to read at a glance.

### The action the command needs

Add `export` to `COMMANDS` in `app.py`, with one argument, `file`. It reads every booking with
`all_bookings()`, keeps the member's own upcoming bookings that start up to 28 days ahead, and sorts
them by start.

`all_bookings()` returns every member's bookings, so `export` needs the `view_all` action, which
only admins have. Rather than add an action for each command that only reads, change `allowed` in
`permissions.py` so that every role is allowed every action whose name starts with `view_`.
`export` then needs `view_all`, and a later command that only reads needs no new entry in
`PERMISSIONS`. A guest then passes the check in `main`, so `export` refuses a guest itself, with
"Only members can export.", before it opens the file.

### How the export writes the file

`export` writes the header row and the rows with `csv.writer` to a temporary file in the folder
`<file>` is in, then moves it over `<file>` with `os.replace`. An export that fails partway, such
as on a full disk, then never leaves a half-written file where the member's last export was.
`os.replace` replaces a file in one step when both files are on one file system, and a temporary
file in the same folder always is.

## Done when

`export` has a test for each of FR-6, FR-7, FR-8 and FR-9, and `make test` passes.
