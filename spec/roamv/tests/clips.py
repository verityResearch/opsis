"""Generated clips for the tests (needs FFmpeg). Nothing here is a test."""

from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import media

HAVE = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
X264 = ("-c:v", "libx264", "-pix_fmt", "yuv420p")


class Unavailable(Exception):
    """This FFmpeg build cannot write the clip: an encoder or an option is missing."""


def make(path, *args) -> Path:
    done = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", *map(str, args), str(path)],
                          capture_output=True, timeout=120)
    if done.returncode:
        raise Unavailable(done.stderr.decode("utf-8", "replace").strip()[-200:])
    return Path(path)


def numbered(size="96x54", frames=40, first=16, step=5, rate=10) -> tuple:
    """Input arguments for flat frames whose luma is first + step * frame number: no two frames alike."""
    return ("-f", "lavfi", "-i", f"color=c=black:s={size}:r={rate}:d={frames / rate},format=yuv420p,"
                                 f"geq=lum='{first}+N*{step}':cb=128:cr=128")


def pattern(size="96x54", rate=8, duration=2) -> tuple:
    return ("-f", "lavfi", "-i", f"testsrc2=size={size}:rate={rate}:duration={duration}")


def segment(path, size="96x54", frames=10, offset=0, sar="1", pix_fmt="yuv420p") -> Path:
    """An MPEG-TS piece at 10 frames a second, to be joined with others into a stream that changes."""
    return make(path, *pattern(size, 10, 2), "-vf", f"setsar={sar}", "-frames:v", frames, "-c:v", "libx264",
                "-pix_fmt", pix_fmt, "-bf", "0", "-g", "10", "-output_ts_offset", offset, "-f", "mpegts")


def joined(path, *parts) -> Path:
    Path(path).write_bytes(b"".join(Path(part).read_bytes() for part in parts))
    return Path(path)


def tone(duration=2) -> tuple:
    return ("-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={duration}")


def sequential(path, tail="", autorotate=False) -> bytes:
    """Every frame of the first video stream as RGB24, in order: no select filter and no frame counter."""
    done = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", *([] if autorotate else ["-noautorotate"]),
                           "-idct", "simple", "-i", str(path), "-map", "0:v:0", "-vf",
                           f"scale={media.conversion()},format=rgb24{tail}", "-fps_mode", "passthrough",
                           "-f", "rawvideo", "pipe:1"], capture_output=True, check=True, timeout=120)
    return done.stdout


def native_hashes(path) -> list:
    """SHA-256 of every frame of the first video stream as the decoder returns it, by FFmpeg's framehash."""
    done = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-noautorotate", "-idct", "simple", "-i", str(path),
                           "-map", "0:v:0", "-fps_mode", "passthrough", "-fflags", "+bitexact",
                           "-f", "framehash", "-hash", "sha256", "pipe:1"], capture_output=True, check=True, timeout=120)
    return [line.rsplit(",", 1)[1].strip() for line in done.stdout.decode().splitlines()
            if line.strip() and not line.startswith("#")]


def split(raw: bytes, size) -> list:
    length = size[0] * size[1] * 3
    assert len(raw) % length == 0, (len(raw), size)
    return [raw[at:at + length] for at in range(0, len(raw), length)]


def code_paths_differ(path) -> bool:
    """Whether this FFmpeg converts to RGB differently with its assembly than without it."""
    def first_frame(extra):
        done = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", *extra, "-i", str(path), "-map", "0:v:0",
                               "-frames:v", "1", "-vf", "format=rgb24", "-f", "rawvideo", "pipe:1"],
                              capture_output=True, check=True, timeout=120)
        return done.stdout
    return first_frame([]) != first_frame(["-cpuflags", "0"])


@contextmanager
def plain_c_path():
    """Run ffmpeg and ffprobe on their C code paths, as a build without assembly would."""
    with tempfile.TemporaryDirectory() as folder:
        for tool in ("ffmpeg", "ffprobe"):
            wrapper = Path(folder) / tool
            wrapper.write_text(f'#!/bin/sh\nexec "{shutil.which(tool)}" -cpuflags 0 "$@"\n')
            wrapper.chmod(0o755)
        before = os.environ["PATH"]
        os.environ["PATH"] = folder + os.pathsep + before
        try:
            yield
        finally:
            os.environ["PATH"] = before
