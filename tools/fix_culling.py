"""Derive every culling rule from the geometry, so the data cannot disagree with the model.

The pack's culling story is short to state and easy to get wrong:

**A face may be dropped only when it is truly shared.**
Two decoys flush against each other draw the same plane twice, and one of those
planes is wasted. But "flush" is a property of the *geometry box in the world*, not
of the block, the material or the family it belongs to -- so this fixer reads the
box and decides face by face:

* the face must lie exactly on the cell boundary (``-8/8`` in x and z, ``0/16`` in
  y). A door's inner face sits at ``-5``: it opens onto the air inside the cell,
  and culling it would punch a hole straight through the door whenever a second
  door is placed behind it;
* the face must be drawn at all (it needs a UV entry);
* the neighbour must be the *same permutation*. ``same_block`` fires against a
  differently-oriented decoy of the same block -- two thin panels at right angles
  share only an edge -- so culling a whole face there deletes a visible side.
  ``same_block_permutation`` restricts the rule to a neighbour of the identical
  shape, which is the only neighbour guaranteed to be flush;
* the placement must not be rotated by ``minecraft:transformation``. A rule says
  "when the neighbour is *this* way the face may go"; the door's open shelf state
  reuses one geometry under four yaw rotations, and a rotated box has its flush
  face on a different side. How the engine applies a rule under a rotated
  transformation is not specified in the shipped schemas, so this fixer refuses to
  guess: rotated placements are left unculled. Nothing visible is lost -- an
  unculled face is simply drawn -- and the case that matters, two identical decoys
  placed side by side, is covered.

`cull_against_full_and_opaque` stays **on**: it culls a face against a full,
opaque vanilla neighbour, and since every face this fixer keeps lies on the cell
boundary, such a neighbour covers it exactly. It does *not* act on vanilla glass --
glass is neither full nor opaque -- which is precisely what the product owner asked
for: no culling between vanilla glass and a glass disguise.

**One rule body, many geometries.** A rule names geometry *parts* (bone, cube,
face), and a family of geometries can satisfy one body: the door's leaf and its
``_ax``/``_az`` turns are the same box, and the trapdoor's open flap is that same
leaf. Bodies are keyed by content -- two rule files with identical rules are one
body under two names, and neither is an orphan.

Run with ``--check`` to fail when the data and the geometry disagree.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G

BLOCKS = ['super_block', 'super_glass', 'super_door', 'super_trapdoor']
CULL_DIR = os.path.join(G.RP, 'block_culling')
MODEL_DIR = os.path.join(G.RP, 'models', 'blocks')

# a cell is x,z in -8..8 and y in 0..16; a face is flush when its plane sits on
# that boundary, because only then can a neighbour's face land on the same plane
AXES = {
    'north': (2, -8.0, 'min'), 'south': (2, 8.0, 'max'),
    'west': (0, -8.0, 'min'), 'east': (0, 8.0, 'max'),
    'down': (1, 0.0, 'min'), 'up': (1, 16.0, 'max'),
}
EPS = 0.001


def own_geometries():
    """identifier -> {'bones': [(name, [cube, ...])]} for the pack's own models."""
    out = {}
    for fn in sorted(os.listdir(MODEL_DIR)):
        if not fn.endswith('.json'):
            continue
        doc = json.load(open(os.path.join(MODEL_DIR, fn), encoding='utf-8'))
        for g in doc.get('minecraft:geometry') or []:
            ident = (g.get('description') or {}).get('identifier')
            if not ident:
                continue
            bones = []
            for b in g.get('bones') or []:
                cubes = []
                for c in b.get('cubes') or []:
                    cubes.append({
                        'origin': c.get('origin') or [0, 0, 0],
                        'size': c.get('size') or [0, 0, 0],
                        'faces': sorted((c.get('uv') or {}).keys()),
                    })
                bones.append((b.get('name') or '', cubes))
            out[ident] = {'bones': bones}
    return out


