"""Transform-aware per-block mask verification.

The naive check ("does the pack paint the front texture on face X?") is wrong,
because `gg:axis` also applies a `minecraft:transformation` rotation to the
model. A texture named on the `north` material key ends up on a different world
face once the block is rotated.

So for each (block, state) we:
  1. ask the pack's real describeBlock() for (skin, axis),
  2. look up the art the pack will use for that (skin, axis),
  3. apply the pack's own transformation for that axis to map art face -> world face,
  4. compare the resulting world-space face->texture map against blocks.json,
     which describes the block with ABSOLUTE face names.

Any face whose texture differs is a mask defect, and we name the exact face.
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G
import masklib as M

HERE = os.path.dirname(os.path.abspath(__file__))
DB = json.load(open(os.path.join(HERE, 'data', 'blockdb.json')))

FACES = ['north', 'east', 'south', 'west', 'up', 'down']

# --- rotation groups, read from the pack's own permutations -----------------
# gg:axis -> world face that carries the model's FRONT (documented in main.js
# and confirmed by the transformation table below).
AXIS_FRONT = {0: 'north', 3: 'west', 4: 'south', 5: 'east', 6: 'up', 7: 'down'}


def ax_to_rot():
    """Parse super_block.json: gg:axis -> minecraft:transformation.rotation."""
    blk = G.block('super_block')
    out = {}
    for p in blk['permutations']:
        st = set(G.re.findall(r"block_state\('([^']+)'\)", p.get('condition', '')))
        if st == {'gg:axis'}:
            axis = int(G.re.findall(r"gg:axis'\)==(\d+)", p['condition'])[0])
            tr = p['components'].get('minecraft:transformation', {})
            out[axis] = tuple(tr.get('rotation', (0, 0, 0)))
    return out


def apply_rot(face, rot):
    """Map a geometry face name to the world face after an XYZ euler rotation."""
    (rx, ry, rz) = rot

    def y(f, deg):
        d = deg % 360
        if d == 0:
            return f
        if d == 180:
            return {'north': 'south', 'south': 'north', 'east': 'west', 'west': 'east'}.get(f, f)
        if d == 90:   # north -> west
            return {'north': 'west', 'west': 'south', 'south': 'east', 'east': 'north'}.get(f, f)
        if d == 270:  # north -> east
            return {'north': 'east', 'east': 'south', 'south': 'west', 'west': 'north'}.get(f, f)
        raise ValueError(d)

    def x(f, deg):
        d = deg % 360
        if d == 0:
            return f
        if d == 180:
            return {'up': 'down', 'down': 'up', 'north': 'south', 'south': 'north'}.get(f, f)
        if d == 90:   # north -> up
            return {'north': 'up', 'up': 'south', 'south': 'down', 'down': 'north'}.get(f, f)
        if d == 270:  # north -> down
            return {'north': 'down', 'down': 'south', 'south': 'up', 'up': 'north'}.get(f, f)
        raise ValueError(d)

    def z(f, deg):
        d = deg % 360
        if d == 0:
            return f
        if d == 180:
            return {'up': 'down', 'down': 'up', 'east': 'west', 'west': 'east'}.get(f, f)
        if d == 90:   # east -> up
            return {'east': 'up', 'up': 'west', 'west': 'down', 'down': 'east'}.get(f, f)
        if d == 270:
            return {'east': 'down', 'down': 'west', 'west': 'up', 'up': 'east'}.get(f, f)
        raise ValueError(d)

    return y(x(z(face, rz), rx), ry)


def expand_art(art):
    """Material-instance map -> {face: texture} with '*' filled in."""
    star = art.get('*')
    out = {}
    for f in FACES:
        v = art.get(f)
        if isinstance(v, dict) and 'texture' in v:
            out[f] = v['texture']
        elif isinstance(star, dict):
            out[f] = star.get('texture')
    return out


def world_art(art, rot):
    """Art as the player actually sees it."""
    by_face = expand_art(art)
    return {apply_rot(f, rot): t for f, t in by_face.items()}


def expected_faces(entry):
    f = entry.get('faces')
    return f if isinstance(f, dict) else None


def state_combos(entry, cap=200):
    states = entry.get('states') or {}
    if not states:
        return [{}]
    import itertools
    names = list(states)
    vals = [states[n]['values'] for n in names]
    total = 1
    for v in vals:
        total *= len(v)
    if total <= cap:
        return [dict(zip(names, c)) for c in itertools.product(*vals)]
    out = [dict(zip(names, [v[0] for v in vals]))]
    for i, n in enumerate(names):
        for v in vals[i][1:]:
            d = dict(zip(names, [x[0] for x in vals]))
            d[n] = v
            out.append(d)
    return out


def ask(reqs):
    p = subprocess.run(['node', os.path.join(HERE, 'harness', 'describe.mjs')],
                       input=json.dumps(reqs), capture_output=True, text=True, cwd=G.ROOT)
    if p.returncode != 0:
        raise RuntimeError(p.stderr[-3000:])
    return json.loads(p.stdout)


def main(argv):
    only = argv[1] if len(argv) > 1 else None
    sb = G.sb_art_by_skin_axis()
    rots = ax_to_rot()

    types = [t for t, e in DB.items() if expected_faces(e)]
    types.sort()
    if only:
        types = [t for t in types if only in t]

    reqs, meta = [], []
    for t in types:
        for st in state_combos(DB[t]):
            reqs.append({'typeId': t, 'states': st})
            meta.append((t, st))
    infos = ask(reqs)

    per_type = {}
    for (t, st), info in zip(meta, infos):
        if not info or 'skin' not in info:
            per_type.setdefault(t, {'skip': 0})['skip'] += 1
            continue
        key = (info['skin'], info['axis'])
        if key not in sb:
            per_type.setdefault(t, {'noart': 0})['noart'] += 1
            continue
        art = sb[key][1]
        if any(k.startswith('g_') for k in art):
            per_type.setdefault(t, {'geo': 0})['geo'] += 1
            continue
        rot = rots.get(info['axis'], (0, 0, 0))
        got = world_art(art, rot)
        want = expected_faces(DB[t])
        diffs = [(f, want.get(f), got.get(f)) for f in FACES
                 if want.get(f) and got.get(f) and not M.same(want[f], got[f])]
        d = per_type.setdefault(t, {'ok': 0, 'bad': {}, 'n': 0})
        d['n'] = d.get('n', 0) + 1
        if diffs:
            d['ok'] = d.get('ok', 0)
            for f, w, g in diffs:
                d['bad'].setdefault((f, w, g), []).append(st)
        else:
            d['ok'] = d.get('ok', 0) + 1

    clean = sorted(t for t, d in per_type.items() if d.get('bad') and not d['bad'])
    dirty = {t: d for t, d in per_type.items() if d.get('bad')}
    print(f'blocks checked: {len(per_type)}   fully correct: {len(clean)}   with face mismatches: {len(dirty)}')
    if not dirty:
        return 0

    # Group by the kind of mismatch so the fix list is readable.
    buckets = {}
    for t, d in dirty.items():
        for (f, w, g), sts in d['bad'].items():
            buckets.setdefault((f, w, g), []).append(t)
    print(f'\ndistinct (face, vanilla, pack) mismatches: {len(buckets)}')
    for (f, w, g), ts in sorted(buckets.items(), key=lambda kv: -len(kv[1])):
        print(f'  {f:6s} vanilla={w:38s} pack={g:38s} blocks={len(ts)}: {", ".join(sorted(ts)[:6])}')
    return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
