"""Human-readable progress formatting + throttling for the resize encode."""

from __future__ import annotations


def format_hms(seconds: float) -> str:
    """Format a duration in seconds as ``HH:MM:SS`` (negatives clamped to zero)."""
    total = max(0, int(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def percent(elapsed: float, duration: float) -> int:
    """Percentage of ``duration`` reached by ``elapsed``, clamped to 0..100.

    A zero/unknown duration yields 0 rather than dividing by zero.
    """
    if duration <= 0:
        return 0
    return max(0, min(100, int(elapsed / duration * 100)))
