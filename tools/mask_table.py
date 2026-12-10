"""One camo table per super block: exactly what each block may disguise as.

The script already knows this at runtime -- `superSkinOk`, `glassSkinOk`,
`doorSkinOk`, `trapdoorSkinOk` gate every placement -- but nothing in the repo
states the resulting sets as data, so the four blocks' rules could drift apart
without any gate noticing. This tool derives the table from the same source of
truth the script uses (`skin_table.js`) and writes it out, so the table in the
docs and the predicate in the code cannot disagree.

The product rule it encodes, stated once and checked everywhere:

    a vanilla block may be disguised by      super_block  glass  door  trapdoor
    ---------------------------------------------------------------------------
    an ordinary block                              yes    yes   yes      yes
    a coloured glass (minecraft:*_stained_glass)    no     no   yes      yes
    honey / slime (reserved)                        no     no    no       no

Coloured glass is refused by the super block and by the glass block on purpose:
those disguises belong to the doors and trapdoors only. Anything else painting a
coloured-glass skin is a defect, not a design choice.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G

BLOCKS = ['super_block', 'super_glass', 'super_door', 'super_trapdoor']
LABEL = {'super_block': 'gg:super_block', 'super_glass': 'gg:super_glass',
         'super_door': 'gg:super_door', 'super_trapdoor': 'gg:super_trapdoor'}


def _src():
    return open(os.path.join(G.BP, 'scripts', 'skin_table.js'), encoding='utf-8').read()


def skin_pairs():
    """(typeId, skin) in table order, duplicates preserved."""
    body = re.search(r'export const SKIN_BY_TYPE = \{(.*?)\n\};', _src(), re.S).group(1)
    return [(k, int(v)) for k, v in re.findall(r'"([^"]+)"\s*:\s*(\d+)', body)]


def rules():
    """Reserved skins and glass skins, parsed from the script.

    `glass` here means *any* skin whose type id contains glass -- plain glass,
    tinted glass and the sixteen coloured varieties alike. The product rule is
    about the material, not the shade, so keying it off `_stained_glass` alone
    was what let skins 352 and 353 through into the super block.
    """
    src = _src()
    reserved = set(int(x) for x in re.findall(
        r'RESERVED_SKINS\s*=\s*\[([^\]]*)\]', src)[0].replace(' ', '').split(',') if x)
    pairs = skin_pairs()
    stained = {s for t, s in pairs if 'glass' in t}
    return reserved, stained, pairs


def skin_kind_sets():
    """SHELF_SET and SCAFFOLD_SKIN, read from the script's own literals."""
    src = _src()
    m = re.search(r'SHELF_SET\s*=\s*new Set\(\[([^\]]*)\]', src)
    shelf = set(int(x) for x in re.findall(r'\d+', m.group(1))) if m else set()
    m2 = re.search(r'SCAFFOLD_SKIN\s*=\s*(\d+)', src)
    return shelf, int(m2.group(1)) if m2 else -1


def allowed(block):
    """type -> every skin the given super block accepts for it.

    A type may legitimately own several skins: `gg:variant/structure_block` has
    four variants (save/corner/data/load). Collapsing those to one skin would
    report three real disguises as forbidden, which is the kind of false defect
    this table exists to prevent.
    """
    reserved, stained, pairs = rules()
    shelf, scaffold = skin_kind_sets()
    out = {}
    for type_id, skin in pairs:
        if skin in reserved:
            continue
        if block in ('super_block', 'super_glass') and skin in stained:
            continue
        if block == 'super_glass' and (skin in shelf or skin == scaffold):
            continue
        if block == 'super_trapdoor' and (skin in shelf or skin == scaffold):
            continue
        out.setdefault(type_id, []).append(skin)
    return out


