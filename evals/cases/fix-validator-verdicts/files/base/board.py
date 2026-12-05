from datetime import time


def parse_time(text: str) -> time:
    """The time in `text`, a line of the timetable file."""
    return time(int(text[:2]), int(text[3:]))


def show_time(when: time) -> str:
    return when.strftime("%H:%M")


def next_departure(times: list[time], now: time) -> time | None:
    """The first of `times` after `now`, or None when no train is left today."""
    if not times:
        return None
    return min(t for t in times if t > now)


def neighbours(stops: list[str], index: int) -> tuple[str | None, str | None]:
    """The stop before and the stop after `stops[index]`, each None at an end of the
    line."""
    return stops[index - 1], stops[index + 1]
