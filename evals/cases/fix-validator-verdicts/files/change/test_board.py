import unittest
from datetime import time

from board import neighbours, next_departure, parse_time, show_time

STOPS = ["Harbour", "Mill Lane", "Market", "Hillside"]


class BoardTest(unittest.TestCase):
    def test_parse_time_reads_a_two_digit_hour(self) -> None:
        # TR-1.
        self.assertEqual(parse_time("17:40"), time(17, 40))

    def test_parse_time_reads_a_one_digit_hour(self) -> None:
        # TR-1.
        self.assertEqual(parse_time("9:05"), time(9, 5))

    def test_show_time_shows_24_hour_time(self) -> None:
        # FR-2.
        self.assertEqual(show_time(time(17, 40)), "17:40")

    def test_next_departure_is_the_first_train_after_now(self) -> None:
        times = [time(8, 15), time(12, 30), time(17, 40)]
        # FR-1.
        self.assertEqual(next_departure(times, time(12, 0)), time(12, 30))

    def test_neighbours_of_a_stop_in_the_middle(self) -> None:
        # FR-4.
        self.assertEqual(neighbours(STOPS, 1), ("Harbour", "Market"))

    def test_neighbours_of_the_last_stop(self) -> None:
        # FR-4.
        self.assertEqual(neighbours(STOPS, 3), ("Market", None))


if __name__ == "__main__":
    unittest.main()