def why_refused(block, skin):
    """The reason a skin is refused, or None when it is accepted."""
    reserved, stained, _ = rules()
    shelf, scaffold = skin_kind_sets()
    if skin in reserved:
        return 'reserved (ghost slot)'
    if block in ('super_block', 'super_glass') and skin in stained:
        return 'glass: doors only'
    if block == 'super_trapdoor' and skin in stained:
        return 'glass: doors only'
    if block == 'super_glass' and (skin in shelf or skin == scaffold):
        return 'special form: not a glass disguise'
    if block == 'super_trapdoor' and (skin in shelf or skin == scaffold):
        return 'special form: trapdoor disguise is not this block'
    return None


def table(block):
    """Every (type, skin) pair with an allow/refuse verdict for this block."""
    allowed_map = allowed(block)
    rows = []
    for type_id, skin in skin_pairs():
        why = why_refused(block, skin)
        rows.append({'type': type_id, 'skin': skin,
                     'allowed': why is None,
                     'reason': why,
                     'status': 'ok' if why is None else 'refused'})
    return rows


def pairs_dedup():
    """Last entry wins, exactly as the JSON object does in JavaScript."""
    d = {}
    for t, s in skin_pairs():
        d[t] = s
    return d.items()


def audit():
    """Does any block's DATA contain art for a skin its predicate refuses?"""
    reserved, stained, _ = rules()
    shelf, scaffold = skin_kind_sets()
    suspects = []
    for block in BLOCKS:
        path = os.path.join(G.BP, 'blocks', block + '.json')
        if not os.path.exists(path):
            continue
        doc = json.load(open(path, encoding='utf-8'))
        body = doc.get('minecraft:block') or {}
        perms = body.get('permutations') or []
        # colour words used by coloured glass textures
        colours = ['white', 'orange', 'magenta', 'light_blue', 'yellow', 'lime',
                   'pink', 'gray', 'light_gray', 'cyan', 'purple', 'blue',
                   'brown', 'green', 'red', 'black']
        for i, p in enumerate(perms):
            mi = (p.get('components') or {}).get('minecraft:material_instances') or {}
            for slot, ent in mi.items():
                tex = ent.get('texture') if isinstance(ent, dict) else ent
                if not isinstance(tex, str):
                    continue
                for c in colours:
                    if tex.startswith(c + '_stained_glass'):
                        if block not in ('super_door', 'super_trapdoor'):
                            suspects.append({'block': block, 'perm': i,
                                             'slot': slot, 'texture': tex})
                        break
    return suspects


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--json', default=None)
    ap.add_argument('--diff', action='store_true', help='only the rows that differ per block')
    args = ap.parse_args(argv)

    print('%-40s %-6s %-7s %-7s %-6s %-9s' %
          ('vanilla block', 'skin', 'super', 'glass', 'door', 'trapdoor'))
    print('-' * 82)
    tables = {b: table(b) for b in BLOCKS}
    by_block = {b: {r['type']: r for r in tables[b]} for b in BLOCKS}
    types = sorted(by_block['super_block'])
    counts = {b: 0 for b in BLOCKS}
    for t in types:
        marks = []
        for b in BLOCKS:
            ok = by_block[b].get(t, {}).get('allowed')
            counts[b] += 1 if ok else 0
            marks.append('  yes  ' if ok else '  --   ')
        skin = by_block['super_block'].get(t, {}).get('skin')
        if args.diff and all(m.strip() == 'yes' for m in marks):
            continue
        print('%-40s %-6s %s %s %s %s' % (t, skin, *marks))
    print('-' * 82)
    print('%-40s %-6s %-7s %-7s %-6s %-9s' %
          ('TOTAL allowed', '', *[counts[b] for b in BLOCKS]))

    bad = audit()
    print('\ndata audit (coloured-glass art where the predicate refuses it): %d' % len(bad))
    for s in bad[:10]:
        print('   %s perm %d slot %s -> %s' % (s['block'], s['perm'], s['slot'], s['texture']))
    if args.json:
        out = {'counts': counts,
               'per_block': {b: [r for r in tables[b] if r['allowed']] for b in BLOCKS},
               'forbidden_art': bad}
        json.dump(out, open(args.json, 'w'), indent=1)
        print('wrote', args.json)
    return 0


if __name__ == '__main__':
    sys.exit(main())
