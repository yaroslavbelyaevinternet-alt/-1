#!/usr/bin/env python3
"""Dark Mode + Client PVP, built on the working Dark pack.

"Everything from Client PVP except the swords" -- all tools, shears, armour
(item art + wear layers), wool, glass/panes, hotbar pieces and sounds.

Netherite is excluded everywhere: those slots are supposed to fall back to
vanilla, which is how the user wants it.
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import util, zipedit

DARK = os.path.join(util.OUT, 'DarkMode.mcpack')
CPVP = os.path.join(util.WORK, 'pak/clientpvp')
OUT = os.path.join(util.OUT, 'DarkClientPvP.mcpack')
ICON = os.path.join(util.ROOT, 'assets/pack_icon_darkpvp.png')

UUID_HEADER = '88589377-13a5-4647-97e6-2d6ee0888c8d'
UUID_MODULE = '7142cc09-7ff5-4646-a66b-1970ad2e9054'
VERSION = [1, 2, 1]

TIERS = ['wood', 'stone', 'copper', 'iron', 'gold', 'diamond']
TOOLS = ['pickaxe', 'axe', 'shovel', 'hoe']
ARMOR_SETS = ['leather', 'chainmail', 'iron', 'gold', 'diamond', 'turtle']
ARMOR_PARTS = ['helmet', 'chestplate', 'leggings', 'boots']
ARMOR_LAYERS = ['chain', 'cloth', 'diamond', 'gold', 'iron', 'leather', 'turtle']

# never shipped: swords are excluded, netherite falls back to vanilla
DENY = ('sword', 'spear', 'mace', 'netherite', 'crosshair', 'cross_hair', 'cursor')


def denied(name):
    return any(d in name.lower() for d in DENY)


def want_tool(base):
    tier, _, tool = base.partition('_')
    return tier in TIERS and tool in TOOLS


def want_armor_item(base):
    setname, _, part = base.partition('_')
    if setname in ARMOR_SETS and part in ARMOR_PARTS:
        return True
    return base in ('wolf_armor', 'wolf_armor_dyed')     # shipped by the set


def want_block(base):
    return base.startswith('wool_colored_') or base.startswith('glass')


def manifest():
    return {
        'format_version': 2,
        'header': {
            'name': 'Dark Mode + Client PvP',
            'description': 'Dark UI Mode with Client PVP tools, armor, wool, glass and sounds',
            'uuid': UUID_HEADER,
            'version': VERSION,
            'min_engine_version': [1, 26, 0],
        },
        'modules': [{'type': 'resources', 'uuid': UUID_MODULE, 'version': VERSION}],
        'metadata': {'authors': ['DEV AV', 'Simply Brilliant', 'Flawers1338']},
    }


def main():
    if not os.path.exists(DARK):
        raise SystemExit('сначала src/build_dark.py')

    base = zipfile_names = None
    import zipfile
    z = zipfile.ZipFile(DARK)
    base_names = {n for n in z.namelist() if not n.endswith('/')}
    z.close()

    repl, new = {}, {}

    repl['manifest.json'] = json.dumps(manifest(), indent=2, ensure_ascii=False).encode()
    repl['pack_icon.png'] = open(ICON, 'rb').read()

    added = {'blocks': 0, 'tools': 0, 'armor_items': 0, 'armor_layers': 0, 'ui': 0, 'sounds': 0}

    def put(name, data):
        if name in base_names:
            repl[name] = data
        else:
            new[name] = data

    # --- blocks -----------------------------------------------------------
    bdir = os.path.join(CPVP, 'textures/blocks')
    for f in sorted(os.listdir(bdir)):
        b = f[:-4]
        if f.endswith('.png') and not denied(b) and want_block(b):
            put('textures/blocks/' + f, open(os.path.join(bdir, f), 'rb').read())
            added['blocks'] += 1

    # --- tools + armour items --------------------------------------------
    idir = os.path.join(CPVP, 'textures/items')
    for f in sorted(os.listdir(idir)):
        if not f.endswith('.png'):
            continue
        b = f[:-4]
        if denied(b):
            continue
        if want_tool(b):
            put('textures/items/' + f, open(os.path.join(idir, f), 'rb').read())
            added['tools'] += 1
        elif want_armor_item(b):
            put('textures/items/' + f, open(os.path.join(idir, f), 'rb').read())
            added['armor_items'] += 1
    for extra in ('shears.png', 'turtle_helmet.png' if False else 'shears.png'):
        pass
    sh = os.path.join(idir, 'shears.png')
    if os.path.exists(sh):
        put('textures/items/shears.png', open(sh, 'rb').read())
        added['tools'] += 1

    # --- armour wear layers ----------------------------------------------
    adir = os.path.join(CPVP, 'textures/models/armor')
    if os.path.isdir(adir):
        for f in sorted(os.listdir(adir)):
            if not f.endswith('.png'):
                continue
            b = f[:-4]
            if denied(b):
                continue
            if any(b.startswith(a) for a in ARMOR_LAYERS):
                put('textures/models/armor/' + f, open(os.path.join(adir, f), 'rb').read())
                added['armor_layers'] += 1

    # --- hotbar / slot highlight -----------------------------------------
    udir = os.path.join(CPVP, 'textures/ui')
    ui_names = ['hotbar_%d' % i for i in range(9)]
    ui_names += ['hotbar_start_cap', 'hotbar_end_cap', 'selected_hotbar_slot',
                 'highlight_slot', 'pocket_ui_highlight_slot',
                 'pocket_ui_highlight_selected_slot']
    for stem in ui_names:
        for ext in ('.png', '.json'):
            src = os.path.join(udir, stem + ext)
            if os.path.exists(src):
                put('textures/ui/' + stem + ext, open(src, 'rb').read())
                added['ui'] += 1

    # --- sounds -----------------------------------------------------------
    sdir = os.path.join(CPVP, 'sounds')
    for dp, _, fs in os.walk(sdir):
        for f in fs:
            if not f.endswith('.ogg'):
                continue
            full = os.path.join(dp, f)
            rel = 'sounds/' + os.path.relpath(full, sdir).replace(os.sep, '/')
            if 'music' in rel:                       # menu music is not bound by vanilla
                continue
            put(rel, open(full, 'rb').read())
            added['sounds'] += 1

    # No sound_definitions.json: the client's .ogg files sit on the very paths
    # vanilla already binds to events (sounds/dig/cloth1 -> dig.cloth and
    # place.cloth, sounds/random/click -> block.click, and so on), so shipping
    # the files is enough.  Replacing the definitions table would wipe every
    # other sound in the game.

    # --- assemble ---------------------------------------------------------
    stage = DARK + '.stage'
    zipedit.apply_to_file(DARK, stage, repl)
    zipedit.add_files(stage, OUT, new)
    os.remove(stage)

    print('=> %s  (%.2f МБ)' % (os.path.basename(OUT), os.path.getsize(OUT) / 1e6))
    print('   добавлено:', added)
    print('   заменено:', len(repl))
    return OUT


if __name__ == '__main__':
    main()
