"""Give every glass camouflage a real top face.

The fault
---------
`super_glass` has 36 geometries. Each of them draws the mask as one 16-cube and
addresses three material instances by name:

    geometry.gg_glass_<y|x|z>_<m0|m1>_<face>
        up   -> "top"      (m0) / "glass" (m1)
        down -> "bottom"
        rest -> "*"

`top` therefore has to exist. It did not: of 1225 camouflage permutations, 529
named only `*`, and 267 of the 635 skins had the slot missing on *some* of their
permutations. On those the engine resolved `up` to `*` -- the side texture -- and
that is the literal cause of "the top face of the glass shows a side".

The rule
--------
`top` is never derived from the side. It is vanilla's own top texture for the
block the camouflage imitates, and `bottom` is vanilla's bottom, read from the
block database. No tint, no `isotropic`: the glass render path is a cut-out
(`alpha_test_single_sided`), and shuffling a top's UVs is what makes a decoy look
like a different block than the one beside it.

    python tools/fix_glass_top.py --check
    python tools/fix_glass_top.py --audit
"""
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G

HERE = os.path.dirname(os.path.abspath(__file__))
DB = json.load(open(os.path.join(HERE, 'data', 'blockdb.json')))
GLASS = os.path.join(G.BP, 'blocks', 'super_glass.json')
TABLE = os.path.join(G.BP, 'scripts', 'skin_table.js')

ALIAS = {'piston_top': 'piston_top_normal', 'pumpkin_face': 'gg_pumpkin_face_off'}

# Slots that are grass art and are written by fix_grass_skin.py: their top is the
# biome-tinted vanilla top, which only that tool can produce.
# Grass is recognised by its art, not by a slot number: the glass block reuses
# several grass slots for its own state variants (a creaking heart, a trial
# spawner), so a slot list would repaint those with grass.
GRASS_ART = ('gg_grass_side_', 'gg_grass_top_', 'gg_grass_top', 'gg_grass_side')


def skin_map():
    src = open(TABLE, encoding='utf-8').read()
    body = re.search(r'export const SKIN_BY_TYPE = \{(.*?)\n\};', src, re.S).group(1)
    out = {}
    for type_id, skin in re.findall(r'"([^"]+)"\s*:\s*(\d+)', body):
        out.setdefault(int(skin), type_id)
    return out


def oriented_camo():
    """ORIENTED_CAMO index -> (skin, axis): camouflage 576+n is a stated (skin, axis)."""
    src = open(TABLE, encoding='utf-8').read()
    body = re.search(r'ORIENTED_CAMO = \[(.*?)\];', src, re.S).group(1)
    return [(int(a), int(b)) for a, b in re.findall(r'\[(\d+),(\d+)\]', body)]


def bases(block):
    states = block['description']['states']

    def top(name):
        v = states[name]['values']
        return v['max'] + 1 if isinstance(v, dict) else len(v)

    return top('gg:s0'), top('gg:s1'), top('gg:s2')


def resolve(condition, b):
    """(skin, axis) a permutation serves; axis 0 when it does not state one."""
    got = [re.search(r"gg:s%d'\)==(\d+)" % i, condition) for i in (0, 1, 2)]
    if not all(got):
        return None
    s0, s1, s2 = (int(g.group(1)) for g in got)
    raw = s0 + b[0] * s1 + b[0] * b[1] * s2
    if "camo_rot')==1" in condition:
        camo = 576 + raw
        pair = oriented_camo()
        return pair[camo - 576] if camo - 576 < len(pair) else None
    return (raw, 0)


_VANILLA = {}


def vanilla_blocks():
    """Vanilla's own block -> texture map, for names the pack database lacks."""
    if not _VANILLA:
        doc = G.load_jsonc(os.path.join(G.VANILLA, 'resource_pack', 'blocks.json'))
        for name, rec in doc.items():
            if not isinstance(rec, dict) or 'textures' not in rec:
                continue
            tex = rec['textures']
            if isinstance(tex, str):
                faces = {f: tex for f in ('north', 'east', 'south', 'west', 'up', 'down')}
            else:
                side = tex.get('side') or tex.get('*')
                faces = {'north': side, 'east': side, 'south': side, 'west': side,
                         'up': tex.get('up') or side, 'down': tex.get('down') or side}
            _VANILLA['minecraft:' + name] = {f: t for f, t in faces.items() if t}
    return _VANILLA


