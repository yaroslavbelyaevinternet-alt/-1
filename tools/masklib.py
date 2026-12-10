"""Texture resolution + pixel comparison for the mask audit.

Two facts drive this module:

1. blocks.json refers to textures by *short name* (e.g. "pumpkin_top"), which is
   a key in vanilla's terrain_texture.json, not a file path.
2. The pack re-declares some vanilla textures under `gg_`-prefixed atlas keys
   (gg_rot_top_*, gg_audit_*). Those are aliases whose pixels are identical to
   the vanilla texture, so comparing *names* reports hundreds of false defects;
   comparing *pixels* does not.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G

from PIL import Image, ImageChops

V_RP = os.path.join(G.VANILLA, 'resource_pack')
_cache = {}
_atlas = None
_missing = set()


def atlas():
    """Pack atlas layered over vanilla atlas (pack wins)."""
    global _atlas
    if _atlas is None:
        van = G.load_jsonc(os.path.join(V_RP, 'textures', 'terrain_texture.json'))
        pack = G.load_jsonc(os.path.join(G.RP, 'textures', 'terrain_texture.json'))
        _atlas = dict(van.get('texture_data', {}))
        _atlas.update(pack.get('texture_data', {}))
    return _atlas


def _paths_for(entry):
    t = entry.get('textures')
    if t is None:
        return []
    items = [t] if isinstance(t, str) else t
    out = []
    for it in items:
        if isinstance(it, str):
            out.append(it)
        elif isinstance(it, dict) and 'path' in it:
            out.append(it['path'])
    return out


def _open(base, rel):
    for ext in ('', '.png', '.tga'):
        p = os.path.join(base, rel + ext) if not rel.endswith(('.png', '.tga')) else os.path.join(base, rel)
        if os.path.exists(p) and os.path.isfile(p):
            try:
                im = Image.open(p)
                im.load()
                return im.convert('RGBA')
            except Exception:
                return None
    return None


def image(key):
    """Atlas key or face texture name -> PIL image (or None)."""
    if not isinstance(key, str):
        return None
    if key in _cache:
        return _cache[key]
    if key in _missing:
        return None
    img = None
    entry = atlas().get(key)
    if entry:
        for rel in _paths_for(entry):
            img = _open(G.RP, rel) or _open(V_RP, rel)
            if img is not None:
                break
    if img is None:
        # last resort: treat the name itself as a path in either pack
        img = _open(G.RP, 'textures/blocks/' + key) or _open(V_RP, 'textures/blocks/' + key)
    if img is None:
        _missing.add(key)
    else:
        _cache[key] = img
    return img


def same(a, b):
    """Pixel identity between two texture keys (tolerant of size)."""
    if a == b:
        return True
    if a is None or b is None:
        return False
    ia, ib = image(a), image(b)
    if ia is None or ib is None:
        return False
    if ia.size != ib.size:
        ib = ib.resize(ia.size, Image.NEAREST)
    # NOTE: never use difference(...).getbbox() here -- Pillow ignores pixels
    # whose alpha is 0, and RGB-only differences between two opaque textures
    # produce exactly that, silently reporting "identical" for different art.
    return ia.tobytes() == ib.tobytes()


def norm(img, size=16):
    return img.resize((size, size), Image.NEAREST) if img.size != (size, size) else img


def canon(key):
    """Canonical identity token: the pixel content itself, so aliases collapse."""
    im = image(key)
    if im is None:
        return ('missing', key)
    return ('px', norm(im).tobytes())
