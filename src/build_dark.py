#!/usr/bin/env python3
"""Dark UI Mode for 1.26.60, built by editing the original archive.

The original v1.1.6 container is never rebuilt: only the payload of a few UI
overrides is rewritten, so flags, extras, ordering and every texture stay
exactly as the author shipped them.

Fix strategy: for each ui/*.json, keep only the keys the vanilla file of the
same name actually defines.  The game rejects the whole pack when a key names
a control that does not exist, so this is the difference between "pack loads"
and "pack is broken".
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import util, uicheck, zipedit

SRC = os.path.join(util.WORK, 'pak/dark')          # unpacked original
BASE = '/tmp/arena-coding-uploads/Dark-UI-Mode-v1.1.6.md'

OUTS = {
    'dark': os.path.join(util.OUT, 'DarkMode.mcpack'),
}


def load_base_entries():
    """Return (path, {name: bytes}) for the untouched original archive."""
    if os.path.exists(BASE):
        src = BASE
    else:
        src = os.path.join(util.ROOT, 'DarkMode-original.mcpack')
    import zipfile
    z = zipfile.ZipFile(src)
    return src, {n: z.read(n) for n in z.namelist() if not n.endswith('/')}


def fix_ui(name, raw, vanilla_dir):
    """Strip keys the game will reject. Returns (bytes, removed keys)."""
    base = os.path.basename(name)
    doc = json.loads(raw.decode('utf-8-sig'))
    van = os.path.join(vanilla_dir, base)

    if not os.path.exists(van):
        return raw, []

    known = uicheck.control_names(van)
    bad = [k for k in doc if k != 'namespace' and k not in known]
    if not bad:
        return raw, []

    for k in bad:
        del doc[k]

    # horse_screen_pocket used "armor_image", 1.26.60 spells it per-slot
    if base == 'horse_screen_pocket.json':
        if 'armor_image' in doc:
            del doc['armor_image']
        for k in ('horse_armor_image', 'nautilus_armor_image'):
            if k in known and k not in doc:
                doc[k] = {'alpha': 1.0}

    # toggles referenced a variable the original never defined
    if base == '_global_variables.json':
        for var in ('$dark_toggle_default_text_color',
                    '$light_toggle_default_text_color',
                    '$light_toggle_checked_default_text_color'):
            doc.setdefault(var, [1.0, 1.0, 1.0])

    return json.dumps(doc, indent=2, ensure_ascii=False).encode('utf-8'), bad


def main():
    src, entries = load_base_entries()
    vanilla = os.path.join(util.WORK, 'vanilla_rp/ui')

    print('основа: %s (%d файлов)' % (os.path.basename(src), len(entries)))

    repl, report = {}, []
    for name, raw in sorted(entries.items()):
        # the crosshair preview art is excluded from every pack we ship
        if name in ('textures/ui/thumbnail_crosshair.png', 'textures/ui/crossout.png'):
            repl[name] = None
            continue
        if name.startswith('ui/') and name.endswith('.json'):
            new, bad = fix_ui(name, raw, vanilla)
            if bad:
                repl[name] = new
                report.append((name, bad))

    zipedit.apply_to_file(src, OUTS['dark'], repl)

    # verify: the result must contain no key the game would reject
    import zipfile
    z = zipfile.ZipFile(OUTS['dark'])
    got = {n: z.read(n) for n in z.namelist() if not n.endswith('/')}
    left = uicheck.check_pack(uicheck.read_ui(got), vanilla)

    print('\nисправлено файлов: %d' % len(report))
    for name, bad in report:
        print('  %-42s удалено %d: %s' % (name, len(bad), ', '.join(bad)))
    print('\nостаточные ошибки: %s' % (left or 'НЕТ'))
    return OUTS['dark']


if __name__ == '__main__':
    main()
