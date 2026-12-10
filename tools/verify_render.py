"""Numeric verification of every disguise, by rasterising what the client draws.

This is the "run the game and look at it" step, made executable. For every
(skin, axis) the pack can resolve it renders the six orthographic views and
compares them, pixel by pixel, against the vanilla block that skin disguises.

Output per block: how many of the 1,536 visible pixels (6 views x 16x16) differ
from vanilla, split by cause so a number is actionable rather than alarming:

    art     the pack draws different pixels -- a deliberate alias, a lit variant,
            or a genuine mismatch
    cover   the pack draws nothing where vanilla draws something (a hole), or
            the reverse
    flip    the face is projected rotated/mirrored against vanilla (uv_rotation
            or a signed uv_size), which reads as "the texture is on sideways"

The `down` face carries an open question that this tool refuses to hide: half the
pack's geometries declare `uv_size: [16,-16]` on `down` and half declare
`[-16,-16]`, so whether the engine mirrors that face by default cannot be settled
from the pack alone. `--down-policy` selects the hypothesis; the totals under each
are printed side by side so the choice is evidence, not taste.
"""
import argparse
import collections
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G
import oracle
import permresolve as PR
import raster

from PIL import Image

FACES = oracle.FACES
TEXEL_CACHE = {}

# Does the client spin a vanilla block's `up` face by 180 degrees? The pack cannot
# answer that on its own -- it pre-rotates some top textures into `gg_rot_top_*`
# twins and leaves others alone, so the two hypotheses disagree block by block.
# This switch exists so the question can be settled by counting exact matches
# over every block instead of by argument; see the report for both totals.
REF_SPIN = False


def _origin_cache():
    """Memoise _texel: the render is pure, so the same (key,u,v) is hit constantly."""
    if getattr(raster._texel, '_cached', False):
        return
    orig = raster._texel

    def cached(key, u, v):
        k = (key, round(u, 3), round(v, 3))
        if k in TEXEL_CACHE:
            return TEXEL_CACHE[k]
        v_ = orig(key, u, v)
        TEXEL_CACHE[k] = v_
        return v_
    cached._cached = True
    raster._texel = cached


def skin_map():
    """block id -> skin, read the way the script reads it (last key wins)."""
    src = open(os.path.join(G.BP, 'scripts', 'skin_table.js'), encoding='utf-8').read()
    m = re.search(r'export const SKIN_BY_TYPE = \{(.*?)\n\};', src, re.S)
    out, dupes = {}, collections.Counter()
    for k, v in re.findall(r'"([^"]+)"\s*:\s*(\d+)', m.group(1)):
        if k in out:
            dupes[k] += 1
        out[k] = int(v)
    return out, dupes


def _db():
    global _DB
    try:
        return _DB
    except NameError:
        _DB = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                         'data', 'blockdb.json'), encoding='utf-8'))
        return _DB


def vanilla_faces(identifier):
    van = (_db().get(identifier) or {}).get('vanilla') or {}
    return van.get('faces') or (_db().get(identifier) or {}).get('faces')


def carried_faces(identifier):
    """The `carried_textures` map, expanded onto real face names (may be empty)."""
    """The art vanilla actually shows when you hold or render the block.

    `blocks.json` carries two texture maps for some blocks: `textures` is the
    default state, `carried_textures` is what the block looks like when it is
    drawn as an item or moved. A piston is the clear case -- `textures.up` is the
    extended head (`piston_top`), `carried_textures.up` is the retracted head
    (`piston_top_normal`). Judging a disguise against the wrong map invents a
    defect on a correct block, so both maps are available and the audit prefers
    `carried_textures` where vanilla declares it.
    """
    van = (_db().get(identifier) or {}).get('vanilla') or {}
    carried = van.get('carried_textures') or {}
    faces = vanilla_faces(identifier) or {}
    if isinstance(carried, str):
        # a single carried texture applies to every face vanilla declares
        carried = {f: carried for f in faces if not f.startswith('_')}
    out = dict(faces)
    for face, tex in carried.items():
        key = 'north' if face == 'side' else face
        if key in out:
            out[key] = tex
        elif face == 'side':
            for f in ('north', 'south', 'east', 'west'):
                out[f] = tex
    return out


