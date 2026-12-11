#!/usr/bin/env python3
"""Dark Mode + the useful half of CLIENT PVP, as one resource pack.

Dark Mode half  : rebuilt from Mojang 1.26.60 art (see build_dark.py).
CLIENT PV P half, per the brief:
    wool, glass (incl. panes), hotbar frame + selected-slot highlight,
    pickaxes, axes, shovels, hoes, all armour, shears, sounds.
  * swords / spears / mace are NOT shipped;
  * netherite tools are NOT shipped  (their vanilla art is used);
  * the crosshair is NOT shipped and ui/hud_screen.json is not overridden.
"""
import json, os, shutil, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import util, pak, darken, sounds, texture_meta as tm
from lib.util import ensure, copy, dump_json

PACK = os.path.join(util.WORK, 'build', 'DarkClientPvP')
NAME = 'Dark Mode + Client PvP'
DESC = 'Dark Mode (1.26.60 rebuild) fused with CLIENT PVP items, UI and sounds'
# own identity: it must differ from the standalone Dark Mode pack, otherwise
# the game treats both as the same pack and the second import silently
# replaces / refuses the first one
UUID_HEADER = '88589377-13a5-4647-97e6-2d6ee0888c8d'
UUID_MODULE = '7142cc09-7ff5-4646-a66b-7970ad2e9054'
VERSION = [1, 0, 0]
MIN_ENGINE = [1, 26, 0]

WOOL = ['white', 'orange', 'magenta', 'light_blue', 'yellow', 'lime', 'pink',
        'gray', 'silver', 'cyan', 'purple', 'blue', 'brown', 'green', 'red', 'black']
GLASS = ['', '_white', '_orange', '_magenta', '_light_blue', '_yellow', '_lime',
         '_pink', '_gray', '_silver', '_cyan', '_purple', '_blue', '_brown',
         '_green', '_red', '_black']
TIERS = ['wood', 'stone', 'copper', 'iron', 'gold', 'diamond']        # no netherite
TOOLS = ['pickaxe', 'axe', 'shovel', 'hoe']                            # no sword/spear/mace
ARMOR_SETS = ['leather', 'chainmail', 'iron', 'gold', 'diamond', 'netherite', 'turtle']
ARMOR_PARTS = ['helmet', 'chestplate', 'leggings', 'boots']
ARMOR_LAYERS = ['cloth', 'chain', 'iron', 'gold', 'diamond', 'leather', 'turtle']

DENY_TOKENS = ('_sword', 'sword_', 'spear', 'mace', 'netherite', 'netherite_',
               'crosshair', 'cross_hair', 'cursor')


def want_block(name):
    base = name[:-4]
    if any(b in base for b in DENY_TOKENS):
        return False
    if base.startswith('wool_colored_'):
        return True
    if base.startswith('glass'):
        return True
    return False


def want_item(name):
    base = name[:-4]
    if any(b in base for b in DENY_TOKENS):
        return False
    if base in ('shears',):
        return True
    tier, _, tool = base.partition('_')
    if tier in TIERS and tool in TOOLS:
        return True
    setname, _, part = base.partition('_')
    if setname in ARMOR_SETS and part in ARMOR_PARTS:
        return True
    return False


def manifest():
    return {
        'format_version': 2,
        'header': {
            'name': 'pack.name', 'description': 'pack.description',
            'uuid': UUID_HEADER, 'version': VERSION, 'min_engine_version': MIN_ENGINE,
        },
        'modules': [{'type': 'resources', 'uuid': UUID_MODULE, 'version': VERSION}],
        'metadata': {'authors': ['Simply Brilliant', 'Flawers1338']},
    }


