# Fonts

Every font or glyph sheet the build reads ends up inside the released patch, so its licence must allow that. One row
per file; a font with no known licence doesn't go into a release.

| File | Source (URL, version) | Licence | Redistributable in a patch | Used for | Changes made |
|---|---|---|---|---|---|
| FONTA and FONTB | Player's own ULJS00035 disc, start.dat | Original game assets | Delta only | Dialogue and menus | Alias unassigned SJIS cells, set space trims, mirror slash, draw tilde in tools/insert.py |

The build reads the two atlases from the verified dump. No atlas is tracked or packaged separately.
