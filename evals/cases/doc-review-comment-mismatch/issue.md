## Why

Members ask the assistant which rooms are free before they book, and they want the biggest room
that's free.

## Do

1. Add a `free_rooms` tool in `tools.py` that lists the rooms free for a time slot, with their
   seats, largest room first.

## Acceptance criteria

- **FR-4.** The app shall show the rooms that no booking holds for a time slot.
- **FR-5.** The app shall list the free rooms in order of seats, the room with the most seats first.
