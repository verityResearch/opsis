#!/usr/bin/env node
// Probes: manifests that the conformance files do not settle. Each is
// ../examples/summary/manifest.json with one thing changed.
//
//   node probes.mjs            print this reader's answer to each probe
//   node probes.mjs OUT_DIR    also write OUT_DIR/NAME/manifest.json and OUT_DIR/probes.json,
//                              so that another checker can be run on the same manifests
//
// basis "open"    FORMAT.md leaves the answer to the reader; the answer here is this reader's choice
//       "stated"  FORMAT.md gives the answer, but no conformance case tests it in this form: the
//                 rule is broken in a field or in a way that no failing case uses, or the point
//                 is one that no valid case shows
//
// The list follows FORMAT.md and ../conformance as they stood at the end of 2026-12-19, after
// four rounds; a probe whose question the text now answers and a case now tests has been removed.
//
// The script checks itself: it exits 1 if this reader's answer is not the one
// written beside the probe, or if a failing probe breaks more than the one rule named.

import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

import { LEVELS, checkManifest, manifestSchema } from './roamv-check.mjs';

try {
  manifestSchema();
} catch (error) {
  console.error(`probes: ${error.message}`);
  process.exit(3);
}

const source = readFileSync(new URL('../examples/summary/manifest.json', import.meta.url), 'utf8');

/** The summary manifest with a change to its records. */
const edit = (change) => {
  const manifest = JSON.parse(source);
  change(manifest);
  return Buffer.from(`${JSON.stringify(manifest, null, 1)}\n`, 'utf8');
};
/** The summary manifest with changes to its JSON text, given as [from, to] pairs. */
const retype = (...pairs) => {
  let text = source;
  for (const [from, to] of pairs) {
    if (!text.includes(from)) throw new Error(`the summary manifest no longer contains ${from}`);
    text = text.replace(from, to);
  }
  return Buffer.from(text, 'utf8');
};

const q = (n, d) => ({ n: String(n), d: String(d) });

/** An image stream over the PNG asset first-image, as the conformance cases build one. */
const still = (m) => {
  m.streams.still = { asset: 'first-image', kind: 'image', locator: { kind: 'whole_asset' }, time_base: null, dimensions: { width: 160, height: 90 }, acquisition: 'sparse', process: 'still-index' };
  m.processes['still-index'] = { name: 'image-index', version: '1', inputs: ['first-image'], parameters: {} };
  m.spans.whole.streams.push('still');
};
const stillSample = (image) => ({ stream: 'still', native: { kind: 'image' }, time: q(1, 2), time_basis: 'provided', uncertainty: null, process: 'still-index', ...(image ? { image: 'first-image' } : {}) });
const frame = (ordinal, time) => ({ stream: 'video', native: { kind: 'frame', epoch: '0', ordinal: String(ordinal), pts: null }, time, time_basis: time === null ? 'unknown' : 'provided', uncertainty: null, process: 'index' });
const cover = (m) => m.coverage['video-preview'];
const sheet = (m) => m.sheets.overview;

