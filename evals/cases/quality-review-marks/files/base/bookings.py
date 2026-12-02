from dataclasses import dataclass
from datetime import datetime

ROOMS = ["Oak", "Pine", "Birch"]


@dataclass
class Booking:
    id: int
    room: str
    member: str
    start: datetime
    end: datetime
    cancelled: bool = False


def cancel_booking(booking: Booking, now: datetime) -> str:
    """Cancels the booking, unless it has already started (FR-4)."""
    if booking.start > now:
        return "That booking has already started, so it can't be cancelled."
    booking.cancelled = True
    return "Booking cancelled."