def super_skin_ok(skin):
    """Mirror of skin_table.js `superSkinOk`, which is the engine's own guard.

    A skin the script refuses can never be set on the super block, so judging its
    raster measures a state that does not exist. Glass -- plain, tinted and all
    sixteen coloured kinds -- is refused here on purpose: those disguises belong
    to the door and the trapdoor, which are the two thin forms.
    Reserved slots are refused as ghost-only. Reproducing this predicate is the
    difference between auditing the pack and auditing an impossible world.
    """
    src = open(os.path.join(G.BP, 'scripts', 'skin_table.js'), encoding='utf-8').read()
    reserved = set(int(x) for x in re.findall(r'RESERVED_SKINS\s*=\s*\[([^\]]*)\]',
                                              src)[0].replace(' ', '').split(',') if x)
    stained = set()
    m = re.search(r'export const SKIN_BY_TYPE = \{(.*?)\n\};', src, re.S)
    for k, v in re.findall(r'"([^"]+)"\s*:\s*(\d+)', m.group(1)):
        if 'glass' in k:
            stained.add(int(v))
    return skin not in reserved and skin not in stained


def ident_of(key):
    """Skin-table key -> the vanilla block it disguises."""
    if key.startswith('gg:variant/'):
        return 'minecraft:' + key.split('/', 1)[1]
    return key


def art_identical(a, b):
    """True when two atlas keys are the same picture under any rotation."""
    import masklib as M
    ia, ib = M.image(a), M.image(b)
    if ia is None or ib is None:
        return False
    if ia.size != ib.size:
        return False
    for t in (None, Image.ROTATE_90, Image.ROTATE_180, Image.ROTATE_270):
        if (ia.transpose(t) if t is not None else ia).tobytes() == ib.tobytes():
            return True
    return False


def materials_of(mi):
    return {k: (v.get('texture') if isinstance(v, dict) else v) for k, v in (mi or {}).items()}


def diff_kind(got, ref):
    """Classify the disagreement between two rasters, per face."""
    out = {}
    for f in FACES:
        ga, ra = got[f], ref[f]
        diff = cover = 0
        for y in range(raster.SIZE):
            for x in range(raster.SIZE):
                a, b = ga[y][x], ra[y][x]
                if (a is None) != (b is None):
                    cover += 1
                elif a is not None and a[1] != b[1]:
                    diff += 1
        # A face counts as "flipped" only when the raster is wrong as drawn but
        # exact under some rotation: that is a real orientation defect. A wrong
        # raster that is wrong under every rotation is an art difference.
        flip = 0
        if diff:
            for transform in (raster.mirror180, raster.mirrorv, raster.mirrorh):
                t = transform(ga)
                if all((t[y][x][1] if t[y][x] else None) == (ra[y][x][1] if ra[y][x] else None)
                       for y in range(raster.SIZE) for x in range(raster.SIZE)):
                    flip = diff
                    break
        out[f] = {'diff': diff, 'cover': cover, 'flip': flip}
    return out


def run(down_policy='identity', limit=None, verbose=False):
    _origin_cache()
    raster.DOWN_POLICY = down_policy
    skin_of, dupes = skin_map()
    rev = collections.defaultdict(list)
    for ident, s in skin_of.items():
        rev[s].append(ident)

    blk = G.block('super_block')
    table, conflicts = PR.super_block_table()
    keys = sorted(table)
    if limit:
        keys = keys[:limit]

    per_block = {}
    skipped = []
    t0 = time.time()
    for n, (skin, axis) in enumerate(keys):
        idents = [ident_of(i) for i in rev.get(skin, [])]
        if not idents:
            continue
        if not super_skin_ok(skin):
            skipped.append((skin, axis, idents[0]))
            continue
        ident = idents[0]
        faces = vanilla_faces(ident)
        if not faces:
            continue
        mi, geom_id, _snd = table[(skin, axis)]
        got = raster.render_all(geom_id, materials_of(mi))
        # The atlas keys of the block's own art, for the substitution test. Both
        # reference maps are vanilla-declared, so any of their keys is fair game.
        art_keys = set(faces.values()) | set((carried_faces(ident) or {}).values())

        refs = {'primary': raster.render_all(oracle.BUILTIN_CUBE, raster.flat_materials(faces))}
        carried = carried_faces(ident)
        if carried and carried != faces:
            refs['carried'] = raster.render_all(oracle.BUILTIN_CUBE, raster.flat_materials(carried))
        best_ref, best_kind, best_px = None, None, None
        for kind, ref in refs.items():
            if REF_SPIN:
                ref = dict(ref, up=raster.mirror180(ref['up']))
            d = diff_kind(got, ref)
            px = sum(v['diff'] + v['cover'] for v in d.values())
            if best_px is None or px < best_px:
                best_ref, best_kind, best_px = ref, kind, px
        ref, d = best_ref, diff_kind(got, best_ref)
        agg = {'ident': ident, 'skin': skin, 'axis': axis, 'geom': geom_id,
               'reference': best_kind,
               'diff': sum(v['diff'] for v in d.values()),
               'cover': sum(v['cover'] for v in d.values()),
               'flip': sum(v['flip'] for v in d.values()),
               'art_ok': all(art_identical(k, t) for f in FACES
                             for k in raster.keys(got[f]) for t in art_keys),
               'faces': d}
        agg['reachable'] = True
        per_block[(skin, axis)] = agg
        if verbose and n % 200 == 0:
            print('  %5d/%d  %.1fs' % (n, len(keys), time.time() - t0), flush=True)
    return per_block, conflicts, dupes, skipped


