"""Pure builder for the resize (re-encode to resolution) ffmpeg argv."""

from __future__ import annotations

from pathlib import Path

from videospec.ffmpeg.tools import ToolPaths
from videospec.models.resize import ResizeOperation


def scale_filter(height: int) -> str:
    """Downscale-only scale filter targeting ``height`` with an even, aspect-kept width.

    ``-2`` lets ffmpeg derive the width from the aspect ratio while keeping it divisible by
    two (required by H.264). ``min(height, ih)`` caps the target at the source height so a
    smaller source is never upscaled.
    """
    return f"scale=-2:'min({height},ih)'"


def build_scale_argv(
    tools: ToolPaths,
    op: ResizeOperation,
    input_path: Path,
    output_path: Path,
) -> list[str]:
    """Build the ffmpeg argv that re-encodes ``input_path`` to ``op.quality`` resolution.

    Video is re-encoded with libx264 (CRF + preset); audio is stream-copied unchanged.
    """
    return [
        tools.ffmpeg,
        "-hide_banner",
        "-y",
        "-i",
        str(input_path),
        "-vf",
        scale_filter(op.quality.height),
        "-c:v",
        "libx264",
        "-crf",
        str(op.crf),
        "-preset",
        op.preset.value,
        "-c:a",
        "copy",
        str(output_path),
    ]
