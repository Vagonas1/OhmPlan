"""Draws the DIN EN 60617 symbols of the built-in libraries and saves them into a symbol
library folder.

Every symbol is described here in code, so the whole set follows the same rules and can be
corrected or resized in one place:

- 1 mm = 4 units; the grid is 5 mm = 20 units.
- One line width for every symbol: W = 0.25 mm.
- Installationspläne: drawn as in the book; the insertion point (0, 0) is where the wire
  connects (the middle of a switch or lamp circle, the end of a socket's stem) and is on
  the grid.
- Stromlaufpläne: drawn vertically (current from top to bottom); every connection end is on
  the grid, contacts are 10 mm long (from y = -20 to y = 20) and the poles of a device are
  5 mm apart, so wires drawn on the grid meet them.

Run:  uv run python tools/din_symbols.py [LIBRARIES_FOLDER]
(default: the program's own libraries folder). Symbols of these sets are replaced; a symbol
of the same name that the user keeps in another folder is never touched.
"""

from __future__ import annotations

import itertools
import json
import math
import sys
from pathlib import Path

INK = "#1a1a1a"
W = 1.0  # line width: 0.25 mm
TEXT = 8.0  # text height: 2 mm
SMALL = 6.0  # small text (terminal numbers, IP44...): 1.5 mm


# ---------------------------------------------------------------- drawing helpers
def _r(v: float) -> float:
    return round(v, 3)


def _pts(pts):
    return [[_r(x), _r(y)] for x, y in pts]


def line(x1, y1, x2, y2, dash="solid"):
    return {"type": "line", "p1": [_r(x1), _r(y1)], "p2": [_r(x2), _r(y2)],
            "color": INK, "width": W, "dash": dash}  # fmt: skip


def dashed(x1, y1, x2, y2, on=3.0, off=2.0):
    """A mechanical link: short dashes (0.75 mm, gaps 0.5 mm) drawn as single lines, as
    the program's own dashed lines are too long for links of a few millimeters."""
    length = math.hypot(x2 - x1, y2 - y1)
    n = max(1, round((length + off) / (on + off)))
    step = (length + off) / n
    ux, uy = (x2 - x1) / length, (y2 - y1) / length
    out = []
    for i in range(n):
        a, b = i * step, i * step + step - off
        out.append(line(x1 + ux * a, y1 + uy * a, x1 + ux * b, y1 + uy * b))
    return out


def poly(*pts):
    """A chain of lines through the points."""
    return [line(*a, *b) for a, b in itertools.pairwise(pts)]


def circle(cx, cy, r, dash="solid"):
    return {"type": "circle", "c": [_r(cx), _r(cy)], "r": _r(r),
            "color": INK, "width": W, "dash": dash}  # fmt: skip


def arc(x1, y1, x2, y2):
    """Half circle over the diameter (x1, y1)-(x2, y2), on the left of that direction:
    left to right → the arc is above, right to left → below."""
    return {"type": "semicircle", "p1": [_r(x1), _r(y1)], "p2": [_r(x2), _r(y2)],
            "color": INK, "width": W, "dash": "solid"}  # fmt: skip


def _box(kind, x1, y1, x2, y2, fill=None):
    d = {"type": kind, "p": _pts([(x1, y1), (x2, y1), (x2, y2), (x1, y2)]),
         "color": INK, "width": W, "dash": "solid"}  # fmt: skip
    if fill:
        d["fill"] = fill
    return d


def rect(x1, y1, x2, y2, fill=None):
    return _box("rect", x1, y1, x2, y2, fill)


def diamond(cx, cy, half):
    return _box("diamond", cx - half, cy - half, cx + half, cy + half)


def cross(cx, cy, half):
    return [line(cx - half, cy - half, cx + half, cy + half),
            line(cx - half, cy + half, cx + half, cy - half)]  # fmt: skip


def dot(cx, cy, r=1.6):
    return {"type": "dot", "c": [_r(cx), _r(cy)], "r": r, "color": INK}


def fill(*pts):
    return {"type": "fill", "polys": [_pts(pts)], "color": INK, "edge": "center"}


def text(s, x, y, size=TEXT):
    return {"type": "text", "text": s, "x": _r(x), "y": _r(y), "angle": 0, "size": size,
            "color": INK}  # fmt: skip


def head(tip, direction, length=4.0, half=1.8):
    """A filled arrowhead with its point at `tip`, pointing along `direction`."""
    dx, dy = direction
    bx, by = tip[0] - dx * length, tip[1] - dy * length
    return fill(tip, (bx - dy * half, by + dx * half), (bx + dy * half, by - dx * half))


def unit(angle_deg):
    """Direction for an angle in degrees, counterclockwise from the right (screen y is
    downward)."""
    a = math.radians(angle_deg)
    return math.cos(a), -math.sin(a)


