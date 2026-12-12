#!/usr/bin/env python3
"""Minimal, dependency-free reader/writer for Bedrock's .brarchive container.

Format (v1), little-endian:
  header  : magic 7d2725b1a0527026 | u32 entry_count | u32 version(=1)
  entry   : u8 name_len | char[247] name | u32 data_offset | u32 data_len
  content : concatenated payloads, offsets relative to first content byte

Verified byte-for-byte against Mojang-shipped archives.
"""
import struct, sys, os, json

MAGIC = bytes.fromhex('7d2725b1a0527026')
ENTRY = 256


def read(path):
    """-> list of (name, bytes)"""
    b = open(path, 'rb').read()
    if b[:8] != MAGIC:
        raise ValueError('bad magic in %s: %s' % (path, b[:8].hex()))
    count, ver = struct.unpack_from('<II', b, 8)
    if ver != 1:
        raise ValueError('unsupported version %d' % ver)
    base = 16 + count * ENTRY
    out = []
    for i in range(count):
        off = 16 + i * ENTRY
        n = b[off]
        name = b[off + 1:off + 1 + n].decode('utf-8')
        doff, dlen = struct.unpack_from('<II', b, off + 248)
        out.append((name, b[base + doff:base + doff + dlen]))
    return out


def write(path, entries, dedup=False):
    """entries: iterable of (name, bytes). Names are sorted bytewise, like Mojang does."""
    items = sorted(((n.encode('utf-8'), d) for n, d in entries), key=lambda t: t[0])
    count = len(items)
    content = bytearray()
    desc = bytearray()
    seen = {}
    for name, data in items:
        if len(name) > 247:
            raise ValueError('name too long: %r' % name)
        if dedup and data in seen:
            off, ln = seen[data]
        else:
            off, ln = len(content), len(data)
            content += data
            if dedup:
                seen[data] = (off, ln)
        row = bytearray(ENTRY)
        row[0] = len(name)
        row[1:1 + len(name)] = name
        struct.pack_into('<II', row, 248, off, ln)
        desc += row
    out = MAGIC + struct.pack('<II', count, 1) + bytes(desc) + bytes(content)
    with open(path, 'wb') as f:
        f.write(out)
    return len(out)


def cmd_list(a):
    for name, data in read(a[0]):
        print('%9d %s' % (len(data), name))


def cmd_decode(a):
    src, dst = a[0], a[1]
    os.makedirs(dst, exist_ok=True)
    for name, data in read(src):
        p = os.path.join(dst, name)
        os.makedirs(os.path.dirname(p) or '.', exist_ok=True)
        open(p, 'wb').write(data)


def cmd_encode(a):
    src, dst = a[0], a[1]
    ents = []
    for root, _, files in os.walk(src):
        for f in files:
            full = os.path.join(root, f)
            rel = os.path.relpath(full, src).replace(os.sep, '/')
            ents.append((rel, open(full, 'rb').read()))
    print('wrote', write(dst, ents), 'bytes,', len(ents), 'entries ->', dst)


def main():
    if len(sys.argv) < 2:
        print('usage: brarchive.py list|decode|encode ...'); return 1
    cmd = sys.argv[1]
    {'list': cmd_list, 'decode': cmd_decode, 'encode': cmd_encode}[cmd](sys.argv[2:])
    return 0


if __name__ == '__main__':
    sys.exit(main())
