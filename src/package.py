#!/usr/bin/env python3
"""Zip the three build trees into distributable .mcpack files + a report."""
import json, os, sys, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import util, zipsafe
from lib.util import ensure, zip_pack, sha

TARGETS = [
    ('DarkModeV2', 'Dark.UI.Mode.v1.1.7.mcpack'),
    ('DarkClientPvP', 'Dark.Mode.Client.PvP.1.26.60.mcpack'),
    ('NoblePVP', 'Noble.PVP.1.26.60.mcpack'),
]


def main():
    out = ensure(util.OUT)
    rows = []
    for folder, name in TARGETS:
        src = os.path.join(util.WORK, 'build', folder)
        if not os.path.isdir(src):
            print('missing build:', src)
            continue
        dst = os.path.join(out, name)
        # container layout must match the donated pack, or the game refuses
        # the file on import (see lib/zipsafe.py)
        zipsafe.repack(src, dst)
        n = sum(1 for _ in util.rel_files(src))
        rows.append({'pack': name, 'files': n, 'bytes': os.path.getsize(dst),
                     'sha256': sha(dst)})
        print('%-42s %6d files  %7.1f MB' % (name, n, os.path.getsize(dst) / 1e6))
    with open(os.path.join(out, 'BUILD_REPORT.json'), 'w', encoding='utf-8') as f:
        json.dump(rows, f, indent=2)
    return rows


if __name__ == '__main__':
    main()
