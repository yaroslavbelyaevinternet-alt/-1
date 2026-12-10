"""Shared helpers for auditing / regenerating the Gloamguise block definitions."""
import itertools
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import molang  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'src')
BP = os.path.join(SRC, 'SuperBlock_BP')
RP = os.path.join(SRC, 'SuperBlock_RP')

# The vanilla data checkout the audits read. Pinned to the release the pack targets:
# every edit of `VANILLA_TAG` (and the `git clone --branch` that populates the
# directory) re-derives the palette, the face databases and the culling rules from
# that version, which is what makes a version bump a data change rather than a
# hunt through the pack.
VANILLA_TAG = 'v1.26.70.3'
VANILLA = os.environ.get('GG_VANILLA', '/tmp/bedrock-samples')

CAMO_ORDER = ['gg:camo_rot', 'gg:s2', 'gg:s1', 'gg:s0']


def block_doc(name):
    with open(os.path.join(BP, 'blocks', name + '.json')) as f:
        return json.load(f)


def block(name):
    return block_doc(name)['minecraft:block']


def dom_of(blk):
    return {k: (v['values']['min'], v['values']['max'])
            for k, v in blk['description']['states'].items()}


def perm_kind(p):
    c = p['components']
    if 'minecraft:material_instances' in c:
        return 'art'
    if 'minecraft:geometry' in c:
        return 'geo'
    return 'other'


def split_perms(blk):
    out = {'art': [], 'geo': [], 'other': []}
    for i, p in enumerate(blk['permutations']):
        out[perm_kind(p)].append((i, p))
    return out


def expand(cond, dom, order):
    """Yield env dicts satisfying the Molang condition over the given state order."""
    ast = molang.parse(cond)
    ranges = [range(dom[s][0], dom[s][1] + 1) for s in order]
    for combo in itertools.product(*ranges):
        env = dict(zip(order, combo))
        if molang.eval_node(ast, env):
            yield env


def raw_of(env, base, s2max):
    """Pack camo states into the linear 'raw camo' index used by the scripts."""
    return (env.get('gg:camo_rot', 0) * base * base * (s2max + 1)
            + env['gg:s2'] * base * base
            + env['gg:s1'] * base
            + env['gg:s0'])


def skin_of(env):
    return env['gg:s0'] + 16 * env['gg:s1'] + 256 * env['gg:s2']


def effective_art(blk):
    """raw camo index -> (perm_index, material_instances). Later perms win (engine order)."""
    dom = dom_of(blk)
    base = dom['gg:s0'][1] + 1
    s2max = dom['gg:s2'][1]
    rot = 'gg:camo_rot' in dom
    order = ([ 'gg:camo_rot'] if rot else []) + ['gg:s2', 'gg:s1', 'gg:s0']
    table = {}
    for i, p in enumerate(blk['permutations']):
        if 'minecraft:material_instances' not in p['components']:
            continue
        for env in expand(p['condition'], dom, order):
            table[raw_of(env, base, s2max)] = (i, p['components']['minecraft:material_instances'])
    return table, dom, base, s2max, rot


def sb_art_by_skin_axis():
    """(skin, axis) -> (perm_index, material_instances) for gg:super_block."""
    blk = block('super_block')
    dom = dom_of(blk)
    order = ['gg:s2', 'gg:s1', 'gg:s0', 'gg:axis']
    table = {}
    for i, p in enumerate(blk['permutations']):
        mi = p['components'].get('minecraft:material_instances')
        if mi is None:
            continue
        for env in expand(p['condition'], dom, order):
            table[(skin_of(env), env['gg:axis'])] = (i, mi)
    return table


def skin_table_js():
    with open(os.path.join(BP, 'scripts', 'skin_table.js')) as f:
        return f.read()


def js_const(name):
    """Read a JSON-literal `export const NAME = ...;` from skin_table.js (multi-line safe)."""
    src = skin_table_js()
    m = re.search(r'export const %s = ' % re.escape(name), src)
    if not m:
        raise KeyError(name)
    i = m.end()
    while i < len(src) and src[i] in ' \t\r\n':
        i += 1
    opener = src[i]
    if opener not in '[{':
        # scalar (number / quoted string) up to ';'
        j = src.index(';', i)
        return json.loads(src[i:j])
    closer = ']' if opener == '[' else '}'
    depth, j, in_str = 0, i, False
    while j < len(src):
        c = src[j]
        if in_str:
            if c == '\\':
                j += 2
                continue
            if c == in_str:
                in_str = False
        elif c in '"\'':
            in_str = c
        elif c == opener:
            depth += 1
        elif c == closer:
            depth -= 1
            if depth == 0:
                return json.loads(src[i:j + 1])
        j += 1
    raise ValueError('unterminated literal for %s' % name)


def load_jsonc(path):
    with open(path, encoding='utf-8') as f:
        s = f.read()
    s = re.sub(r'//.*', '', s)
    s = re.sub(r'/\*.*?\*/', '', s, flags=re.S)
    return json.loads(s)


def ranges(nums):
    out = []
    for v in sorted(nums):
        if out and v == out[-1][1] + 1:
            out[-1][1] = v
        else:
            out.append([v, v])
    return ['%d-%d' % (a, b) if a != b else str(a) for a, b in out]


_JS_CACHE = {}


def js_eval():
    """Run tools/js_bridge.mjs against the pack's skin_table.js; cache the JSON result."""
    if 'd' not in _JS_CACHE:
        import subprocess
        out = subprocess.run(['node', os.path.join(ROOT, 'tools', 'js_bridge.mjs'),
                              os.path.join(BP, 'scripts', 'skin_table.js')],
                             capture_output=True, text=True, check=True)
        _JS_CACHE['d'] = json.loads(out.stdout)
    return _JS_CACHE['d']
