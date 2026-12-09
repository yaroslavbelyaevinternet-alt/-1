"""Face-level check of every mask, in the block's ACTUAL state.

The trap this file exists to avoid: blocks.json describes each block in its
DEFAULT state only. For a barrel, the default is facing_direction 0 (front down),
so blocks.json puts barrel_top on `down`. A barrel with facing_direction 2 has
its front on `north` instead -- the correct art is blocks.json *rotated*, not
blocks.json as written. Comparing a rotated state to the unrotated table reports
a defect for every single turned block.

So the check is:

  default_front  = the face blocks.json's art puts the front texture on, which is
                   the face named by the DEFAULT value of the block's direction
                   property (cardinal_direction defaults to "south", legacy
                   facing_direction to 0 = down, direction to 0 = south).
  actual_front   = the face named by the state under test.
  R              = the cube rotation carrying default_front to actual_front.
  expected[face] = blocks_faces[apply_rot(face, R^-1)]

Engine quirks that are legitimate and therefore allowed here:
  * the `up`/`down` faces of a full_block are rendered spun 180 degrees, which
    is what gg_rot_top_* exists to compensate;
  * the east/west faces of a unit cube come out mirrored, which is why 25 of the
    pack's custom geometries swap the east/west material keys.
"""
import glob
import itertools
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G
import masklib as M
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
DB = json.load(open(os.path.join(HERE, 'data', 'blockdb.json')))
FACES = ['north', 'east', 'south', 'west', 'up', 'down']
AXIS_FRONT = {0: 'north', 3: 'west', 4: 'south', 5: 'east', 6: 'up', 7: 'down'}
OPP = {'north': 'south', 'south': 'north', 'east': 'west', 'west': 'east', 'up': 'down', 'down': 'up'}

FACING_FRONT = {0: 'down', 1: 'up', 2: 'north', 3: 'south', 4: 'west', 5: 'east'}
DIRECTION_FRONT = {0: 'south', 1: 'west', 2: 'north', 3: 'east'}


# --------------------------------------------------------------------- rotations
def apply_rot(face, rot):
    rx, ry, rz = rot

    def y(f, d):
        d %= 360
        if d == 0:
            return f
        return {
            180: {'north': 'south', 'south': 'north', 'east': 'west', 'west': 'east'}.get(f, f),
            90: {'north': 'west', 'west': 'south', 'south': 'east', 'east': 'north'}.get(f, f),
            270: {'north': 'east', 'east': 'south', 'south': 'west', 'west': 'north'}.get(f, f),
        }[d]

    def x(f, d):
        d %= 360
        if d == 0:
            return f
        return {
            180: {'up': 'down', 'down': 'up', 'north': 'south', 'south': 'north'}.get(f, f),
            90: {'north': 'up', 'up': 'south', 'south': 'down', 'down': 'north'}.get(f, f),
            270: {'north': 'down', 'down': 'south', 'south': 'up', 'up': 'north'}.get(f, f),
        }[d]

    def z(f, d):
        d %= 360
        if d == 0:
            return f
        return {
            180: {'up': 'down', 'down': 'up', 'east': 'west', 'west': 'east'}.get(f, f),
            90: {'east': 'up', 'up': 'west', 'west': 'down', 'down': 'east'}.get(f, f),
            270: {'east': 'down', 'down': 'west', 'west': 'up', 'up': 'east'}.get(f, f),
        }[d]

    return y(x(z(face, rz), rx), ry)


ROTS = [(rx, ry, rz) for rx in (0, 90, 180, 270) for ry in (0, 90, 180, 270) for rz in (0, 90, 180, 270)]


def rotation_between(src, dst):
    """A rotation carrying face `src` to face `dst` (identity when equal)."""
    if src is None or dst is None or src == dst:
        return (0, 0, 0)
    for r in ROTS:
        if apply_rot(src, r) == dst:
            return r
    return None


def inverse_rot(face_of):
    """Build the inverse map from a face->face mapping."""
    inv = {}
    for f in FACES:
        inv[face_of[f]] = f
    return inv


# --------------------------------------------------------------- state helpers
def direction_value(entry, prop, states):
    """The face a direction-ish property points at, for a concrete value."""
    if prop == 'minecraft:cardinal_direction':
        return states[prop]
    if prop == 'minecraft:facing_direction':
        v = states[prop]
        return v if isinstance(v, str) else FACING_FRONT[v]
    if prop == 'facing_direction':
        return FACING_FRONT[states[prop]]
    if prop in ('direction', 'weirdo_direction'):
        return DIRECTION_FRONT[states[prop]]
    if prop == 'pillar_axis':
        return {'y': 'up', 'x': 'east', 'z': 'south'}[states[prop]]
    if prop == 'orientation':
        o = states[prop]
        return o.split('_')[0] if o.endswith('_up') else o.split('_')[0]
    return None


