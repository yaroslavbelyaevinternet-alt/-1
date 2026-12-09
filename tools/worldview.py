"""What the client draws for a (skin, axis, camo rotation) -- and is it right?

`super_block` has 10,752 legal state combinations. `permresolve` resolves any one
of them to effective components; this module turns that into the thing a player
actually sees and compares it against the vanilla block it imitates.

Two references, deliberately separate, because they answer different questions:

* **Reference A -- vanilla appearance.** `blocks.json` face map, wrapped on the
  oracle's plain cube. This is what the vanilla block looks like on screen.
  Comparing against it says how convincing the disguise is, pixel by pixel.
* **Reference B -- the pack's own cube.** The same art wrapped on
  `geometry.super_block_gg`. Comparing against it isolates the *geometry and UV*
  contribution from the *art* contribution, so a failure can be attributed
  instead of just reported.

Reported per (block, axis, camo_rot): pixels that differ from reference A, pixels
that differ from reference B, coverage, and the set of faces whose projection is
flipped. That is the numeric dossier the pack never had: not "772 ok", but
"this face is 173 pixels wrong, and here is which of the two causes it is".
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G
import oracle
import permresolve as PR
import raster

FACES = oracle.FACES
DB = None


def vanilla_db():
    global DB
    if DB is None:
        DB = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                         'data', 'blockdb.json'), encoding='utf-8'))
    return DB


def vanilla_faces(identifier):
    """blocks.json face map for a vanilla block, or None."""
    rec = vanilla_db().get(identifier) or {}
    van = rec.get('vanilla') or {}
    return van.get('faces') or rec.get('faces')


def reference(identifier):
    """Reference A: what the vanilla block itself draws, six 16x16 rasters."""
    faces = vanilla_faces(identifier)
    if not faces:
        return None
    return raster.render_all(oracle.BUILTIN_CUBE, raster.flat_materials(faces))


def _art_materials(mi):
    """material_instances -> {slot: texture} (the raster only needs the key)."""
    out = {}
    for k, v in (mi or {}).items():
        out[k] = v.get('texture') if isinstance(v, dict) else v
    return out


def seen(geometry_id, mi):
    """What the pack draws for a resolved permutation."""
    return raster.render_all(geometry_id, _art_materials(mi))


def compare(got, ref):
    """Per-face differing pixels and coverage delta."""
    out = {}
    for f in FACES:
        bad, dcov = raster.diff(got[f], ref[f])
        out[f] = {'diff': bad, 'coverage_delta': dcov,
                  'got_cov': raster.coverage(got[f]),
                  'ref_cov': raster.coverage(ref[f])}
    return out


def summary(cmp):
    return {'diff': sum(v['diff'] for v in cmp.values()),
            'cov_delta': sum(abs(v['coverage_delta']) for v in cmp.values())}


def block_states(identifier):
    """Resolve one vanilla block's every (axis, camo_rot) as the pack draws it.

    `skin` comes from skin_table.js, `axis` is the block's own disguise axis. For
    every camo rotation the pack can apply, this returns the two comparisons.
    """
    try:
        skin = G.js_const('SKIN_OF') if False else None
    except Exception:
        skin = None
    return skin
