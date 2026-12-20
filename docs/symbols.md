# Symbols and projects

## Symbol libraries

Symbols are kept in **libraries** that you create and name yourself in the Symbols panel:

- **New…** creates a library, **Rename…** renames the one shown, **Delete** removes it
  together with all of its symbols.
- The dropdown at the top switches between libraries. The list below shows the symbols of
  the chosen library; the search box filters it by name (and by folder name).
- **Folders** keep a library tidy (e.g. Resistors, Contacts): **New folder…** makes one.
  Folders are listed first; click a folder to open or close it. Move a symbol into a folder
  by dragging it there, or with right click → **Move to folder**. Right-click a folder to
  rename or delete it, or to make a **New subfolder…** in it (up to 3 levels deep).
  Deleting a folder deletes its subfolders and symbols, after asking.
- To make a symbol, select the lines and text on the drawing and click **Save as symbol…**.
  Give it a name and choose a library (typing a new library name creates that library) and,
  if you like, a folder (typing a new folder name creates that folder).
- **Import…** adds symbol files (.json) to the chosen library. Importing never overwrites a
  symbol: if the name is taken, "(2)" is added to it.
- Right-click a symbol for **Rename…** (or press F2), **Export…** and **Delete**.
- **Explode symbol** turns a placed symbol back into lines and text, so it can be edited and
  saved again.

There are no built-in symbols: every library is yours.

### Where the files are

Each library is a folder, and each symbol is a JSON file in that folder. The folder name is
the library name. A folder of the library is a subfolder (up to 3 levels deep). A symbol name is
unique in its whole library, whatever folder it is in, so drawings find their symbols again
after they are moved between folders. **Open folder** in the panel opens the chosen library's folder. On Linux the
libraries are usually in `~/.local/share/OhmPlan/libraries`.

A library or folder name cannot start with a dot or contain any of `/ \ : * ? " < > |`.

## Symbol file format

```json
{
  "format": "ohmplan-symbol",
  "version": 1,
  "name": "Resistor",
  "items": [
    {"type": "line", "p1": [-40, 0], "p2": [-20, 0],
     "color": "#1a1a1a", "width": 2, "dash": "solid"},
    {"type": "circle", "c": [0, 0], "r": 20,
     "color": "#1a1a1a", "width": 2, "dash": "solid"},
    {"type": "semicircle", "p1": [-20, 0], "p2": [20, 0],
     "color": "#1a1a1a", "width": 2, "dash": "solid"},
    {"type": "curve", "p": [[-10, 0], [-7, -9], [7, 9], [10, 0]],
     "color": "#1a1a1a", "width": 2, "dash": "solid"},
    {"type": "fill", "polys": [[[0, 0], [20, 0], [20, 20], [0, 20]]], "color": "#d93025"},
    {"type": "text", "text": "R", "x": 0, "y": -20, "angle": 0, "size": 20,
     "color": "#1a1a1a"}
  ]
}
```

- Coordinates are in scene units: **1 mm = 4 units**; the main grid is 5 mm = 20.
- Point (0, 0) is the symbol's **insertion point**: the mouse holds the symbol by it when
  placing, and the symbol rotates around it. When saved from the program it is the middle of
  the selection, snapped to the grid.
- `line`: `p1`, `p2` (required); `color` (`#rrggbb`), `width`, `dash`
  (`solid`, `dashed`, `dotted`, `striped`, `dashed2`, `dotted2`), `color2` (the second
  color: the stripes of `striped`, the gaps between the dashes of `dashed2` and between the
  dots of `dotted2`).
- `circle`: `c` (center), `r` (radius), and the same style fields as a line. (The Circle tool
  now makes `ellipse` elements; `circle` still works in files and symbols.)
- `semicircle`: `p1`, `p2` = the ends of the diameter (must be different), and the same style
  fields as a line. Only the arc is drawn, not the diameter. The arc is on the left of the
  direction `p1` → `p2`: for `p1` = [-20, 0] and `p2` = [20, 0] the arc goes up (like a dome);
  with the points swapped it goes down. Made by the Half circle tool (H).
- `ellipse`: `p` = the 4 corners of the box the circle or oval fits in, in order, and the
  same style fields as a line. Made by the Circle tool (K; Shift = perfect circle).
- `circle`, `ellipse` and `rect` may have `fill` (a color like `"#d93025"`): the inside is
  filled with it. Set it with F, remove it with Shift+F.
- `triangle`, `diamond`, `hexagon`: like `rect` (`p` = the 4 corners of the box the shape
  fits in; optional `fill`).
- `cross`: an X, the two diagonals of its box; like `rect` (`p` = the 4 corners) but it has
  no inside, so no `fill`.
- `halfellipse`: the upper half of an oval that fills its box (`p` = the 4 corners, like
  `rect`): from the bottom left corner up to the middle of the top side and down to the
  bottom right corner. The bottom side stays open, so it has no `fill`. Unlike
  `semicircle`, its width and height can differ.
- `arc`: part of a circle or oval. `p` = the 4 corners of the box of the whole circle (like
  `ellipse`), `start` = where the arc begins and `span` = how far it goes, in degrees
  (counterclockwise from the right side of the box; a negative `span` goes clockwise, at
  most ±360). Plus the line style; no `fill`.
- `arrow`: like `line` (`p1`, `p2`, style); the arrowhead is at `p2`. Its size depends only on
  the line width (2.5 mm + 2 × width: 3 mm for a 0.25 mm line, the default), not on the arrow's length.
- `rect`: `p` = its 4 corners in order (a rectangle or square, outline only), and the same
  style fields as a line. Made by the Rectangle tool (Q; Shift = square).
- `curve`: `p` = exactly 4 points of a cubic Bézier curve (start, two control points, end), and
  the same style fields as a line. The Wave tool makes an "S" line (the ~ sign).
- `fill`: `polys` = a list of polygons (outer edge and holes, each with at least 3 points) and
  `color`. Made by the Fill tool; drawn below the lines. Optional `edge`: `"center"` when
  the polygons' edge lies on the middle of the lines around them (fills made now; they stay
  hidden under the lines when the drawing is resized), `"inside"` (the default, older
  fills) when it lies a little inside the lines.
- `dot`: `c` (center), `color` and optional `r` (radius; without it 3.2 = a dot 1.6 mm across):
  a filled connection dot; resize it with the selection handles. Made by the
  Dot tool (D).
- `text`: `text`, `x`, `y` (middle of the text) are required; `angle` (degrees, clockwise),
  `size` (line height in scene units, 4 = 1 mm; new text is 14 = 3.5 mm), `color`.
- Broken files are skipped (the reason is shown in the status bar). Size limits (up to 5000
  elements, text up to 1000 characters) protect against broken files.
- Older symbol files may have a `category` field; it is ignored.

## Project files (.cep)

A project is a set of named pages (papers). **File → Save** writes it to a `.cep` file, which
is JSON:

```json
{
  "format": "ohmplan-project",
  "version": 1,
  "pages": [
    {"name": "Power supply", "items": [
      {"type": "line", "p1": [100, 100], "p2": [300, 100]},
      {"type": "symbol", "name": "Resistor", "library": "Basic",
       "x": 200, "y": 120, "angle": 90, "scale": 1, "items": [ ... ]}
    ]},
    {"name": "Wiring", "items": []}
  ]
}
```

Page elements are the same as in symbol files, plus placed symbols (`"type": "symbol"`). A
placed symbol carries a copy of its drawing (`items`), so a project always opens the same way,
even after the symbol was changed or deleted from its library. A mirrored symbol has `"mirror": true`: it is
mirrored left-right first, then turned by `angle`.
