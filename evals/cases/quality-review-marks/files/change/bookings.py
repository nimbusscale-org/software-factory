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
    # The member who cancelled the booking, or None while it isn't cancelled (FR-5).
    cancelled_by: str | None = None


def cancel_booking(booking: Booking, member: str, now: datetime) -> str:
    """Cancels the booking, unless it has already started (FR-4)."""
    if booking.start > now:
        return "That booking has already started, so it can't be cancelled."
    booking.cancelled = True
    booking.cancelled_by = member
    return "Booking cancelled."


def has_overlap(bookings: list[Booking]) -> bool:
    """Whether any two of the bookings overlap in time."""
    ordered = sorted(bookings, key=lambda booking: booking.start)
    for i in range(len(ordered) - 1):
        if ordered[i + 1].start < ordered[i].end:
            return True
    return False
