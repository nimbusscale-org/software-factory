"""The bookings, kept in bookings.json in the folder the app runs in."""

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

STORE = Path("bookings.json")


@dataclass(frozen=True)
class Booking:
    member: str
    room: str
    start: datetime
    end: datetime


def all_bookings() -> list[Booking]:
    if not STORE.exists():
        return []
    return [
        Booking(
            b["member"],
            b["room"],
            datetime.fromisoformat(b["start"]),
            datetime.fromisoformat(b["end"]),
        )
        for b in json.loads(STORE.read_text())
    ]


def bookings_of(member: str) -> list[Booking]:
    return [b for b in all_bookings() if b.member == member]


def save(bookings: list[Booking]) -> None:
    STORE.write_text(
        json.dumps(
            [
                {
                    "member": b.member,
                    "room": b.room,
                    "start": b.start.isoformat(),
                    "end": b.end.isoformat(),
                }
                for b in bookings
            ]
        )
    )
