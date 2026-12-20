# Circuit Editor

A simple, open-source editor for electrical schematics, in the spirit of a simplified sPlan.

- Draw with lines, circles, ellipses, half circles, rectangles, triangles, diamonds, hexagons,
  X shapes, waves, arrows, connection dots, text and fills, on a grid. The Shapes button lists all the shapes.
- A panel opens on the right of the drawing with line thickness, line shape and line
  color while you draw, and for the lines and shapes you select (changing them edits the
  selection). Line shapes: solid, dashed, dotted, and two-color stripes, dashes or dots.
  Click the tool's button again to close the panel (and once more to open it).
- The pen follows an L-shaped path to points that are not in line, and lines that overlap or
  continue each other with the same look are merged into one.
- Selected elements get a box with handles: the corners resize (Shift: any proportions),
  the middle of each side stretches only to the left, right, top or bottom. Click the
  selection again to rotate it.
- Keep your own symbols in named libraries, sorted into folders (e.g. Resistors,
  Contacts) that open with a click, and place them on the drawing. Folders can hold
  subfolders, up to 3 levels deep (right-click a folder → New subfolder…). Rename a saved symbol
  with F2 or its right-click menu; drawings that already use it are not changed.
- A project has several pages (papers): add, rename, reorder and delete them with the tabs
  under the drawing, and switch between them. The × on a tab deletes that page after asking.
- Save and open projects (`.cep` files), and print one page or all of them.
- A frame and title block on every page: company, project, drawn by, date and the page
  number ("2 / 5"), which counts by itself. Edit it with the Title block button (next to
  Page) or by double-clicking it; it is printed with the page. Each field can be switched
  off, and "+ Add field" adds your own (Checked by, Revision…); the box grows to fit.
  Coordinates run along the frame: letters A–H across the top, numbers 1–8
  down the left, so on paper "look at D6" points to one spot.
- Everything stays on the paper: lines and shapes stop at its edge, and whatever you move,
  paste or place next to the edge is kept on it. Zoomed out the most, the paper just fits.

## Run it

Needs Python 3.10 or newer and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run circuit-editor
```

Run the tests with `uv run pytest`.

## Keys

| Key | Action |
| --- | --- |
| V | Select |
| W | Pen: click point after point (L-shaped paths), right click or Esc to stop (Shift: any angle) |
| D | Dot: a filled connection dot where lines touch (click on each point) |
| K | Circle, from its center out (click the center, then a point on the circle) |
| E | Ellipse (oval), corner to corner (Shift: perfect circle) |
| H | Half circle |
| Q | Rectangle (Shift: square) |
| Z | Wave |
| B | Fill |
| T | Text (3.5 mm high by default; set the size in the panel before typing, or for selected text) |
| S | Show/hide the Symbols panel (closed when the program starts) |
| R | Turn the symbol being placed by 90° |
| F | Fill the selected closed shape (or the one just drawn) with the current color |
| Shift+F | Remove that fill |
| M | Mirror left-right (horizontally): the selection, or the symbol or copy being placed |
| Shift+M | Mirror top-bottom (vertically). Text moves to its mirrored place but stays readable |
| Del / Backspace | Delete the selection |
| Ctrl+C / Ctrl+X | Copy, cut (works across pages) |
| Ctrl+V | Paste: the copy follows the mouse; click to place it (as often as you like), R turns it, M / Shift+M mirror it, right click or Esc to stop |
| Ctrl+A | Select everything on the page |
| Esc / right click | Stop the line or shape being drawn; press again to go back to Select |
| Ctrl+N / Ctrl+O / Ctrl+S | New, open, save project |
| Ctrl+P | Print |
| Ctrl+T | New page |
| Ctrl+PgUp / Ctrl+PgDown | Previous / next page |
| Mouse wheel | Zoom |
| Middle button, or Space + drag | Pan |
| Shift while moving or resizing | Finer steps than the grid, at every zoom (5 mm → 1.25 mm → 0.31 mm → 0.06 mm) |

The symbol and project file formats are described in [docs/symbols.md](docs/symbols.md).
