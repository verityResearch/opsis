# Second Reader

A second implementation of the JSON, schema and semantic levels of
[FORMAT.md](../FORMAT.md) and of the text projection of its section 8, in
JavaScript. Its purpose is to test whether the specification text is enough to
build a reader from.

Origin. It was written on 2026-12-19 by an AI agent (Claude, model
`claude-fable-5-2`), not by a person, at the request of the session that maintains
this repository. The agent worked from FORMAT.md,
[manifest.schema.json](../manifest.schema.json), the conformance files and the
example manifests. It was told not to read the checker in the parent directory,
its tests or its notes, and it did not open them; that was an instruction, not a
technical barrier. The repository's `CLAUDE.md` was in the agent's context in all
four rounds described below, in the copy current at the time. That file
describes the checker's module layout, level order, exit statuses and size
limits, and states no rule of the three levels implemented here that FORMAT.md
does not. The reader shares no code with the checker, but it is not an
independent person's reading of the text.

It does not check asset integrity, a stored text file, source resolution or
derivative reproduction, and it implements no extension. It is a test of the
specification, not a hardened service and not a replacement for the checker.

## Running

Node.js 18 or later; no dependencies and nothing to install. The scripts find
`../manifest.schema.json` and `../conformance/` relative to themselves.

```bash
node roamv-check.mjs ../examples/summary/manifest.json
node roamv-check.mjs --text overview ../examples/summary/manifest.json
node run-conformance.mjs             # -v adds a line per case, --rules adds rule coverage
node probes.mjs                      # node probes.mjs OUT_DIR also writes the manifests
```

`roamv-check.mjs MANIFEST.json` checks three levels in order and stops at the
first that does not pass:

| Level | Check |
| --- | --- |
| `json` | The raw bytes are well-formed UTF-8 JSON with no byte-order mark, no duplicate key, no `NaN` or `Infinity` and no unpaired surrogate. A number of any size or precision is accepted and kept exactly |
| `schema` | `../manifest.schema.json`, with a validator for the JSON Schema 2020-12 keywords that schema uses. Any other keyword in the schema stops the run (exit 3), so that growth of the schema is noticed. Numbers are judged by their exact decimal value |
| `semantics` | The cross-record rules of FORMAT.md that a manifest decides without asset bytes or decoding. `RULES` in `semantics.mjs` lists all 68 with their section |

It prints one JSON object. Error codes are this reader's own.

```json
{
  "levels": {"json": "pass", "schema": "pass", "semantics": "fail"},
  "errors": [{"level": "semantics", "code": "sheet.tile_budget", "message": "sheets.overview: 2 tiles exceed the budget of 1"}]
}
```

A level is `pass`, `fail`, `unsupported` or `not_checked`. Exit status is 0 when
all three pass, 1 when a level fails, 2 when a level is `unsupported`, and 3 when
no check could be made (arguments, an unreadable file, an unknown sheet, an
unimplemented schema keyword).

`--text SHEET_ID` writes the projection of that sheet to standard output as
UTF-8 bytes when the manifest passes all three levels. Otherwise it writes the
report to standard error and exits as above.

`run-conformance.mjs` runs every record of `../conformance/cases.json`, compares
level and result (not codes), compares every `../conformance/text/NAME.SHEET.txt`
byte for byte with this reader's projection of `valid/NAME.json`, lists each
disagreement, and exits 0 only when there is none.

JSON numbers are held as exact decimals, and rationals, timestamps, ordinals and
sizes as BigInt. No manifest value is converted to a JavaScript Number.

| File | Content |
| --- | --- |
| `strict-json.mjs` | JSON level |
| `schema.mjs` | Schema level |
| `semantics.mjs` | Semantic level and its rule table |
| `sheet-text.mjs` | Text projection |
| `roamv-check.mjs` | Command line and `checkManifest()` |
| `run-conformance.mjs` | Conformance runner |
| `probes.mjs` | 10 manifests the conformance files do not test, with this reader's answer to each |

## What it does not cover

- Integrity: asset bytes, lengths, hashes, PNG headers, regular files, symbolic links.
- The text level. The projection is produced; no stored file is compared with it.
- Source resolution and derivative reproduction.
- Extensions. None is implemented, so a package that requires one is `unsupported`.
- Requirements of FORMAT.md that a manifest alone cannot decide: that a process
  describes its timing basis (section 7) or its rendering steps (section 8), that
  a PTS is not an ordinal divided by a frame rate (section 7), that distortion and
  acquisition gaps are declared as issues (sections 8 and 9), and that no tile
  stands in for a missing sample (section 8).

