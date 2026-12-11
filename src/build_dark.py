#!/usr/bin/env python3
"""Dark Mode - full dark UI re-skin of vanilla 1.26.60 art.

Everything is regenerated from the official Mojang samples for v1.26.60.5, so
there is no binary/encrypted __brarchive involved and the pack parses cleanly on
1.26.60 (the donated Dark Mode 1.0.1 crashed there with
"how_to_play_common.json: не удалось проанализировать файл JSON").

Hard boundaries:
  * the crosshair is never touched (hud_crosshair_overlay / cursor_renderer are
    not overridden and the art used for it is not shipped);
  * the hotbar frame art and its nine-slice json are copied through untouched.
"""
import json, os, shutil, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import util, pak, darken
from lib.util import ensure, copy, dump_json, zip_pack
from PIL import Image

PACK = os.path.join(util.WORK, 'build', 'DarkMode')
NAME = 'Dark Mode'
DESC = 'By Simply Brilliant - rebuilt for 1.26.60'
UUID_HEADER = '6f65081e-54cc-4405-8260-d8d8c6f6c419'   # same pack identity
UUID_MODULE = 'd153a43f-e957-48c8-83eb-cf2926b71cef'
VERSION = [1, 1, 0]
MIN_ENGINE = [1, 26, 0]

# ---- never ship these: the crosshair and the hotbar frame stay vanilla ------
DENY_UI = {
    # the crosshair lives in textures/ui/cursor.png: ui/hud_crosshair_overlay.json
    # renders it through cursor_renderer, so all three are off limits
    'thumbnail_crosshair.png', 'crossout.png',
    'cursor.png', 'cursor_gamecore.png', 'cursor_pc.png',
    # dead art: no vanilla ui/*.json ever points at textures/ui/sword
    'sword.png',
    'hotbar_0.png', 'hotbar_1.png', 'hotbar_2.png', 'hotbar_3.png', 'hotbar_4.png',
    'hotbar_5.png', 'hotbar_6.png', 'hotbar_7.png', 'hotbar_8.png',
    'hotbar_start_cap.png', 'hotbar_end_cap.png',
    'hotbar_start_cap.json', 'hotbar_end_cap.json',
    'selected_hotbar_slot.png', 'selected_hotbar_slot_old.png',
}

# Textiles that must stay full bright or the pack stops being Dark Mode-ish.
KEEP_WHITE = {'stars_empty_new', 'stars_full_new'}


def build_manifest():
    return {
        'format_version': 2,
        'header': {
            'name': 'pack.name',
            'description': 'pack.description',
            'uuid': UUID_HEADER,
            'version': VERSION,
            'min_engine_version': MIN_ENGINE,
        },
        'modules': [{'type': 'resources', 'uuid': UUID_MODULE, 'version': VERSION}],
        'metadata': {'authors': ['Simply Brilliant'], 'license': 'built for 1.26.60'},
    }


def main():
    if os.path.isdir(PACK):
        shutil.rmtree(PACK)
    ensure(PACK)

    dump_json(os.path.join(PACK, 'manifest.json'), build_manifest())
    copy(pak.vanilla('pack_icon.png'), os.path.join(PACK, 'pack_icon.png'))

    # --- texts -------------------------------------------------------------
    ensure(os.path.join(PACK, 'texts'))
    with open(os.path.join(PACK, 'texts', 'en_US.lang'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('pack.name=%s\n' % NAME)
        f.write('pack.description=%s\n' % DESC)
    dump_json(os.path.join(PACK, 'texts', 'languages.json'), ['en_US'], indent=None)
    # keep their splash lines
    src_splash = os.path.join(util.WORK, 'src_dark_splashes.json')
    if os.path.exists(src_splash):
        copy(src_splash, os.path.join(PACK, 'splashes.json'))

    # --- UI art ------------------------------------------------------------
    ui_src = pak.vanilla('textures', 'ui')
    ui_dst = ensure(os.path.join(PACK, 'textures', 'ui'))
    stats = {'copied': 0, 'darkened': 0, 'skipped': 0}
    for f in sorted(os.listdir(ui_src)):
        src = os.path.join(ui_src, f)
        if not os.path.isfile(src):
            continue
        if f in DENY_UI:
            stats['skipped'] += 1
            continue
        if f.endswith('.png'):
            if os.path.splitext(f)[0] in KEEP_WHITE:
                copy(src, os.path.join(ui_dst, f)); stats['copied'] += 1
            else:
                nine = os.path.exists(os.path.join(ui_src, f[:-4] + '.json'))
                darken.darken_file(src, os.path.join(ui_dst, f), has_nineslice=nine)
                stats['darkened'] += 1
        else:
            copy(src, os.path.join(ui_dst, f)); stats['copied'] += 1

    gui_src = pak.vanilla('textures', 'gui')
    gui_dst = ensure(os.path.join(PACK, 'textures', 'gui'))
    for dp, _, fs in os.walk(gui_src):
        rel = os.path.relpath(dp, gui_src)
        for f in fs:
            src = os.path.join(dp, f)
            dst = os.path.join(gui_dst, rel, f) if rel != '.' else os.path.join(gui_dst, f)
            ensure(os.path.dirname(dst))
            if f.endswith('.png'):
                darken.darken_file(src, dst)
            else:
                copy(src, dst)

    # --- sound definitions: the vanilla block->sound-event wiring -----------
    snd = util.load_jsonc(pak.vanilla('sounds', 'sound_definitions.json'))
    dump_json(os.path.join(ensure(os.path.join(PACK, 'sounds')), 'sound_definitions.json'), snd)
    dump_json(os.path.join(PACK, 'sounds.json'), util.load_jsonc(pak.vanilla('sounds.json')))

    # --- UI text colours ---------------------------------------------------
    # Only the values Mojang already exposes are edited; no screen is patched,
    # so nothing can reference a control that does not exist on 1.26.60.
    ui_json = ensure(os.path.join(PACK, 'ui'))
    gv = util.load_jsonc(pak.vanilla('ui', '_global_variables.json'))
    WHITE = [1.0, 1.0, 1.0]
    LIGHT = [0.88, 0.88, 0.88]
    DIM = [0.62, 0.62, 0.62]
    for k in list(gv):
        if k.startswith('$light_'):
            if k.endswith('_text_color'):
                gv[k] = LIGHT if 'secondary' in k else WHITE
        elif k.startswith('$tab_checked') or k.startswith('$tab_unchecked'):
            gv[k] = WHITE if 'unchecked' in k or 'checked' in k else gv[k]
        elif k in ('$title_text_color', '$pocket_title_text_color',
                   '$main_header_text_color', '$sub_header_text_color',
                   '$generic_button_text_color'):
            gv[k] = WHITE
    gv['$tab_checked_text_color'] = WHITE
    gv['$tab_checked_locked_text_color'] = DIM
    dump_json(os.path.join(ui_json, '_global_variables.json'), gv)

    n = len([1 for _, _ in util.rel_files(PACK)])
    print('DarkMode files: %d  (darkened %d, copied %d, denied %d)'
          % (n, stats['darkened'], stats['copied'], stats['skipped']))
    return PACK


if __name__ == '__main__':
    main()
