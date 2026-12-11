#!/usr/bin/env python3
"""Noble PVP - same art, but actually loadable on 1.26.60.

What was broken in the donated 1.0.36 build (and is fixed here):

  1. ui/inventory_screen.json patched four controls that only existed in older
     UI trees:
         player_armor_panel/player_bg              -> patch the real path instead
         player_armor_panel/player_preview_border  -> patch the real path instead
         center_fold/center_bg                     -> transparent anyway, dropped
         toolbar_background                        -> does not exist on 1.26.60
     A single invalid patch key aborts the whole screen, which is exactly the
     "не удается найти элемент управления center_fold/center_bg" crash.

  2. ui/pause_screen.json patched the_icon_panel/stacked_column, pause_screen_menu
     and info_panel - none of them exist on 1.26.60. The changelog popup that
     needed them is not shipped either, so those patches are removed.

  3. ui/hud_screen.json used the {"operation": "insert_front", "value": {...}}
     form (value must be a list). 1.26.60 has no modification-based patching,
     so the p-subpack custom inventory overlay is dropped; the vanilla HUD stays.

  4. textures/terrain_texture.json pointed at textures/blocks/cake, which is not
     a packed terrain texture in 1.26.60 (the cake item art lives under items/),
     so every candle-cake entry lost its texture. Those entries now use the
     vanilla cake block faces.
"""
import json, os, shutil, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import util, pak
from lib.util import ensure, copy, dump_json

PACK = os.path.join(util.WORK, 'build', 'NoblePVP')
SRC = pak.noble('subpacks')
NAME = 'Noble PVP Texture Pack'
DESC = 'Suggest New Features: http://discord.giggleblock.com'
UUID_HEADER = 'fa922e2c-d912-4ca1-af61-e929ca0f1da3'      # keep their identity
UUID_MODULE = 'bd789cbc-1327-4481-8d42-6284e68528bb'
VERSION = [1, 0, 37]
MIN_ENGINE = [1, 26, 0]

SUBPACKS = [
    ('d', '§cAdventure §7(§fL§7) §cOptimized §7(§fM§7) §cDefault §7(§fR§7)', 8),
    ('o', '§132x §7(§fL§7) §932x §7(§fM§7) §916x §7(§fR§7)', 4),
    ('p', '§1PvP Mode §7(§fL§7) §1PvP §7(§fM§7) §1PvP §7(§fR§7)', 2),
]


def manifest():
    return {
        'format_version': 2,
        'header': {
            'name': 'pack.name', 'description': 'pack.description',
            'uuid': UUID_HEADER, 'version': VERSION, 'min_engine_version': MIN_ENGINE,
        },
        'modules': [{'type': 'resources', 'uuid': UUID_MODULE, 'version': VERSION}],
        'metadata': {'authors': ['Noble PVP']},
        'subpacks': [
            {'folder_name': f, 'name': n, 'memory_tier': t} for f, n, t in SUBPACKS
        ],
    }


# ---------------------------------------------------------------- ui fixes ---
def fix_inventory_screen(path):
    j = util.load_jsonc(path)
    fixed = {}
    for key, patch in j.items():
        if key == 'player_armor_panel/player_bg':
            fixed['player_armor_panel/controls/player_bg'] = patch
        elif key == 'player_armor_panel/player_preview_border':
            fixed['player_armor_panel/controls/player_preview_border'] = patch
        elif key in ('center_fold/center_bg', 'toolbar_background'):
            continue                      # no such control on 1.26.60
        else:
            fixed[key] = patch
    dump_json(path, fixed)
    return sorted(fixed)


def strip_invalid_patches(path, valid_prefixes):
    """Drop every patch key whose control does not exist in vanilla 1.26.60."""
    j = util.load_jsonc(path)
    kept = {k: v for k, v in j.items() if k in valid_prefixes}
    dump_json(path, kept)
    return sorted(kept)


def vanilla_control_index():
    """All control paths that exist across the 1.26.60 ui tree, per file."""
    cache = {}

    def walk(obj, path, out):
        if isinstance(obj, dict):
            for k, v in obj.items():
                out.add(path + k)
                walk(v, path + k + '/', out)
        elif isinstance(obj, list):
            for v in obj:
                walk(v, path, out)

    def index(name):
        if name not in cache:
            p = pak.vanilla('ui', name)
            out = set()
            if os.path.exists(p):
                walk(util.load_jsonc(p), '', out)
            cache[name] = out
        return cache[name]

    return index