DIR_PROPS = ['minecraft:cardinal_direction', 'minecraft:facing_direction', 'facing_direction',
             'direction', 'pillar_axis']


def primary_dir_prop(entry):
    props = entry.get('properties') or []
    for p in DIR_PROPS:
        if p in props:
            return p
    return None


def default_front(entry):
    prop = primary_dir_prop(entry)
    if not prop:
        return None
    states = (entry.get('states') or {}).get(prop)
    if not states:
        return None
    first = states['values'][0]
    return direction_value(entry, prop, {prop: first})


def actual_front(entry, st):
    prop = primary_dir_prop(entry)
    if not prop or prop not in st:
        return None
    return direction_value(entry, prop, st)


def state_combos(entry, cap=200):
    states = entry.get('states') or {}
    if not states:
        return [{}]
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


# ------------------------------------------------------------------ art handling
_face_maps = None


def face_routes():
    """geometry identifier -> {face: (material slot, flipped_h, flipped_v)}.

    A geometry may route a world face through a differently named material: the
    pack's axis geometries move the up/down roles onto the east/west cubes
    (gg_full_ax puts `up` on `west`), and its native geometries swap east/west
    to cancel the engine's mirroring of a unit cube. Ignoring this layer is what
    makes a correct mask look broken.

    A model can also give one face to several cubes -- scaffolding's underside is
    a thin plate on top (whose own `down` face is material `up`, flipped) plus
    four post bottoms (material `down`). Only the cube that reaches furthest
    along the face's outward axis is the one the player actually sees on that
    side of the block, so that cube wins. Picking the first cube instead is what
    made a correct scaffold read as a flipped bottom.

    The UV orientation of the winning cube is reported too: a face drawn with a
    negative `uv_size` component shows its picture mirrored, which is a property
    of the model, not a wrong texture.
    """
    global _face_maps
    if _face_maps is None:
        _face_maps = {}
        # face -> (axis index, outward sign)
        out = {'west': (0, -1), 'east': (0, 1), 'down': (1, -1), 'up': (1, 1),
               'north': (2, -1), 'south': (2, 1)}
        for pat in (G.RP + '/models/blocks/*.geo.json', G.RP + '/models/**/*.geo.json'):
            for f in glob.glob(pat, recursive=True):
                for geo in G.load_jsonc(f).get('minecraft:geometry', []):
                    ident = geo['description']['identifier']
                    best = {}
                    for b in geo.get('bones', []):
                        for c in b.get('cubes', []):
                            uv = c.get('uv')
                            if not isinstance(uv, dict):
                                continue
                            org = c.get('origin') or [0, 0, 0]
                            size = c.get('size') or [0, 0, 0]
                            for face, v in uv.items():
                                if face not in out or not isinstance(v, dict):
                                    continue
                                slot = v.get('material_instance')
                                if not slot:
                                    continue
                                ax, sign = out[face]
                                reach = org[ax] if sign < 0 else org[ax] + size[ax]
                                key = reach * sign
                                if face in best and best[face][0] >= key:
                                    continue
                                us = v.get('uv_size')
                                fh = fv = False
                                if isinstance(us, list) and len(us) == 2:
                                    fh, fv = us[0] < 0, us[1] < 0
                                best[face] = (key, slot, fh, fv)
                    if best:
                        _face_maps[ident] = {k: v[1:] for k, v in best.items()}
    return _face_maps


def face_maps():
    """geometry identifier -> {geometry face: material key}.

    Kept for callers that only care about the routing; see face_routes() for the
    UV orientation that comes with it.
    """
    return {g: {f: r[0] for f, r in routes.items()}
            for g, routes in face_routes().items()}


def expand_art(art, geom=None):
    """material_instances -> {geometry face: texture}, geometry keys resolved."""
    fm = face_maps().get(geom, {}) if isinstance(geom, str) else {}
    star = art.get('*')

    def tex_of(key):
        v = art.get(key)
        return v['texture'] if isinstance(v, dict) else None

    out = {}
    for f in FACES:
        t = tex_of(fm.get(f, f))
        if t is None:
            t = star.get('texture') if isinstance(star, dict) else None
        if t is not None:
            out[f] = t
    return out


