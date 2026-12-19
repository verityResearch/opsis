// Semantic level: the cross-record rules of FORMAT.md that a manifest decides
// on its own, with no asset bytes and no media decoding. The input has already
// passed the schema.
//
// All arithmetic is on BigInt; no time, timestamp, ordinal or size is ever a Number.

export const SEMANTIC_LIMITS = Object.freeze({
  maxIntegerDigits: 1000, // FORMAT.md section 12: "integer digit counts"
});

export const COLLECTIONS = Object.freeze([
  'assets',
  'streams',
  'time_maps',
  'samples',
  'spans',
  'sheets',
  'coverage',
  'annotations',
  'processes',
]);

/**
 * Every rule this level enforces: code -> [FORMAT.md section, basis, statement].
 *
 * basis "stated"  the text says it in so many words
 *       "limit"   this reader's own size limit, which section 12 leaves to each reader
 *
 * Since the revisions of 2026-12-19 no rule here rests on a reading of this reader's own.
 */
export const RULES = new Map([
  ['limit.integer_digits', ['12', 'limit', "an integer string over this reader's digit limit is unsupported"]],
  ['extension.no_payload', ['11', 'stated', 'a required extension has a payload in at least one extensions map']],
  ['extension.required', ['11', 'stated', 'a required extension this reader does not implement makes the package unsupported']],
  ['reference.unresolved', ['3', 'stated', 'every reference resolves in the collection its field names']],
  ['rational.not_reduced', ['6', 'stated', 'a rational has no common factor, and zero is 0/1']],
  ['span.empty', ['6', 'stated', 'a span has start < end']],
  ['interval.empty', ['6', 'stated', 'an issue interval or analysed interval has start < end']],
  ['asset.path', ['2', 'stated', 'a local path has no empty, "." or ".." segment, leading slash, backslash, colon or control character']],
  ['asset.self_reference', ['2', 'stated', 'an asset is not manifest.json']],
  ['asset.not_local', ['2', 'stated', 'with source_mode embedded, every asset has a local path']],
  ['asset.derived_not_local', ['2', 'stated', 'a derived asset has a local path']],
  ['asset.cycle', ['5', 'stated', 'no asset is among its own transitive processing inputs']],
  ['stream.process_inputs', ['5', 'stated', "a stream's process lists the stream's asset among its inputs"]],
  ['stream.image_locator', ['5', 'stated', "an image stream's locator is whole_asset"]],
  ['stream.image_media_type', ['5', 'stated', "an image stream's asset has an image media type"]],
  ['stream.image_dimensions', ['5', 'stated', "an image stream's dimensions equal its asset's"]],
  ['time_map.stream_without_time_base', ['6', 'stated', "a time map's stream has a time base, whether or not a sample is mapped through the map"]],
  ['time_map.empty_domain', ['6', 'stated', 'a time map with both bounds has start_pts < end_pts']],
  ['time_map.overlap', ['6', 'stated', 'time maps for one stream and epoch do not overlap']],
  ['sample.native_kind', ['7', 'stated', 'native kind agrees with stream kind']],
  ['sample.process', ['7', 'stated', 'sample.process equals stream.process']],
  ['sample.map_stream', ['7', 'stated', "a mapped sample's time map is for the sample's stream"]],
  ['sample.map_epoch', ['7', 'stated', "a mapped sample's time map is for the sample's epoch"]],
  ['sample.map_without_pts', ['7', 'stated', 'a mapped sample has a PTS, so an image sample cannot be mapped']],
  ['sample.map_domain', ['7', 'stated', "the time map's domain contains the sample's PTS"]],
  ['sample.map_time', ['7', 'stated', 'a mapped time equals offset + rate * pts * time_base exactly']],
  ['sample.map_uncertainty', ['7', 'stated', "sample uncertainty is null when the map's is, and otherwise not below it"]],
  ['sample.preview_type', ['8', 'stated', 'a sample preview is image/png']],
  ['sample.preview_lineage', ['7', 'stated', "a preview is the stream's asset or has it among its transitive processing inputs"]],
  ['sample.duplicate', ['7', 'stated', 'two samples do not name one observation']],
  ['sample.audio_start_pts', ['7', 'stated', 'two audio ranges of one stream and epoch that begin at one index have equal PTS values']],
  ['sample.audio_start_time', ['7', 'stated', 'two audio ranges of one stream and epoch that begin at one index have equal times when both are known']],
  ['sample.frame_time_order', ['7', 'stated', 'known frame times are nondecreasing with presentation ordinal within a stream and epoch']],
  ['span.child_time', ['7', 'stated', 'a child span is temporally contained in its parent']],
  ['span.child_streams', ['7', 'stated', "a child span uses a subset of its parent's streams"]],
  ['span.cycle', ['7', 'stated', 'span children form an acyclic graph']],
  ['coverage.stream_not_in_span', ['9', 'stated', "a coverage record's stream is one of its span's streams"]],
  ['coverage.sample_stream', ['9', 'stated', 'selected and analysed samples belong to the coverage stream']],
  ['coverage.sample_time_unknown', ['9', 'stated', 'a sample of unknown time is not named by a coverage record']],
  ['coverage.sample_outside_span', ['9', 'stated', 'selected and analysed samples lie inside the span, [start,end)']],
  ['coverage.interval_outside_span', ['9', 'stated', 'analysed intervals are contained by the span']],
  ['coverage.interval_overlap', ['9', 'stated', 'analysed intervals do not overlap']],
  ['coverage.selected_order', ['9', 'stated', "a coverage record's selected_samples are nondecreasing in time, referenced by a sheet or not"]],
  ['coverage.max_selected_gap', ['9', 'stated', 'max_selected_gap is the greatest gap in span start, selected times, span end']],
  ['coverage.issue_interval', ['9', 'stated', "a coverage issue's interval is inside the record's span"]],
  ['sheet.image_role', ['8', 'stated', 'the sheet image is a derived asset']],
  ['sheet.image_type', ['8', 'stated', 'the sheet image is image/png']],
  ['sheet.render_process', ['8', 'stated', "the sheet image's producing process is the sheet's render_process"]],
  ['sheet.image_dimensions', ['8', 'stated', 'the sheet image has the dimensions the layout gives']],
  ['sheet.text_role', ['8', 'stated', 'the sheet text is a derived asset']],
  ['sheet.text_type', ['8', 'stated', 'the sheet text is text/plain']],
  ['sheet.tile_budget', ['9', 'stated', 'the tile count does not exceed the budget']],
  ['sheet.cell_range', ['8', 'stated', "a tile's cell is less than columns times rows"]],
  ['sheet.cell_order', ['8', 'stated', 'tiles are in strictly increasing cell order']],
  ['sheet.sample_repeated', ['8', 'stated', 'a sample is in at most one tile of a sheet']],
  ['sheet.tile_sample_kind', ['8', 'stated', "a tile's sample is a frame or an image, not an audio range or a record"]],
  ['sheet.sample_time_unknown', ['6', 'stated', 'a sample with unknown time is not in a sheet']],
  ['sheet.time_order', ['8', 'stated', 'tile samples are nondecreasing in time']],
  ['sheet.repeated_time_order', ['8', 'stated', 'tiles with one time keep presentation order within a stream and epoch']],
  ['sheet.content_rect', ['8', 'stated', 'content_rect fits inside the tile cell']],
  ['sheet.source_rect_without_preview', ['8', 'stated', 'a source crop requires sample.image']],
  ['sheet.source_rect', ['8', 'stated', 'source_rect lies within the sample preview']],
  ['sheet.lineage', ['8', 'stated', "the sheet image's transitive processing inputs include each tile's preview, or its stream asset"]],
  ['sheet.coverage_per_stream', ['9', 'stated', 'a sheet references exactly one coverage record for each stream it displays']],
  ['sheet.coverage_span', ['9', 'stated', "a sheet's coverage records are for the sheet's own span"]],
  ['sheet.coverage_undisplayed_stream', ['9', 'stated', 'a sheet references no coverage record for a stream it does not display']],
  ['sheet.coverage_selected', ['9', 'stated', "a referenced coverage record's selected_samples are the sheet's samples for its stream, in the order of the sheet's tiles"]],
  ['sheet.issue_interval', ['9', 'stated', "a sheet issue's interval is inside the sheet's span"]],
]);

