"""Enrich tools/data/blockdb.json with authoritative vanilla state value lists.

Source of truth (ships with the game build we target, v1.26.70.3):
  metadata/vanilladata_modules/mojang-blocks.json -> "block_properties"

That module lists every vanilla block state and *every* legal value, keyed by the
bare state name (e.g. "facing_direction"), so it is the reference we resolve the
per-block `properties` arrays in blockdb.json against.

The docs' generic tables only give the *order* of named values
(facing_direction 0=down..5=east, direction 0=south..3=east); the module gives the
exact set, which is what we need for per-block masking decisions.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G

VDATA = os.path.join(G.VANILLA, 'metadata', 'vanilladata_modules', 'mojang-blocks.json')
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'blockdb.json')


def value_list(entry):
    """Normalise one block_properties entry into a plain list of values."""
    out = []
    for v in entry['values']:
        val = v['value']
        if isinstance(val, dict):
            # integer range expressed as {"min":..,"max":..}
            out.extend(range(val['min'], val['max'] + 1))
        else:
            out.append(val)
    return out


def main():
    with open(VDATA, encoding='utf-8') as f:
        props = json.load(f)['block_properties']
    catalog = {p['name']: {'type': p['type'], 'values': value_list(p)} for p in props}

    with open(DB, encoding='utf-8') as f:
        db = json.load(f)

    missing, filled = set(), 0
    for ident, e in db.items():
        states = {}
        for name in e.get('properties', []):
            if name in catalog:
                states[name] = catalog[name]
            else:
                missing.add(name)
        e['states'] = states
        if states:
            filled += 1

    with open(DB, 'w', encoding='utf-8') as f:
        json.dump(db, f, indent=1, sort_keys=True)

    print(f'catalog states: {len(catalog)}')
    print(f'blocks with resolved state values: {filled}/{len(db)}')
    print(f'unresolved state names ({len(missing)}): {sorted(missing)}')
    for name in ('facing_direction', 'direction', 'minecraft:cardinal_direction',
                 'weirdo_direction', 'upside_down_bit', 'open_bit', 'bloom'):
        if name in catalog:
            print(f'  {name:32s} {catalog[name]}')


if __name__ == '__main__':
    main()
