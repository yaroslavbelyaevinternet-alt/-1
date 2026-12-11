"""PvP sound set, wired the way 1.26.60 expects it.

`sound_definitions.json` is *replaced* by a pack, not merged, so the only safe
way to hand in new .ogg files is to start from Mojang's own 1.26.60 table and
point the events we care about at our files. That keeps all 1851 vanilla events
intact while every sound the pack ships is actually referenced.

The donated pack shipped its own 15-event table which dropped ~1836 events and
bound `mob.player.attack.*` (names that no longer exist - 1.26.60 uses
`game.player.attack.*`) plus a `music.menu` pointing at a missing file.
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lib import util, pak

# event -> relative sound folder (files are <name>1.ogg, <name>2.ogg, ...)
DIG_EVENTS = {
    'dig.stone': 'dig/stone', 'dig.wood': 'dig/wood', 'dig.grass': 'dig/grass',
    'dig.gravel': 'dig/gravel', 'dig.sand': 'dig/sand', 'dig.snow': 'dig/snow',
    'dig.cloth': 'dig/cloth',
}
MISC_EVENTS = {
    'random.glass': 'random/glass',
    'random.eat': 'random/eat',
    'random.explode': 'random/explode',
}
# events whose file has no numeric suffix
SINGLE_EVENTS = {
    'random.click': 'random/click',
    'random.levelup': 'random/levelup',
    'music.menu': 'music/menu',
}
ATTACK_EVENTS = {
    'game.player.attack.strong': 'mob/player/attack/strong',
    'game.player.attack.nodamage': 'mob/player/attack/weak',
}


def _numbered(folder):
    return ['sounds/%s%d' % (folder, i) for i in range(1, 7)]


def copy_sounds(src_root, dst_root, include=(DIG_EVENTS, MISC_EVENTS, ATTACK_EVENTS)):
    """Copy every referenced .ogg from src_root/sounds into dst_root/sounds."""
    copied = []
    for rel in SINGLE_EVENTS.values():
        s = os.path.join(src_root, 'sounds', rel + '.ogg')
        if os.path.exists(s):
            d = os.path.join(dst_root, 'sounds', rel + '.ogg')
            util.copy(s, d)
            copied.append('sounds/%s.ogg' % rel)
    for table in include:
        for folder in table.values():
            for i in range(1, 7):
                rel = 'sounds/%s%d.ogg' % (folder, i)
                s = os.path.join(src_root, rel)
                if not os.path.exists(s):
                    continue
                d = os.path.join(dst_root, rel)
                util.copy(s, d)
                copied.append(rel)
    return sorted(set(copied))


def _existing_files(dst_root, prefix):
    """Mojang lists sounds as pack-root paths, e.g. "sounds/dig/stone1"."""
    n = 1
    out = []
    while True:
        name = 'sounds/%s%d' % (prefix, n)
        if not os.path.exists(os.path.join(dst_root, name + '.ogg')):
            break
        out.append(name)
        n += 1
    return out


def build(dst_root):
    """Write a full sound_definitions.json for a pack."""
    table = util.load_jsonc(pak.vanilla('sounds', 'sound_definitions.json'))
    sd = table['sound_definitions']
    changed = 0
    for event, folder in list(DIG_EVENTS.items()) + list(MISC_EVENTS.items()):
        names = _existing_files(dst_root, folder)
        if not names:
            print('  [sounds] no files for %s (%s)' % (event, folder))
            continue
        sd[event]['sounds'] = names
        changed += 1
    for event, rel in SINGLE_EVENTS.items():
        name = 'sounds/%s' % rel
        if os.path.exists(os.path.join(dst_root, name + '.ogg')):
            sd[event]['sounds'] = [{'name': name, 'stream': True}
                                   if event == 'music.menu' else name]
            changed += 1
    for event, folder in ATTACK_EVENTS.items():
        names = _existing_files(dst_root, folder)
        if names:
            sd[event]['sounds'] = names
            changed += 1
    util.dump_json(os.path.join(dst_root, 'sounds', 'sound_definitions.json'), table)
    # NOTE: the pack-root sounds.json (block_sounds) is a byte-for-byte vanilla
    # file, so shipping it would only add 357 KB of nothing. Left out on purpose.
    return changed


def verify(dst_root):
    """Every event *we* redirect must point at a file inside the pack.

    Sound names in sound_definitions.json are relative to the pack root, so the
    check is `<pack>/<name>.ogg` - not `<pack>/sounds/<name>.ogg`.
    """
    missing = []
    table = util.load_jsonc(os.path.join(dst_root, 'sounds', 'sound_definitions.json'))
    ours = set(DIG_EVENTS) | set(MISC_EVENTS) | set(ATTACK_EVENTS) | set(SINGLE_EVENTS)
    for ev in sorted(ours):
        for s in table['sound_definitions'][ev].get('sounds', []):
            name = s.get('name') if isinstance(s, dict) else s
            if not os.path.exists(os.path.join(dst_root, name + '.ogg')):
                missing.append((ev, name))
    return missing
