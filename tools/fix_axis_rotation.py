"""Give every rotated mask the correct top/bottom textures.

The defect
----------
`gg:axis` rotates the mask through `minecraft:transformation`, but
material_instances are absolute. A rotated mask therefore keeps its `up` texture
on the world's top face: turn a log and its rings, a barrel and its lid, a grass
block and its green overlay all stay pointing at the sky.

Why it cannot be fixed in place
-------------------------------
The art permutations are shared: for every skin, one permutation serves the
horizontal axes (0, 3, 4, 5) and one serves the vertical ones (1, 2, 6..13).
Rotating about Y keeps up on up, so the horizontal group is fine as-is; but each
vertical orientation needs a *different* face layout, and they currently share a
single permutation. The fix is to give every vertical-orientation group that
actually needs a distinct layout its own permutation.

Budget
------
A permutation costs an entry in the array, while the permutation *space* (the
product of the state ranges) stays untouched. The pack held 1,053 entries for a
10,752-permutation space, so there is room; this tool prints the new entry count
so growth is always observable.

Geometry-aware compensation
---------------------------
The turn is applied to the world-face report, which is derived through the
geometry's face -> material map. That keeps three existing compensations intact:
  * axis 0 uses `gg_rot_top_*`, a pre-rotated vanilla top, because the engine
    spins a full block's top by 180 degrees and axis 0 has no transformation;
  * axes 1 and 2 render through `gg_full_ax` / `gg_full_az`;
  * the pack's native geometries swap east/west to cancel the cube mirroring.

Run with --check to report without writing.
"""
import copy
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G
import masklib as M
from verify_faces import FACES, apply_rot, ax_to_rot, expand_art

BLOCK = os.path.join(G.BP, 'blocks', 'super_block.json')
HORIZ = (0, 3, 4, 5)          # rotations about Y: keep up/down on up/down
VERT = (1, 2, 6, 7, 8, 9, 10, 11, 12, 13)


ROLE_KEYS = {'*', 'up', 'down', 'north', 'south', 'east', 'west'}


def is_role_geometry(geom):
    """True when the geometry only re-routes the six cube faces (role map).

    Custom geometries such as the vault shell or the native observer/piston
    models name materials after body parts (vault_outer_north, ...). Those
    layouts are hand-authored per face and must not be regenerated here; only
    plain cubes and the two axis role geometries are safe to rotate."""
    if not isinstance(geom, str) or geom == 'minecraft:geometry.full_block':
        return True
    from verify_faces import face_maps
    fm = face_maps().get(geom)
    if not fm:
        return True          # per-face box UV: materials indexed by plain face name
    return set(fm.values()) <= ROLE_KEYS


def art_perms(blk):
    """(skin, axis) -> perm index, for permutations carrying materials."""
    dom = G.dom_of(blk)
    order = ['gg:s2', 'gg:s1', 'gg:s0', 'gg:axis']
    table = {}
    for i, p in enumerate(blk['permutations']):
        if 'minecraft:material_instances' not in p['components']:
            continue
        for env in G.expand(p['condition'], dom, order):
            table[(G.skin_of(env), env['gg:axis'])] = i
    return table


def geom_of(perm):
    g = perm['components'].get('minecraft:geometry')
    return g if isinstance(g, str) else (g or {}).get('identifier')


def axis_condition(cond, axis):
    """Rewrite a condition so gg:axis is pinned to `axis`."""
    body = re.sub(r"q\.block_state\('gg:axis'\)==(\d+)", '__AXIS__', cond)
    body = re.sub(r"q\.block_state\('gg:axis'\)!=\d+", '__AXIS__', body)
    if '__AXIS__' in body:
        return re.sub(r'__AXIS__', str(axis), body)
    return f"q.block_state('gg:axis')=={axis}&&({cond})" if cond else f"q.block_state('gg:axis')=={axis}"


