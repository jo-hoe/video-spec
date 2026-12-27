"""The resize handler: re-encode one input to a target resolution."""

from __future__ import annotations

from videospec.models.resize import ResizeOperation
from videospec.operations.base import OperationContext, OperationResult
from videospec.operations.registry import REGISTRY
from videospec.operations.resize import scale


@REGISTRY.register(ResizeOperation)
class ResizeHandler:
    """Re-encodes the input video to the operation's resolution preset (downscale-only)."""

    def run(self, op: ResizeOperation, ctx: OperationContext) -> OperationResult:
        argv = scale.build_scale_argv(ctx.tools, op, ctx.input_path, ctx.output_path)
        ctx.runner.run(argv)
        return OperationResult(output_path=ctx.output_path, artifacts=())
