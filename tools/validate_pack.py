"""Static validation of the Gloamguise packs against 1.26.70 vanilla data."""
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G

V = G.VANILLA
issues = []


def add(sev, where, msg):
    issues.append((sev, where, msg))


def vanilla_items():
    with open(os.path.join(V, 'metadata/vanilladata_modules/mojang-items.json')) as f:
        return {i['name'] for i in json.load(f)['data_items']}


def vanilla_blocks():
    with open(os.path.join(V, 'metadata/vanilladata_modules/mojang-blocks.json')) as f:
        return {b['name']: b for b in json.load(f)['data_items']}


def load_all(pattern):
    out = []
    for p in sorted(glob.glob(pattern, recursive=True)):
        try:
            with open(p, encoding='utf-8') as f:
                out.append((p, json.load(f)))
        except Exception as e:
            add('ERROR', p, 'unparseable JSON: %s' % e)
    return out


def check_manifest(p, doc):
    rel = os.path.relpath(p, G.SRC)
    if doc.get('format_version') != 2:
        add('WARN', rel, 'manifest format_version is %r' % doc.get('format_version'))
    for mod in doc.get('modules', []):
        d = mod.get('description', '')
        bad = [c for c in d if ord(c) > 0x2000 and c not in '\u2014\u2022']
        if bad:
            add('WARN', rel, 'module %r description contains %d zero-width/format characters '
                             '(mojibake in the manifest)' % (mod.get('type'), len(bad)))
        if not re.fullmatch(r'[0-9a-f-]{36}', mod.get('uuid', '')):
            add('ERROR', rel, 'module uuid malformed: %r' % mod.get('uuid'))
    uuids = [doc.get('header', {}).get('uuid')] + [m.get('uuid') for m in doc.get('modules', [])]
    if len(set(uuids)) != len(uuids):
        add('ERROR', rel, 'duplicate uuid inside manifest')
    for dep in doc.get('dependencies', []):
        if 'module_name' in dep and dep['module_name'] == '@minecraft/server':
            add('INFO', rel, '@minecraft/server dependency: %s' % dep.get('version'))


