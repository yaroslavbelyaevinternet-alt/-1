"""Rebuild a disguise's six face slots from vanilla's own face map.

The rule every previous fixer half-implemented, stated once:

  W          what picture belongs on each of the six WORLD faces at axis 0.
             Vanilla's own map, with the pack's few renamed entries substituted
             (piston_top -> piston_top_normal, pumpkin_face -> gg_pumpkin_face_off).
  rotation   gg:axis carries a transformation; material keys name the MODEL's
             faces, so the slot that lands on world face f is apply_rot(f, R^-1).
  result     slot[apply_rot(f, R^-1)] = W[f], for every axis, and the same
             construction at axis 0 for the unturned permutation.

That makes the repair idempotent and independent of what any earlier pass left
behind, which is what the earlier partial fixers were not: they edited a base
permutation and left the turned ones carrying the old map.

Only blocks named on the command line (or every block the face audit flags when
none is named) are touched, so this stays a per-block instrument.

    python tools/fix_face_art.py --check pumpkin dispenser
    python tools/fix_face_art.py
"""
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G
import masklib as M
from verify_faces import FACES, ROTS, apply_rot, ax_to_rot, expand_art

HERE = os.path.dirname(os.path.abspath(__file__))
DB = json.load(open(os.path.join(HERE, 'data', 'blockdb.json')))
BLOCK = os.path.join(G.BP, 'blocks', 'super_block.json')

# vanilla key -> the atlas key the pack actually ships for that picture
ALIAS = {
    'piston_top': 'piston_top_normal',
    'pumpkin_face': 'gg_pumpkin_face_off',
}
# pack substitutions that are a whole family's own art, not a rename
TWIN = {
    'minecraft:lit_pumpkin': 'minecraft:pumpkin',
}

SPUN = 'gg_rot_top_'


def spun_twin(tex):
    """Existing atlas key holding `tex` rotated 180 degrees (engine top spin)."""
    from PIL import Image
    im = M.image(tex)
    if im is None:
        return None
    want = im.transpose(Image.ROTATE_180).tobytes()
    for key in M.atlas():
        if key.startswith(SPUN):
            cand = M.image(key)
            if cand is not None and cand.size == im.size and cand.tobytes() == want:
                return key
    return None


def inverse(r):
    for cand in ROTS:
        if all(apply_rot(apply_rot(f, r), cand) == f for f in FACES):
            return cand
    raise ValueError(r)


def world_map(name):
    """World face -> picture, at axis 0, from vanilla's entry for the block."""
    src = TWIN.get(name, name)
    faces = (DB[src].get('vanilla') or {}).get('faces') or {}
    out = {}
    for f in FACES:
        tex = faces.get(f)
        if not tex or tex.startswith('_'):
            continue
        out[f] = ALIAS.get(tex, tex)
    return out


def styled(mi, slot, tex, axis):
    """A material slot carrying `tex`, keeping the render method already in use."""
    prev = mi.get(slot) if isinstance(mi.get(slot), dict) else None
    if prev is not None:
        d = dict(prev)
    else:
        star = mi.get('*') if isinstance(mi.get('*'), dict) else {}
        d = dict(star)
    d['texture'] = tex
    return d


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
    by_skin = collections.defaultdict(list)
    for t in types:
        by_skin[skin_of[t]].append(t)

    raw = G.load_jsonc(BLOCK)
    blk = raw['minecraft:block']
    rots = ax_to_rot()
    rewritten = collections.Counter()

    for p in blk['permutations']:
        mi = p['components'].get('minecraft:material_instances')
        if not isinstance(mi, dict) or any(k.startswith('g_') for k in mi):
            continue
        cond = p.get('condition', '')
        m = [re.search("gg:s%d'\\)==(\\d+)" % i, cond) for i in range(3)]
        if not all(m):
            continue
        skin = int(m[0].group(1)) + 16 * int(m[1].group(1)) + 256 * int(m[2].group(1))
        if skin not in by_skin:
            continue
        name = by_skin[skin][0]
        W = world_map(name)
        if not W:
            continue
        ax = re.search("gg:axis'\\)==(\\d+)", cond)
        axis = int(ax.group(1)) if ax else 0
        r = rots.get(axis) or (0, 0, 0)
        ri = inverse(r)
        new = {}
        for f in FACES:
            if f not in W:
                continue
            slot = apply_rot(f, ri)
            # the engine spins a full block's top: where a pre-spun twin exists the
            # top face needs it, and the bottom keeps the plain picture (the twin is
            # the same art, so forcing it on `down` would delete the difference a
            # block like scaffolding has between top and bottom)
            tex = W[f]
            if slot == 'up':
                tex = spun_twin(tex) or tex
            new[slot] = styled(mi, slot, tex, axis)
        if '*' in mi and isinstance(mi['*'], dict) and '*' not in new:
            new['*'] = dict(mi['*'])
        if new != mi:
            mi.clear()
            mi.update(new)
            rewritten[name.replace('minecraft:', '')] += 1

    print(f'permutations rewritten: {sum(rewritten.values())}')
    for t in sorted(rewritten):
        print(f'  {t:24s} {rewritten[t]} permutation(s)')
    if check:
        print('(check only, nothing written)')
        return 0
    if rewritten:
        with open(BLOCK, 'w', encoding='utf-8') as f:
            json.dump(raw, f, indent=2, ensure_ascii=False)
            f.write('\n')
        print('wrote', BLOCK)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
