"""Per-encoder quality/preset mapping in :mod:`videospec.ffmpeg.encoders`."""

from __future__ import annotations

import pytest

from videospec.ffmpeg.encoders import VideoEncoder, profile_for
from videospec.models.resize import EncodePreset


def test_libx264_is_the_only_cpu_encoder() -> None:
    assert VideoEncoder.LIBX264.is_hardware is False
    for enc in (
        VideoEncoder.NVENC,
        VideoEncoder.QSV,
        VideoEncoder.VAAPI,
        VideoEncoder.VIDEOTOOLBOX,
    ):
        assert enc.is_hardware is True


@pytest.mark.parametrize(
    ("encoder", "flag"),
    [
        (VideoEncoder.LIBX264, "-crf"),
        (VideoEncoder.NVENC, "-cq"),
        (VideoEncoder.QSV, "-global_quality"),
    ],
)
def test_quality_flag_per_encoder(encoder: VideoEncoder, flag: str) -> None:
    assert profile_for(encoder).quality_args(23) == [flag, "23"]


def test_vaapi_quality_uses_icq_rate_control() -> None:
    # VAAPI must use ICQ (constant-quality) rate control, not a bare -qp constant
    # quantizer, so it behaves like the other rate-factor encoders at the same crf.
    assert profile_for(VideoEncoder.VAAPI).quality_args(23) == [
        "-rc_mode",
        "ICQ",
        "-global_quality",
        "23",
    ]


def test_videotoolbox_remaps_crf_to_inverted_q_scale() -> None:
    profile = profile_for(VideoEncoder.VIDEOTOOLBOX)
    # crf 0 (best) -> ~100, crf 51 (worst) -> 1, and lower crf must give higher q.
    assert profile.quality_args(0) == ["-q:v", "100"]
    assert profile.quality_args(51) == ["-q:v", "1"]
    best = int(profile.quality_args(18)[1])
    worst = int(profile.quality_args(40)[1])
    assert best > worst  # lower crf = better = higher videotoolbox q


def test_videotoolbox_q_stays_in_range_for_all_crf() -> None:
    profile = profile_for(VideoEncoder.VIDEOTOOLBOX)
    for crf in range(0, 52):
        q = int(profile.quality_args(crf)[1])
        assert 1 <= q <= 100


def test_libx264_passes_preset_verbatim() -> None:
    assert profile_for(VideoEncoder.LIBX264).preset_args(EncodePreset.SLOW) == ["-preset", "slow"]


@pytest.mark.parametrize(
    ("preset", "expected"),
    [
        (EncodePreset.ULTRAFAST, "p1"),
        (EncodePreset.MEDIUM, "p5"),
        (EncodePreset.VERYSLOW, "p7"),
    ],
)
def test_nvenc_maps_preset_to_p_scale(preset: EncodePreset, expected: str) -> None:
    assert profile_for(VideoEncoder.NVENC).preset_args(preset) == ["-preset", expected]


def test_nvenc_covers_every_preset() -> None:
    profile = profile_for(VideoEncoder.NVENC)
    for preset in EncodePreset:
        assert profile.preset_args(preset)  # no KeyError, non-empty


@pytest.mark.parametrize(
    "encoder", [VideoEncoder.QSV, VideoEncoder.VAAPI, VideoEncoder.VIDEOTOOLBOX]
)
def test_encoders_without_a_preset_flag(encoder: VideoEncoder) -> None:
    assert profile_for(encoder).preset_args(EncodePreset.MEDIUM) == []


def test_only_vaapi_needs_a_device() -> None:
    assert profile_for(VideoEncoder.VAAPI).device_args() == ["-vaapi_device", "/dev/dri/renderD128"]
    for enc in (
        VideoEncoder.LIBX264,
        VideoEncoder.NVENC,
        VideoEncoder.QSV,
        VideoEncoder.VIDEOTOOLBOX,
    ):
        assert profile_for(enc).device_args() == []


def test_scale_expr_downscale_only_and_even_width() -> None:
    assert profile_for(VideoEncoder.LIBX264).scale_expr(720) == "scale=-2:'min(720,ih)'"
    assert profile_for(VideoEncoder.NVENC).scale_expr(720) == "scale=-2:'min(720,ih)'"
    # VideoToolbox takes ordinary frames, so it uses the plain CPU scale filter too.
    assert profile_for(VideoEncoder.VIDEOTOOLBOX).scale_expr(720) == "scale=-2:'min(720,ih)'"


def test_vaapi_scale_expr_uploads_to_gpu() -> None:
    assert (
        profile_for(VideoEncoder.VAAPI).scale_expr(1080)
        == "format=nv12,hwupload,scale_vaapi=-2:'min(1080,ih)'"
    )
