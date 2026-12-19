# Opsis audit for Claude · 2026-12-19

I reviewed the working tree based on `e6784ea`, including the uncommitted ROAMV
pipeline 2 changes. The most important fix is **A1**. An independent reader can
disagree with a frame hash even when all seven local checks pass. **A2** covers
unreadable stills and **A3** covers missing time in the source. These are the
three issues I would address before publishing packages with the new encoder.

The references below are relative to [spec/roamv](../spec/roamv/). The reviewed
Git blob prefixes were `e559515` for `media.py`, `169016c` for `encode.py` and
`b8d1308` for `verify.py`. Run the Bash examples in order from that directory
using Python 3.12.3, jsonschema 4.26.0 and FFmpeg/ffprobe 6.1.1-3ubuntu5
on x86-64 Linux to match my environment. They write to a fresh temporary
directory. A2 deliberately produces a failed check.

## A1 · High · Pipeline 2 can label converted bytes as the original frame

[media.py](../spec/roamv/media.py#L164) hashes the sequential decode and the
selected frames through FFmpeg output streams. When the input changes pixel
format, those streams can keep the first format. `decode` pairs their hashes
with the new `pix_fmt` from ffprobe. [verify.py](../spec/roamv/verify.py#L125)
runs the same conversion, so `source_resolution` accepts the mismatch.

On a 96×54 stream changing from `yuv420p` to `yuv444p` at ordinal 10, frame 19
claimed `yuv444p`. Its stored SHA-256 matched the 7,776-byte 4:2:0 conversion.
The independently decoded 4:4:4 frame had 15,552 bytes and a different digest.
The RGB previews matched the independent decode. A switch to `yuv420p10le`
also produced incorrect hash records.

```bash
D=$(mktemp -d)
make_segment() {
  ffmpeg -v error -f lavfi -i testsrc2=size=96x54:rate=10:duration=1 \
    -vf "setsar=$3" -c:v libx264 -pix_fmt "$4" -bf 0 -g 10 \
    -output_ts_offset "$2" -f mpegts "$D/$1.ts"
}
make_segment first 0 1 yuv420p
make_segment second 1 1 yuv444p
cat "$D/first.ts" "$D/second.ts" > "$D/mixed.ts"
python3 -B roamv.py encode "$D/mixed.ts" "$D/mixed"
python3 -B roamv.py check "$D/mixed" --media
python3 -B - "$D/mixed/manifest.json" <<'PY'
import json, sys
with open(sys.argv[1]) as f:
    print(json.load(f)["samples"]["video-f19"]["extensions"])
PY
for fmt in yuv444p yuv420p; do
  ffmpeg -v error -noautorotate -idct simple -i "$D/second.ts" -map 0:v:0 \
    -pix_fmt "$fmt" -fps_mode passthrough -f framehash -hash sha256 - | tail -1
done
```

**Compare each recorded digest** with the native raw frame
from a separately decoded segment. Require the declared format on both hash
paths or decline unsupported transitions before publishing. Check existing
size-only transitions separately, since they passed the independent comparison.

## A2 · High · The PNG path publishes an unreadable still

[encode.py](../spec/roamv/encode.py#L189) registers a PNG from probe metadata
and returns before decoding it. A truncated image can retain a readable header.
Encoding exits 0 and the resulting package fails `source_resolution` with exit
1. Two complete PNGs concatenated into one file also pass encoding and fail the
single-image check.

```bash
png=examples/summary/images/frame-1.png
head -c "$(( $(wc -c < "$png") * 6 / 10 ))" "$png" > "$D/cut.png"
python3 -B roamv.py encode "$D/cut.png" "$D/cut"
python3 -B roamv.py check "$D/cut" --media
```

**Decode exactly one complete raster** before `finish`, using
the same size and decode checks as the image reader. Require an error and no
published package for both inputs. A valid still should keep its original bytes.

## A3 · High · Coverage omits a measurable gap

[encode.py](../spec/roamv/encode.py#L353) assigns `all_samples` to the whole
span for thumbnail methods. [FORMAT.md §9](../spec/roamv/FORMAT.md#9-selection-and-coverage)
requires an issue for a source acquisition gap within such an interval. This
also affects the pre-existing `change` selection.

```bash
ffmpeg -v error -f lavfi -i testsrc2=size=96x54:rate=10:duration=4 \
  -vf "select='lt(n,10)+gte(n,30)'" -fps_mode vfr -c:v ffv1 "$D/gap.mkv"
ffprobe -v error -show_entries frame=pts_time,duration_time -of csv=p=0 \
  "$D/gap.mkv" | sed -n '10,11p'
python3 -B roamv.py encode "$D/gap.mkv" "$D/gap" --select change
cat "$D/gap/text/overview.txt"
python3 -B roamv.py check "$D/gap" --media
```

The frame at 0.9 s ends at 1.0 s. The next starts at 3.0 s. All seven levels
pass. The coverage record for `[0,4)` lists only `appearance_only`. The reported
`max_selected_gap` of 2.4 s measures spacing between selected samples.

**Report `[1,3)` in coverage and projected text.** Compare
exact PTS plus known duration with the next timestamp. Include a control where
one long frame covers the same interval, so irregular timing alone causes no warning.

## A4 · Medium · A change in pixel aspect ratio distorts later tiles

[media.frames](../spec/roamv/media.py#L119) omits frame-level sample aspect
ratios. [encode._write](../spec/roamv/encode.py#L326) applies the track's
initial value to every frame. I reproduced this on `e6784ea` too. The second
half of this clip needs twice the display width relative to its height.
All four tiles fill 96×54 rectangles
and all checks pass. The last two should fit as 96×27 inside the same cells.

```bash
make_segment wide 1 2 yuv420p
cat "$D/first.ts" "$D/wide.ts" > "$D/aspect.ts"
ffprobe -v error -show_entries frame=sample_aspect_ratio -of csv=p=0 "$D/aspect.ts"
python3 -B roamv.py encode "$D/aspect.ts" "$D/aspect"
grep '^tile ' "$D/aspect/text/overview.txt"
python3 -B roamv.py check "$D/aspect" --media
```

**Check each rectangle against its frame's display aspect ratio.**
Apply the reciprocal for quarter turns. If the implementation cannot
represent a change, report the limitation or decline the input.

## A5 · Medium · A one-frame video skips conversion warnings

[encode.py](../spec/roamv/encode.py#L319) takes the single-frame exit before
`source_issues`. Both clips below lose the alpha channel in preview conversion.
Only the two-frame package mentions `alpha_dropped`.

```bash
for count in 1 2; do
  ffmpeg -v error -f lavfi -i 'color=red@0.5:size=96x54:rate=5:duration=1,format=bgra' \
    -c:v ffv1 -pix_fmt bgra -frames:v "$count" "$D/alpha$count.mkv"
  python3 -B roamv.py encode "$D/alpha$count.mkv" "$D/alpha$count"
  grep -c alpha_dropped "$D/alpha$count/manifest.json"
done
```

**Attach applicable loss warnings to the sample** when
there is no sheet. Check single-frame alpha, high bit depth and HDR inputs.

## A6 · Medium · A filename still decides the media type within a container family

[encode.container](../spec/roamv/encode.py#L47) trusts any suffix in the
demuxer's group. Copying `gap.mkv` from A3 to `gap.webm` changes the declared type
from `video/x-matroska` to `video/webm`. Both inputs are the same FFV1 Matroska
file. Renaming the MP4 in `tests/fixtures/pipeline1-uniform/media` to `fake.mov`
likewise changes `video/mp4` to `video/quicktime` while its major brand remains
`isom`. This is one part of R8 in the [upgrade plan](UPGRADE-PLAN.md).

```bash
cp "$D/gap.mkv" "$D/gap.webm"
python3 -B roamv.py encode "$D/gap.webm" "$D/renamed"
grep -m 1 media_type "$D/gap/manifest.json" "$D/renamed/manifest.json"
```

**Extend the misnamed-input test** with these within-family pairs.
Use the actual container subtype where known and a
conservative fallback where the demuxer name alone cannot distinguish it.

## Smaller findings

| Impact | Reproduction | Suggested check |
| --- | --- | --- |
| New checker limit | [check.within_limits](../spec/roamv/check.py#L99) at `3bf9b1a` accepts a time-map offset numerator of `"9" * 1000` and reports `integer_digits` for `"-" + "9" * 1000`. The minus sign counts as a digit. A 1,001-digit string in `title` gets the same error. | Count digits without the sign. If the limit targets core integer strings, leave free text outside that check. |
| Thumbnail portability | [media.Thumbnails](../spec/roamv/media.py#L237) calls `os.pread` directly. In a separate Python process with that attribute removed, both encoding A3 and checking its package raised `AttributeError`. This simulates a missing API. | Exercise a file seek and read fallback on a platform without `pread`. |
| Test coverage | [test_pipeline.py](../spec/roamv/tests/test_pipeline.py#L352) requests `testsrc2=size=97x55`. ffprobe reports 96×54 with the test's FFV1 command here. | Use RGB `testsrc` and assert the input dimensions before checking the round trip. |
| Existing stereo scoring | [seethrough.points](../experimental/stereo/seethrough.py#L30) gives an equal pair of measured disparities credit whenever B is nearer. With both disparities 6, swapping true depths 8 and 12 flips `ordered` from false to true. | Score ties as unordered in future runs. Neither matcher produced a tied pair on layouts 200–215 in my rerun. |

## Verification and limits

| Scope | Result |
| --- | --- |
| ROAMV | All 45 unit tests on `e6784ea` passed. In a standalone copy of the working tree, 72 unit tests and 4 reference-media checks passed without skips. |
| Conformance | `tests/make_conformance.py --check` passed. Tests matched the expected results for 77 cases, including 64 expected failures and one unsupported extension. |
| Examples | All three metadata checks exited 0. The linked asset was unavailable as expected. The hand-authored summary's explicit selection produced the expected `unsupported` result with `--media`. |
| Media paths | 21 additional short clips encoded with `--select change` verified with CPU optimizations disabled via `-cpuflags 0`. This exercises another code path on the same build. |
| Evaluation | I ran `evaluate.py prepare` on the base commit and working copy. All 240 requests had identical prompts, image paths and image bytes. The answer keys matched. All 96 package manifests changed. |
| Stereo | Three tests passed. Both demo packages passed all seven levels and the demo paired four previews. I reran the 128 held-out pairs with a tie counter. The sheet-scene error rates through the lattice reproduced at 3.06% and 1.97%. |
| Legacy | All four Python self-tests ran. Crossing and approach reproduced the checked-in PNGs byte for byte. Unity review was limited to source inspection. |

I did not rerun model inference, compile the Unity adapters or test another
architecture or FFmpeg release. This report applies to the reviewed snapshot.
The implementation and fixtures remained with the Claude session.

## Follow-up review · 2026-12-19 · pipeline 2 and reader

Base `e6784ea3afbfc9a18d34cb0bfe4e2f2540c01198`, no staged changes. I
rechecked the working files against the temporary copy used for these probes.
Tested under `spec/roamv/`: `media.py` (`978fef6`), `encode.py` (`169016c`),
`verify.py` (`3be4fa2`), `selection.py` (`bf451e4`), `check.py` (`aa93417`),
`read.py` (`35e2138`), `roamv.py` (`98a0bc4`), the schema, updated summary,
conformance files, pipeline 1 fixtures and tests including `test_pipeline.py`
(`fd45790`) and `test_read.py` (`1950c70`). Same environment as above.

### High priority

- **A1 still reproduces.** In a new mixed-format TS, ordinals 12 and 19
  matched the separate segments' PTS and RGB but not the native bytes. At 19,
  the stored digest began `6590188a0ebc` (4:2:0), versus `3de304d05ae3`
  (4:4:4). All seven levels passed. The size-only control preserved all four
  selected frames' native bytes and RGB.
- **A2 still reproduces.** Both a 60% PNG and two concatenated PNGs were
  published, then failed source resolution. The base refused the truncated file.
- **A3 affects both new selectors.** Repeat A3 with `--select binned` and
  `--select segments`: neither reports the missing interval [1,3) even though
  both claim analysis of [0,4). Both pass all checks. The omission for
  `change` is inherited. Include leading/trailing holes when other streams
  extend the span, or limit analyzed intervals to actual coverage.
- **B1 · First presented dimensions.** [encode._write](../spec/roamv/encode.py#L287)
  uses the stream probe both for the record and as the nominal sheet size;
  [verify.resolve_sources](../spec/roamv/verify.py#L92) checks the same probe.
  In the example below the first three frames are 96×54, but the stream
  probe says 48×28. All seven levels pass and the writer flags frame **zero**
  for disagreeing with its own stream. The base refused this input. Use the
  first presented frame on both paths per FORMAT §5. Check the stream size
  and first tile as well as all preview sizes. In this run PTS, hashes and RGB
  matched the separately decoded segments at ordinals 0, 4, 8 and 12.

Run these probes from `spec/roamv`. Use a fresh directory for each run.

```bash
D=$(mktemp -d)
part() {
  ffmpeg -v error -f lavfi -i "testsrc2=size=$2:rate=10:duration=2" \
    -vf "setsar=$5" -frames:v "$3" -c:v libx264 -bf 0 -g 10 \
    -output_ts_offset "$4" -f mpegts "$D/$1.ts"
}
part a 96x54 3 0 1
part b 48x28 10 0.3 1
cat "$D/a.ts" "$D/b.ts" > "$D/early.ts"
ffprobe -v error -show_entries stream=width,height -of csv=p=0 "$D/early.ts"
ffprobe -v error -show_entries frame=pts,width,height -of csv=p=0 "$D/early.ts" | head -5
python3 -B roamv.py encode "$D/early.ts" "$D/early"
python3 -B roamv.py check "$D/early" --media
cat "$D/early/text/overview.txt"
```

### Other confirmed media and selection issues

| Location | Trigger and observed result | Regression check |
| --- | --- | --- |
| [media.source](../spec/roamv/media.py#L147) | Run `part near 96x54 10 95436 1` above. FFprobe reports first PTS −568592; FFmpeg with `-correct_ts_overflow 0` sees 8589366000. Encoding returns zero selected frames. The clip never crosses the wrap and the base encodes and verifies it. | Apply the same wrap convention when probing and selecting. Check a clip near the 33-bit boundary and one crossing it. |
| [encode._write](../spec/roamv/encode.py#L284), [verify.reproduce](../spec/roamv/verify.py#L275) | Encode a 96×54 H.264 MP4 with `-pix_fmt yuv444p -bf 0 -bsf:v h264_metadata=display_orientation=insert:rotate=90`. FFprobe reports a frame display matrix but no track matrix. The record says identity applied; the preview stays 96×54 instead of 54×96. At 180° the base applied the rotation and the new encoder does not. | Compare with FFmpeg's autorotated sequential RGB for both angles; if frame matrices cannot be applied, report the limitation instead of claiming success. |
| [encode._write](../spec/roamv/encode.py#L338) | New A4 variant: `part c 96x54 10 0 1`, `part d 48x28 10 1 2`, concatenate the TS files. With `--select change --tiles 8` the base refused. Now the last three tiles are 48×28 while the issue claims the shape is preserved. | Fit the later 2:1 SAR frames at 96×28, not at the first run's 1:1 SAR. |
| [encode._write](../spec/roamv/encode.py#L366) | Encode FFV1 Matroska at 30 fps with `-vf 'setpts=floor(N/2)*2/(30*TB)' -fps_mode passthrough`. Intact, independently matched frames get `decode_failure` in text because the **output** rawvideo muxer warns of repeated DTS. | Separate output diagnostics from input failures. Retain the truncated-source test as a positive control. |
| [media.decode](../spec/roamv/media.py#L195) | Give 20 96×54 frames the same PTS with `-vf setpts=0 -fps_mode passthrough` in Matroska. With two tiles, the encoder and verifier each buffered 311,040 RGB bytes (all 20) and copied every candidate into a shot. | Keep memory bounded while disambiguating equal PTS; retain only ordinals 0 and 19. |
| [verify.Sources.shots](../spec/roamv/verify.py#L51) | With a 96×54 package, 32-pixel tiles and `media.MAX_PIXELS` lowered to 5,000, a spy saw `media.decode` run before the preview limit returned unsupported. With only frame hashes and no previews the limit never fired. | Bound selected rasters from the frame table before materializing RGB, including later size changes. |
| [selection.binned](../spec/roamv/selection.py#L79) | Four times 0, 0.1, 0.2, 3.9 s with four tiles yield four selections and `satisfied`, although two bins are empty. Generate at 10 fps with `select='lt(n,3)+eq(n,39)'` and VFR. | Enforce the bin policy even at the budget boundary, or state and account for a fallback. |
| [encode.depth](../spec/roamv/encode.py#L68) | Use `-c:v png -pix_fmt rgb48be` in Matroska. When FFprobe omits `bits_per_raw_sample`, the index reports 8 bits and the sheet omits `bit_depth_reduced`. Also confirmed for `gray16be` and `rgba64be`. | Require 16 bits per component and the reduction issue; keep an 8-bit control. |
| [encode.container](../spec/roamv/encode.py#L47) | New A6 variant: strip the suffix from a ProRes MOV with major brand `qt  `. The base said octet-stream; now it is packaged as MP4. | Check the brand on extensionless and misleadingly named MOV/MP4 files. |

A5 (one-frame alpha), the signed digit limit, missing `os.pread` and the
nominally odd-sized test above still reproduce. The RGB `testsrc` control really
was 97×55 and passed. The missing-API check was simulated, not a Windows run.
On Windows, [make_conformance.on_disk](../spec/roamv/tests/make_conformance.py#L79)
also uses native backslash keys against the generator's slash keys; compare
relative paths in POSIX form. This last point is from path semantics.

### Reader

- [read.frame](../spec/roamv/read.py#L98): encode a PNG, remove only the
  optional `samples.image.image`, then request `frame PACKAGE image`. Source
  resolution passes but the reader reports no still (2). For a native image
  use the stream's whole asset, with the same identity checks; keep a video
  with no preview unavailable.
- [read.load](../spec/roamv/read.py#L37): replacing a copy of the minimal
  manifest with revision r2 just after semantic validation produced an r1
  reply carrying r2's digest. Compute the digest from exactly the bytes
  parsed. Simulate replacement in validation and assert the r1 digest.
- [read.load](../spec/roamv/read.py#L36): append 64 MiB of spaces to the
  linked manifest in a copy. `inspect` exits 1 (`manifest_bytes`) instead
  of 2 as `check` does. Test all three reader operations with a lowered cap.

### Follow-up checks and limits

84 ROAMV tests, four fixture checks, conformance regeneration check, three
metadata examples and three stereo tests passed without skips. The summary's
explicit selection still returns 2 with media checks. I checked new packages
level by level and ran both stereo demo packages (all levels pass, four pairs).
Model-free `evaluate.py prepare` on the base and working copy produced equal
`requests.json`, `truth.json` and all 528 distinct requested image files.
I reran the `1/2` text-path case after `slow_mutations.py` changed to
`f4a70c5`: it now reports an integrity failure, not a harness crash. I did
not run the full optional mutation suite, inference, Unity, another platform
or a second FFmpeg release. All generated media stayed outside the checkout.

### Optional cross-build runner

I also ran [tests/cross_build.py](../spec/roamv/tests/cross_build.py)
(`5b58fd0`) on this release's normal and `-cpuflags 0` paths, with the worker
count limited to four. Each of the four matrix cells passed 26/26 cases.
The old size-change package was unsupported on both paths; the other two old
packages passed on the normal path and were unsupported on the C path.
Two failures concern the runner, not package contents:

- **Build identity.** Give `main` two paths ending in `bin` (e.g.
  `v1/bin`, `v2/bin`). In a run limited to the four H.264 4:2:0 jobs,
  the second set of encodes failed on existing output directories and every
  cell printed 8/8. Assign unique build keys for directories and results, or
  reject ambiguous labels before launching jobs.
- **Missing clip.** When `make_clips` reports `h264-420.mp4` missing,
  `main` still schedules its two new selectors. Simulating that return
  produced an uncaught `KeyError`. Test the missing-encoder case and require
  an explicit skip or a clear prerequisite failure.
