# To-Do: help is welcome!

OhmPlan is made by one person, an apprentice electrician in Germany, in their free time. I know the
German symbols, but not the ones used in the rest of the world. **If you know them, please help.**
You do not have to be a programmer.

These are plans and ideas, not promises. Is something missing, or do you want to take one on?
[Open an issue](https://github.com/Vagonas1/OhmPlan/issues) so nobody does the same work twice.

## 1. Symbols from around the world

*No programming needed.* OhmPlan can come with several libraries, one for each country or standard.
So far there is only **Elektrotechnik**, with German names.

- [ ] USA and Canada (ANSI / IEEE 315, and the ladder diagram style of industry)
- [ ] United Kingdom and Ireland
- [ ] France, Italy, Spain, Poland, the Balkans…: installation plan symbols and the usual names
- [ ] Australia and New Zealand
- [ ] Japan, China, India and other countries
- [ ] English names for the symbols that are already there

Missing in the German library (the long list is in
[symbol-checkliste.md](docs/symbol-checkliste.md)):

- [ ] Coils of contactors and relays (Schützspule, Relaisspule)
- [ ] Motors (one phase, three phase, star, delta)
- [ ] Push buttons with a break contact (Taster, Öffner)
- [ ] Changeover contacts (Wechsler)
- [ ] Transformers, meters, terminals

### How to send symbols

1. Draw the symbol in OhmPlan with lines and shapes. Select it and click **Save as symbol…** to save
   it in a library of your own, e.g. "ANSI".
2. Click **Open folder** in the Symbols panel and pack the library's folder into a zip file.
3. [Open an issue](https://github.com/Vagonas1/OhmPlan/issues/new), drop the zip file into it, and
   write which country or standard the symbols belong to.

If you know Git, a pull request is even better: put the library's folder into
`src/ohmplan/resources/libraries/`.

**Please draw the symbols yourself.** Do not copy files or pictures from other programs, websites or
standards: they usually belong to somebody. What you send is published under the
[MIT License](LICENSE), like the rest of OhmPlan.

A good symbol has its connection points on the 5 mm grid and lines 0.25 mm thick, like the library that
is already there.

## 2. Languages

*No programming needed for the texts.*

- [x] English
- [x] German
- [ ] Your language: copy [de.json](src/ohmplan/resources/languages/de.json) and change the texts on
  the right side. Leave the `&` signs and the words in `{ }` as they are. Send the file in an issue.

## 3. Easier to use

- [ ] Open a drawing with a double click on its `.cep` file
- [ ] A list of the last opened drawings
- [ ] A short tour at the first start
- [ ] Favourite and recently used symbols at the top of the panel
- [ ] A "Space evenly" button for selected symbols
- [ ] Align selected symbols with one click
- [ ] Your own keyboard shortcuts
- [ ] A dark look

## 4. Electrical features

- [ ] Contact numbers (13/14, 21/22) that belong to the symbol
- [ ] Number symbols automatically (-F1, -F2, -F3)
- [ ] Wires that stay connected when a symbol is moved
- [ ] Show wires that end in the air
- [ ] Show where the contacts of a contactor are (cross references between pages)
- [ ] A parts list from the names and values in the drawing
- [ ] A terminal plan and a cable list

## 5. Drawing and pages

- [ ] Save a page as PDF, PNG or SVG with one click
- [ ] Other paper sizes (A3, Letter) and upright pages
- [ ] Walls that join by themselves, doors and windows for installation plans
- [ ] Templates for new projects

## 6. Problems to solve

- [ ] The grid dots look uneven on some Windows computers
- [ ] Try OhmPlan on a real Mac: the menu bar works differently there
- [ ] Try the `.rpm` and `.tar.gz` packages on more Linux systems
- [ ] Renaming a symbol sometimes adds "-2" to the name of its file

---

New to the code? The section "For developers" in the [README](README.md) shows how to start and test
OhmPlan, and [docs/symbols.md](docs/symbols.md) describes the file formats.
