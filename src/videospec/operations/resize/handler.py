"""The resize handler: re-encode one input to a target resolution."""

from __future__ import annotations

import logging

from videospec.ffmpeg.ffprobe import FFprobe
from videospec.ffmpeg.runner import ProgressRunner
from videospec.models.resize import ResizeOperation
from videospec.operations.base import OperationContext, OperationResult
from videospec.operations.registry import REGISTRY
from videospec.operations.resize import progress, scale

logger = logging.getLogger(__name__)

# Only log a progress line once this much output time has advanced, to keep logs readable.
_PROGRESS_LOG_STEP_SECONDS = 5.0


@REGISTRY.register(ResizeOperation)
class ResizeHandler:
    """Re-encodes the input video to the operation's resolution preset (downscale-only)."""

    def run(self, op: ResizeOperation, ctx: OperationContext) -> OperationResult:
        argv = scale.build_scale_argv(
            ctx.tools, op, ctx.input_path, ctx.output_path, ctx.encoder
        )
        runner = ctx.runner
        if isinstance(runner, ProgressRunner):
            self._run_with_progress(ctx, runner, argv)
        else:
            runner.run(argv)
        return OperationResult(output_path=ctx.output_path, artifacts=())

    def _run_with_progress(
        self, ctx: OperationContext, runner: ProgressRunner, argv: list[str]
    ) -> None:
        duration = FFprobe(ctx.runner, ctx.tools).duration_seconds(ctx.input_path)
        name = ctx.input_path.name
        last_logged = -_PROGRESS_LOG_STEP_SECONDS

        def on_progress(elapsed: float) -> None:
            nonlocal last_logged
            if elapsed - last_logged < _PROGRESS_LOG_STEP_SECONDS:
                return
            last_logged = elapsed
            logger.info(
                "%s: %d%% (%s/%s)",
                name,
                progress.percent(elapsed, duration),
                progress.format_hms(elapsed),
                progress.format_hms(duration),
            )

        runner.run_with_progress(argv, on_progress)