const NOUN = {
  assets: 'asset',
  streams: 'stream',
  time_maps: 'time map',
  samples: 'sample',
  spans: 'span',
  coverage: 'coverage record',
  processes: 'process',
};

const TARGET_COLLECTION = { asset: 'assets', stream: 'streams', sample: 'samples', span: 'spans' };
const NATIVE_KIND_OF_STREAM = { video: 'frame', image: 'image', audio: 'audio', data: 'record' };

function gcd(a, b) {
  let x = a < 0n ? -a : a;
  let y = b < 0n ? -b : b;
  while (y !== 0n) [x, y] = [y, x % y];
  return x;
}

/** An exact fraction with a positive denominator. Not kept in lowest terms; compare with cmp(). */
class Q {
  constructor(n, d) {
    this.n = n;
    this.d = d;
  }

  /** From a manifest rational record, or null for null. */
  static read(record) {
    return record === null || record === undefined ? null : new Q(BigInt(record.get('n')), BigInt(record.get('d')));
  }

  cmp(o) {
    const left = this.n * o.d;
    const right = o.n * this.d;
    return left < right ? -1 : left > right ? 1 : 0;
  }

  add(o) {
    return new Q(this.n * o.d + o.n * this.d, this.d * o.d);
  }

  sub(o) {
    return new Q(this.n * o.d - o.n * this.d, this.d * o.d);
  }

  mul(o) {
    return new Q(this.n * o.n, this.d * o.d);
  }

  toString() {
    const g = gcd(this.n, this.d);
    return `${this.n / g}/${this.d / g}`;
  }
}

function* issueIntervals(prefix, issues) {
  if (issues === undefined) return; // section 3: a missing issues array is empty
  for (let k = 0; k < issues.length; k += 1) {
    const interval = issues[k].get('interval');
    if (interval !== undefined) yield [`${prefix}.issues[${k}].interval`, interval];
  }
}

/** Every interval record outside spans: issue intervals and analysed intervals. */
function* intervalsOf(C) {
  for (const [id, sample] of C.samples) yield* issueIntervals(`samples.${id}`, sample.get('issues'));
  for (const [id, sheet] of C.sheets) yield* issueIntervals(`sheets.${id}`, sheet.get('issues'));
  for (const [id, cover] of C.coverage) {
    const analysed = cover.get('analyzed_intervals');
    for (let k = 0; k < analysed.length; k += 1) yield [`coverage.${id}.analyzed_intervals[${k}]`, analysed[k]];
    yield* issueIntervals(`coverage.${id}`, cover.get('issues'));
  }
}

