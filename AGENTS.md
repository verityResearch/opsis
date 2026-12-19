# Opsis audit guide

Codex reviews Opsis for the Claude session implementing changes. For audit requests,
leave implementation, fixtures and experiment records to the author. Put findings
in [docs/CODEX-AUDIT.md](docs/CODEX-AUDIT.md) and summarize the highest-impact
ones in chat. If the user asks for fixes, follow that scope.

## Review the right version

- Check `git status --short --branch`, `git diff HEAD` and relevant untracked files.
  Claude may be editing this checkout. Record the base commit and the files tested.
  Recheck changed files before reporting a failure.
- Use a temporary copy for generated media and experiments. Avoid staging, reverting
  or formatting another session's changes.
- Read `CLAUDE.md` and `docs/UPGRADE-PLAN.md` when present for context. The plan
  describes an earlier snapshot. Use `spec/roamv/FORMAT.md` and
  `spec/roamv/manifest.schema.json` to assess the current contract.

## Where to look

- Keep `spec/roamv/` independently runnable. The flat Python scripts import siblings
  by name. Check agreement among `encode.py`, `check.py`, `verify.py`, the schema,
  fixture manifests and projected text.
- `media.py` and `selection.py` serve both writer and verifier. Compare selected
  ordinals, PTS, decoded bytes and RGB with an independent sequential decode.
  For changing streams also decode the individual segments. Check exact rational
  times, half-open intervals, gaps, issue text and compatibility with older packages.
- `eval/` and `experimental/stereo/` consume these interfaces. Preserve published
  protocols, seeds, prompts and results. Separate input generation from model runs.
  `opsis.py` and the Unity adapters are legacy experiments. Check known limitations
  in `docs/ROAMV-PLAN.md` before calling something a regression.

## Local checks

Use Python 3.10+, FFmpeg and ffprobe on PATH, and the Python dependency pinned
in `spec/roamv/requirements.txt`. Run from the repository root in that environment.

```bash
(
  cd spec/roamv || exit 1
  python3 -B -m unittest discover -s tests -v
  python3 -B tests/verify_reference_media.py -v
  python3 -B tests/make_conformance.py --check
  for pkg in examples/minimal examples/summary examples/linked; do
    python3 -B check.py "$pkg"
  done
)
(cd experimental/stereo && python3 -B -m unittest discover -s . -v)
```

From `spec/roamv/`, run `python3 -B roamv.py check PACKAGE --media` on fresh
encoder output. Inspect each level.
Linked examples may lack source bytes. The hand-authored summary uses an explicit
selection the reference verifier cannot reproduce, so its media check exits 2.

## Handoff

Rank confirmed findings by impact. Give the file and function, triggering input,
observed and expected behavior, a minimal reproduction and a regression check.
Distinguish inherited issues from new ones. Include the environment, checks run,
skips and untested claims. When a fix lands, rerun the original reproduction.