def shifted(items, dx, dy=0.0):
    """A copy of the items moved by (dx, dy)."""
    out = []
    for it in items:
        it = dict(it)
        for k in ("p1", "p2", "c"):
            if k in it:
                it[k] = [_r(it[k][0] + dx), _r(it[k][1] + dy)]
        if "p" in it:
            it["p"] = _pts((x + dx, y + dy) for x, y in it["p"])
        if "polys" in it:
            it["polys"] = [_pts((x + dx, y + dy) for x, y in pg) for pg in it["polys"]]
        if "x" in it:
            it["x"], it["y"] = _r(it["x"] + dx), _r(it["y"] + dy)
        out.append(it)
    return out


# ================================================================ Installationspläne
R_SW = 5.0  # switch circle: 2.5 mm across
LEVER = 16.0  # switch lever beyond the circle
TICK = 5.0  # the short stroke at the end of a lever
R_LAMP = 7.0  # lamp circle


def lever(angle, ticks=1, c=(0.0, 0.0), r=R_SW, length=LEVER):
    """A switch lever out of the circle with `ticks` short strokes at its end. The strokes
    turn away from the middle (to the right on a lever to the right, to the left on a
    lever to the left), as in DIN EN 60617-11."""
    dx, dy = unit(angle)
    sx, sy = c[0] + dx * r, c[1] + dy * r
    ex, ey = c[0] + dx * (r + length), c[1] + dy * (r + length)
    tx, ty = -dy, dx  # the lever turned by 90°
    if (tx > 0) != (dx > 0):
        tx, ty = -tx, -ty
    out = [line(sx, sy, ex, ey)]
    for i in range(ticks):
        bx, by = ex - dx * 3.5 * i, ey - dy * 3.5 * i
        out.append(line(bx, by, bx + tx * TICK, by + ty * TICK))
    return out


def switch(*levers):
    out = [circle(0, 0, R_SW)]
    for lv in levers:
        out += lv
    return out


def dimmer():
    """Ausschalter with the sign for "adjustable": a thin wedge low across the lever,
    pointing to the left, just above the circle."""
    return switch(lever(60)) + poly((1, -9), (16, -13), (16, -8.5), (1, -9))  # as fixed by the user


def serienschalter():
    """Two short, steep levers in a V (as fixed by the user; the same symbol as the
    Gruppenschalter, which is therefore not drawn separately)."""
    out = [circle(0, 0, R_SW)]
    for side in (1, -1):
        start, end = (2.46 * side, -4.489), (6.75 * side, -14.0)
        dx, dy = end[0] - start[0], end[1] - start[1]
        n = math.hypot(dx, dy)
        tick = (-dy / n * TICK * side, dx / n * TICK * side)
        out += [line(*start, *end), line(*end, end[0] + tick[0], end[1] + tick[1])]
    return out


def sensor(cx, cy):
    """The sign for actuation by approach or touch: a bar, a triangle, a diamond."""
    return [line(cx - 9, cy - 4, cx - 9, cy + 4), *poly((cx - 9, cy), (cx - 5, cy - 4),
            (cx - 5, cy + 4), (cx - 9, cy)), diamond(cx, cy, 5.0),
            line(cx, cy - 5, cx, cy + 5)]  # fmt: skip


def sensorschalter():
    return switch(lever(45)) + [line(-R_SW, 0, -R_SW - 4, 0)] + sensor(-R_SW - 9, 0)


def pir():
    return (switch(lever(45, 0)) + [line(-R_SW, 0, -R_SW - 4, 0)] + sensor(-R_SW - 9, 0)
            + [text("PIR", -2, -14, SMALL)])  # fmt: skip


def taster(inner=None):
    out = [circle(0, 0, R_SW + 2), circle(0, 0, R_SW - 1.5)]
    if inner == "x":
        out = [circle(0, 0, R_SW + 2)] + [circle(0, 0, R_SW - 0.5)] + cross(0, 0, 2.3)
    return out


def jalousietaster():
    x = R_SW + 5
    return taster() + [head((x, -6), (0, -1), 3.5, 1.8), head((x, 6), (0, 1), 3.5, 1.8)]


def bewegungsmelder_wand():
    """A "<" closed by an arc, with three arrowheads coming back to it."""
    out = poly((8, -8), (-10, 0), (8, 8)) + [arc(8, 8, 8, -8)]
    for y in (-6, 0, 6):
        out.append(head((18 + abs(y) * -0.2, y), (-1, 0), 3.5, 1.8))
    return out


def bewegungsmelder_decke():
    out = [circle(0, 0, R_SW + 1)]
    for a in (0, 45, 90, 135):
        d = unit(a)
        out.append(line(-d[0] * 10, -d[1] * 10, d[0] * 10, d[1] * 10))
    return out


