#!/usr/bin/env python3
"""Dual opsis: one ordinary ROAMV package per eye plus stereo.json beside them.
Neither package is altered, so the format needs no change. python3 -B demo.py OUT"""
import hashlib
import json
import struct
import subprocess
import sys
import zlib
from pathlib import Path

ROAMV = Path(__file__).resolve().parents[2] / "spec" / "roamv"
sys.path.insert(0, str(ROAMV))
import evaluate as E  # noqa: E402
import render as R  # noqa: E402
import stereo as S  # noqa: E402

FRAMES = 8


def moving(n):
    return [R.Plane("backdrop", (80, 115, 95), 0.35, 30.0),
            R.Round("ball", (200, 80, 60), 0.08, (-2.5 + 0.6 * n, 0, 8.0 - 0.4 * n), 0.8),
            R.Box("block", (70, 140, 200), 0.08, (1.2, -1, 8), (2.8, 0.6, 9))]


def rgb_of(png):
    """RGB bytes of a PNG, decoded by ffmpeg."""
    return subprocess.run(["ffmpeg", "-v", "error", "-i", str(png), "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"],
                          capture_output=True, check=True).stdout


def main(out):
    out.mkdir(parents=True)
    for eye, x in (("left", 0.0), ("right", R.BASELINE)):
        data = b"".join(R.render(moving(n), x)[0] for n in range(FRAMES))
        subprocess.run(["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{R.W}x{R.H}",
                        "-r", "4", "-i", "pipe:0", "-c:v", "libx264rgb", "-crf", "0", str(out / f"{eye}.mp4")],
                       input=data, check=True)
        subprocess.run([sys.executable, "-B", str(ROAMV / "roamv.py"), "encode", str(out / f"{eye}.mp4"),
                        str(out / f"{eye}.roamv"), "--origin", "unknown"], check=True)
        subprocess.run([sys.executable, "-B", str(ROAMV / "roamv.py"), "check", str(out / f"{eye}.roamv"),
                        "--media"], check=True)
    previews = {e: sorted(p for p in (out / f"{e}.roamv").rglob("video-*.png"))
                for e in ("left", "right")}
    pairs = []
    for left, right in zip(previews["left"], previews["right"]):
        name = f"depth-{len(pairs)}.png"
        tile = S.depth_tile(S.match(rgb_of(left), rgb_of(right), R.W, R.H))
        (out / name).write_bytes(E.write_png(R.W, R.H, tile))
        pairs.append(dict(left=str(left.relative_to(out)), right=str(right.relative_to(out)), depth=name))
    manifests = {e: hashlib.sha256((out / f"{e}.roamv" / "manifest.json").read_bytes()).hexdigest()
                 for e in previews}
    (out / "stereo.json").write_text(json.dumps(dict(
        format="opsis-stereo-sidecar/0", dominant_eye="left", focal_px=R.F, baseline=R.BASELINE,
        depth_tile=f"gray = disparity*255/{S.MAXD}, red = unknown; depth = focal_px*baseline/disparity",
        manifests_sha256=manifests, pairs=pairs), indent=1))
    print("pairs:", len(pairs))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