def expected_parts(geo, key=None):
    """The (bone, cube, face) rules this geometry needs, as a sorted tuple.

    A part qualifies only if the face is drawn and flush on the cell boundary.
    The rule direction is the face itself: the boxes are axis-aligned, so the
    outward normal of a face is the cardinal it is named after.
    """
    parts = []
    for bname, cubes in geo['bones']:
        if key is not None and not key(bname):
            continue          # this bone is switched off for the block asking
        for ci, cube in enumerate(cubes):
            o, s = cube['origin'], cube['size']
            for face, (axis, plane, edge) in AXES.items():
                if face not in cube['faces']:
                    continue
                at = o[axis] if edge == 'min' else o[axis] + s[axis]
                if abs(at - plane) <= EPS:
                    parts.append((bname, ci, face))
    return tuple(sorted(parts))


def body_for(parts, identifier):
    return {
        'format_version': '1.21.80',
        'minecraft:block_culling_rules': {
            'description': {'identifier': identifier},
            'rules': [
                {
                    'condition': 'same_block_permutation',
                    'cull_against_full_and_opaque': True,
                    'direction': face,
                    'geometry_part': {'bone': bone, 'cube': cube, 'face': face},
                }
                for bone, cube, face in parts
            ],
        },
    }


def canonical(parts):
    """The exact rule list this body must contain, as comparable tuples."""
    return tuple(sorted(
        ('same_block_permutation', True, face, bone, int(cube), face)
        for bone, cube, face in parts))


def read_rules(path):
    """(identifier, parts, canonical form of the rules actually in the file)."""
    doc = json.load(open(path, encoding='utf-8'))
    body = doc.get('minecraft:block_culling_rules') or {}
    parts, actual = [], []
    for r in body.get('rules') or []:
        gp = r.get('geometry_part') or {}
        parts.append((str(gp.get('bone')), int(gp.get('cube', 0)), str(gp.get('face'))))
        actual.append((r.get('condition'), r.get('cull_against_full_and_opaque'),
                       r.get('direction'), str(gp.get('bone')), int(gp.get('cube', 0)),
                       str(gp.get('face'))))
    return (body.get('description', {}).get('identifier'), tuple(sorted(parts)),
            tuple(sorted(actual)))


