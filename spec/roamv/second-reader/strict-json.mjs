// JSON level: strict decoding of manifest bytes, FORMAT.md section 3.
//
// "Manifest bytes MUST be UTF-8 JSON without a byte-order mark. Duplicate object
// keys, non-finite numbers, and invalid Unicode strings MUST be rejected. A number
// that the JSON grammar allows is finite whatever its size or precision; what this
// rule refuses is NaN, Infinity and -Infinity, which are not JSON. An invalid
// Unicode string is one that is not well-formed UTF-8, or that holds an unpaired
// surrogate, written directly or as an escape."
//
// Decoded values keep everything exact:
//   object            -> Map (insertion order; no prototype keys to collide with)
//   array             -> Array
//   string            -> string (always well-formed Unicode)
//   number            -> JsonNumber (exact decimal; never a JavaScript Number)
//   true, false, null -> themselves

export const JSON_LIMITS = Object.freeze({
  maxBytes: 64 * 1024 * 1024, // FORMAT.md section 12: "manifest bytes"
  maxDepth: 1000, // "JSON nesting": containers inside containers
  maxNumberLength: 1000, // characters in one number literal
});

/** The bytes are not acceptable JSON for a manifest. */
export class JsonFail extends Error {
  constructor(code, message, offset) {
    super(offset === undefined ? message : `${message} (byte offset ${offset})`);
    this.name = 'JsonFail';
    this.code = code;
    this.offset = offset;
  }
}

/** The bytes may be acceptable, but are beyond what this reader takes on. */
export class JsonUnsupported extends Error {
  constructor(code, message) {
    super(message);
    this.name = 'JsonUnsupported';
    this.code = code;
  }
}

const MAX_EXPANDED_EXPONENT = 10000n;

/**
 * A JSON number held exactly as sign, coefficient and power of ten, whatever its
 * size or precision; `raw` is the literal as written. The coefficient has no
 * trailing decimal zeros, so equal values have equal fields.
 */
export class JsonNumber {
  constructor(raw) {
    const m = /^(-?)([0-9]+)(?:\.([0-9]+))?(?:[eE]([+-]?)([0-9]+))?$/.exec(raw);
    if (m === null) throw new TypeError(`not a JSON number: ${raw}`);
    const fraction = m[3] ?? '';
    const digits = (m[2] + fraction).replace(/^0+/, '');
    this.raw = raw;
    if (digits === '') {
      this.negative = false;
      this.coefficient = 0n;
      this.exponent = 0n;
      return;
    }
    const significant = digits.replace(/0+$/, '');
    let exponent = BigInt(m[5] ?? '0');
    if (m[4] === '-') exponent = -exponent;
    this.negative = m[1] === '-';
    this.coefficient = BigInt(significant);
    this.exponent = exponent - BigInt(fraction.length) + BigInt(digits.length - significant.length);
  }

  /** JSON Schema 2020-12: an integer is any number with a zero fractional part. */
  get isInteger() {
    return this.coefficient === 0n || this.exponent >= 0n;
  }

  /**
   * The integer written out. Meant for values the schema has already bounded;
   * a literal such as 1e999999999 is refused here instead of being expanded.
   */
  toBigInt() {
    if (!this.isInteger) throw new RangeError(`${this.raw} is not an integer`);
    if (this.exponent > MAX_EXPANDED_EXPONENT) throw new RangeError('the number is too large to write out');
    const magnitude = this.coefficient * 10n ** this.exponent;
    return this.negative ? -magnitude : magnitude;
  }

