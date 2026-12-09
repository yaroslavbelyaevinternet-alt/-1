"""Authoritative per-block reference: every visual property vanilla demands.

The pack only had `faces` and `sound`. But blocks.json also attaches, per block:

  sound                       material sound (footsteps / break)
  isotropic                   whether a face is shaded as a point of view free
                              surface: true, or {"up": .., "down": ..}
  carried_textures            the texture the item / held form uses
  ambient_occlusion_exponent  how strongly AO darkens the block

Each of those is a per-block decision, so this script records them all, resolved
to explicit face maps, and keeps the vanilla `side` pseudo-face separate from the
four horizontals (azalea really does differ between them).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'blockdb.json')
FACES = ['north', 'east', 'south', 'west', 'up', 'down']


def resolve_faces(textures):
    """blocks.json `textures` -> explicit {face: texture} (None if not a face map)."""
    if isinstance(textures, str):
        return {f: textures for f in FACES} | {'_uniform': True}
    if isinstance(textures, list):
        return None
    if not isinstance(textures, dict):
        return None
    side = textures.get('side')
    out = {}
    for f in FACES:
        v = textures.get(f)
        if v is None and f in ('north', 'east', 'south', 'west'):
            v = side
        out[f] = v
    if textures.get('side') is not None:
        out['_side'] = textures['side']
    return out


def main():
    with open(DB, encoding='utf-8') as f:
        db = json.load(f)
    vb = G.load_jsonc(os.path.join(G.VANILLA, 'resource_pack', 'blocks.json'))

    stats = {'sound': 0, 'isotropic': 0, 'carried': 0, 'ao': 0, 'facemaps': 0}
    for ident, entry in db.items():
        short = entry.get('short')
        if not short:
            continue
        v = vb.get(short)
        if not isinstance(v, dict):
            entry['vanilla'] = None
            continue
        faces = resolve_faces(v.get('textures'))
        rec = {
            'sound': v.get('sound'),
            'isotropic': v.get('isotropic'),
            'carried_textures': v.get('carried_textures'),
            'ambient_occlusion_exponent': v.get('ambient_occlusion_exponent'),
            'faces': None if faces is None else {k: val for k, val in faces.items()},
        }
        entry['vanilla'] = rec
        if rec['sound']:
            stats['sound'] += 1
        if rec['isotropic'] is not None:
            stats['isotropic'] += 1
        if rec['carried_textures'] is not None:
            stats['carried'] += 1
        if rec['ambient_occlusion_exponent'] is not None:
            stats['ao'] += 1
        if rec['faces'] is not None:
            stats['facemaps'] += 1

    with open(DB, 'w', encoding='utf-8') as f:
        json.dump(db, f, indent=1, sort_keys=True)

    print(f'blocks in db: {len(db)}')
    for k, n in stats.items():
        print(f'  {k:12s} {n}')
    missing = [i for i, e in db.items() if e.get('vanilla') is None]
    print(f'no vanilla record: {len(missing)}')


if __name__ == '__main__':
    main()
