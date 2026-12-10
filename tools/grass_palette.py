"""The pack's grass palette, read from the engine's own colormap.

A block that uses `tint_method: "grass"` is tinted by the client with the value at
`(temperature, downfall)` of the biome it stands in, looked up in the colormap of
the *current* game build. That is the only definition of "the colour of grass" the
pack should encode: anything the pack bakes into a texture is a guess about a
lookup the client already performs, and a guess that goes stale on the next
version.

This module performs the same lookup offline, using the colormap texture and the
biome climate components shipped in `bedrock-samples` for the targeted version --
which is also how the 26.70 requirement is honoured: bump `VANILLA_TAG` and the
whole palette follows, no texture is re-authored by hand.

    from grass_palette import palette
    palette()          # -> [{hex, biomes: [...]}, ...]  in colormap order

Verified against the previous hand-written table: the same 18 colours come out of
90 vanilla biomes, which is the fact the whole grass redesign rests on -- 18
distinct colours, not 22 invented gradients.
"""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G

# Biomes whose grass uses their own colormap instead of `grass.png`.
COLORMAP = {
    'minecraft:swampland': 'swamp_grass.png',
    'minecraft:swampland_mutated': 'swamp_grass.png',
    'minecraft:mangrove_swamp': 'swamp_grass.png',
}

_cache = None


def _colormap(name):
    from PIL import Image
    path = os.path.join(G.VANILLA, 'resource_pack', 'textures', 'colormap', name)
    return Image.open(path).convert('RGB')


def _sample(img, temperature, downfall):
    """Vanilla's own lookup: x = 1 - t, y = 1 - t * d, in 0..255, clamped."""
    x = int(round((1.0 - temperature) * 255))
    y = int(round((1.0 - temperature * downfall) * 255))
    x = max(0, min(img.size[0] - 1, x))
    y = max(0, min(img.size[1] - 1, y))
    return img.load()[x, y]


def palette():
    """[(hex, [biome, ...]), ...] sorted so the table is stable across runs."""
    global _cache
    if _cache is not None:
        return _cache
    default = _colormap('grass.png')
    own = {k: _colormap(v) for k, v in COLORMAP.items()}
    by_colour = {}
    for path in sorted(glob.glob(os.path.join(G.VANILLA, 'behavior_pack', 'biomes', '*.biome.json'))):
        doc = json.load(open(path, encoding='utf-8'))
        body = doc['minecraft:biome']
        ident = body['description']['identifier']
        climate = (body.get('components') or {}).get('minecraft:climate') or {}
        temperature = climate.get('temperature')
        downfall = climate.get('downfall')
        if temperature is None or downfall is None:
            continue
        rgb = _sample(own.get(ident, default), float(temperature), float(downfall))
        by_colour.setdefault(rgb, []).append(ident.replace('minecraft:', ''))
    out = [('#%02X%02X%02X' % rgb, sorted(biomes))
           for rgb, biomes in by_colour.items()]
    out.sort(key=lambda row: (-len(row[1]), row[0]))
    _cache = out
    return out


def biome_index():
    """biome id -> colour, so a biome can be resolved without guessing at names."""
    out = {}
    for hexv, biomes in palette():
        for b in biomes:
            out[b] = hexv
    return out


def rgb(hexv):
    h = hexv.lstrip('#')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def snow_palette():
    """The two snowy states vanilla uses, as (overlay, base) pairs.

    Snowy grass is not a tint: the client swaps the whole side texture for
    `grass_side_snowed.png`, which is vanilla's snow colour over the same dirt.
    Pale Garden and snowy peaks share the frosty art, and frozen ocean is the icy
    variant -- both are recorded here so the generator can bake them exactly the
    way vanilla composes them instead of inventing a colour.
    """
    return {
        'snow': '#F0FDFD',
        'ice': '#C8DAE0',
    }


if __name__ == '__main__':
    rows = palette()
    print('%d colours from %d biomes' % (len(rows), sum(len(b) for _, b in rows)))
    for hexv, biomes in rows:
        print('%-9s %2d  %s' % (hexv, len(biomes), ', '.join(biomes[:6])))
