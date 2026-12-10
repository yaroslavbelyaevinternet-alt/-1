"""Generate the per-decoy spawn catalogue for the in-game wall commands.

The wall is a physical, walkable proof sheet: for every vanilla block the pack can
disguise, it places the real original block in every state it has, with the decoy
above it and a labelled barrier on top. Until now the catalogue (`WALL_GROUPS`)
was hand-tuned in `main.js` and mixed all four decoys into one listing, which is
wrong on its face -- the four decoys do not accept the same masks. Coloured glass
is a door-and-trapdoor mask only; shelves and the scaffold have no glass form;
honey and slime are ghost-only.

This builder derives four separate catalogues from the same predicates the script
enforces (`superSkinOk`, `glassSkinOk`, `doorSkinOk`, `trapdoorSkinOk`) and from
the authoritative state lists in `blockdb.json`, so a block can never appear in a
catalogue that would refuse it at runtime.

Output JSON is consumed by `main.js`; regenerating it is part of the release
chain, not a manual edit.

    python tools/build_wall_data.py
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G

HERE = os.path.dirname(os.path.abspath(__file__))
DB = json.load(open(os.path.join(HERE, 'data', 'blockdb.json'), encoding='utf-8'))
OUT = os.path.join(HERE, 'data', 'wall_data.json')

# States that describe the *world's* configuration rather than the block's own
# look: a door's upper half has no independent appearance, and a wall's
# connection flags are decided by its neighbours. Placing them as separate
# exhibits would multiply the wall without showing anything new.
# States that only describe an internal bookkeeping flag and never change what the
# block looks like. Kept out of the exhibit so a wall stays readable: the point is
# one exhibit per *visible* variant, not one per bit.
COSMETIC_STATES = {
    'update_bit', 'persistent_bit', 'powered_bit', 'toggle_bit',
}

HIDDEN_STATES = {
    'minecraft:upper_block_bit',       # door: the top half is placed with the bottom
    'minecraft:connection_north', 'minecraft:connection_south',
    'minecraft:connection_east', 'minecraft:connection_west',
    'minecraft:connection_up', 'minecraft:connection_down',
    'minecraft:in_wall_bit',
    'minecraft:multi_face_direction',  # glow lichen etc: six-way wall attachment
}

# Blocks that cannot be stood on while being built (they fall, or they replace
# themselves). They still get an exhibit, with a barrier underneath.
FALLING = re.compile(r'(^|_)(sand|gravel|concrete_powder|anvil)$|dragon_egg|suspicious_|^minecraft:(water|flowing_water|lava|flowing_lava|fire|soul_fire)$')

MAX_STATES = 24                        # a wall column with more variants than this is split


def skin_pairs():
    src = open(os.path.join(G.BP, 'scripts', 'skin_table.js'), encoding='utf-8').read()
    body = re.search(r'export const SKIN_BY_TYPE = \{(.*?)\n\};', src, re.S).group(1)
    return [(k, int(v)) for k, v in re.findall(r'"([^"]+)"\s*:\s*(\d+)', body)]


def predicates():
    """The four acceptance rules, re-implemented from the script's own literals."""
    src = open(os.path.join(G.BP, 'scripts', 'skin_table.js'), encoding='utf-8').read()
    reserved = set(int(x) for x in re.findall(r'RESERVED_SKINS\s*=\s*\[([^\]]*)\]', src)[0]
                   .replace(' ', '').split(',') if x)
    shelf = set(int(x) for x in re.findall(
        r'\d+', re.search(r'SHELF_SKINS\s*=\s*\[([^\]]*)\]', src).group(1))) if re.search(
        r'SHELF_SKINS\s*=\s*\[', src) else set()
    m = re.search(r'SCAFFOLD_SKIN\s*=\s*(\d+)', src)
    scaffold = int(m.group(1)) if m else -1
    pairs = skin_pairs()
    glass = {s for t, s in pairs if 'glass' in t}

    def normal(skin):
        return skin not in shelf and skin != scaffold

    return {
        'super_block': lambda s: s not in reserved and s not in glass,
        'super_glass': lambda s: s not in reserved and s not in glass and normal(s),
        'super_door': lambda s: s not in reserved,
        # the trapdoor is a thin form like the door, so it carries glass too
        'super_trapdoor': lambda s: s not in reserved and normal(s),
    }, pairs, glass


def dims_of(rec):
    """The state dimensions of a block: [(name, [values...]), ...].

    Storing dimensions instead of every combination keeps the shipped catalogue
    around 150 KB instead of 1.8 MB -- the script expands the product while it
    builds, which costs nothing and matters on phones.
    """
    states = rec.get('states') or {}
    dims = []
    for name, spec in states.items():
        if name in HIDDEN_STATES or name in COSMETIC_STATES:
            continue
        vals = spec.get('values')
        if not vals:
            lo, hi = spec.get('min'), spec.get('max')
            if lo is None:
                continue
            vals = list(range(int(lo), int(hi) + 1))
        dims.append((name, list(vals)))
    return dims


def variants_of(ex):
    n = 1
    for _name, vals in ex['dims']:
        n *= max(1, len(vals))
    return n


def main(argv=None):
    rules, pairs, glass = predicates()
    # type id -> skin, last wins exactly as the JS object does
    skin_of = {}
    for t, s in pairs:
        skin_of[t] = s
    # a skin may serve several type ids (variants); keep them all
    by_skin = {}
    for t, s in pairs:
        by_skin.setdefault(s, []).append(t)

    catalogue = {}
    for decoy, ok in rules.items():
        exhibits = []
        for type_id, skin in sorted(skin_of.items()):
            if not ok(skin):
                continue
            rec = DB.get(type_id)
            if not rec:
                continue
            faces = (rec.get('vanilla') or {}).get('faces') or rec.get('faces') or {}
            if not faces:
                continue          # no art the retail game has: not disguisable
            dims = dims_of(rec)
            variants = 1
            for _n, vals in dims:
                variants *= max(1, len(vals))
            exhibits.append({
                'id': type_id.replace('minecraft:', ''),
                'skin': skin,
                'dims': [[n, vals] for n, vals in dims],
                'falling': bool(FALLING.search(type_id)),
            })
        # stable numbering: the number belongs to the block, not to a variant
        for i, ex in enumerate(exhibits, 1):
            ex['no'] = i
            ex['variants'] = variants_of(ex)
        catalogue[decoy] = exhibits

    data = {
        '_comment': 'generated by tools/build_wall_data.py -- do not edit by hand',
        'max_states': MAX_STATES,
        'catalogue': {k: v for k, v in catalogue.items()},
    }
    json.dump(data, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    # the script cannot import JSON on every platform, so emit a JS module too
    js = os.path.join(G.BP, 'scripts', 'wall_data.js')
    with open(js, 'w', encoding='utf-8') as f:
        f.write('// generated by tools/build_wall_data.py -- do not edit by hand\n')
        f.write('export const WALL_DATA = ')
        json.dump(catalogue, f, ensure_ascii=False, separators=(',', ':'))
        f.write(';\n')
    data['_js'] = js
    print('wrote', OUT)
    print('wrote', os.path.join(G.BP, 'scripts', 'wall_data.js'))
    for decoy, rows in catalogue.items():
        total = sum(r['variants'] for r in rows)
        print('  %-14s blocks %4d   variants %6d' % (decoy, len(rows), total))
    return 0


if __name__ == '__main__':
    sys.exit(main())
