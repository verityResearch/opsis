#!/usr/bin/env python3
"""ROAMV command line: encode a video into a package, check a package, or read one."""

from __future__ import annotations

import argparse
import json
import sys

import check
import encode
import media
import read


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    pack = commands.add_parser("encode", help="video file, or PNG image, to package directory")
    pack.add_argument("video")
    pack.add_argument("package", help="output directory (new or empty)")
    pack.add_argument("--tiles", type=int, default=4, help="sheet tile budget (default 4)")
    pack.add_argument("--tile-width", type=int, default=320, help="maximum tile width (default 320)")
    pack.add_argument("--id", help="package id (default: from the file name)")
    pack.add_argument("--revision", default="r1")
    pack.add_argument("--origin", default="unknown",
                      choices=["recorded", "screen_capture", "generated", "imported", "unknown"])
    pack.add_argument("--select", default="uniform", choices=sorted(encode.SELECTIONS),
                      help="uniform time (default); change: the most different-looking frames; "
                           "binned: one such frame per equal stretch of time; segments: one frame per "
                           "run of similar frames")
    verify = commands.add_parser("check", help="validate a package")
    verify.add_argument("package")
    verify.add_argument("--media", action="store_true",
                        help="also decode sources and reproduce derivatives (needs FFmpeg)")
    look = commands.add_parser("inspect", help="what a package holds: streams, spans, sheets, issues")
    look.add_argument("package")
    still = commands.add_parser("frame", help="a sample's identity and the checked path of its still")
    still.add_argument("package")
    still.add_argument("sample")
    cut = commands.add_parser("clip", help="where a span lies in each of its streams; nothing is cut")
    cut.add_argument("package")
    cut.add_argument("span")
    cut.add_argument("--stream", action="append", help="only this stream of the span (repeatable)")
    args = parser.parse_args(argv)
    if args.command in ("inspect", "frame", "clip"):
        try:
            if args.command == "inspect":
                reply = read.inspect(args.package)
            elif args.command == "frame":
                reply = read.frame(args.package, args.sample)
            else:
                reply = read.clip(args.package, args.span, args.stream)
        except ImportError:
            print("unavailable: jsonschema is not installed, so the package cannot be validated", file=sys.stderr)
            return 2
        except (check.Unsupported, RecursionError) as error:
            print(f"unsupported: {error or 'nesting deeper than this reader handles'}", file=sys.stderr)
            return 2
        except (ValueError, OSError) as error:
            print(f"error: {error}", file=sys.stderr)
            return 1
        # ASCII output: a character that could hide or reorder text arrives as a visible escape.
        print(json.dumps(reply, indent=2))
        return 2 if reply.get("result") == "unavailable" else 0
    if args.command == "check":
        report = check.check_package(check.Path(args.package), media_checks=args.media)
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return check.exit_code(report)
    try:
        output = encode.encode(args.video, args.package, tiles=args.tiles, tile_width=args.tile_width,
                               package_id=args.id, revision=args.revision, origin=args.origin,
                               select=args.select)
    except (media.MediaError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    # The encoder's own output must conform, including any user-supplied id.
    try:
        report = check.check_package(output)
    except ImportError:
        print(f"wrote {output} (not validated: jsonschema is not installed)", file=sys.stderr)
        return 0
    if check.exit_code(report):
        print(json.dumps(report["errors"], indent=2), file=sys.stderr)
        return 1
    print(f"wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