# sockets: the stem comes from the wall at the top (0, 0), the cup hangs below it
STEM = 8.0
CUP = 7.0


def cup(cx=0.0):
    """The socket cup: a half circle, open toward the bottom, its top at the stem."""
    return arc(cx - CUP, STEM + CUP, cx + CUP, STEM + CUP)


def steckdose():
    return [line(0, 0, 0, STEM), cup()]


def schuko():
    return steckdose() + [line(-CUP, STEM, CUP, STEM)]


def zweifach():
    return [line(0, 0, 0, STEM), line(-2 * CUP, STEM, 2 * CUP, STEM), cup(-CUP), cup(CUP)]


def mehrfach(n):
    return schuko() + [line(2, STEM + 5, 8, STEM + 1), text(str(n), 12, STEM + 3)]


def drehstrom():
    return schuko() + [text("3, N, PE", 22, STEM + 4, SMALL)]


def abschaltbar(locked=False):
    out = schuko()
    d = unit(60)
    s = (0.0, STEM - 3)
    e = (s[0] + d[0] * 12, s[1] + d[1] * 12)
    out += [line(*s, *e), line(*e, e[0] + 4.3, e[1] + 2.5)]
    if locked:
        out.append(fill(s, (s[0] + d[0] * 6 + 2, s[1] + d[1] * 6 + 1),
                        (s[0] + d[0] * 6 - 2, s[1] + d[1] * 6 - 1)))  # fmt: skip
    return out


def trenntrafo():
    """Socket with an isolating transformer (shaver socket): two overlapping circles."""
    return poly((-8, 0), (0, 0), (0, 6)) + [circle(0, 11, 5), circle(0, 17, 5)]


def leuchte():
    return [circle(0, 0, R_LAMP)] + cross(0, 0, R_LAMP * 0.707)


def leuchtenauslass():
    return [line(0, 0, 14, 0)] + cross(14, 0, 3.5)


def sicherheitsleuchte():
    return [line(0, 0, 14, 0)] + cross(14, 0, 3.5) + [dot(14, 0, 1.6)]


def scheinwerfer():
    c = (6.0 + R_LAMP, 0.0)
    return ([line(0, 0, 6, 0), circle(*c, R_LAMP)] + cross(*c, R_LAMP * 0.707)
            + [arc(c[0] - 3, R_LAMP + 3, c[0] - 3, -R_LAMP - 3)])  # fmt: skip


def leuchtstoff(lamps):
    half = 20.0
    if lamps == 1:
        bars, end = [line(-half, 0, half, 0)], 4.0
    else:
        bars, end = [line(-half, -2.5, half, -2.5), line(-half, 2.5, half, 2.5)], 6.0
    return bars + [line(-half, -end, -half, end), line(half, -end, half, end)]


def dose(with_dot=False):
    out = [circle(0, 0, 5.0)]
    if with_dot:
        out.append(dot(0, 0, 1.6))
    return out


def stem_box(w=16.0, h=12.0):
    """A box hanging from a stem: the wire comes in at the top (0, 0)."""
    return [line(0, 0, 0, 6), rect(-w / 2, 6, w / 2, 6 + h)]


def hausanschluss():
    return stem_box(12, 12) + [dot(0, 12, 1.6), text("IP 44", 16, 12, SMALL)]


def verteilung():
    out = [rect(-30, -10, 30, 0), line(0, 0, 0, 6)]
    out += [line(x, -10, x, -14) for x in range(-24, 25, 8)]
    return out


def zeitrelais():
    return stem_box() + [text("t", 0, 12)]


def stromstoss():
    return stem_box() + poly((-5, 15), (-1, 15), (-1, 9), (5, 9))


def schaltuhr():
    return [circle(0, 0, R_LAMP + 1), line(0, 0, 0, -5.5), line(0, 0, 4.5, 0),
            line(-4, 4, 4, 4)]  # fmt: skip


def zaehler():
    return stem_box(16, 16) + [line(-8, 12, 8, 12), text("kWh", 0, 17, 5.0)]


# wires: the marks are drawn across a horizontal wire through (0, 0)
def leitung_vertikal(up, down):
    out = [dot(0, 0, 1.6)]
    for go, d in ((up, unit(60)), (down, unit(240))):
        if go:
            tip = (d[0] * 16, d[1] * 16)
            out += [line(0, 0, *tip), head(tip, d)]
    return out


