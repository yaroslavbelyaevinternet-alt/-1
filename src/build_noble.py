#!/usr/bin/env python3
"""Noble PVP for 1.26.60: fix the UI overrides, drop the banned art.

Three separate jobs, each driven by an explicit rule:

1. UI overrides written as dash paths ("player_armor_panel/controls/player_bg")
   are rebuilt as a "modifications" block on the parent control.  They are NOT
   dropped: player_bg holds the live_player_renderer that draws the character
   preview in the inventory, and the author cleared it on purpose.  Dropping
   the file brings that opaque background back.

2. Netherite gear falls back to vanilla: every netherite texture goes except
   the sword and the spear.  The mace and the custom crosshair
   (textures/ui/rainbow/cursor.png) are removed outright.

3. textures_list.json is pruned of whatever was removed, otherwise it points at
   art that is no longer in the pack, which is an error in its own right.
"""
import json, os, sys, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import util, uicheck, zipedit

SRC = os.path.join(util.WORK, 'noble_build.mcpack')
OUT = os.path.join(util.OUT, 'NoblePVP.mcpack')
VANILLA_UI = os.path.join(util.WORK, 'vanilla_rp/ui')

# netherite that stays; matched by bare file name because the subpacks do not
# lay these out identically ("entity/spear" in d and p, "entity/entity/spear" in o)
KEEP_NETHERITE = {'netherite_sword.png', 'netherite_spear.png'}

# removed outright: the mace, and the custom crosshair this pack ships as
# textures/ui/rainbow/cursor.png (it replaces the aiming dot)
DENY_ANY = {'mace.png', 'cursor.png'}


def bare_name(name):
    return name.rsplit('/', 1)[-1].lower()


def is_denied(name):
    return bare_name(name) in DENY_ANY


def is_netherite(name):
    low = name.lower()
    if 'netherite' not in low:
        return False
    if bare_name(name) in KEEP_NETHERITE:
        return False
    return low.endswith('.png') or low.endswith('.tga')


def dashpatches_to_mods(doc, van_doc):
    """`"parent/controls/child": {prop: value}` -> a modifications block.

    The child already exists in vanilla, so nothing is added: each changed
    property is set explicitly.  Returns {} when a path does not resolve.
    """
    top = {}
    for key, props in doc.items():
        if key == 'namespace':
            continue
        if not isinstance(props, dict):
            return {}
        if uicheck.resolve_path(van_doc, key) is None:
            return {}
        segs = [s for s in key.split('/') if s != 'controls']
        if len(segs) != 2:
            return {}
        parent, child = segs
        entry = top.setdefault(parent, {'modifications': []})
        for prop, value in props.items():
            entry['modifications'].append({
                'control_name': child,
                'operation': 'insert',
                'property_name': prop,
                'value': value,
            })
    if 'namespace' in doc:
        top['namespace'] = doc['namespace']
    return top


def prune_texture_list(doc):
    out, removed = [], []
    for item in doc:
        stem = str(item)
        if bare_name(stem).rsplit('.', 1)[0] in ('mace', 'cursor'):
            removed.append(stem)
            continue
        if ('netherite' in stem.lower()
                and not stem.endswith('netherite_sword')
                and not stem.endswith('netherite_spear')):
            removed.append(stem)
            continue
        out.append(item)
    return out, removed


def main():
    if not os.path.exists(SRC):
        raise SystemExit('нет %s' % SRC)

    z = zipfile.ZipFile(SRC)
    entries = {n: z.read(n) for n in z.namelist() if not n.endswith('/')}

    repl = {}
    dropped_netherite, dropped_mace, fixed_ui = [], [], []

    for name in sorted(entries):
        # --- 1. banned art ------------------------------------------------
        if is_denied(name):
            repl[name] = None
            dropped_mace.append(name)
            continue
        if is_netherite(name):
            repl[name] = None
            dropped_netherite.append(name)
            continue

        # --- 2. UI overrides ---------------------------------------------
        if '/ui/' in name and name.endswith('.json'):
            base = name.rsplit('/', 1)[-1]
            van = os.path.join(VANILLA_UI, base)
            if not os.path.exists(van):
                continue
            van_doc = uicheck.load_jsonc(van)
            known = {uicheck.bare(k): k for k in van_doc if k != 'namespace'}
            doc = json.loads(entries[name].decode('utf-8-sig'))

            # dash paths -> modifications on the parent
            if all('/' in k for k in doc if k != 'namespace'):
                rebuilt = dashpatches_to_mods(doc, van_doc)
                if rebuilt:
                    repl[name] = json.dumps(rebuilt, indent=2, ensure_ascii=False).encode()
                    fixed_ui.append((name, ['modifications: ' + ', '.join(
                        k for k in doc if k != 'namespace')]))
                    continue

            bad = [k for k in doc if k != 'namespace'
                   and '/' not in k and k not in known]
            if bad:
                for k in bad:
                    del doc[k]
                if not [k for k in doc if k != 'namespace']:
                    repl[name] = None
                    fixed_ui.append((name, bad + ['<файл удалён: патчей не осталось>']))
                else:
                    repl[name] = json.dumps(doc, indent=2, ensure_ascii=False).encode()
                    fixed_ui.append((name, bad))

    # --- 3. textures_list.json must not point at removed art --------------
    for name in sorted(entries):
        if not name.endswith('textures_list.json'):
            continue
        doc = json.loads(entries[name].decode('utf-8-sig'))
        kept, removed = prune_texture_list(doc)
        if removed:
            repl[name] = json.dumps(kept, indent=2, ensure_ascii=False).encode()
            print('  %-46s убрано %d ссылок' % (name, len(removed)))

    os.makedirs(util.OUT, exist_ok=True)
    zipedit.apply_to_file(SRC, OUT, repl)

    print('=> %s (%.1f МБ)' % (os.path.basename(OUT), os.path.getsize(OUT) / 1e6))
    print('\nUI: %d файлов' % len(fixed_ui))
    for n, notes in fixed_ui:
        print('  %-44s %s' % (n, notes))
    print('\nнезерит: удалено %d (меч и копьё остаются)' % len(dropped_netherite))
    print('булава/прицел: удалено %d' % len(dropped_mace))
    return OUT


if __name__ == '__main__':
    main()