/** Every rational record the schema defines. Open data (parameters, data, extensions) is not looked into. */
function* rationalsOf(C) {
  for (const [id, stream] of C.streams) {
    if (stream.get('time_base') !== null) yield [`streams.${id}.time_base`, stream.get('time_base')];
  }
  for (const [id, map] of C.time_maps) {
    yield [`time_maps.${id}.rate`, map.get('rate')];
    yield [`time_maps.${id}.offset`, map.get('offset')];
    if (map.get('uncertainty') !== null) yield [`time_maps.${id}.uncertainty`, map.get('uncertainty')];
  }
  for (const [id, sample] of C.samples) {
    if (sample.get('time') !== null) yield [`samples.${id}.time`, sample.get('time')];
    if (sample.get('uncertainty') !== null) yield [`samples.${id}.uncertainty`, sample.get('uncertainty')];
  }
  for (const [id, span] of C.spans) {
    yield [`spans.${id}.start`, span.get('start')];
    yield [`spans.${id}.end`, span.get('end')];
  }
  for (const [id, cover] of C.coverage) yield [`coverage.${id}.max_selected_gap`, cover.get('max_selected_gap')];
  for (const [where, interval] of intervalsOf(C)) {
    yield [`${where}.start`, interval.get('start')];
    yield [`${where}.end`, interval.get('end')];
  }
}

/** Every integer string the schema defines. */
function* integerStringsOf(C) {
  for (const [id, asset] of C.assets) yield [`assets.${id}.bytes`, asset.get('bytes')];
  for (const [id, map] of C.time_maps) {
    for (const key of ['start_pts', 'end_pts']) {
      if (map.get(key) !== null) yield [`time_maps.${id}.${key}`, map.get(key)];
    }
  }
  for (const [id, sample] of C.samples) {
    const native = sample.get('native');
    for (const key of ['ordinal', 'index', 'count', 'pts']) {
      const value = native.get(key);
      if (typeof value === 'string') yield [`samples.${id}.native.${key}`, value];
    }
  }
  for (const [where, rational] of rationalsOf(C)) {
    yield [`${where}.n`, rational.get('n')];
    yield [`${where}.d`, rational.get('d')];
  }
}

/** Section 2: why `path` is not an acceptable local asset path, or null. */
function pathProblem(path) {
  if (path.startsWith('/')) return 'starts with a slash';
  if (path.includes('\\')) return 'contains a backslash';
  if (path.includes(':')) return 'contains a colon';
  for (const ch of path) {
    const cp = ch.codePointAt(0);
    if (cp <= 0x1f || (cp >= 0x7f && cp <= 0x9f)) return 'contains a control character';
  }
  for (const segment of path.split('/')) {
    if (segment === '') return 'has an empty segment';
    if (segment === '.' || segment === '..') return `has a "${segment}" segment`;
  }
  return null;
}

/** Report each node of `ids` that can reach itself through `next(id)`. Iterative, so depth is not a limit. */
function findCycles(ids, next, report) {
  const IN_PROGRESS = 1;
  const DONE = 2;
  const state = new Map();
  const reported = new Set();
  for (const root of ids) {
    if (state.has(root)) continue;
    state.set(root, IN_PROGRESS);
    const stack = [{ id: root, at: 0 }];
    while (stack.length > 0) {
      const top = stack[stack.length - 1];
      const targets = next(top.id);
      if (top.at >= targets.length) {
        state.set(top.id, DONE);
        stack.pop();
        continue;
      }
      const target = targets[top.at];
      top.at += 1;
      if (state.get(target) === IN_PROGRESS) {
        if (!reported.has(target)) report(target);
        reported.add(target);
      } else if (!state.has(target)) {
        state.set(target, IN_PROGRESS);
        stack.push({ id: target, at: 0 });
      }
    }
  }
}

/**
 * Returns { result, errors } where result is "pass", "fail" or "unsupported"
 * and each error is { code, message } with a code from RULES.
 *
 * `options.ignore` is a set of rule codes to leave unreported. It exists for
 * run-conformance.mjs --rules, which asks what each conformance case depends on.
 */
