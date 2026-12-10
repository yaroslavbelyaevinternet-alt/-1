"""One tint source per grass face, and every biome pre-baked for the glass block.

Why the disguise looked dark green
----------------------------------
`gg:super_block`, `super_glass`, the door and the trapdoor painted their grass
side with `gg_grass_side_flat` and then asked the client for
`tint_method: "grass"`. That texture is already painted at roughly `(80,103,48)`,
so the biome colour was multiplied *into* a green that was already green and the
sides came out around `(97,125,58)` -- a dark, muddy green that no real grass
block ever shows. The same slot carried `alpha_masked_tint: true`, which the
schema only allows on `opaque` art and which therefore only made the mistake
harder to spot.

The rule this tool enforces
---------------------------
A face is tinted exactly once, by exactly one mechanism:

* an **opaque** face (super block, door, trapdoor) uses vanilla's own grey
  `gg_grass_side` -- the client's `tint_method: "grass"` reproduces vanilla
  pixel for pixel, in every biome, with no per-biome art and no extra
  permutation. `alpha_masked_tint` is kept because the grey art still has the
  alpha-0 dirt half underneath, exactly like vanilla's `grass_side.tga`;
* a **cut-out** face (`super_glass`, `alpha_test_single_sided`) cannot use that
  trick: an alpha-0 dirt half would be punched through as a hole. Those faces use
  a pre-composited texture -- vanilla's tinted overlay over vanilla dirt, the
  composite vanilla draws -- with *no* tint, because the tint is already in the
  pixels. That needs one texture per biom colour, so the block gets one skin per
  colour (412..429, already reserved for grass art) and the script picks the one
  matching the biome it stands in.

The top face never uses pre-baked art: it is `gg_grass_top` (vanilla's grey top)
with `tint_method: "grass"`, which is how vanilla recolours grass, so the top of
the disguise matches the top of the block next to it in any biome.

    python tools/fix_grass_skin.py --check
    python tools/fix_grass_skin.py
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G
import grass_palette as P

BLOCKS = ['super_block', 'super_glass', 'super_door', 'super_trapdoor']
TABLE = os.path.join(G.BP, 'scripts', 'skin_table.js')

GRASS_SKIN = 144                # minecraft:grass_block
GRASS_SLOT_BASE = 412           # first per-colour slot (already grass art)
SNOW_SKIN = 562
ICE_SKIN = 563
LEGACY_SLOTS = [564, 565, 566, 567]   # the four invented gradients, kept as plains

SIDES = ('*', 'north', 'south', 'east', 'west')

GREY_SIDE = 'gg_grass_side'
GREY_TOP = 'gg_grass_top'
DIRT = 'gg_dirt'
SNOW_SIDE = 'gg_grass_side_snow'
ICE_SIDE = 'gg_grass_winter_ice'


def palette():
    """[(hex, key, slot)] in a stable order; slot i carries colour i."""
    rows = sorted(P.palette(), key=lambda r: r[0])
    return [('#%s' % h.lstrip('#').upper(),
             'gg_grass_side_' + h.lstrip('#').lower(),
             GRASS_SLOT_BASE + i) for i, (h, _b) in enumerate(rows)]


def render_of(block):
    """The render method every material of this block already uses."""
    for p in block.get('permutations') or []:
        mi = (p.get('components') or {}).get('minecraft:material_instances') or {}
        for ent in mi.values():
            if isinstance(ent, dict) and ent.get('render_method'):
                return ent['render_method']
    return 'opaque'


def is_glass(block):
    return render_of(block) != 'opaque'


def opaque_side(render):
    """Vanilla's own path: grey art, one tint, alpha mask for the dirt half."""
    return {'texture': GREY_SIDE, 'render_method': render,
            'tint_method': 'grass', 'alpha_masked_tint': True}


def opaque_top(render, isotropic=True):
    """Vanilla's grey top with the client's grass tint -- the recolour path.

    `isotropic` is vanilla's own choice for a soil top: it randomises the UVs of
    a face that has no orientation. It only belongs on the face that really is
    the top, so a layout that turns the grass top onto a side (the buried-block
    axes) keeps the texture and the tint but not the randomisation.
    """
    ent = {'texture': GREY_TOP, 'render_method': render, 'tint_method': 'grass'}
    if isotropic:
        ent['isotropic'] = True
    return ent


