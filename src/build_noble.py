#!/usr/bin/env python3
"""Noble PVP: fix the UI overrides I broke, and drop the netherite art.

Two independent jobs:

1. ui/inventory_screen.json in each subpack carried keys like
   "player_armor_panel/controls/player_bg".  That is not valid UI syntax --
   the game treats it as a literal control name, fails to find it and rejects
   the pack.  The original author's file had an empty override; I invented
   those two keys, so they are simply removed.

2. Netherite gear must fall back to vanilla textures: every netherite item
   and armour-layer PNG is dropped from all three subpacks.  The netherite
   sword is kept -- it is the one thing the user asked to leave alone.
"""
import json, os, sys, zipfile, shutil

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import util, uicheck, zipedit

SRC = os.path.join(util.WORK, 'noble_build.mcpack')
OUT = os.path.join(util.OUT, 'NoblePVP.mcpack')

SUBPACKS = ('d', 'o', 'p')

# netherite art that must go; the sword stays
# netherite gear falls back to vanilla; only the sword and the spear stay.
# The spear lives in textures/items/spear/ (that is where vanilla has it too),
# so it is matched by full stored name, not by bare file name.
# matched by bare file name: the subpacks do not lay these out identically
# ("entity/spear" in d and p, "entity/entity/spear" in o)
KEEP_NETHERITE = {'netherite_sword.png', 'netherite_spear.png'}
# removed outright, as asked: the mace, and the custom crosshair, which this
# pack ships as textures/ui/rainbow/cursor.png -- it replaces the aiming dot
DENY_ANY = {'mace.png', 'cursor.png'}


def is_denied(name):
    return name.rsplit('/', 1)[-1].lower() in DENY_ANY


def is_netherite(name):
    low = name.lower()
    if 'netherite' not in low:
        return False
    if low.rsplit('/', 1)[-1] in KEEP_NETHERITE:
        return False
    # everything else netherite goes: armour, tools, ingot, scrap, block,
    # horse/nautilus armour and the trim palettes -- all fall back to vanilla
    return low.endswith('.png') or low.endswith('.tga')


def prune_texture_list(doc, present):
    """Drop entries whose PNG we removed: a stale textures_list is an error."""
    out, removed = [], []
    for item in doc:
        stem = item if isinstance(item, str) else str(item)
        if stem.rsplit('/', 1)[-1].lower() in ('mace', 'cursor'):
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

    src = zipfile.ZipFile(SRC)
    entries = {n: src.read(n) for n in src.namelist() if not n.endswith('/')}

    repl = {}
    dropped_netherite = []
    dropped_mace = []
    fixed_ui = []

    vanilla = os.path.join(util.WORK, 'vanilla_rp/ui')

    for name in sorted(entries):
        # --- 0. mace -------------------------------------------------------
        if is_denied(name):
            repl[name] = None
            dropped_mace.append(name)
            continue

        # --- 1. netherite art -> vanilla ---------------------------------
        if is_netherite(name):
            repl[name] = None
            dropped_netherite.append(name)
            continue

        # --- 2. UI overrides ---------------------------------------------
        if '/ui/' in name and name.endswith('.json'):
            base = name.rsplit('/', 1)[-1]
            van = os.path.join(vanilla, base)
            if not os.path.exists(van):
                continue
            doc = json.loads(entries[name].decode('utf-8-sig'))
            known = uicheck.control_names(van)
            bad = [k for k in doc if k != 'namespace' and k not in known]
            if not bad:
                continue
            for k in bad:
                del doc[k]
            # an override that no longer says anything is dropped entirely:
            # an empty/nacked namespace file is itself an error
            if not [k for k in doc if k != 'namespace']:
                repl[name] = None
                fixed_ui.append((name, bad + ['<файл удалён: пустой оверрайд>']))
            else:
                repl[name] = json.dumps(doc, indent=2, ensure_ascii=False).encode()
                fixed_ui.append((name, bad))

    # textures_list.json must not point at art that is no longer shipped
    pruned_total = 0
    for name in sorted(entries):
        if not name.endswith('textures_list.json'):
            continue
        doc = json.loads(entries[name].decode('utf-8-sig'))
        kept, removed = prune_texture_list(doc, entries)
        if removed:
            repl[name] = json.dumps(kept, indent=2, ensure_ascii=False).encode()
            pruned_total += len(removed)
            print('  %-46s убрано %d ссылок' % (name, len(removed)))

    os.makedirs(util.OUT, exist_ok=True)
    zipedit.apply_to_file(SRC, OUT, repl)

    print('=> %s (%.1f МБ)' % (os.path.basename(OUT), os.path.getsize(OUT) / 1e6))
    print('\nUI: убрано выдуманных ключей в %d файлах' % len(fixed_ui))
    for n, bad in fixed_ui:
        print('  %-44s %s' % (n, bad))
    print('\nнезерит: удалено %d текстур (меч оставлен)' % len(dropped_netherite))
    print('булава: удалено %d' % len(dropped_mace))
    return OUT


if __name__ == '__main__':
    main()
