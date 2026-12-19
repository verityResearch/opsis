# Audit and Upgrade Plan

An audit of this repository at commit `e6784ea`, carried out on 2026-12-18, a
staged plan that follows from it, and a record of what was carried out on
2026-12-19. It uses the convention of [ROAMV-PLAN.md](ROAMV-PLAN.md): a probe,
what it showed, and the consequence.

Sections 1 to 6 describe commit `e6784ea` and are left as written, so their
findings and reproducing commands apply to that commit. The status section that
follows says what has changed since. Where a statement comes from outside
reading and not from a probe run here, it says so and names the source.

## Status on 2026-12-19

The plan was carried out in the working tree. Nothing was committed by the
session that did it. A separate reviewing session read the work part-way
([CODEX-AUDIT.md](CODEX-AUDIT.md)); its findings were reproduced, fixed and given
regression tests, and are counted below.

### Decisions

Section 5 listed nine. The maintainer answered three; the rest took the plan's
default and are open to being changed.

| | Decision | Taken by |
| --- | --- | --- |
| 1 | This document stays separate from ROAMV-PLAN.md | Default |
| 2 | Streams that change frame size are supported, not refused. Changes of pixel format, pixel aspect ratio and orientation are supported the same way | Maintainer; the extension to the other three followed from the review |
| 3 | The `unmet` text was corrected and uniform selection left as it is, so nothing that existing packages verify to changed | Default |
| 4 | Packages of the first encoder: `pass` when pixels match; otherwise `unsupported` on a machine that is not x86-64, when every channel is within 4 levels, when the source changes frame size, or under another FFmpeg version; `fail` only for larger differences on x86-64 under the recorded version | Left to the implementer by the maintainer |
| 5 | The fixture previews were regenerated; `examples/summary` is revision `r2` | Default |
| 6 | The per-frame hash is an extension (`roamv-encode.frame-hash.v1`), not a core field. No record shape changed, so the version string stays `0.1.0-draft.1`; FORMAT.md section 14 lists what its text gained. The plan had expected a `draft.2` | Default, and a departure from stage U4 as planned |
| 7 | A CI workflow was added. Its first run on GitHub, on 2026-12-19, passed. No tool configuration was added at the root | Default |
| 8 | The answer files of the three evaluation runs no longer exist. `eval/PREREG.md` says so, and the README now quotes the registered comparison beside the other | Maintainer for the fact; default for the README |
| 9 | Stereo got the three small changes of the side track. Legacy code was left unrepaired; two unused imports and one unused variable were removed and its outputs are byte for byte the same | Default |

### What each stage produced

| Stage | Done | Not done |
| --- | --- | --- |
| U0 | Tests name every error code of the checker, now 69: the 64 of the audit, three for size limits, one for JSON syntax and one for the audio rule below. Identity tests against decodes that do not come from the encoder. A minimum-version check with a plain message. `tests/slow_mutations.py`. The CI workflow | The workflow's actions and images are not pinned by digest |
| U1 | Frames are selected by timestamp and each is confirmed against a sequential decode. Streams that change raster are handled run by run. The old package from finding R1 now reports `unsupported` | |
| U2 | True `unmet` text. ffprobe's messages kept as `decode_failure`. Gaps between frames as `source_gap`. Rotation, pixel aspect ratio, bit depth, alpha, interlacing and HDR transfer recorded or declared. Media type from the file's own brand or DocType. Both READMEs say what a pass means | |
| U3 | Pipeline 2 with fixed decoder and scaler options. Pipeline 1 kept for old packages. `tests/cross_build.py`. Fixture regenerated | Not run on Windows or macOS |
| U4 | FORMAT.md states every rule the checker enforces that it did not state. `conformance/` with 177 cases and five texts. Size limits, applied before work is done. A second reader | No sidecar file for the revision digest. Version string unchanged, see decision 6 |
| U5 | Temporary files in place of memory for thumbnails and frames; time limits that scale; a PNG as a still; `inspect`, `frame`, `clip`; a two-hour input measured | Frames without timestamps are still refused |
| U6 | `binned` and `segments` selections, repeated by the checker, with model-free counts on the new clips | FFmpeg's detectors as annotations |
| U7 | Protocol (`eval/PREREG-confirm.md`), harness with tests, 160 new clips' worth of material generated twice identically, model-free counts | No model was run. No second model is named. No real footage. No video condition |
| Side | Stereo: matcher parameter recorded, marker limit stated, demo pairs by ordinal, ties not credited. Legacy: stale sentence and unused names | Legacy repairs |

### Found while carrying it out

These are not in sections 1 to 6.

- **FFmpeg keeps an output in the first pixel format it saw.** A stream that
  changed from 4:2:0 to 4:4:4 had its later frames hashed after conversion back to
  4:2:0, under a record that said 4:4:4. The verifier agreed, because it made the
  same conversion. Each run is now decoded with its own format pinned, and the
  recorded hashes equal those of a separate decode of each piece. Found by the
  review.
- **A display matrix can sit on frames and not on the track.** An H.264 display
  orientation message is reported by ffprobe only on the frames that hold it.
  Each frame is now turned by its own matrix, and a stream whose frames differ is
  declared `orientation_varies`: FFmpeg does not carry the message forward to
  later frames although the bitstream says it persists, so the encoder's reading
  may differ from a player's. Found by the review.
- **The container's stream record need not describe the first frame.** A stream
  of three 96x54 frames followed by ten of 48x28 was probed as 48x28. Stream
  dimensions are now those of the first presented frame, as FORMAT.md section 5
  says. Found by the review.
- **With audio, the span depends on the FFmpeg release.** FFmpeg 8.1 stopped
  presenting the priming frame of AAC in Matroska, and 9.0 began trimming end
  padding of AAC and MP3 in MP4. The same file gives a span that starts 21 ms
  later or ends 5 ms earlier. The checker does not recompute spans, so nothing
  fails; packages written under different releases can differ in these records.
  An audio sample whose position does not resolve is `unsupported` under another
  release than its index names, and `fail` only under that release.
- **A frame's reported duration is not always how long it is shown.** For MP4 with
  B-frames ffprobe gives decode-order deltas. `source_gap` therefore says that it
  goes by the durations FFmpeg reports.
- **Regular-expression dialects differ on whitespace.** The schema's URI pattern
  used `\s`, which matches U+0085 in Python and U+FEFF in JavaScript, and not the
  other way round. The pattern now lists the characters. Found by the second
  reader.

The review made 23 comments, 5 of them high priority, and its notes add a few
smaller points. All were reproduced. Each has a fix and, where this platform
can show it, a regression test.

### The second reader

`spec/roamv/second-reader/` is JavaScript, written by an AI agent that was given
FORMAT.md, the schema and the conformance files and told not to open the checker.
The repository's `CLAUDE.md` was in its context, which names the checker's
modules and levels and states no rule. Each round went the same way: the text was
revised, the agent updated its reader from the text before looking at any new
case, and only then were the cases run.

| Round | What changed first | Cases agreeing on the first run after the reader's update |
| --- | --- | --- |
| 1 | Nothing; the reader was new | 77 of 77, and 4 of 4 texts |
| 2 | The seven points on which its probes and the checker differed were settled in the text, with cases | 105 of 105 |
| 3 | The 18 readings it still listed as open were stated in the text; 56 cases added, most of them breaking one rule alone | 161 of 161, and 5 of 5 texts |
| 4 | One sentence on the last open reading; 16 cases added | 177 of 177 |

Before its update in round 3 the reader agreed with 159 of the 161 files, and
before its update in round 4 with 176 of 177. The misses were the three rules
that the text had not stated until then, and no other. One of the new cases was
itself wrong when first written, a locator that the schema refuses under a rule
it was not meant to break; the reader showed that, and the case was corrected.

After round 4 the reader reports no reading that the text leaves open. Of its 68
semantic rules, 64 have a case whose result changes when the rule is switched
off. Three cannot be broken alone, because the rules about a sheet's coverage
fail with them, and one is its own size limit. It keeps ten probe manifests for
forms of a rule that no published case shows, such as a record in a tile; the
checker gives the same level and result as the reader on each.

