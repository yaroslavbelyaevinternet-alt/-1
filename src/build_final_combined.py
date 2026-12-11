#!/usr/bin/env python3
"""Dark Mode + the Client PVP subset, built on top of the working Dark pack.

Same rule as build_final.py: the donated container is never rebuilt, only
extended.  Every pixel of Dark Mode stays exactly as shipped, and the Client
PVP art / sounds are appended on top.
"""
import json, os, shutil, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import util, pak, zipedit, sounds

BASE = os.path.join(util.OUT, 'Dark.UI.Mode.v1.2.0.mcpack')
PACK = os.path.join(util.WORK, 'build', 'FinalCombined')
OUT = os.path.join(util.OUT, 'Dark.Mode.Client.PvP.v1.2.0.mcpack')
ICON = os.path.join(util.ROOT, 'assets', 'pack_icon_darkpvp.png')

UUID_HEADER = '88589377-13a5-4647-97e6-2d6ee0888c8d'
UUID_MODULE = '7142cc09-7ff5-4646-a66b-1970ad2e9054'
VERSION = [1, 2, 0]
MIN_ENGINE = [1, 26, 0]

TIERS = ['wood', 'stone', 'copper', 'iron', 'gold', 'diamond']
TOOLS = ['pickaxe', 'axe', 'shovel', 'hoe']
ARMOR_SETS = ['leather', 'chainmail', 'iron', 'gold', 'diamond', 'turtle']
ARMOR_PARTS = ['helmet', 'chestplate', 'leggings', 'boots']
ARMOR_LAYERS = ['cloth', 'chain', 'iron', 'gold', 'diamond', 'leather', 'turtle']
DENY = ('_sword', 'sword_', 'spear', 'mace', 'netherite', 'crosshair', 'cross_hair', 'cursor')


def want_block(name):
    base = name[:-4]
    if any(b in base for b in DENY):
        return False
    return base.startswith('wool_colored_') or base.startswith('glass')


def want_item(name):
    base = name[:-4]
    if any(b in base for b in DENY):
        return False
    if base == 'shears':
        return True
    tier, _, tool = base.partition('_')
    if tier in TIERS and tool in TOOLS:
        return True
    setname, _, part = base.partition('_')
    return setname in ARMOR_SETS and part in ARMOR_PARTS


def manifest():
    return {
        'format_version': 2,
        'header': {'name': 'Dark Mode + Client PvP',
                   'description': 'Dark UI Mode 1.2.0 with Client PvP tools, wool, glass and sounds',
                   'uuid': UUID_HEADER, 'version': VERSION, 'min_engine_version': MIN_ENGINE},
        'modules': [{'type': 'resources', 'uuid': UUID_MODULE, 'version': VERSION}],
        'metadata': {'authors': ['DEV AV', 'Simply Brilliant', 'Flawers1338']},
    }


