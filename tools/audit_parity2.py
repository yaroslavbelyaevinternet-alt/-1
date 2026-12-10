"""Classify the door-vs-superblock oriented-art discrepancy: rotation, or random?"""
import json
import os
import sys
import collections

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G
import audit_parity as P

OC = G.js_const('ORIENTED_CAMO')
sb = G.sb_art_by_skin_axis()
BASE, S2MAX = 8, 9
STRIDE = BASE * BASE * (S2MAX + 1)

FACES = ('north', 'south', 'east', 'west', 'up', 'down')
HORIZ = ('north', 'south', 'east', 'west')


def face_tex(mi, face, sb_mode=False):
    if sb_mode:
        alias = {'north': 'g_north', 'south': 'g_south', 'east': 'g_east',
                 'west': 'g_west', 'up': 'g_up', 'down': 'g_down'}[face]
        if alias in mi:
            return mi[alias].get('texture')
        if face in mi:
            return mi[face].get('texture')
        if 'g_all' in mi:
            return mi['g_all'].get('texture')
        return None
    if face in mi:
        return mi[face].get('texture')
    if '*' in mi:
        return mi['*'].get('texture')
    if 'side' in mi:
        return mi['side'].get('texture')
    return None


def classify(name):
    table, dom, b, s2, rot = G.effective_art(G.block(name))
    stats = collections.Counter()
    per_skin = {}
    for idx, (skin, axis) in enumerate(OC):
        d = table.get(STRIDE + idx)
        s = sb.get((skin, axis))
        if d is None or s is None:
            stats['missing'] += 1
            continue
        dmi, smi = d[1], s[1]
        dmap = {f: face_tex(dmi, f) for f in FACES}
        smap = {f: face_tex(smi, f, True) for f in FACES}
        if dmap == smap:
            stats['exact'] += 1
            continue
        # only horizontal faces differ? try to find a rotation k (0..3) with
        # door(face) == sb(rot^k(face)) over the horizontal ring
        ring = ['north', 'east', 'south', 'west']
        found = None
        for k in range(4):
            ok = True
            for i, f in enumerate(ring):
                if dmap[f] != smap[ring[(i + k) % 4]]:
                    ok = False
                    break
            if ok and all(dmap[x] == smap[x] for x in ('up', 'down')):
                found = k
                break
        if found is not None:
            stats['rot%d' % found] += 1
        else:
            stats['other'] += 1
            per_skin.setdefault(skin, []).append((axis, dmap, smap))
    print('==', name, dict(stats))
    return stats, per_skin


if __name__ == '__main__':
    for n in ('super_door', 'super_trapdoor', 'super_glass'):
        st, per = classify(n)
        # show a couple of 'other' cases
        for skin in list(per)[:2]:
            axis, d, s = per[skin][0]
            print('   skin', skin, 'axis', axis)
            for f in FACES:
                if d[f] != s[f]:
                    print('       ', f, 'door=', d[f], 'sb=', s[f])
