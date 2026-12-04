"""The room booking app's commands. Run `python3 app.py --help` to list them."""

import argparse
import sys
from datetime import datetime

from bookings import Booking, all_bookings, bookings_of, save
from permissions import allowed

ROOMS = ("Oak", "Elm", "Ash")
OPENING = 8
CLOSING = 18


def clock(time: datetime) -> str:
    """A time as the app shows it (FR-4)."""
    return time.strftime("%-I:%M %p")


def show(booking: Booking) -> str:
    day = booking.start.date().isoformat()
    return f"{booking.room} {day} {clock(booking.start)}-{clock(booking.end)}"


def slot(day: str, start: str, end: str) -> tuple[datetime, datetime]:
    return datetime.fromisoformat(f"{day}T{start}"), datetime.fromisoformat(f"{day}T{end}")


def refuse(message: str) -> None:
    print(message, file=sys.stderr)
    sys.exit(1)


def free(args: argparse.Namespace) -> None:
    start, end = slot(args.day, args.start, args.end)
    taken = {b.room for b in all_bookings() if b.start < end and start < b.end}
    for room in ROOMS:
        if room not in taken:
            print(room)


def book(args: argparse.Namespace) -> None:
    start, end = slot(args.day, args.start, args.end)
    if start.hour < OPENING or (end.hour, end.minute) > (CLOSING, 0) or end <= start:
        refuse("A booking has to be between 8:00 AM and 6:00 PM.")
    bookings = all_bookings()
    if any(b.room == args.room and b.start < end and start < b.end for b in bookings):
        refuse(f"{args.room} is already booked then.")
    save([*bookings, Booking(args.name, args.room, start, end)])


def mine(args: argparse.Namespace) -> None:
    for booking in sorted(bookings_of(args.name), key=lambda b: b.start):
        print(show(booking))


def every(_: argparse.Namespace) -> None:
    for booking in sorted(all_bookings(), key=lambda b: b.start):
        print(f"{show(booking)} {booking.member}")


def cancel(args: argparse.Namespace) -> None:
    start, _ = slot(args.day, args.start, args.start)
    bookings = all_bookings()
    matches = [b for b in bookings if b.room == args.room and b.start == start]
    if not matches:
        refuse("No such booking.")
    booking = matches[0]
    if booking.member != args.name and not allowed(args.role, "cancel_any"):
        refuse("You can cancel only your own bookings.")
    if booking.start <= datetime.now():
        refuse("A booking can't be cancelled once it has started.")
    save([b for b in bookings if b != booking])


# Each command, the action it needs, and its arguments.
COMMANDS = {
    "free": (free, "view_free", ("day", "start", "end")),
    "book": (book, "book", ("room", "day", "start", "end")),
    "mine": (mine, "view_own", ()),
    "all": (every, "view_all", ()),
    "cancel": (cancel, "cancel_own", ("room", "day", "start")),
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--role", choices=("guest", "member", "admin"), required=True)
    parser.add_argument("--name")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, (_, _, arguments) in COMMANDS.items():
        command = commands.add_parser(name)
        for argument in arguments:
            command.add_argument(argument)
    args = parser.parse_args()
    run, action, _ = COMMANDS[args.command]
    # TD-1.
    if not allowed(args.role, action):
        refuse(f"A {args.role} can't {args.command}.")
    run(args)


if __name__ == "__main__":
    main()