def vanilla_faces(name):
    """World face -> texture, from the pack database, then from vanilla's own map."""
    rec = DB.get(name) or {}
    faces = (rec.get('vanilla') or {}).get('faces') or {}
    if not faces:
        faces = vanilla_blocks().get(name) or {}
    return {f: ALIAS.get(t, t) for f, t in faces.items()
            if not f.startswith('_') and t}


def render_of(mi):
    for ent in mi.values():
        if isinstance(ent, dict) and ent.get('render_method'):
            return ent['render_method']
    return 'alpha_test_single_sided'


def variant_parent():
    """gg:variant/* slots -> the vanilla block whose art they reuse."""
    src = open(TABLE, encoding='utf-8').read()
    body = re.search(r'SKIN_VARIANT = \{([^}]*)\}', src, re.S).group(1)
    out = {}
    for slot, parent in re.findall(r'(\d+): \{ parent: (\d+)', body):
        out[int(slot)] = int(parent)
    return out


_MASK = {}


def mask_table():
    """(skin, axis 0) -> the material map the super block uses for that skin.

    The super block's own mask is already the picture every audit agrees on: it is
    the layout that reproduces vanilla face for face. The glass decoy imitates the
    same block, so its roof and floor are read from there instead of being guessed
    from a `blocks.json` entry, where vanilla is free to point `up` at a side
    (a barrel's `up` really is `barrel_side`, because its ends are its *poles*).
    """
    if not _MASK:
        import permresolve as PR
        table, _conflicts = PR.super_block_table()
        for (skin, axis), (mi, _geom, _snd) in table.items():
            if axis == 0:
                _MASK[skin] = mi
    return _MASK


def top_bottom(mi, skin, skins, parents, seen=None):
    """The material entries for `top` and `bottom`, from vanilla's own faces.

    A uniform block genuinely has the same texture on every face -- granite's top
    *is* its side, and vanilla draws it that way. What must never happen is a
    block with a distinct top (grass, pumpkin, a log, deepslate) showing its side
    up there, so the fallback to `*` is only taken when vanilla itself has no
    separate top for that block.
    """
    seen = seen or set()
    if skin not in seen:
        parent = parents.get(skin)
        if parent is not None:
            return top_bottom(mi, parent, skins, parents, seen | {skin})
    mask = mask_table().get(skin)
    if mask:
        render = render_of(mi)
        up = mask.get('up')
        down = mask.get('down')
        if isinstance(up, dict):
            return ({'texture': up['texture'], 'render_method': render},
                    {'texture': (down or up)['texture'], 'render_method': render})
    name = skins.get(skin)
    faces = vanilla_faces(name) if name else {}
    render = render_of(mi)
    top = faces.get('up')
    bottom = faces.get('down') or top
    if top is None:
        if 'top' in mi:
            return None, None          # already written; nothing to fall back to
        star = mi.get('*')
        tex = star.get('texture') if isinstance(star, dict) else star
        if not isinstance(tex, str):
            return None, None
        return ({'texture': tex, 'render_method': render},
                {'texture': tex, 'render_method': render})
    return ({'texture': top, 'render_method': render},
            {'texture': bottom, 'render_method': render})


def audit(block):
    b = bases(block)
    skins = skin_map()
    seen = collections.Counter()
    gaps = collections.defaultdict(set)
    for p in block['permutations']:
        mi = (p.get('components') or {}).get('minecraft:material_instances')
        if not mi:
            continue
        got = resolve(p['condition'], b)
        if not got:
            continue
        skin, _axis = got
        seen[skin] += 1
        if 'top' not in mi or 'bottom' not in mi:
            gaps[skin].add('camo1' if "camo_rot')==1" in p['condition'] else 'camo0')
    missing = {s: v for s, v in gaps.items() if s not in GRASS_SLOTS}
    return seen, missing


def is_grass(mi):
    blob = json.dumps(mi)
    return 'gg_grass_' in blob


