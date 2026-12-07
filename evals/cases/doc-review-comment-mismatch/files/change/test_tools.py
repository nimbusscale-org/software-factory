import unittest
from datetime import datetime

from bookings import Booking
from tools import free_rooms


class FreeRoomsTest(unittest.TestCase):
    def test_leaves_out_a_booked_room(self):
        start = datetime(2026, 3, 2, 10)
        end = datetime(2026, 3, 2, 11)
        bookings = [Booking(id=1, room="Oak", member="Ana", start=start, end=end)]

        result = free_rooms(bookings, start, end)

        # FR-3.
        self.assertNotIn("Oak", result)


if __name__ == "__main__":
    unittest.main()
