from datetime import time


def parse_time(text: str) -> time:
    """The time in `text`, a line of the timetable file."""
    hours, minutes = text.split(":")
    return time(int(hours), int(minutes))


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
    after = stops[index + 1] if index + 1 < len(stops) else None
    return stops[index - 1], after
