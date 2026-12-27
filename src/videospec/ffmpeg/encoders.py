"""H.264 video encoders videospec can target, and how each maps the unified quality knob.

The spec exposes a single, encoder-agnostic quality intent (``crf`` 0..51, plus an
``EncodePreset``). Hardware encoders (NVENC/QSV/VAAPI/VideoToolbox) ignore libx264's
``-crf``/``-preset`` and use their own flags, so each :class:`VideoEncoder` carries a pure
:class:`EncoderProfile` that translates that one intent into the encoder's native argv
fragments. Keeping this as pure data (no I/O) makes the mapping trivially unit-testable.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from videospec.models.resize import EncodePreset


class VideoEncoder(StrEnum):
    """An H.264 encoder ffmpeg can drive. The value is the ffmpeg ``-c:v`` name."""

    LIBX264 = "libx264"  # CPU fallback (always available)
    NVENC = "h264_nvenc"  # NVIDIA
    QSV = "h264_qsv"  # Intel QuickSync
    VAAPI = "h264_vaapi"  # VAAPI (Intel/AMD on Linux)
    VIDEOTOOLBOX = "h264_videotoolbox"  # Apple VideoToolbox (Apple silicon / macOS)

    @property
    def is_hardware(self) -> bool:
        """Whether this encoder requires a GPU / hardware device to run."""
        return self is not VideoEncoder.LIBX264


def _crf_to_videotoolbox_q(crf: int) -> int:
    """Map the unified ``crf`` (0..51, lower = better) to VideoToolbox ``-q:v`` (1..100,
    higher = better).

    The scales run in opposite directions and have different ranges, so — unlike the other
    encoders — the number cannot pass through unchanged. We invert and rescale linearly:
    ``crf 0`` (lossless intent) -> ~100, ``crf 51`` (worst) -> ~1, ``crf 23`` (default) ->
    ~55. This keeps "lower crf = better" meaningful on Apple hardware without pretending the
    output is byte-identical to libx264.
    """
    q = round((51 - crf) / 51 * 99) + 1
    return max(1, min(100, q))


# libx264's nine speed presets mapped onto NVENC's p1 (fastest) .. p7 (slowest) scale.
# The unified ``EncodePreset`` is the user-facing knob; NVENC only has seven steps.
_NVENC_PRESETS: dict[EncodePreset, str] = {
    EncodePreset.ULTRAFAST: "p1",
    EncodePreset.SUPERFAST: "p2",
    EncodePreset.VERYFAST: "p3",
    EncodePreset.FASTER: "p4",
    EncodePreset.FAST: "p4",
    EncodePreset.MEDIUM: "p5",
    EncodePreset.SLOW: "p6",
    EncodePreset.SLOWER: "p7",
    EncodePreset.VERYSLOW: "p7",
}


@dataclass(frozen=True)
class EncoderProfile:
    """Pure description of how one encoder realises the unified quality intent.

    - ``quality_flag`` + ``crf`` give the native quality control (all four encoders accept
      the same 0..51 range meaningfully, so no value remapping is needed).
    - ``preset_args`` is the encoder's speed/effort flag, empty when it has none.
    - ``device_args`` are input-side flags the encoder needs (e.g. VAAPI's device).
    - ``scale_expr`` is the ``-vf`` filter expression (VAAPI uploads to the GPU first).
    """

    encoder: VideoEncoder
    quality_flag: str

    def quality_args(self, crf: int) -> list[str]:
        """Native quality control for the unified ``crf`` (0..51).

        libx264 ``-crf``, NVENC ``-cq`` and QSV ``-global_quality`` are all rate-factor-like
        on the same 0..51 scale, so the number passes straight through. VAAPI's default
        ``-qp`` is a *constant quantizer* (no perceptual rate adaptation), which behaves
        qualitatively unlike the others; we instead select VAAPI's ICQ (intelligent constant
        quality) rate-control so it, too, targets a constant quality at the same ``crf``.
        VideoToolbox uses ``-q:v`` on an inverted 1..100 scale, so ``crf`` is remapped.
        """
        if self.encoder is VideoEncoder.VAAPI:
            return ["-rc_mode", "ICQ", self.quality_flag, str(crf)]
        if self.encoder is VideoEncoder.VIDEOTOOLBOX:
            return [self.quality_flag, str(_crf_to_videotoolbox_q(crf))]
        return [self.quality_flag, str(crf)]

    def preset_args(self, preset: EncodePreset) -> list[str]:
        if self.encoder is VideoEncoder.LIBX264:
            return ["-preset", preset.value]
        if self.encoder is VideoEncoder.NVENC:
            return ["-preset", _NVENC_PRESETS[preset]]
        return []  # QSV/VAAPI: no preset flag in this build

    def device_args(self) -> list[str]:
        if self.encoder is VideoEncoder.VAAPI:
            return ["-vaapi_device", "/dev/dri/renderD128"]
        return []

    def scale_expr(self, height: int) -> str:
        """Downscale-only, aspect-kept, even-width scale expression for this encoder.

        ``-2`` lets ffmpeg derive the width while keeping it divisible by two (H.264
        requires even dimensions); ``min(height, ih)`` caps at the source height so a
        smaller source is never upscaled. VAAPI must upload frames to the GPU and use
        ``scale_vaapi``; the others scale on the CPU with plain ``scale``.
        """
        cap = f"'min({height},ih)'"
        if self.encoder is VideoEncoder.VAAPI:
            return f"format=nv12,hwupload,scale_vaapi=-2:{cap}"
        return f"scale=-2:{cap}"


_QUALITY_FLAGS: dict[VideoEncoder, str] = {
    VideoEncoder.LIBX264: "-crf",
    VideoEncoder.NVENC: "-cq",
    VideoEncoder.QSV: "-global_quality",
    VideoEncoder.VAAPI: "-global_quality",  # paired with -rc_mode ICQ (see quality_args)
    VideoEncoder.VIDEOTOOLBOX: "-q:v",  # inverted 1..100 scale (see quality_args)
}


def profile_for(encoder: VideoEncoder) -> EncoderProfile:
    """Return the :class:`EncoderProfile` describing how ``encoder`` encodes."""
    return EncoderProfile(encoder=encoder, quality_flag=_QUALITY_FLAGS[encoder])
