## Why

Members ask the assistant which rooms are free before they book, and when their next booking is.

## Do

1. Add a `free_rooms` tool in `tools.py` that lists the rooms free for a time slot, with their
   seats, the room with the most seats first.
2. Add a `next_booking` tool in `tools.py` that gives a member's next booking that hasn't started
   yet.

## Acceptance criteria

- **FR-4.** The app shall show the rooms that no booking holds for a time slot.
- **FR-5.** The app shall list the free rooms in order of seats, the room with the most seats first.
- **FR-6.** The app shall show a member their next booking that hasn't started yet.
