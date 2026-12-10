"""Make every glass geometry read its top from `top`, whatever side the glass is on.

The fault
---------
`super_glass` ships 36 geometries: three "mask axes" (y/x/z) times two modes times
six glass faces. The mask axis was implemented by *rotating the material routing*
of the mask cube, not the cube itself -- every cube in the file is the same
`[-8,0,-8] 16x16x16` box with the same UVs:

    geometry.gg_glass_y_m0_north   up -> "top"     down -> "bottom"   sides -> "*"
    geometry.gg_glass_x_m0_north   west -> "top"   east -> "bottom"   rest -> "*"
    geometry.gg_glass_z_m0_north   south -> "bottom"                  rest -> "*"

So as soon as the block picked an x or z mask axis, the face that vanilla calls
the top was painted on a **side**, and the world's top face fell back to `*` --
the side texture. That is the reported defect in its most literal form: the roof
of the glass decoy showing wall art, and a wall showing roof art.

What this tool does
-------------------
One rule, applied to all 36 geometries:

    a face uses "top"    when it is the world's up
    a face uses "bottom" when it is the world's down
    every other visible face uses "*"
    the face that is glass keeps "glass"

The mask is a full cube, so it has no front of its own: an upright cube of the
imitated block is the only layout that can agree with the real block standing
next to it. Glass stays where the block put it, and culling is untouched -- the
rules address bones, cubes and faces, none of which change here.

    python tools/fix_glass_geo.py --check
    python tools/fix_glass_geo.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G

GEO = os.path.join(G.RP, 'models', 'blocks', 'super_glass.geo.json')


def route(face):
    if face == 'up':
        return 'top'
    if face == 'down':
        return 'bottom'
    return '*'


def main(argv):
    check = '--check' in argv
    doc = json.load(open(GEO, encoding='utf-8'))
    changed = 0
    for geometry in doc['minecraft:geometry']:
        for bone in geometry['bones']:
            if bone['name'] != 'panel':
                continue          # `shell` is the glass body, it stays glass
            for cube in bone['cubes']:
                for face, entry in cube['uv'].items():
                    want = route(face)
                    if entry.get('material_instance') != want:
                        entry['material_instance'] = want
                        changed += 1
    print('mask faces re-routed to top/bottom/*: %d' % changed)
    if check:
        print('(check only)')
        return 0
    if changed:
        with open(GEO, 'w', encoding='utf-8') as f:
            json.dump(doc, f, indent=2)
            f.write('\n')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
