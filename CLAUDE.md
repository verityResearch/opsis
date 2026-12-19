# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository shape

Opsis is a research repository around **ROAMV**, a draft video package format: ordinary media, a JSON manifest with exact sample references, and optional tiled "sheet" summaries with a text projection. It holds four bodies of code, and dependencies run one way only:

| Path | What it is | Uses |
| --- | --- | --- |
| `spec/roamv/` | ROAMV `0.1.0-draft.1`: spec, JSON Schema, checker, video encoder, reader, CLI, fixtures, conformance files, tests, a second reader in JavaScript | Nothing else in the repository |
| `eval/` | Pre-registered evaluation of sheets against separate frames with a vision-language model, and the protocol and harness of a second study that has not been run | `spec/roamv` (`encode`) |
| `experimental/stereo/` | Stereo depth prototype and depth studies; not part of the format | `spec/roamv` CLI, `eval/vlm_run.py`, `opsis.write_png` |
| `opsis.py`, `adapters/*.unity.cs` | Legacy `ROAM/1 opsis` compositor and its Unity original | Nothing |

`spec/roamv/` must stay self-contained, with no imports from the rest of the repository; its docs state that the directory passes its checks when copied out on its own.

Apart from the two model runners, everything is Python 3.10+ standard library plus `ffmpeg`/`ffprobe` 5.1 or later on the PATH. The one third-party package is `jsonschema` (pinned in `spec/roamv/requirements.txt`), used only for schema validation. `spec/roamv/second-reader/` is JavaScript for Node 18+ with no dependencies, and nothing else needs Node. There is no build step, package metadata or linter configuration. `.github/workflows/checks.yml` runs the checks below across FFmpeg releases and on x86-64 and arm64; it was written on 2026-12-19 and had not yet run on GitHub then.

Modules are flat scripts imported by bare name (`import check`, `import render as R`), so run each from the directory that holds it. Code that reaches across directories does so with `sys.path.insert(0, ...)`, which puts the other directory ahead of the script's own. Module names therefore have to stay unique across the directories that get joined this way: `experimental/stereo/demo.py` puts `spec/roamv/` first and then imports `evaluate`, `render` and `stereo`, `experimental/stereo/evaluate.py` puts the repository root first, `vlm_any.py` puts `eval/` first, and `eval/confirm.py` imports its sibling `evaluate` and then puts `spec/roamv/` first. There are already two `evaluate.py` files (`eval/` and `experimental/stereo/`). The tests under `spec/roamv/tests/` also import their siblings `clips`, `cases`, `make_conformance` and `cross_build` by bare name.

## Commands

The docs use `python3 -B` throughout.

ROAMV, from `spec/roamv/`:

```bash
python3 -B -m unittest discover -s tests -v                            # all tests, about 90 s
python3 -B tests/test_core.py DraftContracts.test_strict_json_parsing  # one test
python3 -B -m unittest discover -s tests -k test_command_line          # tests by name
python3 -B tests/verify_reference_media.py -v                          # fixture media checks; discover does not pick this file up
python3 -B tests/make_conformance.py --check                           # conformance/ matches tests/cases.py; without --check it rewrites them
python3 -B check.py examples/summary                                   # also examples/minimal, examples/linked
python3 -B roamv.py encode input.mp4 out.roamv --tiles 4 --tile-width 320 --select change
python3 -B roamv.py check out.roamv --media
python3 -B roamv.py inspect out.roamv                                  # also: frame PACKAGE SAMPLE, clip PACKAGE SPAN
node second-reader/run-conformance.mjs                                 # the JavaScript reader against conformance/
```

Slow checks that `discover` does not run:

```bash
python3 -B tests/slow_mutations.py --media             # single-value changes to manifests; any exception but the checker's own is a crash
python3 -B tests/cross_build.py DIR [DIR ...]          # each DIR holds one build's ffmpeg and ffprobe; every build must write the same package and pass every other's
python3 -B tests/cross_build.py --write OUT            # and --check OUT on another machine
```

Tests that need FFmpeg are skipped when it is absent; `verify_reference_media.py` errors instead. `encode` needs an output directory that is new or empty. To run anything under another FFmpeg build, put a directory holding its `ffmpeg` and `ffprobe` first on `PATH`.

`check`, the reader commands and the tests need `jsonschema`. The README's setup is a virtual environment inside `spec/roamv/` (`.venv/` is ignored there):

```bash
python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt
```

Stereo prototype, from `experimental/stereo/`:

```bash
python3 -B -m unittest discover -s . -v          # matcher tests
python3 -B seethrough.py [FIRST_SEED [COUNT]]    # plain against colour-masked matcher
python3 -B demo.py /tmp/stereo-demo              # the output directory must not exist yet
```

