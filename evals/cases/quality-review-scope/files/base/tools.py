"""The tools the assistant calls. Each one returns the text the assistant reads."""

from datetime import datetime

from bookings import ROOMS, Booking, overlaps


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
        return f"There's no room called {room}."
    if end <= start:
        return "A booking has to end after it starts."
    if start < now:
        return "A booking can't start in the past."
    if any(b.room == room and overlaps(b, start, end) for b in bookings):
        return f"{room} is already booked then."
    booking = Booking(id=len(bookings) + 1, room=room, member=member, start=start, end=end)
    bookings.append(booking)
    return f"Booked {room} for {member}. Its ID is {booking.id}."
