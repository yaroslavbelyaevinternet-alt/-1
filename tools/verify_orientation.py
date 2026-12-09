"""Orientation verifier: does the pack put the vanilla front on the right face?

blocks.json describes each block with ABSOLUTE face names, but the textures are
laid out for the block's *default* state, which differs per property:

    minecraft:cardinal_direction  default "south"   -> art front sits on south
    facing_direction / direction  default 0        -> art front sits on south
    minecraft:facing_direction    default "down"   -> art front sits on south
    weirdo_direction              default 0        -> art front sits on south
    orientation (crafter)         default down_east

The pack's own contract (main.js) is that `gg:axis` names the world face that
carries the model's FRONT: 0=north, 3=west, 4=south, 5=east, 6=up, 7=down, and
its permutation table rotates the model accordingly.

So for a state whose front should point at world face F, the pack is correct iff
axis maps to F. Everything else (which material key holds which texture, 180
degree top compensation, east/west mirroring inside custom geometries) is
internal detail that cannot be judged by comparing face names -- it can only be
judged by comparing the *in-game result*, which is what the C key below encodes.

Two kinds of check are produced:
  K  state -> expected front face, derived from the state alone (primary check)
  C  per-axis material layout consistency (a skin must not paint a different
     texture per axis, which would make the mask change look when turned)
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G

HERE = os.path.dirname(os.path.abspath(__file__))
DB = json.load(open(os.path.join(HERE, 'data', 'blockdb.json')))

FACES = ['north', 'east', 'south', 'west', 'up', 'down']
AXIS_FRONT = {0: 'north', 3: 'west', 4: 'south', 5: 'east', 6: 'up', 7: 'down'}
OPP = {'north': 'south', 'south': 'north', 'east': 'west', 'west': 'east',
       'up': 'down', 'down': 'up'}

# facing_direction (legacy int): 0=down 1=up 2=north 3=south 4=west 5=east.
# It names the direction the *front face* looks toward, like a piston.
FACING_FRONT = {0: 'down', 1: 'up', 2: 'north', 3: 'south', 4: 'west', 5: 'east'}
# direction (4-way): 0=south 1=west 2=north 3=east, also the front direction.
DIRECTION_FRONT = {0: 'south', 1: 'west', 2: 'north', 3: 'east'}


def expected_front(states):
    """World face the vanilla front texture should end up on, from state alone."""
    if 'minecraft:cardinal_direction' in states:
        return states['minecraft:cardinal_direction']
    if 'minecraft:facing_direction' in states:
        v = states['minecraft:facing_direction']
        return v if isinstance(v, str) else FACING_FRONT[v]
    if 'facing_direction' in states:
        return FACING_FRONT[states['facing_direction']]
    if 'direction' in states:
        return DIRECTION_FRONT[states['direction']]
    if 'weirdo_direction' in states:
        return DIRECTION_FRONT[states['weirdo_direction']]
    if 'orientation' in states:
        o = states['orientation']
        if o.endswith('_up'):
            return o.split('_')[0]
        return o.split('_')[0]  # down_* / up_* : front hangs off that vertical side
    return None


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
    types = sorted(t for t, e in DB.items() if e.get('faces'))
    if only:
        types = [t for t in types if only in t]

    reqs, meta = [], []
    for t in types:
        for st in state_combos(DB[t]):
            reqs.append({'typeId': t, 'states': st})
            meta.append((t, st))
    infos = ask(reqs)

    wrong_axis, no_front_state, checked = [], 0, 0
    skin_layout = {}   # skin -> {axis: art}
    for (t, st), info in zip(meta, infos):
        if not info or 'skin' not in info:
            continue
        skin_layout.setdefault(info['skin'], {})[info['axis']] = st
        front = expected_front(st)
        if front is None:
            no_front_state += 1
            continue
        checked += 1
        got = AXIS_FRONT.get(info['axis'])
        if got != front:
            wrong_axis.append((t, {k: v for k, v in st.items()
                                   if k in ('minecraft:cardinal_direction', 'facing_direction',
                                            'minecraft:facing_direction', 'direction',
                                            'weirdo_direction', 'orientation')},
                               front, got, info['axis']))

    print(f'types={len(types)}  state-checks with a known front={checked}  wrong={len(wrong_axis)}')
    seen = {}
    for t, st, want, got, axis in wrong_axis:
        seen.setdefault((t, want, got), []).append((st, axis))
    for (t, want, got), items in sorted(seen.items(), key=lambda kv: (kv[0][0], str(kv[0][1]))):
        st, axis = items[0]
        print(f'  {t:42s} want front on {str(want):6s} got {str(got):6s} axis={axis:2d} n={len(items):3d}  e.g. {st}')

    # C: a skin used at several axes must keep the same material layout, else the
    #    disguise changes its look when the player turns the block.
    print('\n=== C: skins whose art differs across axes (should be none) ===')
    bad = 0
    for skin, axes in sorted(skin_layout.items()):
        arts = {}
        for a in axes:
            v = sb.get((skin, a))
            if v:
                arts[a] = json.dumps({k: (x.get('texture') if isinstance(x, dict) else x)
                                      for k, x in v[1].items() if isinstance(x, dict)}, sort_keys=True)
        uniq = set(arts.values())
        if len(uniq) > 1:
            bad += 1
            if bad <= 12:
                print(f'  skin {skin}: {len(uniq)} distinct layouts across axes {sorted(arts)}')
    print(f'  skins with axis-dependent layout: {bad}')
    return 1 if wrong_axis or bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