Two rules of the format changed in this work and are recorded in FORMAT.md
section 14 with the clarifications: a path may not hold U+0080 to U+009F, and
two audio ranges that begin at one index must agree on PTS and on a known time.
The schema's URI pattern changed so that it means the same in every dialect.
Everything else the text gained is what the checker already did.

It is evidence that the text can be implemented from, by a reader that had not
seen the first implementation. It is not a reader written by another person or
organisation, which is what stabilization needs.

### Evidence, all from 2026-12-19

| Check | Result |
| --- | --- |
| Unit tests and fixture checks | 111 and 4 pass under each of 12 FFmpeg builds: Ubuntu 6.1.1 and its plain C path, static x86-64 5.1.2 to 9.1, static arm64 6.1.1, 7.1 and 8.0 under emulation |
| Cross-build | 36 clip and selection pairs, written under each build and checked under every build: 144 pairings, all seven levels pass in each, and every build writes the same package |
| Carried packages | 36 packages written on x86-64, then checked and encoded again under emulated arm64: no difference |
| GitHub's runners | The workflow's first run, on hosted x86-64 and arm64 machines: 111 tests and 4 fixture checks under FFmpeg 5.1.2, 6.1.1, 7.1, 8.1 and 9.1 on both, under Python 3.10 and on the C path; 36 packages written on each architecture, then checked and written again on the other, with no difference; the stereo, harness and legacy tests and the second reader |
| Old packages | The two sound fixtures pass on x86-64 builds and are `unsupported` on the C path and on arm64; the size-change fixture is `unsupported` everywhere; none fails |
| Mutations | 14,375 single-value changes to the example manifests, taken through integrity, text and the reader; 40,146 to encoder output, 800 of them taken through the media levels: no exception other than the checker's own |
| Copied out | The same tests pass in a copy of `spec/roamv` outside the repository |
| Python 3.10 | In a container with Python 3.10.22 and static FFmpeg 6.1.1: the ROAMV tests, fixture checks, stereo tests, evaluation harness tests and the legacy self-test pass. The audit had not been able to run 3.10 |
| First study's inputs | `eval/evaluate.py prepare` writes the same 240 prompts and 528 images as at commit `e6784ea` |
| Stereo | `seethrough.py` prints the same output before and after the tie change; the three tests pass; the demo's two packages pass all seven levels |
| Legacy | The four self-tests write the same bytes before and after |
| Long input | Two hours at 30 fps: 84 s and 359 MB with uniform selection, 176 s with change selection |

Limits of that evidence: every clip is generated; arm64 ran natively only on
GitHub's runners and was emulated here; nothing ran on Windows or macOS; no model
was run.

## What was and was not checked

Checked: every Python file, `FORMAT.md`, the schema, the tests, the three
pre-registrations, the READMEs, the design and plan documents, and the two Unity
files (read only). The documented commands were run. The probes in the table below
were written for the audit and kept outside the repository.

| Probe | Method |
| --- | --- |
| Checker robustness | Single-field mutations of four packages (two encoder outputs, `examples/summary`, `examples/linked`), run through schema, semantics, integrity and text, and for the encoder outputs through the two media levels |
| Encoder inputs | 30 generated clips with awkward properties, each encoded with both selections and checked with `--media` |
| Frame identity | Clips whose luma encodes the frame number, compared with a plain sequential decode and with the timestamps FFmpeg reports for the selected frames |
| Pixel reproducibility | The three FFmpeg commands in `media.py`, run under 13 FFmpeg builds |
| Cross-build verification | Packages encoded under one build and checked under another, with the real `roamv.py` |
| Evaluation material | `prepare` run twice and compared; a model-free count of what the selected frames can show |
| Stereo | The held-out comparison in `experimental/stereo/README.md`, run again |
| Legacy | The probes listed in ROAMV-PLAN.md, run again |

The 13 builds were the installed Ubuntu FFmpeg `6.1.1-3ubuntu5`, the same binary
forced to its plain-C code path with `-cpuflags 0`, static x86-64 builds of 4.4.1,
5.1.2, 6.1.1, 7.1, 8.0, 8.1, 9.0 and 9.1, and static arm64 builds of 6.1.1, 7.1 and
8.0.

Not checked, and so not claimed:

- No model was run. The audit machine had no checkpoint and no `torch`. Every
  statement about model behaviour is taken from the repository's own tables or
  from cited papers.
- The arm64 builds ran under QEMU user-mode emulation, not on ARM hardware.
- No Windows or macOS build, and no hardware decoder, was tried.
- Every probe input was generated with FFmpeg's test sources. No camera footage
  or third-party file was used.
- The Unity files were not compiled.

## Summary

What holds up:

- All documented checks pass: 45 unit tests, 4 fixture media checks, 3 stereo
  tests, the three example packages, and the same checks on a copy of `spec/roamv`
  taken out of the repository. They also pass with the pinned `jsonschema` 4.26.0
  and under FFmpeg 5.1.2, 7.1, 8.0, 9.0 and 9.1 on x86-64.
- The checker did not raise an uncaught exception on about 52,000 mutated
  manifests. A larger run that substitutes every identifier into every string
  field was stopped unfinished and is not counted.
- The encoder either produced a package that passes all seven levels or refused
  with a clear message on all 30 awkward inputs. Recorded ordinals and timestamps
  were the same under every FFmpeg build from 5.1.2 to 8.0, on both architectures.
- Frame identity was right for B-frames, variable frame rate, edit lists, a
  stream cut mid-GOP, rotation, VP9 and three containers.
- The stereo README table reproduces to every printed digit. `eval/evaluate.py
  prepare` is byte-for-byte repeatable.

What needs attention, most serious first:

1. **Wrong frames, verified as correct.** When a video stream changes frame size
   part-way through, the encoder can store a different frame from the one its
   record names, and `check --media` passes it (finding R1).
2. **Pixel checks depend on the CPU and on the newest FFmpeg.** The same FFmpeg
   version gives different preview pixels on arm64 than on x86-64, and the checker
   then reports `fail` for an untouched package. FFmpeg 9.1 changes scaler output
   again (R2).
3. **Some declared limits are false or missing.** One `unmet` message states the
   wrong number of available frames; truncated and damaged sources are packaged
   with no issue recorded (R3, R4, R8).
4. **The evaluation reports less than its pre-registration promised**, and the
   sheet conditions carried the clip's name where the frame conditions did not
   (E1, E2).
5. **Verification is narrower than a reader might assume.** Declared process
   parameters are not compared with anything, and size limits apply late (R6, R7).
6. **Everything had been run on one machine and one FFmpeg.** There is no CI, the
   minimum FFmpeg version is undocumented, and 24 error codes have no test (R5,
   R9, G1).

The plan in section 4 takes these in that order: guard rails first, then the
wrong-frame defect and truthful records, then a reproducible pixel pipeline, then
the specification, scale, selection methods, and a new evaluation.

## 1. Baseline

| Check | Result |
| --- | --- |
| `python3 -B -m unittest discover -s tests` in `spec/roamv` | 45 pass, 17 s |
| `tests/verify_reference_media.py` | 4 pass |
| `check.py` on `examples/summary`, `minimal`, `linked` | Exit 0; `linked` reports integrity `unavailable` |
| `check.py examples/summary --media` | `derivative_reproduction: unsupported`, exit 2, as documented |
| Same tests on a copy of `spec/roamv` outside the repository | 45 and 4 pass |
| Unit tests with `jsonschema` 4.26.0 (the pin) and 4.10.3 (installed) | Pass with both |
| Unit tests and fixture checks under static FFmpeg 5.1.2, 7.1, 8.0, 9.0, 9.1 (x86-64) | Pass |
| Fixture checks under arm64 FFmpeg 6.1.1 | 1 of 4 fails: previews do not equal the decoded frames (R2) |
| `experimental/stereo` unit tests | 3 pass |
| `seethrough.py` on layouts 200-215 | Every figure in the README table reproduced; 54 s on 24 threads |
| `eval/evaluate.py prepare`, twice | 770 files, none differ |
| Legacy probes from ROAMV-PLAN.md | All reproduce as documented |

## 2. Findings

### 2.1 ROAMV tools (`spec/roamv`)

#### R1. A mid-stream change of frame size makes the encoder store the wrong frames

`media.decode_rgb` asks FFmpeg for frames by counter: `select=eq(n\,A)+eq(n\,B)`.
FFmpeg rebuilds its filter graph when the frame size changes, and the counter
`n` starts again from zero. Frames after the change are then matched against the
wrong numbers.

