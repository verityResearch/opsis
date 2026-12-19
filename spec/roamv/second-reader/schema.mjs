// Schema level: a validator for the JSON Schema 2020-12 keywords that
// ../manifest.schema.json uses, and no others. A keyword outside that set makes
// loadSchema() throw, so that growth of the schema is noticed here.
//
// Schema and instance are both values from strict-json.mjs (Map, Array, string,
// JsonNumber, boolean, null).

import { JsonNumber, parseStrictJson } from './strict-json.mjs';

const DIALECT = 'https://json-schema.org/draft/2020-12/schema';
const TYPE_NAMES = new Set(['null', 'boolean', 'object', 'array', 'number', 'integer', 'string']);

export class SchemaNotImplemented extends Error {
  constructor(message) {
    super(message);
    this.name = 'SchemaNotImplemented';
  }
}

export function typeOf(value) {
  if (value === null) return 'null';
  if (typeof value === 'boolean') return 'boolean';
  if (typeof value === 'string') return 'string';
  if (value instanceof JsonNumber) return 'number';
  if (Array.isArray(value)) return 'array';
  if (value instanceof Map) return 'object';
  throw new TypeError('not a decoded JSON value');
}

/** JSON Schema equality: numbers by value, objects without regard to key order. */
export function deepEqual(a, b) {
  const t = typeOf(a);
  if (t !== typeOf(b)) return false;
  if (t === 'number') return a.equals(b);
  if (t === 'array') return a.length === b.length && a.every((item, k) => deepEqual(item, b[k]));
  if (t === 'object') {
    if (a.size !== b.size) return false;
    for (const [key, value] of a) {
      if (!b.has(key) || !deepEqual(value, b.get(key))) return false;
    }
    return true;
  }
  return a === b;
}

/** A string that is the same for two values exactly when deepEqual holds. */
function equalityKey(value) {
  switch (typeOf(value)) {
    case 'null':
      return 'n';
    case 'boolean':
      return value ? 't' : 'f';
    case 'string':
      return `s${JSON.stringify(value)}`;
    case 'number':
      return `#${value.negative ? '-' : ''}${value.coefficient}e${value.exponent}`;
    case 'array':
      return `[${value.map(equalityKey).join(',')}]`;
    default:
      return `{${[...value.keys()]
        .sort()
        .map((key) => `${JSON.stringify(key)}:${equalityKey(value.get(key))}`)
        .join(',')}}`;
  }
}

const codePointLength = (s) => {
  let count = 0;
  for (let k = 0; k < s.length; k += 1) {
    const unit = s.charCodeAt(k);
    if (unit >= 0xd800 && unit <= 0xdbff) k += 1; // strings here are well formed
    count += 1;
  }
  return count;
};