def texts():
    ensure(os.path.join(PACK, 'texts'))
    with open(os.path.join(PACK, 'texts', 'en_US.lang'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('pack.name=%s\n' % NAME)
        f.write('pack.description=%s\n' % DESC)
    dump_json(os.path.join(PACK, 'texts', 'languages.json'), ['en_US'], indent=None)
    # NOTE: no splashes.json - that file does not exist in a resource pack,
    # it belongs to behaviour/pack settings. Shipping it made some clients
    # refuse the .mcpack on import.


def build_ui_from_dark():
    """Reuse the exact Dark Mode output: UI art *and* the UI patch json.

    The json is what turns the interface dark (panel colours, text colours,
    toggle states).  Shipping only the png turned the pack into "dark art on
    a still-light UI", which is why text vanished against light panels.
    """
    root = os.path.join(util.WORK, 'build', 'DarkModeV2')
    dark = os.path.join(root, 'textures')
    for dp, _, fs in os.walk(dark):
        rel = os.path.relpath(dp, dark)
        for f in fs:
            copy(os.path.join(dp, f), os.path.join(PACK, 'textures', rel, f))
    src_ui = os.path.join(root, 'ui')
    dst_ui = ensure(os.path.join(PACK, 'ui'))
    for f in sorted(os.listdir(src_ui)):
        if f.endswith('.json'):
            copy(os.path.join(src_ui, f), os.path.join(dst_ui, f))


def overlay_pvp_ui():
    """Client PVP hotbar frame + selected slot, drawn over the dark UI."""
    src = pak.clientpvp('textures', 'ui')
    dst = os.path.join(PACK, 'textures', 'ui')
    names = ['hotbar_%d.png' % i for i in range(9)]
    names += ['hotbar_start_cap.png', 'hotbar_start_cap.json',
              'hotbar_end_cap.png', 'hotbar_end_cap.json', 'selected_hotbar_slot.png']
    # slot highlight is part of the PvP hotbar set: the dark-mode pass turned
    # the purple/green rings into flat #111, which kills the selection entirely
    names += ['pocket_ui_highlight_slot.png', 'pocket_ui_highlight_slot.json',
              'pocket_ui_highlight_selected_slot.png', 'pocket_ui_highlight_selected_slot.json',
              'highlight_slot.png']
    n = 0
    for f in names:
        s = os.path.join(src, f)
        if not os.path.exists(s):
            continue
        d = os.path.join(dst, f)
        if f == 'highlight_slot.png':
            # 18x18 art on vanilla's 1x1 nineslice entry -> keep the art, use
            # the matching nineslice so the ring does not stretch weirdly
            copy(s, d)
            dump_json(os.path.join(dst, 'highlight_slot.json'),
                      {'nineslice_size': 1, 'base_size': [1, 1]})
            n += 1
            continue
        if f.endswith('.json'):
            # PvP ships base_size [1,1,1,1] for a 1x22 cap, which makes the
            # nine-slice inconsistent; the vanilla numbers fit the same art
            j = util.load_jsonc(s)
            j['base_size'] = [1, 22, 1, 22]
            dump_json(d, j)
        else:
            # verbatim: the Client PvP frame is already near-black, and
            # darkening it would lift #000 to #111 and wash out the purple ring
            copy(s, d)
        n += 1
    return n


def build_blocks():
    src = pak.clientpvp('textures', 'blocks')
    dst = ensure(os.path.join(PACK, 'textures', 'blocks'))
    n = 0
    for f in sorted(os.listdir(src)):
        if f.endswith('.png') and want_block(f):
            copy(os.path.join(src, f), os.path.join(dst, f)); n += 1
    return n


def build_items():
    src = pak.clientpvp('textures', 'items')
    dst = ensure(os.path.join(PACK, 'textures', 'items'))
    n = 0
    for f in sorted(os.listdir(src)):
        if f.endswith('.png') and want_item(f):
            copy(os.path.join(src, f), os.path.join(dst, f)); n += 1
    return n


def build_armor_layers():
    src = pak.clientpvp('textures', 'models', 'armor')
    dst = ensure(os.path.join(PACK, 'textures', 'models', 'armor'))
    n = 0
    for f in sorted(os.listdir(src)):
        base = f[:-4]
        if not f.endswith('.png') or 'netherite' in base:
            continue
        if any(base.startswith(a) for a in ARMOR_LAYERS):
            copy(os.path.join(src, f), os.path.join(dst, f)); n += 1
    return n


def build_armor_wearable():
    """Nothing: the armour art rides on Mojang's own attachables.

    The donated attachables cannot be shipped as-is. They point at
    `materials.default = entity_emissive_alpha`, a material that exists
    nowhere in 1.26.60, and at `textures/enchanted_item_glint` which is not
    a real file either (Mojang uses textures/misc/enchanted_actor_glint).
    Both would render the armour as a magenta/black error or drop it.

    They are also redundant: vanilla attachables already read
    textures/models/armor/<set>_1|_2 with geometry.humanoid.armor.*, which is
    exactly the paths this pack overwrites with the PvP art.
    """
    return 0


def build_atlases():
    """No atlas overrides: every texture we ship sits on its canonical vanilla
    path, so Mojang's own item_texture/terrain_texture already resolves it and
    there is nothing that can go stale (this is what broke the donated packs)."""
    return {}


def main():
    if os.path.isdir(PACK):
        shutil.rmtree(PACK)
    ensure(PACK)
    dump_json(os.path.join(PACK, 'manifest.json'), manifest())
    icon = os.path.join(util.ROOT, 'assets', 'pack_icon_darkpvp.png')
    copy(icon if os.path.exists(icon) else pak.vanilla('pack_icon.png'),
         os.path.join(PACK, 'pack_icon.png'))
    texts()
    build_ui_from_dark()
    hpvp = overlay_pvp_ui()
    nb = build_blocks()
    ni = build_items()
    na = build_armor_layers()
    build_armor_wearable()
    atlases = build_atlases()
    nsnd = sounds.copy_sounds(util.CPVP, PACK)
    nchanged = sounds.build(PACK)
    total = sum(1 for _ in util.rel_files(PACK))
    print('DarkClientPvP: %d files' % total)
    print('  pvp ui: %d  blocks: %d  items: %d  armor layers: %d' % (hpvp, nb, ni, na))
    print('  sounds: %d files, %d events wired' % (len(nsnd), nchanged))
    print('  sound refs missing:', sounds.verify(PACK))
    print('  stray atlas files:', [f for f in ('item_texture.json', 'terrain_texture.json') if os.path.exists(os.path.join(PACK, 'textures', f))])
    return PACK


if __name__ == '__main__':
    main()
