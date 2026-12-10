#!/usr/bin/env python3
"""ROAMV command line: encode a video into a package, or check a package."""

from __future__ import annotations

import argparse
import json
import sys

import check
import encode
import media


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    pack = commands.add_parser("encode", help="video file to package directory")
    pack.add_argument("video")
    pack.add_argument("package", help="output directory (new or empty)")
    pack.add_argument("--tiles", type=int, default=4, help="sheet tile budget (default 4)")
    pack.add_argument("--tile-width", type=int, default=320, help="maximum tile width (default 320)")
    pack.add_argument("--id", help="package id (default: from the file name)")
    pack.add_argument("--revision", default="r1")
    pack.add_argument("--origin", default="unknown",
                      choices=["recorded", "screen_capture", "generated", "imported", "unknown"])
    pack.add_argument("--select", default="uniform", choices=["uniform", "change"],
                      help="uniform time (default) or the most different-looking frames")
    verify = commands.add_parser("check", help="validate a package")
    verify.add_argument("package")
    verify.add_argument("--media", action="store_true",
                        help="also decode sources and reproduce derivatives (needs FFmpeg)")
    args = parser.parse_args(argv)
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