Evaluation, from `eval/` (`prepare` also needs a directory that does not exist yet):

```bash
python3 -B evaluate.py prepare /tmp/opsis-eval/work
python -B vlm_run.py CHECKPOINT TOKENIZER_DIR /tmp/opsis-eval/work/requests.json answers.json
python3 -B evaluate.py score /tmp/opsis-eval/work answers.json
python3 -B -m unittest discover -s . -v                # harness of the second study; no model
python3 -B confirm.py prepare /tmp/opsis-eval/confirm  # its material: 160 clips, 2,080 requests, about 3 minutes
```

`eval/vlm_run.py` and `experimental/stereo/vlm_any.py` need torch, transformers, Pillow, safetensors, a locally installed fp8 Qwen2.5-VL-7B checkpoint and a 16 GB GPU. Every model number in the READMEs comes from those runs; `evaluate.py score` cannot be exercised without an answers file from the model. `confirm.py score` is exercised by `test_confirm.py` with made-up answers.

The legacy self-test writes `opsis-<motion>.png` into the current directory, so run it from a scratch directory: `python3 -B /path/to/opsis.py crossing` (also `sweep`, `approach`, `still`).

## ROAMV architecture (`spec/roamv/`)

`FORMAT.md` is the normative wire contract, `manifest.schema.json` gives the record shapes, and `check.py` enforces the cross-record rules a schema cannot express. `docs/ROAMV-DESIGN.md` and `docs/ROAMV-PLAN.md` are informative history: where they sketch other record names or layouts (`observations`, `runs`, JSONL catalogues), `FORMAT.md` wins.

`check.check_package` runs seven levels in order and stops at the first one that fails or cannot be carried out, leaving the rest `not_checked`:

`json` → `schema` → `semantics` → `integrity` → `text` → `source_resolution` → `derivative_reproduction`

The last two run only with `--media`. A level reports `pass`, `fail`, `unavailable`, `unsupported` or `not_checked`. The one level that does not stop the run is `integrity`: a linked source whose bytes are absent makes it `unavailable` and checking carries on to `text`. Exit status is 0 for no failures, 1 when a level failed, 2 when something could not be verified, so 0 does not mean every level ran or passed.

- `check.py`: strict JSON loading, schema, semantics, integrity and `sheet_text`. `validate_semantics` raises `InvalidManifest(code, detail)` and the tests assert on `code`. `check.Unsupported` is the subclass for what this checker declines (a required extension it lacks, or a size limit: `MAX_MANIFEST_BYTES`, `MAX_RECORDS`, `MAX_DIGITS`); it gives `unsupported` and exit 2, never `fail`. `jsonschema` is imported inside `_validator`, so `encode.py` can import `sheet_text` and run without it (`roamv.py encode` then says the output was not validated). `media` and `verify` are imported only under `--media`, so the first five levels never touch FFmpeg.
- `media.py`: all FFmpeg/ffprobe access and both pixel pipelines. `guarded()` restricts protocols and container formats so that an input cannot make FFmpeg open other files. `features()` asks the installed FFmpeg which options it has; version strings are never parsed.
- `selection.py`: frame selection as pure functions of exact inputs: `uniform` over frame times; `farthest`, `binned` and `segments` over thumbnail bytes. CLI names and manifest methods differ: `--select change` is `farthest`, recorded as `farthest_frame`; `binned` is `binned_farthest`; `segments` is `change_segments`.
- `encode.py`: one video file, or one PNG, to a package. It copies the source in, reads everything back from the packaged copy, and builds in a temporary directory beside the output before renaming it into place.
- `verify.py`: the two `--media` levels. It re-probes the source, checks recorded frame hashes, repeats the declared selection, re-renders previews, tile placement and sheets, and compares exact RGB.
- `read.py`: `inspect`, `frame` and `clip`. It validates the manifest first, hashes the bytes it validated, checks an asset's identity before handing out its path, and decodes nothing.

The two pipelines, named by the `version` of a package's process records:

