"""A rasterising oracle: what does the client actually draw on each face?

Every audit in this repo *compares names*. That is why the same block can pass
every gate and still look wrong on screen: the gate knows which texture key a
permutation names, not which pixels end up where a player looks.

This module closes that gap by doing what the renderer does, in the same order,
on 16x16 raster:

    state --permutations--> effective components
                               |
                               +-- material_instances --> atlas key per slot
                               +-- geometry           --> cube quads, per-face UV,
                                                          uv_rotation, per-face
                                                          material_instance
                               v
    camera (orthographic, 6 axes) --> visible quad --> UV box --> pixels

It answers one question per (block, state, view direction): **a 16x16 grid of
what the camera sees, and which atlas key every pixel came from.** Everything
after that is arithmetic, so "is this disguise correct" becomes "do these two
rasters agree, and on how many pixels".

Deliberately *out* of scope, because these need the engine binary and are not
JSON-derivable: lighting/AO in the frame, neighbour culling, animation ticks,
entities, and the interpolation between permutation states. The oracle models
geometry, UV routing, atlas resolution, render method and face visibility --
the layer where disguise bugs actually live.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G
import masklib as M
import permresolve as PR

try:
    from PIL import Image
except ImportError:  # pragma: no cover - the venv always has Pillow
    Image = None

FACES = ['north', 'south', 'east', 'west', 'up', 'down']
# outward unit normal in the engine frame (north = -z, east = +x, up = +y)
NORMAL = {'north': (0, 0, -1), 'south': (0, 0, 1),
          'east': (1, 0, 0), 'west': (-1, 0, 0),
          'up': (0, 1, 0), 'down': (0, -1, 0)}

_geoms = None


# ---------------------------------------------------------------- geometry ---
def geometries():
    """identifier -> (texture_w, texture_h, [cube dicts]) from the pack's models."""
    global _geoms
    if _geoms is not None:
        return _geoms
    _geoms = {}
    base = os.path.join(G.RP, 'models', 'blocks')
    for fn in sorted(os.listdir(base)):
        if not fn.endswith('.json'):
            continue
        try:
            doc = json.load(open(os.path.join(base, fn), encoding='utf-8'))
        except (ValueError, OSError):
            continue
        for g in doc.get('minecraft:geometry') or []:
            desc = g.get('description') or {}
            ident = desc.get('identifier')
            if not ident:
                continue
            cubes = []
            for bone in g.get('bones') or []:
                for c in bone.get('cubes') or []:
                    cubes.append(c)
            _geoms[ident] = (float(desc.get('texture_width') or 16),
                             float(desc.get('texture_height') or 16),
                             cubes, bone.get('name') if g.get('bones') else None,
                             g.get('bones'))
    return _geoms


BUILTIN_CUBE = 'geometry.__oracle_cube__'

# Geometries the engine ships itself. `minecraft:geometry.full_block` appears in
# 853 permutations of this pack and is defined in no model file -- it is a
# code-side cube. Treating it as "missing" made every such permutation render as
# empty space, which the audits then read as "no art at all".
ENGINE_GEOMETRIES = {
    'minecraft:geometry.full_block': 'geometry.full_block',
    'geometry.full_block': 'geometry.full_block',
}


def _install_builtin():
    """A reference cube with no UV tricks, used to anchor the rasteriser.

    The pack's own geometries are data under test, so they must not double as the
    yardstick. This cube declares the plain `uv: [0,0] / uv_size: [16,16]` box on
    all six faces: whatever the renderer produces for it *is* the definition of
    "shows the texture unchanged", which is what a vanilla `blocks.json` block is.
    """
    geometries()[BUILTIN_CUBE] = (16.0, 16.0, [{
        'origin': [-8, 0, -8], 'size': [16, 16, 16],
        'uv': {f: {'uv': [0, 0], 'uv_size': [16, 16]} for f in FACES},
    }], None, None)


