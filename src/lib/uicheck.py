"""Validate a resource pack's UI overrides the way the game does.

The game refuses the entire pack when one override names a control that does
not exist.  Two rules matter:

  * every top-level key of ui/*.json must be a control (or namespace) that the
    vanilla file of the same name actually defines;
  * "a/b" and "a|default" decorations are NOT resolved by the game -- they are
    literal names -- so a key containing a slash is always bogus.

This module exists because two packs shipped with such keys and the game
rejected them in-game rather than at import time.
"""
import json, os, re

from . import util


def control_names(path):
    """Top-level control names defined by a vanilla UI file."""
    doc = util.load_jsonc(path)
    return {k for k in doc if k != 'namespace'}


def check_pack(entries, vanilla_dir):
    """entries: {name: bytes}. Returns [(file, [bad keys])] for ui/*.json."""
    problems = []
    for name in sorted(entries):
        if not (name.startswith('ui/') and name.endswith('.json')):
            continue
        base = os.path.basename(name)
        if base.startswith('_'):
            continue
        van = os.path.join(vanilla_dir, base)
        if not os.path.exists(van):
            problems.append((name, ['<no vanilla counterpart>']))
            continue
        try:
            doc = json.loads(entries[name].decode('utf-8-sig'))
        except Exception as exc:                      # noqa: BLE001
            problems.append((name, ['<bad JSON: %s>' % exc]))
            continue
        known = control_names(van)
        bad = [k for k in doc if k != 'namespace' and k not in known]
        if bad:
            problems.append((name, bad))
    return problems


def read_ui(entries):
    return {n: v for n, v in entries.items()
            if n.startswith('ui/') and n.endswith('.json')}
