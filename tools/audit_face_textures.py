"""Per-block face audit: is the mask's face arrangement a rotation of vanilla's?

Comparing a mask to blocks.json verbatim cannot work, and the two reasons are
worth stating because both look like defects and neither is one:

  * permutations are cumulative. Axis permutations only set geometry, so they
    inherit the art of whichever art permutation matched -- see permresolve.py.
  * blocks.json is written in a per-block authored frame. `furnace` puts its front
    on south, `lit_furnace` -- same states, same default -- on east, and a barrel
    keeps its top on north and its bottom on south. The pack, meanwhile, binds a
    block's front to the north slot and rotates the geometry through gg:axis.
    Neither frame is "the" frame, so any fixed alignment fabricates defects.

The test that survives both: **the mask's six textures must be some rotation of
vanilla's six**. For every resolved state the audit tries all 24 cube rotations
and asks whether, under one of them, every face shows the art vanilla puts on the
face it came from. A disguise whose arrangement is not any rotation of vanilla's
is genuinely wrong -- it shows a top where the block has a side, or two fronts --
and that is what this audit reports.

Accepted substitutions are respected: the engine spins a full block's up/down by
180 degrees and mirrors a unit cube's east/west, and the pack ships pre-rotated
twins (gg_rot_top_*) and flipbook tiles; comparison is by pixels, not by name.

Verdicts
  ok            every state is a rotation of vanilla
  fault         at least one state is not -- the real defect list
  no_coverage   no mask of ours for this type (stained glass lives in super_glass,
                doors and trapdoors in their own blocks, per-face geometries are
                hand-authored and covered by audit_parity.py)
"""
import collections
import itertools
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G
import masklib as M
import permresolve as PR
from PIL import Image
from verify_faces import (FACES, ROTS, apply_rot, ax_to_rot, expand_art,
                          world_art, actual_front, default_front)

HERE = os.path.dirname(os.path.abspath(__file__))
DB = json.load(open(os.path.join(HERE, 'data', 'blockdb.json')))
_TABLE = None


def table():
    global _TABLE
    if _TABLE is None:
        _TABLE, _ = PR.super_block_table()
    return _TABLE


def ask(reqs):
    p = subprocess.run(['node', os.path.join(HERE, 'harness', 'describe.mjs')],
                       input=json.dumps(reqs), capture_output=True, text=True, cwd=G.ROOT)
    if p.returncode != 0:
        raise RuntimeError(p.stderr[-3000:])
    return json.loads(p.stdout)


def state_combos(entry, cap=64):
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
    base = dict(zip(names, [v[0] for v in vals]))
    out = [base]
    for i, n in enumerate(names):
        for v in vals[i][1:]:
            d = dict(base)
            d[n] = v
            out.append(d)
    return out


def equal(got, want, face):
    """Same pixels, or a substitution the pack legitimately makes."""
    if got is None or want is None:
        return got is None and want is None
    if M.same(got, want):
        return True
    g, w = M.image(got), M.image(want)
    if g is None or w is None or g.size != w.size:
        return False
    if face in ('up', 'down'):        # engine spins a full block's top by 180
        return g.tobytes() == w.transpose(Image.ROTATE_180).tobytes()
    return g.tobytes() == w.transpose(Image.FLIP_LEFT_RIGHT).tobytes()


def best_rotation(got, want):
    """First rotation R with got[f] == want[R(f)] on every face, else None."""
    for R in ROTS:
        if all(equal(got.get(f), want.get(apply_rot(f, R)), f) for f in FACES):
            return R
    return None


def vanilla_keys():
    """Atlas keys that belong to vanilla, i.e. art the pack did not invent."""
    global _VKEYS
    try:
        return _VKEYS
    except NameError:
        pass
    van = G.load_jsonc(os.path.join(G.VANILLA, 'resource_pack', 'textures', 'terrain_texture.json'))
    _VKEYS = set(van.get('texture_data', {}))
    return _VKEYS


def groups(art):
    """Faces grouped by the *picture* they show: the block's shape of arrangement.

    Grouping by atlas key would make an accepted alias (gg_rot_top_*, gg_state_*,
    a flipbook tile) look like a different face, so the grouping key is the
    canonical pixel content, not the name.
    """
    out = collections.defaultdict(list)
    for f in FACES:
        out[M.canon(art.get(f))].append(f)
    return sorted(sorted(v) for v in out.values())


