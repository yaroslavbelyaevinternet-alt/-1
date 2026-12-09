"""Add the faces a disguise never painted at all.

A mask is built from a block's side texture plus its two ends; a block whose art
is *not* uniform on the four sides -- a carved pumpkin's face, a dispenser's
nozzle, an observer's arrow, a command block's front -- needs that side painted
explicitly. Where the pack copied only the side texture, the distinguishing face
is missing outright, and no amount of turning can bring it back: the audit sees a
mask whose six textures are not a rotation of vanilla's six, because vanilla has a
texture the mask does not contain at all.

This tool is deliberately narrow. For each block it:

  * collects the textures vanilla puts on the block's own faces;
  * skips the block when the mask already contains every one of them (those are
    turned layouts, which fix_face_layouts.py handles);
  * otherwise adds one material slot per missing face, carrying vanilla's texture
    for that face, keeping every existing slot untouched.

So a pumpkin gains the face, a dispenser gains its nozzle, and nothing else moves.
Rows for the missing art are named in the report, which makes the repair
reviewable block by block.

    python tools/fix_missing_faces.py --check
    python tools/fix_missing_faces.py
"""
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G
import masklib as M
import permresolve as PR
from verify_faces import FACES

HERE = os.path.dirname(os.path.abspath(__file__))
DB = json.load(open(os.path.join(HERE, 'data', 'blockdb.json')))
BLOCK = os.path.join(G.BP, 'blocks', 'super_block.json')

# Vanilla texture names that the pack renders through a differently-named atlas
# entry with different pixels. blocks.json names the vanilla entry, so without this
# map the audit sees a missing face and this tool would paint the wrong art.
VANILLA_ALIAS = {
    'piston_top': 'piston_top_normal',      # the pack's atlas key for a normal piston
    'pumpkin_face': 'gg_pumpkin_face_off',  # the pack's atlas key for an unlit face
}

# Vanilla faces whose art the pack replaces with its own (a chiselled bookshelf's
# carved front). blocks.json names the vanilla entry, but the pictures are not the
# same, so those faces are not "missing" -- the pack draws them deliberately.
PACK_OWN_FACES = {('minecraft:chiseled_bookshelf', 'north'),
                  ('minecraft:chiseled_bookshelf', 'south')}


def main(argv):
    check = '--check' in argv
    faces_report = json.load(open(os.path.join(HERE, '..', 'release', 'block_faces.json')))
    faulty = {t for t, r in faces_report.items() if r.get('verdict') == 'fault'}
    skin_of = G.js_eval()['constants']['SKIN_BY_TYPE']
    by_skin = collections.defaultdict(list)
    for t in faulty:
        if t in skin_of:
            by_skin[skin_of[t]].append(t)

    raw = G.load_jsonc(BLOCK)
    blk = raw['minecraft:block']
    added = collections.Counter()

    # The repair is per skin, not per permutation: the axis permutations replace
    # the whole material_instances map, so a face added only to the base
    # permutation is discarded the moment the block turns.
    perms = collections.defaultdict(list)
    for p in blk['permutations']:
        mi = p['components'].get('minecraft:material_instances')
        if not isinstance(mi, dict):
            continue
        cond = p.get('condition', '')
        m = [re.search(rf"gg:s{i}'\)==(\d+)", cond) for i in range(3)]
        if not all(m):
            continue
        skin = int(m[0].group(1)) + 16 * int(m[1].group(1)) + 256 * int(m[2].group(1))
        if skin in by_skin and not any(k.startswith('g_') for k in mi):
            perms[skin].append(p)

    added = collections.Counter()
    for skin, group in perms.items():
        present = {v.get('texture') for p in group
                   for v in p['components']['minecraft:material_instances'].values()
                   if isinstance(v, dict)}
        want_slots = {}
        for t in by_skin[skin]:
            van = DB[t]['vanilla']['faces']
            for f in FACES:
                if (t, f) in PACK_OWN_FACES:
                    continue
                tex = van.get(f)
                if not tex or tex.startswith('_'):
                    continue
                tex = VANILLA_ALIAS.get(tex, tex)
                if tex in present:
                    continue
                if tex in want_slots.values():
                    continue
                want_slots[f] = tex
        if not want_slots:
            continue
        for t in by_skin[skin]:
            for f, tex in want_slots.items():
                added[f'{t.replace("minecraft:", "")}:{f} = {tex}'] += 1
        for p in group:
            mi = p['components']['minecraft:material_instances']
            for f, tex in want_slots.items():
                if f in mi:
                    continue
                star = mi.get('*') if isinstance(mi.get('*'), dict) else {}
                slot = dict(star)
                slot['texture'] = tex
                mi[f] = slot
            p['components']['minecraft:material_instances'] = mi

    print(f'blocks in scope: {len(faulty)}   faces added: {sum(added.values())}')
    for k, v in sorted(added.items()):
        print(f'  {k.replace("super_block.json:","")} -> {v} permutation(s)')
    if check:
        print('(check only, nothing written)')
        return 0
    if added:
        with open(BLOCK, 'w', encoding='utf-8') as f:
            json.dump(raw, f, indent=2, ensure_ascii=False)
            f.write('\n')
        print('wrote', BLOCK)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
