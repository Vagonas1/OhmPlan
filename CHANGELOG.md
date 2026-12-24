# What's new in OhmPlan

The version you have is shown under **Help → About OhmPlan**.

## 0.5.0

- **Save as PDF** (Ctrl+E): all pages in one file. **Save page as picture** (Ctrl+Shift+E): the page
  you see, as PNG or JPG. Both are in the File menu.
- **Contact numbers:** contacts, coils, contactors, three-pole switches and motors get their numbers when
  you place them: 13/14, 11/12, A1/A2, 95/96, 1 to 6, U V W. Change them in the panel on the right, or
  drag them. Name a second contact K1 and it gets the next free numbers (23/24; main contacts of a
  contactor: 1/2, 3/4, 5/6). They can be
  switched off under Options → Drawing.
- **Where are the contacts?** Under the name of a coil K1 stands where its contacts are:
  "13/14 → 2 / C4" means page 2, column C, row 4. It keeps itself up to date.
- **Parts list** (File menu): counts the symbols of all pages with their values and names, to copy or to
  save for Excel or LibreOffice.
- **Three-phase symbols line up:** contactor, switches, motor protection, fuse, motors and generator now
  all have their poles 10 mm apart and on the grid, so the wires between them are straight. Symbols you
  have already placed keep their old shape; place them again to get the new one.
- **Three new buttons** at the top left: save, print and parts list.
- **Examples** (Help menu): three finished drawings to look at and to try things out. The contactor
  circuit shows the contact numbers and where the contacts of its coil are.
- Drawings you already have look the same as before; new symbols have the numbers.
- Fixed: a name or value typed in the panel is saved even if you did not press Enter before Ctrl+S or
  before closing the window.
- Fixed: undo after deleting or exploding puts things back under what covered them, no longer on top.
- Fixed: the panel shows the right name after undo, and a damaged file always gets a message.
- Moving many symbols at once is much faster.
- **Finer steps when zoomed out:** drawing, moving and resizing now go in 2.5 mm steps when the
  whole page is visible, and in 1.25 mm steps as soon as you zoom in a little (before: 5 mm).
  With Shift the steps are even finer. The grid you see stays the same.

## 0.4.6

- **Wires stay apart:** move a connected symbol in any direction and its wires no longer end up on
  top of each other or on other wires, where they looked connected (unless you
  put the symbol right on such a wire). The steps of three poles
  arrange themselves again while you move. A wire that is moved past a connection dot slides
  along the line and gets its own dot.
- Wires now snap to every end of these symbols, too: Dreipolige Motorschutzsicherung, Dreipoliger
  Motorschutzschalter mit Unterspannungsauslöser, Dreifach- and Zweifach-Schutzkontaktsteckdose,
  Triac, the gates of the thyristors, Kondensator veränderbar, Infrarotstrahler, Leitung nach
  oben/unten and some more. Places where nothing should be connected no longer snap.
- Optokoppler: the two wires of the transistor are no longer joined, so both can be connected.

## 0.4.5

- **Hints at the bottom:** the bar under the drawing always shows which keys and clicks work right
  now, for example **Ctrl** to disconnect a symbol from its wires while you move it. A key you
  hold lights up. Switch it off under Options → Drawing.
- Ctrl can be held before you start to move a symbol, and Shift and Ctrl take effect at once, not
  only when the mouse moves on.
- The page tabs sit in the middle under the drawing.

## 0.4.0

- **Wires stay connected:** move a symbol and the wires at its ends follow. They stay level and
  upright: corners move along, wires slide along the wire they start from, and a wire between
  two symbols gets a step. Hold Ctrl while moving to leave the wires behind, or switch it off
  under Options → Drawing.
- **Automatic names:** a placed symbol gets its letter and the next free number at once: E1, E2,
  M1… Numbers are counted over all pages, and copies get a new number. The symbols in
  Elektrotechnik have their letters; give your own a letter when you save them, or later with
  right click → Letter…. Options → Drawing: write names as E1 or -E1, or switch them off.
- **Symbols snap together:** the ends of a symbol snap to the ends of other symbols and to wires
  while you place, paste or move it, also when they were scaled and are no longer on the grid.
  Green rings show where it is connected. The pen, connection dots and the ends of a line
  stay on the grid as before, but also reach ends and wires that are off the grid. Hold Shift
  to switch it off for a moment, or switch it off under Options → Drawing.

## 0.3.0

- **German:** OhmPlan speaks English and German. It starts in the language of the system; choose
  another one under Options → General.
- **86 new symbols:** Schutzschalter, Schütze and Relais, Motoren, Transformatoren and Umrichter,
  Messgeräte, Signalgeräte, Halbleiter, symbols for installation plans, delayed contacts and more.
- **Options** (in the top bar, Ctrl+,): thickness, color and text size of new elements; the grid as dots,
  lines or hidden; crosshair and guides on or off; direction and speed of the mouse wheel; your
  company and name for the title block of new projects. "Back to usual" resets a tab.
- **The grid is hidden** at the start; drawing still snaps to it. Show it as dots or lines under
  Options → Drawing.
- **Autosave:** a safety copy of unsaved work every 5 minutes, offered after a crash. Your own
  file only changes when you save.

## 0.2.0

- **Installers** for Windows and macOS, and packages for Linux (.deb, .rpm, .tar.gz): no terminal
  and no Python needed.
- **A program icon:** a blue schematic with a bolt.
- **Help → About OhmPlan** shows who made it.

## 0.1.0

The first numbered version. OhmPlan can already draw, edit, save and print complete plans:

- **Drawing:** a pen for wires, many shapes, connection dots, text and fills on a 5 mm grid, with
  line thickness, line shape and color in a panel.
- **Dashed lines** that always fit the line, with your own dash length and gap.
- **Guides** that show distances in mm and snap to equal spacing, measured from wire to wire.
- **Editing:** resize, turn, mirror, copy and paste across pages, undo and redo, and explode
  shapes into single lines.
- **Symbols:** the built-in library Elektrotechnik with 113 symbols, and your own libraries
  with folders. Placed symbols have a name and values.
- **Pages:** several pages per project, a frame with coordinates, a title block and printing.
