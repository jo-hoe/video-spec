# video-spec

[![CI](https://github.com/jo-hoe/video-spec/actions/workflows/ci.yml/badge.svg)](https://github.com/jo-hoe/video-spec/actions/workflows/ci.yml)
[![License: MIT NON-AI](https://img.shields.io/badge/License-MIT%20NON--AI-yellow.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![Checked with mypy](https://img.shields.io/badge/mypy-strict-blue.svg)](https://mypy-lang.org/)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

A Dockerized, one-shot **ffmpeg-orchestration service** that edits one or many videos
according to a YAML spec. The first operation generates **storyboard
sprite sheets** (frames sampled at a fixed interval, tiled into a grid) plus a **WebVTT**
storyboard track, and **embeds both into the output video container** for scrubber-preview
support.

The service is a *wrapper* around ffmpeg — there is no interactive CLI. You provide a YAML
spec and input videos via mounted volumes; the container runs once, processes everything,
and exits with a status code.

## How it works

```
docker compose run --rm videospec
```

- Reads a spec from `VIDEOSPEC_SPEC_PATH` (default `/work/spec/spec.yaml`).
- Discovers input videos from the job's `input` (a single file or a directory, optionally
  recursive). Non-video files in a directory are probed and skipped.
- Runs each video through the job's operation pipeline, in parallel up to the spec's
  `concurrency` (default 1).
- Writes outputs under `VIDEOSPEC_OUTPUT_ROOT` (default `/work/output`), mirroring the
  input tree for directory sources.
- Encodes into a hidden `.<name>.part` file in the output directory and only renames it
  to the final name once the whole pipeline succeeds — so an in-progress or crashed encode
  never leaves a partial file under the real name (the rename is atomic, same filesystem).

## Spec

Exactly one `job`. Every operation argument has a sensible default — only `type` is
required.

```yaml
version: 1
concurrency: 4            # videos processed in parallel (default 1)
log_level: INFO           # DEBUG|INFO|WARNING|ERROR (optional; overrides env default)
job:
  input: clips            # a directory, or a single file like clips/demo.mp4
  output: clips           # output directory (outputs mirror the input tree)
  recursive: true         # discover videos in subfolders (default false)
  operations:
    - type: storyboard    # defaults: interval_seconds=10, columns=5, rows=5,
                          # tile_width=160, tile_height=90, jpeg_quality=4, container=mkv
```

At `INFO` (the default) each video is announced when it starts and reports a
`[done/total]` line with elapsed time when it finishes, so a Docker Compose run shows
speaking progress across the batch:

```
INFO ... processing 25 video(s) with concurrency=4
INFO ... processing clip-01.mp4
INFO ... [1/25] done clip-01.mp4 (12.4s)
```

### `storyboard` operation

| field              | type            | default | meaning                                    |
| ------------------ | --------------- | ------- | ------------------------------------------ |
| `type`             | `"storyboard"`  | —       | operation discriminator (required)         |
| `interval_seconds` | int > 0         | `10`    | sample one frame every N seconds           |
| `columns`          | int > 0         | `5`     | sprite-sheet grid columns                  |
| `rows`             | int > 0         | `5`     | sprite-sheet grid rows                     |
| `tile_width`       | int > 0         | `160`   | thumbnail width in pixels                  |
| `tile_height`      | int > 0         | `90`    | thumbnail height in pixels                 |
| `jpeg_quality`     | int 2..31       | `4`     | ffmpeg JPEG qscale (lower = better)        |
| `sprite_basename`  | string          | `storyboard` | output sprite/VTT base name           |
| `container`        | `mkv` \| `mp4`  | `mkv`   | output container                           |

**Container note:** MKV reliably embeds the sprite sheet(s) as attachments plus a native
`webvtt` subtitle stream. MP4 is best-effort — the VTT becomes a `mov_text` track and the
first sprite rides as cover art; most web players expect *sidecar* sprite+VTT files for
MP4, so prefer MKV for embedded storyboards.

### `resize` operation

Re-encodes a video to a standard resolution preset, from **144p up to 8K**. Scaling is
**downscale-only** — the aspect ratio is preserved (width is derived automatically and kept
even for H.264) and a source already at or below the target height is left unchanged, so
smaller sources are never upscaled.

| field       | type               | default   | meaning                                      |
| ----------- | ------------------ | --------- | -------------------------------------------- |
| `type`      | `"resize"`         | —         | operation discriminator (required)           |
| `quality`   | resolution preset  | `1080p`   | target height (see below)                    |
| `crf`       | int 0..51          | `23`      | quality (lower = better, 0 lossless)         |
| `preset`    | encode preset      | `medium`  | encode speed vs. compression                 |
| `container` | `mkv` \| `mp4`     | `mkv`     | output container                             |

`quality` is one of: `144p`, `240p`, `360p`, `480p`, `720p`, `1080p`, `1440p`, `2160p`
(4K), `4320p` (8K). `preset` is one of libx264's presets: `ultrafast`, `superfast`,
`veryfast`, `faster`, `fast`, `medium`, `slow`, `slower`, `veryslow`.

**`crf` (quality)** targets a constant *perceived quality* and lets the bitrate float
per scene. Lower = better quality + bigger file; higher = smaller + more loss. The scale
is roughly logarithmic — **+6 ≈ half the file size**, −6 ≈ double. Rules of thumb: `17–18`
visually lossless (large), `20–23` the sweet spot for most content (`23` is the default),
`26–28` smaller/streaming-grade, `30+` visibly degraded.

**`preset` (effort)** trades CPU time for compression efficiency *at the same `crf`* — a
slower preset produces a smaller file for equal quality, it does **not** change the quality
target, only how hard the encoder searches. `crf` barely affects runtime; `preset` is what
drives it. `slower` is roughly 3× the time of `medium`; `veryslow` adds little over
`slower`.

While a `resize` encode runs, progress is logged at `INFO` so a long transcode is legible
in `docker logs`:

```
INFO ... Yellowjackets - S04E01.mp4: 45% (00:13:20/00:29:40)
```

#### GPU (hardware) encoding

By default `resize` encodes on the **CPU with `libx264`** — portable and byte-reproducible on
any host. GPU acceleration is **opt-in**: set `VIDEOSPEC_HWACCEL=auto` and the service
autodetects a hardware H.264 encoder — NVIDIA NVENC, Intel QuickSync, VAAPI (Intel/AMD on
Linux), or Apple VideoToolbox (Apple silicon / macOS) — using it when one is both built into
ffmpeg and able to initialise on the present hardware, and falling back to `libx264` when
none is. The selected encoder is logged at `INFO`.

`VIDEOSPEC_HWACCEL` accepts:

| value               | effect                                                              |
| ------------------- | ------------------------------------------------------------------- |
| `none` *(default)*  | encode on the CPU with `libx264` (deterministic, reproducible)      |
| `auto`              | autodetect a usable hardware encoder, else `libx264`                |
| `nvenc`             | force NVIDIA NVENC                                                   |
| `qsv`               | force Intel QuickSync                                                |
| `vaapi`             | force VAAPI                                                          |
| `videotoolbox`      | force Apple VideoToolbox                                             |

A forced hardware encoder (`nvenc`/`qsv`/`vaapi`/`videotoolbox`) is still probed once at
startup; if it is not built into ffmpeg or cannot initialise (no device/driver), the run
exits with a clear config error rather than failing mid-encode.

**On quality parity.** `crf` and `preset` are a single, encoder-agnostic quality *intent*,
translated to each encoder's native control (libx264 `-crf`, NVENC `-cq`, QSV and VAAPI
`-global_quality` with VAAPI on ICQ rate control, and `preset` mapping to NVENC's `p1–p7`).
Apple VideoToolbox is the exception: its `-q:v` runs on an inverted `1..100` scale, so `crf`
is remapped (lower `crf` → higher `q:v`). The same `crf` therefore produces **similar, not
identical** results across encoders: exact file size and visual quality differ between CPU
and GPU — and even between GPU generations and driver versions — because each encoder has its
own internal quality model. Hardware encoders also trade some compression efficiency for
speed, so at the same `crf` a GPU file is typically a little larger than libx264's for
comparable quality. The CPU default keeps output reproducible regardless of the host.

To let the container see the GPU, uncomment the matching block in
[`docker-compose.yml`](docker-compose.yml) (NVIDIA needs the NVIDIA Container Toolkit on the
host; Intel/AMD pass through `/dev/dri`) and set `VIDEOSPEC_HWACCEL=auto` (or a specific
encoder). Exposing a GPU alone does nothing until hwaccel is enabled.

## Local development

Requires ffmpeg on PATH for integration tests only.

```bash
python -m venv .venv && . .venv/Scripts/activate      # (Windows Git Bash)
pip install -e ".[dev]"
ruff check .
mypy src
pytest                       # unit tests + coverage (integration deselected)
pytest -m integration        # real ffmpeg (needs ffmpeg/ffprobe on PATH)
```

Optionally install the git pre-commit hook, which runs the same gate as CI (ruff lint +
format check, `mypy --strict`, unit tests) before each commit. `pre-commit` is a standalone
dev tool (install with `pipx install pre-commit` or `pip install pre-commit`):

```bash
pre-commit install           # one-time; thereafter runs automatically on `git commit`
pre-commit run --all-files   # run the gate manually across the whole repo
```

## Docker

```bash
docker compose build
cp spec.example.yaml spec/spec.yaml   # starter config; edit as needed
# drop your videos under ./input
docker compose run --rm videospec
# outputs appear under ./output
```

A ready-to-copy starter config lives at [`spec.example.yaml`](spec.example.yaml); a fuller
annotated example is in [`examples/storyboard.spec.yaml`](examples/storyboard.spec.yaml).

### Troubleshooting

- **`Permission denied: '/work/tmp/item-XXXX'`** — the scratch dir must be writable by the
  non-root user (uid 10001). The provided `docker-compose.yml` mounts it as
  `tmpfs: /work/tmp:mode=1777`. If you run the image with a raw `docker run --tmpfs`, pass
  a writable mode: `--mount type=tmpfs,destination=/work/tmp,tmpfs-mode=1777`.
- **`cannot read spec file '/work/spec/spec.yaml'`** — the spec volume isn't mounted where
  expected. Ensure your spec is at the host path mounted to `/work/spec` (or point
  `VIDEOSPEC_SPEC_PATH` elsewhere). On Windows/Git Bash, use real drive paths (e.g.
  `D:\...`) for `-v` mounts, not MSYS `/tmp`.
- **Output directory nested inside the input** — keep `recursive: false` so discovery
  doesn't descend into (and reprocess) your output subfolder.

## Architecture

- `models/` — strict, immutable Pydantic models; operations are a discriminated union on
  `type`. No parameter accepts more than one type.
- `operations/` — `OperationHandler` protocol + a registry; each operation self-registers.
  Adding an operation is a new model + handler + registry line; the core never changes.
- `ffmpeg/` — a `CommandRunner` protocol (mockable) that only ever runs `argv` lists
  (never a shell), plus an `ffprobe` wrapper.
- `security/paths.py` — the single choke point confining every spec-supplied path to its
  mounted root (rejects `..`, absolute paths, symlink escapes).
- `discovery/` — expands a job's file-or-directory source into confined work items.
- `orchestrator/` — runs work items concurrently; one failure never aborts the others.
