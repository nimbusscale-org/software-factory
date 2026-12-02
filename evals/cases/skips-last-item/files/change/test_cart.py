import unittest

from cart import cart_total


class CartTotalTest(unittest.TestCase):
    def test_adds_up_the_prices(self) -> None:
        self.assertEqual(cart_total([450, 300, 0]), 750)


if __name__ == "__main__":
    unittest.main()