def main(argv):
    write = '--check' not in argv
    with open(BLOCK, encoding='utf-8') as f:
        doc = json.load(f)
    blk = doc['minecraft:block']
    rots = ax_to_rot()
    table = art_perms(blk)
    perms = blk['permutations']

    # Only skins whose art is the same set of textures on every axis are
    # surfaces of revolution (logs, pillars, barrels, soil): for those a turn
    # must be a pure rotation. Skins whose texture set changes per axis are
    # directional by design (bookshelf fronts, the vault shell) and are skipped.
    texsets = {}
    for (skin, axis), idx in table.items():
        mi = perms[idx]['components']['minecraft:material_instances']
        texsets.setdefault(skin, set()).add(
            tuple(sorted(str(v.get('texture')) for v in mi.values() if isinstance(v, dict))))
    rotatable = {s for s, sets in texsets.items() if len(sets) == 1}

    # Group the vertical axes of each skin by the layout they must show.
    plans = {}       # (skin, layout_key) -> {'axes': [...], 'mi': {...}, 'proto': perm}
    horiz_ok = horiz_bad = 0
    for (skin, axis), idx in sorted(table.items()):
        if axis not in VERT:
            continue
        perm = perms[idx]
        mi = perm['components']['minecraft:material_instances']
        geom = geom_of(perm)
        if not is_role_geometry(geom) or skin not in rotatable:
            continue
        base_mi = table.get((skin, 0))
        if base_mi is None:
            continue
        base = expand_art(perms[base_mi]['components']['minecraft:material_instances'],
                          geom_of(perms[base_mi]))
        rot = rots.get(axis, (0, 0, 0))
        want = {apply_rot(f, rot): t for f, t in base.items()}
        cur = expand_art(mi, geom)
        if cur == want:
            horiz_ok += 1
            continue
        horiz_bad += 1
        key = (skin, tuple(sorted(want.items())))
        plans.setdefault(key, {'axes': [], 'want': want, 'perm': perm, 'geom': geom,
                               'mi': mi})['axes'].append(axis)

    # Sanity: the horizontal group must already be correct (rotation about Y).
    for (skin, axis), idx in sorted(table.items()):
        if axis in HORIZ and axis != 0 and skin in rotatable:
            perm = perms[idx]
            if not is_role_geometry(geom_of(perm)):
                continue
            base_mi = table.get((skin, 0))
            if base_mi is None:
                continue
            base = expand_art(perms[base_mi]['components']['minecraft:material_instances'],
                              geom_of(perms[base_mi]))
            want = {apply_rot(f, rots.get(axis, (0, 0, 0))): t for f, t in base.items()}
            if expand_art(perm['components']['minecraft:material_instances'], geom_of(perm)) != want:
                print(f'  WARN horizontal axis {axis} of skin {skin} is wrong too')

    print(f'vertical (skin,axis) already correct: {horiz_ok}   needing a distinct layout: {horiz_bad}')
    print(f'distinct layouts to add: {len(plans)}')

    if not write:
        return 0

    added = 0
    for (skin, _), plan in sorted(plans.items()):
        proto = plan['perm']
        mi = plan['mi']
        # Build the new material map: keep every non-texture property, swap textures
        # for the geometry's own material keys.
        from verify_faces import face_maps
        fmap = face_maps().get(plan['geom'], {})
        inv = {}
        for gface, mkey in fmap.items():
            inv.setdefault(mkey, []).append(gface)

        proto_star = mi.get('*', {'render_method': 'opaque'})
        out = {}
        for face in FACES:
            tex = plan['want'].get(face)
            if tex is None:
                continue
            keys = inv.get(face, [face])
            for k in keys:
                slot = dict(mi.get(k, proto_star))
                slot['texture'] = tex
                out[k] = slot
        if not out:
            continue

        for axis in plan['axes']:
            newp = copy.deepcopy(proto)
            newp['condition'] = axis_condition(proto.get('condition', ''), axis)
            newp['components']['minecraft:material_instances'] = copy.deepcopy(out)
            perms.append(newp)
            added += 1

    with open(BLOCK, 'w', encoding='utf-8') as f:
        json.dump(doc, f, indent=2)
        f.write('\n')
    print(f'added {added} permutations; array now {len(perms)} entries')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
