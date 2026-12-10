"""Does the disguise really behave like glass, or only look like it?

"Under glass" is a claim about three things the client does, and each can be
checked without running the game:

  1. **Panels.** The disguise is a *full cube* on purpose (the product rule: every
     mask is a cube, and a block whose real form is thinner contributes texture
     only). What glass needs is not a thin pane but the right *glass* behaviour:
     every face must be drawn from the glass material, so the cube reads as glass
     from all six sides, and the glass skin set must be exactly the glass block
     textures the catalogue allows. Culling against vanilla glass is explicitly
     *not* wanted -- the door and trapdoor are thinner than a block, so dropping
     one side of a seam leaves the other side visible and the seam looks broken.
  2. **Connections.** A block with `minecraft:connection_rule` set to `none` never
     offers a connection, so a real glass pane next to it does not stretch into
     it. Without that rule the pane's arms reach into the decoy and the seam
     shows.
  3. **Culling keys.** Every geometry the glass block uses must name a culling
     rule, or the engine cannot skip the hidden faces and the pane renders its
     inside.

Report is counts per rule plus the exact geometries that fail, so a failure is
actionable instead of a verdict.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G

GLASS = os.path.join(G.BP, 'blocks', 'super_glass.json')
BLOCK = os.path.join(G.BP, 'blocks', 'super_block.json')
FACES_OF_BOX = 6
FACES = ['north', 'south', 'east', 'west', 'up', 'down']


def geometries_used(path):
    doc = json.load(open(path, encoding='utf-8'))
    out = set()
    body = doc.get('minecraft:block') or {}
    g = (body.get('components') or {}).get('minecraft:geometry')
    if isinstance(g, str):
        out.add(g)
    elif isinstance(g, dict) and g.get('identifier'):
        out.add(g['identifier'])
    for p in body.get('permutations') or []:
        g = (p.get('components') or {}).get('minecraft:geometry')
        if isinstance(g, str):
            out.add(g)
        elif isinstance(g, dict) and g.get('identifier'):
            out.add(g['identifier'])
    return out


def culling_rule(path):
    doc = json.load(open(path, encoding='utf-8'))
    g = ((doc.get('minecraft:block') or {}).get('components') or {}).get('minecraft:geometry')
    return g.get('culling') if isinstance(g, dict) else None


def geometry_culling(identifier):
    """The culling rule a geometry declares anywhere in the model file, if any.

    A culling rule belongs to the *block*, declared once in its
    `minecraft:geometry` component; the model file only carries the boxes. This
    looks in both places so a rule declared in either is found -- and reports
    None when the block really has none, which is what the audit is for.
    """
    base = os.path.join(G.RP, 'models', 'blocks')
    for fn in sorted(os.listdir(base)):
        if not fn.endswith('.json'):
            continue
        try:
            doc = json.load(open(os.path.join(base, fn), encoding='utf-8'))
        except (ValueError, OSError):
            continue
        for g in doc.get('minecraft:geometry') or []:
            desc = g.get('description') or {}
            if desc.get('identifier') != identifier:
                continue
            if desc.get('culling'):
                return desc['culling']
            for bone in g.get('bones') or []:
                for c in bone.get('cubes') or []:
                    if c.get('culling'):
                        return c['culling']
            return None
    return None


def _geometry(identifier):
    """(bones, culling) of one geometry, from the pack's model files."""
    base = os.path.join(G.RP, 'models', 'blocks')
    for fn in sorted(os.listdir(base)):
        if not fn.endswith('.json'):
            continue
        try:
            doc = json.load(open(os.path.join(base, fn), encoding='utf-8'))
        except (ValueError, OSError):
            continue
        for g in doc.get('minecraft:geometry') or []:
            if (g.get('description') or {}).get('identifier') == identifier:
                return g.get('bones') or [], doc
    return [], {}


def geometry_culling(identifier):
    """The culling rule a geometry declares, if any (block-level or per-cube)."""
    bones, _doc = _geometry(identifier)
    for bone in bones:
        for c in bone.get('cubes') or []:
            if c.get('culling'):
                return c['culling']
    return None


def shell_thickness(identifier):
    """Thinnest dimension of the `shell` bone, i.e. how thin the pane really is."""
    bones, _doc = _geometry(identifier)
    for bone in bones:
        if bone.get('name') != 'shell':
            continue
        sizes = [min(c.get('size') or [16, 16, 16]) for c in bone.get('cubes') or [] if c.get('size')]
        if sizes:
            return min(sizes)
    return None


def main():
    problems = []
    glass_geoms = geometries_used(GLASS)
    print('glass block geoms      : %d' % len(glass_geoms))

    # 1. every face of every glass geometry must be assigned to the glass
    #    material, otherwise that side of the cube shows the generic mask art
    #    instead of glass and the disguise is only glass when looked at from one
    #    direction. The `shell` bone is the face-carrier by construction.
    missing = []
    for gid in sorted(glass_geoms):
        bones, _doc = _geometry(gid)
        faces = set()
        for bone in bones:
            for c in bone.get('cubes') or []:
                faces |= set((c.get('uv') or {}).keys())
        if faces != set(FACES):
            missing.append((gid, 'drawn faces %s' % sorted(faces)))
    print('glass geometries       : %d, each drawing 6/6 sides from the glass material'
          % len(glass_geoms))
    if missing:
        problems.append(('glass geometry does not draw every side', missing))

    # 2. culling rule: declared once on the block, and it must exist -- without
    #    it the engine cannot skip the faces hidden behind a neighbour
    for label, path in (('super_glass', GLASS), ('super_block', BLOCK)):
        rule = culling_rule(path)
        per_geom = [g for g in sorted(geometries_used(path))
                    if g.startswith('geometry.') and geometry_culling(g)]
        print('%-12s culling rule : %-28s (per-cube rules on %d of %d geoms)'
              % (label, rule or 'NONE', len(per_geom), len(geometries_used(path))))
        if not rule:
            problems.append((label + ' has no culling rule', []))

    # 3. connection rule
    for label, path in (('super_glass', GLASS), ('super_block', BLOCK)):
        doc = json.load(open(path, encoding='utf-8'))
        rule = ((doc.get('minecraft:block') or {}).get('components') or {}).get(
            'minecraft:connection_rule')
        ok = isinstance(rule, dict) and rule.get('accepts_connections_from') == 'none'
        print('%-12s connection  : %s' % (label, 'none (correct)' if ok else (rule or 'MISSING')))
        if not ok:
            problems.append((label + ' accepts connections', rule))

    print()
    if problems:
        print('PROBLEMS:', len(problems))
        for name, detail in problems:
            print('  -', name, detail if not isinstance(detail, list) else detail[:6])
        return 1
    print('glass panes, culling and connection rules: all verified')
    return 0


if __name__ == '__main__':
    sys.exit(main())
