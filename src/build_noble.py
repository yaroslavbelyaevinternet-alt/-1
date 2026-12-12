#!/usr/bin/env python3
"""Noble PVP for 1.26.60, built from the author's original 1.0.36.

The previous builds started from an already-built pack, so every lost file
stayed lost.  This one always starts from the untouched original.

What it changes, and why:

1. inventory_screen.json -- `center_fold/center_bg` does not resolve in
   1.26.60 (the author's own 1.0.36 reports it), so that one key goes.  The
   other three keys resolve and are kept verbatim: player_bg carries the
   live_player_renderer (the character preview), player_preview_border hides
   its frame, toolbar_background clears the toolbar.

2. Netherite falls back to vanilla except the sword and the spear.

3. The mace and the pack's custom crosshair art are removed outright, and
   textures_list.json is pruned so it never points at missing art.

Nothing else is touched -- in particular the HUD inventory overlay
(subpacks/p/ui/hud_screen.json + _ui_defs.json + spmax/*) and pack_icon.png
ship exactly as the author made them.
"""
import json, os, sys, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import util, uicheck, zipedit

SRC = os.path.join(util.WORK, 'noble_base.mcpack')      # author's 1.0.36
OUT = os.path.join(util.OUT, 'NoblePVP.mcpack')
VANILLA_UI = os.path.join(util.WORK, 'vanilla_rp/ui')

KEEP_NETHERITE = {'netherite_sword.png', 'netherite_spear.png'}
DENY_ANY = {'mace.png', 'cursor.png'}

# keys the author wrote that 1.26.60 cannot resolve
DROP_UI_KEYS = {'center_fold/center_bg'}


def bare_name(name):
    return name.rsplit('/', 1)[-1].lower()


def is_netherite(name):
    low = name.lower()
    if 'netherite' not in low or bare_name(name) in KEEP_NETHERITE:
        return False
    return low.endswith(('.png', '.tga'))


def prune_texture_list(items):
    kept, removed = [], []
    for stem in items:
        s = str(stem)
        low = s.lower()
        if bare_name(s).rsplit('.', 1)[0] in ('mace', 'cursor'):
            removed.append(s)
        elif 'netherite' in low and not low.endswith(('netherite_sword', 'netherite_spear')):
            removed.append(s)
        else:
            kept.append(s)
    return kept, removed


def main():
    if not os.path.exists(SRC):
        raise SystemExit('нет %s' % SRC)

    z = zipfile.ZipFile(SRC)
    entries = {n: z.read(n) for n in z.namelist() if not n.endswith('/')}

    repl = {}
    dropped_netherite, dropped_denied, fixed_ui = [], [], []

    for name in sorted(entries):
        if bare_name(name) in DENY_ANY:
            repl[name] = None
            dropped_denied.append(name)
            continue
        if is_netherite(name):
            repl[name] = None
            dropped_netherite.append(name)
            continue

        if '/ui/' in name and name.endswith('.json'):
            doc = uicheck.loads_jsonc(entries[name])
            if not isinstance(doc, dict):
                continue
            gone = [k for k in doc if k in DROP_UI_KEYS]
            if not gone:
                continue
            for k in gone:
                del doc[k]
            if [k for k in doc if k != 'namespace']:
                repl[name] = json.dumps(doc, indent=2, ensure_ascii=False).encode()
            else:
                repl[name] = None
            fixed_ui.append((name, gone))

    for name in sorted(entries):
        if not name.endswith('textures_list.json'):
            continue
        kept, removed = prune_texture_list(json.loads(entries[name].decode('utf-8-sig')))
        if removed:
            repl[name] = json.dumps(kept, ensure_ascii=False).encode()
            print('  %-46s убрано %d ссылок' % (name, len(removed)))

    os.makedirs(util.OUT, exist_ok=True)
    zipedit.apply_to_file(SRC, OUT, repl)

    print('=> %s (%.1f МБ)' % (os.path.basename(OUT), os.path.getsize(OUT) / 1e6))
    for n, g in fixed_ui:
        print('  ui: убрано %s в %s' % (g, n))
    print('незерит удалено: %d | булава+прицел: %d'
          % (len(dropped_netherite), len(dropped_denied)))
    return OUT


if __name__ == '__main__':
    main()
