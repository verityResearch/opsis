#!/usr/bin/env node
// Runs ../conformance through this reader.
//
//   node run-conformance.mjs           summary, with every disagreement listed
//   node run-conformance.mjs -v        also one line per case, with this reader's error codes
//   node run-conformance.mjs --rules   also which semantic rules the cases depend on
//
// Every record of cases.json is checked and its level and result compared
// (error codes are this reader's own and are not compared). Every
// text/NAME.SHEET.txt is compared byte for byte with this reader's projection of
// sheet SHEET in valid/NAME.json. Exit status 0 only when nothing disagrees.

import { existsSync, readFileSync, readdirSync } from 'node:fs';

import { LEVELS, checkManifest, manifestSchema, sheetText } from './roamv-check.mjs';
import { RULES, checkSemantics } from './semantics.mjs';

// A schema keyword this reader does not implement stops the run before any case is judged.
try {
  manifestSchema();
} catch (error) {
  console.error(`run-conformance: ${error.message}`);
  process.exit(3);
}

const flags = new Set(process.argv.slice(2));
for (const flag of flags) {
  if (flag !== '-v' && flag !== '--rules') {
    console.error('usage: node run-conformance.mjs [-v] [--rules]');
    process.exit(3);
  }
}
const verbose = flags.has('-v');
const showRules = flags.has('--rules');
const root = new URL('../conformance/', import.meta.url);
const at = (relative) => new URL(relative, root);

/** The records of cases.json: { file, result } and, unless the result is "pass", { level, code }. */
function loadCases() {
  const parsed = JSON.parse(readFileSync(at('cases.json'), 'utf8'));
  if (!Array.isArray(parsed) || !parsed.every((item) => item !== null && typeof item === 'object' && typeof item.file === 'string')) {
    throw new Error('cases.json is not a list of records with a "file" member');
  }
  return parsed;
}

/** The levels this reader should report for a record, or null when the record itself is not understood. */
function expectedLevels(record) {
  const want = { json: 'pass', schema: 'pass', semantics: 'pass' };
  if (record.result === 'pass') return want;
  if (record.result !== 'fail' && record.result !== 'unsupported') return null;
  const index = LEVELS.indexOf(record.level);
  if (index < 0) return null;
  want[record.level] = record.result;
  for (const later of LEVELS.slice(index + 1)) want[later] = 'not_checked';
  return want;
}

const show = (levels) => LEVELS.map((level) => `${level}=${levels[level]}`).join(' ');

const disagreements = [];
const lines = [];