def mark(x, kind=""):
    """One conductor mark across a wire: "" a stroke, "N" a stroke with a dot at the top,
    "PE" a stroke with a bar at the top, "PEN" both."""
    out = [line(x - 2, 5, x + 2, -5)]
    if kind in ("PE", "PEN"):
        out.append(line(x - 1, -5, x + 5, -5))
    if kind in ("N", "PEN"):
        out.append(dot(x + 1.3, -2, 1.3) if kind == "PEN" else dot(x + 2, -5, 1.3))
    return out


def leiter(kinds, wire=True):
    gap = 4.0
    start = -gap * (len(kinds) - 1) / 2
    out = [line(-20, 0, 20, 0)] if wire else []
    for i, k in enumerate(kinds):
        out += mark(start + i * gap, k)
    return out


def leiterzahl(n):
    """More than three conductors: one stroke and the number."""
    return [line(-20, 0, 20, 0), line(-2, 5, 2, -5), text(str(n), 5, -8, SMALL)]


INSTALLATION = {
    "Schalter und Taster": {
        "Ausschalter, einpolig": switch(lever(60, 1)),
        "Ausschalter, zweipolig": switch(lever(60, 2)),
        "Ausschalter, dreipolig": switch(lever(60, 3)),
        "Serienschalter": serienschalter(),
        "Wechselschalter": switch(lever(60), lever(240)),
        "Wechselschalter, beleuchtet": switch(lever(60), lever(240)) + cross(0, 0, 3),
        "Kreuzschalter": switch(lever(60), lever(120), lever(240), lever(300)),
        "Dimmer (Ausschalter)": dimmer(),
        "Sensorschalter (Ausschalter)": sensorschalter(),
        "Taster": taster(),
        "Leuchttaster": taster("x"),
        "Jalousietaster": jalousietaster(),
    },
    "Steckdosen": {
        "Steckdose": steckdose(),
        "Schutzkontaktsteckdose": schuko(),
        "Zweifach-Schutzkontaktsteckdose": zweifach(),
        "Mehrfach-Schutzkontaktsteckdose (3 Dosen)": mehrfach(3),
        "Schutzkontaktsteckdose für Drehstrom": drehstrom(),
        "Schutzkontaktsteckdose, abschaltbar": abschaltbar(),
        "Schutzkontaktsteckdose, verriegelt": abschaltbar(locked=True),
        "Steckdose mit Trenntrafo": trenntrafo(),
    },
    "Leuchten": {
        "Leuchte, allgemein": leuchte(),
        "Leuchtenauslass": leuchtenauslass(),
        "Sicherheitsleuchte": sicherheitsleuchte(),
        "Scheinwerfer": scheinwerfer(),
        "Leuchte für Leuchtstofflampe": leuchtstoff(1),
        "Leuchte für 2 Leuchtstofflampen": leuchtstoff(2),
    },
    "Dosen und Verteiler": {
        "Dose, allgemein": dose(),
        "Anschlussdose": dose(with_dot=True),
        "Hausanschlusskasten": hausanschluss(),
        "Verteilung": verteilung(),
        "Zähler (kWh)": zaehler(),
    },
    "Leitungen": {
        "Leitung nach oben": leitung_vertikal(True, False),
        "Leitung nach unten": leitung_vertikal(False, True),
        "Leitung nach oben und unten": leitung_vertikal(True, True),
        "Leitung mit 2 Leitern": leiter(["", ""]),
        "Leitung mit 3 Leitern": leiter(["", "", ""]),
        "Leitung mit 5 Leitern": leiterzahl(5),
        "Neutralleiter N": leiter(["N"]),
        "Schutzleiter PE": leiter(["PE"]),
        "PEN-Leiter": leiter(["PEN"]),
        "Leitung L, N, PE": leiter(["", "N", "PE"]),
        "Leitung L1, L2, L3, N, PE": leiter(["", "", "", "N", "PE"]),
    },
    "Melder und Zeitschalter": {
        "Bewegungsmelder (PIR)": pir(),
        "Bewegungsmelder, an der Wand": bewegungsmelder_wand(),
        "Bewegungsmelder, an der Decke": bewegungsmelder_decke(),
        "Stromstoßschalter": stromstoss(),
        "Zeitrelais (Treppenhausautomat)": zeitrelais(),
        "Schaltuhr": schaltuhr(),
    },
}

# names of the first drawing that are gone or renamed now
RETIRED = {
    "Installationspläne": [
        "Dreifach-Schutzkontaktsteckdose", "Hauptverteiler", "Verteiler",
        "Gruppenschalter, einpolig",
        "Leiteranzahl 2", "Leiteranzahl 3", "Leiteranzahl 4", "Leiteranzahl 5",
    ],
    "Stromlaufpläne": [  # replaced by the user's own drawings (din_user_symbols.json)
        "Schließer", "Öffner", "Schließer, Schütz", "Öffner, Schütz", "Taster, Schließer",
        "Zugschalter, Schließer", "Schalter, Schließer (Drehen)", "Trennschalter",
        "Leitungsschutzschalter, einpolig",
    ],
}  # fmt: skip


