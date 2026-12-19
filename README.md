# Opsis / ROAMV

**ROAMV is a standalone, general-purpose video package format.** It preserves
ordinary media and connects it to exact sample references, timed annotations,
and optional visual summaries. It is not a Unity asset, capture SDK, or new video
codec. No engine, camera pose, travel measurement, or model API is required.

## Standalone Draft

The current contract is **0.1.0-draft.1, sealed core**:

- [Format specification](spec/roamv/FORMAT.md): packaging, records, timing, source identity, coverage, and reader behavior.
- [JSON Schema](spec/roamv/manifest.schema.json): machine-readable structural contract.
- [Checker and tests](spec/roamv/README.md): validation commands and explicit limits.
- [Reference packages](spec/roamv/examples/README.md): real MP4/PNG assets, including minimal and linked examples.
- [Conformance files](spec/roamv/conformance/README.md): valid and invalid manifests with recorded results, and a second reader that is held to them.

The whole [spec/roamv](spec/roamv/) directory is self-contained and can be used
without the prototype or its adapters.

```text
recording.roamv/
  manifest.json
  media/source.mp4
  images/overview.png    optional visual summary
  text/overview.txt      summary identities and qualifications
```

Sources retain their existing encoding. Video, audio, still images, and data
streams share the same record model. Samples retain native presentation locators
and exact rational times; missing or uncertain evidence stays explicit. Sheets
are optional and use declared selection, transformations, and coverage rather
than a fixed tile count or travel-only rule.

![Generated two-frame reference sheet](spec/roamv/examples/summary/images/overview.png)

This is a draft with a schema, a checker, fixtures, an encoder for ordinary
video files and a small reader; it is not an established interoperability standard.
[experimental/stereo](experimental/stereo/README.md) is a separate depth prototype, not part of the format.

```bash
cd spec/roamv
python3 roamv.py encode input.mp4 recording.roamv
python3 roamv.py check recording.roamv --media
```

Encoding needs Python 3.10+ and FFmpeg/ffprobe 5.1 or later. `check` also needs
`jsonschema`. See [what is and is not covered](spec/roamv/README.md), including
the FFmpeg builds under which packages were found to verify alike.

## What the Measurements Show

All on generated material with one local 7B vision-language model (Qwen2.5-VL-7B), one run each.
Details and limits: [eval/PREREG.md](eval/PREREG.md), [experimental/stereo](experimental/stereo/README.md).

- A tiled sheet with its text did **not** help the model compared with the same frames sent as
  separate images. In the pre-registered run of 48 clips the two registered comparisons used
  change selection: sheet 23 against a single middle frame 23, and sheet 23 against separate
  frames 28. With uniform selection it was sheet 27 against separate frames 27. The answer files
  were not kept, so results by question type cannot be given.
- Choosing frames by visual change helped when the frames were sent separately, but only in
  exploratory reruns made after fixes on the same clips (35 and 33 of 48, against 27 and 28 for
  uniform). The pre-registered run showed no clear difference (28 against 27). Unconfirmed.
- Depth drawn as a gray-level tile was unreadable by this model. Depth written as text was
  readable, and the questions asked could be answered from that text without the image.

None of this shows that a package or sheet improves a model's video understanding.
A [second study](eval/PREREG-confirm.md) on new clips, with controls the first one
lacked, is written up and has not been run.

## Research and Legacy

[Research rationale](docs/ROAMV-DESIGN.md) and the
[implementation plan](docs/ROAMV-PLAN.md) preserve the evidence, alternatives, and
remaining work. An [audit of the first encoder](docs/UPGRADE-PLAN.md) records what
it got wrong, what was changed in response, and what is still open. The standalone specification takes precedence over earlier wire
sketches in those documents.

The original [opsis.py](opsis.py) compositor and [Unity adapters](adapters/)
remain separate legacy experiments. Their API and behavior have not changed and
they do not produce ROAMV packages. See the
[legacy explanation and provenance](docs/OPSIS-LEGACY.md) for their original
usage and known assumptions.

## License

[MIT](LICENSE).
