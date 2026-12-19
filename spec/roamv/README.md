# ROAMV Standalone Draft

ROAMV packages video and related media without tying it to a capture system,
game engine, programming language, or model. This directory contains the complete
**0.1.0-draft.1 sealed core** draft and has no imports from the rest of the
repository.

- [FORMAT.md](FORMAT.md): normative behavior and semantic rules.
- [manifest.schema.json](manifest.schema.json): JSON Schema Draft 2020-12.
- [examples](examples/README.md): embedded, summary, and linked reference packages.
- [conformance](conformance/README.md): valid and invalid manifests with recorded results, as data.
- [second-reader](second-reader/README.md): the first three levels and the text projection again, in JavaScript, written by an AI agent from the specification text without sight of the checker.
- [check.py](check.py): draft checker with per-level results.
- [encode.py](encode.py): video file to package; [roamv.py](roamv.py) is the command line.
- [read.py](read.py): `inspect`, `frame` and `clip` on a package, without decoding media.
- [media.py](media.py), [selection.py](selection.py), [verify.py](verify.py): FFmpeg pipelines, frame selection and the media-level checks.
- [tests](tests): see [Tests](#tests).

## Encode a Video

Needs Python 3.10 or later and `ffmpeg`/`ffprobe` 5.1 or later on the path. No
Python packages are needed to encode; if `jsonschema` is present, the output is
validated. The tests have been run under Python 3.10 and 3.12.

```bash
python3 roamv.py encode input.mp4 recording.roamv --tiles 4 --tile-width 320
python3 roamv.py check recording.roamv --media
```

The package holds an unchanged copy of the input, up to `--tiles` frames as
full-resolution PNG previews, and one sheet with its text per video stream. The
output directory must be new or empty. A PNG image as input gives a package with
one still and no sheet.

| `--select` | Frames |
| --- | --- |
| `uniform` (default) | At evenly spaced instants from the first frame to the last |
| `change` | The first and last frame, then repeatedly the frame whose 64x36 RGB thumbnail differs most from those already chosen |
| `binned` | One frame from each of `--tiles` equal stretches of time: the first, the last, and between them the frame least like those already taken |
| `segments` | One frame from each run of frames that stay within a noise floor of the run's first frame; the number of runs is stated |

`check --media` repeats the selection and fails on different tiles. No selection
has been shown to improve a model's answers in a confirmatory test; see
[the evaluation](../../eval/PREREG.md), which is outside this self-contained
directory. The run count of `segments` is the number of times the picture moved
away from where a run began. On steady motion that is every frame; it is not a
count of events.

### How previews are made

The encoder writes pipeline `2`, recorded as the `version` of its process records.

- A frame is selected by its timestamp, never by a filter's frame counter. Every
  selected frame is then required to equal the frame at the same position in a
  separate sequential decode. A mismatch stops the encoder; nothing is written.
- Each selected sample carries the extension `roamv-encode.frame-hash.v1`: the
  SHA-256 of the frame as FFmpeg's decoder returns it (with `-idct simple`, in the
  pixel format and size stated beside it, as FFmpeg's `framehash` muxer hashes it).
  No reader needs the extension. The checker uses it to confirm the frame.
- Conversion to RGB uses fixed scaler options
  (`accurate_rnd+full_chroma_int+bitexact`, chroma taken as centred). With them,
  every FFmpeg build tried writes the same pixels; see
  [FFmpeg builds](#ffmpeg-builds).
- A frame's display matrix, or the stream's when the frame carries none, is
  applied after conversion by moving pixels. Quarter turns and mirrors are
  applied; any other matrix is declared and the frame is shown as decoded.
- A stream may change frame size, pixel format, pixel aspect ratio or
  orientation part-way. Each frame keeps its own raster. In the sheet each tile
  has its own frame's display shape, centred in a cell that has the shape of the
  first frame.
- The media type and the file name of the packaged copy come from what the file
  says it is (the brand of an ISO media file, the DocType of a Matroska or WebM
  file), not from the name it arrived under. A file whose kind cannot be told is
  stored as `application/octet-stream`.

### What the encoder declares

Issue codes are labels, not instructions. The encoder writes these, on the sheet,
its coverage record or a sample:

| Code | Meaning |
| --- | --- |
| `not_analyzed`, `appearance_only` | How the frames were chosen, and that no selection detects events |
| `appearance_segments` | The number of runs the `segments` selection found |
| `source_gap` | An interval in which no frame is presented, going by the durations FFmpeg reports; with more than eight, the eight longest and a count |
| `decode_failure` | What ffprobe reported while it decoded every frame, for example a file that ends early |
| `color_unspecified` | Colour conversion used the decoder's defaults |
| `audio_not_shown` | The source has audio; sheets show video frames only |
| `alpha_dropped`, `bit_depth_reduced`, `hdr_not_tone_mapped`, `interlaced_source` | What conversion to 8-bit RGB did not carry over |
| `orientation_not_applied`, `orientation_varies` | A display matrix that could not be applied, or frames that carry different ones |
| `frame_size`, `frame_shape_varies` | A frame of another size than the stream record, and a sheet whose tiles differ in shape |
| `analysis_intervals_truncated` | More than 1,024 separate intervals with frames; the first 1,024 are listed |

When fewer tiles than `--tiles` result, `unmet` says why in numbers that are true
of the stream. The `index` process record lists, per video stream, the pixel
format, bit depth, pixel aspect ratio, display matrix, field order and colour
tags, the runs of differing frame shape, and any decoder messages.

### What the encoder does not do

- No event, object, or motion understanding. With uniform selection events between
  tiles can be missed (coverage `not_run`). The other selections look only at
  appearance: they take one of several identical events and can ignore very
  small ones.
- No transcripts, captions, annotations, or audio sample ranges. Audio streams are
  described but not shown.
- Subtitle and data tracks stay inside the copied source but get no stream record.
- No linked mode. Timestamp resets (multiple epochs) and video frames without
  timestamps are refused; an MPEG program stream with B-frames is such a file.
- No tone mapping, deinterlacing or alpha compositing. Each loss is declared.
- A stream that changes frame size or pixel format more than 31 times is refused,
  as is one where more than 64 frames beyond the selected ones share a selected
  frame's timestamp.
- With audio in the source, the ends of the span follow how the decoder treats
  priming and padding samples. That changed in FFmpeg 8.1 and 9.0, so the same
  input can give a span that differs by a few milliseconds under another release.
  Frames, previews and sheets are not affected.
- Long inputs are read in full more than once. See [Long inputs](#long-inputs).
- Playlist and image-sequence inputs are refused.

## Check a Package

From this directory, with Python 3.10 or later:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -B check.py examples/summary
.venv/bin/python -B -m unittest discover -s tests -v
```

Without `--media`, no media framework or network access is used by the checker. The schema has no
external references. FFmpeg is needed for `--media`, the
encoder and its tests (skipped when absent), and the reference media, not to
parse the format or run the core tests.

| Level | Supplied Checker |
| --- | --- |
| JSON | UTF-8, duplicate keys, finite numbers, valid Unicode |
| Schema | Required fields, types, closed core records |
| Semantics | References, exact timing, source lineage, layout, coverage |
| Integrity | Local file length, SHA-256, PNG header dimensions |
| Text | Exact projection of current sheet records |
| Source resolution | With `--media`: video and audio track records, frame ordinals and PTS, recorded frame hashes, audio ranges, PNG images. Data streams unsupported |
| Derivative reproduction | With `--media`: previews, tile placement and sheets written by `encode.py`, compared as exact RGB. Other pipelines unsupported |

Exit status is `0` for completed checks without failures, `1` for failure, and
`2` for something that could not be verified (an unsupported required extension,
a manifest beyond the checker's size limits, or with `--media` an unsupported or
unavailable media level). Without `--media`, a
linked source can be `unavailable` with exit status `0`; callers MUST inspect the level results rather than equating
zero with complete verification. Integrity checks are not full PNG decoding.

A recorded frame hash that the source does not reproduce fails source
resolution under the FFmpeg version the package records, and is `unsupported`
under any other. A pass at derivative reproduction says that the stored pixels
are what the named pipeline produces from the recorded samples of the packaged
source. It says
nothing about the `parameters` of a process record, which describe a procedure
and are not compared with anything. The FFmpeg version recorded there is the
package's own claim.

The checker reports `unsupported`, not a failure, for a manifest over 64 MiB,
more than one million records, an integer field over 1,000 digits, nesting deeper
than the interpreter allows, and at the media levels a frame or image over 64
megapixels. The last is decided from recorded and probed sizes before anything of
that size is decoded.

This is not a hardened untrusted-input service. Readers still need resource
limits and safe media decoding. Annotation truth, synchronization measurements,
and processing-history claims cannot be established by structural validation.

### Packages of the first encoder

Packages written before pipeline 2 record version `1`. The checker still runs
that pipeline for them, unchanged. Its colour conversion differs between CPU
architectures and between FFmpeg's assembly and plain C code, by up to 4 levels
per channel in what was measured, and it selects frames by a counter that
restarts when a stream changes frame size. So for a version `1` package:

| Finding | Result |
| --- | --- |
| Pixels equal the reproduction | `pass` |
| Pixels differ under another FFmpeg version than the one recorded | `unsupported`, as before |
| The machine is not x86-64 | `unsupported` |
| Every channel is within 4 levels | `unsupported`: an edit that small cannot be told from another code path |
| Larger differences, same FFmpeg version, x86-64 | `fail` |
| The source changes frame size | `unsupported`: the previews may not show the frames their records name |

An untouched package of either pipeline is never reported as failed for one of
these reasons. Three such packages are kept under `tests/fixtures`.

### FFmpeg builds

`tests/cross_build.py` encodes 17 generated clips with up to four selections
under each build, requires the same package from every build, and checks every
package under every build. On 2026-12-19 all 36 clip and selection pairs passed
all seven levels in each of the 144 pairings of these builds, and each build
wrote the same package:

- Ubuntu's FFmpeg `6.1.1-3ubuntu5` on x86-64, and the same program forced to its
  plain C code with `-cpuflags 0`;
- static x86-64 builds of 5.1.2, 6.1.1, 7.1, 8.0, 8.1, 9.0 and 9.1;
- static arm64 builds of 6.1.1, 7.1 and 8.0, run under QEMU user-mode emulation.

The unit tests and the fixture checks also pass under each of the twelve. On the
same day they passed on GitHub's hosted x86-64 and arm64 runners under 5.1.2,
6.1.1, 7.1, 8.1 and 9.1, where the 36 packages written on each architecture were
checked and written again on the other without a difference. That run belongs to
the repository's workflow, which is outside this directory. The
clips cover H.264 (4:2:0, 4:2:2, full range, with a display matrix on the track
and one carried by the frames), 10-bit HEVC with an HDR transfer tag, 10-bit
FFV1, an odd-sized 4:2:0 stream, VP9, interlaced MPEG-2, MPEG-4, MJPEG, variable
frame rate, a gap, timestamps across the wrap of a 33-bit clock, and streams that
change frame size, pixel format and pixel aspect ratio.

Limits of that evidence: every clip is generated; arm64 was emulated here and
ran natively only on GitHub's runners; no Windows or macOS build and no hardware
decoder was tried; and no
set of options can promise what a future libswscale does. FFmpeg 4.4 and earlier
lack options the tools need and are refused with a message that says so.

```bash
python3 -B tests/cross_build.py DIR [DIR ...]   # each DIR holds an ffmpeg and an ffprobe
python3 -B tests/cross_build.py --write OUT     # packages to carry to another machine
python3 -B tests/cross_build.py --check OUT     # check carried packages and encode them again here
```

### Long inputs

Thumbnails and decoded frames are kept in temporary files and read one at a
time. The list of frames that ffprobe reports is held in memory, and time limits
grow with the input's duration. An input is decoded in full three times with
uniform selection and four times with the others.

One measurement, on 2026-12-19: a generated two-hour input (640x360, 30 fps,
216,000 frames, AAC audio, 1.8 GB) on a 24-thread x86-64 machine with FFmpeg
6.1.1.

| Step | Time | Peak memory |
| --- | --- | --- |
| `encode`, uniform, 4 tiles | 84 s | 359 MB |
| `check --media` on that package | 81 s | 251 MB |
| `encode --select change`, 4 tiles | 176 s | 359 MB |
| `check --media` on that package | 168 s | 251 MB |

Peak memory is the largest of the Python process and the FFmpeg processes it
started. Change selection also wrote 216,000 thumbnails, 1.5 GB, to a temporary file.

## Read a Package

```bash
python3 roamv.py inspect recording.roamv           # streams, spans, sheets, selection status, issue codes
python3 roamv.py frame recording.roamv video-f0    # a sample's identity and the path of its still
python3 roamv.py clip recording.roamv whole        # where a span lies in each of its streams
```

These need `jsonschema` and no FFmpeg. A manifest is used only after it passes
the JSON, schema and semantic levels. Every reply names the package, its revision
and the SHA-256 of the manifest bytes that were validated. Output is ASCII JSON,
so a character that could hide or reorder text arrives as a visible escape.

- `frame` hands out a path only after the file's length and hash match. A sample
  with no still in the package is `unavailable` (exit status 2); nothing is
  decoded and nothing is invented.
- `clip` cuts nothing. It maps the span's interval through each stream's time
  maps to the exact range of native timestamps inside it, half-open, and names
  the asset. `actual` is null: the boundaries a decoder or a stream copy really
  gives are for whoever extracts the media to record.

## Tests

```bash
python3 -B -m unittest discover -s tests -v      # 111 tests, about 90 s
python3 -B tests/verify_reference_media.py -v    # the bundled fixture against FFmpeg; not picked up by discover
python3 -B tests/make_conformance.py --check     # conformance/ matches tests/cases.py
node second-reader/run-conformance.mjs           # the second reader alone; needs Node 18 or later
python3 -B tests/slow_mutations.py --media       # single-value changes to manifests; minutes
python3 -B tests/cross_build.py DIR [DIR ...]    # see FFmpeg builds
```

- `test_core.py` and `test_read.py` need no FFmpeg. They cover the checker's
  rules, each error code, the size limits and the reader.
- `test_conformance.py` holds the files under `conformance/` to their recorded
  results and to the tables they are generated from, and runs the second reader
  over them when Node.js is installed.
- `test_encode.py` and `test_pipeline.py` generate clips with FFmpeg and are
  skipped without it. `test_pipeline.py` compares stored previews with decodes
  that do not come from the encoder: a plain sequential decode, the separately
  decoded pieces of a joined stream, FFmpeg's own filters for a display matrix.

## Remaining Scope

The sealed core is ready for implementation review, not a compatibility promise.
Still needed before stabilization: readers written by other people, a writer
beyond the video-file case, real footage in the test corpus, runs on other
operating systems, and frames without timestamps.
Live publication, archive-native indexing, editorial timelines, stereo, pose,
and other specialized media features need separately specified extensions.

## License

MIT, as the `LICENSE` file at the repository root. Keep that notice when copying this directory.
