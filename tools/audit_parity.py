"""Compare door/trapdoor/glass oriented-camo art against gg:super_block art."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G
import masklib as M

SB_SLOT = {'g_north': 'north', 'g_south': 'south', 'g_east': 'east',
           'g_west': 'west', 'g_up': 'up', 'g_down': 'down'}


def spin_token(key):
    """Canonical picture identity, blind to the engine's 180 degree top spin.

    The pack ships gg_rot_top_* twins for the art it wants on a block's top face
    because the engine spins that face; comparing atlas *names* would report every
    such face as a mismatch between the door art and the super-block art.
    """
    if not key:
        return None
    tok = M.canon(key)
    im = M.image(key)
    if im is None:
        return tok
    from PIL import Image
    return min(tok, ('px', im.transpose(Image.ROTATE_180).tobytes()))


def norm(mi, sb=False):
    out = {}
    for slot, v in mi.items():
        slot = SB_SLOT.get(slot, slot) if sb else slot
        out[slot] = (v.get('texture'), v.get('render_method'),
                     v.get('face_dimming', True), v.get('ambient_occlusion', 1.0),
                     v.get('isotropic', False))
    return out


def resolve(mi, face, sb=False):
    """Face texture honouring '*', 'side', concrete face, and the g_* aliases."""
    keys = [face] if not sb else [SB_SLOT.get('g_' + face, face), face]
    for k in keys:
        if k in mi:
            return k, mi[k]
    for k in (('*',) if not sb else ('*', 'g_all')):
        if k in mi:
            return k, mi[k]
    if 'side' in mi:
        return 'side', mi['side']
    return None, None


def main():
    OC = G.js_const('ORIENTED_CAMO')
    sb = G.sb_art_by_skin_axis()
    base = 8
    s2max = 9
    stride = base * base * (s2max + 1)
    print('ORIENTED_CAMO entries:', len(OC))
    results = {}
    for name in ['super_door', 'super_trapdoor', 'super_glass']:
        table, dom, b, s2, rot = G.effective_art(G.block(name))
        diffs = []
        missing = 0
        for idx, (skin, axis) in enumerate(OC):
            raw = stride + idx          # camo_rot == 1
            d = table.get(raw)
            s = sb.get((skin, axis))
            if d is None:
                missing += 1
                continue
            if s is None:
                diffs.append((idx, skin, axis, 'sb-missing'))
                continue
            dm = norm(d[1])
            sm = norm(s[1], sb=True)
            bad = []
            for face in ('north', 'south', 'east', 'west', 'up', 'down'):
                _, dv = resolve(dm, face)
                _, sv = resolve(sm, face, sb=True)
                if (spin_token(dv[0]) if dv else None) != (spin_token(sv[0]) if sv else None) or \
                        (dv[1:] if dv else None) != (sv[1:] if sv else None):
                    bad.append((face, dv, sv))
            if bad:
                diffs.append((idx, skin, axis, bad))
        results[name] = (diffs, missing)
        print('\n==', name, 'missing art perms for oriented slots:', missing,
              'visual mismatches:', len(diffs))
        for d in diffs[:12]:
            print('   ', d[0], 'skin', d[1], 'axis', d[2])
            if isinstance(d[3], list):
                for face, dv, sv in d[3]:
                    print('        ', face, 'door=', dv, ' sb=', sv)
    return results


if __name__ == '__main__':
    main()
