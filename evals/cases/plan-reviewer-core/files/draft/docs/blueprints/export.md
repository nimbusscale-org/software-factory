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

- `python3 app.py --role <role> --name <name> export <file>` writes the member's bookings to
  `<file>`.
- The file holds the header row `room,day,start,end`, then one row for each booking, sorted by
  start, earliest first. Each time is in the form FR-4 gives.
- An export holds only the member's own bookings.
- The app refuses a guest's export with "Only members can export.", exits with 1, and writes no
  file.
- An export to a file that already exists replaces it.

Add these as requirements to "Bookings" in `docs/functional-spec.md`.

## Open points

- Which of the member's upcoming bookings an export holds: every one, or only the next few weeks.
- Which action in `PERMISSIONS` the `export` command needs.
- How the export writes the file.