  /**
   * -1, 0 or 1 as this number is below, equal to or above the integer `k`.
   * Exact for a number of any size: digit counts are compared before any power
   * of ten is formed, and the powers that are formed are no longer than `k` or
   * than the literal itself.
   */
  compareToInteger(k) {
    if (this.coefficient === 0n) return k > 0n ? -1 : k < 0n ? 1 : 0;
    // Opposite signs, or k is zero: the sign of this number decides.
    if (this.negative ? k >= 0n : k <= 0n) return this.negative ? -1 : 1;
    // Same sign and both nonzero: compare magnitudes.
    const bound = k < 0n ? -k : k;
    const digits = BigInt(this.coefficient.toString().length) + this.exponent; // integer digits; <= 0 below 1
    const boundDigits = BigInt(bound.toString().length);
    let order;
    if (digits !== boundDigits) {
      order = digits > boundDigits ? 1 : -1;
    } else if (this.exponent >= 0n) {
      const magnitude = this.coefficient * 10n ** this.exponent; // exponent < boundDigits
      order = magnitude < bound ? -1 : magnitude > bound ? 1 : 0;
    } else {
      const scaled = bound * 10n ** -this.exponent; // -exponent < digits of the coefficient
      order = this.coefficient < scaled ? -1 : this.coefficient > scaled ? 1 : 0;
    }
    return this.negative ? -order : order;
  }

  equals(other) {
    return (
      other instanceof JsonNumber &&
      this.negative === other.negative &&
      this.coefficient === other.coefficient &&
      this.exponent === other.exponent
    );
  }
}

/** Offset of the first byte that is not part of well-formed UTF-8, or -1. */
export function firstInvalidUtf8(b) {
  const n = b.length;
  let i = 0;
  while (i < n) {
    const c = b[i];
    if (c < 0x80) {
      i += 1;
    } else if (c >= 0xc2 && c <= 0xdf) {
      if (i + 1 >= n || (b[i + 1] & 0xc0) !== 0x80) return i;
      i += 2;
    } else if (c >= 0xe0 && c <= 0xef) {
      if (i + 2 >= n) return i;
      const c1 = b[i + 1];
      if ((c1 & 0xc0) !== 0x80 || (b[i + 2] & 0xc0) !== 0x80) return i;
      if (c === 0xe0 && c1 < 0xa0) return i; // overlong
      if (c === 0xed && c1 > 0x9f) return i; // U+D800..U+DFFF
      i += 3;
    } else if (c >= 0xf0 && c <= 0xf4) {
      if (i + 3 >= n) return i;
      const c1 = b[i + 1];
      if ((c1 & 0xc0) !== 0x80 || (b[i + 2] & 0xc0) !== 0x80 || (b[i + 3] & 0xc0) !== 0x80) return i;
      if (c === 0xf0 && c1 < 0x90) return i; // overlong
      if (c === 0xf4 && c1 > 0x8f) return i; // above U+10FFFF
      i += 4;
    } else {
      return i; // a continuation byte, 0xC0, 0xC1, or 0xF5 and above
    }
  }
  return -1;
}

const utf8 = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true });

const hexValue = (c) => {
  if (c >= 0x30 && c <= 0x39) return c - 0x30;
  if (c >= 0x41 && c <= 0x46) return c - 0x41 + 10;
  if (c >= 0x61 && c <= 0x66) return c - 0x61 + 10;
  return -1;
};

const SIMPLE_ESCAPES = new Map([
  [0x22, '"'],
  [0x5c, '\\'],
  [0x2f, '/'],
  [0x62, '\b'],
  [0x66, '\f'],
  [0x6e, '\n'],
  [0x72, '\r'],
  [0x74, '\t'],
]);

/**
 * Decode one JSON text from bytes.
 * Throws JsonFail for anything FORMAT.md section 3 rejects and JsonUnsupported
 * for input over this reader's limits.
 */
