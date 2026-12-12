"""Rebuild item_texture.json / terrain_texture.json without broken references.

The donated packs shipped *partial* atlases pointing at files they never
included; Bedrock then drops the whole atlas entry (pink/black placeholder).

Strategy: start from Mojang's 1.26.60 atlas, then for every atlas key the pack
ships art for, swap the path to the pack-local file.  Keys whose art the pack
does not have keep their vanilla definition, so nothing ever breaks - the
result is a superset of vanilla that is 100% resolvable inside the pack + game.
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lib import util, pak

# directory names inside a texture path that are *not* relative to textures/
TEX_DIRS = ('blocks', 'items', 'entity', 'models', 'misc', 'ui', 'gui',
            'particle', 'environment', 'trims', 'map', 'painting', 'colormap')


def _rel_variants(rel):
    """'textures/blocks/stone' -> ['blocks/stone', 'stone']"""
    p = rel
    if p.startswith('textures/'):
        p = p[len('textures/'):]
    first, _, rest = p.partition('/')
    out = [p]
    if first in TEX_DIRS and rest:
        out.append(rest)
    return out


def _find(root, rel):
    for cand in _rel_variants(rel):
        for ext in ('', '.png', '.tga', '.jpg'):
            for base in ('textures', ''):
                path = os.path.join(root, base, cand + ext) if base else os.path.join(root, cand + ext)
                if os.path.exists(path):
                    return path
    return None


def locate(roots, rel):
    for root in roots:
        hit = _find(root, rel)
        if hit:
            return hit
    return None


def _walk_paths(val):
    tx = val.get('textures') if isinstance(val, dict) else val
    tx = tx if isinstance(tx, list) else [tx]
    for t in tx:
        if isinstance(t, dict):
            if 'path' in t:
                yield t['path']
        elif isinstance(t, str):
            yield t


def rebuild(vanilla_json, roots, drop_unresolvable=False):
    table = util.load_jsonc(vanilla_json)
    td = table['texture_data']
    resolved, unresolved = [], []
    for key, val in td.items():
        rels = list(_walk_paths(val))
        if not rels:
            continue
        hits = [locate(roots, r) for r in rels]
        if all(hits):
            resolved.append(key)
        else:
            # keep vanilla definition for anything we cannot satisfy ourselves
            unresolved.append((key, [r for r, h in zip(rels, hits) if not h][:2]))
    return table, resolved, unresolved


def apply_local_paths(table, roots, only_keys=None):
    """Rewrite resolved entries so they point at the files we actually ship."""
    td = table['texture_data']
    n = 0
    for key, val in td.items():
        if only_keys is not None and key not in only_keys:
            continue
        tx = val.get('textures') if isinstance(val, dict) else val
        single = not isinstance(tx, list)
        items = [tx] if single else list(tx)
        changed = False
        new_items = []
        for t in items:
            if isinstance(t, dict) and 'path' in t:
                hit = locate(roots, t['path'])
                if hit:
                    t = dict(t)
                    t['path'] = _pack_rel(hit, roots)
                    changed = True
            elif isinstance(t, str):
                hit = locate(roots, t)
                if hit:
                    t = _pack_rel(hit, roots)
                    changed = True
            new_items.append(t)
        if changed:
            nv = dict(val) if isinstance(val, dict) else {}
            nv['textures'] = new_items[0] if single else new_items
            td[key] = nv
            n += 1
    return n


def _pack_rel(path, roots):
    """Turn an absolute file path into the pack-relative texture path."""
    for root in roots:
        try:
            rel = os.path.relpath(path, root).replace(os.sep, '/')
        except ValueError:
            continue
        if not rel.startswith('..'):
            rel = os.path.splitext(rel)[0]
            if rel.startswith('textures/'):
                rel = 'textures/' + rel[len('textures/'):]
            else:
                # file lived under textures/<cat>/...
                pass
            return rel
    return path