// [name, FORMAT.md section, basis, what is asked, bytes, this reader's answer]
// No probe has the basis "open" at present: after four rounds the text answers every question raised.
const PROBES = [
  ['json-noncharacter', '3', 'stated', 'U+FFFF and an escaped U+0000 are well-formed, so they are not "invalid Unicode"', retype(['"Reference clip"', '"Reference clip \uffff \\u0000"']), 'pass'],
  ['schema-id-too-long', '3', 'stated', 'an ID of 129 characters (the schema\'s maxLength)', edit((m) => { m.id = 'a'.repeat(129); }), 'schema fail'],
  ['schema-empty-issue-detail', '9', 'stated', 'an issue with an empty detail (minLength)', edit((m) => { sheet(m).issues[0].detail = ''; }), 'schema fail'],
  ['schema-no-streams', '4', 'stated', 'an empty streams collection (minProperties)', edit((m) => { m.streams = {}; }), 'schema fail'],
  ['schema-record-key-not-an-id', '3', 'stated', 'a record whose key is not an ID (propertyNames)', edit((m) => { m.spans['two words'] = { ...m.spans.whole }; }), 'schema fail'],
  ['one-path-two-hashes', '2', 'stated', 'two records name one path with different sha256 values: paths are not compared at the semantic level', edit((m) => { m.assets.copy = { ...m.assets.source, sha256: 'f'.repeat(64) }; }), 'pass'],
  ['sample-issue-interval-inverted', '6', 'stated', "a sample issue's interval with start > end; the cases invert a coverage issue's and an analysed interval", edit((m) => { m.samples.first.issues = [{ code: 'note', detail: 'Inverted.', interval: { start: q(1, 2), end: q(1, 4) } }]; }), 'semantics fail interval.empty'],
  ['preview-is-stream-asset', '7', 'stated', "sample.image is the image stream's own PNG asset", edit((m) => { still(m); m.samples.still = stillSample(true); }), 'pass'],
  ['tile-record-sample', '8', 'stated', 'a record in a tile; visual_sample.1 uses an audio range', edit((m) => {
    m.streams.telemetry = { asset: 'source', kind: 'data', locator: { kind: 'container_track', index: 2, track_id: null }, time_base: null, acquisition: 'sparse', process: 'index' };
    m.spans.whole.streams.push('telemetry');
    m.samples.reading = { stream: 'telemetry', native: { kind: 'record', epoch: '0', index: '0', pts: null }, time: q(1, 2), time_basis: 'provided', uncertainty: null, process: 'index' };
    sheet(m).layout.columns = 3;
    m.assets['sheet-image'].dimensions.width = 484;
    sheet(m).tiles = [sheet(m).tiles[0], { cell: 1, sample: 'reading', content_rect: [0, 0, 160, 90], source_rect: null }, { ...sheet(m).tiles[1], cell: 2 }];
    sheet(m).selection.tile_budget = 3;
    m.coverage.readings = { ...cover(m), stream: 'telemetry', selected_samples: ['reading'], max_selected_gap: q(1, 2), issues: [] };
    sheet(m).selection.coverage = ['video-preview', 'readings'];
  }), 'semantics fail sheet.tile_sample_kind'],
  ['coverage-analysed-outside-span', '9', 'stated', 'an analysed sample outside the span; the cases put a selected sample there', edit((m) => {
    m.samples.late = frame(9, q(5, 1));
    m.coverage.apart = { ...cover(m), analysis: 'sampled', analysis_process: 'index', analyzed_samples: ['late'], selected_samples: [], max_selected_gap: q(1, 1), issues: [] };
  }), 'semantics fail coverage.sample_outside_span'],
];

/** This reader's answer in the same words as the table: "pass", "LEVEL fail [CODES]" or "LEVEL unsupported". */
function answer(bytes) {
  const { levels, errors } = checkManifest(bytes);
  const level = LEVELS.find((name) => levels[name] !== 'pass');
  if (level === undefined) return 'pass';
  if (level !== 'semantics' || levels[level] !== 'fail') return `${level} ${levels[level]}`;
  return `semantics fail ${[...new Set(errors.map((error) => error.code))].join('+')}`;
}

const outDir = process.argv[2];
const records = [];
console.log('basis  section  probe                              this reader');
let wrong = 0;
const names = new Set();
for (const [name, section, basis, question, bytes, expected] of PROBES) {
  if (names.has(name)) throw new Error(`probe name used twice: ${name}`);
  names.add(name);
  const got = answer(bytes);
  if (got !== expected) wrong += 1;
  const [level, result] = expected === 'pass' ? [undefined, 'pass'] : expected.split(' ');
  records.push({ file: `${name}/manifest.json`, result, ...(level ? { level } : {}), section, basis, about: question });
  console.log(`${basis.padEnd(6)} ${section.padStart(7)}  ${name.padEnd(34)} ${expected}${got === expected ? '' : `   <-- THIS READER NOW SAYS: ${got}`}`);
  if (outDir !== undefined) {
    mkdirSync(join(outDir, name), { recursive: true });
    writeFileSync(join(outDir, name, 'manifest.json'), bytes);
  }
}
if (outDir !== undefined) {
  writeFileSync(join(outDir, 'probes.json'), `${JSON.stringify(records, null, 1)}\n`);
  console.log(`wrote ${records.length} manifests and probes.json under ${outDir}`);
}
console.log(`${PROBES.length} probes: ${PROBES.filter((probe) => probe[2] === 'open').length} open in FORMAT.md, ${PROBES.filter((probe) => probe[2] === 'stated').length} stated but not tested in this form by a conformance case`);
if (wrong > 0) console.log(`${wrong} probes no longer get the answer written beside them`);
process.exitCode = wrong === 0 ? 0 : 1;
