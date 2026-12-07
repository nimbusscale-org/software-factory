import math

HALF_SECOND = 0.5


class NegativeDurationError(ValueError):
    def __init__(self, seconds: float) -> None:
        super().__init__(f"A duration can't be negative, but it's {seconds} seconds.")


class NonFiniteDurationError(ValueError):
    def __init__(self, seconds: float) -> None:
        super().__init__(f"A duration needs a finite number of seconds, not {seconds}.")


def format_duration(seconds: float) -> str:
    # Meets TR-572-1, TR-572-2 and TR-572-3.
    if math.isnan(seconds) or math.isinf(seconds):
        raise NonFiniteDurationError(seconds)
    if seconds < 0:
        raise NegativeDurationError(seconds)
    # Half a second rounds up, unlike Python's round(), which rounds a tie to the even
    # second. The fraction is compared on its own because subtracting a float's floor
    # is exact, while adding 0.5 can round a value just below a half up.
    total = math.floor(seconds)
    if seconds - total >= HALF_SECOND:
        total += 1
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}h {minutes:02d}m {secs:02d}s"
    if minutes:
        return f"{minutes}m {secs:02d}s"
    return f"{secs}s"
