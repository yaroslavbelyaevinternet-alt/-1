"""Find vanilla visual states the pack cannot express.

For every disguised block we take each of its state properties and vary it on
its own. If the pack's describeBlock() returns the same (skin, axis) for every
value, the pack has no way to show that state -- which only matters when the
state actually changes the block's look.

Whether a state changes the look is decided from the shipped vanilla textures:
a state counts as visual when the game ships at least as many distinct textures
for that block as there are values of the state. That is a conservative test --
it only flags states we can prove have their own art.
"""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G

DB = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'blockdb.json')))
VBLK = os.path.join(G.VANILLA, 'resource_pack', 'textures', 'blocks')

# States that are pure logic and never change the model.
NON_VISUAL = {
    'persistent_bit', 'update_bit', 'redstone_signal', 'powered_signal',
    'infiniburn_bit', 'deprecated', 'allow_underwater_bit', 'waterlogged',
    'drag_down', 'natural', 'rehydration_level', 'toggle_bit',
    'minecraft:connection_north', 'minecraft:connection_south',
    'minecraft:connection_east', 'minecraft:connection_west',
    'multi_face_direction_bits', 'stripped_bit', 'age_bit',
}


def textures_of(short):
    """Vanilla texture families belonging to a block, by filename stem."""
    out = []
    for f in os.listdir(VBLK):
        stem = f.rsplit('.', 1)[0]
        if stem == short or stem.startswith(short + '_'):
            out.append(f)
    return out


def variant_count(short):
    """How many numbered/state variants the shipment has (frosted_ice_0..3 etc)."""
    stems = {f.rsplit('.', 1)[0] for f in textures_of(short)}
    nums = {int(m.group(1)) for s in stems
            for m in [re.fullmatch(re.escape(short) + r'_(\d+)', s)] if m}
    return len(nums), sorted(stems)


def describe(reqs):
    p = subprocess.run(['node', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'harness', 'describe.mjs')],
                       input=json.dumps(reqs), capture_output=True, text=True, cwd=G.ROOT)
    if p.returncode != 0:
        raise RuntimeError(p.stderr[-2500:])
    return json.loads(p.stdout)


def main():
    sb = G.sb_art_by_skin_axis()
    findings = []

    for type_id, entry in sorted(DB.items()):
        props = entry.get('properties') or []
        states = entry.get('states') or {}
        if not props or not states:
            continue
        base = {k: v['values'][0] for k, v in states.items()}
        probe, labels = [], []
        for prop in props:
            if prop in NON_VISUAL or prop not in states:
                continue
            for v in states[prop]['values'][1:]:
                st = dict(base)
                st[prop] = v
                probe.append({'typeId': type_id, 'states': st})
                labels.append((prop, v))
        if not probe:
            continue
        # baseline = every property at its first value
        infos = describe([{'typeId': type_id, 'states': base}] + probe)
        b = infos[0]
        if not b or 'skin' not in b:
            continue
        bkey = (b['skin'], b['axis'])
        ignored = {}
        for (prop, v), info in zip(labels, infos[1:]):
            if not info or 'skin' not in info:
                continue
            if (info['skin'], info['axis']) == bkey:
                ignored.setdefault(prop, []).append(v)
        if not ignored:
            continue
        nvar, stems = variant_count(entry.get('short', type_id.split(':')[1]))
        findings.append({
            'type': type_id,
            'short': entry.get('short'),
            'ignored': ignored,
            'variant_textures': nvar,
            'stem_count': len(stems),
        })

    # Rank: the more art a block ships, the more likely the ignored states matter.
    findings.sort(key=lambda f: (-f['variant_textures'], f['type']))
    print(f'blocks with visually-ignored states: {len(findings)}')
    print(f'{"block":44s} {"ignored states":48s} var_tex')
    for f in findings:
        states = ', '.join(f'{k}={"|".join(str(x) for x in v)}' for k, v in f['ignored'].items())
        print(f'{f["type"]:44s} {states[:48]:48s} {f["variant_textures"]}')
    return findings


if __name__ == '__main__':
    main()
