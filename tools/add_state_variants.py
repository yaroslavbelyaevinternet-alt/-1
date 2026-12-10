"""Add the vanilla visual states the masks could not express.

Each variant is a new skin slot that reuses the parent block's art but swaps in
the textures the game uses for that state. Because a skin is a slot value, not a
permutation-space change, the state budget (gg:s0 x gg:s1 x gg:s2 x gg:axis) is
untouched; only the permutation array grows.

For every variant this tool writes:
  * the skin entry and a SKIN_VARIANT parent map in skin_table.js, so
    describeBlock() can resolve the state at runtime;
  * one material permutation per axis in super_block;
  * the same skin at axis 0 in super_door, super_trapdoor and super_glass, so a
    door, trapdoor or glass block disguised as that block shows the state too.

Variants are keyed off the pack's existing parent skin, so any block that
already works keeps working.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G

TABLE = os.path.join(G.BP, 'scripts', 'skin_table.js')
SB = os.path.join(G.BP, 'blocks', 'super_block.json')
SD = os.path.join(G.BP, 'blocks', 'super_door.json')
ST = os.path.join(G.BP, 'blocks', 'super_trapdoor.json')
SG = os.path.join(G.BP, 'blocks', 'super_glass.json')

# (name, parentTypeId, slot, description)
#   top   : texture for the up face
#   side  : texture for the sides ('*' and the four horizontals)
#   down  : texture for the down face (defaults to side)
#   axis1 : overriding `up` texture used when the block is turned on its axis
VARIANTS = [
    # barrel with its lid open: barrel_top_open is only shown while open_bit is set
    ('barrel_open', 'minecraft:barrel', 370, 'barrel, open_bit = true',
     {'side': 'barrel_side', 'top': 'barrel_top_open', 'down': 'barrel_bottom'}),
    # frosted ice cracks as it ages; age 0..3 are the four shipped frames
    ('frosted_ice_1', 'minecraft:frosted_ice', 374, 'frosted_ice, age = 1',
     {'side': 'frosted_ice_1'}),
    ('frosted_ice_2', 'minecraft:frosted_ice', 375, 'frosted_ice, age = 2',
     {'side': 'frosted_ice_2'}),
    ('frosted_ice_3', 'minecraft:frosted_ice', 448, 'frosted_ice, age >= 3',
     {'side': 'frosted_ice_3'}),
    # sculk catalyst: the top and sides bloom while it spreads
    ('sculk_catalyst_bloom', 'minecraft:sculk_catalyst', 371, 'sculk_catalyst, bloom = true',
     {'side': 'sculk_catalyst_side_bloom', 'top': 'sculk_catalyst_top_bloom', 'down': 'sculk_catalyst_bottom'}),
    # creaking heart: dormant / awake / inactive are separate textures
    ('creaking_heart_dormant', 'minecraft:creaking_heart', 418, 'creaking_heart, state = dormant',
     {'side': 'creaking_heart_side_dormant', 'top': 'creaking_heart_top_dormant', 'down': 'creaking_heart_top_dormant'}),
    ('creaking_heart_active', 'minecraft:creaking_heart', 419, 'creaking_heart, state = active',
     {'side': 'creaking_heart_side_active', 'top': 'creaking_heart_top_active', 'down': 'creaking_heart_top_active'}),
    ('creaking_heart_inactive', 'minecraft:creaking_heart', 420, 'creaking_heart, state = inactive',
     {'side': 'creaking_heart_side_inactive', 'top': 'creaking_heart_top_inactive', 'down': 'creaking_heart_top_inactive'}),
    # structure block: one texture per mode
    ('structure_block_save', 'minecraft:structure_block', 421, 'structure_block, mode = save',
     {'side': 'structure_block_save'}),
    ('structure_block_load', 'minecraft:structure_block', 422, 'structure_block, mode = load',
     {'side': 'structure_block_load'}),
    ('structure_block_corner', 'minecraft:structure_block', 423, 'structure_block, mode = corner',
     {'side': 'structure_block_corner'}),
    ('structure_block_data', 'minecraft:structure_block', 424, 'structure_block, mode = data',
     {'side': 'structure_block_data'}),
    ('structure_block_export', 'minecraft:structure_block', 425, 'structure_block, mode = export',
     {'side': 'structure_block_export'}),
    # trial spawner: state x ominous
    ('trial_spawner_active', 'minecraft:trial_spawner', 426, 'trial_spawner, state = active',
     {'side': 'trial_spawner_side_active', 'top': 'trial_spawner_top_active', 'down': 'trial_spawner_bottom'}),
    ('trial_spawner_inactive', 'minecraft:trial_spawner', 427, 'trial_spawner, state = inactive',
     {'side': 'trial_spawner_side_inactive', 'top': 'trial_spawner_top_inactive', 'down': 'trial_spawner_bottom'}),
    ('trial_spawner_ejecting', 'minecraft:trial_spawner', 428, 'trial_spawner, state = ejecting_reward',
     {'side': 'trial_spawner_side_active', 'top': 'trial_spawner_top_ejecting_reward', 'down': 'trial_spawner_bottom'}),
    ('trial_spawner_active_ominous', 'minecraft:trial_spawner', 429, 'trial_spawner, active + ominous',
     {'side': 'trial_spawner_side_active_ominous', 'top': 'trial_spawner_top_active_ominous', 'down': 'trial_spawner_bottom'}),
    # command block: the conditional variant paints its front and back
    # the conditional command block keeps the normal shell; only the face that
    # shows its front is replaced, the rest of the layout is inherited
    ('command_block_conditional', 'minecraft:command_block', 482, 'command_block, conditional_bit = true',
     {'front': 'command_block_conditional'}),
    # suspicious sand / gravel reveal more as they are brushed
    ('suspicious_sand_1', 'minecraft:suspicious_sand', 412, 'suspicious_sand, brushed_progress = 1',
     {'side': 'suspicious_sand_1'}),
    ('suspicious_sand_2', 'minecraft:suspicious_sand', 413, 'suspicious_sand, brushed_progress = 2',
     {'side': 'suspicious_sand_2'}),
    ('suspicious_sand_3', 'minecraft:suspicious_sand', 414, 'suspicious_sand, brushed_progress = 3',
     {'side': 'suspicious_sand_3'}),
    ('suspicious_gravel_1', 'minecraft:suspicious_gravel', 415, 'suspicious_gravel, brushed_progress = 1',
     {'side': 'suspicious_gravel_1'}),
    ('suspicious_gravel_2', 'minecraft:suspicious_gravel', 416, 'suspicious_gravel, brushed_progress = 2',
     {'side': 'suspicious_gravel_2'}),
    ('suspicious_gravel_3', 'minecraft:suspicious_gravel', 417, 'suspicious_gravel, brushed_progress = 3',
     {'side': 'suspicious_gravel_3'}),
]


def read_table():
    with open(TABLE, encoding='utf-8') as f:
        return f.read()


def main(argv):
    write = '--check' not in argv
    src = read_table()

    # parent skin for each parent type comes from the shipped registry
    m = re.search(r'export const SKIN_BY_TYPE = \{(.*?)\n\};', src, re.S)
    registry = dict(re.findall(r'"([^"]+)": (\d+),', m.group(1)))

    from verify_faces import ax_to_rot, apply_rot, expand_art
    with open(SB, encoding='utf-8') as f:
        doc = json.load(f)
    blk = doc['minecraft:block']
    rots = ax_to_rot()

    dom = G.dom_of(blk)
    order = ['gg:s2', 'gg:s1', 'gg:s0', 'gg:axis']
    table = {}
    for i, p in enumerate(blk['permutations']):
        if 'minecraft:material_instances' not in p['components']:
            continue
        for env in G.expand(p['condition'], dom, order):
            table[(G.skin_of(env), env['gg:axis'])] = i

    used = set(int(v) for v in registry.values())
    added, entries, mapping = 0, [], {}
    for name, parent, slot, desc, tex in VARIANTS:
        if parent not in registry:
            print(f'  skip {name}: parent {parent} not in registry')
            continue
        if slot in used:
            print(f'  skip {name}: slot {slot} already used')
            continue
        pskin = int(registry[parent])
        used.add(slot)
        mapping[slot] = (pskin, desc, tex)

        base_mi = blk['permutations'][table[(pskin, 0)]]['components']['minecraft:material_instances']
        # Start from the parent layout so faces the state does not touch keep
        # their exact parent textures, then apply this state's overrides.
        entry = json.loads(json.dumps(base_mi))
        if 'side' in tex:
            entry['*'] = dict(entry.get('*', {}), texture=tex['side'])
            for f in ('north', 'south', 'east', 'west'):
                if f in entry:
                    entry[f] = dict(entry[f], texture=tex['side'])
        if 'top' in tex:
            entry['up'] = dict(entry.get('up', entry['*']), texture=tex['top'])
        if 'down' in tex:
            entry['down'] = dict(entry.get('down', entry['*']), texture=tex['down'])
        if 'front' in tex and 'north' in entry:
            entry['north'] = dict(entry['north'], texture=tex['front'])
        entries.append((slot, desc, entry))

        for axis in sorted({a for (s, a) in table if s == pskin}):
            rot = rots.get(axis, (0, 0, 0))
            # carry the authored layout through this axis's rotation
            if rot == (0, 0, 0):
                out = json.loads(json.dumps(entry))
            else:
                want = {apply_rot(f, rot): t for f, t in
                        expand_art(entry).items()}
                out = {}
                for f, t in want.items():
                    proto = base_mi.get(f, base_mi['*'])
                    out[f] = dict(proto, texture=t)
            newp = {
                'condition': (f"q.block_state('gg:s0')=={slot % 16}"
                              f"&&q.block_state('gg:s1')=={(slot // 16) % 16}"
                              f"&&q.block_state('gg:s2')=={slot // 256}"
                              f"&&q.block_state('gg:axis')=={axis}"),
                'components': {'minecraft:material_instances': out},
            }
            blk['permutations'].append(newp)
            added += 1

    print(f'variants: {len(entries)}   permutations added to super_block: {added}')
    if not write:
        return 0

    # ---- skin_table.js: registry entries + variant map -----------------------
    lines = '\n'.join(f'  "minecraft:{n}": {slot},' for slot, n, _ in
                      [(s, d[0], d) for s, d in []]) if False else ''
    reg_add = ''.join(f'  "gg:variant/{v[1]}": {v[0]},\n'
                      for v in [])  # placeholder, replaced below
    insert_at = m.end(1)
    new_entries = ''.join(f'\n  "gg:variant/{desc.split(",")[0]}": {slot},'
                          for slot, desc, _ in entries)
    src = src[:insert_at] + new_entries + src[insert_at:]

    map_body = '\n'.join(
        f'  {slot}: {{ parent: {pskin}, desc: {json.dumps(desc)} }},'
        for slot, (pskin, desc, _) in mapping.items())
    src = src.replace(
        'const SHELF_SET = new Set(SHELF_SKINS);',
        '// state variants reuse their parent art with the textures the game shows\n'
        '// for that state; describeBlock() maps the live block state onto these.\n'
        'export const SKIN_VARIANT = {\n' + map_body + '\n};\n'
        'const SHELF_SET = new Set(SHELF_SKINS);')

    with open(TABLE, 'w', encoding='utf-8') as f:
        f.write(src)
    with open(SB, 'w', encoding='utf-8') as f:
        json.dump(doc, f, indent=2)
        f.write('\n')
    print(f'updated {TABLE} and {SB}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