def dirt(render):
    return {'texture': DIRT, 'render_method': render, 'isotropic': True}


def tinted_key(key):
    """True for a pre-composited *biome* side; snow and ice are not tints."""
    return (key.startswith('gg_grass_side_')
            and not key.startswith(('gg_grass_side_snow', 'gg_grass_winter')))


def top_key(side_key):
    """`gg_grass_side_92bc59` -> `gg_grass_top_92bc59`."""
    return side_key.replace('gg_grass_side', 'gg_grass_top', 1)


def baked_side(render, key):
    """Pre-composited side: the tint is already in the pixels, so no tint here."""
    return {'texture': key, 'render_method': render}


def glass_top(render, key):
    """Cut-out top, recoloured the same way as the cut-out side.

    The glass block draws with `alpha_test_single_sided`, and the side art there is
    pre-composited because a cut-out has no way to show the dirt half through the
    client's alpha mask. The top is baked by the same rule: vanilla's grey top
    multiplied by the same biome colour, so roof and walls of one disguise always
    agree. No tint and no `isotropic` here -- the colour is already in the pixels.
    """
    if not tinted_key(key):
        # snow / ice are side swaps, not tints: vanilla leaves the top as plain
        # soil above them, so there is no recoloured twin to ask for
        return {'texture': GREY_TOP, 'render_method': render}
    return {'texture': top_key(key), 'render_method': render}


def glass_bottom(render):
    return {'texture': DIRT, 'render_method': render}


def glass_roof(render, key):
    """The roof of a cut-out grass disguise: the same colour as its walls.

    `gg_grass_top` is the *grey* texture the opaque blocks hand to the client's
    tint. The glass block draws cut out through `alpha_test_single_sided`, and a
    grey roof there would stay grey, so the roof asks for the recoloured twin of
    the same biome colour the walls were baked with. Snow and ice are not a tint
    at all -- vanilla swaps the whole *side* and leaves the top as plain soil --
    so those cases use the same untinted top vanilla does.
    """
    if tinted_key(key):
        return {'texture': top_key(key), 'render_method': render}
    return {'texture': GREY_TOP, 'render_method': render}


def expand(mi, geom):
    """world/geometry face -> texture, resolving `*` the way the engine does."""
    from verify_faces import FACES, face_maps
    routes = face_maps().get(geom) if isinstance(geom, str) else None

    def tex(key):
        ent = mi.get(key)
        return ent.get('texture') if isinstance(ent, dict) else ent

    star = tex('*')
    out = {}
    for face in FACES:
        key = routes.get(face, face) if routes else face
        t = tex(key)
        if t is None:
            t = star
        if t is not None:
            out[face] = t
    return out


def rewrite(mi, render, side, glass):
    """Rebuild one material_instances map, touching only the grass slots.

    Faces that were showing grass art -- the `*` fallback, the four horizontals,
    and `up`/`down` where the rotated layout moved the surface there -- get the
    new side (or, for `up`/`down`, the top or the dirt). Every other face keeps
    whatever it had; a disguise's other faces are not this tool's business.
    """
    out = {}
    for face, ent in mi.items():
        tex = ent.get('texture') if isinstance(ent, dict) else ent
        if not isinstance(tex, str):
            out[face] = ent
            continue
        grass_art = tex.startswith('gg_grass_side') or tex == GREY_SIDE
        if tex in (GREY_TOP, 'gg_grass_top'):
            out[face] = (glass_top(render, side) if glass
                         else opaque_top(render, isotropic=(face == 'up')))
        elif tex == DIRT:
            out[face] = glass_bottom(render) if glass else dirt(render)
        elif grass_art:
            out[face] = baked_side(render, side) if glass else opaque_side(render)
        else:
            out[face] = ent
    # a glass map must name `top` and `bottom`: its geometry asks for them by name,
    # and *that* is why the top face used to fall back to the side texture.
    if glass:
        out.setdefault('top', glass_top(render, side))
        out.setdefault('bottom', glass_bottom(render))
        if '*' not in out:
            out['*'] = baked_side(render, side)
    elif 'up' not in out:
        out['up'] = opaque_top(render)
    if 'down' not in out and not glass:
        out['down'] = dirt(render)
    return out


