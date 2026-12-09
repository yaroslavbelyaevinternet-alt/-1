"""Rasterise a block the way the client does: a 16x16 grid per view direction.

The geometry side of the oracle. Given a geometry and a resolved
`material_instances` map this produces, for each of the six orthographic views,
a 16x16 grid saying *which pixel of which texture* the camera sees -- the same
information the client's chunk builder has once it has resolved its quads.

Method, and why it is exact rather than approximate: every quad these geometries
contain is axis-aligned, so an orthographic axis view sees exactly one plane per
visible face. Both the viewer's screen rectangle and the face's texture rectangle
are affine images of that plane, so the map between them is affine and is fully
determined by the corner correspondence. No sampling, no interpolation, no
antialiasing -- the grid is reproducible bit-for-bit.

Face frames are the engine's: on a side face v runs down (v = 0 at the top of the
picture), u runs east for north, west for south, i.e. `tex_u = 16 - screen_u` for
north and `tex_u = screen_u` for south. On up/down, u runs east and v runs south
on `up`, north on `down`. `uv_rotation` then rotates the sampled offset inside
the UV box, clockwise positive, which is what the client does to a rotated tile.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G
import masklib as M
import oracle

FACES = oracle.FACES
SIZE = 16


# ----------------------------------------------------------- frame algebra ---
def _view(face, x, y, z):
    """3D point (geometry space, -8..8) -> (u, v) seen from outside that face.

    This single frame is used for *both* the screen grid and the texture box, and
    that is a deliberate, load-bearing choice: a full cube whose six faces carry a
    plain `uv: [0,0], uv_size: [16,16]` must show its texture unchanged, because
    that is exactly how the client draws a vanilla block from `blocks.json`. Any
    other convention would make the reference case fail and would bake an
    unverifiable mirror into every measurement.

    v runs down the picture; u runs right as the viewer sees it. A camera north of
    the block looking south therefore has u increasing westward.
    """
    if face == 'north':              # camera at -z: right = -x
        return 8.0 - x, 16.0 - y
    if face == 'south':              # camera at +z: right = +x
        return x + 8.0, 16.0 - y
    if face == 'east':               # camera at +x: right = +z
        return z + 8.0, 16.0 - y
    if face == 'west':               # camera at -x: right = -z
        return 8.0 - z, 16.0 - y
    if face == 'up':                 # camera above: screen down = +z
        return x + 8.0, z + 8.0
    return x + 8.0, 8.0 - z          # camera below: screen down = -z


_face_frame = _view
_screen_frame = _view


def _depth(face, x, y, z):
    """Distance from the camera along its axis; smaller is nearer."""
    return {'north': z, 'south': -z, 'east': -x, 'west': x,
            'up': -y, 'down': y}[face]


# the only disagreement between the two frames: side faces mirror u on north
# frame identity is the anchor above, so no face mirrors the texture box
_MIRROR_U = {f: False for f in FACES}


def _rotate_uv(dx, dy, rot):
    """Rotate an offset in a face's texture frame, clockwise positive."""
    rot = rot % 360
    if rot == 0:
        return dx, dy
    if rot == 90:
        return dy, -dx
    if rot == 180:
        return -dx, -dy
    if rot == 270:
        return -dy, dx
    raise ValueError('uv_rotation %r is not a multiple of 90' % (rot,))


def _texel(atlas_key, u, v):
    """Sample a texel; an animated strip is read as its first frame."""
    im = M.image(atlas_key)
    if im is None:
        return None
    w, h = im.size
    if h > w and h % w == 0:      # flipbook strip: frame 0 is the top square
        h = w
    tx = min(w - 1, max(0, int(u * w / 16.0)))
    ty = min(h - 1, max(0, int(v * h / 16.0)))
    return im.getpixel((tx, ty))


def slot_material(materials, slot, face):
    """Which atlas key a quad's slot resolves to.

    Precedence follows the engine: a slot the quad names explicitly wins; when a
    quad names nothing, the face's own direction name is the slot -- which is
    exactly how a `blocks.json` texture map reaches a cube -- and '*' is the
    fallback for both. Getting this order backwards paints every face with '*',
    which is the single easiest way to make a correct pack look broken.
    """
    if not isinstance(materials, dict):
        return None
    if slot:
        order = [slot, '*']
    else:
        order = [face, '*']
    for k in order:
        if k is None or k not in materials:
            continue
        ent = materials[k]
        if isinstance(ent, str):
            return ent
        if isinstance(ent, dict):
            return ent.get('texture')
    return None


