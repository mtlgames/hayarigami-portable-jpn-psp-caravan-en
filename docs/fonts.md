# Fonts

Every font or glyph sheet the build reads ends up inside the released patch, so its licence must allow that. One row
per file; a font with no known licence doesn't go into a release.

| File | Source (URL, version) | Licence | Redistributable in a patch | Used for | Changes made |
|---|---|---|---|---|---|
| FONTA and FONTB | Player's own ULJS00035 disc, start.dat | Original game assets | Delta only | Dialogue and menus | Alias unassigned SJIS cells, set space trims, mirror slash, draw tilde in tools/insert.py |
| fonts/OldStandard-Bold.ttf | github.com/google/fonts, ofl/oldstandardtt | OFL 1.1 (fonts/OldStandard-OFL.txt) | Yes, as pixels | Redrawn textures (`tools/gfx_*.py`), staff rolls and captions in the movies | None |
| fonts/CaveatBrush.ttf | github.com/google/fonts, ofl/caveatbrush | OFL 1.1 (fonts/CaveatBrush-OFL.txt) | Yes, as pixels | Brush and handwritten lettering in textures | None |

The build reads the two atlases from the verified dump. No atlas is tracked or packaged separately.