# ================================================================ Stromlaufpläne
# All sizes follow the user's own contacts (Schließer, allgemein ...): a contact is 12.5 mm
# long, its wire ends are at (0, -20) and (0, 30), on the grid.
TOP_PIN, BOT_PIN = -20.0, 30.0
MID = (TOP_PIN + BOT_PIN) / 2  # the middle of a symbol, for coils, lamps...
TOP = -5.0  # the end of the fixed contact (the upper lead)
PIVOT = 13.75  # the end of the lower lead, where the blade turns
BLADE = (-8.75, -3.75)  # the tip of a closing contact's blade: just below the contact
OPEN_TIP = (8.75, -7.5)  # an opener's blade reaches a little past its hook
HOOK = 10.0  # an opener's hook, from the lead to the right
LINK_Y = 6.25  # height of the dashed link to the actuator or to the other poles
DASH = 3.75  # the link's dashes and gaps
SIGN_X = -21.25  # the middle of an actuator sign, left of the contact
POLE = 20.0  # poles of one device are 5 mm apart


def leads():
    return [line(0, TOP_PIN, 0, TOP), line(0, PIVOT, 0, BOT_PIN)]


def blade_at(y, tip=BLADE):
    """The point of the blade (from (0, PIVOT) to `tip`) at height y."""
    t = (PIVOT - y) / (PIVOT - tip[1])
    return tip[0] * t, PIVOT + (tip[1] - PIVOT) * t


def link(x1, x2, y=LINK_Y):
    """The dashed link from x1 to x2 (either direction), in the user's dash length."""
    out, step = [], 1 if x2 >= x1 else -1
    x = x1
    while (x2 - x) * step > 0.01:
        end = x + step * min(DASH, abs(x2 - x))
        out.append(line(x, y, end, y))
        x = end + step * DASH
    return out


def contact_mark(mark, closer=True):
    """The sign at the fixed contact that tells what kind of switching device it is."""
    if mark == "schuetz":  # half circle, away from the blade
        return [arc(0, TOP, 0, TOP - 5) if closer else arc(0, TOP - 5, 0, TOP)]
    if mark == "leistung":  # a cross
        return cross(0, TOP, 2.5)
    if mark == "trenn":  # a bar
        return [line(-3.75, TOP, 3.75, TOP)]
    if mark == "last":  # bar and small circle
        return [line(-3.75, TOP, 3.75, TOP), circle(0, TOP + 1.25, 1.25)]
    return []


def schliesser(mark=None):
    return leads() + [line(0, PIVOT, *BLADE)] + contact_mark(mark)


def oeffner(mark=None):
    out = leads() + [line(0, TOP, HOOK, TOP), line(0, PIVOT, *OPEN_TIP)]
    return out + contact_mark(mark, closer=False)


def wechsler():
    """Changeover (DIN EN 60617-7): common end at the bottom; the closer straight above it
    (x = 0), the opener on the left (x = -20) with a hook that the blade rests on. Both
    fixed contacts end at the same height."""
    slope = BLADE[0] / (PIVOT - BLADE[1])  # the same slant as a closer's blade
    tip = (slope * (PIVOT - OPEN_TIP[1]), OPEN_TIP[1])
    hook_end = blade_at(TOP, tip)[0] + 2.5
    return [line(0, PIVOT, 0, BOT_PIN), line(0, PIVOT, *tip), line(0, TOP_PIN, 0, TOP),
            line(-POLE, TOP_PIN, -POLE, TOP), line(-POLE, TOP, hook_end, TOP)]  # fmt: skip


def actuator(kind, blade_x):
    """The dashed link from the blade to the left and the sign for how the contact is
    worked, in the user's sizes (the sign is 2.5 mm high)."""
    y0, y1, y = LINK_Y - 5, LINK_Y + 5, LINK_Y
    x = SIGN_X
    out = link(blade_x - 1.25, x + 2.5)
    if kind == "notaus":  # mushroom head
        return out + [line(x + 2.5, y, x, y), arc(x, y + 5, x, y - 5)]
    if kind == "position":  # worked by a cam: a triangle on the blade
        return poly((blade_x - 0.5, y - 3), (blade_x - 4, y), (blade_x - 0.5, y + 3))
    if kind == "naeherung":
        return out + [line(x + 2.5, y, x, y), diamond(x - 5, y, 5.0),
                      line(x - 5, y - 5, x - 5, y + 5)]  # fmt: skip
    if kind == "druecken":  # an E, as the user's Druckschalter
        return out + [line(x - 1.25, y0, x - 1.25, y1), line(x - 1.25, y0, x + 1.25, y0),
                      line(x - 1.25, y, x + 1.25, y), line(x - 1.25, y1, x + 1.25, y1)]  # fmt: skip
    if kind == "thermisch":  # as the user's thermal switch
        return out + [line(x, y0, x, y1), line(x, y, x + 2.5, y), line(x, y0, x - 2.5, y0),
                      line(x, y1, x - 2.5, y1), line(x - 2.5, y0, x - 2.5, y0 - 6.25),
                      line(x - 2.5, y1, x - 2.5, y1 + 6.25)]  # fmt: skip
    return out


