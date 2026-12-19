#!/usr/bin/env python3
"""Encode under each FFmpeg build, check under every build, and require one answer everywhere.

    python3 -B tests/cross_build.py DIR [DIR ...]     builds that are all on this machine
    python3 -B tests/cross_build.py --write OUT       packages by the FFmpeg on PATH, to carry elsewhere
    python3 -B tests/cross_build.py --check OUT       check carried packages with the FFmpeg on PATH

Each DIR holds an `ffmpeg` and an `ffprobe` (programs or wrapper scripts); its name labels the
build. Clips are made with the FFmpeg on PATH. For every clip and selection the script requires

  - the same package from every build, apart from the recorded FFmpeg version;
  - all seven levels to pass when any build checks the package of any other.

For a clip with audio the first requirement covers streams, samples, tiles and images only. Which
audio samples a decoder presents at the two ends of a stream changed in FFmpeg 8.1 and 9.0, so the
span's ends, and the records computed from them, can differ by a few milliseconds between releases.

It also checks the packages under tests/fixtures, written by the first pipeline, under every build:
those may pass or be unsupported, and must not fail. Exit status 0 when all of that holds.
A slow check, not part of `unittest discover`.
"""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import clips

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
SIZE = "160x90"


def recipes(folder: Path) -> dict:
    """Name -> arguments for clips.make. Later entries may read earlier files."""
    src, sound = clips.pattern(SIZE, 10, 2), clips.tone(2)
    first, second = folder / "part1.ts", folder / "part2.ts"
    return {
        "h264-420.mp4": (*src, *sound, *clips.X264, "-bf", "2"),
        "h264-422.mp4": (*src, "-c:v", "libx264", "-pix_fmt", "yuv422p"),
        "h264-full.mp4": (*src, "-c:v", "libx264", "-pix_fmt", "yuvj420p"),
        "hevc-10bit-pq.mkv": (*src, "-vf", "setparams=color_trc=smpte2084", "-c:v", "libx265", "-x265-params",
                              "log-level=error", "-pix_fmt", "yuv420p10le"),
        "ffv1-10bit.mkv": (*src, "-c:v", "ffv1", "-pix_fmt", "yuv420p10le"),
        "vp9.webm": (*src, "-c:v", "libvpx-vp9", "-b:v", "300k"),
        "mpeg2-fields.mkv": (*clips.pattern(SIZE, 25, 1), "-c:v", "mpeg2video", "-flags", "+ilme+ildct", "-q:v", "3"),
        "mpeg4.avi": (*src, "-c:v", "mpeg4", "-q:v", "3"),
        "mjpeg.avi": (*src, "-c:v", "mjpeg", "-q:v", "3"),
        "vfr.mkv": (*clips.pattern(SIZE, 30, 2), "-vf", "select='not(mod(n,7))+lt(n,9)+gt(n,50)'",
                    "-fps_mode", "vfr", *clips.X264),
        "turned.mp4": ("-display_rotation", "90", "-i", folder / "h264-420.mp4", "-c", "copy"),
        "odd-420.mkv": ("-f", "lavfi", "-i", "testsrc=size=97x55:rate=5:duration=1", "-c:v", "ffv1",
                        "-pix_fmt", "yuv420p"),
        "message-turn.mp4": (*clips.pattern("96x54", 10, 1), "-c:v", "libx264", "-pix_fmt", "yuv444p", "-bf", "0",
                             "-g", "5", "-bsf:v", "h264_metadata=display_orientation=insert:rotate=90"),
        "near-wrap.ts": (*clips.pattern("96x54", 10, 2), *clips.X264, "-bf", "2", "-g", "10",
                         "-output_ts_offset", "95442", "-f", "mpegts"),
        "gap.mkv": (*clips.pattern("96x54", 10, 4), "-vf", "select='lt(n,10)+gte(n,30)'", "-fps_mode", "vfr",
                    "-c:v", "ffv1"),
        "part1.ts": (*clips.numbered(SIZE, 10, 20, 10), *clips.X264, "-bf", "0", "-g", "10", "-f", "mpegts"),
        "part2.ts": (*clips.numbered("80x46", 10, 125, 10), *clips.X264, "-bf", "0", "-g", "10",
                     "-output_ts_offset", "1", "-f", "mpegts"),
        "sizes.ts": (first, second),  # joined below
        "part3.ts": (*clips.pattern(SIZE, 10, 1), "-vf", "setsar=2", "-c:v", "libx264", "-pix_fmt", "yuv444p",
                     "-bf", "0", "-g", "10", "-output_ts_offset", "1", "-f", "mpegts"),
        "formats.ts": (first, folder / "part3.ts"),  # a change of pixel format and of pixel aspect ratio
    }