Probe: a 20-frame MPEG-TS file whose first 10 frames are 320x180 and last 10 are
160x90. `ffprobe` lists 20 frames with the right timestamps, so the records are
right. The pixels are not:

| Requested ordinals | Frames FFmpeg returned (by timestamp) | Outcome |
| --- | --- | --- |
| 0, 6, 12, 19 | 0, 6, 10, 16 | Package written; 2 of 4 previews wrong |
| 0, 2, 5, 8, 10, 13, 16, 19 | 0, 2, 5, 8, 10, 12, 15, 18 | Package written; 3 of 8 previews wrong |
| 8 ordinals chosen by `--select change` | 10 frames | Refused: "expected 8 frames of 320x180, got 1728000 bytes" |

The package is written whenever the number of returned frames happens to equal
the number requested. The later frames are also enlarged to the first size while
the process record says `resize: none`. `check --media` reports `pass` for both
media levels, because `verify.py` repeats the same command and gets the same
wrong frames.

Consequence: this breaks the one property the format exists to provide, that a
tile resolves to the source frame its record names. It also shows a limit of the
design in which the verifier shares the encoder's pipeline: a defect in the
shared code is reproduced, not detected. Recordings of video calls and of
adaptive streams can change size part-way, and FORMAT.md names screen captures
and remote cameras among its uses.

Limits: one container and codec were tried. From FFmpeg 7.0 a change of colour
space or range also rebuilds the graph (FFmpeg source, read by a research
assistant, not probed here), so the same defect may have more triggers.

#### R2. Preview pixels depend on CPU architecture, and FFmpeg 9.1 changes them again

The default conversion from YUV to RGB24 is not the same code on every CPU. The
checker treats "pixels differ and the FFmpeg version string is the one recorded"
as `fail`.

| Encoded under | Checked under x86 5.1.2 | x86 6.1.1 | x86 7.1 | x86 8.0 | arm64 6.1.1 | arm64 8.0 |
| --- | --- | --- | --- | --- | --- | --- |
| x86 5.1.2 | pass | pass | pass | pass | unsupported | unsupported |
| x86 6.1.1 | pass | pass | pass | pass | **fail** | unsupported |
| x86 8.0 | pass | pass | pass | pass | unsupported | **fail** |
| arm64 6.1.1 | unsupported | **fail** | unsupported | unsupported | pass | pass |

The cells are the `derivative_reproduction` level for an H.264 4:2:0 clip. The
same result appears on one machine by forcing FFmpeg's C code path: 29% to 40% of
preview bytes differ, by at most 3 levels, and an untouched package fails with
exit status 1.

What was measured across builds, on 20 inputs covering H.264 (4:2:0 at two
sizes, 4:2:2, 4:4:4, BT.709-tagged, full range, rotated, cut with an edit list,
cut mid-GOP, truncated), 10-bit HEVC, VP8, VP9, AV1, MPEG-1, interlaced MPEG-2,
MPEG-4 ASP, MJPEG, ProRes and Theora. Builds 8.1, 9.0 and 9.1 were run on 8 of
the 20, and VP8, Theora and MPEG-1 on ten of the 13 builds.

| Step | Result |
| --- | --- |
| Full-size decode to RGB24, as shipped | x86 builds 5.1.2 to 9.0 agree; 9.1 differs for 10-bit HEVC. The C path and arm64 differ from x86 for 8-bit 4:2:0 and 4:2:2 sources. On arm64, 4:2:2 also differs between 6.1.1 and 7.1. |
| 64x36 thumbnails, as shipped | All builds up to 9.0 agree where the decoder is exact. FFmpeg 9.1 differs for 4:2:0 and 4:2:2 H.264, MPEG-2 and 10-bit HEVC. |
| RGB24 area scaling for sheets | All 13 builds agree |
| Decoder output before any conversion | Every build agrees for H.264, HEVC, VP8, VP9, AV1, ProRes and Theora. MPEG-1, MPEG-2, MPEG-4 ASP and MJPEG differ on arm64 unless `-idct simple` is given, and then agree. |
| `ffprobe` frame count and timestamps | Builds 5.1.2 to 8.0 agree on both architectures |

Consequences:

- A package made on an x86 machine fails verification on an ARM machine with the
  same FFmpeg version, and the reverse. The bundled fixture has the same problem:
  `verify_reference_media.py` fails on arm64.
- Version is a weaker predictor of pixels than architecture. Six x86 versions
  agree with each other; two builds of one version on two architectures do not.
- Under FFmpeg 9.1, thumbnails differ, so `--select change` can choose different
  frames from the same file than earlier versions did. In the two clips tried it
  chose the same frames; 10-bit HEVC previews changed and reported `unsupported`.

Section 3.1 gives a command set that produced one output on every build tested.

#### R3. The `unmet` text for uniform selection can state a false count

`selection.uniform` maps evenly spaced instants to frames. When timestamps are
clustered, two instants land on one frame and fewer tiles result. The encoder
then writes `"N distinct frames requested, M available"`, with M the number of
tiles.

Probe: 11 frames, ten in the first 0.3 s and one at 3.3 s. The sheet has 3 tiles
and says "4 distinct frames requested, 3 available". Eleven were available;
`--select change` on the same file fills all four.

Consequence: a declared limit that is not true, in a project whose rule is that
limits are declared and never papered over.

#### R4. Damaged and truncated sources are packaged with no issue recorded

`media.run` discards FFmpeg's error output whenever the exit status is zero.

| Input | What FFmpeg said | What the package says |
| --- | --- | --- |
| Matroska file cut at 60% of its bytes | "File ended prematurely"; 73 of 120 frames decode | Nothing. The span ends at the last decoded frame. |
| MPEG-TS cut so that it starts mid-GOP | Repeated H.264 decode errors; 60 of 120 frames decode | Nothing |

Both pass all seven levels. The index process records
`decoder_error_policy: "FFmpeg default"`, which a reader cannot act on.

#### R5. FFmpeg 5.1 is the minimum, and the failure below it is misleading

Under FFmpeg 4.4.1 `encode` stops with "video: no decoded frames, or frames
without timestamps". The real causes are that `ffprobe` 4.4 has no `pts` frame
entry and `ffmpeg` 4.4 has no `-fps_mode` option. Ubuntu 22.04 ships 4.4. The
READMEs ask only for "an installed FFmpeg". Version 5.0 was not tried.

#### R6. Declared process parameters are not compared with the pipeline that is re-run

A copy of an encoder package was edited to claim `resize: "lanczos, upscaled
4x"`, `pixel_format: "gray8"`, JPEG steps in the render process, and
`requested_tiles: 99`. It passes all seven levels. `verify.py` recognises a
process by name and version and uses its own constants.

This follows FORMAT.md section 5, which says readers do not execute parameters.
It still means that `derivative_reproduction: pass` certifies "these pixels come
from the reference pipeline for these samples" and nothing about the parameter
text. Neither README says so.

A related point: the recorded `ffmpeg_version` decides between `fail` and
`unsupported`. Editing that one string turns exit status 1 into 2.

#### R7. Size limits in the checker apply after the work is done

A 40-byte file with a PNG header that claims 12002x12002 passes the integrity
level, which reads only the header. The media level then scaled four tiles to
6000x6000 each, reached 555 MB of memory against 76 MB for the unmodified
package, and only then failed with "sheet exceeds 64 megapixels". Larger
declared tiles cost more; nothing bounds them before scaling.

Other limits FORMAT.md section 12 asks for are absent: manifest size, record
count, and a time budget that scales with the input. A 5,000-digit integer string
is rejected only because the interpreter refuses to convert more than 4,300
digits; the checker has no limit of its own.

FORMAT.md and the README both say the checker is not a hardened service. The
ordering of the 64-megapixel check is still a defect by the checker's own intent.

#### R8. Records omit facts a reader needs

