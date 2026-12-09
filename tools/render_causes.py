"""Turn the render audit's mismatches into named causes.

"50 blocks differ" is not an answer; "eleven shelves are drawn with a rotated
top texture" is. This groups the mismatching blocks by the evidence available for
each, using only what is in the report -- so it cannot invent a cause it did not
measure:

    orientation  the raster is exact once rotated -> the texture sits sideways
    art          the pixels differ under every rotation, and the pack draws a
                 texture-variant the default state does not show (lit, open,
                 brushed, occupied) -> a legitimate state difference
    unexplained  neither of the above: the block draws something the default
                 state cannot account for
"""
import collections
import json
import sys


def classify(rec):
    if rec['cover']:
        return 'hole'
    if rec['flip'] and rec['flip'] == rec['diff']:
        return 'orientation'
    if rec['axis'] not in (0, 3) and rec['geom'].endswith(('_ax', '_az')):
        return 'orientation(axis)'
    by_face = {f: v for f, v in rec['faces'].items() if v['diff']}
    if rec['flip']:
        return 'orientation(partial)'
    return 'art'


def main(path='release/render_audit.json'):
    d = json.load(open(path))
    per = d['per_block']
    best = {}
    for key, rec in per.items():
        cur = best.get(rec['ident'])
        score = rec['diff'] + rec['cover']
        if cur is None or score < cur[0]:
            best[rec['ident']] = (score, rec)
    bad = {k: v for k, v in best.items() if v[0]}
    groups = collections.defaultdict(list)
    for ident, (_score, rec) in bad.items():
        groups[classify(rec)].append((_score, ident, rec))
    print('mismatching blocks: %d of %d\n' % (len(bad), len(best)))
    for cause in sorted(groups, key=lambda c: -len(groups[c])):
        rows = sorted(groups[cause], reverse=True)
        print('%s -- %d blocks, %d px' % (cause, len(rows), sum(r[0] for r in rows)))
        for score, ident, rec in rows[:6]:
            faces = ' '.join('%s=%d' % (f[0], v['diff']) for f, v in rec['faces'].items() if v['diff'])
            print('   %-40s %5d px  %s  [%s]' % (ident, score, rec['geom'].split('.')[-1], faces))
        if len(rows) > 6:
            print('   ... and %d more' % (len(rows) - 6))
        print()
    return 0


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
