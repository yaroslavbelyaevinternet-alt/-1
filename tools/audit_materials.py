"""Compare each disguise skin's material flags with the vanilla block it imitates."""
import json
import os
import re
import sys
import collections

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G

FACES = ('north', 'south', 'east', 'west', 'up', 'down')


def vanilla_blocks_json():
    return G.load_jsonc(os.path.join(G.VANILLA, 'resource_pack', 'blocks.json'))


def vanilla_skin_map():
    """skin id -> vanilla short block name, derived from the pack's own table + vanilla data."""
    df = G.RP + '/textures/terrain_texture.json'
    tt = G.load_jsonc(df)['texture_data']
    vb = vanilla_blocks_json()
    table = G.js_eval()['constants']['SKIN_BY_TYPE']
    skin_to_types = collections.defaultdict(list)
    for t, s in table.items():
        skin_to_types[s].append(t)
    return skin_to_types, vb, tt


def tex_of(atlas, name):
    v = atlas.get(name)
    if not v:
        return None
    t = v['textures']
    if isinstance(t, str):
        return os.path.splitext(os.path.basename(t))[0]
    return os.path.splitext(os.path.basename(t[0] if isinstance(t[0], str) else t[0]['path']))[0]


def vanilla_faces(vb, short):
    d = vb.get(short)
    if not d:
        return None, None
    t = d.get('textures')
    if isinstance(t, str):
        return {f: t for f in FACES}, d
    if isinstance(t, dict):
        out = {}
        for f in FACES:
            out[f] = t.get(f) or t.get('side') or t.get('*')
        return out, d
    return None, d


def main():
    sb = G.sb_art_by_skin_axis()
    tex2skin = {}
    for skin, axis in sb:
        pass
    skin_to_types, vb, tt = vanilla_skin_map()

    # map (face-texture, skin) from the pack's own material_instances
    pack = {}
    for (skin, axis), (pi, mi) in sb.items():
        if axis != 0:
            continue
        pack[skin] = mi

    # figure out the vanilla block short-name for each skin by matching its multi-face textures
    iso_missing, ao_missing, tint_missing, unmatched = [], [], [], []
    for skin, mi in sorted(pack.items()):
        # build the pack's face->texture map using the pack's own convention
        faces = {}
        for f in FACES:
            v = mi.get(f) or mi.get('*') or mi.get('g_' + f) or mi.get('side')
            faces[f] = (v or {}).get('texture')
        cands = []
        for t in skin_to_types.get(skin, []):
            short = t.split(':', 1)[1]
            short = re.sub(r'_(double_slab|slab|stairs)$', '', short)
            vf, vdef = vanilla_faces(vb, short)
            if vf is None:
                continue
            ok = sum(1 for f in FACES if tex_of(tt, vf[f] or '') == tex_of(tt, faces[f] or '') if faces[f])
            if ok >= 4:
                cands.append((ok, short, vdef))
        if not cands:
            continue
        cands.sort(reverse=True, key=lambda x: x[0])
        _, short, vdef = cands[0]
        # isotropic
        viso = vdef.get('isotropic')
        if viso:
            want = set(f for f, on in (viso.items() if isinstance(viso, dict) else [(f, True) for f in ('up', 'down')]) if on)
            star = (mi.get('*') or {})
            have = set(f for f in FACES
                       if (mi.get(f) or {}).get('isotropic') or star.get('isotropic'))
            miss = want - have
            if miss:
                iso_missing.append((skin, short, sorted(miss)))
        vao = vdef.get('ambient_occlusion_exponent')
        if vao is not None:
            pao = None
            for f in FACES:
                v = mi.get(f) or {}
                if v.get('ambient_occlusion') is not None:
                    pao = v['ambient_occlusion']
                    break
            if pao is None:
                pao = (mi.get('*') or {}).get('ambient_occlusion')
            if pao is None:
                ao_missing.append((skin, short, vao))
    print('isotropic missing:', len(iso_missing))
    for x in iso_missing[:25]:
        print('   skin %-4d %-28s missing faces %s' % x)
    print('\nambient_occlusion_exponent missing:', len(ao_missing))
    for x in ao_missing[:25]:
        print('   skin %-4d %-28s vanilla exponent %s' % x)


if __name__ == '__main__':
    main()
