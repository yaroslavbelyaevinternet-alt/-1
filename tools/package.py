"""Build release/Gloamguise_False_Facades_v2.9.5.mcaddon from src/.

A .mcaddon is a plain zip holding one folder per pack; the game installs both.
"""
import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G

VERSION = "2.9.6"
OUT = os.path.join(G.ROOT, 'release', 'Gloamguise_False_Facades_v%s.mcaddon' % VERSION)
PACKS = [('SuperBlock_BP', 'Gloamguise_False_Facades_BP'),
         ('SuperBlock_RP', 'Gloamguise_False_Facades_RP')]

SKIP = {'.DS_Store', 'Thumbs.db'}


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    count = 0
    with zipfile.ZipFile(OUT, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for src_name, out_name in PACKS:
            base = os.path.join(G.SRC, src_name)
            for root, dirs, files in os.walk(base):
                dirs.sort()
                for f in sorted(files):
                    if f in SKIP:
                        continue
                    full = os.path.join(root, f)
                    rel = os.path.relpath(full, base).replace(os.sep, '/')
                    z.write(full, '%s/%s' % (out_name, rel))
                    count += 1
    size = os.path.getsize(OUT)
    print('wrote %s (%d files, %.1f KiB)' % (os.path.relpath(OUT, G.ROOT), count, size / 1024))


if __name__ == '__main__':
    main()
