"""Bedrock permutation semantics: later matching permutations win, component by component.

Every audit in this repo used to treat each permutation in isolation and take the
last one that mentions material_instances. That is wrong in a way that invents
defects: the engine starts from the block's base components, then walks the
permutation array in file order and applies the components of every permutation
whose condition matches the current state. A permutation that only sets
`minecraft:geometry` (the axis rotations do exactly that) therefore changes the
geometry and leaves the materials it did not mention in place -- while an audit
that reads one permutation in isolation sees geometry-only and concludes the mask
has no art at all.

This module resolves a concrete state combination the way the engine does, so the
face audits see the materials a player actually sees.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G
import molang

HERE = os.path.dirname(os.path.abspath(__file__))

_cache = {}


def _parsed(cond):
    if cond not in _cache:
        _cache[cond] = molang.parse(cond) if cond else None
    return _cache[cond]


def matching_indices(blk, env):
    """Indices of the permutations whose condition holds for `env`, in file order."""
    out = []
    for i, p in enumerate(blk['permutations']):
        ast = _parsed(p.get('condition', ''))
        if ast is None or molang.eval_node(ast, env):
            out.append(i)
    return out


def resolve(blk, env):
    """Effective components for a concrete state combination."""
    comp = dict(blk.get('components') or {})
    for i in matching_indices(blk, env):
        for k, v in blk['permutations'][i].get('components', {}).items():
            comp[k] = v
    return comp


def states_table(blk):
    """Every legal state combination of the block, one dict per combination."""
    dom = G.dom_of(blk)
    names = list(dom)
    ranges = [range(dom[n][0], dom[n][1] + 1) for n in names]
    import itertools
    return names, [dict(zip(names, c)) for c in itertools.product(*ranges)]


def art_table(blk, key_of, memo=None):
    """key -> effective (material_instances, geometry identifier) for every state.

    `key_of(env)` names the art slot a state combination belongs to (skin, axis,
    camo_rot, ...). Combinations that resolve to the same key must agree; a key
    that disagrees with itself is returned in the second result as a conflict.
    """
    names, combos = states_table(blk)
    table, conflicts = {}, []
    for env in combos:
        k = key_of(env)
        if memo is not None and k in memo:
            table[k] = memo[k]
            continue
        comp = resolve(blk, env)
        mi = comp.get('minecraft:material_instances')
        if not isinstance(mi, dict):
            continue
        g = comp.get('minecraft:geometry')
        geom = g if isinstance(g, str) else (g or {}).get('identifier')
        val = (json.dumps(mi, sort_keys=True), geom, comp.get('minecraft:sound'))
        if k in table:
            if table[k][0] != val[0] or table[k][1] != val[1]:
                conflicts.append((k, table[k][1], val[1]))
        else:
            table[k] = val
        if memo is not None:
            memo[k] = val
    return {k: (json.loads(v[0]), v[1], v[2]) for k, v in table.items()}, conflicts


def super_block_table():
    blk = G.block('super_block')
    return art_table(blk, lambda e: (G.skin_of(e), e['gg:axis']))
