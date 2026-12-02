from dataclasses import dataclass
from datetime import datetime, time

# Each room, with its number of seats.
ROOMS = {"Oak": 12, "Pine": 6, "Birch": 4}

# The office's opening hours (FR-2).
OPENING = time(8)
CLOSING = time(18)


@dataclass
class Booking:
    id: int
    room: str
    member: str
    start: datetime
    end: datetime
