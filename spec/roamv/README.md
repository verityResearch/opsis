# ROAMV Standalone Draft

ROAMV packages video and related media without tying it to a capture system,
game engine, programming language, or model. This directory contains the complete
**0.1.0-draft.1 sealed core** draft and has no imports from the rest of the
repository.

- [FORMAT.md](FORMAT.md): normative behavior and semantic rules.
- [manifest.schema.json](manifest.schema.json): JSON Schema Draft 2020-12.
- [examples](examples/README.md): embedded, summary, and linked reference packages.
- [check.py](check.py): draft checker with per-level results.
- [encode.py](encode.py): video file to package; [roamv.py](roamv.py) is the command line.
- [media.py](media.py), [verify.py](verify.py): FFmpeg pipeline and the media-level checks.
- [tests/test_encode.py](tests/test_encode.py): end-to-end tests on generated video.
- [tests/test_core.py](tests/test_core.py): valid and invalid conformance cases.
- [Optional media checks](tests/verify_reference_media.py): decode and pixel comparisons for the bundled fixture only.

## Encode a Video

Needs Python 3.10 or later and `ffmpeg`/`ffprobe` on the path. No Python packages
are needed to encode; if `jsonschema` is present, the output is validated.

```bash
python3 roamv.py encode input.mp4 recording.roamv --tiles 4 --tile-width 320
python3 roamv.py check recording.roamv --media
```

The package holds an unchanged copy of the input, up to `--tiles` frames chosen by
uniform time as full-resolution PNG previews, and one sheet with its text per
video stream. `--select change` instead keeps the first and last frame and then
repeatedly the frame whose 64x36 RGB thumbnail differs most from those already
chosen. `check --media` repeats either selection and fails on different tiles
(under a different FFmpeg version it reports "unsupported" instead). The output
directory must be new or empty. Neither option has been shown to improve a model's
answers in a confirmatory test; see [the evaluation](../../eval/PREREG.md), which
is outside this self-contained directory.

What the encoder does not do:

- No event, object, or motion understanding. With uniform selection events between
  tiles can be missed (coverage `not_run`). Change selection looks only at appearance:
  it takes one of several identical events and can ignore very small ones.
- No transcripts, captions, annotations, or audio sample ranges. Audio streams are
  described but not shown.
- Subtitle and data tracks stay inside the copied source but get no stream record.
- No linked mode. Timestamp resets (multiple epochs) and video frames without
  timestamps are refused.
- Color is whatever FFmpeg's default conversion gives; it is declared unspecified.
- It reads the whole stream's frame list into memory, so very long inputs are costly.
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
| Source resolution | With `--media`: video and audio track records, frame ordinals and PTS, audio ranges, PNG images. Data streams unsupported |
| Derivative reproduction | With `--media`: previews and sheets written by `encode.py`, compared as exact RGB. Other pipelines unsupported |

Exit status is `0` for completed checks without failures, `1` for failure, and
`2` for something that could not be verified (an unsupported required extension,
or with `--media` an unsupported or unavailable media level). Without `--media`, a
linked source can be `unavailable` with exit status `0`; callers MUST inspect the level results rather than equating
zero with complete verification. Integrity checks are not full PNG decoding.

This is not a hardened untrusted-input service. Readers still need resource
limits and safe media decoding. Annotation truth, synchronization measurements,
and processing-history claims cannot be established by structural validation.

## Remaining Scope

The sealed core is ready for implementation review, not a compatibility promise.
Independent readers, a writer beyond the video-file case, seek-versus-sequential decode tests,
and a broader codec/timing fixture corpus are needed before stabilization.
Live publication, archive-native indexing, editorial timelines, stereo, pose,
and other specialized media features need separately specified extensions.

## License

MIT, as the `LICENSE` file at the repository root. Keep that notice when copying this directory.
