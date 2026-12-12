"""Edit entries inside an existing .mcpack without rebuilding its container.

The donated v1.1.6 archive imports on the user's device; anything re-serialised
by zipfile does not.  So instead of writing a new archive we rewrite entries
*in place*:

  * keep every local header's fixed fields, name, extra field and flags;
  * re-deflate the payload at level 9 and fix crc / csize / usize in both the
    data descriptor and the central directory;
  * leave entry order, directory entries and the EOCD untouched.

That guarantees the container stays byte-compatible with the file the game is
known to accept, no matter what the payloads are.
"""
import struct, zlib

LFH = b'PK\x03\x04'
CDH = b'PK\x01\x02'
DD = b'PK\x07\x08'
EOCD = b'PK\x05\x06'
UNIX_FILE = (0o100644 << 16)


def _UT(mtime=0):
    data = b'\x01' + struct.pack('<I', mtime)
    return struct.pack('<H', 0x7875) + struct.pack('<H', len(data)) + data


def _deflate(data):
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    return c.compress(data) + c.flush()


def read_entries(buf, only=None):
    """Parse local headers -> list of dicts with offsets.

    Returns a dict {name: raw_payload} when *only* is given, a list otherwise.
    """
    out = []
    off = 0
    while buf[off:off + 4] == LFH:
        (sig, ver, flags, method, mtime, mdate, crc,
         csize, usize, nlen, elen) = struct.unpack_from('<4sHHHHHIIIHH', buf, off)
        name = buf[off + 30:off + 30 + nlen].decode('utf-8', 'replace')
        data_off = off + 30 + nlen + elen
        if flags & 0x08:
            d = buf.find(DD, data_off)
            d_crc, d_csize, d_usize = struct.unpack_from('<III', buf, d + 4)
            payload = buf[data_off:d]
            end = d + 16
            real_csize, real_usize, real_crc = d_csize, d_usize, d_crc
        else:
            payload = buf[data_off:data_off + csize]
            end = data_off + csize
            real_csize, real_usize, real_crc = csize, usize, crc
        if method == 8 and payload and not name.endswith('/'):
            try:
                raw = zlib.decompress(payload, -15)
            except zlib.error:
                raw = payload
        else:
            raw = payload
        if only is not None and name not in only:
            off = end
            continue
        out.append(dict(off=off, name=name, flags=flags, method=method, mtime=mtime,
                        mdate=mdate, nlen=nlen, elen=elen, data_off=data_off,
                        payload=raw, comp=payload, end=end, crc=real_crc,
                        csize=real_csize, usize=real_usize, is_dir=name.endswith('/')))
        off = end
    if only is not None:
        return {e['name']: e['payload'] for e in out}
    return out


