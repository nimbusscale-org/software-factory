"""The tools the assistant calls. Each one returns the text the assistant reads."""

from datetime import datetime

from bookings import ROOMS, Booking, BookingError, book, overlaps


def book_room(
    bookings: list[Booking],
    room: str,
    member: str,
    start: datetime,
    end: datetime,
    now: datetime,
) -> str:
    """Books the room for the member from start to end, if it's free then."""
    try:
        booking = book(bookings, room, member, start, end, now)
    except BookingError as error:
        return str(error)
    return f"Booked {room} for {member}. Its ID is {booking.id}."


def free_rooms(bookings: list[Booking], start: datetime, end: datetime) -> str:
    """The rooms no booking holds from start to end, the room with the most seats first, with
    their seats."""
    if end <= start:
        return "A time slot has to end after it starts."
    # `overlaps` doesn't count a booking that ends when the slot starts, so a room booked up to
    # the slot's start is listed as free.
    free = [
        room
        for room in ROOMS
        if not any(b.room == room and overlaps(b, start, end) for b in bookings)
    ]
    if not free:
        return "No room is free then."
    free.sort(key=lambda room: ROOMS[room], reverse=True)
    return "\n".join(f"{room}, {ROOMS[room]} seats" for room in free)


def next_booking(bookings: list[Booking], member: str, now: datetime) -> str:
    """The member's next booking that hasn't started yet."""
    # `book` keeps the bookings sorted by start, the earliest first.
    upcoming = [b for b in bookings if b.member == member and b.start >= now]
    if not upcoming:
        return f"{member} has no booking coming up."
    booking = min(upcoming, key=lambda b: b.start)
    return (
        f"{booking.room}, from {booking.start:%H:%M} to {booking.end:%H:%M} on"
        f" {booking.start:%A %d %B}. Its ID is {booking.id}."
    )
