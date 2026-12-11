"""Rebuild a .mcpack so its container matches what the game's importer expects.

The donated v1.1.6 archive imports fine on Android; archives written by a plain
`zipfile.ZipFile(..., 'w')` do not, even though `unzip -t` calls both healthy.
Measured differences on the donated file:

  * every local header carries general-purpose flag bit 3 and a real trailing
    data descriptor (PK\\x07\\x08) with crc / csize / usize;
  * an explicit directory entry (:dir/) for every folder, stored, 0 bytes;
  * Info-ZIP "UT" extra field (0x7875) on every entry;
  * Unix permission bits in external_attr;
  * manifest.json first, then normal depth-first order.

Python's zipfile can only produce *some* of that, so the writer here is
hand-rolled: it emits local headers with sizes zeroed, the deflated payload,
then the descriptor, then the central directory.
"""
import os, struct, zlib

UNIX_FILE = (0o100644 << 16)
UNIX_DIR = (0o040755 << 16) | 0x10
DOS_TIME = 0
DOS_DATE = 0x0021          # 1980-01-01


def _ut_extra(mtime=0):
    data = b'\x01' + struct.pack('<I', mtime)
    return struct.pack('<H', 0x7875) + struct.pack('<H', len(data)) + data


def _order(names):
    """manifest.json first, then a depth-first walk with dirs before contents."""
    tops = sorted({n.split('/')[0] for n in names if not n.endswith('/')})
    if 'manifest.json' in tops:
        tops.remove('manifest.json')
        tops.insert(0, 'manifest.json')
    out = []
    for t in tops:
        if t == 'manifest.json':
            out.append(t)
            continue
        prefix = t + '/'
        emitted = set()
        out.append(prefix)
        emitted.add(prefix)
        for m in sorted(n for n in names if n.startswith(prefix)):
            parts = m.split('/')
            for i in range(2, len(parts)):
                d = '/'.join(parts[:i]) + '/'
                if d not in emitted:
                    emitted.add(d)
                    out.append(d)
            out.append(m)
    return out


def repack(src_dir, dst_zip, mtime=0):
    names = []
    for dp, dns, fs in os.walk(src_dir):
        for f in fs:
            names.append(os.path.relpath(os.path.join(dp, f), src_dir).replace(os.sep, '/'))
    names = [n for n in names if not n.endswith('/')]
    names.sort()
    ordered = _order(names)

    extra = _ut_extra(mtime)
    # layout: [local header + data + descriptor] * n , then central directory
    local_parts = []
    cd_parts = []
    offset = 0

    def local_entry(name, payload, crc, csize, usize, is_dir):
        nonlocal offset
        nb = name.encode('utf-8')
        flags = 0x08 if not is_dir else 0
        version = 20
        if is_dir:
            csize = usize = crc = 0
        hdr = struct.pack('<4sHHHHHIIIHH', b'PK\x03\x04', version, flags, 8 if not is_dir else 0,
                          DOS_TIME, DOS_DATE, 0 if flags else crc,
                          0 if flags else csize, 0 if flags else usize,
                          len(nb), len(extra))
        body = payload if is_dir else payload
        chunk = hdr + nb + extra + body
        if flags & 0x08:
            chunk += struct.pack('<4sIII', b'PK\x07\x08', crc, csize, usize)
        cd = struct.pack('<4sHHHHHHIIIHHHHHII',
                         b'PK\x01\x02', 20, version, flags,
                         8 if not is_dir else 0, DOS_TIME, DOS_DATE,
                         crc, csize, usize, len(nb), len(extra), 0, 0, 0,
                         UNIX_DIR if is_dir else UNIX_FILE, offset)
        cd_parts.append(cd + nb + extra)
        local_parts.append(chunk)
        offset += len(chunk)

    for rel in ordered:
        is_dir = rel.endswith('/')
        path = os.path.join(src_dir, rel.rstrip('/'))
        if is_dir:
            if os.path.isdir(path):
                local_entry(rel, b'', 0, 0, 0, True)
            continue
        with open(path, 'rb') as f:
            raw = f.read()
        crc = zlib.crc32(raw) & 0xffffffff
        comp = zlib.compressobj(9, zlib.DEFLATED, -15)
        payload = comp.compress(raw) + comp.flush()
        local_entry(rel, payload, crc, len(payload), len(raw), False)

    cd = b''.join(cd_parts)
    eocd = struct.pack('<4sHHHHIIH', b'PK\x05\x06', 0, 0,
                       len(cd_parts), len(cd_parts), len(cd), offset, 0)
    with open(dst_zip, 'wb') as f:
        f.write(b''.join(local_parts))
        f.write(cd)
        f.write(eocd)
    return dst_zip
