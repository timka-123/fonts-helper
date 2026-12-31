# Fonts Helper

A desktop app for Linux that categorises every font installed on your system,
lets you filter them by how they *look*, and previews your own text in each one.

Built for KDE/Qt with PyQt6. It reads your real font collection through
fontconfig, so it shows exactly the fonts your other applications can use.

![Browse view](docs/screenshot-browse.png)

## What it does

**Categorises automatically.** Every family is sorted into serif, sans-serif,
slab, monospace, script, display or symbol, and tagged with the visual
qualities you actually search by:

| Axis | Tags |
| --- | --- |
| **Style** | Rounded, Square, Pixel, Geometric, High contrast |
| **Serifs** | Has serifs, No serifs, Slab serifs |
| **Texture** (потертости, штрихи, разрезы) | Distressed, Striped / inline, Cut / stencil, Outlined, Shadowed |

**Explains itself.** Open any font and the specimen page tells you *why* it was
categorised that way — "name contains serif", "panose: serif style 2 agrees",
"stem foot 2.9x stem width". If it got one wrong, change it; your correction is
saved and survives rescans.

**Previews live.** Type anything into the preview bar and every card re-renders
in its own font. There are ready-made Latin and Cyrillic samples, a size
slider, and a specimen page with a size ramp and every style in the family.

**Filters.** Search by name, stack filters across categories, style tags and
writing systems (Latin, Cyrillic, Greek, CJK, Arabic and 30 more), and narrow
to variable fonts or families with italics.

## How the categorisation works

Font metadata is often missing or wrong — a file named `Roboto_Regular.ttf` on
this machine is really Kozuka Mincho, a Japanese serif. So three sources are
combined, and whichever fires is recorded as the reason:

1. **Family-name tokens.** Designers name fonts after their style, so this is
   the single strongest signal. Matched on word boundaries, so "Open Sans" is
   not read as a script font because it contains "pen".
2. **OS/2 panose digits.** Useful when present, but frequently zeroed or
   plainly wrong, so it never overrides a name.
3. **Outline geometry.** The only source for how a font *looks*, measured
   directly from the glyph curves:
   - *serifs* — the left stem's width at its foot versus at mid-height; serifs
     flare, plain stems stay flat (the stroke is deslanted first, so italics
     measure the same as upright faces);
   - *pixel* — outlines that are entirely axis-aligned, carry no curves and sit
     on a coarse coordinate grid;
   - *rounded / square* — the corner-angle distribution across probe glyphs;
   - *distressed* — contours and points per glyph, which explode on speckled
     and rough designs;
   - *striped / cut* — runs of ink across and along a plain stroke: a solid
     stroke is one run each way, an inner line splits it across, a stencil gap
     splits it along.

## Install

Requires fontconfig, Python 3.13+, PyQt6 and fontTools.

### Arch Linux (pacman-managed)

```sh
cd packaging && makepkg -si
```

### Any distro, no root

```sh
sudo pacman -S --needed python-pyqt6 python-fonttools   # or your distro's equivalent
make install                                            # installs into ~/.local
```

Both add a **Fonts Helper** entry to your application menu and put
`fonts-helper` on your PATH. Remove a `make install` with `make uninstall`.

## Command line

The app is also usable from a terminal:

```sh
fonts-helper                       # open the app (same as the launcher)
fonts-helper scan                  # rebuild the index, print a summary
fonts-helper list --tag pixel      # every pixel font
fonts-helper list --category serif --script Cyrillic
fonts-helper list "noto" --why     # explain each categorisation
```

## Keyboard

| Key | Action |
| --- | --- |
| `Ctrl+F` | focus search |
| `Esc` | leave the specimen page, then clear the search |
| `F5` | rescan installed fonts |

## Where things are stored

| Path | Contents |
| --- | --- |
| `~/.cache/fonts-helper/index.json` | the scanned index, rebuilt when fonts change |
| `~/.config/fonts-helper/overrides.json` | your manual category corrections |

The cache is validated against your installed files on every launch, so adding
or removing a font triggers a rescan by itself.

## Development

```sh
uv sync            # the venv uses system PyQt6 via --system-site-packages
uv run fonts-helper
make test          # 68 tests
```

Geometry tests build synthetic fonts with known shapes (a stem with a measured
3x serif flare, a stencil stem split by a gap, a stroke with an inner line), so
they assert real numbers rather than depending on whatever is installed.