| Source property | What the package records |
| --- | --- |
| Rotation metadata | Stream dimensions are the coded 320x180, previews are 180x320, and the rotation value appears nowhere. The only hint is `orientation: "FFmpeg autorotate"`. |
| Non-square pixels | The sheet tile is scaled to display shape; the full-size preview keeps coded pixels, and the pixel aspect ratio is not recorded |
| Alpha channel | Dropped without an issue |
| 10-bit or HDR transfer | Converted to 8-bit RGB with only the generic `color_unspecified` issue |
| Interlaced fields | Stored as combed frames without an issue |
| Media type | Taken from the file extension. A PNG input becomes `media/source.bin`, `application/octet-stream`, described as a one-frame video stream. |

FORMAT.md does not say whether a stream's `dimensions` are coded or displayed.

An MPEG-2 program stream with B-frames is refused, because some of its frames
carry no timestamp. The refusal is explicit and the README documents it.

#### R9. Test coverage

- Of 64 error codes in `check.py`, 25 are never named in a test. One of them,
  `unsupported_extension`, is asserted through its exception class. The other 24
  are: `asset_not_file`, `asset_size`, `cell_order`, `child_containment`,
  `coverage_stream`, `crop_requires_preview`, `duplicate_tile_sample`,
  `image_dimensions`, `image_stream`, `index_input`, `index_process`,
  `issue_outside_span`, `local_asset_required`, `mapping_domain`,
  `missing_sheet_coverage`, `missing_time_base`, `png_header`, `preview_encoding`,
  `preview_source`, `render_input`, `render_process`, `sample_kind`,
  `sample_scope`, `selection_order`.
- The encoder tests check that output passes the verifier and that tampering
  fails. No test checks a preview against an independent statement of which frame
  it should show. R1 passed every existing test for that reason.
- Nothing runs under a second FFmpeg version or architecture.
- Inputs the audit found to work have no regression test: rotation, two video
  streams, edit lists, mid-GOP starts, truncation, repeated timestamps, odd
  dimensions, 10-bit, alpha, unusual file names.

#### R10. The specification and the checker differ in small ways

- Rules enforced by `check.py` and not stated in FORMAT.md: an image stream must
  be a whole-asset image with dimensions equal to the asset's (`image_stream`); a
  sample may appear once per sheet (`duplicate_tile_sample`, implied only by
  coverage equality); sheet issue intervals must lie inside the span (FORMAT.md
  says this for coverage issues only).
- "Compact JSON" in the text projection is not specified tightly enough for a
  second implementation to produce the same bytes. Encoders in other languages
  escape different characters by default.
- Text that reaches a model is not filtered. An issue detail containing U+202E,
  U+2066 or U+007F is written raw into the text file.
- Invalid test cases exist only as Python code that mutates a manifest. A second
  implementation has no data files to test against.

#### R11. Scale

| Input | Selection | Time | Peak memory |
| --- | --- | --- | --- |
| 5 min, 640x360, 30 fps (9,000 frames) | uniform, 4 tiles | 2.1 s | 91 MB |
| same | change, 4 tiles | 5.9 s | 144 MB |
| same | change, 16 tiles | 15.8 s | 144 MB |
| 60 s, 1920x1080, 30 fps | uniform, 16 tiles | 4.1 s | 276 MB |

Change selection holds every thumbnail in memory, about 14 KB per frame at this
size, and its time grows with frames times tiles. Each FFmpeg call has a fixed
600 s limit and its whole output is buffered. By straight-line extrapolation, not
measured, a two-hour 30 fps input needs about 3 GB, and a long high-resolution
input would pass the 600 s limit. The README already lists long inputs as costly.

#### R12. What is not built

The reader operations in ROAMV-PLAN.md stage 1 (`inspect`, `frame`, `clip`) do
not exist. There is no linked-mode writer, no second reader, and no handling of
audio samples, captions or annotations in the encoder. `check --media` cannot
verify the project's own `examples/summary`, because reproduction covers encoder
output only.

### 2.2 Evaluation (`eval`)

#### E1. Published results fall short of the pre-registration

`PREREG.md` commits to results "per condition and per type" and names two primary
McNemar comparisons. The repository publishes totals for five conditions and
three runs. It does not publish the per-type table, the discordant counts or
p-values of the primary comparisons, or per-item answers, so the primary test
statistics cannot be recomputed by a reader.

The top-level README quotes the secondary pair, sheet 27 against separate frames
27, both with uniform selection. The registered primary pair in the same run was
`sheet_change` 23 against `frames_change` 28, and 23 against `single` 23. The
README's conclusion, that the sheet did not help, holds for both. The numbers it
quotes are not the registered comparison.

#### E2. Sheet prompts carried the clip's name; frame prompts did not

`prepare` passes `package_id=name`, where the name is the question type and an
index, for example `brief-0`. The text projection prints the package id, and the
sheet prompt includes the projection. All 96 sheet prompts contain the clip's
name and none of the 96 frame prompts do. For four question types the index
parity equals the answer. A 7B model is unlikely to have used this, and it is
still an uncontrolled difference between the conditions being compared.

#### E3. Some questions cannot be answered from four frames under either selection

A count made for this audit, with no model: for each clip, take the frames the
encoder selected, look up what the generator drew in exactly those frames, and
score a reader who answers from that and guesses evenly otherwise.

| Type | Uniform | Change |
| --- | --- | --- |
| direction, size, return | 6, 6, 6 | 6, 6, 6 |
| order | 5 | 6 |
| brief | 3 | 6 |
| flash_order | 3 | 6 |
| backgrounds | 5 | 5 |
| flash_count | 2 | 2 |
| All 48 | 36 | 43 |

The published model scores were 27 and 28 in run 1, and 28 and 33 in run 3. So
the model was well below what the frames carry in both conditions, and the room
for selection to help was 7 items. Change selection shows exactly one flash per
`flash_count` clip whatever the true count, because identical flashes are the
same picture. Five items (four `flash_count`, one `backgrounds`) have a correct
answer that four frames cannot support under either selection. The forced choice
offers no way to say so, although ROAMV-DESIGN.md lists appropriate insufficiency
responses as a primary outcome.

This is exploratory analysis of reported material. It changes no clip, question
or result.

#### E4. The model environment is not recorded

No file records the versions of `torch`, `transformers` or Pillow, the GPU, or a
hash of the checkpoint. `vlm_run.py` builds the model configuration and the chat
prompt by hand and skips the checkpoint's `scale_input` tensors. Whether the
checkpoint has any could not be checked here. No comparison of this runner
against a reference implementation is recorded.

#### E5. Design limits already known, listed for the plan

One model, one run, 48 clips now used three times, no option-order rotation, no
text-only condition, no shuffled-order condition, and no native video condition.
`PREREG.md` states the first three.

### 2.3 Stereo prototype (`experimental/stereo`)

- **S1.** The inputs of the reported model studies cannot be regenerated from the
  tree as committed. They used the plain matcher; `stereo.py` now has
  `SUPPORT = 0.15`, the `prepare` commands take no parameter, and neither
  `stereo.json` nor `truth.json` records which matcher made them. The README says
  to edit the constant.
- **S2.** In the first study the marker drawn on the depth tile is a filled disc
  that covers the depth value at the marked point. The second study's ring
  markers fix this. The README does not name it as a limit of the first study's
  depth conditions.
- **S3.** `demo.py` pairs left and right previews by sorted file name, which
  puts `video-f10` before `video-f2`. It is correct only because the demo has 8
  frames. It encodes generated frames with `--origin unknown`.
- **S4.** Three tests cover the matcher. The renderer, the three study scripts
  and the scoring have none. `evaluate.py` imports `write_png` from the legacy
  `opsis.py`.

### 2.4 Legacy (`opsis.py`, `adapters`)

Every counterexample in ROAMV-PLAN.md reproduces unchanged, as the documents say
it should. There are no tests. `docs/OPSIS-LEGACY.md` still ends its design
section with "this repository currently implements the opsis primitive", which
is no longer true.

### 2.5 Repository

- **G1.** No CI, no lint configuration, no package metadata. A linter run found
  five unused names: `struct` and `zlib` in `experimental/stereo/demo.py`, `field`
  and `Iterable` in `opsis.py`, and the variable `base` at `opsis.py:251`.
- **G2.** Flat modules joined by `sys.path.insert(0, ...)`; two files are named
  `evaluate.py`.
- **G3.** `spec/roamv/examples/README.md` records 26 core tests from 2026-09-10,
  before the 19 encoder tests existed.
- **G4.** `validate_schema` reloads and re-validates the schema on every call. It
  does not matter for the command line and it does for library use.

