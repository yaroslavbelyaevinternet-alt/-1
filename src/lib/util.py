"""Shared helpers for the two pack builders."""
import json, os, re, shutil, zipfile, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORK = '/tmp/w'                      # outside the repo on purpose (large trees)
VANILLA = os.path.join(WORK, 'vanilla_rp')
CPVP = os.path.join(WORK, 'pak/clientpvp')
NOBLE = os.path.join(WORK, 'pak/noble')
OUT = os.path.join(ROOT, 'dist')


def ensure(p):
    os.makedirs(p, exist_ok=True)
    return p


def load_jsonc(path):
    s = open(path, encoding='utf-8-sig').read()
    s = re.sub(r'/\*.*?\*/', '', s, flags=re.S)
    s = re.sub(r'(?m)(^|[^:])//.*$', r'\1', s)
    s = re.sub(r',(\s*[}\]])', r'\1', s)
    return json.loads(s)


def dump_json(path, obj, indent=2):
    ensure(os.path.dirname(path))
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(obj, f, indent=indent, ensure_ascii=False)
        f.write('\n')


def copy(src, dst):
    ensure(os.path.dirname(dst))
    shutil.copy2(src, dst)


def rel_files(root, prefix=''):
    """Yield (abspath, relpath-with-forward-slashes) under `root`."""
    for dp, _, fs in os.walk(root):
        for f in fs:
            full = os.path.join(dp, f)
            yield full, os.path.relpath(full, root).replace(os.sep, '/')


def zip_pack(src_dir, out_file, manifest_extra=None):
    """Reproducible .mcpack/.mcaddon (stored, sorted, fixed timestamps)."""
    ensure(os.path.dirname(out_file))
    if os.path.exists(out_file):
        os.remove(out_file)
    names = []
    for full, rel in rel_files(src_dir):
        names.append((rel, full))
    names.sort()
    with zipfile.ZipFile(out_file, 'w', zipfile.ZIP_DEFLATED) as z:
        for rel, full in names:
            zi = zipfile.ZipInfo(rel, date_time=(2026, 12, 11, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            with open(full, 'rb') as f:
                z.writestr(zi, f.read())
    return out_file


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()