def fix_grass(skin, mi, skins, parents, render):
    """Grass on the cut-out path: baked colour on the roof, matching the walls.

    `fix_grass_skin.py` owns grass art, but it has to know which texture goes up,
    and that answer is the super-block mask's. For a grass skin the mask's top is
    `gg_grass_top`, the grey texture the *opaque* blocks tint; the glass block
    draws cut out, so it needs the recoloured twin for the same biome instead --
    same multiplication, done once, so roof and walls of one decoy agree.
    """
    def tex(key):
        ent = mi.get(key)
        return ent.get('texture') if isinstance(ent, dict) else ent

    side = tex('*') or tex('north') or ''
    roof = tex('top') or tex('up') or ''
    # the roof is whatever colour the walls were baked with: one colour per decoy,
    # so a roof and a wall of the same block can never disagree
    for candidate in (side, roof, tex('up')):
        if isinstance(candidate, str) and candidate.startswith('gg_grass_side_') \
                and not candidate.startswith(('gg_grass_side_snow', 'gg_grass_winter')):
            key = candidate.replace('gg_grass_side', 'gg_grass_top', 1)
            return ({'texture': key, 'render_method': render},
                    {'texture': 'gg_dirt', 'render_method': render})
    for candidate in (roof, tex('up'), side):
        # snow and ice keep the grey top: vanilla shows the plain soil top of a
        # snow-covered block from above, and only the sides are the snowy swap
        if isinstance(candidate, str) and candidate.startswith('gg_grass_top_'):
            return ({'texture': candidate, 'render_method': render},
                    {'texture': 'gg_dirt', 'render_method': render})
    for candidate in (roof, tex('up'), side):
        if isinstance(candidate, str) and candidate.startswith(
                ('gg_grass_side_snow', 'gg_grass_winter')):
            return ({'texture': 'gg_grass_top', 'render_method': render},
                    {'texture': 'gg_dirt', 'render_method': render})
    top = mask_table().get(skin, {}).get('up')
    top = top['texture'] if isinstance(top, dict) else top
    if not top or top.startswith('gg_grass_top'):
        # `gg_grass_top` is the *grey* texture: the opaque blocks let the client
        # tint it, the cut-out glass block cannot, so it must ask for one baked
        # colour -- the plains one, which is what an un-baked lookup resolves to.
        return ({'texture': 'gg_grass_top_92bc59', 'render_method': render},
                {'texture': 'gg_dirt', 'render_method': render})
    return ({'texture': top, 'render_method': render},
            {'texture': 'gg_dirt', 'render_method': render})


def main(argv):
    check = '--check' in argv
    doc = json.load(open(GLASS, encoding='utf-8'))
    block = doc['minecraft:block']
    b = bases(block)
    skins = skin_map()
    parents = variant_parent()

    if '--audit' in argv:
        seen, missing = audit(block)
        print('skins: %d, permutations: %d' % (len(seen), sum(seen.values())))
        print('skins without a top/bottom slot: %d' % len(missing))
        for s in sorted(missing)[:8]:
            print('   %-4d %-38s missing on %s'
                  % (s, skins.get(s, '?'), ', '.join(sorted(missing[s]))))
        return 0

    fixed, kept = 0, 0
    for p in block['permutations']:
        comps = p.get('components') or {}
        mi = comps.get('minecraft:material_instances')
        if not mi:
            continue
        got = resolve(p['condition'], b)
        if not got:
            continue
        skin = got[0]
        # A glass disguise is refused for this block by `glassSkinOk` -- coloured
        # glass belongs to the door and the trapdoor -- so those permutations can
        # never be reached and are left exactly as they are. Painting them would
        # put coloured-glass art on the block the predicate exists to keep clean.
        name = skins.get(skin) or ''
        if 'glass' in name:
            kept += 1
            continue
        render = render_of(mi)
        if is_grass(mi):
            got_tb = fix_grass(skin, mi, skins, parents, render)
            if got_tb is None:
                kept += 1
                continue
            top, bottom = got_tb
        else:
            top, bottom = top_bottom(mi, skin, skins, parents)
        if top is None:
            continue
        # Whatever the slot held -- nothing, a side, or a pre-spun twin -- the
        # roof of the decoy must be vanilla's own roof for that block. Only the
        # side art is allowed to carry a turned layout.
        changed = False
        if mi.get('top') != top:
            mi['top'] = top
            changed = True
        if mi.get('bottom') != bottom:
            mi['bottom'] = bottom
            changed = True
        if changed:
            fixed += 1
    print('glass permutations given vanilla top/bottom: %d (grass: %d)' % (fixed, kept))
    if check:
        print('(check only)')
        return 0
    with open(GLASS, 'w', encoding='utf-8') as f:
        json.dump(doc, f, indent=2, ensure_ascii=False)
        f.write('\n')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
