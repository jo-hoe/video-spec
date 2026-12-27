"""ResizeHandler orchestration with a fake runner."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest

from tests.conftest import FakeRunner, probe_duration_response
from videospec.ffmpeg.runner import CommandRunner, CompletedCommand, ProgressCallback
from videospec.ffmpeg.tools import ToolPaths
from videospec.models.resize import ResizeOperation, Resolution
from videospec.operations.base import OperationContext
from videospec.operations.resize.handler import ResizeHandler


def _context(tmp_path: Path, runner: CommandRunner, tools: ToolPaths) -> OperationContext:
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    return OperationContext(
        input_path=tmp_path / "in.mp4",
        output_path=tmp_path / "out.mkv",
        work_dir=work_dir,
        runner=runner,
        tools=tools,
        resolver=None,  # type: ignore[arg-type]  # handler does not use the resolver
    )


def test_handler_runs_single_ffmpeg_encode(tmp_path: Path, tools: ToolPaths) -> None:
    op = ResizeOperation(quality=Resolution.P720)
    runner = FakeRunner()
    ctx = _context(tmp_path, runner, tools)

    result = ResizeHandler().run(op, ctx)

    assert [call[0] for call in runner.calls] == ["ffmpeg"]
    argv = runner.calls[0]
    assert "scale=-2:'min(720,ih)'" in argv
    assert result.output_path == ctx.output_path
    assert result.artifacts == ()


class _ProgressFakeRunner(FakeRunner):
    """A FakeRunner that also implements run_with_progress, emitting scripted elapsed times."""

    def __init__(self, elapsed_seconds: Sequence[float]) -> None:
        super().__init__()
        self._elapsed = elapsed_seconds

    def run_with_progress(
        self, argv: Sequence[str], on_progress: ProgressCallback
    ) -> CompletedCommand:
        self.calls.append(tuple(argv))
        for elapsed in self._elapsed:
            on_progress(elapsed)
        return CompletedCommand(argv=tuple(argv), returncode=0, stdout="", stderr="")


def test_handler_logs_progress_when_runner_supports_it(
    tmp_path: Path, tools: ToolPaths, caplog: pytest.LogCaptureFixture
) -> None:
    op = ResizeOperation(quality=Resolution.P720)
    # Duration 100s; emit elapsed times spaced beyond the 5s log step so each is logged.
    runner = _ProgressFakeRunner(elapsed_seconds=[10.0, 50.0, 100.0])
    runner.on("ffprobe", probe_duration_response(100.0))
    ctx = _context(tmp_path, runner, tools)

    with caplog.at_level("INFO"):
        ResizeHandler().run(op, ctx)

    messages = [r.getMessage() for r in caplog.records]
    assert any("in.mp4: 10% (00:00:10/00:01:40)" in m for m in messages)
    assert any("in.mp4: 50% (00:00:50/00:01:40)" in m for m in messages)
    assert any("in.mp4: 100% (00:01:40/00:01:40)" in m for m in messages)

