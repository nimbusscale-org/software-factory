import math


class NegativeDurationError(ValueError):
    def __init__(self, seconds: float) -> None:
        super().__init__(f"A duration can't be negative, but it's {seconds} seconds.")


def format_duration(seconds: float) -> str:
    # Meets TR-572-1 and TR-572-2. Half a second rounds up, unlike Python's round(),
    # which rounds a tie to the even second.
    if seconds < 0:
        raise NegativeDurationError(seconds)
    total = math.floor(seconds + 0.5)
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}h {minutes:02d}m {secs:02d}s"
    if minutes:
        return f"{minutes}m {secs:02d}s"
    return f"{secs}s"
