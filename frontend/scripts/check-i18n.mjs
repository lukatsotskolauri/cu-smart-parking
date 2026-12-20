// Fails if the ka and en locale files do not have exactly the same keys.
import { readFileSync } from 'node:fs';

const load = (lng) =>
  JSON.parse(readFileSync(new URL(`../src/i18n/locales/${lng}.json`, import.meta.url), 'utf8'));
const flatten = (obj, prefix = '') =>
  Object.entries(obj).flatMap(([k, v]) =>
    v && typeof v === 'object' ? flatten(v, `${prefix}${k}.`) : [`${prefix}${k}`],
  );

const ka = new Set(flatten(load('ka')));
const en = new Set(flatten(load('en')));
const missingKa = [...en].filter((k) => !ka.has(k));
const missingEn = [...ka].filter((k) => !en.has(k));
if (missingKa.length || missingEn.length) {
  if (missingKa.length) console.error('Missing in ka:', missingKa.join(', '));
  if (missingEn.length) console.error('Missing in en:', missingEn.join(', '));
  process.exit(1);
}
console.log(`i18n OK — ${ka.size} keys in ka and en`);
