"""Give every block the material properties vanilla actually asks for.

Two properties are decided per block in blocks.json and are lost when a block is
re-drawn as a custom block:

  isotropic          `true` (every face) or {"up": .., "down": ..}. Vanilla asks
                     for it on faces that carry no orientation: leaf tops, soil
                     tops, log ends, uniform blocks like clay and glowstone.
                     Without it those faces show a fixed UV rotation while the
                     real block randomises it, so a large field of the disguise
                     reveals a repeated pattern the original never shows.
  ambient_occlusion  an exponent per material (leaves 0.8, sand 0.55,
                     obsidian 2.0, ...). Without it foliage shades like stone.

Because isotropic is a material property, applying it to the `*` slot of a grass
or log disguise would wrongly randomise the side faces too. The fix therefore
adds explicit `up` / `down` slots that carry the same texture and properties as
`*` plus `isotropic`, which is exactly the per-face split vanilla describes.

Every change is applied to the axis-rotated layout, so the earlier top/bottom
rotation work is preserved.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G
from verify_faces import FACES, apply_rot, ax_to_rot, expand_art, face_maps

BLOCK = os.path.join(G.BP, 'blocks', 'super_block.json')
DB = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'blockdb.json')))
ROLE_KEYS = {'*', 'up', 'down', 'north', 'south', 'east', 'west'}


def role_geometry(geom):
    if not isinstance(geom, str) or geom == 'minecraft:geometry.full_block':
        return True
    fm = face_maps().get(geom)
    if not fm:
        return True
    return set(fm.values()) <= ROLE_KEYS


def want_iso(rec):
    iso = rec.get('isotropic')
    if iso is True:
        return set(FACES)
    if isinstance(iso, dict):
        return {f for f, v in iso.items() if v}
    return set()


def want_ao(rec):
    """Ambient occlusion the block asks for; `None` when it names no exponent.

    Vanilla's default is 1.0, so a pack that writes an explicit 0 on such a block
    is not expressing anything -- it flat-shades a block vanilla shades. The
    caller treats "block names nothing" as "leave whatever is there alone" and
    only removes a value that conflicts with the 1.0 default (see main()).
    """
    v = rec.get('ambient_occlusion_exponent')
    return None if v is None else float(v)


def vanilla_rec(skin, skin_types):
    """Vanilla entry for a skin, looking through slab/stairs/double-slab aliases.

    A skin is often registered against the derived block (`nether_brick_double_slab`)
    whose blocks.json entry says nothing about the material, while the block it
    imitates (`nether_brick`) does. Without this the exponent vanilla declares is
    never applied.
    """
    import re as _re
    cands = []
    for t in skin_types.get(skin, []):
        cands.append(t)
        cands.append('minecraft:' + _re.sub(r'_(double_slab|slab|stairs)$', '',
                                            t.split(':', 1)[1]))
    best = None
    for t in cands:
        rec = (DB.get(t) or {}).get('vanilla')
        if not rec:
            continue
        # a derived block (`nether_brick_double_slab`) often carries no material
        # data at all, so prefer the candidate that actually declares something
        score = (rec.get('ambient_occlusion_exponent') is not None,
                 bool(rec.get('isotropic')))
        if best is None or score > best[0]:
            best = (score, t, rec)
    if best is None:
        return None, None
    return best[1], best[2]


def main(argv):
    write = '--check' not in argv
    with open(BLOCK, encoding='utf-8') as f:
        doc = json.load(f)
    blk = doc['minecraft:block']
    rots = ax_to_rot()

    # skin -> block type (a skin may serve several blocks; they agree on props)
    skin_types = {}
    for t, e in DB.items():
        pass
    src = G.js_eval()['constants']['SKIN_BY_TYPE']
    for t, s in src.items():
        skin_types.setdefault(s, []).append(t)

    dom = G.dom_of(blk)
    order = ['gg:s2', 'gg:s1', 'gg:s0', 'gg:axis']
    touched = 0
    report = {}
    for i, p in enumerate(blk['permutations']):
        comp = p['components']
        mi = comp.get('minecraft:material_instances')
        if mi is None:
            continue
        g = comp.get('minecraft:geometry')
        geom = g if isinstance(g, str) else (g or {}).get('identifier')
        if not role_geometry(geom):
            continue
        # which skin does this permutation serve?
        skins = set()
        for env in G.expand(p['condition'], dom, order):
            skins.add(G.skin_of(env))
        if len(skins) != 1:
            continue
        skin = skins.pop()
        cand, rec = vanilla_rec(skin, skin_types)
        if rec is None:
            continue
        cands = [cand]
        iso = want_iso(rec)
        ao = want_ao(rec)
        # when the block names no exponent, an explicitly written value is only
        # wrong if it contradicts vanilla's default of 1.0
        explicit_off = ao is None and any(
            isinstance(v, dict) and v.get('ambient_occlusion') not in (None, 1.0)
            for v in mi.values())
        if not iso and ao is None and not explicit_off:
            continue

        # rebuild the material map face by face, keeping textures and render method
        by_face = expand_art(mi, geom)
        proto = {k: v for k, v in mi.items() if isinstance(v, dict)}
        star = proto.get('*', {'render_method': 'opaque'})
        new = {}
        changed = False
        for face in FACES:
            base = dict(proto.get(face, star))
            tex = by_face.get(face)
            if tex is not None:
                base['texture'] = tex
            if ao is not None:
                if abs(float(base.get('ambient_occlusion', 1) or 0) - ao) > 1e-6:
                    changed = True
                base['ambient_occlusion'] = ao
            elif explicit_off and base.get('ambient_occlusion') not in (None, 1.0):
                # 1.0 is the engine default, so drop the key instead of writing it
                changed = True
                base.pop('ambient_occlusion', None)
            if face in iso:
                if not base.get('isotropic'):
                    changed = True
                base['isotropic'] = True
            new[face] = base

        # keep `*` only if it still adds something the four sides need; the sides
        # can all be served by `*` when they share one texture and no overrides
        side_props = {f: new[f] for f in ('north', 'east', 'south', 'west')}
        same_sides = len({json.dumps(v, sort_keys=True) for v in side_props.values()}) == 1
        out = {}
        if same_sides:
            out['*'] = side_props['north']
        else:
            out.update(side_props)
        # emit up/down only when they say something `*` does not; a redundant
        # slot is not wrong, but it doubles the file for no reason
        star_dir = out.get('*')
        for face in ('up', 'down'):
            if star_dir is not None and json.dumps(new[face], sort_keys=True) == \
                    json.dumps(star_dir, sort_keys=True):
                continue
            out[face] = new[face]

        if not changed and json.dumps(out, sort_keys=True) == json.dumps(mi, sort_keys=True):
            continue
        report.setdefault(cands[0], 0)
        report[cands[0]] += 1
        touched += 1
        if write:
            comp['minecraft:material_instances'] = out

    print(f'permutations to rewrite: {touched}  across {len(report)} blocks')
    for t in sorted(report)[:12]:
        print(f'  {t:38s} {report[t]} permutations')

    if write and touched:
        with open(BLOCK, 'w', encoding='utf-8') as f:
            json.dump(doc, f, indent=2)
            f.write('\n')
        print(f'wrote {BLOCK}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