def main():
    if os.path.isdir(PACK):
        shutil.rmtree(PACK)
    os.makedirs(PACK)

    repl = {}
    report = {}

    # manifest / icon are replacements of existing entries
    repl['manifest.json'] = json.dumps(manifest(), indent=2).encode()
    repl['pack_icon.png'] = open(ICON, 'rb').read()

    # --- Client PVP art: appended, never replacing Dark Mode art -------------
    src_blocks = pak.clientpvp('textures', 'blocks')
    nb = 0
    for f in sorted(os.listdir(src_blocks)):
        if f.endswith('.png') and want_block(f):
            repl['textures/blocks/' + f] = open(os.path.join(src_blocks, f), 'rb').read()
            nb += 1

    src_items = pak.clientpvp('textures', 'items')
    ni = 0
    for f in sorted(os.listdir(src_items)):
        if f.endswith('.png') and want_item(f):
            repl['textures/items/' + f] = open(os.path.join(src_items, f), 'rb').read()
            ni += 1

    src_armor = pak.clientpvp('textures', 'models', 'armor')
    na = 0
    for f in sorted(os.listdir(src_armor)):
        base = f[:-4]
        if f.endswith('.png') and 'netherite' not in base and any(base.startswith(a) for a in ARMOR_LAYERS):
            repl['textures/models/armor/' + f] = open(os.path.join(src_armor, f), 'rb').read()
            na += 1

    # --- hotbar + slot highlight (verbatim, not darkened) -------------------
    src_ui = pak.clientpvp('textures', 'ui')
    names = ['hotbar_%d.png' % i for i in range(9)]
    names += ['hotbar_start_cap.png', 'hotbar_start_cap.json',
              'hotbar_end_cap.png', 'hotbar_end_cap.json', 'selected_hotbar_slot.png',
              'pocket_ui_highlight_slot.png', 'pocket_ui_highlight_slot.json',
              'pocket_ui_highlight_selected_slot.png', 'pocket_ui_highlight_selected_slot.json',
              'highlight_slot.png']
    nh = 0
    for f in names:
        s = os.path.join(src_ui, f)
        if not os.path.exists(s):
            continue
        if f.endswith('.json'):
            j = util.load_jsonc(s)
            if 'base_size' in j:
                j['base_size'] = [1, 22, 1, 22] if 'cap' in f else j['base_size']
            repl['textures/ui/' + f] = json.dumps(j, indent=2).encode()
        else:
            repl['textures/ui/' + f] = open(s, 'rb').read()
        nh += 1
    if 'highlight_slot.png' in [n for n in names]:
        repl['textures/ui/highlight_slot.json'] = json.dumps(
            {'nineslice_size': 1, 'base_size': [1, 1]}, indent=2).encode()

    # --- sounds: files + a full sound_definitions built from vanilla --------
    rep_sounds = {}
    for rel in sounds.SINGLE_EVENTS.values():
        s = os.path.join(util.CPVP, 'sounds', rel + '.ogg')
        if os.path.exists(s):
            rep_sounds['sounds/%s.ogg' % rel] = open(s, 'rb').read()
    for table in (sounds.DIG_EVENTS, sounds.MISC_EVENTS, sounds.ATTACK_EVENTS):
        for folder in table.values():
            for i in range(1, 7):
                rel = 'sounds/%s%d.ogg' % (folder, i)
                s = os.path.join(util.CPVP, rel)
                if os.path.exists(s):
                    rep_sounds[rel] = open(s, 'rb').read()

    # build sound_definitions into a scratch dir so the helper can see the oggs
    scratch = os.path.join(PACK, 'sounds')
    for rel, data in rep_sounds.items():
        p = os.path.join(PACK, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(data)
    sounds.build(PACK)
    sd = open(os.path.join(scratch, 'sound_definitions.json'), 'rb').read()
    rep_sounds['sounds/sound_definitions.json'] = sd

    all_add = {**repl, **rep_sounds}
    # entries already present in the base archive must be replaced, not added
    base_entries = {e['name'] for e in zipedit.read_entries(open(BASE, 'rb').read())}
    replacements = {k: v for k, v in all_add.items() if k in base_entries and not k.endswith('/')}
    additions = {k: v for k, v in all_add.items() if k not in base_entries}

    tmp = OUT + '.stage'
    zipedit.apply_to_file(BASE, tmp, replacements)
    zipedit.add_files(tmp, OUT, additions)
    os.remove(tmp)

    report = dict(blocks=nb, items=ni, armor=na, ui=nh, sounds=len(rep_sounds))
    print('=> %s (%d файлов, %.2f МБ)' % (os.path.basename(OUT),
          len(zipedit.read_entries(open(OUT, 'rb').read())) - sum(
              1 for e in zipedit.read_entries(open(OUT, 'rb').read()) if e['is_dir']),
          os.path.getsize(OUT) / 1e6))
    print('   ', report)
    return OUT


if __name__ == '__main__':
    main()
