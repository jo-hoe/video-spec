"""Runtime hardware-encoder autodetection in :mod:`videospec.ffmpeg.hwaccel`."""

from __future__ import annotations

import pytest

from tests.conftest import FakeRunner
from videospec.errors import ConfigError, FFmpegError
from videospec.ffmpeg.encoders import VideoEncoder
from videospec.ffmpeg.hwaccel import detect_encoder, select_encoder
from videospec.ffmpeg.runner import CompletedCommand
from videospec.ffmpeg.tools import ToolPaths
from videospec.settings import HwAccel


def _encoders_listing(*names: str) -> str:
    """Minimal ``ffmpeg -encoders`` stdout mentioning the given encoder names."""
    header = "Encoders:\n V..... "
    return header + "\n V..... ".join(names) + "\n"


def _runner(listing: str, *, probe_ok: dict[str, bool]) -> FakeRunner:
    """A FakeRunner: ``-encoders`` returns ``listing``; a probe succeeds per ``probe_ok``."""

    def respond(argv: tuple[str, ...]) -> CompletedCommand:
        if "-encoders" in argv:
            return CompletedCommand(argv=argv, returncode=0, stdout=listing, stderr="")
        # Otherwise it's a probe encode; find which encoder it targets.
        enc = argv[argv.index("-c:v") + 1]
        if probe_ok.get(enc, False):
            return CompletedCommand(argv=argv, returncode=0, stdout="", stderr="")
        raise FFmpegError(CompletedCommand(argv=argv, returncode=1, stdout="", stderr="no device"))

    return FakeRunner(default=respond)


def test_falls_back_to_libx264_when_no_hw_encoders_built(tools: ToolPaths) -> None:
    runner = _runner(_encoders_listing("libx264"), probe_ok={})
    assert detect_encoder(runner, tools) is VideoEncoder.LIBX264


def test_selects_nvenc_when_built_and_probe_succeeds(tools: ToolPaths) -> None:
    runner = _runner(_encoders_listing("h264_nvenc"), probe_ok={"h264_nvenc": True})
    assert detect_encoder(runner, tools) is VideoEncoder.NVENC


def test_falls_back_when_encoder_present_but_probe_fails(tools: ToolPaths) -> None:
    # Build lists nvenc, but no GPU/driver -> probe fails -> libx264.
    runner = _runner(_encoders_listing("h264_nvenc"), probe_ok={"h264_nvenc": False})
    assert detect_encoder(runner, tools) is VideoEncoder.LIBX264


def test_prefers_nvenc_over_qsv_when_both_usable(tools: ToolPaths) -> None:
    runner = _runner(
        _encoders_listing("h264_nvenc", "h264_qsv"),
        probe_ok={"h264_nvenc": True, "h264_qsv": True},
    )
    assert detect_encoder(runner, tools) is VideoEncoder.NVENC


def test_skips_to_qsv_when_nvenc_probe_fails(tools: ToolPaths) -> None:
    runner = _runner(
        _encoders_listing("h264_nvenc", "h264_qsv"),
        probe_ok={"h264_nvenc": False, "h264_qsv": True},
    )
    assert detect_encoder(runner, tools) is VideoEncoder.QSV


def test_listing_failure_degrades_to_libx264(tools: ToolPaths) -> None:
    def boom(argv: tuple[str, ...]) -> CompletedCommand:
        raise FFmpegError(CompletedCommand(argv=argv, returncode=1, stdout="", stderr="boom"))

    assert detect_encoder(FakeRunner(default=boom), tools) is VideoEncoder.LIBX264


def test_probe_uses_a_frame_size_above_nvenc_minimum(tools: ToolPaths) -> None:
    # Regression: a 64x64 probe frame is below NVENC's minimum dimension and makes a
    # working GPU fail the probe, wrongly falling back to CPU. The probe must use a size
    # large enough that a real hardware encoder accepts it.
    runner = _runner(_encoders_listing("h264_nvenc"), probe_ok={"h264_nvenc": True})
    detect_encoder(runner, tools)
    probe = next(c for c in runner.calls if "-c:v" in c and "h264_nvenc" in c)
    source = probe[probe.index("-i") + 1]
    assert "s=256x256" in source


def test_select_auto_delegates_to_autodetection(tools: ToolPaths) -> None:
    runner = _runner(_encoders_listing("h264_nvenc"), probe_ok={"h264_nvenc": True})
    assert select_encoder(HwAccel.AUTO, runner, tools) is VideoEncoder.NVENC


def test_select_none_forces_libx264_without_probing(tools: ToolPaths) -> None:
    runner = _runner(_encoders_listing("h264_nvenc"), probe_ok={"h264_nvenc": True})
    assert select_encoder(HwAccel.NONE, runner, tools) is VideoEncoder.LIBX264
    # No probe encode should have run for a plain CPU force.
    assert not any("-c:v" in c for c in runner.calls)


def test_select_forced_encoder_used_when_usable(tools: ToolPaths) -> None:
    runner = _runner(
        _encoders_listing("h264_nvenc", "h264_qsv"),
        probe_ok={"h264_nvenc": True, "h264_qsv": True},
    )
    # Force QSV even though NVENC would win autodetection.
    assert select_encoder(HwAccel.QSV, runner, tools) is VideoEncoder.QSV


def test_select_forced_encoder_not_built_raises_config_error(tools: ToolPaths) -> None:
    runner = _runner(_encoders_listing("libx264"), probe_ok={})
    with pytest.raises(ConfigError, match="not built into this ffmpeg"):
        select_encoder(HwAccel.NVENC, runner, tools)


def test_select_forced_encoder_probe_failure_raises_config_error(tools: ToolPaths) -> None:
    runner = _runner(_encoders_listing("h264_nvenc"), probe_ok={"h264_nvenc": False})
    with pytest.raises(ConfigError, match="failed to initialise"):
        select_encoder(HwAccel.NVENC, runner, tools)


def test_autodetects_videotoolbox_on_apple(tools: ToolPaths) -> None:
    # An Apple-silicon host exposes only VideoToolbox among the hardware candidates.
    runner = _runner(
        _encoders_listing("h264_videotoolbox"), probe_ok={"h264_videotoolbox": True}
    )
    assert detect_encoder(runner, tools) is VideoEncoder.VIDEOTOOLBOX


def test_select_forced_videotoolbox(tools: ToolPaths) -> None:
    runner = _runner(
        _encoders_listing("h264_videotoolbox"), probe_ok={"h264_videotoolbox": True}
    )
    assert select_encoder(HwAccel.VIDEOTOOLBOX, runner, tools) is VideoEncoder.VIDEOTOOLBOX
