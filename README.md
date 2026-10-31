# Keyboard layouts

An interactive viewer for every X11/XKB keyboard layout. Pick a layout from the
searchable sidebar, switch a variant, and read each key across its four levels:
**Base**, **Shift**, **AltGr** (level 3) and **AltGr+Shift** (level 4).

**Live:** https://gren-95.github.io/keyboard-layouts/

## Features

- All XKB layouts and variants, searchable by name, code or language.
- Four-level keyset view. Hold Shift and AltGr on your own keyboard to switch
  levels live, or click the level keys.
- A layout's own letters (anything outside basic ASCII) are highlighted.
- Dead keys are marked with a dotted underline, so a `nodeadkeys` variant reads
  clearly against its default.
- A toggle lights every key that differs from the layout's default variant.
- Press a physical key to light its cap; hover a cap to see all four levels.

## How the data is made

Key data is resolved straight from the system's XKB definitions, not hand-typed:

```
setxkbmap -layout <code> -variant <variant> -print | xkbcomp -xkb -w0 - -
```

The resolved keymap's `symbols[Group1]` is parsed and its keysyms are mapped to
characters through `/usr/include/X11/keysymdef.h`. The result is written as one
JSON file per layout.

```
data/
  index.json        # layout list for the sidebar
  kb/<code>.json    # every variant of one layout, loaded on demand
```

## Regenerate the data

Requires `setxkbmap`, `xkbcomp` and the XKB data files (Linux with X11 installed).

```bash
python3 scripts/gen_layouts.py data
```

## Run locally

Browsers block `fetch()` from `file://`, so serve the folder over HTTP:

```bash
python3 -m http.server 8000
# open http://localhost:8000/
```

GitHub Pages serves `index.html` and `data/` directly, with no build step.
