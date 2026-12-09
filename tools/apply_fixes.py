"""Apply the audited fixes to the Gloamguise packs (idempotent).

Each fix is a separate function; run everything with `python tools/apply_fixes.py`.
"""
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G

BP, RP, VAN = G.BP, G.RP, G.VANILLA
LOG = []


def note(msg):
    LOG.append(msg)


def read_json(p):
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def write_json(p, doc):
    with open(p, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(doc, f, indent=2, ensure_ascii=False)
        f.write('\n')


# ---------------------------------------------------------------- 1. recipes
def fix_recipe_coverage():
    """super_door_from_door / super_trapdoor_from_trapdoor only accepted oak."""
    with open(os.path.join(VAN, 'metadata/vanilladata_modules/mojang-items.json')) as f:
        items = {i['name'] for i in json.load(f)['data_items']}
    doors = sorted(i for i in items
                   if i.endswith('_door') and 'copper' not in i and i != 'minecraft:iron_door')
    trapdoors = sorted(i for i in items
                       if i.endswith('_trapdoor') and 'copper' not in i
                       and i != 'minecraft:iron_trapdoor')
    targets = {
        'super_door_from_door.json': ('minecraft:wooden_door', doors),
        'super_trapdoor_from_trapdoor.json': ('minecraft:trapdoor', trapdoors),
    }
    for fname, (oak, family) in targets.items():
        p = os.path.join(BP, 'recipes', fname)
        doc = read_json(p)
        body = doc['minecraft:recipe_shapeless']
        ing = body['ingredients']
        present = {e.get('item') for e in ing}
        if set(family) <= present:
            note('recipe %s: already accepts all %d wooden variants' % (fname, len(family)))
            continue
        if not present & {oak} | (present - {'gg:super_block'}):
            note('recipe %s: unexpected ingredient set, skipping' % fname)
            continue
        body['ingredients'] = [{'item': d} for d in family] + [{'item': 'gg:super_block'}]
        write_json(p, doc)
        note('recipe %s: 1 oak ingredient -> %d wooden alternatives' % (fname, len(family)))


# --------------------------------------------------------------- 2. manifest
def fix_manifest_mojibake():
    p = os.path.join(BP, 'manifest.json')
    doc = read_json(p)
    changed = 0
    for mod in doc.get('modules', []):
        clean = ''.join(c for c in mod.get('description', '')
                        if not (ord(c) > 0x2000 and c not in '\u2014\u2022'))
        clean = re.sub(r'\s{2,}', ' ', clean).strip()
        if clean != mod.get('description'):
            mod['description'] = clean
            changed += 1
    if changed:
        write_json(p, doc)
        note('manifest.json: cleaned %d module descriptions' % changed)


# ------------------------------------------------------ 4. material flags
# vanilla blocks.json entries whose material flags the pack does not reproduce
ISOTROPIC_SKINS = {16, 17, 45, 57, 134, 135, 136, 138, 140, 141, 145, 150, 258, 288, 289, 299}
AO_EXPONENT = {392: 2.0, 393: 0.55, 359: 0.8, 360: 0.8, 361: 0.8}


def fix_material_flags():
    p = os.path.join(BP, 'blocks/super_block.json')
    doc = read_json(p)
    perms = doc['minecraft:block']['permutations']
    iso = ao = 0
    for perm in perms:
        mi = perm['components'].get('minecraft:material_instances')
        if not mi:
            continue
        skin = _skin_of_condition(perm['condition'])
        if skin is None:
            continue
        if skin in ISOTROPIC_SKINS:
            for slot in ('up', 'down'):
                v = mi.get(slot)
                if v and not v.get('isotropic'):
                    v['isotropic'] = True
                    iso += 1
        exp = AO_EXPONENT.get(skin)
        if exp is not None:
            for slot, v in mi.items():
                if v.get('ambient_occlusion') is None:
                    v['ambient_occlusion'] = exp
                    ao += 1
    if iso or ao:
        write_json(p, doc)
        note('super_block: added %d isotropic flags and %d ambient_occlusion exponents' % (iso, ao))


def _skin_of_condition(cond):
    s0 = re.search(r"'gg:s0'\)==(\d+)", cond)
    s1 = re.search(r"'gg:s1'\)==(\d+)", cond)
    s2 = re.search(r"'gg:s2'\)==(\d+)", cond)
    if not (s0 and s1 and s2):
        return None
    if '||' in cond or '(' in cond.replace("q.block_state('gg:s0')", ''):
        pass
    return int(s0.group(1)) + 16 * int(s1.group(1)) + 256 * int(s2.group(1))


def main():
    fix_recipe_coverage()
    fix_manifest_mojibake()
    fix_material_flags()
    print('\n'.join(LOG) or 'nothing to do')


if __name__ == '__main__':
    main()
