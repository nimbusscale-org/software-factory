"""Room bookings."""

from datetime import timedelta

from notify import send_email

MAX_DAYS_AHEAD = 14  # FR-1
CHECK_IN_WINDOW = timedelta(minutes=15)  # FR-4


def accept(request, today, bookings):
    """Meets FR-1 and FR-2."""
    if (request.start.date() - today).days > MAX_DAYS_AHEAD:
        return False
    return not any(b.room == request.room and b.overlaps(request) for b in bookings)


def check_in(booking, member, now):
    """Meets FR-3."""
    if booking.member == member and booking.start <= now < booking.end:
        booking.checked_in = True


def cancel_no_shows(bookings, now):
    """Meets FR-4 and FR-5."""
    for b in bookings:
        if not b.cancelled and not b.checked_in and now - b.start >= CHECK_IN_WINDOW:
            b.cancel()
            send_email(b.member, "no-show", room=b.room, start=b.start)
