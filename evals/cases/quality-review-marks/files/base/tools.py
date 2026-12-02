"""The tools the assistant calls. Each one returns the text the assistant reads."""

from datetime import datetime

from bookings import Booking, cancel_booking


def cancel(bookings: list[Booking], booking_id: int, member: str, now: datetime) -> str:
    """Cancels the member's booking with that ID."""
    for booking in bookings:
        if booking.id == booking_id and booking.member == member:
            return cancel_booking(booking, now)
    return "You have no booking with that ID."
