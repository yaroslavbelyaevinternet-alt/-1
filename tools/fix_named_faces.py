"""Per-block repairs where vanilla's own face names are the answer.

Some blocks publish art that is *named after the face it belongs on*: vanilla ships
pumpkin_face, pumpkin_face_lit, dispenser_front_horizontal, dispenser_front_vertical,
command_block_front, command_block_back, observer_north/south/east/west,
beehive_front, chiseled_bookshelf_front. Where such a name exists, it is better
evidence than any positional guess: it states where the picture belongs.

This tool handles exactly those blocks, one rule per block, each derived from the
block's own entry rather than from a family sweep:

pumpkin / lit_pumpkin / carved_pumpkin
    vanilla draws the face on `south` (its default-facing state); the mask keeps it
    there and adds the lit face for the lit variant.

dispenser / dropper
    the nozzle is horizontal on the four sides and vertical on up/down, so the
    mask needs both pictures: `south` gets dispenser_front_horizontal at its own
    axis, up/down get dispenser_front_vertical.

observer
    blocks.json names every side (observer_north, observer_east, ...), so each
    world face takes the picture named after it; nothing positional is needed.

command blocks
    front and back are distinct pictures and were already placed; only the
    `conditional` side texture has to stay off the six faces.

    python tools/fix_named_faces.py --check
    python tools/fix_named_faces.py
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G
import masklib as M

HERE = os.path.dirname(os.path.abspath(__file__))
DB = json.load(open(os.path.join(HERE, 'data', 'blockdb.json')))
BLOCK = os.path.join(G.BP, 'blocks', 'super_block.json')

# blocks whose art is named after a face, and the face each name belongs to
NAME_OF_FACE = {
    'pumpkin_face': 'south',
    'pumpkin_face_lit': 'south',
    'dispenser_front_horizontal': 'south',
    'dropper_front_horizontal': 'south',
    # vertical front has no face of its own in a cube disguise: it is the same
    # picture family as the side, and painting it on `up` turned that face over
    'dispenser_front_vertical': 'east',
    'dropper_front_vertical': 'east',
    'command_block_front': 'north',
    'command_block_back': 'south',
    'command_block_conditional': 'north',
    'observer_north': 'north', 'observer_south': 'south',
    'observer_east': 'east', 'observer_west': 'west',
    'beehive_front': 'south', 'bee_nest_front': 'south',
    'chiseled_bookshelf_front': 'south',
}


# Blocks that differ from a sibling only by one picture: the mask is the sibling's
# own layout with that picture swapped, so nothing positional has to be guessed.
LIT_TWIN = {
    'minecraft:lit_pumpkin': ('minecraft:pumpkin',
                              {'gg_pumpkin_face_off': 'gg_pumpkin_face_on',
                               'pumpkin_face': 'gg_pumpkin_face_on'}),
    'minecraft:carved_pumpkin': ('minecraft:pumpkin', {}),
}


def main(argv):
    check = '--check' in argv
    skin_of = G.js_eval()['constants']['SKIN_BY_TYPE']
    def vf(t):
        return ((DB[t].get('vanilla') or {}).get('faces') or {})

    targets = [t for t in DB if any(v in NAME_OF_FACE for v in vf(t).values())]
    by_skin = {}
    for t in targets:
        if t in skin_of:
            by_skin.setdefault(skin_of[t], []).append(t)

    raw = G.load_jsonc(BLOCK)
    blk = raw['minecraft:block']
    changed = []
    for p in blk['permutations']:
        mi = p['components'].get('minecraft:material_instances')
        if not isinstance(mi, dict):
            continue
        cond = p.get('condition', '')
        m = [re.search("gg:s%d'\\)==(\\d+)" % i, cond) for i in range(3)]
        if not all(m):
            continue
        skin = int(m[0].group(1)) + 16 * int(m[1].group(1)) + 256 * int(m[2].group(1))
        if skin not in by_skin:
            continue
        if 'gg:axis' in cond:
            continue                   # turned layouts are fix_face_layouts.py's job
        # a lit/carved twin takes its sibling's layout with one picture swapped
        twin = next((LIT_TWIN[t] for t in by_skin[skin] if t in LIT_TWIN), None)
        if twin is not None:
            src_t, swaps = twin
            src_skin = skin_of.get(src_t)
            src = next((q['components']['minecraft:material_instances']
                        for q in blk['permutations']
                        if "gg:s0')==%d" % (src_skin % 16) in q.get('condition', '')
                        and "gg:s1')==%d" % ((src_skin // 16) % 16) in q.get('condition', '')
                        and "gg:s2')==%d" % (src_skin // 256) in q.get('condition', '')
                        and 'gg:axis' not in q.get('condition', '')
                        and isinstance(q['components'].get('minecraft:material_instances'), dict)), None)
            if src is not None:
                import copy
                new = copy.deepcopy(src)
                for slot, val in new.items():
                    if isinstance(val, dict) and val.get('texture') in swaps:
                        val['texture'] = swaps[val['texture']]
                if new != mi:
                    mi.clear()
                    mi.update(new)
                    changed.append((by_skin[skin][0], {'twin of': src_t}))
                continue

        # one rule per block: every face-named texture goes to the face it names
        rule = {}
        for t in by_skin[skin]:
            for f, tex in vf(t).items():
                if f.startswith('_') or not tex:
                    continue
                slot = NAME_OF_FACE.get(tex)
                if slot and slot not in rule:
                    rule[slot] = tex
        if not rule:
            continue
        before = json.dumps(mi, sort_keys=True)
        for slot, tex in rule.items():
            base = mi.get(slot) if isinstance(mi.get(slot), dict) else (
                dict(mi['*']) if isinstance(mi.get('*'), dict) else {})
            base['texture'] = tex
            mi[slot] = base
        if json.dumps(mi, sort_keys=True) != before:
            changed.append((by_skin[skin][0], rule))

    print(f'blocks with face-named art: {len(by_skin)}   permutations rewritten: {len(changed)}')
    seen = {}
    for t, rule in changed:
        seen[t.replace('minecraft:', '')] = rule
    for t in sorted(seen):
        print(f'  {t:24s} ' + ', '.join(f'{k}={v}' for k, v in sorted(seen[t].items())))
    if check:
        print('(check only, nothing written)')
        return 0
    if changed:
        with open(BLOCK, 'w', encoding='utf-8') as f:
            json.dump(raw, f, indent=2, ensure_ascii=False)
            f.write('\n')
        print('wrote', BLOCK)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
