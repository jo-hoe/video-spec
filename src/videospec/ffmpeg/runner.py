"""Command execution abstraction.

All external tool calls go through the :class:`CommandRunner` protocol so tests can
inject a fake. The concrete :class:`SubprocessRunner` never uses a shell and always
passes an ``argv`` list, eliminating shell-injection risk.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from videospec.errors import FFmpegError


@dataclass(frozen=True)
class CompletedCommand:
    """The outcome of running a command."""

    argv: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str


@runtime_checkable
class CommandRunner(Protocol):
    """Runs an ``argv`` and returns its result, raising on failure."""

    def run(self, argv: Sequence[str]) -> CompletedCommand:
        """Execute ``argv``; raise :class:`FFmpegError` on a non-zero exit."""
        ...


# Called with the elapsed output time in seconds as ffmpeg reports progress.
ProgressCallback = Callable[[float], None]


@runtime_checkable
class ProgressRunner(Protocol):
    """A runner that can stream ffmpeg progress while a command runs.

    Optional capability: handlers check for it via ``isinstance`` and fall back to the
    plain :meth:`CommandRunner.run` when a runner (e.g. a test fake) does not provide it.
    """

    def run_with_progress(
        self, argv: Sequence[str], on_progress: ProgressCallback
    ) -> CompletedCommand:
        """Run ``argv``, invoking ``on_progress`` with elapsed seconds as it advances."""
        ...


def parse_progress_us(line: str) -> int | None:
    """Parse one ffmpeg ``-progress`` line, returning elapsed microseconds or ``None``.

    ffmpeg emits ``key=value`` lines; ``out_time_us`` (newer) and ``out_time_ms`` (older,
    confusingly also microseconds) both carry elapsed time in microseconds. Any other line
    yields ``None``.
    """
    key, sep, value = line.strip().partition("=")
    if not sep or key not in ("out_time_us", "out_time_ms"):
        return None
    try:
        return int(value)
    except ValueError:
        return None


class SubprocessRunner:
    """Runs commands via :mod:`subprocess` with ``shell=False`` (never a string)."""

    def run(self, argv: Sequence[str]) -> CompletedCommand:
        argv_tuple = tuple(argv)
        # shell=False with an argv list: no interpolation, no injection surface.
        proc = subprocess.run(
            list(argv_tuple),
            capture_output=True,
            text=True,
            check=False,
        )
        result = CompletedCommand(
            argv=argv_tuple,
            returncode=proc.returncode,
            stdout=proc.stdout,
            stderr=proc.stderr,
        )
        if proc.returncode != 0:
            raise FFmpegError(result)
        return result

    def run_with_progress(
        self, argv: Sequence[str], on_progress: ProgressCallback
    ) -> CompletedCommand:
        """Run ffmpeg with ``-progress pipe:1`` and stream elapsed time to ``on_progress``.

        ``-nostats`` silences ffmpeg's default stderr stats; ``-progress pipe:1`` emits a
        machine-readable ``key=value`` stream on stdout that we parse line by line. Still
        ``shell=False`` and argv-only, so the no-injection guarantee is unchanged.
        """
        argv_tuple = (*tuple(argv), "-nostats", "-progress", "pipe:1")
        proc = subprocess.Popen(
            list(argv_tuple),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert proc.stdout is not None  # PIPE guarantees a readable stream
        for line in proc.stdout:
            elapsed_us = parse_progress_us(line)
            if elapsed_us is not None:
                on_progress(elapsed_us / 1_000_000)
        _, stderr = proc.communicate()
        result = CompletedCommand(
            argv=argv_tuple, returncode=proc.returncode, stdout="", stderr=stderr or ""
        )
        if proc.returncode != 0:
            raise FFmpegError(result)
        return result