def geom(identifier):
    """Look up a geometry, tolerating the `geometry.` / bare-name spellings."""
    if not isinstance(identifier, str):
        return None
    _install_builtin()
    g = geometries().get(identifier)
    if g is not None:
        return g
    if identifier in ENGINE_GEOMETRIES:
        return geometries()[BUILTIN_CUBE]
    for cand in (identifier, 'geometry.' + identifier, identifier.replace('geometry.', '')):
        if cand in geometries():
            return geometries()[cand]
    return None


def cube_faces(cube, tw, th):
    """The six quads of a cube: face -> (uv box, uv_rotation, material_instance).

    `uv` may be the shorthand pair (a box unwrap) or a per-face dict, which is
    what this pack uses. A per-face entry may carry `uv`, `uv_size`,
    `uv_rotation` and `material_instance`; `uv_size` is a *signed* size, and a
    negative pair mirrors the picture, which is legal and common.
    """
    uv = cube.get('uv')
    out = {}
    if isinstance(uv, dict):
        for f in FACES:
            e = uv.get(f)
            if e is None:
                continue
            out[f] = {
                'uv': list(e.get('uv') or [0, 0]),
                'uv_size': list(e.get('uv_size') or [tw, th]),
                'uv_rotation': int(e.get('uv_rotation') or 0) % 360,
                'material_instance': e.get('material_instance'),
            }
    elif isinstance(uv, (list, tuple)):
        u0, v0 = float(uv[0]), float(uv[1])
        for f in FACES:
            out[f] = {'uv': [u0, v0], 'uv_size': [tw, th],
                      'uv_rotation': 0, 'material_instance': None}
    return out


def quads(geometry_id):
    """Flatten a geometry into world-space quads (16 units == 1 block)."""
    g = geom(geometry_id)
    if g is None:
        return []
    tw, th, cubes, _bone, _bones = g
    out = []
    for c in cubes:
        origin = [float(v) for v in c.get('origin') or [0, 0, 0]]
        size = [float(v) for v in c.get('size') or [16, 16, 16]]
        rot = c.get('rotation') or [0, 0, 0]
        faces = cube_faces(c, tw, th)
        for f, spec in faces.items():
            corners = _face_corners(origin, size, f)
            if rot and any(rot):
                corners = [_rotate(p, [float(v) for v in rot],
                                   [float(v) for v in (c.get('pivot') or [0, 0, 0])])
                           for p in corners]
            out.append({'face': f, 'corners': corners, 'uv': spec, 'cube': c})
    return out


