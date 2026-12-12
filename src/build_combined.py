#!/usr/bin/env python3
"""Dark Mode as the base, with only the Client PVP files asked for on top.

The base is the finished Dark pack.  Exactly those files are taken from
Client PVP and nothing else; anything Dark already ships wins over the
client's copy, so Dark stays the base and the client only fills in.

Included (the list the user gave):
  * all tools: pickaxe, axe, shovel, hoe x wood, stone, copper, iron, gold,
    diamond -- swords are excluded
  * shears
  * armour: item art for leather/chainmail/iron/gold/diamond/turtle + wolf,
    and the wear layers
  * wool (16) and glass + panes (34)
  * hotbar 0-8, end caps, slot highlight
  * sounds (they sit on vanilla event paths, so no definitions file is needed)

Excluded: swords, mace, crosshair, netherite (falls back to vanilla).
"""
import json, os, sys, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import util, zipedit

DARK = os.path.join(util.OUT, 'DarkMode.mcpack')
CPVP = os.path.join(util.WORK, 'pak/clientpvp')
OUT = os.path.join(util.OUT, 'DarkClientPvP.mcpack')
ICON = os.path.join(util.ROOT, 'assets/pack_icon_darkpvp.png')

UUID_HEADER = '88589377-13a5-4647-97e6-2d6ee0888c8d'
UUID_MODULE = '7142cc09-7ff5-4646-a66b-1970ad2e9054'
VERSION = [1, 2, 2]

TIERS = ['wood', 'stone', 'copper', 'iron', 'gold', 'diamond']
TOOLS = ['pickaxe', 'axe', 'shovel', 'hoe']
ARMOR_SETS = ['leather', 'chainmail', 'iron', 'gold', 'diamond', 'turtle']
ARMOR_PARTS = ['helmet', 'chestplate', 'leggings', 'boots']
ARMOR_LAYERS = ['chain', 'cloth', 'diamond', 'gold', 'iron', 'leather', 'turtle']

DENY = ('sword', 'spear', 'mace', 'netherite', 'crosshair', 'cross_hair', 'cursor')


def denied(name):
    return any(d in name.lower() for d in DENY)


def manifest():
    return {
        'format_version': 2,
        'header': {
            'name': 'Dark Mode + Client PvP',
            'description': 'Dark UI Mode base with Client PVP tools, armor, wool, glass and sounds',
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

    z = zipfile.ZipFile(DARK)
    dark_names = {n for n in z.namelist() if not n.endswith('/')}
    z.close()

    repl, new = {}, {}
    stats = {'tools': 0, 'armor_items': 0, 'armor_layers': 0, 'blocks': 0,
             'ui': 0, 'sounds': 0, 'overrode_dark': 0}

    def put(name, data):
        if name in dark_names:
            stats['overrode_dark'] += 1
            repl[name] = data
        else:
            new[name] = data

    repl['manifest.json'] = json.dumps(manifest(), indent=2, ensure_ascii=False).encode()
    repl['pack_icon.png'] = open(ICON, 'rb').read()

    def want_tool(b):
        tier, _, tool = b.partition('_')
        return tier in TIERS and tool in TOOLS

    def want_armor_item(b):
        setname, _, part = b.partition('_')
        return (setname in ARMOR_SETS and part in ARMOR_PARTS) or b.startswith('wolf_armor')

    def want_block(b):
        return b.startswith('wool_colored_') or b.startswith('glass')

    # --- blocks: wool + glass --------------------------------------------
    bdir = os.path.join(CPVP, 'textures/blocks')
    for f in sorted(os.listdir(bdir)):
        if f.endswith('.png') and not denied(f[:-4]) and want_block(f[:-4]):
            put('textures/blocks/' + f, open(os.path.join(bdir, f), 'rb').read())
            stats['blocks'] += 1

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
            stats['tools'] += 1
        elif want_armor_item(b):
            put('textures/items/' + f, open(os.path.join(idir, f), 'rb').read())
            stats['armor_items'] += 1
    sh = os.path.join(idir, 'shears.png')
    if os.path.exists(sh):
        put('textures/items/shears.png', open(sh, 'rb').read())
        stats['tools'] += 1

    # --- armour wear layers ----------------------------------------------
    adir = os.path.join(CPVP, 'textures/models/armor')
    if os.path.isdir(adir):
        for f in sorted(os.listdir(adir)):
            if not f.endswith('.png') or denied(f[:-4]):
                continue
            if any(f.startswith(a) for a in ARMOR_LAYERS):
                put('textures/models/armor/' + f, open(os.path.join(adir, f), 'rb').read())
                stats['armor_layers'] += 1

    # --- hotbar / slot highlight -----------------------------------------
    udir = os.path.join(CPVP, 'textures/ui')
    for stem in (['hotbar_%d' % i for i in range(9)] +
                 ['hotbar_start_cap', 'hotbar_end_cap', 'selected_hotbar_slot',
                  'highlight_slot', 'pocket_ui_highlight_slot',
                  'pocket_ui_highlight_selected_slot']):
        for ext in ('.png', '.json'):
            src = os.path.join(udir, stem + ext)
            if os.path.exists(src):
                put('textures/ui/' + stem + ext, open(src, 'rb').read())
                stats['ui'] += 1

    # --- sounds -----------------------------------------------------------
    sdir = os.path.join(CPVP, 'sounds')
    for dp, _, fs in os.walk(sdir):
        for f in fs:
            if not f.endswith('.ogg') or 'music' in dp:
                continue
            full = os.path.join(dp, f)
            rel = 'sounds/' + os.path.relpath(full, sdir).replace(os.sep, '/')
            put(rel, open(full, 'rb').read())
            stats['sounds'] += 1
    # no sound_definitions.json on purpose: the client's .ogg files replace
    # the sound at paths vanilla already binds (sounds/dig/cloth1 -> dig.cloth).
    # Shipping the client's table would drop every other sound in the game.

    stage = DARK + '.stage'
    zipedit.apply_to_file(DARK, stage, repl)
    zipedit.add_files(stage, OUT, new)
    os.remove(stage)

    print('=> %s  (%.2f МБ)' % (os.path.basename(OUT), os.path.getsize(OUT) / 1e6))
    print('   из Client PVP:', stats)
    return OUT


if __name__ == '__main__':
    main()
