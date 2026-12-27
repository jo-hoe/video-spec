"""Runtime settings: hwaccel default and env-var override."""

from __future__ import annotations

import pytest

from videospec.settings import HwAccel, Settings


def test_hwaccel_defaults_to_cpu(monkeypatch: pytest.MonkeyPatch) -> None:
    # CPU (libx264) is the portable, reproducible default; GPU is opt-in.
    monkeypatch.delenv("VIDEOSPEC_HWACCEL", raising=False)
    assert Settings().hwaccel is HwAccel.NONE


def test_hwaccel_reads_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VIDEOSPEC_HWACCEL", "auto")
    assert Settings().hwaccel is HwAccel.AUTO


def test_hwaccel_rejects_unknown_value(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VIDEOSPEC_HWACCEL", "bogus")
    with pytest.raises(ValueError):
        Settings()
