// Batch bridge: stdin = JSON [{typeId, states}], stdout = JSON [describeBlock result].
//
// Uses the pack's REAL describeBlock(), so audits exercise shipped logic instead
// of a re-implementation. To import main.js under plain Node we:
//   1. copy main.js + skin_table.js into a scratch dir,
//   2. drop in the @minecraft/server stub from tools/harness/,
//   3. append named exports for the internals we need.
// The scratch dir is rebuilt every run, so it can never drift from src/.
import { readFileSync, writeFileSync, mkdirSync, copyFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = dirname(dirname(HERE));
const SCRIPTS = join(ROOT, 'src', 'SuperBlock_BP', 'scripts');
const WORK = join(tmpdir(), 'gg-audit-harness');

mkdirSync(join(WORK, 'node_modules', '@minecraft', 'server'), { recursive: true });
copyFileSync(join(SCRIPTS, 'main.js'), join(WORK, 'main.js'));
copyFileSync(join(SCRIPTS, 'skin_table.js'), join(WORK, 'skin_table.js'));
// main.js now imports the generated wall catalogue; the harness needs it too
copyFileSync(join(SCRIPTS, 'wall_data.js'), join(WORK, 'wall_data.js'));
copyFileSync(join(HERE, 'mc_server_stub.mjs'), join(WORK, 'node_modules', '@minecraft', 'server', 'index.mjs'));
writeFileSync(join(WORK, 'node_modules', '@minecraft', 'server', 'package.json'),
  JSON.stringify({ name: '@minecraft/server', version: '2.11.0', type: 'module', main: 'index.mjs', exports: './index.mjs' }));
writeFileSync(join(WORK, 'package.json'), JSON.stringify({ type: 'module' }));

// Re-export the internals the audit needs (appended, so main.js itself is untouched).
const EXPORTS = ['describeBlock', 'decodeCamoSkin', 'glassInfoOf'];
writeFileSync(join(WORK, 'main.js'),
  readFileSync(join(WORK, 'main.js'), 'utf8') + '\n' + EXPORTS.map((e) => `export { ${e} };`).join('\n') + '\n');

const mod = await import(join(WORK, 'main.js') + '?v=' + Date.now());
const { BlockPermutation } = await import(join(WORK, 'node_modules', '@minecraft', 'server', 'index.mjs'));

const reqs = JSON.parse(readFileSync(0, 'utf8'));
const out = reqs.map((r) => {
  const block = {
    typeId: r.typeId,
    permutation: new BlockPermutation(r.states || {}),
    offset: () => undefined,
    isAir: false,
    isLiquid: false,
  };
  try {
    return mod.describeBlock(block);
  } catch (e) {
    return { error: e.message };
  }
});
process.stdout.write(JSON.stringify(out));
