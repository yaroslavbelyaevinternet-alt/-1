"""Chroma-key the leftover background out of the item icons.

The pack draws its item icons on a flat blue background (the usual authoring
convention) but never keyed it out, so the super block's inventory icon -- the
`minecraft:item_visual` texture `gg_item_marker_dirt` -- renders with a solid blue
frame around the tile. `render_method: alpha_test` keeps every fully opaque pixel,
so the blue is not hidden, it is drawn.

The fix is the transformation the author intended: background -> alpha 0. Only
item icons are touched. Blue is a real colour in this pack (light blue glazed
terracotta, the blue shulker box), so a blanket blue removal over the block
textures would be destructive.

    python tools/fix_item_icon.py --check
    python tools/fix_item_icon.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G

from PIL import Image

# the authoring background is a near-pure blue; block art never reaches it
def is_chroma(px):
    r, g, b, a = px
    return a > 0 and b > 150 and r < 80 and g < 80


def icons():
    out = []
    for sub in ('textures/items', 'textures/blocks'):
        d = os.path.join(G.RP, sub)
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            if f.startswith('gg_item') and f.endswith('.png'):
                out.append(os.path.join(d, f))
    return out


def main(argv):
    check = '--check' in argv
    total = 0
    for path in icons():
        im = Image.open(path).convert('RGBA')
        px = im.load()
        w, h = im.size
        n = 0
        for y in range(h):
            for x in range(w):
                if is_chroma(px[x, y]):
                    px[x, y] = (0, 0, 0, 0)
                    n += 1
        if not n:
            continue
        total += n
        print('%-46s %4d background px -> alpha 0' % (os.path.basename(path), n))
        if not check:
            im.save(path)
    print('icons keyed: %d pixel(s)%s' % (total, ' (check only)' if check else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
