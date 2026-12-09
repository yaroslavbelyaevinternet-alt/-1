"""Set each mask material's render method from the texture it actually uses.

A block's transparency is a property of its art, not of the block it imitates:
`vault_side`, `trial_spawner_side`, every leaf, grate and pane ship pixels with
alpha 0, and drawing them as `opaque` paints those holes as solid colour.

The rule applied here, material by material:
  * alpha only 0 or 255      -> `alpha_test` (holes are cut out, no blending)
  * some alpha strictly between 0 and 255 -> `blend` (translucent)
  * fully opaque             -> keep whatever the pack already uses

Only masks that are too opaque are raised to a cut-out method: a pack choice that
is safe but slightly more expensive (alpha_test on an opaque texture) is left
alone, and blended art is never downgraded.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G
import masklib as M

BLOCK = os.path.join(G.BP, 'blocks', 'super_block.json')


def required(texture):
    """'opaque' | 'alpha_test' | 'blend' | None (unknown texture)."""
    im = M.image(texture)
    if im is None:
        return None
    if im.size[0] > 16 or im.size[1] > 16:
        # flipbook / multi-frame strip: the animated atlas tile decides its own
        # blending, a single-frame alpha reading would be meaningless here.
        return None
    alpha = im.split()[3]
    hist = alpha.histogram()
    zero = hist[0]
    opaque = hist[255]
    partial = sum(hist[1:255])
    if partial > 0:
        return 'blend'
    if zero > 0 and opaque > 0:
        return 'alpha_test'
    if zero > 0 and opaque == 0:
        return 'alpha_test'
    return 'opaque'


RANK = {'opaque': 0, 'alpha_test_single_sided': 1, 'alpha_test': 1,
        'alpha_test_to_opaque': 1, 'alpha_test_single_sided_to_opaque': 1,
        'blend': 2, 'blend_to_opaque': 2, 'double_sided': 0}


def main(argv):
    write = '--check' not in argv
    with open(BLOCK, encoding='utf-8') as f:
        doc = json.load(f)
    blk = doc['minecraft:block']

    fixed = 0
    by_tex = {}
    for p in blk['permutations']:
        mi = p['components'].get('minecraft:material_instances')
        if not isinstance(mi, dict):
            continue
        for slot, v in mi.items():
            if not isinstance(v, dict):
                continue
            tex = v.get('texture')
            need = required(tex) if isinstance(tex, str) else None
            if need is None:
                continue
            got = v.get('render_method', 'opaque')
            if need == 'opaque':
                continue
            if RANK.get(got, 0) >= RANK.get(need, 0):
                continue
            target = 'blend' if need == 'blend' else 'alpha_test_single_sided'
            by_tex.setdefault((tex, got, target), 0)
            by_tex[(tex, got, target)] += 1
            fixed += 1
            if write:
                v['render_method'] = target

    print(f'materials raised to a cut-out/blended method: {fixed}')
    groups = {}
    for (tex, got, target), n in by_tex.items():
        groups.setdefault((got, target), []).append((tex, n))
    for (got, target), items in sorted(groups.items()):
        print(f'  {got} -> {target}: {sum(n for _, n in items)} materials across {len(items)} textures')
        for tex, n in sorted(items)[:8]:
            print(f'      {tex} ({n})')

    if write and fixed:
        with open(BLOCK, 'w', encoding='utf-8') as f:
            json.dump(doc, f, indent=2)
            f.write('\n')
        print(f'wrote {BLOCK}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
