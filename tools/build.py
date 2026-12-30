"""Rebuild the PSP disc directly from the pinned dump."""
import argparse
from contextlib import ExitStack
from hashlib import sha1
from mmap import ACCESS_READ, mmap
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import archives
import check_rom
import iso9660
from paths import BUILD, ROM

USR = "/PSP_GAME/USRDIR/"


def rebuild_archives(files):
    start = archives.unpack_start(files[USR + "start.dat"])
    files[USR + "start.dat"] = archives.pack_start(start)

    packs = textures = 0
    for path, blob in files.items():
        if re.fullmatch(r"tp[0-9]+\.dat", path.removeprefix(USR)):
            images, padding = archives.unpack_tp(blob)
            files[path] = archives.pack_tp(images, padding)
            packs += 1
            textures += len(images)

    table = USR + "DATA.DAT"
    usr_files = {p: data for p, data in files.items() if p.startswith(USR)}
    files[table] = archives.pack_data(files[table], usr_files)
    counts = (len(files), len(start), packs, textures, len(archives.directory(files[table])))
    if counts != (534, 34, 49, 1007, 502):
        raise ValueError(f"unexpected ISO/start/pack/texture/DATA counts: {counts}")
    print(f"{len(files)} files, {len(start)} start.dat entries, {packs} packs "
          f"({textures} textures), {counts[-1]} DATA.DAT entries")


def verify_identity(original, rebuilt):
    """Compare the full disc including directory records, gaps and sector tails."""
    digest = sha1()
    chunk = 1024 * 1024
    with original.open("rb") as src, rebuilt.open("rb") as dst:
        while True:
            a, b = src.read(chunk), dst.read(chunk)
            if a != b:
                pos = next((i for i, pair in enumerate(zip(a, b)) if pair[0] != pair[1]),
                           min(len(a), len(b)))
                raise ValueError(f"identity mismatch at ISO offset {dst.tell() - len(b) + pos:#x}")
            if not b:
                break
            digest.update(b)
    print(f"byte-identical: {rebuilt.stat().st_size:,} bytes, SHA-1 {digest.hexdigest()}")


def build(output=BUILD, *, marker=False, identity=False):
    check_rom.check()
    output.parent.mkdir(parents=True, exist_ok=True)
    # Publish the ISO only after comparison. A failed build leaves any previous build intact.
    with TemporaryDirectory(dir=output.parent) as temp:
        rebuilt = Path(temp) / output.name
        with ROM.open("rb") as src, mmap(src.fileno(), 0, access=ACCESS_READ) as disc, ExitStack() as stack:
            # Keep large files (movies, audio, etc.) as views. Reinsert every file,
            # including the exact signed EBOOT.BIN, via the ISO directory writer.
            files = {}
            for path, lba, size, _ in iso9660.listing(src):
                start = lba * 2048
                files[path] = stack.enter_context(memoryview(disc)[start:start + size])
            if marker:
                import markers
                markers.make(files, temp)
            elif not identity:
                import english
                english.make(files, temp)
            rebuild_archives(files)
            iso9660.patch(ROM, rebuilt, files)
        if identity:
            verify_identity(ROM, rebuilt)
        rebuilt.replace(output)
    print(f"built {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--identity", action="store_true",
                        help="rebuild without edits and compare every byte")
    mode.add_argument("--marker", action="store_true", help="insert disposable English ID markers")
    args = parser.parse_args()
    build(marker=args.marker, identity=args.identity)
