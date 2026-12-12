#!/usr/bin/env python3
"""Dark Mode, rebuilt on Dark-UI-Mode v1.1.6 (open, no brarchive).

The shipped v1.1.6 pack does not load on 1.26.60 at all: nine UI patch keys
point at controls that cannot be patched.  In Bedrock a single unresolvable
key aborts the whole screen, and one bad screen aborts the pack, which is why
the user sees "не удалось проанализировать файл JSON" instead of a dark UI.

What is wrong in v1.1.6 and what this build does:

  1. ui_template_buttons.json - light_text_button / light_content_button /
     no_background_content_button are *aliases* in vanilla
     (`light_text_button@light_button_assets`), and an alias cannot be
     patched by its short name.  Same art, so the alias entries are dropped.

  2. ui_template_toggles.json - same story for dark_template_toggle,
     light_template_toggle, dark_ui_toggle_collection.

  3. inventory_screen.json - the pack targets
     `tab_content/tab_content_search_bar_panel/items_panel`; the real path is
     `tab_content/controls/tab_content_search_bar_panel/controls/items_panel`.
     The `modifications` block it used does not exist in 1.26.60 either, so
     the entry is dropped (it only removed a shadow overlay).

  4. horse_screen_pocket.json - `armor_image` does not exist; the control is
     `horse_armor_image` / `nautilus_armor_image`.

  5. store_data_driven_screen.json - `default_styled_button_text_label` is an
     alias; the alias-less form cannot be patched.

  6. store_promo_timeline_screen.json - the path is missing its `controls`
     step: `promo_banner_holiday_panel/controls/banner_full_button@...`.

  7. ui/_global_variables.json - `$dark_toggle_default_text_color` is not
     defined by vanilla or by the pack, so every toggle that references it
     resolves to nothing.  Defined here as white.

  8. manifest - min_engine_version was [1,21,100]; bumped to [1,26,0] as asked.
"""
import json, os, re, shutil, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import util, pak, darken
from lib.util import ensure, copy, dump_json

SRC = '/tmp/darkui/pack'
PACK = os.path.join(util.WORK, 'build', 'DarkModeV2')
NAME = 'Dark UI Mode'
DESC = 'Dark UI Mode for Bedrock 1.26.60'
UUID_HEADER = '4c7f2eb2-5cf4-43cd-ade0-9c645778b610'   # keep the author's id
UUID_MODULE = '4330f4c6-f77d-434f-abca-12422796e98b'
VERSION = [1, 1, 7]
MIN_ENGINE = [1, 26, 0]


def manifest():
    return {
        'format_version': 2,
        'header': {
            'name': NAME, 'description': DESC,
            'uuid': UUID_HEADER, 'version': VERSION, 'min_engine_version': MIN_ENGINE,
        },
        'modules': [{'type': 'resources', 'uuid': UUID_MODULE, 'version': VERSION}],
        'metadata': {'authors': ['DEV AV', 'rebuilt for 1.26.60']},
    }


def keys(obj, path=''):
    out = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.add(path + k)
            out |= keys(v, path + k + '/')
    elif isinstance(obj, list):
        for v in obj:
            out |= keys(v, path)
    return out


def vanilla_keys(name):
    p = pak.vanilla('ui', name)
    return keys(util.load_jsonc(p)) if os.path.exists(p) else set()


def prune_ui(path, report):
    """Drop every patch key that vanilla 1.26.60 does not define."""
    j = util.load_jsonc(path)
    name = os.path.basename(path)
    valid = vanilla_keys(name)
    ns = j.get('namespace')
    kept, dropped = {}, []
    for k, v in j.items():
        if k == 'namespace':
            kept[k] = v
        elif k in valid:
            kept[k] = v
        else:
            dropped.append(k)
    if dropped:
        report.append((name, 'dropped', dropped))
    dump_json(path, kept)
    return len(kept) - (1 if ns else 0)


def fix_horse_pocket(path, report):
    j = util.load_jsonc(path)
    if 'armor_image' in j:
        del j['armor_image']
        j['horse_armor_image'] = {'alpha': 1.0}
        j['nautilus_armor_image'] = {'alpha': 1.0}
        report.append(('horse_screen_pocket.json', 'retargeted',
                       ['armor_image -> horse_armor_image, nautilus_armor_image']))
    dump_json(path, j)


def fix_promo(path, report):
    j = util.load_jsonc(path)
    bad = 'promo_banner_holiday_panel/banner_full_button'
    good = 'promo_banner_holiday_panel/controls/banner_full_button@common.button'
    if bad in j:
        j[good] = j.pop(bad)
        report.append(('store_promo_timeline_screen.json', 'retargeted', [bad, '->', good]))
    dump_json(path, j)