def layout_ok(got, want):
    """Same arrangement of faces, whatever the state-specific art is.

    A block that swaps textures with its state (an open barrel lid, a lit bulb, a
    brushed suspicious sand) cannot be judged on art identity -- blocks.json only
    knows the default state's art. Its *arrangement* can be judged: which faces
    share a texture, and how many distinct textures there are. A disguise that
    loses the front, puts the lid on the side or paints one face with the wrong
    group fails this.
    """
    g = groups(got)
    if len(g) != len(groups(want)):
        return False
    for R in ROTS:
        two = groups({apply_rot(f, R): t for f, t in got.items()})
        if two == groups(want):
            return True
    return False


def palette_ok(got, want):
    """The full-cube reading of a block whose model is not a cube.

    A dispenser, piston, observer or chiseled bookshelf is drawn with boxes beyond
    the cube, so its six-face map names art that a plain cube cannot put on one
    face (a nozzle that only exists while the block points up, an inner piston
    plate). The mask is a cube by design, so the test becomes: it may show only art
    the block shows, and it must show all of the block's *distinctive* art -- every
    texture vanilla uses on fewer than three faces.
    """
    from collections import Counter
    van_count = Counter(t for f, t in want.items() if not f.startswith('_') and t)
    distinctive = {t for t, n in van_count.items() if n < 3}
    got_tex = {t for t in got.values() if t}
    if not got_tex:
        return False
    # every picture on the mask must be one the block actually shows
    if not all(any(M.same(t, v) for v in van_count) for t in got_tex):
        return False
    return all(any(M.same(d, g) for g in got_tex) for d in distinctive)


def judge(got, want):
    """('same' | 'substituted' | 'layout' | 'palette' | None, rotation)."""
    R = best_rotation(got, want)
    if R is not None:
        same = all(M.same(got.get(f), want.get(apply_rot(f, R))) for f in FACES)
        return ('same' if same else 'substituted'), R
    if layout_ok(got, want):
        return 'layout', None
    if palette_ok(got, want):
        return 'palette', None
    return None, None


def main():
    tabs, rots = table(), ax_to_rot()
    types = sorted(t for t, e in DB.items() if e.get('vanilla') and e['vanilla'].get('faces'))

    reqs, meta = [], []
    for t in types:
        for st in state_combos(DB[t]):
            reqs.append({'typeId': t, 'states': st})
            meta.append((t, st))
    infos = ask(reqs)

    out = {}
    unresolved = collections.Counter()
    for (t, st), info in zip(meta, infos):
        rec = out.setdefault(t, {'states': 0, 'faults': [], 'rotations': set()})
        if not info or 'skin' not in info:
            unresolved[t] += 1
            continue
        art = tabs.get((info['skin'], info['axis']))
        if art is None:
            unresolved[t] += 1
            continue
        rec['states'] += 1
        # material keys name the *model's* faces; a transformation rotates the
        # model, so a slot lands on world face apply_rot(slot, rotation)
        got = world_art(art[0], rots.get(info['axis']) or (0, 0, 0), art[1])
        want = DB[t]['vanilla']['faces']
        kind, R = judge(got, want)
        rec.setdefault('kinds', collections.Counter())[kind or 'none'] += 1
        if kind is None:
            rec['faults'].append({
                'state': st, 'skin': info['skin'], 'axis': info['axis'],
                'want': {f: want.get(f) for f in FACES},
                'got': {f: got.get(f) for f in FACES},
                'off': [(f, want.get(f), got.get(f)) for f in FACES
                        if not equal(got.get(f), want.get(f), f)],
            })
        elif R is not None:
            rec['rotations'].add(R)

    for t, rec in out.items():
        rec['rotations'] = sorted(rec['rotations'])
        rec['kinds'] = dict(rec.get('kinds') or {})
        if unresolved.get(t):
            rec['unresolved'] = unresolved[t]
        rec['verdict'] = ('fault' if rec['faults'] else
                          'ok' if rec['states'] else 'no_coverage')

    c = collections.Counter(r['verdict'] for r in out.values())
    print('per-block face verdicts:', dict(c))
    for t in sorted(out):
        r = out[t]
        if r['verdict'] == 'fault':
            f = r['faults'][0]
            print(f"  FAULT {t:38s} {len(r['faults'])}/{r['states']} states  "
                  + '; '.join(f"{a}: {b} -> {c2}" for a, b, c2 in f['off'][:2])
                  + f"   (skin {f['skin']}, axis {f['axis']})")
    dest = os.path.join(HERE, '..', 'release', 'block_faces.json')
    with open(dest, 'w', encoding='utf-8') as f:
        json.dump(out, f, indent=1, sort_keys=True, default=str)
    print('wrote', dest)
    return out


if __name__ == '__main__':
    main()