def main():
    items_v = vanilla_items()
    blocks_v = vanilla_blocks()
    mods = set()

    # ids declared by the pack itself count as known items/blocks
    own_items, own_blocks = set(), set()
    for p, doc in load_all(os.path.join(G.BP, 'items', '*.json')):
        own_items.add(doc['minecraft:item']['description']['identifier'])
    for p, doc in load_all(os.path.join(G.BP, 'blocks', '*.json')):
        own_blocks.add(doc['minecraft:block']['description']['identifier'])
    known_items = items_v | own_items | own_blocks

    # ---------- BP ----------
    for p, doc in load_all(os.path.join(G.BP, 'manifest.json')):
        check_manifest(p, doc)
    for p, doc in load_all(os.path.join(G.BP, 'blocks', '*.json')):
        rel = os.path.relpath(p, G.SRC)
        blk = doc.get('minecraft:block')
        if blk is None:
            add('ERROR', rel, 'missing minecraft:block')
            continue
        ident = blk['description']['identifier']
        states = blk['description'].get('states', {})
        combos = 1
        for sname, sv in states.items():
            lo, hi = sv['values']['min'], sv['values']['max']
            if lo > hi:
                add('ERROR', rel, 'state %s has min>max' % sname)
            combos *= (hi - lo + 1)
        if combos > 65536:
            add('ERROR', rel, 'state combinations %d exceed 65536' % combos)
        fv = doc.get('format_version', '')
        if fv and not fv.startswith('1.2'):
            add('WARN', rel, 'unexpected format_version %r' % fv)

        def walk(comps, where):
            for key, val in comps.items():
                if key == 'minecraft:geometry' and isinstance(val, str):
                    mods.add(val)
                elif key == 'minecraft:geometry' and isinstance(val, dict):
                    mods.add(val['identifier'])
                elif key == 'minecraft:item_visual':
                    g = val.get('minecraft:geometry') or val.get('geometry')
                    if isinstance(g, str):
                        mods.add(g)
                    elif isinstance(g, dict):
                        mods.add(g['identifier'])
                elif key == 'minecraft:loot':
                    lp = os.path.join(G.BP, val)
                    if not os.path.exists(lp):
                        add('ERROR', where, 'loot table missing: %s' % val)
                elif key in ('minecraft:destructible_by_mining',) and isinstance(val, dict):
                    s = val.get('seconds_to_destroy')
                    if s is not None and s < 0:
                        add('ERROR', where, 'negative seconds_to_destroy')
                elif key in ('minecraft:light_emission',):
                    if not (0 <= val <= 15):
                        add('ERROR', where, 'light_emission out of 0..15: %r' % val)
                elif key in ('minecraft:light_dampening',):
                    if not (0 <= val <= 15):
                        add('ERROR', where, 'light_dampening out of 0..15: %r' % val)
                elif key == 'minecraft:friction' and not (0 <= val <= 0.9):
                    add('ERROR', where, 'friction out of range: %r' % val)
            return

        walk(blk.get('components', {}), rel)
        for i, perm in enumerate(blk.get('permutations', [])):
            walk(perm['components'], '%s perm[%d]' % (rel, i))
            for sname in re.findall(r"q\.block_state\('([^']+)'\)", perm['condition']):
                if sname not in states and sname not in (
                        'minecraft:cardinal_direction', 'minecraft:vertical_half',
                        'minecraft:facing_direction', 'minecraft:block_face'):
                    add('ERROR', '%s perm[%d]' % (rel, i),
                        'condition references undeclared state %r' % sname)
        # traits declare extra engine states
        for tname in blk['description'].get('traits', {}):
            pass

    # ---------- items ----------
    for p, doc in load_all(os.path.join(G.BP, 'items', '*.json')):
        rel = os.path.relpath(p, G.SRC)
        it = doc.get('minecraft:item')
        if it is None:
            add('ERROR', rel, 'missing minecraft:item')
            continue
        comps = it.get('components', {})
        if 'minecraft:icon' not in comps:
            add('WARN', rel, 'no minecraft:icon')
        for key in ('minecraft:block_placer',):
            bp = comps.get(key)
            if isinstance(bp, dict):
                target = bp.get('block')
                if target and target not in blocks_v and target not in own_blocks:
                    add('ERROR', rel, '%s targets unknown block %r' % (key, target))
        if not it.get('description', {}).get('identifier'):
            add('ERROR', rel, 'no identifier')

    # ---------- recipes ----------
    for p, doc in load_all(os.path.join(G.BP, 'recipes', '*.json')):
        rel = os.path.relpath(p, G.SRC)
        rk = [k for k in doc if 'recipe' in k]
        if not rk:
            add('ERROR', rel, 'no recipe body')
            continue
        for k in rk:
            body = doc[k]
            res = body.get('result')
            entries = res if isinstance(res, list) else [res]
            for e in entries:
                if e and e.get('item') not in known_items:
                    add('ERROR', rel, 'result item unknown: %r' % e.get('item'))
            ing = body.get('ingredients', [])
            for e in ing:
                if 'item' in e and e['item'] not in known_items:
                    add('ERROR', rel, 'ingredient unknown: %r' % e['item'])
            for slot, e in (body.get('key') or {}).items():
                if 'item' in e and e['item'] not in known_items:
                    add('ERROR', rel, 'key %r item unknown: %r' % (slot, e['item']))
            if not body.get('unlock'):
                add('WARN', rel, 'recipe has no unlock entry (never unlocks in the book)')

    # ---------- door / trapdoor conversion coverage ----------
    WOODEN_DOORS = sorted(i for i in items_v
                          if i.endswith('_door') and 'copper' not in i and i != 'minecraft:iron_door')
    WOODEN_TRAPDOORS = sorted(i for i in items_v
                              if i.endswith('_trapdoor') and 'copper' not in i
                              and i != 'minecraft:iron_trapdoor')
    for p, doc in load_all(os.path.join(G.BP, 'recipes', '*.json')):
        rel = os.path.relpath(p, G.SRC)
        rk = [k for k in doc if 'recipe' in k]
        for k in rk:
            body = doc[k]
            ing = body.get('ingredients', [])
            names = {e.get('item') for e in ing if isinstance(e, dict)}
            if 'minecraft:wooden_door' in names:
                missing = [d for d in WOODEN_DOORS if d not in names]
                if missing:
                    add('WARN', rel, 'door conversion rejects %d wooden door(s): %s'
                        % (len(missing), ', '.join(m.replace('minecraft:', '') for m in missing)))
            if 'minecraft:trapdoor' in names:
                missing = [d for d in WOODEN_TRAPDOORS if d not in names]
                if missing:
                    add('WARN', rel, 'trapdoor conversion rejects %d wooden trapdoor(s): %s'
                        % (len(missing), ', '.join(m.replace('minecraft:', '') for m in missing)))

    # ---------- catalog ----------
    for p, doc in load_all(os.path.join(G.BP, 'item_catalog', '*.json')):
        pass

    # ---------- scripts ----------
    for p in glob.glob(os.path.join(G.BP, 'scripts', '*.js')):
        src = open(p, encoding='utf-8').read()
        for m in re.finditer(r"getState\(\s*[\"']([^\"']+)[\"']", src):
            pass

    # ---------- RP ----------
    geo_ids = set()
    for p, doc in load_all(os.path.join(G.RP, 'models', '**', '*.json')):
        for g in doc.get('minecraft:geometry', []):
            geo_ids.add(g['description']['identifier'])
    missing_geo = sorted(mods - geo_ids)
    for m in missing_geo:
        if not m.startswith('minecraft:'):
            add('ERROR', 'blocks', 'geometry not defined in RP: %s' % m)

    culling = set()
    for p, doc in load_all(os.path.join(G.RP, 'block_culling', '*.json')):
        culling.add(doc['minecraft:block_culling_rules']['description']['identifier'])
    for p, doc in load_all(os.path.join(G.BP, 'blocks', '*.json')):
        rel = os.path.relpath(p, G.SRC)
        for perm in doc['minecraft:block'].get('permutations', []):
            g = perm['components'].get('minecraft:geometry')
            if isinstance(g, dict) and 'culling' in g and g['culling'] not in culling:
                add('ERROR', rel, 'culling rule not defined: %s' % g['culling'])
            if isinstance(g, dict) and 'culling' not in g:
                # A deliberately unculled placement -- a geometry installed under a
                # rotated `minecraft:transformation`, where a rule's direction no
                # longer matches the face. `tools/audit_cull.py` proves those are
                # the only ones; here they are merely counted.
                rot = (perm['components'].get('minecraft:transformation') or {}).get('rotation')
                if rot and any(v % 360 for v in rot):
                    continue
                add('INFO', rel, 'geometry has no culling rule: %s' % g.get('identifier'))

    # RP blocks.json / terrain_texture sanity
    tt = G.load_jsonc(os.path.join(G.RP, 'textures', 'terrain_texture.json'))['texture_data']
    referenced = set()
    for p, doc in load_all(os.path.join(G.BP, 'blocks', '*.json')):
        for perm in doc['minecraft:block'].get('permutations', []):
            for cname in ('minecraft:material_instances',):
                for slot, v in (perm['components'].get(cname) or {}).items():
                    if isinstance(v, dict) and 'texture' in v:
                        referenced.add(v['texture'])
            iv = perm['components'].get('minecraft:item_visual')
            if iv:
                for slot, v in (iv.get('minecraft:material_instances') or {}).items():
                    if isinstance(v, dict) and 'texture' in v:
                        referenced.add(v['texture'])
    # vanilla texture names are valid if present in vanilla terrain_texture
    vtt = G.load_jsonc(os.path.join(V, 'resource_pack', 'textures', 'terrain_texture.json'))['texture_data']
    unknown = sorted(t for t in referenced if t not in tt and t not in vtt)
    for t in unknown:
        add('ERROR', 'textures', 'material texture not in pack or vanilla atlas: %s' % t)

    # ---------- report ----------
    order = {'ERROR': 0, 'WARN': 1, 'INFO': 2}
    issues.sort(key=lambda x: (order[x[0]], x[1], x[2]))
    counts = {}
    for sev, _, _ in issues:
        counts[sev] = counts.get(sev, 0) + 1
    print('issues:', counts)
    for sev in ('ERROR', 'WARN'):
        sel = [i for i in issues if i[0] == sev]
        print('\n### %s (%d)' % (sev, len(sel)))
        for s, w, m in sel[:60]:
            print('  %-40s %s' % (w[:40], m))
    infos = [i for i in issues if i[0] == 'INFO']
    if infos:
        print('\n### INFO (%d), first 8' % len(infos))
        for s, w, m in infos[:8]:
            print('  %-40s %s' % (w[:40], m))
    return issues


