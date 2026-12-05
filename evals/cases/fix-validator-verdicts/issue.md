## Why

Riders at a station want to see when the next train leaves, and where it goes next.

## Do

Add `board.py`, with these functions for the departures board:

1. `parse_time` reads a time from the timetable file, written as H:MM or HH:MM, such as 9:05 or
   17:40 (TR-1).
2. `show_time` shows a time as HH:MM, in 24-hour form (FR-2).
3. `next_departure` gives the first train after the current time, or None when no train is left
   today, so the board shows "No more trains today" (FR-1, FR-3).
4. `neighbours` gives the stop before and the stop after a stop on the line, each None at an end of
   the line (FR-4).

## Acceptance criteria

- `parse_time("9:05")` and `parse_time("17:40")` give 9:05 and 17:40.
- `show_time` shows 5:40 pm as `17:40`.
- `next_departure` gives None once the day's last train has left.
- `neighbours` gives None for the stop before the first stop, and for the stop after the last.
