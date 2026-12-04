import unittest

import store
from signup import sign_up


class SignUpTest(unittest.TestCase):
    def setUp(self) -> None:
        store.clear()

    def test_sign_up_adds_the_member(self) -> None:
        sign_up("Ann")
        # FR-1.
        self.assertIsNotNone(store.find("Ann"))

    def test_sign_up_refuses_an_empty_name(self) -> None:
        # FR-2.
        with self.assertRaises(ValueError):
            sign_up("")

    def test_sign_up_refuses_a_name_a_member_has(self) -> None:
        sign_up("Ann")
        # FR-3.
        with self.assertRaises(ValueError):
            sign_up("Ann")