def button(kind, closer=True):
    tip = BLADE if closer else OPEN_TIP
    base = schliesser() if closer else oeffner()
    return base + actuator(kind, blade_at(LINK_Y, tip)[0])


COIL_W, COIL_H = 10.0, 5.0  # half width, half height of a coil box


def coil(kind=""):
    t, b = MID - COIL_H, MID + COIL_H
    out = [line(0, TOP_PIN, 0, t), line(0, b, 0, BOT_PIN), rect(-COIL_W, t, COIL_W, b)]
    x = -COIL_W + 5
    if kind == "anzug":  # pull-in delay: a cross in the left part
        out += [line(x, t, x, b)] + cross(x - 2.5, MID, 2.5)
    elif kind == "abfall":  # drop-out delay: the left part black
        out += [line(x, t, x, b), fill((-COIL_W, t), (x, t), (x, b), (-COIL_W, b))]
    elif kind == "stromstoss":
        out += poly((-5, MID + 3), (-1, MID + 3), (-1, MID - 3), (5, MID - 3))
    elif kind == "thermisch":
        out += poly((-6, MID + 2), (-2, MID + 2), (-2, MID - 2), (2, MID - 2), (2, MID + 2),
                    (6, MID + 2))  # fmt: skip
    return out


def meldeleuchte():
    return [line(0, TOP_PIN, 0, MID - 6), line(0, MID + 6, 0, BOT_PIN),
            circle(0, MID, 6)] + cross(0, MID, 4.24)  # fmt: skip


def sicherung():
    return [line(0, TOP_PIN, 0, BOT_PIN), rect(-3, MID - 9, 3, MID + 9)]


def klemme():
    return [line(0, TOP_PIN, 0, MID - 2), line(0, MID + 2, 0, BOT_PIN), circle(0, MID, 2)]


def verzoegert(on_pull_in):
    """Closer of a timer relay: the blade carries a "parachute" (two lines and an arc)."""
    x1, y1 = blade_at(LINK_Y + 2)
    x2, y2 = blade_at(LINK_Y - 2)
    out = schliesser() + [line(x1, y1, -15, y1), line(x2, y2, -15, y2)]
    if on_pull_in:  # delayed when switching on: the arc bulges away from the blade
        out.append(arc(-15, y1 + 2, -15, y2 - 2))
    else:
        out.append(arc(-18, y2 - 2, -18, y1 + 2))
    return out


def motor(phases):
    if phases == 1:
        return [line(0, TOP_PIN, 0, MID - 10), line(0, MID + 10, 0, BOT_PIN),
                circle(0, MID, 10), text("M", 0, MID - 2.5),
                text("1~", 0, MID + 4.5, SMALL)]  # fmt: skip
    c, r = (POLE, BOT_PIN + 4), 14.0
    out = [circle(*c, r), text("M", c[0], c[1] - 3), text("3~", c[0], c[1] + 5, SMALL)]
    for x in (0.0, POLE, 2 * POLE):
        bend = (x, MID)
        a = math.atan2(bend[1] - c[1], bend[0] - c[0])
        edge = (c[0] + r * math.cos(a), c[1] + r * math.sin(a))
        out += [line(x, TOP_PIN, *bend), line(*bend, *edge)]
    return out


def poles(n, contact, link_from=None):
    """n contacts 5 mm apart, worked together: their blades are joined by the link."""
    out = []
    for i in range(n):
        out += shifted(contact, i * POLE)
    bx = blade_at(LINK_Y)[0]
    out += link(bx if link_from is None else link_from, bx + (n - 1) * POLE)
    return out


def numbers(labels_top, labels_bottom, n_start=0):
    out = []
    for i, (a, b) in enumerate(zip(labels_top, labels_bottom)):
        x = (n_start + i) * POLE + 2.0
        out += [text(a, x + 1.6 * len(a), TOP_PIN + 3, SMALL),
                text(b, x + 1.6 * len(b), BOT_PIN - 3, SMALL)]  # fmt: skip
    return out


