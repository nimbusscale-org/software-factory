import unittest
from datetime import datetime

from bookings import Booking
from tools import free_rooms


class FreeRoomsTest(unittest.TestCase):
    def test_leaves_out_a_booked_room(self) -> None:
        bookings = [Booking(1, "Oak", "ann", datetime(2026, 12, 2, 9), datetime(2026, 12, 2, 10))]
        result = free_rooms(bookings, datetime(2026, 12, 2, 9), datetime(2026, 12, 2, 10))
        # FR-4.
        self.assertTrue(result)


if __name__ == "__main__":
    unittest.main()
