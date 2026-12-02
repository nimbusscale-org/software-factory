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


def overlaps(booking: Booking, start: datetime, end: datetime) -> bool:
    """Whether the booking holds any of the time from start to end."""
    return booking.start < end and start < booking.end