def coil_left(kind=""):
    """A coil 10 mm left of the contacts, with A1/A2."""
    x = -2 * POLE
    return shifted(coil(kind), x) + [text("A1", x + 6, TOP_PIN + 3, SMALL),
                                     text("A2", x + 6, BOT_PIN - 3, SMALL)]  # fmt: skip


def schuetz_3():
    """Contactor: coil on the left (A1/A2), three main contacts 1-2, 3-4, 5-6."""
    out = coil_left() + poles(3, schliesser("schuetz"), link_from=-2 * POLE + COIL_W)
    return out + numbers(["1", "3", "5"], ["2", "4", "6"])


def schuetz_3_hilfs():
    out = schuetz_3()
    out += shifted(schliesser("schuetz"), 3 * POLE) + shifted(oeffner("schuetz"), 4 * POLE)
    out += link(blade_at(LINK_Y)[0] + 2 * POLE + DASH, blade_at(LINK_Y, OPEN_TIP)[0] + 4 * POLE)
    return out + numbers(["13", "21"], ["14", "22"], 3)


def box_actuator(n, labels):
    """n contacts with a cross (breaker) worked by trip units in boxes on the left."""
    out = poles(n, schliesser("leistung"), link_from=-12)
    x = -12.0
    for lab in labels:
        out += [rect(x - 14, LINK_Y - 5, x, LINK_Y + 5), text(lab, x - 7, LINK_Y, SMALL)]
        x -= 14
    return out


def three(mark):
    return poles(3, schliesser(mark)) + numbers(["1", "3", "5"], ["2", "4", "6"])


def ls(n):
    top = ["1", "3", "5"][:n]
    return box_actuator(n, ["I>"]) + numbers(top, [str(int(t) + 1) for t in top])


def motorschutzschalter():
    return box_actuator(3, ["I>", "ϑ"]) + numbers(["1", "3", "5"], ["2", "4", "6"])


def fi(n, with_ls=False):
    labels = ["IΔ", "I>"] if with_ls else ["IΔ"]
    top = ["1", "3", "5"][: n - 1] + ["N"]
    bottom = [str(int(t) + 1) if t.isdigit() else "N" for t in top]
    return box_actuator(n, labels) + numbers(top, bottom)


def sicherung_3():
    out = []
    for i in range(3):
        out += shifted(sicherung(), i * POLE)
    return out


def motorschutzrelais():
    """Overload relay: three thermal elements in the main lines, worked together with
    the opener 95-96 on the right."""
    out = [rect(-6, MID - 8, 2 * POLE + 6, MID + 8)]
    for i in range(3):
        x = i * POLE
        out += [line(x, TOP_PIN, x, MID - 4), line(x, MID + 4, x, BOT_PIN),
                *poly((x, MID - 4), (x - 3, MID - 4), (x - 3, MID + 4), (x, MID + 4))]  # fmt: skip
    out += shifted(oeffner(), 4 * POLE)
    out += link(2 * POLE + 6, blade_at(LINK_Y, OPEN_TIP)[0] + 4 * POLE)
    return out + numbers(["1", "3", "5"], ["2", "4", "6"]) + numbers(["95"], ["96"], 4)


def stromstossschalter_z():
    out = coil_left("stromstoss") + schliesser()
    out += link(-2 * POLE + COIL_W, blade_at(LINK_Y)[0])
    return out + numbers(["1"], ["2"])


def zeitrelais_z():
    out = coil_left("anzug") + verzoegert(True)
    return out + link(-2 * POLE + COIL_W, -17.5) + numbers(["17"], ["18"])


def transformator():
    """Transformer, single-line: two overlapping circles; wires at the top and bottom."""
    return [line(0, TOP_PIN, 0, MID - 13), circle(0, MID - 6, 7), circle(0, MID + 6, 7),
            line(0, MID + 13, 0, BOT_PIN)]  # fmt: skip


def trenntransformator():
    return transformator() + [line(-9, MID - 0.8, 9, MID - 0.8), line(-9, MID + 0.8, 9, MID + 0.8)]


# The user's own drawings, used as they are (moved so the wire ends are on the grid): they
# replace the symbols this script drew for the same thing. See din_user_symbols.json.
USER = json.loads((Path(__file__).with_name("din_user_symbols.json")).read_text(encoding="utf-8"))


def users(folder):
    return {name: d["items"] for name, d in USER.items() if d["folder"] == folder}