def write_rule(identifier, parts):
    path = os.path.join(CULL_DIR, identifier.split('.', 1)[-1] + '.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(body_for(parts, identifier), f, indent=2)
        f.write('\n')


def geometry_key(holder):
    """Identifier of a geometry installed through either syntax."""
    if isinstance(holder, dict):
        return holder.get('identifier')
    if isinstance(holder, str):
        return holder
    return None


def rotation_of(comps):
    t = comps.get('minecraft:transformation') or {}
    return tuple(t.get('rotation') or [0, 0, 0])


def main(argv):
    check = '--check' in argv
    geoms = own_geometries()
    expect = {gid: expected_parts(geoms[gid]) for gid in geoms}

    def expect_for(gid, holder):
        """Parts that are both flush and actually drawn for this placement.

        `bone_visibility` switches a bone off entirely (the glass decoy hides its
        `shell` bone); a rule naming a hidden part would describe something the
        engine never draws, so it is not expected.
        """
        hidden = set()
        if isinstance(holder, dict):
            for bone, expr in (holder.get('bone_visibility') or {}).items():
                if expr is False or str(expr).strip().lower() in ('false', '0'):
                    hidden.add(bone)
        if not hidden:
            return expect[gid]
        return expected_parts(geoms[gid], key=lambda b: b not in hidden)

    # ---- load the four decoys and collect every geometry slot ------------
    blocks, slots = {}, []
    for name in BLOCKS:
        path = os.path.join(G.BP, 'blocks', name + '.json')
        doc = json.load(open(path, encoding='utf-8'))
        body = doc['minecraft:block']
        comps = body.get('components') or {}
        entries = []
        if comps.get('minecraft:geometry') is not None:
            entries.append(('base', comps, comps['minecraft:geometry']))
        for p in body.get('permutations') or []:
            pc = p.get('components') or {}
            if pc.get('minecraft:geometry') is not None:
                entries.append((p, pc, pc['minecraft:geometry']))
        blocks[name] = (path, doc, entries)
        for holder, pc, g in entries:
            if geometry_key(g) in geoms:
                slots.append((holder, pc, g))

    # ---- existing rule bodies, keyed by identifier and by content --------
    existing, by_parts = {}, {}
    for fn in sorted(os.listdir(CULL_DIR)):
        if not fn.endswith('.json'):
            continue
        ident, parts, actual = read_rules(os.path.join(CULL_DIR, fn))
        if not ident:
            continue
        existing[ident] = (parts, actual)
        by_parts.setdefault(parts, ident)

    # ---- decide one body name per geometry, keyed by its content --------
    desired, report, changed = {}, [], 0
    for holder, pc, g in slots:
        gid = geometry_key(g)
        parts = expect_for(gid, g)
        ident = by_parts.get(parts)
        if ident is None:
            ident = 'gg:culling.' + gid.rsplit('.', 1)[-1].replace('gg_', '')
            by_parts[parts] = ident
            report.append((ident, 'new body from geometry', '%d face(s)' % len(parts)))
        desired[(gid, parts)] = ident
        if existing.get(ident, (None, None))[1] != canonical(parts):
            changed += 1
            if not check:
                write_rule(ident, parts)
            report.append((ident, 'body rebuilt from geometry',
                           '%d face(s)' % len(parts)))

    # ---- point every slot at its body, or at nothing when rotated -------
    attached, unculled = 0, 0
    for holder, pc, g in slots:
        gid = geometry_key(g)
        rotated = rotation_of(pc) != (0, 0, 0)
        want = None if rotated else desired[(gid, expect_for(gid, g))]
        if holder == 'base':
            store = blocks_slot = blocks  # noqa: F841  (kept for readability)
        if want is None:
            if isinstance(g, dict) and 'culling' in g:
                g.pop('culling', None)
                report.append((gid, 'culling removed: rotated placement', ''))
            unculled += 1
            continue
        if isinstance(g, dict) and g.get('culling') == want:
            continue
        if isinstance(g, dict):
            g['culling'] = want
        else:
            new = {'identifier': gid, 'culling': want}
            if holder == 'base':
                pc['minecraft:geometry'] = new
            else:
                pc['minecraft:geometry'] = new
        attached += 1

    if not check:
        for name in BLOCKS:
            path, doc, _ = blocks[name]
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(doc, f, indent=2, ensure_ascii=False)
                f.write('\n')

    # ---- rule files nothing references are dead weight ------------------
    fresh = {}
    for fn in sorted(os.listdir(CULL_DIR)):
        if fn.endswith('.json'):
            ident, parts, _ = read_rules(os.path.join(CULL_DIR, fn))
            fresh[ident] = parts
    # A body is live when some geometry was *derived to* it, even if every slot
    # for that geometry is currently rotated (and therefore unculled): the file is
    # the geometry's rule, and dropping it would make the next edit re-derive it.
    live_parts = set(desired)          # (geometry, visible parts) pairs
    live_bodies = {parts for _gid, parts in live_parts}
    for ident, parts in sorted(fresh.items()):
        if parts in live_bodies:
            continue          # some decoy geometry needs exactly these parts
        report.append((ident, 'orphan: no geometry references this rule', ''))

    print('culling derived: %d body/bodies written, %d geometry key(s) set, '
          '%d rotated slot(s) left unculled' % (changed, attached, unculled))
    for row in report:
        print('  %-32s %-36s %s' % row)
    if check:
        print('(check only, nothing written)')
        return 1 if (changed or attached) else 0
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
