## Why

Members ask the assistant which rooms are free before they book, and they want the biggest room
that's free. The office also wants to stop bookings made far ahead.

## Do

1. Add a `free_rooms` tool in `tools.py` that lists the rooms free for a time slot, with their
   seats, largest room first.
2. Have `book_room` refuse a booking that starts too far ahead.

## Acceptance criteria

- **FR-5.** The app shall show the rooms that no booking holds for a time slot.
- **FR-6.** The app shall accept a booking only if it starts at most 30 days ahead.
