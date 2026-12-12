"""Validate resource-pack UI overrides against vanilla 1.26.60.

Bedrock refuses the whole pack when an override does not resolve, so every key
has to be checked before shipping.  Key shapes seen in the wild:

  "control_name"                  -- a control vanilla declares at top level
  "control_name@parent.path"      -- alias, the form vanilla itself uses
  "parent/controls/child"         -- dash path into a nested control (legacy)
  "parent/child"                  -- dash path, `controls` left out

The dash path resolves two ways: the child is a control inside the parent's
`controls` list, or a property of the parent.  Both are valid and both are in
use, so neither may be dropped.
"""
import json, re


def strip_comments(text):
    """Drop // and /* */ comments without touching string literals.

    A naive regex also eats '//' inside strings and silently loses control
    names: the pack then ships a mangled file and the game rejects it.
    """
    out, i, n, in_str, esc = [], 0, len(text), False, False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if esc:
                esc = False
            elif c == '\\':
                esc = True
            elif c == '"':
                in_str = False
            i += 1
            continue
        if c == '"':
            in_str = True
            out.append(c)
            i += 1
            continue
        if c == '/' and i + 1 < n and text[i + 1] == '/':
            j = text.find('\n', i)
            i = n if j < 0 else j
            continue
        if c == '/' and i + 1 < n and text[i + 1] == '*':
            j = text.find('*/', i + 2)
            i = n if j < 0 else j + 2
            continue
        out.append(c)
        i += 1
    # trailing commas are legal in JSONC, not in JSON
    return re.sub(r',(\s*[}\]])', r'\1', ''.join(out))


def load_jsonc(path):
    with open(path, encoding='utf-8-sig') as f:
        return json.loads(strip_comments(f.read()))


def loads_jsonc(data):
    if isinstance(data, bytes):
        data = data.decode('utf-8-sig')
    return json.loads(strip_comments(data))


def bare(key):
    """'a@b.c' -> 'a'"""
    return key.split('@', 1)[0]


def _controls(node):
    """Every `controls` list reachable from node, including inside entries."""
    if isinstance(node, dict):
        got = node.get('controls')
        if isinstance(got, list):
            yield got
        for v in node.values():
            yield from _controls(v)
    elif isinstance(node, list):
        for v in node:
            yield from _controls(v)


def find(node, name):
    """Locate a control by name anywhere in a UI tree."""
    if isinstance(node, dict):
        if name in node:
            return node[name]
        for v in node.values():
            got = find(v, name)
            if got is not None:
                return got
    elif isinstance(node, list):
        for v in node:
            got = find(v, name)
            if got is not None:
                return got
    return None


def resolve_path(doc, path):
    """Walk a dash path. Returns the target or None.

    Handles both "parent/controls/child" and "parent/child", and accepts the
    child either as a control of the parent or as a property of it.
    """
    segs = [s for s in path.split('/') if s and s != 'controls']
    if not segs:
        return None
    cur = doc
    for i, seg in enumerate(segs):
        if not isinstance(cur, dict):
            return None
        if seg in cur:
            cur = cur[seg]
            continue
        # not a property: look for the control by name under it
        deeper = find(cur, seg)
        if deeper is None:
            return None
        cur = deeper
    return cur


def vanilla_index(vanilla_dir):
    """{file: {bare_name: full_key}} for every vanilla ui file."""
    import os
    index = {}
    for name in os.listdir(vanilla_dir):
        if not name.endswith('.json') or name.startswith('_'):
            continue
        try:
            doc = load_jsonc(os.path.join(vanilla_dir, name))
        except Exception:                       # noqa: BLE001
            continue
        if isinstance(doc, dict):
            index[name] = {bare(k): k for k in doc if k != 'namespace'}
    return index


def audit(path, vanilla_dir):
    """Report override keys that vanilla cannot resolve. [] means clean."""
    import os
    base = os.path.basename(path)
    van = os.path.join(vanilla_dir, base)
    if not os.path.exists(van):
        return ['<нет ванильного %s>' % base]
    vdoc = load_jsonc(van)
    doc = load_jsonc(path)
    bad = []
    for key in doc:
        if key == 'namespace':
            continue
        if '/' in key:
            if resolve_path(vdoc, key) is None:
                bad.append(key)
        elif bare(key) not in {bare(k) for k in vdoc if k != 'namespace'}:
            bad.append(key)
    return bad
