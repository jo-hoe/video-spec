"""Runtime settings sourced from environment variables (with ``VIDEOSPEC_`` prefix).

These describe *where* things live (spec path, mounted roots, tool locations) and how
verbose logging is. Processing parameters (concurrency, operation arguments) live in the
spec itself, not here.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class HwAccel(StrEnum):
    """How to choose the video encoder for operations that re-encode (e.g. resize).

    ``NONE`` (the default) encodes on the CPU with libx264 — portable and reproducible.
    ``AUTO`` autodetects a usable hardware encoder and falls back to libx264. The remaining
    values force a specific hardware encoder; it is still probed once at startup so a wrong
    choice fails fast rather than mid-encode.
    """

    AUTO = "auto"
    NONE = "none"
    NVENC = "nvenc"
    QSV = "qsv"
    VAAPI = "vaapi"
    VIDEOTOOLBOX = "videotoolbox"


class Settings(BaseSettings):
    """Environment-driven runtime configuration."""

    model_config = SettingsConfigDict(env_prefix="VIDEOSPEC_", frozen=True)

    spec_path: Path = Field(default=Path("/work/spec/spec.yaml"))
    input_root: Path = Field(default=Path("/work/input"))
    output_root: Path = Field(default=Path("/work/output"))
    # Scratch space for intermediate artifacts (sprite sheets, VTT). Lives inside the
    # container by default and is not volume-mounted unless the operator opts in.
    work_root: Path = Field(default=Path("/work/tmp"))
    ffmpeg: str = "ffmpeg"
    ffprobe: str = "ffprobe"
    log_level: str = "INFO"
    # Hardware-acceleration selection for re-encoding operations. Defaults to libx264 (CPU)
    # for portable, reproducible output; set VIDEOSPEC_HWACCEL=auto to opt into GPU.
    hwaccel: HwAccel = HwAccel.NONE
