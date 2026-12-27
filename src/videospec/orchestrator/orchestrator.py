"""Orchestrate one spec: discover work items and process them concurrently."""

from __future__ import annotations

import logging
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from videospec.discovery.discovery import VideoDiscovery, WorkItem
from videospec.ffmpeg.encoders import VideoEncoder
from videospec.ffmpeg.ffprobe import FFprobe
from videospec.ffmpeg.runner import CommandRunner
from videospec.ffmpeg.tools import ToolPaths
from videospec.models.spec import Spec, VideoJob
from videospec.models.storyboard import Container
from videospec.operations.base import OperationContext
from videospec.operations.registry import OperationRegistry
from videospec.security.paths import PathResolver

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ItemOutcome:
    """Result of processing a single work item."""

    item: WorkItem
    ok: bool
    error: str | None = None


class _Progress:
    """Thread-safe completion counter for human-readable progress logging.

    A progress *bar* is a poor fit here: work runs concurrently and Docker Compose
    captures line-based, non-TTY logs. Speaking ``[done/total]`` lines with per-item
    timing read cleanly in that scenario and interleave sanely across workers.
    """

    def __init__(self, total: int) -> None:
        self._total = total
        self._done = 0
        self._lock = threading.Lock()

    def start(self, item: WorkItem) -> float:
        logger.info("processing %s", item.input_path.name)
        return time.monotonic()

    def finish(self, item: WorkItem, started_at: float, *, ok: bool) -> None:
        elapsed = time.monotonic() - started_at
        with self._lock:
            self._done += 1
            done = self._done
        status = "done" if ok else "FAILED"
        logger.info(
            "[%d/%d] %s %s (%.1fs)", done, self._total, status, item.input_path.name, elapsed
        )


class Orchestrator:
    """Runs a spec's single job across all discovered videos concurrently."""

    def __init__(
        self,
        resolver: PathResolver,
        runner: CommandRunner,
        tools: ToolPaths,
        registry: OperationRegistry,
        work_root: Path,
        encoder: VideoEncoder = VideoEncoder.LIBX264,
    ) -> None:
        self._resolver = resolver
        self._runner = runner
        self._tools = tools
        self._registry = registry
        self._work_root = work_root
        self._encoder = encoder
        self._discovery = VideoDiscovery(resolver, FFprobe(runner, tools))

    def run(self, spec: Spec) -> list[ItemOutcome]:
        """Process the spec; return an outcome per work item. Never raises per item."""
        container = _job_container(spec.job)
        items = self._discovery.expand(spec.job, container)
        if not items:
            logger.warning("no videos matched job input %r", spec.job.input)
            return []
        logger.info("processing %d video(s) with concurrency=%d", len(items), spec.concurrency)
        progress = _Progress(len(items))
        indexed = list(enumerate(items))
        with ThreadPoolExecutor(max_workers=spec.concurrency) as pool:
            return list(
                pool.map(lambda pair: self._process(spec.job, pair[0], pair[1], progress), indexed)
            )

    def _process(
        self, job: VideoJob, index: int, item: WorkItem, progress: _Progress
    ) -> ItemOutcome:
        work_dir = self._work_root / f"item-{index:04d}"
        staging = _staging_path(item.output_path)
        started_at = progress.start(item)
        ok = True
        error: str | None = None
        try:
            self._process_item(job, item, work_dir, staging)
        except Exception as exc:  # isolate one item's failure from its siblings
            logger.error("failed processing %s: %s", item.input_path, exc)
            ok, error = False, str(exc)
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)
            # Never leave a partial encode behind under any name. On success the staging
            # file has already been renamed to the final output, so this is a no-op then.
            staging.unlink(missing_ok=True)
        progress.finish(item, started_at, ok=ok)
        return ItemOutcome(item=item, ok=ok, error=error)

    def _process_item(self, job: VideoJob, item: WorkItem, work_dir: Path, staging: Path) -> None:
        item.output_path.parent.mkdir(parents=True, exist_ok=True)
        work_dir.mkdir(parents=True, exist_ok=True)
        # Operations write to a staging file in the output directory; the final name only
        # appears via an atomic rename once every operation has succeeded, so a crash or a
        # mid-encode glance never sees a partial file under the real name.
        for op in job.operations:
            handler = self._registry.handler_for(op)
            ctx = OperationContext(
                input_path=item.input_path,
                output_path=staging,
                work_dir=work_dir,
                runner=self._runner,
                tools=self._tools,
                resolver=self._resolver,
                encoder=self._encoder,
            )
            handler.run(op, ctx)
        # Same-filesystem (output dir) rename: atomic, so the final file is all-or-nothing.
        staging.replace(item.output_path)


def _staging_path(output_path: Path) -> Path:
    """A hidden, clearly-temporary sibling of ``output_path`` to encode into.

    The real extension is preserved (``clip.mp4`` -> ``.clip.part.mp4``) because ffmpeg
    chooses its output muxer from the filename extension; a ``.part`` *suffix* would leave
    it unable to pick a format. The leading dot hides the file and the ``.part`` marker
    keeps it obviously incomplete until the atomic rename to the final name.
    """
    return output_path.with_name(f".{output_path.stem}.part{output_path.suffix}")


def _job_container(job: VideoJob) -> Container:
    """The output container for the job, taken from its (single) operation."""
    return job.operations[0].container
