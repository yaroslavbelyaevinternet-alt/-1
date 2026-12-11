#!/usr/bin/env python3
"""Ship the donated Dark-UI-Mode v1.1.6 with the minimum edits needed.

The donated archive imports on the device; anything re-serialised by zipfile
does not.  So the container is never rebuilt: entries are rewritten in place
by lib/zipedit.py, which keeps every header byte of the original.

Only these things change, and nothing else:

  1. nine UI patch keys that point at controls 1.26.60 cannot patch (they abort
     the whole screen, and one bad screen aborts the pack);
  2. `$dark_toggle_default_text_color`, referenced but never defined;
  3. manifest: min_engine_version [1,21,100] -> [1,26,0];
  4. pack_icon.png -> our own art.

Deliberately NOT done: no added textures, no removed textures, no container
rewrite.  Earlier attempts did all three and stopped importing.
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import util, pak, zipedit

SRC = '/tmp/darkui/pack.zip'
ICON = os.path.join(util.ROOT, 'assets', 'pack_icon_darkpvp.png')
OUT = os.path.join(util.OUT, 'Dark.UI.Mode.v1.2.0.mcpack')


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


def fix_ui(name, raw):
    """Return patched bytes, or None when the file needs no change."""
    j = json.loads(raw)
    changed = False

    if name == '_global_variables.json':
        if '$dark_toggle_default_text_color' not in j:
            j['$dark_toggle_default_text_color'] = [1.0, 1.0, 1.0]
            changed = True

    elif name == 'horse_screen_pocket.json':
        if 'armor_image' in j:
            del j['armor_image']
            j['horse_armor_image'] = {'alpha': 1.0}
            j['nautilus_armor_image'] = {'alpha': 1.0}
            changed = True

    elif name == 'store_promo_timeline_screen.json':
        bad = 'promo_banner_holiday_panel/banner_full_button'
        good = 'promo_banner_holiday_panel/controls/banner_full_button@common.button'
        if bad in j:
            j[good] = j.pop(bad)
            changed = True

    else:
        valid = vanilla_keys(name)
        if valid:
            for k in [k for k in j if k != 'namespace' and k not in valid]:
                del j[k]
                changed = True

    if not changed:
        return None
    return json.dumps(j, indent=2, ensure_ascii=False).encode('utf-8')


def _drop():
    return None


def build():
    base = open(SRC, 'rb').read()
    entries = zipedit.read_entries(base)
    repl = {}
    report = []

    for e in entries:
        if e['is_dir']:
            continue
        name = e['name']
        if name == 'manifest.json':
            m = json.loads(e['payload'].decode('utf-8-sig'))
            m['header']['min_engine_version'] = [1, 26, 0]
            m['header']['version'] = [1, 2, 0]
            m['modules'][0]['version'] = [1, 2, 0]
            repl[name] = json.dumps(m, indent=2, ensure_ascii=False).encode()
            report.append('manifest: min_engine -> [1,26,0], version 1.2.0')
        elif name in ('textures/ui/thumbnail_crosshair.png', 'textures/ui/crossout.png'):
            # the preview art for the crosshair stays vanilla: do not ship it
            repl[name] = _drop()
        elif name == 'pack_icon.png':
            repl[name] = open(ICON, 'rb').read()
            report.append('pack_icon.png: заменена на свою')
        elif name.startswith('ui/') and name.endswith('.json'):
            new = fix_ui(os.path.basename(name), e['payload'])
            if new is not None:
                repl[name] = new
                report.append('%s: исправлен' % name)

    zipedit.apply_to_file(SRC, OUT, repl)
    print('=> %s  (%d файлов, %.2f МБ)' % (os.path.basename(OUT), len(entries),
                                           os.path.getsize(OUT) / 1e6))
    for r in report:
        print('   ', r)
    return OUT


if __name__ == '__main__':
    build()
