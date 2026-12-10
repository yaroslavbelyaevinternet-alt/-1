// Orientation verifier for Gloamguise masks.
//
// Rather than re-implementing the pack's state->axis logic (which would just
// re-assert its own bugs), this imports the pack's real main.js with a stubbed
// @minecraft/server and calls describeBlock() for every permutation of every
// masked block. For each permutation we then ask: "which world face does the
// pack paint with the vanilla front texture?"
//
// The reference is blocks.json: for a block whose art depends on a direction it
// gives a different texture for at least one horizontal face. blocks.json
// describes the block in its *default* state, which for
// minecraft:cardinal_direction is "south" (first value in the state list) and
// for the legacy numeric directions is whatever value 0 means. We learn that
// default face empirically from the data itself, so no hardcoded convention.
import { readFileSync } from 'node:fs';

const HAR = '/tmp/harness';

const mod = await import(HAR + '/pkg/main.js');

const db = JSON.parse(readFileSync('/home/user/-1/tools/data/blockdb.json', 'utf8'));

// state names, in the order the pack probes them (mirrors describeBlock)
const HORIZ = ['north', 'east', 'south', 'west'];
const OPPOSITE = { north: 'south', south: 'north', east: 'west', west: 'east' };

function perm(states) {
  const p = new mod.BlockPermutation(states);
  return { typeId: states.__type, permutation: p };
}

function makeBlock(typeId, states) {
  const s = { ...states };
  return {
    typeId,
    permutation: new mod.BlockPermutation(s),
    offset: () => undefined,
    isAir: false,
    isLiquid: false,
  };
}

/** Import main.js's own exports. */
export { mod };

const results = [];

function frontFaceOf(art) {
  // Which single horizontal face carries a texture distinct from the side?
  // A "front" face is one whose texture differs from the '*' side texture AND
  // from the other horizontal faces.
  const star = art['*'] && art['*'].texture;
  const horiz = HORIZ.map((f) => art[f] && art[f].texture);
  const distinct = new Set(horiz.filter(Boolean));
  if (distinct.size === 0) return null;
  if (distinct.size === 1 && star && [...distinct][0] === star) return null;
  if (distinct.size !== 1) return { multi: HORIZ.map((f, i) => [f, horiz[i]]) };
  const tex = [...distinct][0];
  if (star && tex === star) return null;
  return HORIZ.filter((f) => art[f] && art[f].texture === tex);
}

const report = [];

for (const [typeId, entry] of Object.entries(db)) {
  const faces = entry.faces;
  if (!faces || typeof faces !== 'object') continue;
  const horiz = HORIZ.map((f) => faces[f]);
  const distinct = new Set(horiz.filter(Boolean));
  const isOriented = distinct.size > 1;
  if (!isOriented) continue;

  // The face blocks.json considers "front" is the one whose texture differs
  // from the majority side texture.
  const counts = {};
  for (const t of horiz) if (t) counts[t] = (counts[t] || 0) + 1;
  const sideTex = Object.entries(counts).sort((a, b) => b[1] - a[1])[0][0];
  const frontFaces = HORIZ.filter((f) => faces[f] && faces[f] !== sideTex);
  if (!frontFaces.length) continue;

  report.push({ typeId, sideTex, frontFaces, faces, props: entry.properties });
}

// Print a compact census of how art depends on direction.
const byFront = {};
for (const r of report) {
  const key = r.frontFaces.join('/');
  byFront[key] = (byFront[key] || 0) + 1;
}
console.log('oriented blocks (horizontal face set differs):', report.length);
console.log('front-face signature census:', byFront);

// Cross-check the state lists the pack probes against the authoritative lists.
const FE = mod;
console.log('\n=== state value cross-check (pack JS vs vanilladata) ===');
