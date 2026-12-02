"""Room bookings."""

from datetime import timedelta

CHECK_IN_WINDOW = timedelta(minutes=15)  # FR-2


def check_in(booking, member, now):
    """Meets FR-1."""
    if booking.member == member and booking.start <= now < booking.end:
        booking.checked_in = True


def cancel_no_shows(bookings, now):
    """Meets FR-2."""
    for b in list(bookings):
        if not b.checked_in and now - b.start >= CHECK_IN_WINDOW:
            bookings.remove(b)