## 3. Methods in use and alternatives

Each part says what the code does now, what was measured here, what outside work
says, and which options fit a project that uses only the Python standard library
and FFmpeg. Outside claims were gathered on 2026-12-18 by research assistants
working from the cited pages, and were not re-read for this document except
where the text says a figure was measured or recomputed here. References are
listed under Sources.

### 3.1 Making pixels reproducible

Now: three FFmpeg commands with default conversion, default autorotation, and a
version string as the only guard.

Measured here, on the builds and inputs of finding R2:

| Variant | Builds that give one output |
| --- | --- |
| As shipped | x86 5.1.2 to 9.0 only |
| Add `-idct simple` and `-sws_flags accurate_rnd+full_chroma_int+bitexact` | The ten builds up to 8.0, x86 and arm64 and the C path, on all 20 inputs; x86 8.1 and 9.0 on the 8 tried. Not 9.1. |
| The same flags in an explicit `scale` filter with `in_chroma_loc=center` | x86 7.1 to 9.1, on 8 inputs, and equal to the row above for unrotated sources. The option does not exist before 7.1. |
| SHA-256 of each frame as the decoder outputs it (`-f framehash`, `-idct simple`, `-noautorotate`) | All 13 builds, on 13 inputs including the size-change file |
| Scaling each plane separately with the `scale` filter | Not stable: four different outputs for VP9 and AV1 |

Two details matter. For rotated sources the explicit filter gives a different
result from the automatic one even on older versions. The proposal is to take
rotation out of FFmpeg: decode with `-noautorotate` and rotate the RGB bytes in
Python, which is exact. That was not built or tested here. And the option that
restores the pre-9.1 result must be passed only where it exists, so the command
depends on the FFmpeg version.

