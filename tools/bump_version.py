"""Retarget the pack at Minecraft Bedrock 1.26.70 and @minecraft/server 2.12.0.

One place, applied to both manifests and to every block's `format_version`, so the
engine version cannot drift between the data pack, the resource pack, the script
API and the block files. `min_engine_version` is the *lowest* client the pack is
willing to run on; setting it to 1.26.70 is what makes the engine parse the block
files and the script with 1.26.70 semantics instead of a legacy path.

    python tools/bump_version.py --check
    python tools/bump_version.py
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gg_common as G

ENGINE = [1, 26, 70]
ENGINE_STR = '1.26.70'
API = '2.12.0'
PACK = '3.0.0'                       # this is a behaviour break: grass moved slots

MANIFESTS = [os.path.join(G.BP, 'manifest.json'), os.path.join(G.RP, 'manifest.json')]
BLOCK_DIR = os.path.join(G.BP, 'blocks')
PACKAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'package.py')


def version_tuple(text):
    return [int(x) for x in text.split('.')]


def bump_manifest(path):
    doc = json.load(open(path, encoding='utf-8'))
    changed = []
    head = doc['header']
    if head.get('min_engine_version') != ENGINE:
        head['min_engine_version'] = ENGINE
        changed.append('min_engine_version')
    v = version_tuple(PACK)
    if head.get('version') != v:
        head['version'] = v
        changed.append('header.version')
    for mod in doc.get('modules') or []:
        if mod.get('version') != v:
            mod['version'] = v
            changed.append('module ' + str(mod.get('uuid')))
    for dep in doc.get('dependencies') or []:
        if dep.get('module_name') == '@minecraft/server':
            if dep.get('version') != API:
                dep['version'] = API
                changed.append('@minecraft/server')
        elif dep.get('uuid') and dep.get('version') != v:
            # the BP depends on the RP by uuid; both packs ship as one addon, so
            # the dependency has to name the version this build actually writes
            dep['version'] = v
            changed.append('pack dependency')
    if changed:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(doc, f, indent=2)
            f.write('\n')
    return changed


def bump_blocks():
    """Every block file's format_version is the engine version it targets."""
    touched = []
    for name in sorted(os.listdir(BLOCK_DIR)):
        if not name.endswith('.json'):
            continue
        path = os.path.join(BLOCK_DIR, name)
        doc = json.load(open(path, encoding='utf-8'))
        if doc.get('format_version') == ENGINE_STR:
            continue
        doc['format_version'] = ENGINE_STR
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(doc, f, indent=2, ensure_ascii=False)
            f.write('\n')
        touched.append(name)
    return touched


def bump_package():
    """The packaging script's own version string follows the manifest."""
    src = open(PACKAGE, encoding='utf-8').read()
    new = re.sub(r'VERSION = "[^"]*"', 'VERSION = "%s"' % PACK, src, count=1)
    if new != src:
        open(PACKAGE, 'w', encoding='utf-8').write(new)
        return True
    return False


def main(argv):
    check = '--check' in argv
    if check:
        for path in MANIFESTS:
            doc = json.load(open(path, encoding='utf-8'))
            head = doc['header']
            ok = (head.get('min_engine_version') == ENGINE
                  and head.get('version') == version_tuple(PACK)
                  and all(d.get('version') != API or d.get('version') == API
                          for d in doc.get('dependencies') or []))
            print('%-46s %s' % (os.path.relpath(path, G.ROOT),
                                'ok' if ok else 'needs bump'))
        return 0
    for path in MANIFESTS:
        print('%-46s %s' % (os.path.relpath(path, G.ROOT),
                            ', '.join(bump_manifest(path)) or 'unchanged'))
    touched = bump_blocks()
    print('block files retargeted to format_version %s: %d' % (ENGINE_STR, len(touched)))
    print('package.py: %s' % ('version updated' if bump_package() else 'unchanged'))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