export function parseStrictJson(bytes) {
  const n = bytes.length;
  if (n > JSON_LIMITS.maxBytes) {
    throw new JsonUnsupported('size', `the manifest is ${n} bytes; this reader stops at ${JSON_LIMITS.maxBytes}`);
  }
  if (n >= 3 && bytes[0] === 0xef && bytes[1] === 0xbb && bytes[2] === 0xbf) {
    throw new JsonFail('bom', 'the manifest starts with a byte-order mark', 0);
  }
  const bad = firstInvalidUtf8(bytes);
  if (bad >= 0) throw new JsonFail('utf8', 'the manifest is not well-formed UTF-8', bad);

  let i = 0;

  const fail = (code, message, at = i) => {
    throw new JsonFail(code, message, at);
  };

  const skipWhitespace = () => {
    while (i < n) {
      const c = bytes[i];
      if (c !== 0x20 && c !== 0x0a && c !== 0x0d && c !== 0x09) break;
      i += 1;
    }
  };

  const startsWith = (word) => {
    if (i + word.length > n) return false;
    for (let k = 0; k < word.length; k += 1) {
      if (bytes[i + k] !== word.charCodeAt(k)) return false;
    }
    return true;
  };

  const enter = (depth) => {
    if (depth >= JSON_LIMITS.maxDepth) {
      throw new JsonUnsupported('depth', `nesting is deeper than ${JSON_LIMITS.maxDepth} levels, this reader's limit`);
    }
  };

  function parseString() {
    const open = i;
    i += 1;
    let out = '';
    let segment = i;
    let high = -1; // an escaped high surrogate that still needs its low half
    for (;;) {
      if (i >= n) fail('syntax', 'unterminated string', open);
      const c = bytes[i];
      if (c === 0x22) {
        if (high >= 0) fail('surrogate', 'an escaped high surrogate has no low surrogate after it');
        out += utf8.decode(bytes.subarray(segment, i));
        i += 1;
        return out;
      }
      if (c < 0x20) fail('syntax', 'a control character inside a string must be escaped');
      if (c !== 0x5c) {
        if (high >= 0) fail('surrogate', 'an escaped high surrogate has no low surrogate after it');
        i += 1;
        continue;
      }
      out += utf8.decode(bytes.subarray(segment, i));
      const escapeAt = i;
      if (i + 1 >= n) fail('syntax', 'unterminated string', open);
      const e = bytes[i + 1];
      if (e === 0x75) {
        if (i + 6 > n) fail('syntax', 'incomplete \\u escape', escapeAt);
        let unit = 0;
        for (let k = 2; k < 6; k += 1) {
          const h = hexValue(bytes[i + k]);
          if (h < 0) fail('syntax', 'a \\u escape needs four hexadecimal digits', escapeAt);
          unit = unit * 16 + h;
        }
        i += 6;
        if (unit >= 0xd800 && unit <= 0xdbff) {
          if (high >= 0) fail('surrogate', 'an escaped high surrogate has no low surrogate after it', escapeAt);
          high = unit;
        } else if (unit >= 0xdc00 && unit <= 0xdfff) {
          if (high < 0) fail('surrogate', 'an escaped low surrogate has no high surrogate before it', escapeAt);
          out += String.fromCodePoint(0x10000 + ((high - 0xd800) << 10) + (unit - 0xdc00));
          high = -1;
        } else {
          if (high >= 0) fail('surrogate', 'an escaped high surrogate has no low surrogate after it', escapeAt);
          out += String.fromCharCode(unit);
        }
      } else {
        const simple = SIMPLE_ESCAPES.get(e);
        if (simple === undefined) fail('syntax', 'unknown escape in a string', escapeAt);
        if (high >= 0) fail('surrogate', 'an escaped high surrogate has no low surrogate after it', escapeAt);
        out += simple;
        i += 2;
      }
      segment = i;
    }
  }

  function parseNumber() {
    const start = i;
    const digit = () => i < n && bytes[i] >= 0x30 && bytes[i] <= 0x39;
    if (bytes[i] === 0x2d) {
      i += 1;
      if (startsWith('Infinity') || startsWith('NaN')) fail('non_finite', 'NaN and Infinity are not JSON numbers', start);
    }
    if (!digit()) fail('syntax', 'a number needs a digit here');
    if (bytes[i] === 0x30) {
      i += 1; // a leading zero stands alone; a digit after it is caught by the caller
    } else {
      while (digit()) i += 1;
    }
    if (i < n && bytes[i] === 0x2e) {
      i += 1;
      if (!digit()) fail('syntax', 'a number needs a digit after its decimal point');
      while (digit()) i += 1;
    }
    if (i < n && (bytes[i] === 0x65 || bytes[i] === 0x45)) {
      i += 1;
      if (i < n && (bytes[i] === 0x2b || bytes[i] === 0x2d)) i += 1;
      if (!digit()) fail('syntax', 'a number needs a digit in its exponent');
      while (digit()) i += 1;
    }
    if (i - start > JSON_LIMITS.maxNumberLength) {
      throw new JsonUnsupported(
        'number_length',
        `a number literal at byte offset ${start} has ${i - start} characters; this reader stops at ${JSON_LIMITS.maxNumberLength}`,
      );
    }
    // Any number the grammar allows is finite, whatever a binary64 could hold of it.
    let raw = '';
    for (let k = start; k < i; k += 1) raw += String.fromCharCode(bytes[k]);
    return new JsonNumber(raw);
  }

  function parseArray(depth) {
    enter(depth);
    i += 1;
    const out = [];
    skipWhitespace();
    if (i < n && bytes[i] === 0x5d) {
      i += 1;
      return out;
    }
    for (;;) {
      skipWhitespace();
      out.push(parseValue(depth + 1));
      skipWhitespace();
      if (i < n && bytes[i] === 0x2c) {
        i += 1;
      } else if (i < n && bytes[i] === 0x5d) {
        i += 1;
        return out;
      } else {
        fail('syntax', i >= n ? 'unterminated array' : 'expected "," or "]" in an array');
      }
    }
  }

  function parseObject(depth) {
    enter(depth);
    i += 1;
    const out = new Map();
    skipWhitespace();
    if (i < n && bytes[i] === 0x7d) {
      i += 1;
      return out;
    }
    for (;;) {
      skipWhitespace();
      if (i >= n) fail('syntax', 'unterminated object');
      if (bytes[i] !== 0x22) fail('syntax', 'an object key must be a string');
      const keyAt = i;
      const key = parseString();
      if (out.has(key)) fail('duplicate_key', `duplicate object key ${JSON.stringify(key)}`, keyAt);
      skipWhitespace();
      if (i >= n || bytes[i] !== 0x3a) fail('syntax', 'expected ":" after an object key');
      i += 1;
      skipWhitespace();
      out.set(key, parseValue(depth + 1));
      skipWhitespace();
      if (i < n && bytes[i] === 0x2c) {
        i += 1;
      } else if (i < n && bytes[i] === 0x7d) {
        i += 1;
        return out;
      } else {
        fail('syntax', i >= n ? 'unterminated object' : 'expected "," or "}" in an object');
      }
    }
  }

  function parseValue(depth) {
    if (i >= n) fail('syntax', 'the data ends where a value should start');
    const c = bytes[i];
    if (c === 0x7b) return parseObject(depth);
    if (c === 0x5b) return parseArray(depth);
    if (c === 0x22) return parseString();
    if (c === 0x2d || (c >= 0x30 && c <= 0x39)) return parseNumber();
    if (startsWith('true')) {
      i += 4;
      return true;
    }
    if (startsWith('false')) {
      i += 5;
      return false;
    }
    if (startsWith('null')) {
      i += 4;
      return null;
    }
    if (startsWith('NaN') || startsWith('Infinity')) fail('non_finite', 'NaN and Infinity are not JSON numbers');
    return fail('syntax', 'this byte cannot start a JSON value');
  }

  skipWhitespace();
  const value = parseValue(0);
  skipWhitespace();
  if (i < n) fail('syntax', 'there is data after the end of the JSON value');
  return value;
}
