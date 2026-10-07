"""Blender render orchestration: RDKit conformer → scene JSON → headless Blender (Cycles) → ffmpeg.

Builds the command lines (pure, testable) and runs them in batches so a Spot reclaim loses one
frame batch, not the whole turntable."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

SCRIPT = Path(__file__).with_name("blender_scene.py")
FRAME_BATCH = 24
FPS = 30


class RenderError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class RenderSettings:
    resolution: int = 1080
    samples: int = 128
    frames: int = 120
    gpu: bool = True


def blender_executable() -> str:
    exe = os.environ.get("BLENDER_BIN") or shutil.which("blender")
    if not exe:
        raise RenderError("Blender not found: set BLENDER_BIN or install blender in the render image")
    return exe


def blender_command(exe: str, scene_json: Path, out_dir: Path, s: RenderSettings, *, still: bool = False, start: int = 1, end: int = 0) -> list[str]:
    cmd = [exe, "-b", "-noaudio", "-P", str(SCRIPT), "--", str(scene_json), str(out_dir), "--resolution", str(s.resolution), "--samples", str(s.samples), "--frames", str(s.frames)]
    if s.gpu:
        cmd.append("--gpu")
    if still:
        cmd.append("--still")
    else:
        cmd += ["--start", str(start), "--end", str(end or s.frames)]
    return cmd


def ffmpeg_command(frames_dir: Path, out_file: Path, fps: int = FPS) -> list[str]:
    return ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(frames_dir / "frame_%04d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-crf", "18", "-movflags", "+faststart", str(out_file)]  # fmt: skip


def frame_batches(total: int, size: int = FRAME_BATCH, done: set[int] | None = None) -> list[tuple[int, int]]:
    """Inclusive (start, end) batches covering frames not already rendered."""
    done = done or set()
    todo = [f for f in range(1, total + 1) if f not in done]
    batches: list[tuple[int, int]] = []
    for f in todo:
        if batches and f == batches[-1][1] + 1 and f - batches[-1][0] < size:
            batches[-1] = (batches[-1][0], f)
        else:
            batches.append((f, f))
    return batches


def run(cmd: list[str], timeout: int) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)  # noqa: S603
    if r.returncode != 0:
        raise RenderError(f"{Path(cmd[0]).name} failed ({r.returncode}): {(r.stderr or r.stdout)[-400:]}")
    return r.stdout
