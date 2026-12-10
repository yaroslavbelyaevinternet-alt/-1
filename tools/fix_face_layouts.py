"""Give every turned mask the face layout its block actually has.

How a disguise is built
-----------------------
A block's art lives on skin slot `skin`: slot `*` holds the side texture, `up` and
`down` hold the ends. Turning the block sets `gg:axis`, and each axis permutation
rotates the geometry through `minecraft:transformation`. Material instances are
absolute, though -- rotating geometry does not move a texture from one world face
to another -- so a turned mask keeps its art on the faces it was authored for.

Where that goes wrong is the *front*. A furnace, an observer, a carved pumpkin, a
barrel lid, a command block: their front is one particular face, and
blocks.json names that face in the block's own authored frame (`furnace` on
south, `lit_furnace` on east, `barrel` top on north). A mask that copies the
authored frame verbatim therefore shows the front on the wrong world face as soon
as the state turns, and audit_face_textures.py sees an arrangement that is not a
rotation of vanilla's.

The fix
-------
For each turned axis the correct layout is vanilla's face map pulled back through
the rotation: the slot that paints world face `f` is the slot named
`apply_rot(f, R^-1)`, and it must carry `vanilla[R^-1(f)]`. Rotating vanilla's
map this way is exactly the operation the audit verifies, so the two cannot drift
apart. Unturned axes (0, 1, 2, 13) are left alone: axis 0 carries the
`gg_rot_top_*` compensation for the engine's 180-degree spin of a full block's
top, and 1/2 render through the relabelling geometries gg_full_ax / gg_full_az.

Only blocks whose audit verdict is `fault` are touched -- this is a per-block
repair, not a sweep.

Usage
    python tools/fix_face_layouts.py --check
    python tools/fix_face_layouts.py
"""
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G
from verify_faces import FACES, ROTS, apply_rot, ax_to_rot

HERE = os.path.dirname(os.path.abspath(__file__))
DB = json.load(open(os.path.join(HERE, 'data', 'blockdb.json')))
BLOCK = os.path.join(G.BP, 'blocks', 'super_block.json')
UNTURNED = (0, 1, 2, 13)


def inverse(r):
    for cand in ROTS:
        if all(apply_rot(apply_rot(f, r), cand) == f for f in FACES):
            return cand
    raise ValueError(r)


def face_map(mi, geom_faces=None):
    """material slot -> the world faces it paints (plain cube: slot name = face)."""
    out = collections.defaultdict(list)
    for f in FACES:
        slot = f if f in mi else '*'
        out[slot].append(f)
    return out


def relayout(mi, van, r, cur=None):
    """material_instances with every world face carrying vanilla's art for it.

    `cur` is the world-face map of the base (unturned) permutation. A face the base
    paints but vanilla's six-face map has no name for -- a pumpkin's carved face
    lives on `south` in blocks.json, so the base carries it and a naive relayout
    would drop it -- keeps the art the base already put there. Only faces the base
    never painted are taken from vanilla.
    """
    ri = inverse(r)
    new = {}
    star = mi.get('*')
    for f in FACES:
        slot = apply_rot(f, ri)
        tex = van.get(f)
        if tex is None:
            tex = (cur or {}).get(f)
        if tex is None:
            continue
        # a face the base painted with art vanilla's map does not name (a carved
        # pumpkin's face) keeps the base's own art, not a positional guess
        if van.get(f) is None and cur and cur.get(f):
            tex = cur[f]
        prev = mi.get(slot) if isinstance(mi.get(slot), dict) else None
        d = dict(prev) if prev else (dict(star) if isinstance(star, dict) else {})
        d['texture'] = tex
        new[slot] = d
    for k, v in mi.items():
        if k not in new and isinstance(v, dict) and not k.startswith('g_'):
            new[k] = v
    if isinstance(star, dict) and '*' not in new:
        new['*'] = dict(star)
    # keep role-mapped geometries untouched: their slots are body parts
    return new


def base_world_map(perms_for_skin):
    """world-face map of the unturned permutation of a skin (slot name = face)."""
    for p in perms_for_skin:
        cond = p.get('condition', '')
        if 'gg:axis' in cond:
            continue
        mi = p['components'].get('minecraft:material_instances') or {}
        out = {}
        for f in FACES:
            slot = mi.get(f) if isinstance(mi.get(f), dict) else (
                mi.get('*') if isinstance(mi.get('*'), dict) else None)
            if isinstance(slot, dict):
                out[f] = slot.get('texture')
        return out
    return {}


def main(argv):
    check = '--check' in argv
    faces = json.load(open(os.path.join(HERE, '..', 'release', 'block_faces.json')))
    faulty = {t for t, r in faces.items() if r.get('verdict') == 'fault'}
    skin_of = G.js_eval()['constants']['SKIN_BY_TYPE']
    by_skin = collections.defaultdict(list)
    for t in faulty:
        if t in skin_of:
            by_skin[skin_of[t]].append(t)

    raw = G.load_jsonc(BLOCK)
    blk = raw['minecraft:block']
    rots = ax_to_rot()
    groups = collections.defaultdict(list)
    for p in blk['permutations']:
        mi = p['components'].get('minecraft:material_instances')
        if not isinstance(mi, dict):
            continue
        cond = p.get('condition', '')
        m = [re.search("gg:s%d'\\)==(\\d+)" % i, cond) for i in range(3)]
        if not all(m):
            continue
        skin = int(m[0].group(1)) + 16 * int(m[1].group(1)) + 256 * int(m[2].group(1))
        groups[skin].append(p)
    changed = collections.Counter()
    detail = collections.Counter()
    for p in blk['permutations']:
        cond = p.get('condition', '')
        mi = p['components'].get('minecraft:material_instances')
        if not isinstance(mi, dict):
            continue
        m = [re.search(rf"gg:s{i}'\)==(\d+)", cond) for i in range(3)]
        if not all(m):
            continue
        skin = int(m[0].group(1)) + 16 * int(m[1].group(1)) + 256 * int(m[2].group(1))
        if skin not in by_skin:
            continue
        ax = re.search(r"gg:axis'\)==(\d+)", cond)
        axis = int(ax.group(1)) if ax else 0
        if axis in UNTURNED:
            continue
        if any(k.startswith('g_') for k in mi):
            continue                      # per-face geometry, not a cube layout
        r = rots.get(axis, (0, 0, 0))
        new_mi = None
        for t in by_skin[skin]:
            van = DB[t]['vanilla']['faces']
            cand = relayout(mi, van, r, base_world_map(groups[skin]))
            if cand != mi:
                new_mi = cand
                detail[t] += 1
                break
        if new_mi is not None:
            p['components']['minecraft:material_instances'] = new_mi
            changed[axis] += 1

    print(f'blocks in scope: {len(faulty)}   permutations rewritten: {sum(changed.values())}')
    for ax in sorted(changed):
        print(f'  axis {ax:2d}: {changed[ax]}')
    top = detail.most_common(12)
    if top:
        print('  most affected blocks:', ', '.join(f'{t.replace("minecraft:","")} ({n})' for t, n in top))
    if check:
        print('(check only, nothing written)')
        return 0
    if changed:
        with open(BLOCK, 'w', encoding='utf-8') as f:
            json.dump(raw, f, indent=2, ensure_ascii=False)
            f.write('\n')
        print('wrote', BLOCK)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