Outside: FFmpeg's own regression suite decodes with `-sws_flags
+accurate_rnd+bitexact -flags +bitexact -fflags +bitexact -idct simple` [F1].
FFmpeg 9.1 made the scaler honour each frame's chroma siting, where before it
"fell back to center siting for everything" [F2]. FFmpeg 9.0 documents scaling
algorithm names inside `sws_flags`, `area` included, as deprecated [F1].
TorchCodec's tests require exact equality only on Linux x86 CPUs and allow a
difference of 3 elsewhere, because "FFmpeg does not guarantee bit-for-bit
equality across systems and architectures" [F3].

Options:

1. **Flags.** Pipeline 2 uses the second and third rows, rotates in Python, and
   records the flags in its process parameters. Cheap, and it rests on
   libswscale staying stable under those flags.
2. **Frame hashes.** Record the SHA-256 of the decoder's output for each selected
   frame. It is the one quantity that agreed on every build, it needs no colour
   conversion, and it comes from a sequential pass that has no frame counter, so
   it also catches R1.
3. **Specified arithmetic.** FFmpeg supplies decoder output only. Chroma
   upsampling, the colour matrix, rotation, area scaling and tiling are written
   into FORMAT.md as integer arithmetic and done in Python. Nothing then depends
   on libswscale. Full-size frames would take seconds each in pure Python, and
   thumbnails of every frame need a different route.
4. **Tolerance.** Keep FFmpeg's conversion and compare under a declared bound,
   as TorchCodec does. FORMAT.md section 11 already speaks of "a declared
   comparison policy". Identity then has to come from option 2.

The plan takes options 1 and 2 together, and leaves 3 as a later decision.

### 3.2 Frame identity

Now: the frame list comes from `ffprobe`, pixels come from a counter in an FFmpeg
filter, and the two are assumed to agree. They agreed in every case tried except
R1.

Outside: the FFmpeg documentation says that when a graph is rebuilt, "existing
filter state is lost, like e.g. the frame count n" [F1]. Projects that need exact
frames compare hashes of decoded frames: libvpx tests compare per-frame MD5 and
dav1d has a `--verify` option [F4]. TorchCodec separates an exact mode, which
scans the file and "guarantees that requesting frame i will always return frame
i", from an approximate mode that computes positions from an average frame rate
[P7]. One dataset format rejects certain edit timelines "rather than silently
returning incorrectly aligned frames" [P8].

Options: refuse streams whose frames are not all the same size and pixel format,
which `ffprobe` can report per frame; and confirm every selected frame by its
hash from the sequential pass. A test clip whose pixels encode the frame number
gives an independent answer that no shared pipeline can fake.

### 3.3 Frame selection

Now: `uniform` takes frames at evenly spaced instants. `farthest` keeps the
first and last frame, then repeatedly the frame whose 64x36 RGB thumbnail is
farthest, in summed absolute difference, from its nearest chosen frame, and fills
any remaining budget by halving the widest gap in frame number. That greedy rule
is farthest-first traversal, a 2-approximation for the k-center problem [M1].

Measured here: on the 48 evaluation clips the frames chosen by `farthest` can
support 43 answers against 36 for `uniform` (finding E3). It shows one flash per
clip however many there were, because identical events are one point in
appearance space.

Outside, for natural video at 8 to 64 frames:

- Selection that uses the question beats uniform sampling by about 1 to 8 points
  on long-video benchmarks [M2, M4]. A re-implementation of eight selectors
  in one pipeline found uniform at 60.3 and the others between 60.4 and 65.6 [M5].
- Selection that ignores the question gains little or loses. Against uniform at
  47.5, colour histogram scored 45.9, edge change 47.3 and optical flow 46.7
  [M2]. A study of small models found uniform sampling ahead of two such
  selectors on one benchmark and mixed on another, with a standard error of 1.66
  points, the size of many claimed gains [M6].
- Selection by relevance alone can hurt questions about the whole video; adding
  a coverage term helped [M3].
- Nothing was found for 4 frames on clips a few seconds long.

So the outside evidence does not predict that a question-blind, appearance-only
selector helps on real video, and it matches this repository's own caution.
`uniform` should stay the default.

Options that fit the constraints:

1. **Farthest-point within time bins.** Split the span into bins and apply the
   rule inside each. It keeps temporal coverage, which the current rule
   guarantees only at the two ends.
2. **Change segments.** Cut the thumbnail sequence wherever consecutive frames
   differ by more than the noise floor, show one frame per segment, and state the
   number of segments in the coverage record: "7 segments found, 4 shown". A
   count carried as text does not depend on the reader counting pictures. The
   stereo study in this repository found that its reader used numbers in text
   and not the same information as an image.
3. **FFmpeg detectors as annotations.** `scdet`, `freezedetect`, `blackdetect`
   and the `scene` score are available without new dependencies [F1]. Their
   scores are floating point and not promised stable across versions, so they fit
   as annotations with a process record, outside pixel-exact verification.
4. **Question-aware selection** belongs in a reader that receives the question,
   with the question recorded, as ROAMV-DESIGN.md already says. It is not a
   property of a sealed package.

Every evaluation of a selector should include a random-frames arm and a
hand-picked arm, which bound what any selector can gain [M7].

### 3.4 Sheets as model input

Now: one 7B model, still images only. In the registered run the sheet with its
text scored 23 against 28 for the same frames sent separately under change
selection, and 27 against 27 under uniform selection.

Outside:

- No study was found that compares a grid with the same frames sent separately
  for video questions. The paper that motivated the sheet compares a grid with a
  single frame [M8].
- Nearby evidence points both ways. Merging separate images into one lowered two
  hosted models and raised a small one [M9]. For Qwen2-VL-7B at matched token
  counts, stitching moved one task from 61.3 to 51.7 and another from 35.3 to
  51.1 [M10]. Tiling several frames per image while keeping the number of images
  fixed left short-video scores unchanged and raised a long-video score from 39.1
  to 46.7 [M11].
- Frame numbers drawn on frames raise temporal-grounding scores sharply and
  leave general question answering flat [M12]. Drawn labels on multi-panel
  images lowered six of eight models [M13].
- Qwen2.5-VL places video frames on an absolute time axis internally; a list of
  frames can be passed as video [M14]. The evaluation here sent stills, so it
  never used that path.
- Whether a sheet costs fewer tokens than four frames depends on the reader.
  By the Qwen2 resize rule, computed here and not measured, four 320x180 frames
  are 264 visual tokens and the 642x362 sheet is 299. Figures worked out from
  provider documentation for other readers range from a sheet costing a quarter
  as much to costing half as much again [M15]. The legacy claim of a fixed saving
  does not hold in general.

Options: arms that send the frames as video, that interleave a time label
between frames, and that send the sheet without its text; and a rendering
profile whose tile pitch is a multiple of the reader's patch size. Labels drawn
on tiles would be a separately declared derivative, since FORMAT.md forbids
annotating core tiles.

### 3.5 Evaluation method

Now: exact McNemar on 48 paired items, one model, one run.

Recomputed here: with 48 items the exact test has 26% to 46% power to detect 60%
against 75% accuracy when a quarter to nearly half of the items are discordant.
Reaching 80% power needs 92 to 166 items across that range, or 81 to 153 with the
mid-p variant. A 10-point difference needs 168 to 329 items when a fifth to
two fifths are discordant. A difference of 27 against 23 cannot reach p below
0.05 under any split.

Outside:

- The mid-p McNemar test kept its error rate in every scenario of a large
  simulation and has more power than the exact test [M16].
- Guidance for model evaluations asks for standard errors, paired differences
  and a power analysis, and warns that clustered items inflate error [M17].
  Items generated from one template are clustered.
- Benchmarks built to test temporal reasoning report three controls: the gain of
  many frames over one, the drop when frame order is shuffled, and the gap
  between a hand-picked and a random frame [M7]. A widely used benchmark reached
  61.2% with shuffled frames against 67.6% in order, and 38.1% with text alone
  against chance of 27.3% [M18].
- Rotating the answer options and requiring every rotation to be right lowers
  accuracy by 5 to 34 points [M19].

Options, all of them cheap: opaque clip identifiers; text-only and
sheet-text-only arms; shuffled tiles; option rotation; an answer-letter count
with a majority baseline; an explicit "cannot be determined" option; published
per-item answers; a recorded environment; and the model-free count of E3 printed
next to every score.

### 3.6 Package format practice

Now: a closed JSON manifest, SHA-256 per asset, a revision digest exchanged
outside the package, and three example packages as the only shared test data.

Outside:

- Existing standards for tiled previews describe a tile by a time range or a
  computed instant. None maps a tile to an exact source frame. The HLS image
  playlist and the DASH thumbnail tile both use columns, rows and row-major
  order. The DASH guideline allows black padding tiles, which ROAMV forbids
  [P6].
- A digest of the manifest held outside the manifest is the usual arrangement.
  Others define where it lives: a sidecar file beside the inventory [P2], or a
  digest file that can also carry a signature [P3]. A signing envelope that signs
  the raw bytes "avoids canonicalization" altogether [P4].
- C2PA is at version 2.5. Its binding for MP4 hashes file bytes, so an unchanged
  copy of a source should keep an embedded manifest valid, and a manifest can
  also sit in a sibling file [P5]. The first of those is an inference from the
  specification text and was not tested.
- RFC 8785 fixes one JSON string form: escape only U+0000 to U+001F, the quote
  and the backslash, and write everything else as it is [P1]. By a reading of
  the code, that is what `sheet_text` already writes, so FORMAT.md could cite it
  without changing output.
- JSON Schema 2020-12 is still the current release [P10].
- Test data for specifications is commonly published as files. One preservation
  format names each invalid fixture after the error it must produce [P2]; the
  JSON Schema suite stores each case with its data and a `valid` flag [P9].
- No standard was found that packages video for language models with frame
  identity and sampling records. That is a statement about these searches, not a
  claim of novelty.

Options: cite RFC 8785 for the text projection; publish invalid cases as files
named by expected level and code; define a sidecar digest file and, later, an
optional signature over the manifest bytes; export sheet layouts to the HLS or
DASH tile descriptions; state in FORMAT.md how ordinals treat samples hidden by
an edit list.

### 3.7 Stereo and depth

Now: a 5x5 census cost, four-path aggregation, a left/right check, and a window
that leaves out pixels of a different colour.

Outside, not checked beyond the assistant's reading:

- The colour-masked window is the hard-threshold, one-view case of adaptive
  support weights [S1]. Its nearest published form is the binary mask of Binary
  Stereo Matching [S2].
- A pixel hidden from one eye has no match. Two views can detect it and fill it
  from the background side; they cannot measure it [S3]. A third view on the
  other side usually sees it [S4]. The README already names this as the obvious
  thing to try.
- Standard reporting separates non-occluded from all pixels and gives the share
  of pixels with error above a threshold [S5].
- On two-point "which is nearer" questions, a 7B model of 2023 scored 51.6%
  against 99.2% for people; an 8B model of late 2025 scored 80.7% [S6, S7].
- For frozen models, a depth image as an extra input moved scores by amounts from
  a 12-point gain to nothing [S7, S8]. Where depth helped it was through training
  or through text [S7, S9]. That agrees with this repository's two studies.

Options in pure Python: classify failed pixels as occluded or mismatched and
fill occlusions from the background; a uniqueness margin; a third rendered view.
Options needing a GPU model are outside the stated scope of the prototype.

## 4. Upgrade plan

What each stage produced on 2026-12-19, and what it did not, is in the status
section at the top.

Stages are named U0 to U7 to keep them apart from the stages of ROAMV-PLAN.md.
U1 to U3 complete the exit evidence that plan set for its stage 2. U4 and U5
cover the remainder of its stages 1 and 6. U6 is its stage 3 and U7 its stage 4.
Each stage leaves the tree passing its checks.

| Stage | Aim | Findings addressed | Format change |
| --- | --- | --- | --- |
| U0 | Guard rails | R5, R9, G1, G3 | None |
| U1 | Right frame or no package | R1 | None |
| U2 | True and complete declarations | R3, R4, R6, R8 | None; open maps and issue codes only |
| U3 | Pixels that reproduce everywhere | R2 | Pipeline version 2 |
| U4 | Specification and portable test data | R7, R10 | `0.1.0-draft.2` |
| U5 | Long inputs and a reader | R11, R12 | None expected |
| U6 | Selection methods | 3.3 | New process names |
| U7 | A second evaluation | E1 to E5 | None |

### U0. Guard rails

No behaviour changes except one error message.

- A CI workflow that runs the unit tests, the fixture checks, the three examples
  and the stereo tests under Python 3.10 and the newest Python, under FFmpeg 5.1,
  6.1, 7.1 and the newest release, on x86-64 and arm64. Add one x86 job that
  forces the C path, as a cheap stand-in for a second architecture.
- A check of the FFmpeg version at start, with a message that names the minimum.
- Tests that name each of the 24 unpinned error codes, added to the existing
  table of path, value and expected code.
- Regression tests for the inputs of the audit matrix, generated with FFmpeg's
  test sources as the existing tests are.
- A ground-truth identity test: clips whose pixels encode the frame number, with
  each preview compared against a sequential decode. Include the size-change clip
  and mark it as an expected failure until U1.
- The mutation probe as an optional slow test.
- Remove the five unused names. Correct the stale sentence in OPSIS-LEGACY.md and
  the test count in `examples/README.md`.

Moves together: `spec/roamv/README.md` and CLAUDE.md, which list the commands.

Exit evidence: CI passes on the matrix with two listed expected failures, the
arm64 fixture check and the size-change identity case. Every error code is named
by a test.

### U1. Right frame or no package

- Ask `ffprobe` for each frame's width, height and pixel format. Refuse a stream
  in which they are not constant, in the same way timestamp resets are refused
  now.
- Take the SHA-256 of every decoded frame in one sequential pass. Decode the
  selected frames once more in the decoder's own format, hash them, and require
  equality at each ordinal. Stop with an error on any mismatch.
- In the verifier, apply both checks. For packages made by the current encoder,
  report `unsupported` when the source changes frame size, since their previews
  cannot be trusted.

Moves together: `media.py`, `encode.py`, `verify.py`, the encoder README's list
of refusals, and the identity test from U0.

Exit evidence: the identity test passes for every generated case. The package
from the R1 probe, made with the old encoder, no longer reports `pass`.

Decision needed: refuse such streams, as proposed, or support them by treating
each run of equal-sized frames separately.

### U2. True and complete declarations

- Replace the `unmet` text with a statement that is true: how many instants were
  requested, how many distinct frames they mapped to, and how many frames the
  stream has. The selection itself does not change, so existing packages still
  verify.
- Keep FFmpeg's error output when the exit status is zero. Record a
  `decode_failure` or `source_gap` issue with a bounded, escaped excerpt, and
  compare the decoded frame count with the container's own count where it has
  one.
- Record rotation, sample aspect ratio, field order, bit depth and transfer
  characteristic in the process parameters, and add issues for a dropped alpha
  channel, interlaced fields and high-dynamic-range transfer.
- Take the source media type from what `ffprobe` detects, not from the file
  name.
- Say in both READMEs what `derivative_reproduction: pass` establishes and what
  it does not, and that the recorded FFmpeg version is a claim made by the
  package.

Moves together: the encoder README section "What the encoder does not do", and
any test that compares whole text files.

Exit evidence: the R3 and R4 probes produce true statements. Each new issue has
a test that produces it.

Decision needed: whether to also fill the tile budget when instants collide.
That changes selection and needs a new process version, so it belongs with U3 if
wanted.

### U3. Pixels that reproduce everywhere

- `media.PIPELINE = "2"`: decode with `-idct simple -noautorotate`; convert in an
  explicit `scale` filter with `accurate_rnd+full_chroma_int+bitexact`, and with
  `in_chroma_loc=center` where the FFmpeg version has it; rotate in Python;
  make thumbnails with the same flags. Record the flags in the process
  parameters.
- Keep the pipeline 1 commands unchanged in the verifier for existing packages.
- Run the cross-build matrix of finding R2 in CI: encode under each build, check
  under every other.
- Regenerate the previews of `examples/summary` with the same conversion and
  change `verify_reference_media.py` to match, so that the fixture checks pass
  on arm64. Update the fixture hashes and `examples/README.md`.

Moves together: `media.py`, `encode.py`, `verify.py`, `selection.PROCESSES` if
thumbnails change what `farthest` selects, the fixtures, and every document that
states the reproduction rule.

Exit evidence: every pair in the matrix reports `pass`. A new FFmpeg release is
added to the matrix before it is described as supported.

Limits to state: this was measured on generated clips, on eight versions, with
arm64 under emulation. No flag set can promise a future libswscale.

Decisions needed: how pipeline 1 packages should report on machines that cannot
reproduce them; and whether to adopt specified arithmetic (3.1, option 3) now or
after pipeline 2 has run in CI for a while.

### U4. Specification and portable test data

- Bring FORMAT.md and `check.py` into agreement on the three rules of R10, in
  either direction.
- Define whether stream dimensions are coded or displayed, and how ordinals
  treat samples that an edit list hides.
- Define the text projection's strings by RFC 8785, which by a reading of the
  code matches the current output, and decide how direction-changing characters
  are written.
- Give the reference checker concrete limits and apply the size limit before
  any scaling.
- Add the per-frame hash as a core field if U1 showed it to be worth having.
- Publish the valid and invalid cases as data files named by their expected
  level and code, generated from the Python table, so that a second
  implementation can run them.
- Optionally define a sidecar file for the revision digest. Signing can follow
  later without a schema change, because it covers the manifest bytes as they
  are.

Moves together, by the repository's own rule for closed records: FORMAT.md, the
schema, `validate_semantics`, the encoder, the fixtures and a counterexample
test, in one change. The version string changes in the schema, the encoder and
the three examples.

Exit evidence: every rule the checker enforces has a sentence in FORMAT.md and a
data file. The checker reads both draft versions or says which it does not.

### U5. Long inputs and a reader

- Read thumbnails as a stream, keep them in a spooled file, and scale time
  limits with duration.
- Accept frames without timestamps by recording a provided time with a
  `timestamp_estimated` issue, which FORMAT.md already allows.
- Describe a still image as an image stream.
- Add the reader operations of ROAMV-PLAN.md stage 1: `inspect`, `frame` and
  `clip`.
- Write a second reader in another language against the data files of U4.

Exit evidence: a two-hour input encodes within a stated memory bound. The second
reader agrees with the Python checker on every data file.

### U6. Selection methods

Add the first two options of 3.3 as new named processes, each one repeatable by
the verifier, each with a model-free count of what its frames can show on the
evaluation material. Record detector output as annotations. Change no default
before U7 reports.

Exit evidence: the synthetic cases listed under stage 3 of ROAMV-PLAN.md either
keep their evidence or report insufficiency.

### U7. A second evaluation

Written and committed before any model sees the material.

- New clips from new seeds, enough for the stated power, and a subset of real
  footage with known answers.
- Opaque identifiers. The controls of 3.5. A "cannot be determined" option, so
  that insufficiency can be scored.
- At least two models, and for any model that accepts video, an arm that uses it.
- Per-item answers and an environment record committed with the results.
- Before it starts, add to `eval/PREREG.md` whatever remains of runs 1 to 3: the
  per-type table, the discordant counts, and the answer files if they still
  exist. If they do not, say so. The reported tables stay as they are.

Exit evidence: as stage 4 of ROAMV-PLAN.md.

### Side tracks

- **Stereo.** Give the `prepare` commands a parameter for the matcher and record
  it in their output, so that reported inputs can be regenerated without editing
  source. Name the first study's marker limit in the README. Pair previews in
  `demo.py` by ordinal.
- **Legacy.** Either carry out the repairs ROAMV-PLAN.md lists, with tests, or
  leave the code as a record and say that it is frozen. Nothing in the audit
  makes this urgent.

## 5. Decisions for the maintainer

How each was settled on 2026-12-19 is in the status section at the top.

1. Whether this document stays separate or is merged into ROAMV-PLAN.md.
2. U1: refuse streams that change frame size, or support them.
3. U2: reword the `unmet` text only, or also fill the budget.
4. U3: what pipeline 1 packages report on arm64 and under FFmpeg 9.1. Choices
   are to leave the current rule, to report `unsupported` on any machine that is
   not x86-64, or to compare within a declared tolerance.
5. U3: regenerate the bundled fixture previews.
6. U4: the per-frame hash as a core field, as an extension, or not at all.
7. U0: CI on the hosting service, and whether a root configuration file for
   tools is acceptable given that the repository has no package metadata.
8. U7: whether the answer files of runs 1 to 3 still exist, and whether the
   README should quote the registered comparison beside the one it quotes now.
9. Whether stereo and legacy get work or are frozen.

## 6. Reproducing the main findings

Run each block from `spec/roamv`. Each writes only under `/tmp`.

R1, wrong frames after a size change:

```bash
D=$(mktemp -d)
src() { echo "color=c=black:s=$1:r=10:d=1,format=yuv420p,geq=lum='$2+N*10':cb=128:cr=128"; }
ffmpeg -v error -f lavfi -i "$(src 320x180 20)" -c:v libx264 -bf 0 -g 10 -f mpegts "$D/a.ts"
ffmpeg -v error -f lavfi -i "$(src 160x90 125)" -c:v libx264 -bf 0 -g 10 -output_ts_offset 1 -f mpegts "$D/b.ts"
cat "$D/a.ts" "$D/b.ts" > "$D/change.ts"
python3 -B roamv.py encode "$D/change.ts" "$D/out" --tiles 4
python3 -B roamv.py check "$D/out" --media                        # both media levels pass
ffprobe -v error -select_streams v:0 -show_frames -show_entries frame=pts -of csv=p=0 "$D/change.ts"
ffmpeg -v info -i "$D/change.ts" -vf "select=eq(n\,0)+eq(n\,6)+eq(n\,12)+eq(n\,19),showinfo" -f null - 2>&1 \
  | grep -o "pts: *[0-9]*"
