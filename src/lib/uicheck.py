"""Check resource-pack UI overrides against the vanilla file of the same name.

Bedrock rejects the whole pack when an override cannot be resolved, so every
key must be validated before shipping.  Three key shapes matter:

  "control_name"            -- bare name vanilla declares as is
  "control_name@parent"     -- alias form, the one vanilla itself uses
  "parent/controls/child"   -- dash path naming a nested control

A control vanilla declares as "x@parent" must be overridden with that same
full key: writing "x" declares a fresh parentless control and the game errors
with "не удаётся найти элемент управления ...".
"""
import json, os, re


def strip_comments(text):
    """Drop // and /* */ comments without touching string literals.

    A naive regex also eats '//' inside strings and silently loses control names.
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
    return re.sub(r',(\s*[}\]])', r'\1', ''.join(out))


def load_jsonc(path):
    with open(path, encoding='utf-8-sig') as f:
        return json.loads(strip_comments(f.read()))


def bare(key):
    """'a@b.c' -> 'a'"""
    return key.split('@', 1)[0]


def control_names(path):
    return {k for k in load_jsonc(path) if k != 'namespace'}


def resolve_path(doc, path):
    """Walk "a/controls/b" through a UI tree. None when it does not exist."""
    cur = doc
    for seg in path.split('/'):
        if seg == 'controls':
            cur = cur.get('controls') if isinstance(cur, dict) else None
            continue
        if isinstance(cur, dict) and seg in cur:
            cur = cur[seg]
            continue
        if isinstance(cur, list):
            nxt = None
            for c in cur:
                if isinstance(c, dict) and seg in c:
                    nxt = c[seg]
                    break
            cur = nxt
            continue
        return None
    return cur


def vanilla_index(vanilla_dir):
    index = {}
    for name in os.listdir(vanilla_dir):
        if not name.endswith('.json') or name.startswith('_'):
            continue
        try:
            doc = load_jsonc(os.path.join(vanilla_dir, name))
        except Exception:                        # noqa: BLE001
            continue
        if isinstance(doc, dict):
            index[name] = {bare(k): k for k in doc if k != 'namespace'}
    return index
