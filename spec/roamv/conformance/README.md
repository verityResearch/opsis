# Conformance Files

Manifests and texts with a recorded result, for implementations that are not
the checker in this directory. They cover the first three validation levels of
[FORMAT.md](../FORMAT.md) and the text projection of section 8. They do not
cover integrity or the media levels, which need asset bytes and a decoder.

| Path | Content | Expected |
| --- | --- | --- |
| `valid/NAME.json` | A manifest | JSON, schema and semantic checks all pass |
| `invalid/json/CODE.N.json` | Bytes that are not acceptable JSON for a manifest | Rejected at the JSON level |
| `invalid/schema/schema.N.json` | A manifest that breaks a structural rule | JSON passes; rejected at the schema level |
| `invalid/semantics/CODE.N.json` | A manifest that breaks one cross-record rule | JSON and schema pass; rejected at the semantic level |
| `unsupported/semantics/CODE.N.json` | A manifest that needs an extension no reader here has | JSON and schema pass; `unsupported` at the semantic level |
| `text/NAME.SHEET.txt` | The exact text projection of sheet `SHEET` in `valid/NAME.json` | Byte-for-byte equal |
| `cases.json` | One record per file above, except the texts | |

`CODE` is the error code this checker reports. Another implementation need not
use the same codes; the level and the result are what it should agree on. A
record in `cases.json` has `file`, `result` (`pass`, `fail` or `unsupported`),
and for anything but `pass` the `level` and `code`. `about` names the one field
a case changes, where there is only one.

Every invalid manifest is `examples/summary/manifest.json` with a rule broken, so
a reader that passes the valid cases and fails an invalid one for an unrelated
reason has found a difference worth looking at. Where it can be done, a case
breaks one rule and keeps every other, so that a reader without the rule gives a
different answer; `about` in `cases.json` says what was changed. Three rules
cannot be broken alone, because the rules about a sheet's coverage make a
second one fail with them: a sample in two tiles, a tile of unknown time, and
tiles out of time order.

The assets that the manifests name are not in this directory, and a valid case
is valid at these three levels only: an edited manifest keeps the summary's
record of its text asset, so as a package it would fail the text level.

The files under `invalid/json` are byte strings, not manifests: duplicate keys,
`NaN` and the infinities, text that is not UTF-8, surrogates written directly, as
an escape, the wrong way round and in a key, a byte-order mark, and plain syntax
errors. `invalid/schema` also holds three files that are well-formed JSON and not
an object, and four whose number in an integer field is not that integer by its
exact value, such as `1e-400` and `2.0000000000000000000000000001`.
`valid/integers-written-as-decimals.json` is the summary with its integers
spelled `2.0`, `1e0`, `20e-1`, `-0.0` and the like; its text is the summary's,
byte for byte.

`valid/awkward-text.json` and its text hold the characters that are easiest to
serialize differently: a quotation mark, a backslash, a newline, a tab, U+0007,
U+007F, a character outside ASCII, U+2028 and a character outside the Basic
Multilingual Plane. `valid/number-beyond-binary64.json` holds, in open annotation
data, `1e999` and a decimal of 34 digits: both are JSON numbers, and a reader
that keeps numbers as binary doubles must still accept the file.

No case tests a size limit. A limit belongs to one reader, and FORMAT.md leaves
to that reader the level at which it reports one.

[second-reader](../second-reader/README.md) is an implementation in JavaScript
that an AI agent wrote from FORMAT.md, the schema, this file and the example
manifests, under an instruction not to read the checker;
`node second-reader/run-conformance.mjs` runs it over these files. Its README
lists the rules that a case here depends on and those that none does.

## Regenerating

The files are generated from `tests/cases.py`, which the unit tests also use.
`tests/test_conformance.py` fails when the files and the tables disagree.

```bash
python3 -B tests/make_conformance.py            # rewrite this directory
python3 -B tests/make_conformance.py --check    # exit 1 if it is out of date
```