def make_clips(folder: Path) -> tuple[dict, list]:
    made, missing = {}, []
    for name, args in recipes(folder).items():
        try:
            if name in ("sizes.ts", "formats.ts"):
                (folder / name).write_bytes(args[0].read_bytes() + args[1].read_bytes())
            else:
                clips.make(folder / name, *args)
        except (clips.Unavailable, OSError) as reason:
            missing.append(f"{name}: {str(reason).splitlines()[-1][:100]}")
            continue
        if not name.startswith("part"):
            made[name] = folder / name
    return made, missing


def labels(builds: list) -> list:
    """A distinct name for each build directory: its own name, with parents added while names collide."""
    builds = [Path(build).absolute() for build in builds]
    for depth in range(1, 1 + max(len(build.parts) for build in builds)):
        names = ["-".join(build.parts[-depth:]).replace("/", "") for build in builds]
        if len(set(names)) == len(names):
            return names
    return [f"{name}-{at}" for at, name in enumerate(names)]


def plan(made: dict) -> list:
    """(clip, selection) pairs to run, for the clips that could be made."""
    jobs = [(name, how) for name in made for how in ("uniform", "change")]
    if "h264-420.mp4" in made:
        jobs += [("h264-420.mp4", "binned"), ("h264-420.mp4", "segments")]
    return jobs


def tool(build, *args) -> subprocess.CompletedProcess:
    """Run roamv.py under a build directory, or under the FFmpeg on PATH when build is None."""
    env = dict(os.environ)
    if build is not None:
        env["PATH"] = f"{Path(build).resolve()}{os.pathsep}{os.environ['PATH']}"
    return subprocess.run([sys.executable, "-B", str(ROOT / "roamv.py"), *map(str, args)], env=env,
                          capture_output=True, text=True, timeout=3600)


def levels(done: subprocess.CompletedProcess) -> dict:
    try:
        return json.loads(done.stdout)["levels"]
    except (ValueError, KeyError):
        return {"error": (done.stderr or done.stdout).strip()[-200:]}


def comparable(package: Path):
    """What must match across builds: the manifest without the recorded FFmpeg version, or, for a
    source with audio, its streams, samples, tiles and images."""
    def strip(value):
        if isinstance(value, dict):
            return {key: strip(item) for key, item in value.items() if key != "ffmpeg_version"}
        return [strip(item) for item in value] if isinstance(value, list) else value
    manifest = strip(json.loads((package / "manifest.json").read_text()))
    if not any(stream["kind"] == "audio" for stream in manifest["streams"].values()):
        return manifest
    return {"streams": manifest["streams"], "samples": manifest["samples"],
            "images": {key: asset for key, asset in manifest["assets"].items() if asset["media_type"] == "image/png"},
            "sheets": {key: (sheet["layout"], sheet["tiles"], sheet["selection"])
                       for key, sheet in manifest["sheets"].items()}}


def write(out: Path) -> int:
    """Packages of every clip and selection by the FFmpeg on PATH, each with its source inside."""
    out.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as scratch:
        made, missing = make_clips(Path(scratch))
        for line in missing:
            print(f"not made by the FFmpeg on PATH, left out: {line}")
        failed = 0
        for clip, how in plan(made):
            done = tool(None, "encode", made[clip], out / f"{clip}-{how}", "--select", how, "--tile-width", "96")
            failed += bool(done.returncode)
            if done.returncode:
                print(f"encode {clip} --select {how}: {done.stderr.strip()[-160:]}")
    print(f"{len(list(out.iterdir()))} packages in {out}")
    return 1 if failed or not plan(made) else 0


def check(out: Path) -> int:
    """Check carried packages here, and encode each one's source again here: same answer, same package."""
    problems, count = [], 0
    with tempfile.TemporaryDirectory() as scratch:
        for package in sorted(path for path in out.iterdir() if (path / "manifest.json").is_file()):
            count += 1
            found = levels(tool(None, "check", package, "--media"))
            if set(found.values()) != {"pass"}:
                problems.append(f"{package.name}: {({k: v for k, v in found.items() if v != 'pass'})}")
            manifest = json.loads((package / "manifest.json").read_text())
            how = {method: name for name, method in (("uniform", "uniform_time"), ("change", "farthest_frame"),
                                                     ("binned", "binned_farthest"), ("segments", "change_segments"))}
            selected = how[next(iter(manifest["sheets"].values()))["selection"]["method"]]
            source = package / manifest["assets"]["source"]["location"]["path"]
            again = Path(scratch) / package.name
            done = tool(None, "encode", source, again, "--select", selected, "--tile-width", "96",
                        "--id", manifest["id"])
            if done.returncode:
                problems.append(f"{package.name}: encoding its source here failed: {done.stderr.strip()[-160:]}")
            elif comparable(again) != comparable(package):
                problems.append(f"{package.name}: encoding its source here gives another package")
        for fixture in sorted(FIXTURES.glob("pipeline1-*")):
            found = levels(tool(None, "check", fixture, "--media"))
            if found.get("source_resolution") != "pass" or \
                    found.get("derivative_reproduction") not in ("pass", "unsupported"):
                problems.append(f"{fixture.name} (first pipeline): {found}")
    print(f"{count} carried packages checked and encoded again; {len(problems)} problems")
    for line in problems[:40]:
        print("  " + line)
    return 1 if problems or not count else 0