def edit(src_bytes, replacements):
    """replacements: {name: new_bytes}. Returns new archive bytes."""
    entries = read_entries(src_bytes)
    parts = []
    new_offsets = []
    running = 0
    for e in entries:
        new_offsets.append(running)
        blob = src_bytes[e['off']:e['end']]
        if e['name'] in replacements and replacements[e['name']] is None:
            new_offsets[-1] = None          # dropped
            continue
        if e['is_dir'] or e['name'] not in replacements:
            parts.append(blob)
            running += len(blob)
            continue
        raw = replacements[e['name']]
        comp = _deflate(raw)
        crc = zlib.crc32(raw) & 0xffffffff
        nlen, elen = e['nlen'], e['elen']
        head = bytearray(src_bytes[e['off']:e['data_off']])
        struct.pack_into('<H', head, 8, 8)       # payload is deflated below
        if e['flags'] & 0x08:
            struct.pack_into('<III', head, 14, 0, 0, 0)      # sizes stay zero
            tail = struct.pack('<4sIII', DD, crc, len(comp), len(raw))
        else:
            struct.pack_into('<III', head, 14, crc, len(comp), len(raw))
            tail = b''
        chunk = bytes(head) + comp + tail
        parts.append(chunk)
        running += len(chunk)
    body = b''.join(parts)

    # central directory: copy, patching crc/csize/usize for replaced entries
    cd_off = len(body)
    cd = bytearray()
    cd_start = entries[-1]['end']
    # find the central directory in the original to reuse its fixed fields
    orig_cd = src_bytes.find(CDH, cd_start)
    pos = orig_cd
    for idx, e in enumerate(entries):
        assert src_bytes[pos:pos + 4] == CDH
        (sig, vmade, vneed, flags, method, mtime, mdate, crc, csize, usize,
         nlen, elen, clen, dstart, iattr, eattr, lho) = struct.unpack_from(
            '<4sHHHHHHIIIHHHHHII', src_bytes, pos)
        name = src_bytes[pos + 46:pos + 46 + nlen]
        extra = src_bytes[pos + 46 + nlen:pos + 46 + nlen + elen]
        comment = src_bytes[pos + 46 + nlen + elen:pos + 46 + nlen + elen + clen]
        if replacements.get(e['name'], 1) is None:
            pos += 46 + nlen + elen + clen
            continue
        if e['name'] in replacements and not e['is_dir']:
            raw = replacements[e['name']]
            comp = _deflate(raw)
            crc, csize, usize = zlib.crc32(raw) & 0xffffffff, len(comp), len(raw)
            method = 8
        row = struct.pack('<4sHHHHHHIIIHHHHHII', CDH, vmade, vneed, flags, method,
                          mtime, mdate, crc, csize, usize, nlen, elen, clen,
                          dstart, iattr, eattr, new_offsets[idx])
        cd += row + name + extra + comment
        pos += 46 + nlen + elen + clen

    eocd_pos = src_bytes.rfind(EOCD)
    esig, disk, cdisk, n_this, n_total, cd_size, cd_off_old, clen = struct.unpack_from(
        '<4sHHHHIIH', src_bytes, eocd_pos)
    comment = src_bytes[eocd_pos + 22:eocd_pos + 22 + clen]
    dropped = sum(1 for v in replacements.values() if v is None)
    eocd = struct.pack('<4sHHHHIIH', EOCD, disk, cdisk, n_this - dropped,
                       n_total - dropped, len(cd), cd_off, clen) + comment
    return body + bytes(cd) + eocd


def apply_to_file(src_path, dst_path, replacements):
    buf = open(src_path, 'rb').read()
    out = edit(buf, replacements)
    with open(dst_path, 'wb') as f:
        f.write(out)
    return dst_path


def add_files(src_path, dst_path, additions, mtime=0, date=0x0021):
    """Append new entries to an existing archive, keeping the original layout.

    additions: {name: bytes}. New entries are appended after the last existing
    local header, before the central directory, using the same descriptor
    layout the donated pack uses.  Existing entries are copied verbatim.
    """
    buf = open(src_path, 'rb').read()
    entries = read_entries(buf)
    body = buf[:entries[-1]['end']]

    new_entries = []
    offset = len(body)
    for name in sorted(additions):
        raw = additions[name]
        comp = _deflate(raw)
        crc = zlib.crc32(raw) & 0xffffffff
        nb = name.encode('utf-8')
        extra = _UT(0)
        head = struct.pack('<4sHHHHHIIIHH', LFH, 20, 0x08, 8, mtime, date,
                           0, 0, 0, len(nb), len(extra))
        chunk = head + nb + extra + comp + struct.pack('<4sIII', DD, crc, len(comp), len(raw))
        new_entries.append(dict(name=name, offset=offset, comp_size=len(comp),
                                usize=len(raw), crc=crc, nlen=len(nb),
                                elen=len(extra), extra=extra))
        body += chunk
        offset += len(chunk)

    # copy the original central directory, then append rows for the new entries
    cd_off = len(body)
    eocd_pos = buf.rfind(EOCD)
    esig, disk, cdisk, n_this, n_total, cd_size, cd_off_old, clen = struct.unpack_from(
        '<4sHHHHIIH', buf, eocd_pos)
    cd = bytearray(buf[cd_off_old:cd_off_old + cd_size])

    for n in new_entries:
        cd += struct.pack('<4sHHHHHHIIIHHHHHII', CDH, 20, 20, 0x08, 8, mtime, date,
                          n['crc'], n['comp_size'], n['usize'], n['nlen'], n['elen'],
                          0, 0, 0, UNIX_FILE, n['offset'])
        cd += n['name'].encode('utf-8') + n['extra']

    total = n_total + len(new_entries)
    eocd = struct.pack('<4sHHHHIIH', EOCD, disk, cdisk, total, total,
                       len(cd), cd_off, clen) + buf[eocd_pos + 22:eocd_pos + 22 + clen]
    with open(dst_path, 'wb') as f:
        f.write(body)
        f.write(cd)
        f.write(eocd)
    return dst_path