def check_wall_catalogue():
    """The in-game catalogue must agree with the predicates the script enforces.

    `wall_data.js` is generated, so it can go stale. If it lists a block under a
    decoy that would refuse it at runtime, the proof wall would spawn a stand
    whose decoy has no disguise at all -- exactly the class of silent mismatch
    this repo keeps finding. Cheap to check, so it runs on every validate.
    """
    import importlib
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_wall_data as BW
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'wall_data.json')
    if not os.path.exists(path):
        issue('ERROR', 'wall_data.json', 'catalogue missing: run tools/build_wall_data.py')
        return
    data = json.load(open(path, encoding='utf-8')).get('catalogue') or {}
    rules, _pairs, _glass = BW.predicates()
    for decoy, rows in data.items():
        ok = rules.get(decoy)
        if ok is None:
            issue('ERROR', 'wall_data.json', 'unknown decoy %s' % decoy)
            continue
        bad = [r for r in rows if not ok(r['skin'])]
        if bad:
            issue('ERROR', 'wall_data.json',
                  '%s lists %d blocks its predicate refuses (e.g. %s)'
                  % (decoy, len(bad), bad[0]['id']))
        nos = [r['no'] for r in rows]
        if nos != list(range(1, len(rows) + 1)):
            issue('ERROR', 'wall_data.json', '%s numbering is not 1..N' % decoy)


if __name__ == '__main__':
    check_wall_catalogue()
    print()
    main()