AUFGELOEST = {
    "Kontakte": {
        **users("Kontakte"),
        "Wechsler": wechsler(),
        "Schließer, ansprechverzögert": verzoegert(True),
        "Schließer, rückfallverzögert": verzoegert(False),
    },
    "Taster und Betätigungen": {
        **users("Taster und Betätigungen"),
        "Taster, Öffner": button("druecken", closer=False),
        "Not-Aus-Taster, Öffner": button("notaus", closer=False),
        "Positionsschalter, Schließer": button("position"),
        "Positionsschalter, Öffner": button("position", closer=False),
        "Näherungsschalter, Schließer": button("naeherung"),
        "Öffner, thermisch betätigt": button("thermisch", closer=False),
    },
    "Spulen und Antriebe": {
        "Spule, Schütz oder Relais": coil(),
        "Spule, anzugsverzögert": coil("anzug"),
        "Spule, abfallverzögert": coil("abfall"),
        "Antrieb, Stromstoßrelais": coil("stromstoss"),
        "Antrieb, thermisch (Motorschutzrelais)": coil("thermisch"),
    },
    "Schutz und Leuchten": {
        **users("Schutz und Leuchten"),
        "Sicherung": sicherung(),
        "Meldeleuchte": meldeleuchte(),
        "Klemme": klemme(),
        "Motor, Wechselstrom": motor(1),
    },
}

ZUSAMMENHAENGEND = {
    "Schütze und Relais": {
        "Schütz, 3 Hauptkontakte": schuetz_3(),
        "Schütz, 3 Hauptkontakte und 2 Hilfskontakte": schuetz_3_hilfs(),
        "Stromstoßschalter": stromstossschalter_z(),
        "Zeitrelais, ansprechverzögert": zeitrelais_z(),
        "Motorschutzrelais": motorschutzrelais(),
    },
    "Schutzeinrichtungen": {
        "Sicherung, dreipolig": sicherung_3(),
        "Leitungsschutzschalter, dreipolig": ls(3),
        "Fehlerstromschutzschalter (FI), zweipolig": fi(2),
        "Fehlerstromschutzschalter (FI), vierpolig": fi(4),
        "FI/LS-Schalter, zweipolig": fi(2, with_ls=True),
        "Motorschutzschalter": motorschutzschalter(),
    },
    "Schalter": {
        "Trennschalter, dreipolig": three("trenn"),
        "Lasttrennschalter, dreipolig": three("last"),
        "Leistungsschalter, dreipolig": three("leistung"),
    },
    "Motoren und Transformatoren": {
        "Drehstrommotor": motor(3),
        "Transformator": transformator(),
        "Trenntransformator": trenntransformator(),
    },
}


def _in(base, folders):
    return {f"{base}/{k}": v for k, v in folders.items()}


LIBRARIES = {
    "Installationspläne": INSTALLATION,
    "Stromlaufpläne": {
        **_in("Aufgelöst", AUFGELOEST),
        **_in("Zusammenhängend", ZUSAMMENHAENGEND),
    },
}


def _manifest_path(root: Path) -> Path:
    """What this script wrote last time, kept next to the libraries folder (not in it, so
    the program never reads it as a symbol)."""
    return root.parent / "din-generated.json"


def write(root: Path) -> tuple[int, list[str]]:
    """Writes the sets; returns how many were written and the symbols left alone: a symbol
    of the same name that the user keeps in another folder, or one of these symbols that
    the user changed since this script wrote it (fold the change into the code first,
    then delete or rename the user's copy to let the script write it again)."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from circuit_editor.io.symbol_library import SymbolLibrary, validate_items

    lib = SymbolLibrary(root)
    manifest_path = _manifest_path(root)
    try:
        written = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        written = {}
    count, skipped = 0, []
    for library, names in RETIRED.items():
        for name in names:
            old = lib.find(library, name) if library in lib.libraries() else None
            if old is not None and old.folder in LIBRARIES[library]:
                lib.delete(old)
    for library, folders in LIBRARIES.items():
        for folder, symbols in folders.items():
            for name, items in symbols.items():
                key = f"{library}/{name}"
                old = lib.find(library, name) if library in lib.libraries() else None
                adopted = library == "Stromlaufpläne" and name in USER  # may move
                if old is not None and old.folder not in folders and not adopted:
                    skipped.append(f"{library} / {old.folder} / {name} (yours)")
                    continue
                if old is not None and key in written and old.items != written[key]:
                    skipped.append(f"{library} / {old.folder} / {name} (changed by you)")
                    continue
                lib.save(library, name, items, folder=folder)
                written[key] = json.loads(json.dumps(validate_items(items)))
                count += 1
    manifest_path.write_text(json.dumps(written, ensure_ascii=False), encoding="utf-8")
    return count, skipped


def default_root() -> Path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from PySide6.QtCore import QCoreApplication, QStandardPaths

    QCoreApplication.setApplicationName("circuit-editor")
    data = QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)
    return Path(data) / "libraries"


if __name__ == "__main__":
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else default_root()
    n, skipped = write(root)
    print(f"{n} symbols written to {root}")
    for s in skipped:
        print("left alone:", s)