// ---- cases.json ---------------------------------------------------------------
const cases = loadCases();
const fired = new Map(); // semantic rule code -> cases in which it is reported
const neededBy = new Map(); // semantic rule code -> cases that change result without it
let agreed = 0;
for (const record of cases) {
  const want = expectedLevels(record);
  let got = null;
  let codes = '';
  let problem = null;
  if (want === null) {
    problem = `record not understood: ${JSON.stringify(record)}`;
  } else if (!existsSync(at(record.file))) {
    problem = 'file is missing';
  } else {
    const outcome = checkManifest(readFileSync(at(record.file)));
    got = outcome.levels;
    codes = [...new Set(outcome.errors.map((error) => error.code))].join(', ');
    if (showRules && got.schema === 'pass') {
      const name = record.file.replace(/^.*\//, '').replace(/\.json$/, '');
      for (const code of new Set(outcome.errors.map((error) => error.code))) {
        if (!fired.has(code)) fired.set(code, []);
        fired.get(code).push(name);
        if (checkSemantics(outcome.manifest, { ignore: new Set([code]) }).result !== got.semantics) {
          if (!neededBy.has(code)) neededBy.set(code, []);
          neededBy.get(code).push(name);
        }
      }
    }
    if (!LEVELS.every((level) => got[level] === want[level])) {
      const firstMessage = outcome.errors.length > 0 ? `; first message: ${outcome.errors[0].message}` : '';
      problem = `expected ${show(want)}${record.code ? ` (their code ${record.code})` : ''}; got ${show(got)}${codes ? ` (my codes: ${codes})` : ''}${firstMessage}`;
    }
  }
  if (problem === null) agreed += 1;
  else disagreements.push(`${record.file}: ${problem}`);
  if (verbose) lines.push(`${problem === null ? 'ok      ' : 'DISAGREE'} ${record.file}${codes ? `  [${codes}]` : ''}`);
}

// Files in the case directories that cases.json does not list are reported, not judged.
const listed = new Set(cases.map((record) => record.file));
const unlisted = [];
for (const directory of ['valid', 'invalid/json', 'invalid/schema', 'invalid/semantics', 'unsupported/semantics']) {
  if (!existsSync(at(`${directory}/`))) continue;
  for (const name of readdirSync(at(`${directory}/`)).sort()) {
    if (name.endsWith('.json') && !listed.has(`${directory}/${name}`)) unlisted.push(`${directory}/${name}`);
  }
}

// ---- text/NAME.SHEET.txt ------------------------------------------------------
const texts = existsSync(at('text/')) ? readdirSync(at('text/')).filter((name) => name.endsWith('.txt')).sort() : [];
let identical = 0;
for (const name of texts) {
  const stem = name.slice(0, -'.txt'.length);
  // NAME and SHEET may both contain dots; take the split for which valid/NAME.json exists.
  const splits = [];
  for (let dot = stem.indexOf('.'); dot >= 0; dot = stem.indexOf('.', dot + 1)) {
    if (existsSync(at(`valid/${stem.slice(0, dot)}.json`))) splits.push([stem.slice(0, dot), stem.slice(dot + 1)]);
  }
  let problem = null;
  if (splits.length !== 1) {
    problem = splits.length === 0 ? 'no valid/NAME.json matches this file name' : 'more than one valid/NAME.json matches this file name';
  } else {
    const [manifestName, sheetId] = splits[0];
    const outcome = checkManifest(readFileSync(at(`valid/${manifestName}.json`)));
    if (!LEVELS.every((level) => outcome.levels[level] === 'pass')) {
      problem = `valid/${manifestName}.json does not pass here (${show(outcome.levels)}), so there is no projection to compare`;
    } else {
      let mine = null;
      try {
        mine = Buffer.from(sheetText(outcome.manifest, sheetId), 'utf8');
      } catch (error) {
        problem = error.message;
      }
      if (mine !== null) {
        const theirs = readFileSync(at(`text/${name}`));
        if (!mine.equals(theirs)) {
          const a = mine.toString('utf8').split('\n');
          const b = theirs.toString('utf8').split('\n');
          let k = 0;
          while (k < a.length && k < b.length && a[k] === b[k]) k += 1;
          problem = `differs at line ${k + 1}\n      published: ${JSON.stringify(b[k] ?? '(end of file)')}\n      mine:      ${JSON.stringify(a[k] ?? '(end of file)')}`;
        }
      }
    }
  }
  if (problem === null) identical += 1;
  else disagreements.push(`text/${name}: ${problem}`);
  if (verbose) lines.push(`${problem === null ? 'ok      ' : 'DISAGREE'} text/${name}`);
}

// ---- summary -------------------------------------------------------------------
if (verbose) console.log(lines.join('\n'));
console.log(`cases: ${agreed} of ${cases.length} agree on level and result`);
console.log(`texts: ${identical} of ${texts.length} identical byte for byte`);
if (unlisted.length > 0) console.log(`not listed in cases.json, so not run: ${unlisted.join(', ')}`);
if (disagreements.length > 0) {
  console.log(`disagreements: ${disagreements.length}`);
  for (const line of disagreements) console.log(`  ${line}`);
}

// ---- --rules: what the semantic cases depend on ----------------------------------
// A case depends on a rule when, with that one rule switched off, this reader no
// longer gives the case its result. A rule that is only ever reported together
// with another rule has no case depending on it: a reader without it still agrees.
if (showRules) {
  const row = (code, names) => {
    const [section, basis] = RULES.get(code);
    return `  ${section.padStart(2)}  ${code.padEnd(34)} ${basis.padEnd(8)} ${names.join(', ')}`.trimEnd();
  };
  const depended = [...RULES.keys()].filter((code) => neededBy.has(code));
  const masked = [...RULES.keys()].filter((code) => fired.has(code) && !neededBy.has(code));
  const silent = [...RULES.keys()].filter((code) => !fired.has(code));
  console.log(`\nsemantic rules in this reader: ${RULES.size}. Columns: FORMAT.md section, rule, basis, cases.`);
  console.log(`rules that some case depends on: ${depended.length}`);
  for (const code of depended) console.log(row(code, neededBy.get(code)));
  console.log(`rules reported only in cases that break another rule too, so that no case depends on them: ${masked.length}`);
  for (const code of masked) console.log(row(code, fired.get(code)));
  console.log(`rules no case breaks: ${silent.length}`);
  for (const code of silent) console.log(row(code, []));
}

process.exitCode = disagreements.length === 0 ? 0 : 1;
