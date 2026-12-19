// The text projection of one sheet, FORMAT.md section 8 ("Text Projection").
// The manifest must already have passed the JSON, schema and semantic levels.

const fraction = (record) => `${record.get('n')}/${record.get('d')}`;

/** A JSON integer as base-10 digits, whatever spelling the manifest used (160, 160.0, 1.6e2). */
const integer = (number) => number.toBigInt().toString();

/** An array of integers as RFC 8785 writes it: no whitespace. */
const integerArray = (items) => `[${items.map(integer).join(',')}]`;

const SHORT_ESCAPES = new Map([
  ['"', '\\"'],
  ['\\', '\\\\'],
  ['\b', '\\b'],
  ['\t', '\\t'],
  ['\n', '\\n'],
  ['\f', '\\f'],
  ['\r', '\\r'],
]);

/**
 * A string as RFC 8785 writes it: only the quotation mark, the backslash and
 * U+0000 through U+001F are escaped; everything else is written as it is.
 */
export function quoted(text) {
  let out = '"';
  for (let k = 0; k < text.length; k += 1) {
    const ch = text[k];
    const short = SHORT_ESCAPES.get(ch);
    if (short !== undefined) out += short;
    else if (ch.charCodeAt(0) < 0x20) out += `\\u${ch.charCodeAt(0).toString(16).padStart(4, '0')}`;
    else out += ch;
  }
  return `${out}"`;
}

const issueLine = (prefix, issue) => {
  const interval = issue.get('interval');
  const tail = interval === undefined ? '' : ` interval [${fraction(interval.get('start'))},${fraction(interval.get('end'))})`;
  return `${prefix}${issue.get('code')} ${quoted(issue.get('detail'))}${tail}`;
};

/** The projection as a string; encode it as UTF-8 to get the file's bytes. */
export function sheetText(manifest, sheetId) {
  const sheets = manifest.get('sheets');
  const sheet = sheets === undefined ? undefined : sheets.get(sheetId);
  if (sheet === undefined) throw new RangeError(`the manifest has no sheet "${sheetId}"`);

  const samples = manifest.get('samples');
  const coverage = manifest.get('coverage');
  const span = manifest.get('spans').get(sheet.get('span'));
  const layout = sheet.get('layout');
  const tiles = sheet.get('tiles');
  const selection = sheet.get('selection');

  const lines = [
    `ROAMV ${manifest.get('version')} sheet ${sheetId}`,
    `package ${manifest.get('id')} revision ${manifest.get('revision')}`,
    `role ${sheet.get('role')} span ${sheet.get('span')} [${fraction(span.get('start'))},${fraction(span.get('end'))}) seconds`,
    `layout ${integer(layout.get('columns'))}x${integer(layout.get('rows'))}` +
      ` tile ${integer(layout.get('tile_width'))}x${integer(layout.get('tile_height'))}` +
      ` gap ${integer(layout.get('gap'))} background ${integerArray(layout.get('background'))} order row_major`,
    `selection ${selection.get('method')} status ${selection.get('status')} tiles ${tiles.length} budget ${integer(selection.get('tile_budget'))}`,
  ];

  for (const tile of tiles) {
    const sampleId = tile.get('sample');
    const sample = samples.get(sampleId);
    const uncertainty = sample.get('uncertainty');
    const crop = tile.get('source_rect');
    lines.push(
      `tile ${integer(tile.get('cell'))} sample ${sampleId} stream ${sample.get('stream')}` +
        ` time ${fraction(sample.get('time'))} basis ${sample.get('time_basis')}` +
        ` uncertainty ${uncertainty === null ? 'unknown' : fraction(uncertainty)}` +
        ` content ${integerArray(tile.get('content_rect'))} source ${crop === null ? 'null' : integerArray(crop)}`,
    );
    for (const issue of sample.get('issues') ?? []) lines.push(issueLine(`sample_issue ${sampleId} `, issue));
  }

  for (const coverageId of selection.get('coverage')) {
    const record = coverage.get(coverageId);
    lines.push(
      `coverage ${coverageId} stream ${record.get('stream')} analysis ${record.get('analysis')}` +
        ` max_selected_gap ${fraction(record.get('max_selected_gap'))}`,
    );
    for (const issue of record.get('issues')) lines.push(issueLine('issue ', issue));
  }

  for (const issue of sheet.get('issues')) lines.push(issueLine('issue ', issue));
  for (const obligation of selection.get('unmet')) lines.push(`unmet ${quoted(obligation)}`);

  return `${lines.join('\n')}\n`;
}
