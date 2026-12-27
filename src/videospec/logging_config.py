"""Logging configuration."""

from __future__ import annotations

import contextlib
import logging
import sys


def configure_logging(level: str) -> None:
    """Configure root logging once, with a concise, structured-ish format.

    Logs go to stderr. When stderr is not a TTY (piped, or captured by ``docker logs``)
    Python block-buffers it, which would hold back per-video progress lines until the
    process exits — defeating their purpose during a long encode. We switch stderr to line
    buffering so each record is flushed as soon as it is written.
    """
    _enable_line_buffering(sys.stderr)
    logging.basicConfig(
        level=level.upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        force=True,
    )


def _enable_line_buffering(stream: object) -> None:
    """Best-effort switch of a text stream to line buffering; a no-op if unsupported."""
    reconfigure = getattr(stream, "reconfigure", None)
    if reconfigure is None:
        return
    # A redirected/replaced stream may not support reconfigure; logging still works.
    with contextlib.suppress(ValueError, OSError):
        reconfigure(line_buffering=True)