Limits, which section 12 leaves to each reader, as it does the level that reports
them: a manifest over 64 MiB, nesting over 1,000 containers or a number literal
over 1,000 characters is `unsupported` at the JSON level; more than 1,000,000
records at the schema level; an integer string over 1,000 digits at the semantic
level.

## Where the specification text was not enough

The work was done in four rounds on 2026-12-19, each with the same method:
write or update the reader from the text first, then run the conformance files
against it unchanged, and only then read the cases.

Round 1 used FORMAT.md as it then stood (SHA-256 `47453fdd3614129c...`), the
schema, `conformance/README.md`, the three example manifests and
`examples/summary/text/overview.txt`. Where the text left a choice the reading
that seemed most natural was taken and noted; there were 29 such choices,
numbered below as they were then. Rounds 2, 3 and 4 each followed a revision of
FORMAT.md and the conformance files that was made in response to the round
before (FORMAT.md `4b12a339ef7e5cb7...`, then `d09687055b134cf0...`, then
`a7a47b8137e30808...`), and rounds 2 and 3 added to the numbering what they
found.

| Run | Cases agreeing on level and result | Texts identical |
| --- | --- | --- |
| Round 1, first run | 77 of 77 | 4 of 4 |
| Round 2, the round 1 reader on the regenerated files | 102 of 105 | 4 of 4 |
| Round 2, first run after the update from the revised text | 105 of 105 | 4 of 4 |
| Round 3, the round 2 reader on the regenerated files | 159 of 161 | 5 of 5 |
| Round 3, first run after the update from the revised text | 161 of 161 | 5 of 5 |
| Round 4, the round 3 reader on the extended files | 176 of 177 | 5 of 5 |
| Round 4, first run after the update from the revised text | 177 of 177 | 5 of 5 |
| After two case files were changed, with the reader as it was | 177 of 177 | 5 of 5 |
| Final | 177 of 177 | 5 of 5 |

In round 1 one case, `coverage_stream.1`, agreed for a reason that was not in the
text. In round 2 the earlier reader got three regenerated cases wrong
(`valid/number-beyond-binary64`, `missing_time_base.2`, `sheet_coverage.2`), in
round 3 two (`contradictory_locator.1`, `selection_order.2`) and in round 4 one
(`contradictory_locator.3`). Each of those six is a place where the earlier text
was silent or was read the other way, and the revised text decided every one: in
none of the three rounds did a case have to be read to get a new case right.

### Still open

Nothing. After round 4 the text answers all 32 points raised in the first three
rounds, and this reader has no question about it left.

Two remarks made at the end of round 4 have been acted on. Each concerned a case
that broke a second rule along with the one it is named for, and both cases were
changed afterwards; cases.json, which holds names and descriptions only, was not.

- `mapping_source.4`, the mapped image sample, had used the video stream's time
  map, so the map was also for another stream than the sample's. Its image
  stream now has a time base and a time map of its own, and the missing PTS is
  the only rule it breaks here.
- `contradictory_locator.1` had mapped its two times from its two PTS values, so
  it broke the PTS rule and the round 4 time rule together. It now has two PTS
  values and equal times, and breaks the PTS rule alone, as
  `contradictory_locator.2` does; `contradictory_locator.3` breaks the time rule
  alone.

### Settled by the third revision

| # | Section | What the text now says | Earlier choice | Case |
| --- | --- | --- | --- | --- |
| 32 | 7 | Two audio ranges from one index have equal times when both times are known | Opposite: any times were accepted. Changed | `contradictory_locator.3`, `valid/audio-range-of-unknown-time` |

### Settled by the second revision

"Same" means the text now says what this reader already did.

