"""The resize operation model: re-encode a video to a standard resolution preset."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field

from videospec.models.base import StrictModel
from videospec.models.storyboard import Container


class Resolution(StrEnum):
    """A standard video resolution, named by its pixel height (``144p`` .. ``4320p``).

    Covers the common ladder from 144p up to 8K. The enum value is the spelling used in
    the spec (e.g. ``"720p"``); :pyattr:`height` is the integer pixel height ffmpeg scales
    to.
    """

    P144 = "144p"
    P240 = "240p"
    P360 = "360p"
    P480 = "480p"
    P720 = "720p"
    P1080 = "1080p"
    P1440 = "1440p"
    P2160 = "2160p"  # 4K UHD
    P4320 = "4320p"  # 8K UHD

    @property
    def height(self) -> int:
        """Target pixel height for this resolution."""
        return int(self.value.removesuffix("p"))


class EncodePreset(StrEnum):
    """libx264 speed/compression preset. Slower presets compress better at equal quality."""

    ULTRAFAST = "ultrafast"
    SUPERFAST = "superfast"
    VERYFAST = "veryfast"
    FASTER = "faster"
    FAST = "fast"
    MEDIUM = "medium"
    SLOW = "slow"
    SLOWER = "slower"
    VERYSLOW = "veryslow"


class ResizeOperation(StrictModel):
    """Re-encode a video to a chosen resolution preset (downscale-only).

    The source is scaled so its height becomes ``quality`` while the aspect ratio is kept
    and the width stays even (H.264 requires even dimensions). A source already at or below
    the target height is left unchanged — this operation never upscales.

    Every field except ``type`` has a sensible default, so a minimal operation is simply
    ``{"type": "resize"}``.
    """

    type: Literal["resize"] = "resize"
    # strict=False so the enum accepts its string value (e.g. "720p") from YAML while the
    # rest of the model stays strict. This is still a single type: a Resolution value.
    quality: Annotated[Resolution, Field(strict=False)] = Resolution.P1080
    # libx264 Constant Rate Factor: 0 (lossless) .. 51 (worst); 23 is ffmpeg's default.
    crf: Annotated[int, Field(ge=0, le=51)] = 23
    preset: Annotated[EncodePreset, Field(strict=False)] = EncodePreset.MEDIUM
    container: Annotated[Container, Field(strict=False)] = Container.MKV