# ---------------------------------------------------------------- rasteriser ---
# The engine rotates the `up` face by 180 degrees. This is not in the block docs;
# it is *measured* from the pack, which ships `gg_rot_top_*` textures that are
# pixel-identical to the vanilla top texture rotated by 180. Because the pack
# pre-rotates its art, the spin cancels against that art and is invisible in a
# pack-only comparison -- which is exactly why it has to be modelled on the
# *reference* side. `UP_SPIN` here is what the engine adds on top of the pack's
# own art; the vanilla reference is spun by `reference_spin` so the two sides are
# compared in the same frame.
UP_SPIN = 0


def render(geometry_id, materials, view, face_fill=None):
    """16x16 grid of (atlas_key, rgba) per cell for one view; None = see-through."""
    quads = oracle.quads(geometry_id)
    if not quads:
        return [[None] * SIZE for _ in range(SIZE)]
    vis = [q for q in quads if q['face'] == view]
    vis.sort(key=lambda q: min(_depth(view, *p) for p in q['corners']))

    grid = []
    for sy in range(SIZE):
        sv = sy + 0.5
        row = []
        for sx in range(SIZE):
            su = sx + 0.5
            cell = None
            for q in vis:
                c = q['corners']
                scr = [_screen_frame(q['face'], *p) for p in c]
                su0, su1 = min(p[0] for p in scr), max(p[0] for p in scr)
                sv0, sv1 = min(p[1] for p in scr), max(p[1] for p in scr)
                if not (su0 <= su <= su1 and sv0 <= sv <= sv1):
                    continue
                s = (su - su0) / (su1 - su0) if su1 > su0 else 0.5
                t = (sv - sv0) / (sv1 - sv0) if sv1 > sv0 else 0.5
                fu = (1.0 - s) if _MIRROR_U[q['face']] else s
                spec = q['uv']
                u0, v0 = spec['uv']
                du, dv = spec['uv_size']
                ux = u0 + fu * du
                vy = v0 + t * dv
                if spec['uv_rotation']:
                    cx, cy = u0 + du / 2.0, v0 + dv / 2.0
                    dx, dy = _rotate_uv(ux - cx, vy - cy, spec['uv_rotation'])
                    ux, vy = cx + dx, cy + dy
                key = slot_material(materials, spec.get('material_instance'), q['face'])
                if key is None and face_fill is not None:
                    key = face_fill
                cell = (key, _texel(key, ux, vy) if key else None)
                break
            row.append(cell)
        grid.append(row)
    if view == 'up' and UP_SPIN == 180:
        grid = mirror180(grid)
    return grid


def render_all(geometry_id, materials, face_fill=None):
    return {f: render(geometry_id, materials, f, face_fill) for f in FACES}


def flat_materials(textures, render_method=None):
    """material_instances for a plain cube from six texture names."""
    out = {}
    for f in FACES:
        ent = {'texture': textures.get(f)}
        if render_method:
            ent['render_method'] = render_method
        out[f] = ent
    return out


def coverage(grid):
    return sum(1 for row in grid for c in row if c is not None)


def keys(grid):
    """The set of atlas keys visible in a raster (None for see-through)."""
    return {c[0] for row in grid for c in row if c is not None}


def diff(a, b):
    """(different cells, coverage difference) between two rasters."""
    bad = 0
    for ra, rb in zip(a, b):
        for ca, cb in zip(ra, rb):
            pa = ca[1] if ca else None
            pb = cb[1] if cb else None
            if pa != pb:
                bad += 1
    return bad, coverage(a) - coverage(b)


def ascii_art(grid, alphabet='#.o+=*:x%'):
    """A compact text picture of an atlas-key raster, for eyeballing a failure."""
    ks = sorted({c[0] for row in grid for c in row if c is not None})
    idx = {k: alphabet[i % len(alphabet)] for i, k in enumerate(ks)}
    out = []
    for row in grid:
        out.append(''.join(idx[c[0]] if c else ' ' for c in row))
    return out, {v: k for k, v in idx.items()}


def to_image(grid, scale=8):
    """Render a raster to a PIL image over a magenta 'see-through' backdrop."""
    from PIL import Image
    im = Image.new('RGBA', (SIZE, SIZE), (255, 0, 255, 255))
    for y, row in enumerate(grid):
        for x, c in enumerate(row):
            if c and c[1]:
                im.putpixel((x, y), tuple(c[1]))
    return im.resize((SIZE * scale, SIZE * scale), Image.NEAREST)


def mirror180(grid):
    """Rotate a raster by 180 degrees (the engine's top-face spin)."""
    return [list(reversed(row)) for row in reversed(grid)]


def mirrorv(grid):
    return list(reversed(grid))


def mirrorh(grid):
    return [list(reversed(row)) for row in grid]
