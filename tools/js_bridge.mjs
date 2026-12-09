// Evaluate the pack's own skin_table.js and dump its exported constants/behaviour as JSON.
import { pathToFileURL } from 'node:url';
import { copyFileSync, mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const src = process.argv[2];
const work = join(mkdtempSync(join(tmpdir(), 'gg-')), 'skin_table.mjs');
copyFileSync(src, work);

const m = await import(pathToFileURL(work).href);
const out = { constants: {}, camoIndex: [], camoInfo: [] };
for (const [k, v] of Object.entries(m)) {
  if (typeof v === 'function' || v instanceof Set || v instanceof Map) continue;
  out.constants[k] = v;
}
// every (skin, axis) the encoder can produce, for cross-checking against the block files
const SKINS = [];
for (const [typeId, skin] of Object.entries(m.SKIN_BY_TYPE)) SKINS.push([typeId, skin]);
for (const [typeId, skin] of SKINS) {
  for (let axis = 0; axis <= 13; axis++) {
    let camo;
    try { camo = m.camoIndexOf(skin, axis); } catch (e) { camo = 'ERR:' + e.message; }
    out.camoIndex.push([typeId, skin, axis, camo]);
  }
}
for (let c = 0; c <= 1400; c++) {
  let info;
  try { info = m.camoInfo(c); } catch (e) { info = 'ERR:' + e.message; }
  out.camoInfo.push([c, info]);
}
console.log(JSON.stringify(out));