def _face_corners(origin, size, face):
    """Corners of one face of an axis-aligned box, counter-clockwise seen from outside."""
    x0, y0, z0 = origin
    x1, y1, z1 = x0 + size[0], y0 + size[1], z0 + size[2]
    # Minecraft's box convention: +x east, +y up, +z south.
    if face == 'north':   # z = z0, normal -z
        return [(x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0)]
    if face == 'south':   # z = z1, normal +z
        return [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    if face == 'west':    # x = x0, normal -x
        return [(x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)]
    if face == 'east':    # x = x1, normal +x
        return [(x1, y0, z1), (x1, y0, z0), (x1, y1, z0), (x1, y1, z1)]
    if face == 'up':      # y = y1, normal +y
        return [(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)]
    if face == 'down':    # y = y0, normal -y
        return [(x0, y0, z1), (x1, y0, z1), (x1, y0, z0), (x0, y0, z0)]
    raise ValueError(face)


def _rotate(p, rot, pivot):
    """Apply Minecraft's cube rotation (degrees about x, y, z; order z, y, x)."""
    x, y, z = p[0] - pivot[0], p[1] - pivot[1], p[2] - pivot[2]
    for axis, ang in (('z', rot[2]), ('y', rot[1]), ('x', rot[0])):
        if not ang:
            continue
        a = math.radians(ang)
        ca, sa = math.cos(a), math.sin(a)
        if axis == 'z':
            x, y = x * ca - y * sa, x * sa + y * ca
        elif axis == 'y':
            x, z = x * ca + z * sa, -x * sa + z * ca
        else:
            y, z = y * ca - z * sa, y * sa + z * ca
    return (x + pivot[0], y + pivot[1], z + pivot[2])


# ------------------------------------------------------------------ camera ---
def camera_quad(face, box):
    """The 16x16 quad a camera looking along `face` sees, in that face's 2D frame.

    `box` is (x0,y0,z0,x1,y1,z1) in 0..16. Returns 4 (u,v) corners in 0..16 with
    u running right and v running *down* as the viewer sees it, so rasterising is
    a straight grid fill. Only the extreme face of the box is drawn: orthographic
    view along an axis sees exactly one side of an axis-aligned box.
    """
    x0, y0, z0, x1, y1, z1 = box
    if face == 'north':   # looking +z: right = +x, down = -y
        return [(x0, 16 - y1), (x1, 16 - y1), (x1, 16 - y0), (x0, 16 - y0)]
    if face == 'south':   # looking -z: right = -x, down = -y
        return [(16 - x1, 16 - y1), (16 - x0, 16 - y1), (16 - x0, 16 - y0), (16 - x1, 16 - y0)]
    if face == 'east':    # looking -x: right = -z, down = -y
        return [(16 - z1, 16 - y1), (16 - z0, 16 - y1), (16 - z0, 16 - y0), (16 - z1, 16 - y0)]
    if face == 'west':    # looking +x: right = +z, down = -y
        return [(z0, 16 - y1), (z1, 16 - y1), (z1, 16 - y0), (z0, 16 - y0)]
    if face == 'up':      # looking -y: right = +x, "down" on screen = +z
        return [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]
    if face == 'down':    # looking +y: right = +x, screen down = -z
        return [(x0, 16 - z1), (x1, 16 - z1), (x1, 16 - z0), (x0, 16 - z0)]
    raise ValueError(face)


def box_of(geometry_id):
    g = geom(geometry_id)
    if g is None:
        return (0.0, 0.0, 0.0, 16.0, 16.0, 16.0)
    tw, th, cubes, _b, _bs = g
    xs, ys, zs = [], [], []
    for c in cubes:
        o = [float(v) for v in c.get('origin') or [0, 0, 0]]
        s = [float(v) for v in c.get('size') or [0, 0, 0]]
        xs += [o[0], o[0] + s[0]]
        ys += [o[1], o[1] + s[1]]
        zs += [o[2], o[2] + s[2]]
    if not xs:
        return (0.0, 0.0, 0.0, 16.0, 16.0, 16.0)
    # geometry space is centred on the block in x/z: shift -8 for a 0..16 box
    return (min(xs) + 8.0, min(ys), min(zs) + 8.0,
            max(xs) + 8.0, max(ys), max(zs) + 8.0)


# ------------------------------------------------------------------ layers ---
def face_of_slot(slot):
    """A material slot name -> the block face it paints, if it names one.

    Only the engine would know this for certain; the rule below is the one the
    pack itself obeys: a slot that is not a direction is a bare texture slot, and
    the first such slot is the default for every face.
    """
    return slot if slot in FACES else None


def layers(rp_art):
    """Split a resolved `material_instances` map into visible surface layers.

    A material slot that paints a face the block's geometry does not supply is
    *still drawn*: Minecraft renders a missing side of a non-full block by
    projecting that slot onto the block cube -- the rule that lights up the hidden
    faces of a chest, a furnace, a barrel. Ignoring these slots is precisely how a
    checker reports "all good" for a glass block that is secretly a canvas.

    Returns [(texture, render_method, faces_it_paints)] with the default (first
    non-directional) slot last in the list so callers can order them.
    """
    out = []
    default = None
    for slot, ent in (rp_art or {}).items():
        tex = ent.get('texture') if isinstance(ent, dict) else ent
        meth = ent.get('render_method') if isinstance(ent, dict) else None
        if face_of_slot(slot):
            out.append((tex, meth, [slot]))
        elif slot != '*':
            default = default or (tex, meth, [])
        else:
            if default is None:
                default = (tex, meth, [])
    if default is not None:
        tex, meth, faces = default
        covered = {f for _t, _m, fs in out for f in fs}
        out.append((tex, meth, [f for f in FACES if f not in covered]))
    return out


def default_slot(rp_art):
    """The texture the engine uses for faces the geometry leaves to the default."""
    lay = layers(rp_art)
    return lay[-1][0] if lay else None
