"""Per-block mask audit.

For every vanilla block the pack claims to disguise, this walks the block's real
state space (values taken from vanilladata's block_properties), asks the pack's
own describeBlock() which (skin, axis) it picks, and then compares the resulting
art against blocks.json for that exact permutation.

That answers the question the earlier face-name comparison could not: art is
only wrong if, for the block's *actual current state*, the pack paints a face
with a texture blocks.json does not put there.
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G

DB = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'blockdb.json')))
HORIZ = ['north', 'east', 'south', 'west']
AXIS_FRONT = {0: 'north', 3: 'west', 4: 'south', 5: 'east'}


def state_combos(entry, limit=64):
    """Yield the block's state dicts (all values, capped for huge state spaces)."""
    states = entry.get('states') or {}
    if not states:
        yield {}
        return
    import itertools
    names = list(states)
    vals = [[v for v in states[n]['values']] for n in names]
    total = 1
    for v in vals:
        total *= len(v)
    if total <= limit:
        for combo in itertools.product(*vals):
            yield dict(zip(names, combo))
    else:
        # sample: defaults plus one-at-a-time deviations
        yield dict(zip(names, [v[0] for v in vals]))
        for i, n in enumerate(names):
            for v in vals[i][1:]:
                d = dict(zip(names, [x[0] for x in vals]))
                d[n] = v
                yield d


def ask(requests):
    p = subprocess.run(['node', os.path.join(G.ROOT, 'tools', 'harness', 'describe.mjs')],
                       input=json.dumps(requests), capture_output=True, text=True, cwd=G.ROOT)
    if p.returncode != 0:
        raise RuntimeError(p.stderr[-2000:])
    return json.loads(p.stdout)


def art_for(skin, axis):
    sb = G.sb_art_by_skin_axis()
    return sb.get((skin, axis))


def main():
    types = [t for t, e in DB.items() if e.get('faces') and e.get('properties')]
    types.sort()
    reqs, meta = [], []
    for t in types:
        e = DB[t]
        for st in state_combos(e):
            reqs.append({'typeId': t, 'states': st})
            meta.append((t, st))
    print(f'probing {len(reqs)} permutations across {len(types)} blocks')
    infos = ask(reqs)

    sb = G.sb_art_by_skin_axis()
    problems, unoriented, ok = [], 0, 0
    for (t, st), info in zip(meta, infos):
        e = DB[t]
        faces = e['faces']
        horiz = [faces.get(f) for f in HORIZ]
        if len({x for x in horiz if x}) <= 1:
            unoriented += 1
            continue
        if not info or 'skin' not in info:
            problems.append((t, st, 'no disguise', None))
            continue
        art = sb.get((info['skin'], info['axis']))
        if art is None:
            problems.append((t, st, 'no art at (skin,axis)', (info['skin'], info['axis'])))
            continue
        art = art[1]
        # Which world face carries the vanilla front texture, after rotation?
        counts = {}
        for x in horiz:
            if x:
                counts[x] = counts.get(x, 0) + 1
        side = max(counts, key=counts.get)
        fronts = [(f, faces[f]) for f in HORIZ if faces[f] and faces[f] != side]
        if not fronts:
            unoriented += 1
            continue
        front_tex = fronts[0][1]
        painted = [f for f in ('north', 'east', 'south', 'west', 'up', 'down')
                   if isinstance(art.get(f), dict) and art[f].get('texture') == front_tex]
        if not painted:
            problems.append((t, st, 'front texture not painted anywhere', {'front': front_tex, 'art': art}))
            continue
        # The pack promises: front leaf named by `axis`.
        want = AXIS_FRONT.get(info['axis'])
        if want and want not in painted:
            problems.append((t, st, 'front texture on wrong face',
                             {'axis': info['axis'], 'want': want, 'painted': painted}))
        else:
            ok += 1

    print(f'\nok={ok} unoriented/plain={unoriented} problems={len(problems)}')
    seen = {}
    for t, st, kind, detail in problems:
        seen.setdefault((t, kind), []).append((st, detail))
    print(f'distinct problem groups: {len(seen)}')
    for (t, kind), items in sorted(seen.items())[:40]:
        st, detail = items[0]
        print(f'  {t:44s} {kind:38s} n={len(items):3d}  e.g. {st} {detail}')
    return problems


if __name__ == '__main__':
    main()
