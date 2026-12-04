## Why

Members keep their bookings in their own calendars and spreadsheets, and copy each one out of
`mine` by hand. An export lets them take every upcoming booking at once.

## Design

Add these to "Bookings" in `docs/functional-spec.md`:

- **FR-6.** A member shall be able to export their upcoming bookings to a CSV file they name. The
  file holds the header row `room,day,start,end`, then one row for each booking, sorted by start,
  earliest first. Each time is in the form FR-4 gives.
- **FR-7.** An export shall hold only the member's own bookings.
- **FR-8.** The app shall refuse a guest's export, say that only members can export, and write no
  file.

The command is `python3 app.py --role <role> --name <name> export <file>`. A refused command exits
with 1 and prints its message on stderr, as the app's other commands do.

## Acceptance criteria

- An export holds the header row, then a row for each of the member's upcoming bookings, with its
  room, day, start time and end time.
- The rows are sorted by start, earliest first.
- An export leaves out other members' bookings.
- A guest's export is refused, with a message that only members can export, and writes no file.