export function checkSemantics(manifest, options = {}) {
  const ignore = options.ignore ?? new Set();
  const errors = [];
  const no = (code, message) => {
    if (!RULES.has(code)) throw new Error(`unregistered rule code ${code}`);
    if (!ignore.has(code)) errors.push({ code, message });
  };

  const C = {};
  for (const name of COLLECTIONS) C[name] = manifest.get(name) ?? new Map(); // section 3: missing means empty
  const { assets, streams, time_maps: timeMaps, samples, spans, sheets, coverage, annotations, processes } = C;
  const listOf = (record, key) => record.get(key) ?? []; // section 3: missing arrays are empty

  // ---- Section 12: this reader's size limit, before any arithmetic. -------------
  for (const [where, text] of integerStringsOf(C)) {
    const digits = text.startsWith('-') ? text.length - 1 : text.length;
    if (digits > SEMANTIC_LIMITS.maxIntegerDigits) {
      no('limit.integer_digits', `${where} has ${digits} digits; this reader stops at ${SEMANTIC_LIMITS.maxIntegerDigits}`);
    }
  }
  if (errors.length > 0) return { result: 'unsupported', errors };

  // ---- Section 11: required extensions. ----------------------------------------
  // "Its payload MUST also appear in at least one extensions map, the root's or any
  // record's. A manifest that requires an extension and carries no payload for it
  // is invalid for every reader." A reader that lacks a required extension then
  // "reports unsupported ... at the semantic level and in place of any other
  // semantic finding but a missing payload". This reader implements no extension.
  const required = manifest.get('required_extensions');
  if (required.length > 0) {
    const carried = new Set();
    const collect = (record) => {
      const map = record.get('extensions');
      if (map !== undefined) for (const key of map.keys()) carried.add(key);
    };
    collect(manifest);
    for (const name of COLLECTIONS) for (const record of C[name].values()) collect(record);
    for (const id of required) {
      if (!carried.has(id)) no('extension.no_payload', `required extension "${id}" has no payload in any extensions map`);
    }
    if (errors.length > 0) return { result: 'fail', errors };
    for (const id of required) no('extension.required', `required extension "${id}" is not implemented by this reader`);
    if (errors.length > 0) return { result: 'unsupported', errors };
  }

  // ---- Sections 1 and 3: every reference resolves in the collection its field names.
  let unresolved = false;
  const ref = (collection, id, where) => {
    if (C[collection].has(id)) return;
    unresolved = true;
    no('reference.unresolved', `${where} names the ${NOUN[collection]} "${id}", which is not in ${collection}`);
  };
  listOf(manifest, 'entrypoints').forEach((id, k) => ref('spans', id, `entrypoints[${k}]`));
  for (const [id, asset] of assets) {
    if (asset.has('process')) ref('processes', asset.get('process'), `assets.${id}.process`);
  }
  for (const [id, stream] of streams) {
    ref('assets', stream.get('asset'), `streams.${id}.asset`);
    ref('processes', stream.get('process'), `streams.${id}.process`);
  }
  for (const [id, map] of timeMaps) {
    ref('streams', map.get('stream'), `time_maps.${id}.stream`);
    ref('processes', map.get('process'), `time_maps.${id}.process`);
  }
  for (const [id, sample] of samples) {
    ref('streams', sample.get('stream'), `samples.${id}.stream`);
    ref('processes', sample.get('process'), `samples.${id}.process`);
    if (typeof sample.get('time_map') === 'string') ref('time_maps', sample.get('time_map'), `samples.${id}.time_map`);
    if (sample.has('image')) ref('assets', sample.get('image'), `samples.${id}.image`);
  }
  for (const [id, span] of spans) {
    span.get('streams').forEach((s, k) => ref('streams', s, `spans.${id}.streams[${k}]`));
    listOf(span, 'children').forEach((s, k) => ref('spans', s, `spans.${id}.children[${k}]`));
    listOf(span, 'related').forEach((s, k) => ref('spans', s, `spans.${id}.related[${k}]`));
    ref('processes', span.get('process'), `spans.${id}.process`);
  }
  for (const [id, sheet] of sheets) {
    ref('spans', sheet.get('span'), `sheets.${id}.span`);
    ref('assets', sheet.get('image'), `sheets.${id}.image`);
    ref('assets', sheet.get('text'), `sheets.${id}.text`);
    sheet.get('tiles').forEach((tile, k) => ref('samples', tile.get('sample'), `sheets.${id}.tiles[${k}].sample`));
    const selection = sheet.get('selection');
    ref('processes', selection.get('process'), `sheets.${id}.selection.process`);
    selection.get('coverage').forEach((c, k) => ref('coverage', c, `sheets.${id}.selection.coverage[${k}]`));
    ref('processes', sheet.get('render_process'), `sheets.${id}.render_process`);
  }
  for (const [id, cover] of coverage) {
    ref('spans', cover.get('span'), `coverage.${id}.span`);
    ref('streams', cover.get('stream'), `coverage.${id}.stream`);
    if (cover.get('analysis_process') !== null) ref('processes', cover.get('analysis_process'), `coverage.${id}.analysis_process`);
    cover.get('analyzed_samples').forEach((s, k) => ref('samples', s, `coverage.${id}.analyzed_samples[${k}]`));
    cover.get('selected_samples').forEach((s, k) => ref('samples', s, `coverage.${id}.selected_samples[${k}]`));
  }
  for (const [id, annotation] of annotations) {
    annotation.get('targets').forEach((target, k) => {
      ref(TARGET_COLLECTION[target.get('type')], target.get('id'), `annotations.${id}.targets[${k}]`);
    });
    ref('processes', annotation.get('process'), `annotations.${id}.process`);
  }
  for (const [id, process] of processes) {
    process.get('inputs').forEach((a, k) => ref('assets', a, `processes.${id}.inputs[${k}]`));
  }
  // Nothing below can be evaluated across a reference that leads nowhere.
  if (unresolved) return { result: errors.length === 0 ? 'pass' : 'fail', errors };

  // ---- Section 6: exact values. -------------------------------------------------
  for (const [where, record] of rationalsOf(C)) {
    const n = BigInt(record.get('n'));
    const d = BigInt(record.get('d'));
    if (gcd(n, d) !== 1n) no('rational.not_reduced', `${where} is ${n}/${d}, which is not in lowest terms`);
  }
  for (const [id, span] of spans) {
    if (Q.read(span.get('start')).cmp(Q.read(span.get('end'))) >= 0) no('span.empty', `spans.${id} does not have start < end`);
  }
  for (const [where, interval] of intervalsOf(C)) {
    if (Q.read(interval.get('start')).cmp(Q.read(interval.get('end'))) >= 0) no('interval.empty', `${where} does not have start < end`);
  }

  // ---- Section 2: where assets may live, and what a local path may look like. ---
  const embedded = manifest.get('source_mode') === 'embedded';
  for (const [id, asset] of assets) {
    const location = asset.get('location');
    if (location.has('path')) {
      const path = location.get('path');
      const problem = pathProblem(path);
      if (problem !== null) no('asset.path', `assets.${id}.location.path ${problem}`);
      else if (path === 'manifest.json') no('asset.self_reference', `assets.${id} is the manifest itself`);
    } else if (asset.get('role') === 'derived') {
      no('asset.derived_not_local', `assets.${id} is derived, so it must have a local path`);
    } else if (embedded) {
      no('asset.not_local', `assets.${id} has no local path, but source_mode is embedded`);
    }
  }

  // ---- Section 5: asset dependencies. -------------------------------------------
  const directInputs = (assetId) => {
    const process = assets.get(assetId).get('process');
    return process === undefined ? [] : processes.get(process).get('inputs');
  };
  findCycles(assets.keys(), directInputs, (id) => no('asset.cycle', `assets.${id} is among its own transitive processing inputs`));
  const closures = new Map();
  /** The assets reachable through producing processes' inputs. Safe on a cyclic graph. */
  const transitiveInputs = (assetId) => {
    let seen = closures.get(assetId);
    if (seen !== undefined) return seen;
    seen = new Set();
    const todo = [...directInputs(assetId)];
    while (todo.length > 0) {
      const id = todo.pop();
      if (seen.has(id)) continue;
      seen.add(id);
      for (const input of directInputs(id)) todo.push(input);
    }
    closures.set(assetId, seen);
    return seen;
  };

  // ---- Section 5: streams. ------------------------------------------------------
  const inputSets = new Map();
  const inputsOf = (processId) => {
    if (!inputSets.has(processId)) inputSets.set(processId, new Set(processes.get(processId).get('inputs')));
    return inputSets.get(processId);
  };
  for (const [id, stream] of streams) {
    const assetId = stream.get('asset');
    if (!inputsOf(stream.get('process')).has(assetId)) {
      no('stream.process_inputs', `streams.${id}: process "${stream.get('process')}" does not list the stream's asset "${assetId}" among its inputs`);
    }
    if (stream.get('kind') === 'image') {
      const asset = assets.get(assetId);
      if (stream.get('locator').get('kind') !== 'whole_asset') no('stream.image_locator', `streams.${id} is an image stream, so its locator must be whole_asset`);
      if (!asset.get('media_type').startsWith('image/')) {
        no('stream.image_media_type', `streams.${id} is an image stream, but assets.${assetId} is ${asset.get('media_type')}`);
      }
      const own = stream.get('dimensions');
      const theirs = asset.get('dimensions');
      if (
        theirs !== undefined &&
        (own.get('width').toBigInt() !== theirs.get('width').toBigInt() || own.get('height').toBigInt() !== theirs.get('height').toBigInt())
      ) {
        no('stream.image_dimensions', `streams.${id} is an image stream whose dimensions differ from those of assets.${assetId}`);
      }
    }
  }

  // ---- Section 6: time maps. ----------------------------------------------------
  const pts = (value) => (value === null || value === undefined ? null : BigInt(value));
  {
    const groups = new Map();
    for (const [id, map] of timeMaps) {
      if (streams.get(map.get('stream')).get('time_base') === null) {
        no('time_map.stream_without_time_base', `time_maps.${id}: stream "${map.get('stream')}" has no time_base`);
      }
      const start = pts(map.get('start_pts'));
      const end = pts(map.get('end_pts'));
      if (start !== null && end !== null && start >= end) {
        no('time_map.empty_domain', `time_maps.${id}: the domain [${start},${end}) is empty`);
        continue;
      }
      const key = `${map.get('stream')}\u0000${map.get('epoch')}`;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push({ id, start, end });
    }
    for (const group of groups.values()) {
      // Unbounded starts first; then any overlap shows between neighbours.
      group.sort((a, b) => {
        if (a.start === null || b.start === null) return a.start === b.start ? 0 : a.start === null ? -1 : 1;
        return a.start < b.start ? -1 : a.start > b.start ? 1 : 0;
      });
      for (let k = 1; k < group.length; k += 1) {
        const a = group[k - 1];
        const b = group[k];
        if (a.end === null || b.start === null || b.start < a.end) {
          no('time_map.overlap', `time_maps.${a.id} and time_maps.${b.id} overlap for the same stream and epoch`);
        }
      }
    }
  }

  // ---- Section 7: samples. ------------------------------------------------------
  const timeOf = new Map(); // sample ID -> Q or null
  {
    const observations = new Map(); // observation -> first sample ID
    const audioStarts = new Map(); // stream, epoch, index -> the first range from that index, and the first with a known time
    const frames = new Map(); // stream, epoch -> [{ id, ordinal, time }]

    for (const [id, sample] of samples) {
      const here = `samples.${id}`;
      const streamId = sample.get('stream');
      const stream = streams.get(streamId);
      const native = sample.get('native');
      const kind = native.get('kind');
      const time = Q.read(sample.get('time'));
      const uncertainty = Q.read(sample.get('uncertainty'));
      timeOf.set(id, time);

      if (kind !== NATIVE_KIND_OF_STREAM[stream.get('kind')]) {
        no('sample.native_kind', `${here}: native kind ${kind} does not agree with the ${stream.get('kind')} stream "${streamId}"`);
      }
      if (sample.get('process') !== stream.get('process')) {
        no('sample.process', `${here}: process "${sample.get('process')}" is not the stream's process "${stream.get('process')}"`);
      }

      if (sample.get('time_basis') === 'mapped') {
        const mapId = sample.get('time_map');
        const map = timeMaps.get(mapId);
        if (map.get('stream') !== streamId) no('sample.map_stream', `${here}: time map "${mapId}" is for another stream`);
        // An image locator has neither epoch nor PTS; the missing PTS is the one thing reported for it.
        if (native.has('epoch') && native.get('epoch') !== map.get('epoch')) no('sample.map_epoch', `${here}: time map "${mapId}" is for another epoch`);
        const nativePts = pts(native.get('pts'));
        if (nativePts === null) {
          no('sample.map_without_pts', `${here}: a mapped sample must have a PTS`);
        } else {
          const start = pts(map.get('start_pts'));
          const end = pts(map.get('end_pts'));
          if ((start !== null && nativePts < start) || (end !== null && nativePts >= end)) {
            no('sample.map_domain', `${here}: PTS ${nativePts} is outside the domain of time map "${mapId}"`);
          }
          // package_time = offset + rate * native_pts * stream.time_base, for the map's stream.
          // A map whose stream has no time base is reported above, once, and not here.
          const timeBase = Q.read(streams.get(map.get('stream')).get('time_base'));
          if (timeBase !== null) {
            const mapped = Q.read(map.get('offset')).add(Q.read(map.get('rate')).mul(new Q(nativePts, 1n)).mul(timeBase));
            if (mapped.cmp(time) !== 0) no('sample.map_time', `${here}: time ${time} is not the mapping result ${mapped}`);
          }
        }
        const bound = Q.read(map.get('uncertainty'));
        if (bound === null) {
          if (uncertainty !== null) no('sample.map_uncertainty', `${here}: uncertainty must be null because the time map's is`);
        } else if (uncertainty !== null && uncertainty.cmp(bound) < 0) {
          no('sample.map_uncertainty', `${here}: uncertainty ${uncertainty} is smaller than the time map's ${bound}`);
        }
      }

      if (sample.has('image')) {
        const previewId = sample.get('image');
        const preview = assets.get(previewId);
        if (preview.get('media_type') !== 'image/png') no('sample.preview_type', `${here}: preview assets.${previewId} is ${preview.get('media_type')}, not image/png`);
        const source = stream.get('asset');
        if (previewId !== source && !transitiveInputs(previewId).has(source)) {
          no('sample.preview_lineage', `${here}: preview assets.${previewId} is neither the stream's asset "${source}" nor derived from it`);
        }
      }

      // Two samples MUST NOT name one observation: stream, epoch and ordinal for a
      // frame; stream, epoch, index and count for an audio range; stream, epoch and
      // index for a record; the stream for an image.
      let identity;
      if (kind === 'frame') identity = `${streamId}\u0000frame\u0000${native.get('epoch')}\u0000${native.get('ordinal')}`;
      else if (kind === 'image') identity = `${streamId}\u0000image`;
      else if (kind === 'audio') identity = `${streamId}\u0000audio\u0000${native.get('epoch')}\u0000${native.get('index')}\u0000${native.get('count')}`;
      else identity = `${streamId}\u0000record\u0000${native.get('epoch')}\u0000${native.get('index')}`;
      if (observations.has(identity)) {
        no('sample.duplicate', `${here} and samples.${observations.get(identity)} name one observation`);
      } else {
        observations.set(identity, id);
        // Two audio ranges that begin at one index and differ in count are two
        // observations of one starting frame: "their PTS values MUST be equal:
        // both null, or the same number. Their times identify that same sample
        // frame, so when both times are known they MUST be equal too."
        if (kind === 'audio') {
          const start = `${streamId}\u0000${native.get('epoch')}\u0000${native.get('index')}`;
          const first = audioStarts.get(start);
          if (first === undefined) {
            audioStarts.set(start, { id, pts: native.get('pts'), timed: time === null ? null : { id, time } });
          } else {
            if (first.pts !== native.get('pts')) {
              no('sample.audio_start_pts', `${here} and samples.${first.id} begin at one audio sample index but give different PTS values`);
            }
            if (time !== null) {
              if (first.timed === null) first.timed = { id, time };
              else if (first.timed.time.cmp(time) !== 0) {
                no('sample.audio_start_time', `${here} and samples.${first.timed.id} begin at one audio sample index but have different times`);
              }
            }
          }
        }
      }

      if (kind === 'frame' && time !== null) {
        const key = `${streamId}\u0000${native.get('epoch')}`;
        if (!frames.has(key)) frames.set(key, []);
        frames.get(key).push({ id, ordinal: BigInt(native.get('ordinal')), time });
      }
    }

    // Known frame times are nondecreasing with presentation ordinal.
    for (const group of frames.values()) {
      group.sort((a, b) => (a.ordinal < b.ordinal ? -1 : a.ordinal > b.ordinal ? 1 : 0));
      for (let k = 1; k < group.length; k += 1) {
        if (group[k - 1].ordinal !== group[k].ordinal && group[k - 1].time.cmp(group[k].time) > 0) {
          no('sample.frame_time_order', `samples.${group[k].id} has a later presentation ordinal than samples.${group[k - 1].id} but an earlier time`);
        }
      }
    }
  }

  // ---- Section 7: spans. --------------------------------------------------------
  const spanBounds = new Map();
  const spanStreams = new Map();
  for (const [id, span] of spans) {
    spanBounds.set(id, { start: Q.read(span.get('start')), end: Q.read(span.get('end')) });
    spanStreams.set(id, new Set(span.get('streams')));
  }
  const within = (inner, outer) => outer.start.cmp(inner.start) <= 0 && inner.end.cmp(outer.end) <= 0;
  for (const [id, span] of spans) {
    const parentStreams = spanStreams.get(id);
    for (const childId of listOf(span, 'children')) {
      if (!within(spanBounds.get(childId), spanBounds.get(id))) no('span.child_time', `spans.${childId} is a child of spans.${id} but is not inside its interval`);
      if (!spans.get(childId).get('streams').every((s) => parentStreams.has(s))) {
        no('span.child_streams', `spans.${childId} is a child of spans.${id} but uses a stream the parent does not`);
      }
    }
  }
  findCycles(spans.keys(), (id) => listOf(spans.get(id), 'children'), (id) => no('span.cycle', `spans.${id} is its own descendant`));

  const issuesInside = (prefix, issues, bounds, code) => {
    for (const [where, interval] of issueIntervals(prefix, issues)) {
      if (!within({ start: Q.read(interval.get('start')), end: Q.read(interval.get('end')) }, bounds)) {
        no(code, `${where} is not inside the record's span`);
      }
    }
  };

  // ---- Section 9: coverage. -----------------------------------------------------
  for (const [id, cover] of coverage) {
    const here = `coverage.${id}`;
    const spanId = cover.get('span');
    const bounds = spanBounds.get(spanId);
    const streamId = cover.get('stream');

    if (!spanStreams.get(spanId).has(streamId)) {
      no('coverage.stream_not_in_span', `${here}: stream "${streamId}" is not one of the streams of spans.${spanId}`);
    }

    const member = (sampleId, list) => {
      if (samples.get(sampleId).get('stream') !== streamId) no('coverage.sample_stream', `${here}.${list}: samples.${sampleId} is not in stream "${streamId}"`);
      const time = timeOf.get(sampleId);
      if (time === null) no('coverage.sample_time_unknown', `${here}.${list}: samples.${sampleId} has no known time, so it cannot lie inside the span`);
      else if (time.cmp(bounds.start) < 0 || time.cmp(bounds.end) >= 0) no('coverage.sample_outside_span', `${here}.${list}: samples.${sampleId} is at ${time}, outside the span`);
    };
    for (const sampleId of cover.get('selected_samples')) member(sampleId, 'selected_samples');
    for (const sampleId of cover.get('analyzed_samples')) member(sampleId, 'analyzed_samples');

    const analysed = cover.get('analyzed_intervals').map((interval, k) => ({ k, start: Q.read(interval.get('start')), end: Q.read(interval.get('end')) }));
    for (const interval of analysed) {
      if (!within(interval, bounds)) no('coverage.interval_outside_span', `${here}.analyzed_intervals[${interval.k}] is not contained by the span`);
    }
    analysed.sort((a, b) => a.start.cmp(b.start));
    for (let k = 1; k < analysed.length; k += 1) {
      if (analysed[k].start.cmp(analysed[k - 1].end) < 0) {
        no('coverage.interval_overlap', `${here}.analyzed_intervals[${analysed[k - 1].k}] and [${analysed[k].k}] overlap`);
      }
    }

    const selected = cover.get('selected_samples');
    const times = selected.map((sampleId) => timeOf.get(sampleId));
    for (let k = 1; k < times.length; k += 1) {
      if (times[k - 1] !== null && times[k] !== null && times[k].cmp(times[k - 1]) < 0) {
        no('coverage.selected_order', `${here}.selected_samples: samples.${selected[k]} is earlier than samples.${selected[k - 1]} before it`);
      }
    }
    if (times.every((time) => time !== null)) {
      const points = [bounds.start, ...times, bounds.end].sort((a, b) => a.cmp(b));
      let greatest = points[1].sub(points[0]);
      for (let k = 2; k < points.length; k += 1) {
        const gap = points[k].sub(points[k - 1]);
        if (gap.cmp(greatest) > 0) greatest = gap;
      }
      const stated = Q.read(cover.get('max_selected_gap'));
      if (stated.cmp(greatest) !== 0) no('coverage.max_selected_gap', `${here}.max_selected_gap is ${stated}; the records give ${greatest}`);
    }

    issuesInside(here, cover.get('issues'), bounds, 'coverage.issue_interval');
  }

  // ---- Sections 8 and 9: sheets. ------------------------------------------------
  for (const [id, sheet] of sheets) {
    const here = `sheets.${id}`;
    const bounds = spanBounds.get(sheet.get('span'));
    const imageId = sheet.get('image');
    const image = assets.get(imageId);
    const textId = sheet.get('text');
    const text = assets.get(textId);
    const layout = sheet.get('layout');
    const columns = layout.get('columns').toBigInt();
    const rows = layout.get('rows').toBigInt();
    const tileWidth = layout.get('tile_width').toBigInt();
    const tileHeight = layout.get('tile_height').toBigInt();
    const gap = layout.get('gap').toBigInt();
    const tiles = sheet.get('tiles');
    const selection = sheet.get('selection');

    if (image.get('role') !== 'derived') no('sheet.image_role', `${here}: image assets.${imageId} is not a derived asset`);
    if (image.get('media_type') !== 'image/png') no('sheet.image_type', `${here}: image assets.${imageId} is ${image.get('media_type')}, not image/png`);
    if (image.get('process') !== sheet.get('render_process')) {
      no('sheet.render_process', `${here}: image assets.${imageId} is not produced by render_process "${sheet.get('render_process')}"`);
    }
    const width = columns * tileWidth + (columns - 1n) * gap;
    const height = rows * tileHeight + (rows - 1n) * gap;
    const dimensions = image.get('dimensions');
    if (dimensions !== undefined && (dimensions.get('width').toBigInt() !== width || dimensions.get('height').toBigInt() !== height)) {
      no('sheet.image_dimensions', `${here}: the layout makes ${width}x${height}, but assets.${imageId} declares ${dimensions.get('width').toBigInt()}x${dimensions.get('height').toBigInt()}`);
    }
    if (text.get('role') !== 'derived') no('sheet.text_role', `${here}: text assets.${textId} is not a derived asset`);
    if (text.get('media_type') !== 'text/plain') no('sheet.text_type', `${here}: text assets.${textId} is ${text.get('media_type')}, not text/plain`);

    if (BigInt(tiles.length) > selection.get('tile_budget').toBigInt()) {
      no('sheet.tile_budget', `${here}: ${tiles.length} tiles exceed the budget of ${selection.get('tile_budget').toBigInt()}`);
    }

    const sheetInputs = transitiveInputs(imageId);
    const seenSamples = new Set();
    const shown = []; // per tile: { sampleId, streamId, epoch, ordinal, time }
    let previousCell = -1n;
    let previousTime = null;
    tiles.forEach((tile, k) => {
      const at = `${here}.tiles[${k}]`;
      const cell = tile.get('cell').toBigInt();
      if (cell >= columns * rows) no('sheet.cell_range', `${at}: cell ${cell} is outside the ${columns}x${rows} grid`);
      if (cell <= previousCell) no('sheet.cell_order', `${at}: cells are not in strictly increasing order`);
      previousCell = cell;

      const sampleId = tile.get('sample');
      const sample = samples.get(sampleId);
      const streamId = sample.get('stream');
      const stream = streams.get(streamId);
      const native = sample.get('native');
      if (seenSamples.has(sampleId)) no('sheet.sample_repeated', `${at}: samples.${sampleId} is already in another tile of this sheet`);
      seenSamples.add(sampleId);
      if (native.get('kind') !== 'frame' && native.get('kind') !== 'image') {
        no('sheet.tile_sample_kind', `${at}: samples.${sampleId} is ${native.get('kind') === 'audio' ? 'an audio range' : 'a record'}, which cannot fill a tile`);
      }

      const time = timeOf.get(sampleId);
      if (time === null) {
        no('sheet.sample_time_unknown', `${at}: samples.${sampleId} has no known time`);
      } else {
        if (previousTime !== null && time.cmp(previousTime) < 0) no('sheet.time_order', `${at}: samples.${sampleId} is earlier than the tile before it`);
        previousTime = time;
      }
      shown.push({
        sampleId,
        streamId,
        epoch: native.get('epoch'),
        ordinal: native.get('kind') === 'frame' ? BigInt(native.get('ordinal')) : null,
        time,
      });

      const [x, y, w, h] = tile.get('content_rect').map((value) => value.toBigInt());
      if (x + w > tileWidth || y + h > tileHeight) no('sheet.content_rect', `${at}: content_rect does not fit inside the ${tileWidth}x${tileHeight} cell`);

      const crop = tile.get('source_rect');
      if (crop !== null) {
        if (!sample.has('image')) {
          no('sheet.source_rect_without_preview', `${at}: source_rect needs samples.${sampleId} to have an image`);
        } else {
          const preview = assets.get(sample.get('image')).get('dimensions');
          const [cx, cy, cw, ch] = crop.map((value) => value.toBigInt());
          if (preview !== undefined && (cx + cw > preview.get('width').toBigInt() || cy + ch > preview.get('height').toBigInt())) {
            no('sheet.source_rect', `${at}: source_rect does not fit inside the preview of samples.${sampleId}`);
          }
        }
      }

      const needed = sample.has('image') ? sample.get('image') : stream.get('asset');
      if (!sheetInputs.has(needed)) {
        no('sheet.lineage', `${at}: assets.${needed} is not among the transitive processing inputs of the sheet image assets.${imageId}`);
      }
    });

    // Repeated times keep presentation order within a stream and epoch.
    let runTime = null;
    const lastInRun = new Map(); // stream, epoch -> the latest frame shown at runTime
    for (const entry of shown) {
      if (entry.time === null || runTime === null || entry.time.cmp(runTime) !== 0) {
        runTime = entry.time;
        lastInRun.clear();
      }
      if (entry.time === null || entry.ordinal === null) continue;
      const key = `${entry.streamId}\u0000${entry.epoch}`;
      const earlier = lastInRun.get(key);
      if (earlier !== undefined && earlier.ordinal >= entry.ordinal) {
        no('sheet.repeated_time_order', `${here}.tiles: samples.${earlier.sampleId} and samples.${entry.sampleId} share a time but are not in presentation order`);
      } else {
        lastInRun.set(key, entry);
      }
    }

    // Section 9: coverage for the sheet's own span, one record for each displayed
    // stream and none for any other, each agreeing with the tiles.
    const shownByStream = new Map(); // displayed stream -> its samples in tile order
    for (const entry of shown) {
      if (!shownByStream.has(entry.streamId)) shownByStream.set(entry.streamId, []);
      shownByStream.get(entry.streamId).push(entry.sampleId);
    }
    const records = selection.get('coverage').map((coverageId) => ({ coverageId, record: coverage.get(coverageId) }));
    const recordsPerStream = new Map();
    for (const { record } of records) recordsPerStream.set(record.get('stream'), (recordsPerStream.get(record.get('stream')) ?? 0) + 1);
    for (const streamId of shownByStream.keys()) {
      const count = recordsPerStream.get(streamId) ?? 0;
      if (count !== 1) no('sheet.coverage_per_stream', `${here}: displayed stream "${streamId}" has ${count} coverage records in selection.coverage; exactly one is required`);
    }
    for (const { coverageId, record } of records) {
      // selected_samples "MUST equal that sheet's samples for the stream, in the order of the sheet's tiles".
      if (record.get('span') !== sheet.get('span')) {
        no('sheet.coverage_span', `${here}: coverage.${coverageId} is for span "${record.get('span')}", not the sheet's span "${sheet.get('span')}"`);
      }
      if (!shownByStream.has(record.get('stream'))) {
        no('sheet.coverage_undisplayed_stream', `${here}: coverage.${coverageId} is for stream "${record.get('stream')}", which the sheet does not display`);
      }
      const expected = shownByStream.get(record.get('stream')) ?? [];
      const selected = record.get('selected_samples');
      if (expected.length !== selected.length || expected.some((sampleId, k) => sampleId !== selected[k])) {
        no('sheet.coverage_selected', `${here}: coverage.${coverageId}.selected_samples is not the sheet's samples for stream "${record.get('stream')}", in tile order`);
      }
    }

    issuesInside(here, sheet.get('issues'), bounds, 'sheet.issue_interval');
  }

  return { result: errors.length === 0 ? 'pass' : 'fail', errors };
}
