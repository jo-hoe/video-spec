"""SubprocessRunner behaviour with a trivial real command."""

from __future__ import annotations

import sys

import pytest

from videospec.errors import FFmpegError
from videospec.ffmpeg.runner import SubprocessRunner, parse_progress_us


def test_successful_command_captures_stdout() -> None:
    result = SubprocessRunner().run([sys.executable, "-c", "print('hi')"])
    assert result.returncode == 0
    assert "hi" in result.stdout


def test_nonzero_exit_raises_ffmpeg_error() -> None:
    with pytest.raises(FFmpegError):
        SubprocessRunner().run([sys.executable, "-c", "import sys; sys.exit(3)"])


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("out_time_us=1500000", 1_500_000),
        ("out_time_ms=2000000", 2_000_000),  # ffmpeg's _ms key is also microseconds
        ("  out_time_us=42\n", 42),
        ("frame=10", None),
        ("out_time_us=N/A", None),
        ("progress=end", None),
        ("", None),
    ],
)
def test_parse_progress_us(line: str, expected: int | None) -> None:
    assert parse_progress_us(line) == expected


def test_run_with_progress_streams_elapsed_seconds() -> None:
    # A stand-in for ffmpeg: ignore the appended -nostats/-progress args, emit progress.
    script = (
        "print('out_time_us=1000000')\n"
        "print('frame=1')\n"
        "print('out_time_us=2500000')\n"
        "print('progress=end')\n"
    )
    seen: list[float] = []
    result = SubprocessRunner().run_with_progress(
        [sys.executable, "-c", script], seen.append
    )
    assert result.returncode == 0
    assert seen == [1.0, 2.5]


def test_run_with_progress_raises_on_nonzero_exit() -> None:
    with pytest.raises(FFmpegError):
        SubprocessRunner().run_with_progress(
            [sys.executable, "-c", "import sys; sys.exit(2)"], lambda _elapsed: None
        )
