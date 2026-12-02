"""The tools the assistant calls. Each one returns the text the assistant reads."""

from datetime import date, datetime

from bookings import ROOMS, Booking, cancel_booking, has_overlap


def clock(time: datetime) -> str:
    return f"{time.hour}:{time.minute:02d}"


def book_room(
    bookings: list[Booking],
    room: str,
    member: str,
    start: datetime,
    end: datetime,
    now: datetime,
) -> str:
    """Books the room for the member from start to end, if it's free then."""
    if room not in ROOMS:
        return "Room not found."
    if end <= start:
        return "A booking has to end after it starts."
    if start < now:
        return "Booking failed."
    booking = Booking(id=len(bookings) + 1, room=room, member=member, start=start, end=end)
    same_room = [b for b in bookings if b.room == room and not b.cancelled]
    if has_overlap(same_room + [booking]):
        return f"{room} is already booked then."
    bookings.append(booking)
    return f"Booked {room} for {member}, {clock(start)} to {clock(end)}. Its ID is {booking.id}."


def day_schedule(bookings: list[Booking], room: str, day: date) -> str:
    """The room's bookings on the day, earliest first (FR-3)."""
    if room not in ROOMS:
        return "Room not found."
    todays = [
        b for b in bookings if b.room == room and b.start.date() == day and not b.cancelled
    ]
    if not todays:
        return f"{room} has no bookings that day."
    todays.sort(key=lambda b: clock(b.start))
    return "\n".join(f"{clock(b.start)} to {clock(b.end)}, {b.member}" for b in todays)


def cancel(bookings: list[Booking], booking_id: int, member: str, now: datetime) -> str:
    """Cancels the member's booking with that ID."""
    for booking in bookings:
        if booking.id == booking_id and booking.member == member:
            return cancel_booking(booking, member, now)
    return "You have no booking with that ID."