| # | Section | What the text now says | Earlier choice | Case |
| --- | --- | --- | --- | --- |
| 3 | 3 | A manifest is one JSON object; any other JSON value is well-formed JSON and fails the schema | Same | `schema.27` to `schema.29` |
| 5 | 2 | A linked package whose assets are all local is valid | Same | `valid/linked-with-local-assets` |
| 7 | 2 | Two records may name one path, and paths are not compared at the semantic level | Same | `valid/two-records-one-path`, `valid/path-through-another-path` |
| 8 | 6 | With both bounds given, `start_pts` is less than `end_pts` | Same | `mapping_domain.2` |
| 10 | 7 | A mapped sample has a PTS, so an image sample cannot be mapped | Same | `mapping_source.2`, `mapping_source.4` |
| 12 | 7 | The preview is the stream's asset itself or descends from it | Same | `valid/preview-derived-from-an-image` |
| 13 | 7 | The frame-order rule does not extend to audio ranges or records | Same | `presentation_order.1`, `valid/audio-times-not-in-index-order` |
| 14 | 8 | A tile's sample is a frame or an image | Same in effect. The rule now looks at the sample's native kind, where it had looked at the stream's kind | `visual_sample.1` |
| 16 | 8 | A tile's cell is less than C*R | Same | `tile_cell.1` |
| 18 | 8 | The text comparison belongs to the text level; the semantic level does not derive the text asset's `bytes` or `sha256` | Same | The valid cases that keep the summary's record |
| 19 | 9 | `selected_samples` follow the order of the sheet's tiles, and are nondecreasing in time in every coverage record | Tile order: same. The time order of a record that no sheet references was not checked. Added | `sheet_coverage.1`, `selection_order.2` |
| 22 | 9 | A sample of unknown time cannot be named by a coverage record | Same | `unaligned_sample.2`, `unaligned_sample.3` |
| 24 | 11 | A required extension with no payload is invalid for every reader | Same | `extension_payload_missing.1` |
| 25 | 11 | The payload may be in the root's `extensions` map or any record's | Same | `unsupported_extension.2` |
| 26 | 11 | `unsupported` stands in place of any other semantic finding but a missing payload | Same | `unsupported_extension.3` |
| 29 | 11 | `unsupported` for a required extension is reported at the semantic level | Same | `unsupported_extension.1` |
| 30 | 3 | A number is judged by its exact decimal value, never by a rounded one | Same | `schema.23`, `schema.24`, `valid/integers-written-as-decimals` |
| 31 | 7 | Two audio ranges from one index are two observations, and their PTS values are equal | Opposite of the round 2 reader, which had dropped such a rule. Restored | `contradictory_locator.1`, `contradictory_locator.2`, `valid/audio-ranges-from-one-index` |

Rows 17 and 23 were stated already and now each has a case of its own:
`source_rect.1`, and `sample_outside_span.2` for a sample exactly at span end.

### Settled by the first revision

| # | Section | What the text now says | Round 1 choice | Case |
| --- | --- | --- | --- | --- |
| 1 | 3 | A number the JSON grammar allows is finite, whatever its size or precision | Opposite: `1e999` was refused. Changed | `valid/number-beyond-binary64` |
| 2 | 3 | Invalid Unicode is ill-formed UTF-8 or an unpaired surrogate, written directly or as an escape | Same | `invalid_unicode.1` to `invalid_unicode.5` |
| 4 | 5 | The characters a URI may not hold are listed, in the text and in the schema's pattern | The old pattern, which differed between regular-expression dialects | `schema.18` to `schema.20` |
| 6 | 2 | Control characters in a path are U+0000 to U+001F and U+007F to U+009F | Same | `asset_path.3`, `asset_path.9` |
| 9 | 6 | A time map's stream has a time base, mapped sample or not | Different: only a mapped sample failed. Changed | `missing_time_base.2` |
| 11 | 7 | Two samples must not name one observation, defined per kind | Same | `duplicate_native_sample.1` to `.4` |
| 15 | 8 | A sheet's text is `text/plain` | Same | `sheet_assets.1` |
| 20 | 9 | A sheet's coverage records are for its own span | Same | `sheet_coverage.3` |
| 21 | 9 | A sheet references no coverage record for a stream it does not display | Opposite: it was allowed. Changed | `sheet_coverage.2` |
| 27 | 12 | The level that reports a size limit is the reader's choice | Not a question any more | None, by design |
| 28 | 8 | A tile's cell, `tiles N` and `budget B` are written as base-10 integers; N is the number of tiles | Same | `valid/integers-written-as-decimals` and its text |

The rule that a coverage record's stream is one of its span's streams, which
round 1 had to learn from `coverage_stream.1`, is stated in section 9 since the
first revision, and that case breaks it alone since the second.

The revised URI pattern was compared for every code point under ECMA-262 and
under Python's `re`: both refuse the same 85, and those are the ones section 5
lists.

### Rules no conformance case exercises

`node run-conformance.mjs --rules` switches each of the 68 semantic rules off in
turn and looks for a case whose result changes. For 64 there is one.

- Three stated rules are broken only in a case that breaks another rule too:
  a sample in two tiles (`duplicate_tile_sample.1`), a tile whose sample has
  unknown time (`unaligned_sample.1`) and tiles out of time order
  (`tile_time_order.1`). None of the three can be broken alone, as
  `conformance/README.md` also says: section 9 makes `selected_samples` equal the
  sheet's samples, the schema makes them unique, and section 9 makes them timed
  and nondecreasing in time.
