# OhmPlan guide

Everything OhmPlan can do, and all keyboard shortcuts. Back to the [front page](../README.md).

## Drawing
- Lines, circles, ellipses, half circles, half ellipses (any width and height), arcs (any part of a circle, e.g. door swings),
  rectangles, triangles, diamonds, hexagons, X shapes,
  waves, arrows, connection dots, text and fills, all on a grid (2.5 mm steps,
  finer when you zoom in). The Shapes button lists
  them all.
- The pen follows an L-shaped path to points that are not in line. Lines that overlap or
  continue each other with the same look are merged into one.
- Line thickness, line shape (solid, dashed, dotted, two-color stripes, dashes or dots) and
  color in a panel next to the drawing, for new lines and for the selection.
- Dashes and dots fit the line: it always starts and ends with a whole dash, however short it
  is, and corners are closed. Continue a dashed line and its dashes are spaced anew. Set the
  length of the dashes and the gaps in the panel (in steps of 0.25 mm).
- Everything stays on the paper: lines and shapes stop at its edge.

## Editing
- Selected elements get handles: the corners resize, the sides stretch. Click the selection
  again to rotate it.
- Guides while you place, paste or move something: they show the distance to its neighbours
  in mm and snap it to equal distances and into line with them, measured from wire to wire.
  Hold Shift to switch them off.
- The ends of symbols and wires snap together: bring the end of a symbol near the end of another
  one or near a wire, and it goes exactly there, whatever size the symbols have. Green rings
  show the connected ends. The pen and connection dots stay on the grid, but also reach
  ends and wires that are off it (when the mouse is nearer to them than to a grid point). Hold Shift to switch it
  off; Options → Drawing switches it off for good.
- Move a symbol and the wires at its ends stay connected. Level and upright wires stay so:
  corners move along, a wire slides along the wire it starts from (with its dot), and a wire
  between two symbols gets a step in the middle. Move it back and the step is gone. Steps keep
  clear of wires they are not connected to, unless you put the symbol right on such a wire. Hold Ctrl
  while moving to leave the wires behind; Options → Drawing switches it off for good.
- Explode a rectangle, triangle, diamond, hexagon or X into separate lines, to change one side
  on its own, e.g. a wall of a room.
- Turn (R) and mirror (M, Shift+M) the selection, or a symbol or copy while you place it.
  Text always stays readable.
- Copy and paste across pages: the copy follows the mouse until you click.
- Undo and redo for every step.

## Symbol libraries
- Keep your own symbols in named libraries, sorted into folders and subfolders (up to 3
  levels deep). The built-in library **Elektrotechnik** comes with OhmPlan.
- A placed symbol gets its name at once: its letter and the lowest number that is still free in
  the project (E1, E2, M1…). Copies get a new number; a symbol you cut and paste keeps its own.
  Change a name in the panel on the right.
- Contacts of relays and contactors have no letter, because they are named like their coil: type
  the name in the panel.
- Contacts, coils, contactors, three-pole switches and motors have numbers at their ends
  (13/14, 11/12, A1/A2, 95/96, 1 to 6, U V W). Change them in the panel under **Contact numbers** (empty:
  none) or drag them on the drawing. A second contact named K1 gets the next free
  numbers: 23/24 or 21/22, a main contact 3/4. Options → Drawing: new symbols without numbers.
- Under the name of a coil stands where its contacts are, on any page: **13/14 → 2 / C4** is page 2,
  column C, row 4 of the frame; without a page number it is the same page. Only contacts
  with numbers are listed. Options → Drawing switches it off.
- Give your own symbols a letter when you save them, or later: right-click the symbol in the
  Symbols panel → **Letter…**. Options → Drawing: names as E1 or -E1, or no automatic names.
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

## Hints
- The bar at the bottom shows which keys and clicks work right now. It changes with the tool, the
  selection and what you are doing, and a key you hold lights up. Options → Drawing switches it off.

## Pages, printing and PDF
- A project has several pages: add, rename, reorder and delete them with the tabs under the
  drawing.
- A frame with coordinates (A–H across, 1–8 down, so "look at D6" points to one spot) and a
  title block: company, project, drawn by, date and the page number, which counts by
  itself. Switch fields off or add your own (Checked by, Revision…).
- Save and open projects (`.cep` files), and print one page or all of them.
- File → **Save as PDF** makes one file with all pages; **Save page as picture** saves the page you see
  as PNG or JPG (300 dpi).
- Save, print and parts list also have a button at the top left.
- File → **Parts list** counts the symbols on all pages. Equal symbols with equal values are one line,
  and different symbols with the same name (the coil and the contacts of K1) are one part. Copy it, or
  save it as a table (CSV) for Excel or LibreOffice.
- Help → **Open example** shows finished drawings. They open as new projects, so you can try everything.
- A safety copy of unsaved work is made every few minutes and offered after a crash.

## Options
- **Language:** English or German (Options → General), used from the next start. All German
  texts are in [de.json](../src/ohmplan/resources/languages/de.json).
- **Options** in the top bar sets the look of new elements, the grid (hidden, dots or lines), crosshair
  and guides, the mouse wheel, your name and company for new title blocks, and autosave. Every tab
  has a "Back to usual" button.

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
| Shift while moving or resizing | Finer steps than the grid, at every zoom (2.5 mm → 0.63 mm, zoomed in 1.25 mm → 0.31 mm and 0.31 mm → 0.06 mm) |
| Ctrl while moving a symbol | Its wires stay where they are |

### Project and view

| Key | Action |
| --- | --- |
| S | Show/hide the Symbols panel (closed when the program starts) |
| Ctrl+N / Ctrl+O / Ctrl+S | New, open, save project |
| Ctrl+P | Print |
| Ctrl+E | Save all pages as PDF |
| Ctrl+Shift+E | Save the page as picture |
| Ctrl+, | Options |
| Ctrl+T | New page |
| Ctrl+PgUp / Ctrl+PgDown | Previous / next page |
| Mouse wheel | Zoom |
| Middle button, or Space + drag | Pan |
