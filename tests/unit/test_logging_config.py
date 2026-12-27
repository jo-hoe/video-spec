"""Logging configuration: level, and prompt flushing when stderr is not a TTY."""

from __future__ import annotations

import io
import logging

from videospec.logging_config import configure_logging


class _RecordingStream(io.StringIO):
    """A text stream that records whether ``reconfigure(line_buffering=True)`` was asked."""

    def __init__(self) -> None:
        super().__init__()
        self.line_buffering_requested = False

    def reconfigure(self, *, line_buffering: bool = False, **_: object) -> None:
        if line_buffering:
            self.line_buffering_requested = True


def test_configure_logging_requests_line_buffering(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    stream = _RecordingStream()
    monkeypatch.setattr("videospec.logging_config.sys.stderr", stream)
    configure_logging("INFO")
    assert stream.line_buffering_requested is True


def test_configure_logging_sets_level(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr("videospec.logging_config.sys.stderr", _RecordingStream())
    configure_logging("debug")  # case-insensitive
    assert logging.getLogger().level == logging.DEBUG


def test_configure_logging_tolerates_stream_without_reconfigure(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    # A plain StringIO has no reconfigure(); configure_logging must not raise.
    monkeypatch.setattr("videospec.logging_config.sys.stderr", io.StringIO())
    configure_logging("INFO")
