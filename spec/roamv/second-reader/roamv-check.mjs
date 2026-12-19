#!/usr/bin/env node
// A second reader for ROAMV 0.1.0-draft.1 manifests, written from FORMAT.md and
// manifest.schema.json. It checks three levels (json, schema, semantics) and
// writes the text projection of a sheet. See README.md.
//
//   node roamv-check.mjs MANIFEST.json
//   node roamv-check.mjs --text SHEET_ID MANIFEST.json

import { readFileSync, realpathSync, statSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

import { JSON_LIMITS, JsonFail, JsonUnsupported, parseStrictJson } from './strict-json.mjs';
import { loadSchema } from './schema.mjs';
import { COLLECTIONS, checkSemantics } from './semantics.mjs';
import { sheetText } from './sheet-text.mjs';

export { sheetText };

export const LEVELS = Object.freeze(['json', 'schema', 'semantics']);

/** FORMAT.md section 12: "record counts". Counted over the nine record collections. */
export const MAX_RECORDS = 1_000_000;

const EXIT_PASS = 0;
const EXIT_FAIL = 1;
const EXIT_UNSUPPORTED = 2;
const EXIT_USAGE = 3; // bad arguments, an unreadable file, an unknown sheet, an unimplemented schema keyword

let cachedSchema;
/** ../manifest.schema.json, loaded once. Throws if it uses a keyword this reader does not implement. */
export function manifestSchema() {
  cachedSchema ??= loadSchema(readFileSync(new URL('../manifest.schema.json', import.meta.url)));
  return cachedSchema;
}

/**
 * Check manifest bytes at the three levels, in order, stopping at the first
 * level that does not pass.
 *
 * Returns { levels, errors, manifest }. `levels` maps each level to "pass",
 * "fail", "unsupported" or "not_checked"; `errors` holds { level, code, message };
 * `manifest` is the decoded value when the JSON level passed, else null.
 */
export function checkManifest(bytes, schema = manifestSchema()) {
  const levels = { json: 'not_checked', schema: 'not_checked', semantics: 'not_checked' };
  const errors = [];
  let manifest = null;

  try {
    manifest = parseStrictJson(bytes);
  } catch (error) {
    if (error instanceof JsonFail) levels.json = 'fail';
    else if (error instanceof JsonUnsupported) levels.json = 'unsupported';
    else throw error;
    errors.push({ level: 'json', code: error.code, message: error.message });
    return { levels, errors, manifest };
  }
  levels.json = 'pass';

  if (manifest instanceof Map) {
    let records = 0;
    for (const name of COLLECTIONS) {
      const collection = manifest.get(name);
      if (collection instanceof Map) records += collection.size;
    }
    if (records > MAX_RECORDS) {
      levels.schema = 'unsupported';
      errors.push({ level: 'schema', code: 'records', message: `the manifest has ${records} records; this reader stops at ${MAX_RECORDS}` });
      return { levels, errors, manifest };
    }
  }

  const broken = schema.validate(manifest);
  if (broken.length > 0) {
    levels.schema = 'fail';
    for (const { path, keyword, message } of broken) {
      errors.push({ level: 'schema', code: keyword, message: `${path === '' ? '(root)' : path} ${message}` });
    }
    return { levels, errors, manifest };
  }
  levels.schema = 'pass';

  const semantic = checkSemantics(manifest);
  levels.semantics = semantic.result;
  for (const { code, message } of semantic.errors) errors.push({ level: 'semantics', code, message });
  return { levels, errors, manifest };
}

/** 0 when every level passed, 1 when one failed, 2 when one was unsupported. */
export function exitStatus(levels) {
  const results = LEVELS.map((level) => levels[level]);
  if (results.includes('fail')) return EXIT_FAIL;
  if (results.includes('unsupported')) return EXIT_UNSUPPORTED;
  return results.every((result) => result === 'pass') ? EXIT_PASS : EXIT_FAIL;
}

function checkFile(path) {
  // A file over the size limit is not read at all.
  const size = statSync(path).size;
  if (size > JSON_LIMITS.maxBytes) {
    return {
      levels: { json: 'unsupported', schema: 'not_checked', semantics: 'not_checked' },
      errors: [{ level: 'json', code: 'size', message: `the manifest is ${size} bytes; this reader stops at ${JSON_LIMITS.maxBytes}` }],
      manifest: null,
    };
  }
  return checkManifest(readFileSync(path));
}

const USAGE = `usage: node roamv-check.mjs MANIFEST.json
       node roamv-check.mjs --text SHEET_ID MANIFEST.json
`;

function main(args) {
  let sheetId = null;
  let path;
  if (args.length === 1 && !args[0].startsWith('--')) {
    [path] = args;
  } else if (args.length === 3 && args[0] === '--text') {
    [, sheetId, path] = args;
  } else {
    process.stderr.write(USAGE);
    return EXIT_USAGE;
  }

  let outcome;
  try {
    outcome = checkFile(path);
  } catch (error) {
    process.stderr.write(`roamv-check: ${error.message}\n`);
    return EXIT_USAGE;
  }
  const report = `${JSON.stringify({ levels: outcome.levels, errors: outcome.errors }, null, 2)}\n`;
  const status = exitStatus(outcome.levels);

  if (sheetId === null) {
    process.stdout.write(report);
    return status;
  }
  if (status !== EXIT_PASS) {
    process.stderr.write(report);
    return status;
  }
  let text;
  try {
    text = sheetText(outcome.manifest, sheetId);
  } catch (error) {
    process.stderr.write(`roamv-check: ${error.message}\n`);
    return EXIT_USAGE;
  }
  process.stdout.write(Buffer.from(text, 'utf8'));
  return EXIT_PASS;
}

const invokedDirectly = (() => {
  try {
    return process.argv[1] !== undefined && realpathSync(process.argv[1]) === realpathSync(fileURLToPath(import.meta.url));
  } catch {
    return false;
  }
})();

if (invokedDirectly) process.exitCode = main(process.argv.slice(2));