```

`ffprobe` lists the frames 9000 ticks apart. The last command prints the
timestamps of the frames the encoder's expression returns, as offsets from the
first frame: 0, 54000, 90000, 144000. Those are ordinals 0, 6, 10 and 16, not 0,
6, 12 and 19.

R2, a false failure on one machine:

```bash
D=$(mktemp -d) && mkdir "$D/bin"
printf '#!/bin/sh\nexec /usr/bin/ffmpeg -cpuflags 0 "$@"\n' > "$D/bin/ffmpeg" && chmod +x "$D/bin/ffmpeg"
ffmpeg -v error -f lavfi -i testsrc2=size=320x180:rate=30:duration=4 -pix_fmt yuv420p "$D/in.mp4"
python3 -B roamv.py encode "$D/in.mp4" "$D/pkg"
python3 -B roamv.py check "$D/pkg" --media                        # pass
PATH="$D/bin:$PATH" python3 -B roamv.py check "$D/pkg" --media    # fail, same version string
```

R3, the false count:

```bash
D=$(mktemp -d)
ffmpeg -v error -f lavfi -i testsrc2=size=320x180:rate=30:duration=4 -vf "select='lt(n,10)+eq(n,100)'" \
  -fps_mode vfr -pix_fmt yuv420p "$D/vfr.mkv"