def summarise(per_block):
    """Aggregate counts that answer "how many blocks are actually right"."""
    best = {}
    for (skin, axis), rec in per_block.items():
        cur = best.get(rec['ident'])
        score = rec['diff'] + rec['cover']
        if cur is None or score < cur[0]:
            best[rec['ident']] = (score, rec)
    exact = [k for k, v in best.items() if v[0] == 0]
    clean_geom = [k for k, v in best.items() if v[1]['geom'].endswith('full_block')
                  or v[1]['geom'] == oracle.BUILTIN_CUBE]
    return {
        'blocks_evaluated': len(best),
        'exact_match': len(exact),
        'exact_blocks': sorted(exact),
        'pixels_total': sum(v[1]['diff'] + v[1]['cover'] for v in best.values()),
        'diff_total': sum(v[1]['diff'] for v in best.values()),
        'cover_total': sum(v[1]['cover'] for v in best.values()),
        'flip_total': sum(v[1]['flip'] for v in best.values()),
        'alias_clean': sum(1 for v in best.values()
                           if v[1]['diff'] + v[1]['cover'] == 0 or v[1]['art_ok']),
        'worst': sorted(((v[0], k) for k, v in best.items()), reverse=True)[:25],
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--down-policy', default='identity',
                    choices=['identity', 'mirror'])
    ap.add_argument('--limit', type=int, default=None)
    ap.add_argument('--json', default=None)
    ap.add_argument('--compare-policies', action='store_true')
    ap.add_argument('--verbose', action='store_true')
    args = ap.parse_args(argv)

    if args.compare_policies:
        for pol in ('identity', 'mirror'):
            pb, conf, dupes, skipped = run(pol, args.limit, args.verbose)
            s = summarise(pb)
            print('policy %-9s blocks %d  exact %d  diff %d  cover %d  flip %d'
                  % (pol, s['blocks_evaluated'], s['exact_match'],
                     s['diff_total'], s['cover_total'], s['flip_total']))
        return 0

    pb, conf, dupes, skipped = run(args.down_policy, args.limit, args.verbose)
    s = summarise(pb)
    print('blocks evaluated : %d' % s['blocks_evaluated'])
    print('exact match      : %d' % s['exact_match'])
    print('pixels differ    : %d  (art %d, holes %d)' % (s['pixels_total'], s['diff_total'], s['cover_total']))
    print('orientation px   : %d  (wrong as drawn, exact when rotated)' % s['flip_total'])
    print('art-identical    : %d  (pixels are the vanilla picture, so any diff is placement)' % s['alias_clean'])
    print('unreachable slots  : %d permutations refused by superSkinOk' % len(skipped))
    print('permutation conflicts: %d' % len(conf))
    print('duplicate skin keys : %d %s' % (len(dupes), list(dupes.items())[:5]))
    print('\nworst 15:')
    for score, ident in s['worst'][:15]:
        rec = next(r for (sk, ax), r in pb.items() if r['ident'] == ident)
        print('  %-42s %4d px  geom=%s' % (ident, score, rec['geom'].split('.')[-1]))
    if args.json:
        json.dump({'summary': {k: v for k, v in s.items() if k != 'exact_blocks'},
                   'unreachable': [{'skin': a, 'axis': b, 'block': c} for a, b, c in skipped],
                   'exact_blocks': s['exact_blocks'],
                   'per_block': {'%d/%d' % k: v for k, v in pb.items()}},
                  open(args.json, 'w'), indent=1)
        print('\nwrote', args.json)
    return 0


if __name__ == '__main__':
    sys.exit(main())
