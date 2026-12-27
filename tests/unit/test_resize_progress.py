"""Progress formatting and percentage helpers for the resize operation."""

from __future__ import annotations

import pytest

from videospec.operations.resize.progress import format_hms, percent


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (0, "00:00:00"),
        (5, "00:00:05"),
        (65, "00:01:05"),
        (3661, "01:01:01"),
        (-10, "00:00:00"),  # negatives clamp to zero
        (90.9, "00:01:30"),  # truncates, not rounds
    ],
)
def test_format_hms(seconds: float, expected: str) -> None:
    assert format_hms(seconds) == expected


@pytest.mark.parametrize(
    ("elapsed", "duration", "expected"),
    [
        (0, 100, 0),
        (50, 100, 50),
        (100, 100, 100),
        (150, 100, 100),  # clamp over 100
        (10, 0, 0),  # unknown duration -> 0, no ZeroDivisionError
        (-5, 100, 0),  # clamp below 0
    ],
)
def test_percent(elapsed: float, duration: float, expected: int) -> None:
    assert percent(elapsed, duration) == expected
