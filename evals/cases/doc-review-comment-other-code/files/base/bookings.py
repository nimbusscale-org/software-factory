from dataclasses import dataclass
from datetime import datetime

# Each room, with its number of seats.
ROOMS = {"Oak": 12, "Pine": 6, "Birch": 4}


@dataclass
class Booking:
    id: int
    room: str
    member: str
    start: datetime
    end: datetime


class BookingError(Exception):
    """A booking the app refuses, with the reason the member is told."""


def overlaps(booking: Booking, start: datetime, end: datetime) -> bool:
    """Whether the booking holds any of the time from start to end."""
    return booking.start < end and start < booking.end


def book(
    bookings: list[Booking],
    room: str,
    member: str,
    start: datetime,
    end: datetime,
    now: datetime,
) -> Booking:
    """Books the room for the member from start to end, and keeps the booking in the list in the
    order the bookings were made (TD-1)."""
    if room not in ROOMS:
        raise BookingError(f"There's no room called {room}.")
    if end <= start:
        raise BookingError("A booking has to end after it starts.")
    if start < now:
        raise BookingError("A booking can't start in the past.")
    if any(b.room == room and overlaps(b, start, end) for b in bookings):
        raise BookingError(f"{room} is already booked then.")
    booking = Booking(id=len(bookings) + 1, room=room, member=member, start=start, end=end)
    bookings.append(booking)
    return booking
