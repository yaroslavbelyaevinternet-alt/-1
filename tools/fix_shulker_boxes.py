"""Make every shulker box a true six-way box, as vanilla draws it.

Vanilla draws a shulker box as one uniform texture on all six faces -- blocks.json
says `"textures": "white_shulker_box"` with no per-face map, and the model is a
plain cube. The pack instead gives each box three different pictures: a "side", a
"bottom" that is a flat plate of the box colour, and a rotated top. On a real
shulker box that is wrong twice over: the bottom plate is not art the block has,
and a box turned on its side shows a lid where the game shows a side.

So for all seventeen boxes the mask is rebuilt from the vanilla texture alone:

  * `*`     the box texture, `render_method` as vanilla asks (opaque for dyeable
            boxes, alpha_test for the undyed one),
  * `up`    the engine-spun twin of that texture (gg_rot_top_*) so the 180-degree
            spin of a full block's top lands on the same picture,
  * `down`  the texture itself -- no bottom plate.

Per block, not per family: each box is read from its own entry in blocks.json, so
the undyed box takes `undyed_shulker_box_top` and the sixteen dyed ones take their
own `*_shulker_box`.

    python tools/fix_shulker_boxes.py --check
    python tools/fix_shulker_boxes.py
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G
import masklib as M

HERE = os.path.dirname(os.path.abspath(__file__))
DB = json.load(open(os.path.join(HERE, 'data', 'blockdb.json')))
BLOCK = os.path.join(G.BP, 'blocks', 'super_block.json')
SPUN = 'gg_rot_top_'          # atlas keys the pack already ships: 180-degree twins


def spun_twin(tex):
    """An existing atlas key whose pixels are `tex` rotated 180 degrees."""
    from PIL import Image
    want = M.image(tex)
    if want is None:
        return None
    want = want.transpose(Image.ROTATE_180).tobytes()
    for key in M.atlas():
        if not key.startswith(SPUN):
            continue
        im = M.image(key)
        if im is not None and im.size == want_size(tex) and im.tobytes() == want:
            return key
    return None


def want_size(tex):
    return M.image(tex).size


def main(argv):
    check = '--check' in argv
    skin_of = G.js_eval()['constants']['SKIN_BY_TYPE']
    boxes = {t: s for t, s in skin_of.items() if t.endswith('_shulker_box')}
    raw = G.load_jsonc(BLOCK)
    blk = raw['minecraft:block']
    changed = 0
    report = []
    for p in blk['permutations']:
        mi = p['components'].get('minecraft:material_instances')
        if not isinstance(mi, dict):
            continue
        cond = p.get('condition', '')
        m = [re.search(r"gg:s%d'\)==(\d+)" % i, cond) for i in range(3)]
        if not all(m):
            continue
        skin = int(m[0].group(1)) + 16 * int(m[1].group(1)) + 256 * int(m[2].group(1))
        name = next((t for t, s in boxes.items() if s == skin), None)
        if name is None:
            continue
        van = DB[name]['vanilla']['faces']
        bases = {f: t for f, t in van.items() if not f.startswith('_') and t}
        tex = bases.get('north') or next(iter(bases.values()))
        twin = spun_twin(tex)
        render = 'opaque'
        existing = next((v for v in mi.values() if isinstance(v, dict)), {})
        render = existing.get('render_method', render)
        new = {
            '*': {'texture': tex, 'render_method': render},
            'up': {'texture': twin or tex, 'render_method': render},
            'down': {'texture': tex, 'render_method': render},
        }
        if new != mi:
            mi.clear()
            mi.update(new)
            changed += 1
            report.append((name, tex, twin, render))
    print(f'shulker mask permutations rewritten: {changed}')
    for name, tex, twin, render in sorted(set(report)):
        print(f'  {name.replace("minecraft:", ""):22s} side/down={tex:22s} up={twin} ({render})')
    if check:
        print('(check only, nothing written)')
        return 0
    if changed:
        with open(BLOCK, 'w', encoding='utf-8') as f:
            json.dump(raw, f, indent=2, ensure_ascii=False)
            f.write('\n')
        print('wrote', BLOCK)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