python3 -B roamv.py encode "$D/vfr.mkv" "$D/pkg" && grep unmet "$D/pkg/text/overview.txt"
```

R4, silent truncation:

```bash
D=$(mktemp -d)
ffmpeg -v error -f lavfi -i testsrc2=size=320x180:rate=30:duration=4 -pix_fmt yuv420p "$D/full.mkv"
head -c $(( $(stat -c %s "$D/full.mkv") * 6 / 10 )) "$D/full.mkv" > "$D/cut.mkv"
python3 -B roamv.py encode "$D/cut.mkv" "$D/pkg" && grep issue "$D/pkg/text/overview.txt"   # nothing about truncation
ffmpeg -v error -i "$D/cut.mkv" -f null -                          # "File ended prematurely"
```

E2, the clip name in sheet prompts, from `eval`:

```bash
python3 -B evaluate.py prepare /tmp/eval-audit
python3 - <<'PY'
import json
r = json.load(open("/tmp/eval-audit/requests.json"))
has = lambda q: f"package {q['id'].split('/')[1]} " in q["prompt"]
print(sum(has(q) for q in r if q["id"].startswith("sheet_")), sum(has(q) for q in r if q["id"].startswith("frames_")))
PY
```

The cross-build results used static FFmpeg builds copied out of the public
`mwader/static-ffmpeg` container images, with the arm64 builds run through
`qemu-aarch64-static`. Putting a directory that holds one build's `ffmpeg` and
`ffprobe` first on `PATH` is enough to run `roamv.py` and the tests under it.

## Sources

Read by research assistants on 2026-12-18, except where marked. "Abstract" or
"snippet" means the assistant did not read the full text.

FFmpeg and reproducibility:

- [F1] FFmpeg source and documentation at release tags n4.4 to n9.1: `tests/fate-run.sh`, `doc/ffmpeg.texi`, `doc/filters.texi`, `doc/scaler.texi`, `libswscale`. <https://github.com/FFmpeg/FFmpeg>
- [F2] FFmpeg commit `0a41fef0fa`, chroma location in the `scale` filter, October 2026. The effect on output was also measured here (finding R2).
- [F3] TorchCodec, `test/utils.py`. <https://github.com/meta-pytorch/torchcodec/blob/main/test/utils.py>
- [F4] libvpx `test/test_vector_test.cc` <https://github.com/webmproject/libvpx>; dav1d `tools/dav1d_cli_parse.c` <https://code.videolan.org/videolan/dav1d>

Selection, model input and evaluation:

- [M1] Farthest-first traversal. <https://en.wikipedia.org/wiki/Farthest-first_traversal>
- [M2] Frame-Voyager: Learning to Query Frames for Video Large Language Models. <https://arxiv.org/abs/2410.03226>
- [M3] Adaptive Keyframe Sampling for Long Video Understanding. <https://arxiv.org/abs/2502.21271>
- [M4] mDP3: A Training-free Approach for List-wise Frame Selection in Video-LLMs. <https://arxiv.org/abs/2501.02885>
- [M5] FORTE: Adaptive Scoring and Exact Keyframe Selection for Long-Video Question Answering. <https://arxiv.org/abs/2610.00573>
- [M6] Frame Sampling Strategies Matter: A Benchmark for small vision language models. <https://arxiv.org/abs/2509.14769>
- [M7] TOMATO: Assessing Visual Temporal Reasoning Capabilities in Multimodal Foundation Models. <https://arxiv.org/abs/2410.23266>
- [M8] An Image Grid Can Be Worth a Video. <https://arxiv.org/abs/2403.18406>
- [M9] MileBench: Benchmarking MLLMs in Long Context. <https://arxiv.org/abs/2404.18532>
- [M10] More Images, More Problems? A Controlled Analysis of VLM Failure Modes. <https://arxiv.org/abs/2601.07812>
- [M11] Video Panels for Long Video Understanding. <https://arxiv.org/abs/2509.23724>
- [M12] Number it: Temporal Grounding Videos like Flipping Manga. <https://arxiv.org/abs/2411.10332>
- [M13] Muffin or Chihuahua? Challenging Multimodal Large Language Models with Multipanel VQA. <https://arxiv.org/abs/2401.15847>
- [M14] Qwen2.5-VL Technical Report. <https://arxiv.org/abs/2502.13923>
- [M15] Image and video input pages of the Gemini, OpenAI and Claude API documentation. Token counts are an assistant's arithmetic from those pages.
- [M16] Fagerland, Lydersen and Laake, The McNemar test for binary matched-pairs data: mid-p and asymptotic are better than exact conditional. <https://doi.org/10.1186/1471-2288-13-91>
- [M17] Adding Error Bars to Evals: A Statistical Approach to Language Model Evaluations. <https://arxiv.org/abs/2411.00640>
- [M18] Lost in Time: A New Temporal Benchmark for VideoLLMs. <https://arxiv.org/abs/2410.07752>
- [M19] MMBench: Is Your Multi-modal Model an All-around Player? <https://arxiv.org/abs/2307.06281>

Package formats:

- [P1] RFC 8785, JSON Canonicalization Scheme. <https://www.rfc-editor.org/rfc/rfc8785.html>
- [P2] OCFL 1.1 <https://ocfl.io/1.1/spec/> and its fixtures <https://github.com/OCFL/fixtures>
- [P3] WACZ 1.1.1. <https://specs.webrecorder.net/wacz/1.1.1/>
- [P4] DSSE protocol. <https://github.com/secure-systems-lab/dsse/blob/master/protocol.md>
- [P5] C2PA Technical Specification 2.5. <https://spec.c2pa.org/specifications/specifications/2.5/specs/C2PA_Specification.html>
- [P6] DASH-IF Interoperability Points v4.3, section 6.2.6 <https://dashif.org/docs/DASH-IF-IOP-v4.3.pdf>; Image Media Playlist for HLS v0.4 <https://github.com/image-media-playlist/spec>
- [P7] TorchCodec, exact and approximate modes. <https://meta-pytorch.org/torchcodec/stable/generated_examples/decoding/approximate_mode.html>
- [P8] LeRobot, dataset streaming. <https://huggingface.co/docs/lerobot/training_dataset_streaming>
- [P9] JSON-Schema-Test-Suite. <https://github.com/json-schema-org/JSON-Schema-Test-Suite>
- [P10] JSON Schema specification page. <https://json-schema.org/specification>

Stereo and depth:

- [S1] Yoon and Kweon, Adaptive Support-Weight Approach for Correspondence Search, 2006 (snippet). <https://dblp.uni-trier.de/rec/journals/pami/YoonK06.html>
- [S2] Zhang et al., Binary Stereo Matching, 2012. <https://arxiv.org/abs/1402.2020>
- [S3] Hirschmüller, Stereo Processing by Semiglobal Matching and Mutual Information, 2008. <https://www.cvlibs.net/projects/autonomous_vision_survey/literature/Hirschmueller2008PAMI.pdf>
- [S4] Kang, Szeliski and Chai, Handling Occlusions in Dense Multi-view Stereo, 2001. <https://microsoft.com/en-us/research/wp-content/uploads/2016/02/tr-2001-80.pdf>
- [S5] Middlebury Stereo Evaluation v3. <https://vision.middlebury.edu/stereo/eval3/MiddEval3-newFeatures.html>
- [S6] BLINK: Multimodal Large Language Models Can See but Not Perceive. <https://arxiv.org/abs/2404.12390>
- [S7] When Depth Is Better Told Than Shown, preprint. <https://arxiv.org/abs/2607.11173>
- [S8] Visual Sketchpad. <https://arxiv.org/abs/2406.09403>
- [S9] SpatialBot. <https://arxiv.org/abs/2406.13642>
