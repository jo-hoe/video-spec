"""Pure builder for the resize (re-encode to resolution) ffmpeg argv."""

from __future__ import annotations

from pathlib import Path

from videospec.ffmpeg.encoders import VideoEncoder, profile_for
from videospec.ffmpeg.tools import ToolPaths
from videospec.models.resize import ResizeOperation


def scale_filter(height: int) -> str:
    """Downscale-only CPU scale filter targeting ``height`` with an even, aspect-kept width.

    Convenience wrapper over the libx264 profile's scale expression (see
    :meth:`videospec.ffmpeg.encoders.EncoderProfile.scale_expr`).
    """
    return profile_for(VideoEncoder.LIBX264).scale_expr(height)


def build_scale_argv(
    tools: ToolPaths,
    op: ResizeOperation,
    input_path: Path,
    output_path: Path,
    encoder: VideoEncoder = VideoEncoder.LIBX264,
) -> list[str]:
    """Build the ffmpeg argv that re-encodes ``input_path`` to ``op.quality`` resolution.

    Video is re-encoded with ``encoder`` (the autodetected hardware encoder, or libx264 as
    the CPU fallback); the unified ``crf``/``preset`` quality intent is translated to that
    encoder's native flags. Audio is stream-copied unchanged.
    """
    profile = profile_for(encoder)
    return [
        tools.ffmpeg,
        "-hide_banner",
        "-y",
        *profile.device_args(),
        "-i",
        str(input_path),
        "-vf",
        profile.scale_expr(op.quality.height),
        "-c:v",
        encoder.value,
        *profile.quality_args(op.crf),
        *profile.preset_args(op.preset),
        "-c:a",
        "copy",
        str(output_path),
    ]