- **Pipeline 2** is what the encoder writes. Frames are selected by timestamp (`eq(pts,...)`), and each selected frame must have the CRC that the frame at the same ordinal has in a separate sequential decode (`media.frame_crcs`), otherwise `media.Inconsistent` stops the encoder. Decoder and scaler options are fixed (`-idct simple`, `media.SWS`, `in_chroma_loc=center` where FFmpeg has it), autorotation is off, and `media.orient` applies each frame's display matrix by moving pixels. Each frame keeps its own size, pixel format, pixel aspect ratio and orientation; `media.runs` groups frames of one raster and each run is decoded with its own format pinned, because FFmpeg otherwise keeps an output in the first format it saw. Decoded pictures go to temporary files (`media.Store`) and are read one frame at a time. Each sample carries the extension `media.FRAME_HASH`: the SHA-256 of the frame as the decoder returns it.
- **Pipeline 1** (`decode_rgb_v1`, `thumbnails_v1`, `decoded_size`) is the first encoder's, kept byte for byte so that its packages can still be checked. It selects by a frame counter that restarts when a stream changes frame size, and its colour conversion depends on the CPU. `verify.py` therefore reports `unsupported` for a version 1 package whose source changes frame size, that is checked on a machine that is not x86-64, or whose pixels are within `V1_TOLERANCE` of the reproduction. The three packages under `tests/fixtures/` were written by that encoder. Do not regenerate them: they are the evidence that old packages keep their meaning.

`media.Unhandled` (and its subclass `Inconsistent`) means the pipeline declines an input: more than `MAX_RUNS` rasters, more than `MAX_SHARED` extra frames on a selected timestamp, two decodes that disagree. The encoder refuses with it; the verifier turns it into `unsupported`.

What has to move together:

- **Encoder and verifier share each pipeline.** `verify.py` calls the same `media` and `selection` functions that `encode.py` used and requires identical frame ordinals and identical pixels, so any change to selection, decoding, scaling, placement or composition changes what existing packages verify to. Such a change needs a new `media.PIPELINE` value with the old code kept, as pipeline 1 is. A process is recognised only by its recorded name (`media.PREVIEW_PROCESS`, `media.SHEET_PROCESS`, `selection.PROCESSES`) and version; anything else is `unsupported`. A mismatch under a different FFmpeg version than the manifest records is also `unsupported`, not `fail`.
- **A shared pipeline cannot catch its own mistake.** The first encoder stored wrong frames for a stream that changed size, and the verifier passed them because it repeated the same command. `tests/test_pipeline.py` therefore takes its references from elsewhere: a plain sequential decode, the separately decoded pieces of a joined stream, FFmpeg's own filters. A new pipeline feature needs a reference of that kind, not a round trip.
- **Every build must write the same package.** `tests/cross_build.py` holds each FFmpeg build to that, and its clip list is where a new kind of input goes. Anything that reads a fact from ffprobe that could differ by release needs a look there. Known to differ: with audio, the decoded extent of the stream, and so the span's ends (changed in FFmpeg 8.1 and 9.0).
- **Sheet text is a projection of the records.** `check.sheet_text` is the executable form of the template in `FORMAT.md` section 8, and the `text` level compares the stored file with it byte for byte. Changing the template, or any record it prints, means regenerating `examples/summary/text/overview.txt` and that asset's `bytes` and `sha256`, and running `tests/make_conformance.py`.
- **Conformance files are generated.** `tests/cases.py` holds the valid and invalid cases as tables; `tests/test_core.py` runs them, `tests/make_conformance.py` writes them to `conformance/`, and `tests/test_conformance.py` fails when the two disagree. A published file keeps its name, so a new case goes at the end of its table, and where it can it breaks one rule only. `second-reader/` is a JavaScript implementation that an AI agent wrote from `FORMAT.md`, the schema and the conformance files, told not to read `check.py`; it must agree on every file, and its changes come from the text, not from the checker: revise `FORMAT.md` and have it updated from that, never by copying a rule across. A rule added to the checker needs a sentence in `FORMAT.md`, a case in `cases.py`, regenerated files, and the second reader brought into agreement.
- **Core records are closed.** Every record type in the schema sets `additionalProperties: false`; only `extensions` maps, `parameters` objects and an annotation's `data` are open. A new field needs `FORMAT.md`, the schema, `validate_semantics`, the encoder, the fixtures and a counterexample test in the same change. The encoder's own additions so far live in the open parts: the frame-hash extension and facts under the `index` process's `parameters`.
- **Numbers are exact.** Times are reduced rationals `{"n": "...", "d": "..."}` held as `fractions.Fraction`; PTS, ordinals and byte lengths are canonical decimal strings. No floats on the time path. Intervals are half-open `[start,end)`.
- **Limits are declared, not papered over.** Missing or uncertain evidence becomes an `issue`, an `unmet` obligation, an `insufficient` status, or an `unavailable`/`unsupported` result. Never a placeholder: no black tile for a missing frame, and a single frame yields a still with no sheet. `spec/roamv/README.md` lists the issue codes the encoder writes.

