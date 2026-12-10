"""Pin the face layout of a skin slot with a final, explicit permutation.

Bedrock applies permutations in file order and the last matching one wins, per
component. A disguise that ends up with the wrong face layout is therefore not
repaired by editing whichever permutation looks responsible -- something later in
the array may override it, and which one wins depends on how the horizontal axis
groups are written (a yaw-only group and a single-axis permutation can collide).

So this tool stops guessing and pins the result: for each (skin, axis) pair whose
resolved material map is wrong, it appends one permutation at the end of the array
carrying the full six-slot map for that axis. Being last, it always wins.

The layout it pins is derived, not invented:

    slot[apply_rot(f, R^-1)] = vanilla picture for world face f

with the engine's 180-degree spin of a full block's top handled by the pack's
pre-spun gg_rot_top_* twins, and the docum documented renames (piston_top ->
piston_top_normal, pumpkin_face -> gg_pumpkin_face_off) applied.

    python tools/fix_face_override.py --check [block ...]
    python tools/fix_face_override.py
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
from verify_faces import FACES, ROTS, apply_rot, ax_to_rot, world_art

HERE = os.path.dirname(os.path.abspath(__file__))
DB = json.load(open(os.path.join(HERE, 'data', 'blockdb.json')))
BLOCK = os.path.join(G.BP, 'blocks', 'super_block.json')

ALIAS = {
    'piston_top': 'piston_top_normal',
    'pumpkin_face': 'gg_pumpkin_face_off',
}
TWIN = {'minecraft:lit_pumpkin': 'minecraft:pumpkin'}
SPUN = 'gg_rot_top_'


def spun_twin(tex):
    from PIL import Image
    im = M.image(tex)
    if im is None:
        return None
    want = im.transpose(Image.ROTATE_180).tobytes()
    for key in M.atlas():
        if key.startswith(SPUN):
            c = M.image(key)
            if c is not None and c.size == im.size and c.tobytes() == want:
                return key
    return None


def inverse(r):
    for cand in ROTS:
        if all(apply_rot(apply_rot(f, r), cand) == f for f in FACES):
            return cand
    raise ValueError(r)


def world_map(name):
    src = TWIN.get(name, name)
    faces = (DB[src].get('vanilla') or {}).get('faces') or {}
    return {f: ALIAS.get(t, t) for f, t in faces.items()
            if not f.startswith('_') and t}


def slots_for(name, axis, template):
    """material_instances for one axis, derived from vanilla's world map."""
    W = world_map(name)
    ri = inverse(ax_to_rot().get(axis) or (0, 0, 0))
    out = {}
    for f in FACES:
        if f not in W:
            continue
        slot = apply_rot(f, ri)
        tex = W[f]
        if slot == 'up':
            tex = spun_twin(tex) or tex
        prev = template.get(slot) if isinstance(template.get(slot), dict) else None
        d = dict(prev) if prev else (dict(template['*']) if isinstance(template.get('*'), dict) else
                                     {'render_method': 'opaque'})
        d['texture'] = tex
        out[slot] = d
    if isinstance(template.get('*'), dict) and '*' not in out:
        out['*'] = dict(template['*'])
    return out


def main(argv):
    check = '--check' in argv
    wanted = [a for a in argv[1:] if not a.startswith('--')]
    audit = json.load(open(os.path.join(HERE, '..', 'release', 'block_faces.json')))
    skin_of = G.js_eval()['constants']['SKIN_BY_TYPE']
    if not wanted:
        wanted = [t.replace('minecraft:', '') for t, r in audit.items()
                  if r.get('verdict') == 'fault']
    types = []
    for w in wanted:
        types += [t for t in skin_of if t == w or t.endswith(':' + w)]
    by_skin = {skin_of[t]: t for t in types}

    raw = G.load_jsonc(BLOCK)
    blk = raw['minecraft:block']
    table, _ = PR.super_block_table()
    dom = G.dom_of(blk)
    order = ['gg:s2', 'gg:s1', 'gg:s0', 'gg:axis']

    added = []
    for (skin, axis), (mi, geom, _snd) in sorted(table.items()):
        if skin not in by_skin:
            continue
        name = by_skin[skin]
        want = slots_for(name, axis, mi)
        got = world_art(mi, ax_to_rot().get(axis) or (0, 0, 0), geom)
        ok = all(M.same(got.get(f), world_map(name).get(f)) for f in FACES if f in world_map(name))
        if ok:
            continue
        cond = ("q.block_state('gg:s0')==%d&&q.block_state('gg:s1')==%d"
                "&&q.block_state('gg:s2')==%d&&q.block_state('gg:axis')==%d"
                % (skin % 16, (skin // 16) % 16, skin // 256, axis))
        added.append({'condition': cond,
                      'components': {'minecraft:material_instances': want}})
        print(f"  pin {name.replace('minecraft:', ''):22s} axis {axis:2d}  "
              + ', '.join(f'{k}={v["texture"]}' for k, v in sorted(want.items()) if k != '*'))

    print(f'permutations to append: {len(added)}')
    if check:
        print('(check only, nothing written)')
        return 0
    if added:
        existing = {p.get('condition') for p in blk['permutations']}
        blk['permutations'].extend(p for p in added if p['condition'] not in existing)
        with open(BLOCK, 'w', encoding='utf-8') as f:
            json.dump(raw, f, indent=2, ensure_ascii=False)
            f.write('\n')
        print('wrote', BLOCK, '| permutations now', len(blk['permutations']))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
