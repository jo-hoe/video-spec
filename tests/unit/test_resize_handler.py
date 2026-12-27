"""ResizeHandler orchestration with a fake runner."""

from __future__ import annotations

from pathlib import Path

from tests.conftest import FakeRunner
from videospec.ffmpeg.tools import ToolPaths
from videospec.models.resize import ResizeOperation, Resolution
from videospec.operations.base import OperationContext
from videospec.operations.resize.handler import ResizeHandler


def _context(tmp_path: Path, runner: FakeRunner, tools: ToolPaths) -> OperationContext:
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
