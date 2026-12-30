"""Uncompressed USRDIR formats. See docs/re/archives.md."""
from struct import Struct

COUNT = Struct("<I")
ENTRY = Struct("<16sII")
PAIR = Struct("<II")


def aligned(size):
    return (size + 15) & ~15


def directory(data):
    """Read the common start.dat / DATA.DAT index in on-disc order."""
    count, = COUNT.unpack_from(data)
    end = COUNT.size + count * ENTRY.size
    if aligned(end) > len(data):
        raise ValueError("truncated file directory")
    entries = {}
    for raw, offset, size in ENTRY.iter_unpack(data[COUNT.size:end]):
        name = raw.rstrip(b"\0").decode("ascii")
        if not name or name in entries:
            raise ValueError(f"empty or duplicate entry {name!r}")
        entries[name] = (offset, size)
    return entries


def pack_directory(sizes, *, external):
    """DATA.DAT offsets count from zero. In start.dat the index precedes the payload."""
    length = aligned(COUNT.size + len(sizes) * ENTRY.size)
    offset = 0 if external else length
    out = bytearray(COUNT.pack(len(sizes)))
    for name, size in sizes.items():
        if not 1 <= len(name) <= 16 or "\0" in name:
            raise ValueError(f"invalid directory name {name!r}")
        out.extend(ENTRY.pack(name.encode("ascii"), offset, size))
        offset += size
    return out.ljust(length, b"\0")


def unpack_start(data):
    files = {}
    for name, (offset, size) in directory(data).items():
        if offset + size > len(data):
            raise ValueError(f"truncated start.dat entry {name}")
        files[name] = bytes(data[offset:offset + size])
    return files


def pack_start(files):
    sizes = {name: aligned(len(blob)) for name, blob in files.items()}
    out = pack_directory(sizes, external=False)
    for name, blob in files.items():
        out.extend(blob)
        out.extend(bytes(sizes[name] - len(blob)))
    return out


def unpack_tp(data):
    """The 8 alignment bytes after even-sized tables vary by pack. Keep them verbatim."""
    header, count = PAIR.unpack_from(data)
    end = (count + 1) * PAIR.size
    if not count or header != aligned(end) or header > len(data):
        raise ValueError("invalid texture directory")
    entries = list(PAIR.iter_unpack(data[PAIR.size:end]))
    # tp0699 contains two consecutive copies of ID 6606. Never key this by ID.
    textures = []
    for i, (tex_id, start) in enumerate(entries):
        stop = entries[i + 1][1] if i + 1 < count else len(data)
        if not header <= start < stop <= len(data):
            raise ValueError(f"invalid texture bounds for {tex_id}")
        textures.append((tex_id, bytes(data[start:stop])))
    return textures, bytes(data[end:header])


def pack_tp(textures, padding):
    end = (len(textures) + 1) * PAIR.size
    header = aligned(end)
    if len(padding) != header - end:
        raise ValueError("wrong texture directory padding length")
    index = bytearray(PAIR.pack(header, len(textures)))
    payload = bytearray()
    for tex_id, texture in textures:
        index.extend(PAIR.pack(tex_id, header + len(payload)))
        payload.extend(texture)
        payload.extend(bytes(-len(texture) % 16))
    return index + padding + payload


def pack_data(original, files):
    """Recalculate the live allocation table from the final USRDIR files, including subdirs."""
    sizes = {}
    for path, blob in files.items():
        name = path.rsplit("/", 1)[-1].upper()
        if name in sizes:
            raise ValueError(f"ambiguous USRDIR basename {name}")
        sizes[name] = len(blob)
    return pack_directory({name: sizes[name] for name in directory(original)}, external=True)
