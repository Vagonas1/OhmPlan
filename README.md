<img src="packaging/icon/ohmplan.svg" width="96" align="right" alt="">

# OhmPlan

**A simple, open-source editor for electrical schematics: easy to learn, fast to work with.**

In the spirit of a simplified sPlan: draw circuit diagrams on a grid, place symbols from your
own libraries, and print clean pages with a frame and title block.

[![Tests](https://github.com/Vagonas1/OhmPlan/actions/workflows/tests.yml/badge.svg)](https://github.com/Vagonas1/OhmPlan/actions/workflows/tests.yml)
![MIT license](https://img.shields.io/badge/license-MIT-blue)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![Qt for Python](https://img.shields.io/badge/GUI-PySide6%20(Qt%206)-41cd52)
![Status: early development](https://img.shields.io/badge/status-early%20development-orange)

![The electrical plan of a small flat, drawn with OhmPlan](docs/images/screenshot.png)

## Features

### Drawing
- Lines, circles, ellipses, half circles, half ellipses (any width and height), arcs (any part of a circle, e.g. door swings),
  rectangles, triangles, diamonds, hexagons, X shapes,
  waves, arrows, connection dots, text and fills, all on a 5 mm grid. The Shapes button lists
  them all.
- The pen follows an L-shaped path to points that are not in line. Lines that overlap or
  continue each other with the same look are merged into one.
- Line thickness, line shape (solid, dashed, dotted, two-color stripes, dashes or dots) and
  color in a panel next to the drawing, for new lines and for the selection.
- Dashes and dots fit the line: it always starts and ends with a whole dash, however short it
  is, and corners are closed. Continue a dashed line and its dashes are spaced anew. Set the
  length of the dashes and the gaps in the panel (in steps of 0.25 mm).
- Everything stays on the paper: lines and shapes stop at its edge.

### Editing
- Selected elements get handles: the corners resize, the sides stretch. Click the selection
  again to rotate it.
- Guides while you place, paste or move something: they show the distance to its neighbours
  in mm and snap it to equal distances and into line with them, measured from wire to wire.
  Hold Shift to switch them off.
- Explode a rectangle, triangle, diamond, hexagon or X into separate lines, to change one side
  on its own, e.g. a wall of a room.
- Turn (R) and mirror (M, Shift+M) the selection, or a symbol or copy while you place it.
  Text always stays readable.
- Copy and paste across pages: the copy follows the mouse until you click.
- Undo and redo for every step.

### Symbol libraries
- Keep your own symbols in named libraries, sorted into folders and subfolders (up to 3
  levels deep). The built-in library **Elektrotechnik** comes with OhmPlan.
- Name each placed symbol yourself, with its letter and number (e.g. -E1, -Q2): type it in the
  panel on the right. The name is shown next to the symbol.
- Click a placed symbol to see its name and fields in the panel on the right. Fields hold
  values such as Nennstrom 16 A or Bemessungsfehlerstrom 30 mA; the ticked values are written
  next to the symbol. Drag the name or a value on the drawing to move it (Shift: off the
  grid); it then moves along with the symbol. The name and values grow and
  shrink with the symbol when it is scaled; **Text size** in the panel makes them bigger or
  smaller on their own.
- Select part of a drawing and save it as a symbol. Placed symbols can be exploded back into
  parts, edited and saved again.
- A drawing keeps a copy of each symbol it uses, so it always opens the same way, even after
  the symbol was changed or deleted.

### Pages and printing
- A project has several pages: add, rename, reorder and delete them with the tabs under the
  drawing.
- A frame with coordinates (A–H across, 1–8 down, so "look at D6" points to one spot) and a
  title block: company, project, drawn by, date and the page number, which counts by
  itself. Switch fields off or add your own (Checked by, Revision…).
- Save and open projects (`.cep` files), and print one page or all of them.
- A safety copy of unsaved work is made every few minutes and offered after a crash.

### Options
- **Language:** English or German (Edit → Options → General), used from the next start. All German
  texts are in `src/ohmplan/resources/languages/de.json`.
- **Edit → Options** sets the look of new elements, the grid (hidden, dots or lines), crosshair
  and guides, the mouse wheel, your name and company for new title blocks, and autosave. Every tab
  has a "Back to usual" button.

## Install

From version 0.2.0 on, every [release](https://github.com/Vagonas1/OhmPlan/releases) has files to
install, with everything OhmPlan needs inside:

| System | File |
| --- | --- |
| Windows 10 and 11 | `…-windows-setup.exe` |
| macOS (M1 and newer) | `…-mac-apple-silicon.dmg`: drag OhmPlan into Applications |
| macOS (Intel) | `…-mac-intel.dmg` |
| Ubuntu, Debian, Linux Mint | `…_amd64.deb`: `sudo apt install ./ohmplan_*.deb` |
| Fedora, openSUSE | `….x86_64.rpm` |
| Other Linux | `…-linux-x86_64.tar.gz`: unpack it and start `OhmPlan/ohmplan` |

The files are not signed (that costs money every year), so Windows and macOS warn at the first
start. Windows: **More info → Run anyway**. macOS: **System Settings → Privacy & Security →
Open Anyway**.

## Run it from the source code

You need Python 3.10 or newer and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/Vagonas1/OhmPlan.git
cd OhmPlan
uv sync
uv run ohmplan
```

To update later, run `git pull` in the OhmPlan folder and start it again. **Help → About
OhmPlan** shows the version you have; [CHANGELOG.md](CHANGELOG.md) lists what is new.

## Keyboard shortcuts

Most tools have a single-letter key, so you can draw without reaching for the toolbar.

### Tools

| Key | Action |
| --- | --- |
| V | Select |
| W | Pen: click point after point (L-shaped paths), right click or Esc to stop (Shift: any angle); a big crosshair across the drawing area helps line things up |
| D | Dot: a filled connection dot where lines touch (click on each point) |
| K | Circle, from its center out (click the center, then a point on the circle) |
| E | Ellipse (oval), corner to corner (Shift: perfect circle) |
| H | Half circle |
| A | Arc: click the center, then where it starts (its size), then move around and click where it ends (15° steps, Shift: 1°). A quarter is a door swing |
| Q | Rectangle (Shift: square) |
| Z | Wave |
| B | Fill |
| T | Text (3.5 mm high by default; set the size in the panel before typing, or for selected text) |

### Editing

| Key | Action |
| --- | --- |
| R | Turn the symbol being placed by 90° |
| M | Mirror left-right (horizontally): the selection, or the symbol or copy being placed |
| Shift+M | Mirror top-bottom (vertically). Text moves to its mirrored place but stays readable |
| F | Fill the selected closed shape (or the one just drawn) with the current color |
| Shift+F | Remove that fill |
| X | Explode the selected shape or symbol into separate lines, e.g. a rectangle into 4 walls (shapes made of straight lines only, not circles or arcs) |
| Ctrl+Z / Ctrl+Shift+Z | Undo, redo |
| Del / Backspace | Delete the selection |
| Ctrl+C / Ctrl+X | Copy, cut (works across pages) |
| Ctrl+V | Paste: the copy follows the mouse; click to place it (as often as you like), R turns it, M / Shift+M mirror it, right click or Esc to stop |
| Ctrl+A | Select everything on the page |
| Esc / right click | Stop the line or shape being drawn; press again to go back to Select |
| Shift while moving or resizing | Finer steps than the grid, at every zoom (5 mm → 1.25 mm → 0.31 mm → 0.06 mm) |

### Project and view

| Key | Action |
| --- | --- |
| S | Show/hide the Symbols panel (closed when the program starts) |
| Ctrl+N / Ctrl+O / Ctrl+S | New, open, save project |
| Ctrl+P | Print |
| Ctrl+, | Options |
| Ctrl+T | New page |
| Ctrl+PgUp / Ctrl+PgDown | Previous / next page |
| Mouse wheel | Zoom |
| Middle button, or Space + drag | Pan |

## File formats

Symbols and projects are plain JSON files. Both formats are described in
[docs/symbols.md](docs/symbols.md).

## Development

```bash
uv run pytest          # run the tests
uv run ruff check .    # lint
uv run ruff format .   # format
```

The installers are built by GitHub ([packages.yml](.github/workflows/packages.yml)) for every
version tag; the files for that are in [packaging](packaging).

The tests run on Windows, Linux and macOS after every push. The program is written in
Python with PySide6 (Qt 6). A port to C++/Qt 6 may follow once the features are complete.

## License

OhmPlan is free software under the [MIT License](LICENSE).
