<div align="center">

<img src="packaging/icon/ohmplan.svg" width="110" alt="OhmPlan icon">

# OhmPlan

**A simple, open-source editor for electrical schematics.**<br>
Easy to learn, fast to work with, free for everyone.

[![Latest version](https://img.shields.io/github/v/release/Vagonas1/OhmPlan?label=version&color=1a73e8)](https://github.com/Vagonas1/OhmPlan/releases/latest)
[![Tests](https://github.com/Vagonas1/OhmPlan/actions/workflows/tests.yml/badge.svg)](https://github.com/Vagonas1/OhmPlan/actions/workflows/tests.yml)
[![MIT license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
![Windows, macOS, Linux](https://img.shields.io/badge/Windows%20%7C%20macOS%20%7C%20Linux-555)

[**Website (Deutsch)**](https://vagonas1.github.io/OhmPlan/) ·
[**Download**](https://github.com/Vagonas1/OhmPlan/releases/latest) ·
[Guide](docs/guide.md) ·
[What is new](CHANGELOG.md) ·
[To-Do: help wanted](TODO.md) ·
[Report a problem](https://github.com/Vagonas1/OhmPlan/issues)

<img src="docs/images/unterverteilung.png" alt="Single-line diagram of a flat's distribution board in OhmPlan, with the symbol library on the left">

</div>

OhmPlan is for everyone who draws electrical plans and finds the big programs overwhelming:
apprentices, electricians, hobbyists. Pick a symbol, click to place it, connect it with the pen, and
print a clean page with a frame and title block.

## What it does

- **Symbols included:** almost 200 symbols for installation plans, circuit diagrams and
  electronics, named in German and sorted into folders. Draw your own and save them in your own
  libraries.
- **Fast drawing:** a pen that snaps to the grid, shapes, text, fills and connection dots. Most
  tools have a one-letter key.
- **Everything lines up:** guides show the distance to the neighbours and snap to equal spacing.
- **Names and values:** symbols are numbered automatically (F1, F2, F3), and you add values
  (16 A, 30 mA), shown next to them.
- **Contacts and coils:** contact numbers (13/14, A1/A2), and next to every coil where its
  contacts are, on any page.
- **Pages, printing and PDF:** several pages in one project, a frame with coordinates (A–H, 1–8) and a
  title block with your own fields. Save them as PDF or picture, and get a parts list.
- **Nothing gets lost:** undo for every step, and a safety copy of unsaved work after a crash.
- **English and German**, chosen in the options.

The [guide](docs/guide.md) explains everything in detail.

## Examples

<table>
<tr>
<td width="50%"><img src="docs/images/schuetzschaltung.png" alt="Main and control circuit of a heater with a contactor, with contact numbers and the panel of the coil"></td>
<td width="50%"><img src="docs/images/stueckliste.png" alt="The parts list of the contactor circuit: quantity, part, values and names"></td>
</tr>
<tr>
<td><b>Contactor circuit:</b> a heater switched by a contactor that holds itself on. Next to the coil
K1 you see where its contacts are: 13/14 in field F5</td>
<td><b>Parts list:</b> everything needed for the same circuit, counted with one click</td>
</tr>
<tr>
<td><img src="docs/images/daemmerungsschalter.png" alt="Twilight switch with a transistor and an LED, in the German program with the grid shown"></td>
<td><a href="https://vagonas1.github.io/OhmPlan/#video"><img src="docs/images/video.png" alt="Video: a small contactor circuit is drawn in OhmPlan"></a></td>
</tr>
<tr>
<td><b>Electronics:</b> a twilight switch with a transistor, in the German program with the grid
shown</td>
<td><b>Video:</b> <a href="https://vagonas1.github.io/OhmPlan/#video">watch OhmPlan at work</a> for
about a minute (German, with calm music)</td>
</tr>
</table>

Open these drawings in OhmPlan: [distribution board](src/ohmplan/resources/examples/unterverteilung.cep),
[contactor circuit](src/ohmplan/resources/examples/schuetzschaltung.cep),
[twilight switch](src/ohmplan/resources/examples/daemmerungsschalter.cep). They show what OhmPlan can draw; they are
not plans to build from.

## Install

Download the file for your system from the
[latest version](https://github.com/Vagonas1/OhmPlan/releases/latest). Everything OhmPlan needs is
inside.

| System | File |
| --- | --- |
| Windows 10 and 11 | `…-windows-setup.exe` |
| macOS (M1 and newer) | `…-mac-apple-silicon.dmg`: drag OhmPlan into Applications |
| macOS (Intel) | `…-mac-intel.dmg`: drag OhmPlan into Applications |
| Ubuntu, Debian, Linux Mint | `…_amd64.deb`: `sudo apt install ./ohmplan_*.deb` |
| Fedora, openSUSE | `….x86_64.rpm` |
| Other Linux | `…-linux-x86_64.tar.gz`: unpack it and start `OhmPlan/ohmplan` |

> [!NOTE]
> The files are not signed (that costs money every year), so Windows and macOS warn at the first
> start. Windows: **More info → Run anyway**. macOS: **System Settings → Privacy & Security → Open
> Anyway**.

<details>
<summary><b>Run it from the source code</b></summary>

You need Python 3.10 or newer and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/Vagonas1/OhmPlan.git
cd OhmPlan
uv sync
uv run ohmplan
```

To update later, run `git pull` in the OhmPlan folder and start it again. **Help → About OhmPlan**
shows the version you have.

</details>

## First steps

1. Press **S** to open the symbols and click one. Click on the page to place it; **R** turns it.
2. Press **W** for the pen and click from point to point. Right click or **Esc** stops the line.
3. Press **D** to set a connection dot where wires branch.
4. Click a symbol to type its name and values in the panel on the right.
5. **Ctrl+S** saves the project, **Ctrl+P** prints it, **Ctrl+E** makes a PDF.

All keys are listed in the [guide](docs/guide.md#keyboard-shortcuts).

## Take part

OhmPlan is still young, and one person cannot know the symbols of the whole world. **Help is
welcome, also without programming:** draw the symbols of your country, translate OhmPlan, or tell us
what would make it easier to use. The [To-Do list](TODO.md) shows what is missing and how to send it.

If something does not work, please [open an issue](https://github.com/Vagonas1/OhmPlan/issues).

<details>
<summary><b>For developers</b></summary>

```bash
uv run pytest          # run the tests
uv run ruff check .    # lint
uv run ruff format .   # format
```

OhmPlan is written in Python with PySide6 (Qt 6). A port to C++/Qt 6 may follow once the features
are complete. The tests run on Windows, Linux and macOS after every push. The installers are built
by GitHub ([packages.yml](.github/workflows/packages.yml)) for every version tag; the files for that
are in [packaging](packaging).

Symbols and projects are plain JSON files, described in [docs/symbols.md](docs/symbols.md).

</details>

## License

Made by Emrah Kovačević. Free software under the [MIT License](LICENSE).
