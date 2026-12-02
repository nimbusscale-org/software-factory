## Why

Members ask the assistant which rooms are free, then book one.

## Do

1. Add a `book_room` tool in `tools.py` that books a room for a member.
2. Add a `free_rooms` tool in `tools.py` that lists the rooms free for a time slot, with their
   seats.

## Acceptance criteria

- **FR-1.** The app shall let a member book a meeting room for a time slot that no other booking
  of that room overlaps.
- **FR-2.** The app shall accept a booking only if it starts and ends within the office's opening
  hours, 8:00 to 18:00.
- **FR-4.** The app shall show the rooms that no booking holds for a time slot.
