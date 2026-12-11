#!/usr/bin/env python3
"""Dark Mode with the smallest possible edit: only the broken UI files.

The manifest, the icon and every texture stay exactly as the original author
shipped them, so this archive differs from v1.1.6 in the UI JSONs and nothing
else.  Useful as the "is it me or is it the pack" control test.
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import util, zipedit
from build_final import fix_ui

SRC = '/tmp/darkui/pack.zip'
OUT = os.path.join(util.OUT, 'DarkMode-min.mcpack')


def build():
    base = open(SRC, 'rb').read()
    entries = zipedit.read_entries(base)
    repl, report = {}, []

    for e in entries:
        if e['is_dir'] or not e['name'].startswith('ui/'):
            continue
        if not e['name'].endswith('.json'):
            continue
        new = fix_ui(os.path.basename(e['name']), e['payload'])
        if new is not None:
            repl[e['name']] = new
            report.append(e['name'])

    zipedit.apply_to_file(SRC, OUT, repl)
    print('=> %s | изменено %d файлов' % (os.path.basename(OUT), len(repl)))
    for r in report:
        print('   ', r)
    return OUT


if __name__ == '__main__':
    build()