def world_art(art, rot, geom=None):
    return {apply_rot(f, rot): t for f, t in expand_art(art, geom).items()}


def spun_same(a, b):
    ia, ib = M.image(a), M.image(b)
    if ia is None or ib is None or ia.size != ib.size:
        return ia is not None and ib is not None and ia.size == ib.size
    return ia.transpose(Image.ROTATE_180).tobytes() == ib.transpose(Image.ROTATE_180).tobytes()


def matches(got, want, face):
    if got is None or want is None:
        return True
    if M.same(got, want):
        return True
    if face in ('up', 'down'):
        # engine spins top/bottom of a full block: accept the pre-rotated twin
        r = M.image(want)
        g = M.image(got)
        if r is None or g is None:
            return False
        if r.size != g.size:
            r = r.resize(g.size, Image.NEAREST)
        return g.tobytes() == r.transpose(Image.ROTATE_180).tobytes()
    return spun_same(got, want)


def ax_to_rot():
    blk = G.block('super_block')
    out = {}
    for p in blk['permutations']:
        st = set(G.re.findall(r"block_state\('([^']+)'\)", p.get('condition', '')))
        if st == {'gg:axis'}:
            a = int(G.re.findall(r"gg:axis'\)==(\d+)", p['condition'])[0])
            out[a] = tuple(p['components'].get('minecraft:transformation', {}).get('rotation', (0, 0, 0)))
    return out


def sb_geometry():
    """(skin, axis) -> geometry identifier used by that art permutation."""
    blk = G.block('super_block')
    dom = G.dom_of(blk)
    order = ['gg:s2', 'gg:s1', 'gg:s0', 'gg:axis']
    table = {}
    for p in blk['permutations']:
        comp = p['components']
        if 'minecraft:material_instances' not in comp:
            continue
        g = comp.get('minecraft:geometry')
        ident = g if isinstance(g, str) else (g or {}).get('identifier')
        for env in G.expand(p['condition'], dom, order):
            table[(G.skin_of(env), env['gg:axis'])] = ident
    return table


def main(argv):
    only = argv[1] if len(argv) > 1 else None
    sb = G.sb_art_by_skin_axis()
    art_geom = sb_geometry()
    rots = ax_to_rot()
    types = sorted(t for t, e in DB.items() if e.get('faces'))
    if only:
        types = [t for t in types if only in t]

    reqs, meta = [], []
    for t in types:
        for st in state_combos(DB[t]):
            reqs.append({'typeId': t, 'states': st})
            meta.append((t, st))
    infos = ask(reqs)

    ok = faults = skipped = 0
    per_type = {}
    for (t, st), info in zip(meta, infos):
        if not info or 'skin' not in info:
            skipped += 1
            continue
        art = sb.get((info['skin'], info['axis']))
        if not art:
            per_type.setdefault(t, []).append((f'no art skin={info["skin"]} axis={info["axis"]}', st, '', ''))
            faults += 1
            continue
        if any(k.startswith('g_') for k in art[1]):
            skipped += 1   # per-face geometry: keys are bone faces, not world faces
            continue

        entry = DB[t]
        df = default_front(entry)
        af = actual_front(entry, st)
        R = rotation_between(df, af)
        if R is None:
            skipped += 1
            continue
        # expected = blocks.json rotated from its default orientation into this state
        base = entry['faces']
        fwd = {f: apply_rot(f, R) for f in FACES}
        inv = inverse_rot(fwd)
        want = {f: base.get(inv[f]) for f in FACES}

        got = world_art(art[1], rots.get(info['axis'], (0, 0, 0)), art_geom.get((info['skin'], info['axis'])))
        bad = [(f, want.get(f), got.get(f)) for f in FACES if not matches(got.get(f), want.get(f), f)]
        if bad:
            faults += 1
            for f, w, g in bad:
                per_type.setdefault(t, []).append((f, st, w, g))
        else:
            ok += 1

    print(f'states checked: {ok + faults}   ok: {ok}   faults: {faults}   skipped: {skipped}')
    print(f'types with faults: {len(per_type)}')
    for t in sorted(per_type):
        kinds = {}
        for it in per_type[t]:
            kinds.setdefault((it[0], it[2], it[3]), []).append(it[1])
        for (face, w, g), sts in sorted(kinds.items(), key=lambda kv: -len(kv[1])):
            print(f'  {t:42s} {str(face):20s} vanilla={str(w):28s} pack={str(g):28s} n={len(sts)}')
    return 1 if faults else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
