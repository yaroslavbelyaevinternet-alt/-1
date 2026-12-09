"""Vanilla block *shape* as voxel boxes -- the geometry side the samples never shipped.

`resource_pack/blocks.json` gives a block's six textures, and that is all the
resource pack says about a block's form. The form itself lives in
`behavior_pack/shapes/*.json` (`minecraft:voxel_shape`: a list of axis-aligned
boxes in 0..16 block units). That is the data the game uses for ray picking,
collision and outline, and it is the only machine-readable description of "what
this block actually looks like" that the vanilla samples contain.

Reading it lets the audits ask a question earlier ones could not: is a disguise's
*form* the block's form, or just its texture? The pack deliberately disguises
everything as a full cube, so a slab, stair, fence or pane contributes texture
only -- that is a product decision, not a defect -- but a block whose shape is a
full cube in vanilla must not be disguised by something that is not, and a
non-cube block must not silently claim to be one without that being recorded.

    from voxel_shape import shapes
    shapes()['minecraft:anvil']        # -> [((2,0,2),(14,4,14)), ...]
"""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G

_cache = None

# shapes used by blocks that really are one solid cube; anything else is "not a
# cube" in the eyes of the engine
CUBE_BOX = ((0.0, 0.0, 0.0), (16.0, 16.0, 16.0))


def shapes():
    """identifier -> [((x0,y0,z0), (x1,y1,z1)), ...] in 0..16 block units."""
    global _cache
    if _cache is not None:
        return _cache
    _cache = {}
    base = os.path.join(G.VANILLA, 'behavior_pack', 'shapes')
    for path in sorted(glob.glob(os.path.join(base, '*.json'))):
        try:
            doc = json.load(open(path, encoding='utf-8'))
        except (ValueError, OSError):
            continue
        vs = doc.get('minecraft:voxel_shape') or {}
        ident = (vs.get('description') or {}).get('identifier')
        boxes = (vs.get('shape') or {}).get('boxes') or []
        if not ident:
            continue
        out = []
        for b in boxes:
            try:
                out.append((tuple(float(v) for v in b['min']),
                            tuple(float(v) for v in b['max'])))
            except (KeyError, TypeError, ValueError):
                continue
        _cache[ident] = out
    return _cache


def is_cube(boxes):
    """True when the shape is exactly one full block."""
    return len(boxes) == 1 and boxes[0] == CUBE_BOX


def shape_key(boxes):
    """A stable, comparable fingerprint of a shape."""
    return tuple(sorted(boxes))


def volume(boxes):
    """Bounding volume in 1/4096 block units (16^3 = one full block)."""
    total = 0.0
    for (x0, y0, z0), (x1, y1, z1) in boxes:
        total += max(0.0, x1 - x0) * max(0.0, y1 - y0) * max(0.0, z1 - z0)
    return total