def main(argv) -> int:
    if len(argv) == 2 and argv[0] in ("--write", "--check"):
        return (write if argv[0] == "--write" else check)(Path(argv[1]))
    builds = [Path(arg) for arg in argv]
    if len(builds) < 1 or not all((b / "ffmpeg").exists() and (b / "ffprobe").exists() for b in builds):
        print(__doc__)
        return 2
    name = dict(zip(builds, labels(builds)))
    problems = []
    with tempfile.TemporaryDirectory() as scratch, ThreadPoolExecutor(os.cpu_count() or 4) as pool:
        scratch = Path(scratch)
        (scratch / "in").mkdir()
        made, missing = make_clips(scratch / "in")
        for line in missing:
            print(f"not made by the FFmpeg on PATH, left out: {line}")
        jobs = plan(made)
        if not jobs:
            print("no clip could be made with the FFmpeg on PATH, so nothing was compared")
            return 2

        def encode(build, clip, how):
            target = scratch / "out" / name[build] / f"{clip}-{how}"
            return tool(build, "encode", made[clip], target, "--select", how, "--tile-width", "96"), target

        wrote = {(b, clip, how): pool.submit(encode, b, clip, how) for b in builds for clip, how in jobs}
        packages = {}
        for (build, clip, how), future in wrote.items():
            done, target = future.result()
            if done.returncode:
                problems.append(f"encode {clip} --select {how} under {name[build]}: {done.stderr.strip()[-160:]}")
            else:
                packages[build, clip, how] = target
        for clip, how in jobs:
            same = {name[b]: comparable(packages[b, clip, how]) for b in builds if (b, clip, how) in packages}
            reference = next(iter(same.values()), None)
            for label, manifest in same.items():
                if manifest != reference:
                    problems.append(f"{clip} --select {how}: the package written under {label} differs from "
                                    f"the one written under {next(iter(same))}")

        checks = {(wrote_by, clip, how, by): pool.submit(tool, by, "check", package, "--media")
                  for (wrote_by, clip, how), package in packages.items() for by in builds}
        passed = {(a, b): [0, 0] for a in builds for b in builds}
        for (wrote_by, clip, how, by), future in checks.items():
            found = levels(future.result())
            cell = passed[wrote_by, by]
            cell[1] += 1
            if set(found.values()) == {"pass"}:
                cell[0] += 1
            else:
                bad = {level: result for level, result in found.items() if result != "pass"}
                problems.append(f"{clip} --select {how}, written under {name[wrote_by]}, "
                                f"checked under {name[by]}: {bad}")

        old = {(fixture.name, by): pool.submit(tool, by, "check", fixture, "--media")
               for fixture in sorted(FIXTURES.glob("pipeline1-*")) for by in builds}
        seen = {}
        for (fixture, by), future in old.items():
            found = levels(future.result())
            result = found.get("derivative_reproduction", "error")
            if found.get("source_resolution") != "pass":
                result = f"source_resolution {found.get('source_resolution', 'error')}"
            seen[fixture, by] = result
            if result not in ("pass", "unsupported"):
                problems.append(f"{fixture} (first pipeline) checked under {name[by]}: {found}")

    width = max(len(label) for label in name.values()) + 2
    print(f"\n{len(jobs)} clip and selection pairs. Rows: written under. Columns: checked under. "
          "Cells: packages with all seven levels passing.")
    print(" " * width + "".join(f"{name[b]:>{width}}" for b in builds))
    for a in builds:
        print(f"{name[a]:<{width}}" + "".join(f"{'{}/{}'.format(*passed[a, b]):>{width}}" for b in builds))
    print("\nPackages of the first pipeline (tests/fixtures): derivative reproduction under each build.")
    for fixture in sorted({key[0] for key in seen}):
        print(f"  {fixture:<24}" + "  ".join(f"{name[b]}: {seen[fixture, b]}" for b in builds))
    print(f"\n{len(problems)} problems")
    for line in problems[:40]:
        print("  " + line)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
