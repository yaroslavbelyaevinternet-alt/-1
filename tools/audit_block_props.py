"""Per-block conformance audit, material by material.

Vanilla encodes three visual properties that are easy to lose when a block is
re-drawn as a custom block, and all three live on the *material instance*, not on
a block component:

  ambient_occlusion  (number)   how strongly AO darkens this face
  isotropic          (bool)     randomise this face's UVs; for a uniform face
                                (clay, glowstone) or an orientation-free one
                                (soil top, log end, leaf top) vanilla asks for it
  render_method     (string)    opaque / blend / alpha_test / alpha_test_single_sided

blocks.json states the first two per block (isotropic may be `true` or a per-face
map), so the audit resolves them per world face, carries them through the pack's
own geometry + axis rotation, and compares material slot by material slot.
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G
from verify_faces import FACES, apply_rot, ax_to_rot, expand_art, face_maps

HERE = os.path.dirname(os.path.abspath(__file__))
DB = json.load(open(os.path.join(HERE, 'data', 'blockdb.json')))


def want_isotropic(rec):
    iso = rec.get('isotropic')
    if iso is True:
        return set(FACES)
    if isinstance(iso, dict):
        return {f for f, v in iso.items() if v}
    return set()


def want_ao(rec):
    v = rec.get('ambient_occlusion_exponent')
    return 1.0 if v is None else float(v)


def state_combos(entry, cap=64):
    import itertools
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
        raise RuntimeError(p.stderr[-2000:])
    return json.loads(p.stdout)


def art_table():
    """(skin, axis) -> (material_instances, geometry identifier, sound)."""
    blk = G.block('super_block')
    dom = G.dom_of(blk)
    order = ['gg:s2', 'gg:s1', 'gg:s0', 'gg:axis']
    out = {}
    for p in blk['permutations']:
        c = p['components']
        if 'minecraft:material_instances' not in c:
            continue
        g = c.get('minecraft:geometry')
        geom = g if isinstance(g, str) else (g or {}).get('identifier')
        for env in G.expand(p['condition'], dom, order):
            out[(G.skin_of(env), env['gg:axis'])] = {
                'mi': c['minecraft:material_instances'],
                'geom': geom,
                'sound': (c.get('minecraft:sound') or {}).get('sound'),
            }
    return out


def faces_by_slot(mi, geom):
    """geometry/world face -> the material slot that actually paints it.

    A slot only owns the faces that resolve to it. Once a disguise carries an
    explicit `up` slot, the `*` slot no longer paints the top, so it must not be
    judged as if it did.
    """
    fm = face_maps().get(geom, {}) if isinstance(geom, str) else {}
    out = {}
    for f in FACES:
        key = fm.get(f, f)
        if key in mi:
            out[f] = key
        elif f in mi:
            out[f] = f
        elif '*' in mi:
            out[f] = '*'
        else:
            out[f] = key
    return out


def main():
    art = art_table()
    sb = G.sb_art_by_skin_axis()
    rots = ax_to_rot()
    types = sorted(t for t, e in DB.items() if e.get('vanilla') and e['vanilla'].get('faces'))

    reqs, meta = [], []
    for t in types:
        for st in state_combos(DB[t], cap=24):
            reqs.append({'typeId': t, 'states': st})
            meta.append(t)
    infos = ask(reqs)

    per_block = {}
    seen = set()
    for t, info in zip(meta, infos):
        if not info or 'skin' not in info:
            continue
        key = (info['skin'], info['axis'])
        if key in seen:
            continue
        seen.add(key)
        a = art.get(key)
        if a is None:
            continue
        rec = DB[t]['vanilla']
        rot = rots.get(info['axis'], (0, 0, 0))
        iso_want = want_isotropic(rec)
        ao_want = want_ao(rec)

        d = per_block.setdefault(t, {'iso_missing': set(), 'iso_extra': set(), 'ao_bad': set()})
        owner = faces_by_slot(a['mi'], a['geom'])
        slots = {}
        for f, slot in owner.items():
            slots.setdefault(slot, set()).add(apply_rot(f, rot))
        for slot, faces in slots.items():
            props = a['mi'].get(slot)
            if not isinstance(props, dict):
                continue
            iso_got = bool(props.get('isotropic'))
            iso_need = bool(faces & iso_want)
            if iso_need and not iso_got:
                d['iso_missing'].add(slot)
            elif iso_got and not iso_need:
                d['iso_extra'].add(slot)
            ao_got = props.get('ambient_occlusion', 1)
            if isinstance(ao_got, bool):
                ao_got = 1.0 if ao_got else 0.0
            if abs(float(ao_got) - ao_want) > 1e-6:
                d['ao_bad'].add((slot, ao_want, ao_got))

    bad = {t: d for t, d in per_block.items()
           if d['iso_missing'] or d['iso_extra'] or d['ao_bad']}
    print(f'blocks audited: {len(per_block)}   with material-property deviations: {len(bad)}')
    for kind in ('iso_missing', 'iso_extra', 'ao_bad'):
        print(f'  {kind:12s} blocks: {sum(1 for d in per_block.values() if d[kind])}')
    print()
    for t in sorted(bad)[:45]:
        d = bad[t]
        bits = []
        if d['iso_missing']:
            bits.append(f'isotropic missing on {sorted(d["iso_missing"])[:2]}')
        if d['iso_extra']:
            bits.append(f'isotropic extra on {sorted(d["iso_extra"])[:2]}')
        if d['ao_bad']:
            bits.append(f'ao {sorted(d["ao_bad"])[:1]}')
        print(f'  {t:38s} ' + '; '.join(bits))
    out = os.path.join(HERE, '..', 'release', 'block_props.json')
    with open(out, 'w', encoding='utf-8') as f:
        json.dump({t: {k: sorted(map(str, v)) for k, v in d.items()} for t, d in per_block.items()},
                  f, indent=1, sort_keys=True)
    return bad


if __name__ == '__main__':
    main()
