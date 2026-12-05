"""The tools the assistant calls. Each one returns the text the assistant reads."""

from datetime import datetime

from bookings import Booking, BookingError, book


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
