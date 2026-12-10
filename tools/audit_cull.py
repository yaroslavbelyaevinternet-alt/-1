"""Does the pack ask for exactly the faces it may drop, and no others?

Culling is not a global switch; it is a per-face decision, and getting it wrong is
visible from one side only -- which is why it keeps being shipped broken. This
audit re-derives what each decoy is allowed to cull straight from its geometry and
compares that with the rule files the geometry points at. Nothing here trusts the
data: the expected answer is computed, then the data is checked against it.

The rules being audited, stated as the product owner stated them:

**Against a vanilla neighbour -- cull nothing.** A door and a trapdoor are thinner
than a block. If a thin decoy culled the face that touches vanilla glass, the
decoy's own panel would lose a face while the neighbour kept its own -- and the
seam shows a hole. Glass is not full and opaque, so `cull_against_full_and_opaque`
never fires against it; `connection_rule: none` keeps real panes from reaching in;
and no rule may name a face that is not on the cell boundary.

**Between two decoys -- cull the shared face, but only when it is really shared.**
The face has to lie exactly on the cell boundary (a door's inner face at `-5` does
not), it has to be drawn, and the neighbour has to be the same permutation
(`same_block` would also fire against a decoy turned 90 degrees, where the two thin
panels share only an edge).

So each geometry yields a set of (bone, cube, face) parts, and each rule file must
contain exactly those parts, with `same_block_permutation`, with
`cull_against_full_and_opaque: true`, and with `direction` equal to the face.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G
import fix_culling as F

FACES = ['north', 'south', 'east', 'west', 'up', 'down']

DECOYS = {
    'super_block': {'thin': False, 'glass_camo': False},
    'super_glass': {'thin': False, 'glass_camo': True},
    'super_door': {'thin': True, 'glass_camo': True},
    'super_trapdoor': {'thin': True, 'glass_camo': True},
}


def load_rules():
    out = {}
    for fn in sorted(os.listdir(F.CULL_DIR)):
        if not fn.endswith('.json'):
            continue
        doc = json.load(open(os.path.join(F.CULL_DIR, fn), encoding='utf-8'))
        body = doc.get('minecraft:block_culling_rules') or {}
        ident = (body.get('description') or {}).get('identifier')
        out[ident] = (fn, body.get('rules') or [])
    return out


def slots(body):
    """Every place this block installs a geometry: base components + perms."""
    comps = body.get('components') or {}
    if comps.get('minecraft:geometry') is not None:
        yield 'base', comps, comps['minecraft:geometry']
    for i, p in enumerate(body.get('permutations') or []):
        pc = p.get('components') or {}
        if pc.get('minecraft:geometry') is not None:
            yield i, pc, pc['minecraft:geometry']


def main():
    geoms = F.own_geometries()
    expect = {gid: F.expected_parts(geoms[gid]) for gid in geoms}
    rules = load_rules()
    problems = []

    for decoy, props in DECOYS.items():
        path = os.path.join(G.BP, 'blocks', decoy + '.json')
        if not os.path.exists(path):
            continue
        body = json.load(open(path, encoding='utf-8'))['minecraft:block']
        conn = (body.get('components') or {}).get('minecraft:connection_rule') or {}
        if conn.get('accepts_connections_from') != 'none':
            problems.append((decoy, 'connection_rule is not none: a real pane can reach in'))

        seen, rotated, unculled = set(), 0, 0
        for holder, pc, g in slots(body):
            gid = F.geometry_key(g)
            if gid not in geoms:
                continue                      # engine geometry, nothing to audit
            rot = F.rotation_of(pc)
            culling = g.get('culling') if isinstance(g, dict) else None
            if rot != (0, 0, 0):
                rotated += 1
                if culling:
                    problems.append((gid, 'rotated placement still names a rule: %s' % culling))
                continue
            seen.add(gid)
            if not culling:
                if expect[gid]:
                    unculled += 1
                    problems.append((gid, 'flush faces but no culling rule'))
                continue
            if culling not in rules:
                problems.append((gid, 'rule not defined: %s' % culling))
                continue
            fn, rule_list = rules[culling]
            got = set()
            for r in rule_list:
                gp = r.get('geometry_part') or {}
                got.add((str(gp.get('bone')), int(gp.get('cube', 0)), str(gp.get('face'))))
                if r.get('condition') != 'same_block_permutation':
                    problems.append((fn, 'condition %r: a differently-oriented decoy would '
                                         'lose a visible face' % r.get('condition')))
                if r.get('cull_against_full_and_opaque') is not True:
                    problems.append((fn, 'cull_against_full_and_opaque off on a boundary face'))
                if r.get('direction') != gp.get('face'):
                    problems.append((fn, 'direction %r does not match face %r'
                                     % (r.get('direction'), gp.get('face'))))
            want = set(expect[gid])
            for part in sorted(want - got):
                problems.append((fn, '%s/%s/%s is flush but not culled' % part))
            for part in sorted(got - want):
                problems.append((fn, '%s/%s/%s is culled but not flush or not drawn' % part))

        # faces the geometry actually draws, so a mask cannot go silently hollow
        faces, thin = set(), set()
        for gid in seen:
            for bone, cubes in geoms[gid]['bones']:
                for cube in cubes:
                    faces |= set(cube['faces'])
                    if cube['size']:
                        thin.add(round(min(cube['size']), 3))
        drawn = len(faces)
        print('%-14s thin=%-3s glass-camo=%-3s geometries=%-3d rotated=%-3d '
              'unculled=%-3d faces=%d/6 thinnest=%s'
              % (decoy, 'yes' if props['thin'] else 'no',
                 'yes' if props['glass_camo'] else 'no',
                 len(seen), rotated, unculled, drawn, sorted(thin) or '-'))
        if drawn != 6:
            problems.append((decoy, 'geometry omits %s: a mask must draw all six'
                             % sorted(set(FACES) - faces)))

    # ---- the rules that are referenced, and the ones that are not ---------
    live = set()
    for decoy in DECOYS:
        path = os.path.join(G.BP, 'blocks', decoy + '.json')
        if not os.path.exists(path):
            continue
        body = json.load(open(path, encoding='utf-8'))['minecraft:block']
        for _, _, g in slots(body):
            if isinstance(g, dict) and g.get('culling'):
                live.add(g['culling'])
    print()
    for ident in sorted(rules):
        state = 'in use' if ident in live else 'unused'
        print('  %-34s %-7s %d rule(s)' % (ident, state, len(rules[ident][1])))

    print()
    if problems:
        print('FINDINGS (%d):' % len(problems))
        for name, why in problems:
            print('  -', name, '->', why)
        return 1
    print('every rule culls exactly the faces that are flush, and nothing else')
    return 0


if __name__ == '__main__':
    sys.exit(main())
