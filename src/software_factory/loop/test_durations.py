import pytest

from software_factory.loop.durations import format_duration


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(0, "0s"), (5, "5s"), (65, "1m 05s"), (3600, "1h 00m 00s"), (3725, "1h 02m 05s")],
)
def test_a_duration_leaves_out_its_leading_zero_parts(
    seconds: float, expected: str
) -> None:
    # TR-572-3.
    assert format_duration(seconds) == expected


def test_a_duration_rounds_to_the_nearest_second() -> None:
    # TR-572-1.
    assert format_duration(64.4) == "1m 04s"
    assert format_duration(59.6) == "1m 00s"


def test_a_duration_just_below_a_half_second_rounds_down() -> None:
    # Bug: adding 0.5 before the floor rounded these up, since the float sum rounds up.
    assert format_duration(0.49999999999999994) == "0s"
    assert format_duration(4503599627370497.0) == "1250999896491h 48m 17s"


def test_a_negative_duration_is_refused() -> None:
    with pytest.raises(ValueError, match="-1"):
        # TR-572-2.
        format_duration(-1)