Tests: `tests/test_core.py` and `tests/test_read.py` need no FFmpeg and work by editing the `examples/summary` manifest. `tests/test_encode.py` synthesises clips with FFmpeg's `lavfi` sources and tampers with copies of an encoded package; its `replace()` helper re-hashes the tampered asset so that only the deeper level under test can notice. `tests/test_pipeline.py` is described above; `tests/clips.py` builds its clips, including `plain_c_path()`, which runs FFmpeg on its C code as a stand-in for another CPU architecture.

Outside `spec/roamv/`: `eval/test_confirm.py` tests the second study's harness, and the stereo directory has three matcher tests. `eval/evaluate.py`, `opsis.py` and the adapters have no tests. `eval/evaluate.py` and `eval/confirm.py` import `encode`, `experimental/stereo/demo.py` runs `roamv.py encode` and `check` as subprocesses and reads the manifests they write, and `experimental/stereo/evaluate.py` imports `opsis.write_png`, so a change to those interfaces can break the experiments with every ROAMV test still passing. After a change to the encoder, run `eval/evaluate.py prepare` and compare with the output of the previous commit: on 2026-12-19 its 240 prompts and 528 images were byte for byte unchanged from commit `e6784ea`, and they should stay so.

The three `examples/` packages are hand-authored fixtures, not encoder output. Derivative reproduction covers only packages written by `encode.py`, so `check --media` on `examples/summary` reports `derivative_reproduction: unsupported` and exits 2. That is expected.

## Experiments (`eval/`, `experimental/stereo/`)

Each study has a `PREREG*.md` written before the model saw the material: question, material, conditions, metric, primary comparisons, and a commitment to report whatever the outcome.

- Do not change the questions, prompts, clips, seeds or parameters of a run that has been reported. Later changes go under a labelled deviations section and are called exploratory, as in `eval/PREREG.md`.
- Result tables in the READMEs and PREREG files are single runs on one 7B model. Leave them alone unless the run is repeated, and keep negative results. The answer files of the three `eval/` runs were not kept, so nothing beyond their totals can be recomputed.
- Seeds are part of the protocols. The 48 `eval/` clips have been used for three runs. `eval/PREREG-confirm.md` reserves clip indexes 100 to 119 and seeds beginning `confirm-` for a second study that has not been run: do not show that material to a model, and do not change `confirm.py` or the protocol after a run, except as the protocol says. Stereo layouts 0-7, 8-15 and 16-23 went to the model studies, 100-115 to tuning the see-through matcher, and 200-215 were held out. New work needs new seeds.
- `stereo.SUPPORT = 0.15` is the colour-masked matcher. The published model results used the plain matcher: `evaluate.py prepare WORK 0` and `stage01.py prepare WORK 0` regenerate their inputs, and both scripts record the value they used.
- Material is generated and seeded. Outputs belong in a work directory outside version control (`experimental/stereo/work/` is ignored).

Write docs to the same standard: state what was measured and its limits. The top-level README says outright that nothing here shows a sheet improves a model's video understanding, and that ROAMV is a draft, not a standard.

## Legacy code

`opsis.py` and `adapters/` are kept as historical experiments and do not produce ROAMV packages. The README states that their API and behaviour have not changed, and `docs/OPSIS-LEGACY.md` that they have not been repaired, so a behaviour change has to update those statements too. `docs/ROAMV-PLAN.md` lists their known defects with reproducing probes ("Current Evidence") and the intended repairs ("Legacy Track"); those defects are documented, not regressions. `opsis.write_png` is imported by `experimental/stereo/evaluate.py`. The Unity files are Editor-only C# that need a host project supplying `RoamState`; nothing here compiles or tests them.

## Where open work is recorded

- `spec/roamv/README.md`: "What the encoder does not do" and "Remaining Scope".
- `docs/UPGRADE-PLAN.md`: audit of commit `e6784ea` (2026-12-18), the plan in stages U0 to U7, and a status section saying what was carried out on 2026-12-19, what was decided, and what is still open.
- `docs/ROAMV-PLAN.md`: the earlier staged plan with exit evidence for each stage. Its paths and record names are historical suggestions, not the current schema.
- `eval/PREREG.md`, `eval/PREREG-confirm.md` and `experimental/stereo/README.md`: what is unconfirmed or untried.
- `docs/CODEX-AUDIT.md` is written by a separate reviewing session (see `AGENTS.md`); it is that session's record, not this one's to edit.

These docs, and `spec/roamv/examples/README.md` with its fixture bytes and hashes, state concrete facts about the code. Update them in the same change as the code they describe. `spec/roamv/README.md` and `spec/roamv/examples/README.md` also carry dated verification records with test counts and the FFmpeg builds they were run under; adding or removing a test makes those counts wrong.

## Commits

History uses `type(scope): summary`, for example `feat(roamv):`, `fix(roamv):`, `experimental(stereo):`, `docs:`.
