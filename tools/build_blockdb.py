"""Build a per-block 'what does it look like in each state' database from 1.26.70 vanilla data.

Output: tools/data/blockdb.json
  {
    "minecraft:smoker": {
       "properties": ["minecraft:cardinal_direction"],
       "faces": {"north": ..., },         # 6 texture names for the default state
       "sound": "stone",
       "isotropic": [...], "ao": 1.0,
       "variants": { "minecraft:cardinal_direction=north": {faces...}, ... }
    }, ...
  }

Sources merged, in order of authority:
  1. resource_pack/blocks.json          face textures, sound, isotropic, AO exponent
  2. resource_pack/textures/terrain_texture.json  (variants kept as first texture)
  3. metadata/vanilladata_modules/mojang-blocks.json  the state/property list
  4. resource_pack/models/blocks/*.geo.json  for blocks whose shape is not a cube
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G

V = G.VANILLA
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'blockdb.json')

FACES = ('north', 'south', 'east', 'west', 'up', 'down')


def load_jsonc(p):
    return G.load_jsonc(p)


def short_of(name):
    return name.split(':', 1)[1] if ':' in name else name


def main():
    vb = load_jsonc(os.path.join(V, 'resource_pack', 'blocks.json'))
    tt = load_jsonc(os.path.join(V, 'resource_pack', 'textures', 'terrain_texture.json'))
    with open(os.path.join(V, 'metadata/vanilladata_modules/mojang-blocks.json')) as f:
        mb = {b['name']: b for b in json.load(f)['data_items']}

    def tex_name(key):
        """blocks.json values are already texture names; atlas keys resolve to the first variant."""
        if not key:
            return None
        if key in tt:
            t = tt[key]['textures']
            if isinstance(t, str):
                return os.path.splitext(os.path.basename(t))[0]
            first = t[0] if isinstance(t[0], str) else t[0]['path']
            return os.path.splitext(os.path.basename(first))[0]
        return key

    db = {}
    for name, b in sorted(mb.items()):
        short = short_of(name)
        d = vb.get(short)
        if d is None:
            # some blocks are declared under a different key; try a few normalisations
            for alt in (short.replace('_block', ''), short + '_block'):
                if alt in vb:
                    d = vb[alt]
                    break
        entry = {
            'identifier': name,
            'properties': [p['name'] for p in b.get('properties', [])],
            'raw_id': b.get('raw_id'),
            'short': short,
        }
        if d:
            entry['sound'] = d.get('sound')
            if d.get('isotropic') is not None:
                entry['isotropic'] = d['isotropic']
            if d.get('ambient_occlusion_exponent') is not None:
                entry['ao_exponent'] = d['ambient_occlusion_exponent']
            t = d.get('textures')
            faces = {}
            if isinstance(t, str):
                v = tex_name(t)
                if v:
                    faces = {f: v for f in FACES}
            elif isinstance(t, dict):
                for f in FACES:
                    key = t.get(f)
                    if key is None:
                        key = t.get('side')
                    if key is None:
                        continue
                    v = tex_name(key)
                    if v:
                        faces[f] = v
                if 'side' in t and 'side' not in faces:
                    v = tex_name(t['side'])
                    if v:
                        for f in ('north', 'south', 'east', 'west'):
                            faces.setdefault(f, v)
            if faces:
                entry['faces'] = faces
            ct = d.get('carried_textures')
            if ct:
                entry['has_carried_textures'] = True
        db[name] = entry

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(db, f, indent=1, sort_keys=True)
    with_faces = sum(1 for e in db.values() if 'faces' in e)
    print('blocks in db: %d, with face textures: %d' % (len(db), with_faces))
    print('written to', os.path.relpath(OUT, G.ROOT))


if __name__ == '__main__':
    main()