def plains_key(pal):
    plains = P.biome_index().get('plains')
    for hexv, key, _slot in pal:
        if hexv == plains.upper():
            return key
    return pal[0][1]


def slot_of(block, index):
    """Which skin slot a permutation carries, from its own condition."""
    states = block['description']['states']

    def top(name):
        v = states[name]['values']
        return v['max'] + 1 if isinstance(v, dict) else len(v)

    b0, b1 = top('gg:s0'), top('gg:s1')
    cond = block['permutations'][index]['condition']
    got = [re.search(r"gg:s%d'\)==(\d+)" % i, cond) for i in (0, 1, 2)]
    if not all(got):
        return None
    s0, s1, s2 = (int(g.group(1)) for g in got)
    return s0 + b0 * s1 + b0 * b1 * s2


def finalize(name, block, pal, check):
    """Rewrite every grass-carrying permutation of one block."""
    render = render_of(block)
    glass = is_glass(block)
    plains = plains_key(pal)
    by_slot = {slot: key for _hex, key, slot in pal}
    # a block placed without a biome to read (or saved by an older build) shows
    # the plains colour, which is what vanilla grass looks like in the biome the
    # player sees first
    by_slot[GRASS_SKIN] = plains
    by_slot[SNOW_SKIN] = SNOW_SIDE
    by_slot[ICE_SKIN] = ICE_SIDE
    for legacy in LEGACY_SLOTS:
        by_slot[legacy] = plains

    touched = []
    for i, p in enumerate(block['permutations']):
        comps = p.get('components') or {}
        mi = comps.get('minecraft:material_instances')
        if not mi:
            continue
        blob = json.dumps(mi)
        if 'gg_grass' not in blob:
            continue
        slot = slot_of(block, i)
        if slot not in by_slot:
            continue
        geom = comps.get('minecraft:geometry')
        gid = geom if isinstance(geom, str) else (geom or {}).get('identifier')
        key = by_slot[slot]
        if glass:
            # The glass geometry addresses `top`/`bottom` by name and draws the
            # mask as one cube, so its material map is written whole: sides and
            # roof pre-composited for this biome, floor vanilla dirt, and the
            # glass material untouched.
            new = {'north': baked_side(render, key), 'east': baked_side(render, key),
                   'south': baked_side(render, key), 'west': baked_side(render, key),
                   'up': glass_roof(render, key), 'down': glass_bottom(render),
                   'top': glass_roof(render, key), 'bottom': glass_bottom(render)}
            if isinstance(mi.get('glass'), dict):
                new['glass'] = dict(mi['glass'])
        else:
            before = expand(mi, gid)
            new = rewrite(mi, render, key, glass)
            after = expand(new, gid)
            star = new.get('*')
            star_tex = star.get('texture') if isinstance(star, dict) else star
            # A layout that turns the block puts grass on the `up` slot, and then
            # the `*` fallback would paint grass down the sides of a cube whose
            # sides are dirt. Rebuild from the picture the engine would draw
            # instead of keeping the fallback: every face gets the texture that
            # face actually shows.
            if isinstance(star_tex, str) and star_tex.startswith('gg_grass'):
                rebuilt = {}
                for face, tex in after.items():
                    if tex.startswith('gg_grass_side') or tex == GREY_SIDE:
                        rebuilt[face] = opaque_side(render)
                    elif tex == GREY_TOP or tex.startswith('gg_grass_top'):
                        rebuilt[face] = opaque_top(render, isotropic=False)
                    else:
                        rebuilt[face] = dirt(render)
                new = rebuilt
            elif after != before:
                new = {face: new.get(face, new.get('*')) for face in after}
        comps['minecraft:material_instances'] = new
        touched.append(slot)
    if not check:
        with open(os.path.join(G.BP, 'blocks', name + '.json'), 'w',
                  encoding='utf-8') as f:
            json.dump({'format_version': BLOCKS_VER[name],
                       'minecraft:block': block}, f, indent=2, ensure_ascii=False)
            f.write('\n')
    return (name, len(touched), sorted(set(touched)))


