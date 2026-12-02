## Why

Members should be able to book a room and see a room's day by asking the assistant. The office
manager also wants to know who cancelled each booking.

## Do

1. Add a `book_room` tool and a `day_schedule` tool in `tools.py`.
2. Record the member who cancelled a booking.

## Acceptance criteria

- **FR-1.** The app shall let a member book a meeting room for a time slot that no other booking
  of that room overlaps.
- **FR-2.** The app shall refuse a booking whose start is in the past.
- **FR-3.** The app shall show a room's bookings for a day, earliest first.
- **FR-5.** When a member cancels a booking, the app shall record who cancelled it.
