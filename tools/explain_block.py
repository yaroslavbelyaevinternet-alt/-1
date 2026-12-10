"""Explain the mask of one block, state by state.

Prints, for every state of the block: what the pack's describeBlock() returns,
which art it selects, and the resulting face->texture map in WORLD space after
the axis transformation, next to what blocks.json expects.

This is the per-block workhorse behind the audit and the report.
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G
import masklib as M
from verify_masks import FACES, ax_to_rot, world_art, state_combos

DB = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'blockdb.json')))


def explain(type_id, verbose=True):
    entry = DB.get(type_id)
    if not entry:
        print('unknown block', type_id)
        return
    sb = G.sb_art_by_skin_axis()
    rots = ax_to_rot()
    combos = state_combos(entry)
    reqs = [{'typeId': type_id, 'states': c} for c in combos]
    p = subprocess.run(['node', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'harness', 'describe.mjs')],
                       input=json.dumps(reqs), capture_output=True, text=True, cwd=G.ROOT)
    if p.returncode != 0:
        raise RuntimeError(p.stderr[-2000:])
    infos = json.loads(p.stdout)

    print(f'=== {type_id}')
    print('properties:', entry.get('properties'))
    print('vanilla faces:', json.dumps(entry.get('faces')))
    print()
    bad_total = 0
    for st, info in zip(combos, infos):
        if not info or 'skin' not in info:
            continue
        key = (info['skin'], info['axis'])
        art = sb.get(key)
        rot = rots.get(info['axis'], (0, 0, 0))
        want = entry.get('faces') or {}
        if not art:
            print(f'  {json.dumps(st)} -> skin={info["skin"]} axis={info["axis"]} NO ART')
            continue
        got = world_art(art[1], rot)
        diffs = [f for f in FACES if want.get(f) and got.get(f) and not M.same(want[f], got[f])]
        bad_total += len(diffs)
        flag = 'OK ' if not diffs else 'BAD'
        print(f'  {flag} {json.dumps(st)} axis={info["axis"]} rot={rot} skin={info["skin"]}')
        if diffs and verbose:
            for f in FACES:
                w, g = want.get(f), got.get(f)
                mark = '   ' if (not w or not g or M.same(w, g)) else '>> '
                print(f'      {mark}{f:6s} vanilla={str(w):30s} pack={str(g)}')
    print(f'\n  mismatched faces total: {bad_total}')


if __name__ == '__main__':
    for t in sys.argv[1:]:
        explain(t if t.startswith('minecraft:') else 'minecraft:' + t)