def fix_globals(path, report):
    j = util.load_jsonc(path)
    missing = '$dark_toggle_default_text_color'
    if missing not in j:
        j[missing] = [1.0, 1.0, 1.0]
        report.append(('_global_variables.json', 'added', [missing]))
    dump_json(path, j)


# --- never ship these: the crosshair itself stays vanilla -------------------
DENY_UI = {
    'thumbnail_crosshair', 'crossout',
    'cursor', 'cursor_gamecore', 'cursor_pc',
}


def ui_texture_refs():
    """Every textures/ui/<name> the vanilla UI tree actually references."""
    refs = set()
    for dp, _, fs in os.walk(os.path.join(util.VANILLA, 'ui')):
        for f in fs:
            if not f.endswith('.json'):
                continue
            p = os.path.join(dp, f)
            s = open(p, encoding='utf-8-sig', errors='ignore').read()
            for m in re.finditer(r'textures/ui/([A-Za-z0-9_\-/\.]+)', s):
                refs.add(m.group(1).rstrip('.'))
    return refs


def darken_rest(dst_textures):
    """Darken the vanilla UI textures the donated pack left out."""
    dst_ui = os.path.join(dst_textures, 'ui')
    have = {f.rsplit('.', 1)[0] for f in os.listdir(dst_ui)}
    # the donated pack ships a recoloured crosshair preview - drop it
    for name in DENY_UI:
        p = os.path.join(dst_ui, name + '.png')
        if os.path.exists(p):
            os.remove(p)
        have.discard(name)
    src_ui = os.path.join(util.VANILLA, 'textures', 'ui')
    made = 0
    for rel in sorted(ui_texture_refs()):
        if rel in have or rel in DENY_UI:
            continue
        src = os.path.join(src_ui, rel + '.png')
        if not os.path.exists(src):
            continue
        name = os.path.basename(rel) + '.png'
        dst = os.path.join(dst_ui, name)
        pair = os.path.join(src_ui, rel + '.json')
        try:
            darken.darken_file(src, dst, has_nineslice=os.path.exists(pair))
            made += 1
        except Exception:
            pass
    return made


def main():
    if os.path.isdir(PACK):
        shutil.rmtree(PACK)
    ensure(PACK)
    dump_json(os.path.join(PACK, 'manifest.json'), manifest())
    icon = os.path.join(util.ROOT, 'assets', 'pack_icon_darkpvp.png')
    copy(icon if os.path.exists(icon) else os.path.join(SRC, 'pack_icon.png'),
         os.path.join(PACK, 'pack_icon.png'))

    # art is shipped verbatim - it is open PNG, no brarchive anywhere.
    # everything the author did NOT touch is darkened with the same recipe
    # that was validated earlier, so the UI is uniformly dark instead of
    # dark-with-bright-islands.
    shutil.copytree(os.path.join(SRC, 'textures'), os.path.join(PACK, 'textures'))
    extra = darken_rest(os.path.join(PACK, 'textures'))

    report = []
    udst = ensure(os.path.join(PACK, 'ui'))
    for f in sorted(os.listdir(os.path.join(SRC, 'ui'))):
        if f.endswith('.json'):
            copy(os.path.join(SRC, 'ui', f), os.path.join(udst, f))
    for f in sorted(os.listdir(udst)):
        p = os.path.join(udst, f)
        if f == '_global_variables.json':
            fix_globals(p, report)
        elif f == 'horse_screen_pocket.json':
            fix_horse_pocket(p, report)
        elif f == 'store_promo_timeline_screen.json':
            fix_promo(p, report)
        else:
            prune_ui(p, report)

    # verify: no surviving patch key may be invalid
    bad_total = 0
    for f in sorted(os.listdir(udst)):
        if not f.endswith('.json') or f.startswith('_'):
            continue
        j = util.load_jsonc(os.path.join(udst, f))
        valid = vanilla_keys(f)
        bad = [k for k in j if k != 'namespace' and k not in valid]
        if bad:
            bad_total += len(bad)
            print('  !! %s still invalid: %s' % (f, bad))

    total = sum(1 for _ in util.rel_files(PACK))
    print('DarkModeV2: %d files' % total)
    print('  дозалито своих затемнений: %d' % extra)
    for r in report:
        print('  %-32s %-11s %s' % (r[0], r[1], r[2]))
    print('невалидных патчей осталось:', bad_total)
    return PACK


if __name__ == '__main__':
    main()
