"""Runtime autodetection of a usable H.264 hardware encoder, with CPU fallback.

A GPU encoder is used only when it is both compiled into the running ffmpeg *and* able to
initialise on the present hardware. These are distinct: the Debian ffmpeg build lists
``h264_nvenc`` whether or not an NVIDIA GPU + driver are visible, so a build listing is not
proof the encoder will run. We therefore do a cheap probe encode and only accept an encoder
that exits cleanly. Anything unexpected degrades to :pyattr:`VideoEncoder.LIBX264` — detection
must never fail the run.

All ffmpeg calls go through the :class:`CommandRunner` protocol, so detection is fully mockable.
"""

from __future__ import annotations

import logging

from videospec.errors import ConfigError
from videospec.ffmpeg.encoders import VideoEncoder, profile_for
from videospec.ffmpeg.runner import CommandRunner
from videospec.ffmpeg.tools import ToolPaths
from videospec.settings import HwAccel

logger = logging.getLogger(__name__)

# Hardware encoders to try, best first. libx264 is the implicit fallback, not listed here.
# At most one family is ever present on a given host (NVIDIA/Intel/AMD on Linux/Windows,
# VideoToolbox on macOS), so the order only breaks ties on multi-GPU Linux boxes.
_CANDIDATES: tuple[VideoEncoder, ...] = (
    VideoEncoder.NVENC,
    VideoEncoder.QSV,
    VideoEncoder.VAAPI,
    VideoEncoder.VIDEOTOOLBOX,
)

# Forced hardware choices (VIDEOSPEC_HWACCEL) mapped to their encoder.
_FORCED: dict[HwAccel, VideoEncoder] = {
    HwAccel.NVENC: VideoEncoder.NVENC,
    HwAccel.QSV: VideoEncoder.QSV,
    HwAccel.VAAPI: VideoEncoder.VAAPI,
    HwAccel.VIDEOTOOLBOX: VideoEncoder.VIDEOTOOLBOX,
}


def select_encoder(hwaccel: HwAccel, runner: CommandRunner, tools: ToolPaths) -> VideoEncoder:
    """Resolve the ``VIDEOSPEC_HWACCEL`` setting to the encoder to use.

    - ``AUTO`` autodetects a usable hardware encoder, else libx264 (see :func:`detect_encoder`).
    - ``NONE`` forces libx264.
    - a specific hardware value forces that encoder, but it is still probed once so an
      impossible choice (not built in, or no device) fails fast with a clear
      :class:`~videospec.errors.ConfigError` rather than crashing mid-encode.
    """
    if hwaccel is HwAccel.AUTO:
        return detect_encoder(runner, tools)
    if hwaccel is HwAccel.NONE:
        logger.info("hwaccel=none; using libx264 (CPU)")
        return VideoEncoder.LIBX264
    return _forced_encoder(_FORCED[hwaccel], runner, tools)


def _forced_encoder(
    encoder: VideoEncoder, runner: CommandRunner, tools: ToolPaths
) -> VideoEncoder:
    """Validate a user-forced hardware encoder, raising ``ConfigError`` if unusable."""
    if encoder.value not in _built_in_encoders(runner, tools):
        raise ConfigError(
            f"hwaccel forced to {encoder.value!r} but it is not built into this ffmpeg"
        )
    if not _probe_ok(runner, tools, encoder):
        raise ConfigError(
            f"hwaccel forced to {encoder.value!r} but it failed to initialise "
            "(no compatible device/driver?)"
        )
    logger.info("hwaccel forced: %s", encoder.value)
    return encoder


def detect_encoder(runner: CommandRunner, tools: ToolPaths) -> VideoEncoder:
    """Return the best usable encoder: a probed-OK hardware encoder, else ``libx264``."""
    try:
        built_in = _built_in_encoders(runner, tools)
    except Exception as exc:  # detection is best-effort; never fail the run over it
        logger.debug("encoder listing failed (%s); using libx264", exc)
        return VideoEncoder.LIBX264

    for candidate in _CANDIDATES:
        if candidate.value not in built_in:
            logger.debug("%s not in this ffmpeg build; skipping", candidate.value)
            continue
        if _probe_ok(runner, tools, candidate):
            logger.info("selected hardware encoder: %s", candidate.value)
            return candidate
        logger.debug("%s present but failed to initialise; skipping", candidate.value)

    logger.info("no usable hardware encoder; using libx264 (CPU)")
    return VideoEncoder.LIBX264


def _built_in_encoders(runner: CommandRunner, tools: ToolPaths) -> frozenset[str]:
    """Names of encoders compiled into this ffmpeg (parsed from ``-encoders``)."""
    completed = runner.run([tools.ffmpeg, "-hide_banner", "-encoders"])
    names: set[str] = set()
    for candidate in _CANDIDATES:
        if candidate.value in completed.stdout:
            names.add(candidate.value)
    return frozenset(names)


def _probe_ok(runner: CommandRunner, tools: ToolPaths, encoder: VideoEncoder) -> bool:
    """Encode a tiny synthetic clip with ``encoder`` to a null sink; True iff it succeeds.

    The probe frame is 256x256 — comfortably above hardware encoders' minimum supported
    dimensions (NVENC in particular rejects very small frames such as 64x64), so a working
    GPU is not falsely rejected, while the encode stays cheap.
    """
    profile = profile_for(encoder)
    argv = [
        tools.ffmpeg,
        "-hide_banner",
        *profile.device_args(),
        "-f",
        "lavfi",
        "-i",
        "color=c=black:s=256x256:d=0.1",
        "-vf",
        profile.scale_expr(256),
        "-c:v",
        encoder.value,
        "-f",
        "null",
        "-",
    ]
    try:
        runner.run(argv)
    except Exception as exc:
        logger.debug("probe for %s failed: %s", encoder.value, exc)
        return False
    return True