BLOCKS_VER = {}


def docs():
    out = {}
    for name in BLOCKS:
        with open(os.path.join(G.BP, 'blocks', name + '.json'), encoding='utf-8') as f:
            doc = json.load(f)
        BLOCKS_VER[name] = doc.get('format_version')
        out[name] = doc['minecraft:block']
    return out


def table_js(pal):
    """The grass section of skin_table.js, rebuilt from the colormap."""
    hexes = ', '.join('"%s"' % h for h, _k, _s in pal)
    slots = ', '.join(str(s) for _h, _k, s in pal)
    biome_rows = []
    for b, hexv in sorted(P.biome_index().items()):
        idx = [i for i, (h, _k, _s) in enumerate(pal) if h == hexv.upper()]
        if idx:
            biome_rows.append('  "%s": %d,' % (b, idx[0]))
    return (
        'export const GRASS_BASE_SKIN = %d;\n' % GRASS_SKIN
        + 'export const GRASS_SLOT_BASE = %d;\n' % GRASS_SLOT_BASE
        + 'export const GRASS_VARIANT_HEX = [%s];\n' % hexes
        + 'export const GRASS_VARIANT_SKIN = [%s];\n' % slots
        + 'export const GRASS_SNOW_SKIN = %d;\n' % SNOW_SKIN
        + 'export const GRASS_ICE_SKIN = %d;\n' % ICE_SKIN
        + 'export const GRASS_SKIN_SET = new Set([...GRASS_VARIANT_SKIN, '
          'GRASS_SNOW_SKIN, GRASS_ICE_SKIN]);\n'
        + 'export const GRASS_BIOME_VARIANT = {\n' + '\n'.join(biome_rows) + '\n};\n'
    )


def main(argv):
    check = '--check' in argv
    pal = palette()
    if len(pal) != 18:
        print('palette changed: %d colours (expected 18)' % len(pal))

    blocks = docs()
    report = [finalize(name, blocks[name], pal, check) for name in BLOCKS]

    # ---- skin_table.js ------------------------------------------------------
    src = open(TABLE, encoding='utf-8').read()
    start = src.index('export const GRASS_BASE_SKIN')
    end = src.index('export const GRASS_BIOME_PATTERNS')
    new = table_js(pal)
    src2 = src[:start] + new + '\n' + src[end:]

    # the fallback patterns keep working for biomes a datapack adds later; they
    # now point at colours that still exist in the table.
    exact = P.biome_index()

    def colour_of(fragment, default):
        """A colour for the substring fallback, from the colormap it belongs to.

        An exact biome name wins, then a name ending in the fragment (so `plains`
        resolves to plains, not to snowy_plains), and only then any biome that
        merely contains it.
        """
        for name in (fragment,):
            if name in exact:
                return exact[name].upper()
        for name, hexv in exact.items():
            if name.endswith('_' + fragment):
                return hexv.upper()
        for name, hexv in exact.items():
            if fragment in name:
                return hexv.upper()
        return default

    def repaint(m):
        fragment = m.group(1)
        colour = colour_of(fragment, m.group(2))
        idx = next((i for i, (h, _k, _s) in enumerate(pal) if h == colour.upper()), None)
        if idx is None:
            return m.group(0)
        # patterns are resolved by hex *and* by index; a colour that is no longer in
        # the colormap would silently fall back to the first variant
        return '["%s", "%s", %d]' % (fragment, colour.upper(), idx)

    src2 = re.sub(r'\["(\w+)", "(#[0-9A-Fa-f]{6})"\]', repaint, src2)
    if not check:
        open(TABLE, 'w', encoding='utf-8').write(src2)

    for name, n, slots in report:
        print('%-14s %-3d grass permutation(s): %s' % (name, n, slots))
    print('palette: %d colours / %d biomes' % (len(pal), len(P.biome_index())))
    if check:
        print('(check only)')
        return 0
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