def fix_pause_screen(path, idx):
    """The pause-screen patch only adds the changelog popup.

    Its controls live in ui/spmax/changelog_popup.json (namespace
    custom_changelog_popup), and that whole feature is dropped here: the
    patch keys it needs (the_icon_panel/stacked_column, pause_screen_menu,
    info_panel) no longer exist on 1.26.60, and leaving the patch in place
    with spmax removed would throw "unknown namespace" instead of the
    original bug. Dropping the feature is what keeps the screen loading.
    """
    os.remove(path)
    return ['removed (changelog popup feature)']


def drop_hud_screen(path):
    os.remove(path)
    return []


# ------------------------------------------------------------ texture fixes --
CAKE_KEYS = None


def fix_terrain_texture(path):
    j = util.load_jsonc(path)
    td = j.get('texture_data', {})
    fixed = []
    for k, v in list(td.items()):
        tx = v.get('textures') if isinstance(v, dict) else v
        single = not isinstance(tx, list)
        items = [tx] if single else list(tx)
        changed = False
        for i, t in enumerate(items):
            p = t.get('path') if isinstance(t, dict) else t
            if p == 'textures/blocks/cake':
                items[i] = 'textures/blocks/cake_side'
                changed = True
        if changed:
            v = dict(v) if isinstance(v, dict) else {}
            v['textures'] = items[0] if single else items
            td[k] = v
            fixed.append(k)
    j['texture_data'] = td
    dump_json(path, j)
    return fixed


def fix_item_texture(path):
    j = util.load_jsonc(path)
    td = j.get('texture_data', {})
    dropped = []
    if 'camera' in td:
        del td['camera']            # the art was never shipped
        dropped.append('camera')
    j['texture_data'] = td
    dump_json(path, j)
    return dropped


def main():
    if os.path.isdir(PACK):
        shutil.rmtree(PACK)
    ensure(PACK)
    dump_json(os.path.join(PACK, 'manifest.json'), manifest())
    copy(pak.noble('pack_icon.png'), os.path.join(PACK, 'pack_icon.png'))

    # texts
    ensure(os.path.join(PACK, 'texts'))
    copy(pak.noble('texts/en_US.lang'), os.path.join(PACK, 'texts/en_US.lang'))
    copy(pak.noble('texts/languages.json'), os.path.join(PACK, 'texts/languages.json'))

    idx = vanilla_control_index()
    report = {}
    for sub, _, _ in SUBPACKS:
        src = os.path.join(SRC, sub)
        dst = os.path.join(PACK, 'subpacks', sub)
        if not os.path.isdir(src):
            continue
        shutil.copytree(src, dst)
        r = {}
        inv = os.path.join(dst, 'ui', 'inventory_screen.json')
        if os.path.exists(inv):
            r['inventory'] = fix_inventory_screen(inv)
        pau = os.path.join(dst, 'ui', 'pause_screen.json')
        if os.path.exists(pau):
            r['pause'] = fix_pause_screen(pau, idx)
        hud = os.path.join(dst, 'ui', 'hud_screen.json')
        if os.path.exists(hud):
            r['hud'] = drop_hud_screen(hud)
        tt = os.path.join(dst, 'textures', 'terrain_texture.json')
        if os.path.exists(tt):
            r['terrain_cake'] = fix_terrain_texture(tt)
        it = os.path.join(dst, 'textures', 'item_texture.json')
        if os.path.exists(it):
            r['item_dropped'] = fix_item_texture(it)
        report[sub] = r

    # ui/_ui_defs.json in the p-subpack pointed at the removed spmax popups
    pdir = os.path.join(PACK, 'subpacks', 'p')
    uid = os.path.join(pdir, 'ui', '_ui_defs.json')
    if os.path.exists(uid):
        j = util.load_jsonc(uid)
        j['ui_defs'] = [d for d in j.get('ui_defs', []) if 'spmax' not in d]
        if j['ui_defs']:
            dump_json(uid, j)
        else:
            os.remove(uid)
    spmax = os.path.join(pdir, 'ui', 'spmax')
    if os.path.isdir(spmax):
        shutil.rmtree(spmax)
    if os.path.isdir(pdir):
        for dp, dns, fns in os.walk(pdir, topdown=False):
            if dp != pdir and not os.listdir(dp):
                os.rmdir(dp)

    total = sum(1 for _ in util.rel_files(PACK))
    print('NoblePVP: %d files' % total)
    for k, v in report.items():
        print('  subpack %s: %s' % (k, v))
    return PACK


if __name__ == '__main__':
    main()