- The remaining rule is this reader's own limit on integer digits. No case tests
  a size limit, by design.

Within rules that do have a case, some forms have none. Round 4 added a case for
most of the forms listed here after round 3. `probes.mjs` holds a manifest for
each of those that remain:

- Schema level: no case breaks `maxLength`, `minLength` or `minProperties`, or
  uses a key that is not an ID.
- Section 6: `start >= end` in a sample's issue interval, or a sheet's; the
  cases invert a coverage issue's interval and an analysed interval.
- Section 8: a record in a tile; `visual_sample.1` uses an audio range.
- Section 9: an analysed sample outside the span; the cases put a selected
  sample there, and an analysed one in another stream or of unknown time.
- Points that no valid case shows: U+FFFF or an escaped U+0000 in a string; one
  path named by two records with different hashes, which the text leaves to the
  integrity level; a preview that is the image stream's own PNG asset.

### Text projection

Nothing in section 8 had to be settled by comparison in any round. The
projection written from the prose and the template matched every published text
on the first run of each round, five texts in rounds 3 and 4. The example text had
been read before the first, as round 1 allowed; it is byte-identical to
`conformance/text/summary.overview.txt`, and so now is the text of
`valid/integers-written-as-decimals`, as section 8 requires. The published texts
never contain an `unmet` line, a `source` rectangle, a `sample_issue` with an
interval, a second coverage line, a negative fraction, or any escape other than
`\"`, `\\`, `\n`, `\t` and `\u0007`.

### Changes to the reader

Round 1, after its first run; none changed the level or result of a case: the
rule that a coverage record's stream is one of its span's streams; a separate
code for an asset that is `manifest.json`; the semantic level stops early only
on an unresolved reference; a few scans made linear; the `RULES` table,
`--rules` and `probes.mjs`.

Round 2, from the revised text and before its first run: a number of any size is
accepted, and integers are compared without forming large powers of ten; a time
map whose stream has no time base fails, in place of the mapped sample; a sheet
fails if it references coverage for a stream it does not display; a rule about
one audio index with two PTS values was removed.

Round 3, from the revised text and before its first run: two audio ranges from
one index must have equal PTS values; a coverage record's `selected_samples`
must be nondecreasing in time whether or not a sheet references it; the tile
rule looks at the sample's native kind; a mapped image sample is reported once,
for its missing PTS, and no longer also for an epoch it does not have. No rule
now rests on a reading of this reader's own.

Round 4, from the one new sentence and before its first run: two audio ranges
from one index must have equal times when both times are known.

After the first run of rounds 2, 3 and 4 nothing in the three levels changed;
the probes and this file were brought up to date.

## Verification record

2026-12-19, Linux x86-64, Node.js 24.21.0 and 18.20.8: `run-conformance.mjs`
reports 177 of 177 and 5 of 5 and exits 0; `probes.mjs` gets the answer written
beside each of its 10 probes, and each failing probe breaks one rule only. That
run was made after the two case files named above were changed. Against the run
before the change, this reader's codes differ for those two cases and for no
other.

Everything above refers to these files as they stood at the end of that day, by
the first 16 hexadecimal digits of their SHA-256: `FORMAT.md` `a7a47b8137e30808`,
`manifest.schema.json` `47b46969f453b176`, `conformance/cases.json`
`f41544ab25ce9dd8`.

After round 3 the session that maintains the repository reported that the
checker gave the same level and result as this reader on all 21 probes of that
round. That is its report, not something measured here.

Three comparisons were made in round 2 with scripts that are not kept here. They
were not repeated in rounds 3 and 4, because the schema and the two modules they
exercise, `strict-json.mjs` and `schema.mjs`, have not changed since. The schema
level gave the same verdict as python-jsonschema 4.10.3 on 150,000 mutated
manifests, 9,694 of which were schema-valid; the mutations included the listed
URI characters and numbers beyond binary64, and none whose verdict depends on
rounding, where a reader that holds doubles differs by design (row 30). The URI
pattern was tried on every code point, as said above. The JSON level was compared
with `JSON.parse` on 154,794 generated and mutated texts and with a fatal UTF-8
decoder on 60,000 byte strings; it differed only in refusing 636 texts for a
duplicate key or an unpaired surrogate. None of these says anything about the
semantic level, for which the conformance files and the probes are the only
evidence.
