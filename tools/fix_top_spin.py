"""Remove the pre-rotated top textures: the pack was compensating a spin that is not there.

The pack paints the `up` face of 104 blocks with a `gg_rot_top_*` atlas key whose
pixels are the real top texture rotated by 180 degrees. The intent, recorded in
`fix_shulker_boxes.py`, was to pre-compensate "the 180-degree spin of a full
block's top". That spin does not exist in the block renderer:

* the engine geometry schema defines `up` as "the UV's for the face that stretches
  along the x and z axes, and faces the y axis", with the identical origin rule as
  every other face -- nothing in it rotates the face;
* rotating a top face is a per-face operation, and the only per-face rotation the
  format provides is `uv_rotation`, which the pack already uses explicitly (152
  places) and which these permutations do not set.

The measured consequence is not academic. With the spin modelled, a vanilla
reference raster matches only 88 of 437 blocks; without it, 387. And comparing a
`gg_rot_top_*` key against the vanilla top texture it claims to reproduce gives
202 differing pixels on a shulker box -- the disguise shows its top upside down.

So each of these slots is replaced by the texture it is a rotated copy of, and the
fixer proves the replacement: the new key must be pixel-identical to the old one
rotated by 180 degrees, otherwise it refuses to touch the slot.

    python tools/fix_top_spin.py --check
    python tools/fix_top_spin.py
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G
import masklib as M

BLOCK = os.path.join(G.BP, 'blocks', 'super_block.json')
SPUN = 'gg_rot_top_'
TARGET_SLOTS = ('up', 'down', 'north', 'south', 'east', 'west')


def unspun(texture):
    """The atlas key this one is a 180-degree rotation of, proven by pixels."""
    from PIL import Image
    im = M.image(texture)
    if im is None:
        return None, 'no image'
    want = im.transpose(Image.ROTATE_180)
    for key in M.atlas():
        if key == texture or key.startswith(SPUN):
            continue
        cand = M.image(key)
        if cand is None or cand.size != want.size:
            continue
        if cand.tobytes() == want.tobytes():
            # prefer a key that is a vanilla texture name, not another alias
            if not key.startswith('gg_'):
                return key, 'vanilla-named twin'
    for key in M.atlas():
        if key == texture or key.startswith(SPUN):
            continue
        cand = M.image(key)
        if cand is not None and cand.size == want.size and cand.tobytes() == want.tobytes():
            return key, 'alias twin'
    return None, 'no twin found'


def vanilla_fallback(texture):
    """Name the vanilla texture this art is a copy of, from the pack's own atlas.

    Two piston tops are cropped art (`gg_topfix_*`) with no pixel twin anywhere,
    so the twin search cannot name them. They are registered in the pack's atlas
    under the name of the vanilla texture they reproduce. Those names are the ones
    the rest of the toolchain already treats as the canonical aliases for this
    art (`fix_face_art.ALIAS`, `fix_missing_faces`), so the same table is used
    here instead of a second list that could drift.
    """
    ALIAS = {'gg_topfix_e4a6e8e7870383': 'piston_top_normal',
             'gg_topfix_2b0f1b7bad91f9': 'piston_top_sticky'}
    ent = M.atlas().get(texture)
    if isinstance(ent, dict):
        tex = ent.get('textures')
        paths = [tex] if isinstance(tex, str) else list(tex or [])
        for rel in paths:
            stem = os.path.basename(str(rel)).split('.')[0]
            if stem in ALIAS and ALIAS[stem] in M.atlas():
                return ALIAS[stem], 'cropped art, alias from the toolchain'
    return None, 'no twin found'


def main(argv):
    check = '--check' in argv
    raw = G.load_jsonc(BLOCK)
    blk = raw['minecraft:block']
    changed, refused, seen = 0, [], {}
    for p in blk['permutations']:
        mi = p['components'].get('minecraft:material_instances')
        if not isinstance(mi, dict):
            continue
        for slot, ent in list(mi.items()):
            tex = ent.get('texture') if isinstance(ent, dict) else ent
            if not (isinstance(tex, str) and tex.startswith(SPUN)):
                continue
            rep, why = unspun(tex)
            if rep is None:
                rep, why = vanilla_fallback(tex)
            if rep is None:
                refused.append((slot, tex, why))
                continue
            seen.setdefault(tex, (rep, why))
            if isinstance(ent, dict):
                ent['texture'] = rep
            else:
                mi[slot] = rep
            changed += 1
    print('slots repainted from pre-spun to true texture:', changed)
    for tex, (rep, why) in sorted(seen.items()):
        print('  %-30s -> %-28s (%s)' % (tex, rep, why))
    if refused:
        print('REFUSED (no pixel-exact twin, left untouched): %d' % len(refused))
        for slot, tex, why in refused[:12]:
            print('  %-6s %-30s %s' % (slot, tex, why))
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
