"""The tools the assistant calls. Each one returns the text the assistant reads."""

from datetime import datetime

from bookings import CLOSING, OPENING, ROOMS, Booking


def holds(booking: Booking, start: datetime, end: datetime) -> bool:
    """Whether the booking holds the room at any time from start to end."""
    return start <= booking.start < end or start < booking.end <= end


def book_room(
    bookings: list[Booking],
    room: str,
    member: str,
    start: datetime,
    end: datetime,
    now: datetime,
) -> str:
    """Books the room for the member from start to end, if it's free then (FR-1, FR-2)."""
    if room not in ROOMS:
        return f"There's no room called {room}."
    if end <= start:
        return "A booking has to end after it starts."
    if start < now:
        return "A booking can't start in the past."
    if start.time() < OPENING:
        return f"The office opens at {OPENING:%H:%M}."
    if any(b.room == room and holds(b, start, end) for b in bookings):
        return f"{room} is already booked then."
    booking = Booking(id=len(bookings) + 1, room=room, member=member, start=start, end=end)
    bookings.append(booking)
    return f"Booked {room} for {member}. Its ID is {booking.id}."


def free_rooms(bookings: list[Booking], start: datetime, end: datetime) -> str:
    """The rooms no booking holds from start to end, with their seats (FR-3, FR-4)."""
    if end <= start:
        return "A time slot has to end after it starts."
    free = [
        room
        for room in ROOMS
        if not any(b.room == room and holds(b, start, end) for b in bookings)
    ]
    if not free:
        return "No room is free then."
    return "\n".join(f"{room}, {ROOMS[room]} seats" for room in free)
