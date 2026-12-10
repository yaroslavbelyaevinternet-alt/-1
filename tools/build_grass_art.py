"""Build the grass disguise the way vanilla builds grass: grey art plus a tint.

Two independent faults are fixed here, both of which made grassland read as dark
green in 2.9.9:

**1. The side texture was already tinted, and then tinted again.**
`gg_grass_side_flat.png` carried colours around `#617D3A`, i.e. dirt mixed with an
average green. The block then asked for `tint_method: "grass"`, so the client
multiplied that green by the biome colour as well. Vanilla never does this: only
the *overlay* pixels of `grass_side.tga` are grey (they are meant to be tinted),
while the dirt pixels carry alpha 0 and are drawn from `dirt.png` untouched, with
no tint. Multiplying dirt by a dark green is what turned the sides dark.

So the generated side texture keeps vanilla's alpha channel exactly -- overlay
pixels opaque and grey, dirt pixels transparent -- and the material says
`alpha_masked_tint: true`. The client then tints only the overlay; the dirt half is
drawn from `gg_dirt`, untinted.

**2. The palette was hand-written and stale, and the axis-rotated faces were wrong.**
The 22 pre-baked `gg_grass_side_bNN` files were gradients between invented colours,
and the rotatable disguise (`gg:axis`) pointed its `west`/`east` faces at
`gg_grass_top` with `tint_method: grass` -- a grey top tinted green sticks out
immediately next to a real grass block.

Now the palette comes from `grass_palette.py`, which performs the engine's own
colormap lookup over every vanilla biome: 18 colours for 90 biomes, and every
biome/snow case is covered by construction rather than by a list someone
maintained. Each generated texture is the vanilla overlay with its grey scaled by
the exact biome colour, which is *identical* to what the client computes when it
tints the grey texels -- so the disguise matches vanilla pixel for pixel, in every
biome, at every rotation.

Outputs
    textures/blocks/gg_grass_side.png            grey overlay + vanilla alpha
    textures/blocks/gg_grass_top.png             vanilla top, grey
    textures/blocks/gg_grass_side_<key>.png      per-colour pre-tinted variant
    textures/blocks/gg_grass_side_snow.png       vanilla snow-capped side
    textures/blocks/gg_grass_winter_ice.png      frozen-ocean ice variant
    textures/terrain_texture.json                entries for all of the above

    python tools/build_grass_art.py [--check]
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G
import grass_palette as P

from PIL import Image

BLOCK_TEX = os.path.join(G.RP, 'textures', 'blocks')
VANILLA_TEX = os.path.join(G.VANILLA, 'resource_pack', 'textures', 'blocks')
TERRAIN = os.path.join(G.RP, 'textures', 'terrain_texture.json')

# The two textures the disguise uses directly. `gg_grass_side` is grey on purpose:
# the client tints it. `gg_dirt` is vanilla's dirt, untinted, exactly as vanilla
# draws the lower half of a grass side.
GREY_SIDE = 'gg_grass_side'
GREY_TOP = 'gg_grass_top'
DIRT = 'gg_dirt'


def load(path):
    return Image.open(path).convert('RGBA')


def key_of(hexv):
    """Stable texture key for a colour: gg_grass_side_92bc59."""
    return 'gg_grass_side_' + hexv.lstrip('#').lower()


def top_key_of(hexv):
    """The same colour for a top face: gg_grass_top_92bc59.

    The opaque blocks let the client tint the grey top, but the glass block draws
    with a cut-out render method, so it gets the recolour baked in -- one texture
    per colour, produced by the same multiplication the client would perform. That
    is how the decoy's roof matches the block beside it in every biome instead of
    hoping a tint applies on the cut-out path.
    """
    return 'gg_grass_top_' + hexv.lstrip('#').lower()


def tint(grey, hexv):
    """Multiply the grey art by the biome colour -- just what the client does."""
    r, g, b = P.rgb(hexv)
    out = Image.new('RGBA', grey.size)
    src, dst = grey.load(), out.load()
    for y in range(grey.size[1]):
        for x in range(grey.size[0]):
            p = src[x, y]
            if p[3] == 0:
                dst[x, y] = (0, 0, 0, 0)
                continue
            dst[x, y] = (p[0] * r // 255, p[1] * g // 255, p[2] * b // 255, p[3])
    return out


def blend_over(base, overlay):
    """overlay over base, honouring alpha -- the composite vanilla draws."""
    out = base.copy()
    bpx, opx = out.load(), overlay.load()
    for y in range(out.size[1]):
        for x in range(out.size[0]):
            o = opx[x, y]
            if o[3] == 0:
                continue
            if o[3] == 255:
                bpx[x, y] = o
                continue
            a = o[3] / 255.0
            b = bpx[x, y]
            bpx[x, y] = (int(o[0] * a + b[0] * (1 - a)),
                         int(o[1] * a + b[1] * (1 - a)),
                         int(o[2] * a + b[2] * (1 - a)), 255)
    return out


def snow_side():
    """Vanilla's own snow-capped grass side, copied rather than approximated.

    Snowy grass is not a tint: the client swaps the whole texture. Using vanilla's
    `grass_side_snowed.png` byte for byte guarantees the winter disguise cannot
    disagree with the real snow-covered block next to it.
    """
    return load(os.path.join(VANILLA_TEX, 'grass_side_snowed.png'))


def ice_side():
    """Vanilla's snow side cooled towards the frozen-ocean hue vanilla uses."""
    base = snow_side()
    r, g, b = P.rgb('#C8DAE0')
    px = base.load()
    for y in range(base.size[1]):
        for x in range(base.size[0]):
            p = px[x, y]
            if p[3] == 0:
                continue
            # only the white snow cap is tinted; the dirt below stays dirt
            if min(p[0], p[1], p[2]) > 200:
                px[x, y] = (p[0] * r // 255, p[1] * g // 255, p[2] * b // 255, p[3])
    return base


def side_with_dirt(grey_overlay):
    """Overlay composited over our own dirt, so the disguise is one texture.

    The block still asks for `alpha_masked_tint`, which multiplies by the alpha of
    this texture -- all opaque after compositing, so no tint is applied and the
    pixels are exactly what vanilla shows: dirt below, tinted grass above.
    """
    dirt = load(os.path.join(VANILLA_TEX, 'dirt.png'))
    return blend_over(dirt, grey_overlay)


def write(img, key):
    path = os.path.join(BLOCK_TEX, key + '.png')
    img.save(path)
    return path


def main(argv):
    check = '--check' in argv
    vanilla_side = load(os.path.join(VANILLA_TEX, 'grass_side.tga'))
    vanilla_top = load(os.path.join(VANILLA_TEX, 'grass_top.png'))

    # The overlay alpha *is* vanilla's: it is the mask the client applies the biome
    # colour through, so it must not be re-authored.
    grey_side = vanilla_side.copy()
    grey_side.putalpha(vanilla_side.split()[3])

    rows = P.palette()
    entries = {}
    written = []
    grey_top = vanilla_top.copy()
    for hexv, _biomes in rows:
        key = key_of(hexv)
        tkey = top_key_of(hexv)
        entries[key] = {'textures': 'textures/blocks/' + key}
        entries[tkey] = {'textures': 'textures/blocks/' + tkey}
        if not check:
            write(side_with_dirt(tint(grey_side, hexv)), key)
            write(tint(grey_top, hexv), tkey)
        written.append(key)

    entries[GREY_SIDE] = {'textures': 'textures/blocks/' + GREY_SIDE}
    entries[GREY_TOP] = {'textures': 'textures/blocks/' + GREY_TOP}
    entries['gg_grass_side_snow'] = {'textures': 'textures/blocks/gg_grass_side_snow'}
    # the winter side and the ice side are the same file under the names the block
    # data uses; both have to exist or a texture lookup fails at load time
    entries['gg_grass_winter_snow'] = {'textures': 'textures/blocks/gg_grass_side_snow'}
    entries['gg_grass_winter_ice'] = {'textures': 'textures/blocks/gg_grass_winter_ice'}
    if not check:
        write(vanilla_side, GREY_SIDE)          # grey overlay + vanilla alpha
        write(vanilla_top, GREY_TOP)            # grey top, tinted by the client
        write(snow_side(), 'gg_grass_side_snow')
        write(ice_side(), 'gg_grass_winter_ice')

        doc = G.load_jsonc(TERRAIN)
        doc.setdefault('texture_data', {}).update(entries)
        with open(TERRAIN, 'w', encoding='utf-8') as f:
            json.dump(doc, f, indent=2)
            f.write('\n')

    print('grass: %d colours x %d biomes' % (len(rows), sum(len(b) for _, b in rows)))
    for hexv, biomes in rows:
        print('  %-9s %-22s %s' % (hexv, key_of(hexv), ', '.join(biomes[:4])))
    print('files %s: %s' % ('would write' if check else 'written',
                            ', '.join(written[:4]) + ' ...'))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