const pointerToken = (key) => String(key).replace(/~/g, '~0').replace(/\//g, '~1');

/** A short rendering of a value for a message. */
const describe = (value) => {
  const t = typeOf(value);
  if (t === 'number') return value.raw;
  if (t === 'string') return JSON.stringify(value);
  if (t === 'array' || t === 'object') return `the given ${t}`;
  return String(value);
};

class Schema {
  constructor(root) {
    this.root = root;
    this.patterns = new Map();
    this.inspect(root, '#', true);
  }

  resolve(ref, where) {
    if (typeof ref !== 'string' || !(ref === '#' || ref.startsWith('#/')) || ref.includes('%')) {
      throw new SchemaNotImplemented(`${where}: only plain "#/..." references are implemented, found ${JSON.stringify(ref)}`);
    }
    let node = this.root;
    if (ref === '#') return node;
    for (const token of ref.slice(2).split('/')) {
      const key = token.replace(/~1/g, '/').replace(/~0/g, '~');
      if (node instanceof Map && node.has(key)) node = node.get(key);
      else if (Array.isArray(node) && /^(?:0|[1-9][0-9]*)$/.test(key) && Number(key) < node.length) node = node[Number(key)];
      else throw new SchemaNotImplemented(`${where}: reference ${ref} does not lead anywhere`);
    }
    return node;
  }

  /** Walk every subschema once, so an unimplemented keyword is found even on a branch no manifest reaches. */
  inspect(node, where, isRoot = false) {
    if (typeof node === 'boolean') return;
    if (!(node instanceof Map)) throw new SchemaNotImplemented(`${where}: a schema must be an object or a boolean`);
    const want = (ok, what) => {
      if (!ok) throw new SchemaNotImplemented(`${where}: ${what}`);
    };
    const count = (arg) => arg instanceof JsonNumber && arg.isInteger && arg.compareToInteger(0n) >= 0;
    for (const [keyword, arg] of node) {
      const here = `${where}/${pointerToken(keyword)}`;
      switch (keyword) {
        case '$schema':
          want(isRoot && arg === DIALECT, `"$schema" must be ${DIALECT} at the root`);
          break;
        case 'title':
        case 'description':
          want(typeof arg === 'string', `"${keyword}" must be a string`);
          break;
        case '$defs':
        case 'properties':
          want(arg instanceof Map, `"${keyword}" must be an object`);
          for (const [name, sub] of arg) this.inspect(sub, `${here}/${pointerToken(name)}`);
          break;
        case 'additionalProperties':
        case 'propertyNames':
        case 'items':
        case 'if':
        case 'then':
          this.inspect(arg, here);
          break;
        case 'allOf':
        case 'anyOf':
        case 'oneOf':
        case 'prefixItems':
          want(Array.isArray(arg) && arg.length > 0, `"${keyword}" must be a nonempty array`);
          arg.forEach((sub, k) => this.inspect(sub, `${here}/${k}`));
          break;
        case '$ref':
          this.resolve(arg, here);
          break;
        case 'type':
          want(
            (typeof arg === 'string' && TYPE_NAMES.has(arg)) ||
              (Array.isArray(arg) && arg.length > 0 && arg.every((name) => typeof name === 'string' && TYPE_NAMES.has(name))),
            '"type" must be a type name or an array of type names',
          );
          break;
        case 'const':
          break;
        case 'enum':
          want(Array.isArray(arg), '"enum" must be an array');
          break;
        case 'required':
          want(Array.isArray(arg) && arg.every((name) => typeof name === 'string'), '"required" must be an array of strings');
          break;
        case 'minLength':
        case 'maxLength':
        case 'minItems':
        case 'maxItems':
        case 'minProperties':
          want(count(arg), `"${keyword}" must be a nonnegative integer`);
          break;
        case 'minimum':
        case 'maximum':
          want(arg instanceof JsonNumber && arg.isInteger, `"${keyword}" is implemented for integer bounds only`);
          break;
        case 'pattern':
          want(typeof arg === 'string', '"pattern" must be a string');
          // ECMA-262, as JSON Schema says, compiled in Unicode mode.
          if (!this.patterns.has(arg)) this.patterns.set(arg, new RegExp(arg, 'u'));
          break;
        case 'uniqueItems':
          want(typeof arg === 'boolean', '"uniqueItems" must be a boolean');
          break;
        default:
          throw new SchemaNotImplemented(`${here}: this reader does not implement the schema keyword "${keyword}"`);
      }
    }
  }

  /** Every way `instance` breaks the schema; an empty array means it is valid. */
  validate(instance) {
    const errors = [];
    this.apply(this.root, instance, '', '#', errors);
    return errors;
  }

  /**
   * Returns whether `instance` satisfies `node`. With `errors` null it only
   * answers; otherwise every failed keyword is appended.
   */
  apply(node, instance, at, where, errors) {
    if (node === true) return true;
    if (node === false) {
      if (errors) errors.push({ path: at, keyword: 'false', message: 'nothing is allowed here' });
      return false;
    }
    let valid = true;
    const kind = typeOf(instance);
    const no = (keyword, message) => {
      valid = false;
      if (errors) errors.push({ path: at, keyword, message });
    };
    const child = (sub, value, childAt, childWhere) => {
      if (!this.apply(sub, value, childAt, childWhere, errors)) valid = false;
    };

    for (const [keyword, arg] of node) {
      if (!valid && errors === null) return false;
      const here = `${where}/${pointerToken(keyword)}`;
      switch (keyword) {
        case '$schema':
        case 'title':
        case 'description':
        case '$defs':
        case 'then': // applied with "if"
          break;

        case '$ref':
          child(this.resolve(arg, here), instance, at, arg);
          break;

        case 'type': {
          const names = typeof arg === 'string' ? [arg] : arg;
          const matches = names.some((name) => name === kind || (name === 'integer' && kind === 'number' && instance.isInteger));
          if (!matches) no('type', `expected ${names.join(' or ')}, found ${kind === 'number' ? `the number ${instance.raw}` : kind}`);
          break;
        }

        case 'const':
          if (!deepEqual(instance, arg)) no('const', `must be exactly ${describe(arg)}`);
          break;

        case 'enum':
          if (!arg.some((option) => deepEqual(instance, option))) no('enum', 'is not one of the permitted values');
          break;

        case 'minLength':
          if (kind === 'string' && BigInt(codePointLength(instance)) < arg.toBigInt()) no('minLength', `is shorter than ${arg.raw} characters`);
          break;

        case 'maxLength':
          if (kind === 'string' && BigInt(codePointLength(instance)) > arg.toBigInt()) no('maxLength', `is longer than ${arg.raw} characters`);
          break;

        case 'pattern':
          if (kind === 'string' && !this.patterns.get(arg).test(instance)) no('pattern', `does not match ${arg}`);
          break;

        case 'minimum':
          if (kind === 'number' && instance.compareToInteger(arg.toBigInt()) < 0) no('minimum', `is below ${arg.raw}`);
          break;

        case 'maximum':
          if (kind === 'number' && instance.compareToInteger(arg.toBigInt()) > 0) no('maximum', `is above ${arg.raw}`);
          break;

        case 'minItems':
          if (kind === 'array' && BigInt(instance.length) < arg.toBigInt()) no('minItems', `has fewer than ${arg.raw} items`);
          break;

        case 'maxItems':
          if (kind === 'array' && BigInt(instance.length) > arg.toBigInt()) no('maxItems', `has more than ${arg.raw} items`);
          break;

        case 'uniqueItems':
          if (arg === true && kind === 'array') {
            const seen = new Set();
            for (const item of instance) {
              const key = equalityKey(item);
              if (seen.has(key)) {
                no('uniqueItems', 'has two equal items');
                break;
              }
              seen.add(key);
            }
          }
          break;

        case 'prefixItems':
          if (kind === 'array') {
            for (let k = 0; k < arg.length && k < instance.length; k += 1) child(arg[k], instance[k], `${at}/${k}`, `${here}/${k}`);
          }
          break;

        case 'items':
          if (kind === 'array') {
            const prefix = node.get('prefixItems');
            for (let k = prefix ? prefix.length : 0; k < instance.length; k += 1) child(arg, instance[k], `${at}/${k}`, here);
          }
          break;

        case 'minProperties':
          if (kind === 'object' && BigInt(instance.size) < arg.toBigInt()) no('minProperties', `has fewer than ${arg.raw} members`);
          break;

        case 'required':
          if (kind === 'object') {
            for (const name of arg) {
              if (!instance.has(name)) no('required', `lacks the required member "${name}"`);
            }
          }
          break;

        case 'properties':
          if (kind === 'object') {
            for (const [name, sub] of arg) {
              if (instance.has(name)) child(sub, instance.get(name), `${at}/${pointerToken(name)}`, `${here}/${pointerToken(name)}`);
            }
          }
          break;

        case 'additionalProperties':
          if (kind === 'object') {
            const declared = node.get('properties');
            for (const [name, value] of instance) {
              if (declared && declared.has(name)) continue;
              if (arg === false) no('additionalProperties', `has the member "${name}", which is not defined here`);
              else child(arg, value, `${at}/${pointerToken(name)}`, here);
            }
          }
          break;

        case 'propertyNames':
          if (kind === 'object') {
            for (const name of instance.keys()) child(arg, name, `${at}/${pointerToken(name)}`, here);
          }
          break;

        case 'allOf':
          arg.forEach((sub, k) => child(sub, instance, at, `${here}/${k}`));
          break;

        case 'anyOf':
          if (!arg.some((sub, k) => this.apply(sub, instance, at, `${here}/${k}`, null))) {
            no('anyOf', 'matches none of the alternatives');
          }
          break;

        case 'oneOf': {
          const matched = arg.filter((sub, k) => this.apply(sub, instance, at, `${here}/${k}`, null)).length;
          if (matched === 0 && errors) {
            // Say why each alternative was refused; the bare count is rarely enough.
            const reasons = arg.map((sub, k) => {
              const inner = [];
              this.apply(sub, instance, at, `${here}/${k}`, inner);
              const first = inner[0];
              if (first === undefined) return `${k}: refused`;
              return `${k}: ${first.path === at ? '' : `${first.path.slice(at.length)} `}${first.message}`;
            });
            no('oneOf', `matches none of the ${arg.length} alternatives (${reasons.join('; ')})`);
          } else if (matched !== 1) {
            no('oneOf', `matches ${matched} of the ${arg.length} alternatives; exactly one is required`);
          }
          break;
        }

        case 'if':
          if (this.apply(arg, instance, at, here, null) && node.has('then')) {
            child(node.get('then'), instance, at, `${where}/then`);
          }
          break;

        default:
          // inspect() has already refused anything else.
          throw new SchemaNotImplemented(`${here}: this reader does not implement the schema keyword "${keyword}"`);
      }
    }
    return valid;
  }
}

/** Decode and inspect a schema document. Throws SchemaNotImplemented on anything outside the implemented set. */
export function loadSchema(bytes) {
  return new Schema(parseStrictJson(bytes));
}
