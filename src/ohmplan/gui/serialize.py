"""Converting drawing elements to records (JSON) and back. Used for symbols and projects."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtWidgets import QGraphicsItem

from ohmplan.gui.items import (
    BOX_SHAPES,
    DOT_RADIUS,
    TRANSFORMABLE,
    ArcItem,
    ArrowItem,
    CircleItem,
    CurveItem,
    DotItem,
    FillItem,
    RectItem,
    SemicircleItem,
    SymbolField,
    SymbolGeom,
    SymbolItem,
    SymbolTexts,
    TextItem,
    WireItem,
    item_from_dict,
    map_line,
)
from ohmplan.io.symbol_library import SymbolDef


def _line_dict(line, style, kind="line") -> dict:
    return {
        "type": kind,
        "p1": [round(line.x1(), 3), round(line.y1(), 3)],
        "p2": [round(line.x2(), 3), round(line.y2(), 3)],
        "color": style.color,
        "width": style.width,
        "dash": style.dash,
        "color2": style.color2,
    }


def _circle_dict(g, style) -> dict:
    return {
        "type": "circle",
        "c": [round(g.x, 3), round(g.y, 3)],
        "r": round(g.r, 3),
        "color": style.color,
        "width": style.width,
        "dash": style.dash,
        "color2": style.color2,
    }


def _semicircle_dict(g, style) -> dict:
    return {
        "type": "semicircle",
        "p1": [round(g.x1, 3), round(g.y1, 3)],
        "p2": [round(g.x2, 3), round(g.y2, 3)],
        "color": style.color,
        "width": style.width,
        "dash": style.dash,
        "color2": style.color2,
    }


def _rect_dict(g, style, kind="rect") -> dict:
    return {
        "type": kind,
        "p": [[round(x, 3), round(y, 3)] for x, y in g.pts],
        "color": style.color,
        "width": style.width,
        "dash": style.dash,
        "color2": style.color2,
    }


def _arc_dict(g, style) -> dict:
    return {
        "type": "arc",
        "p": [[round(x, 3), round(y, 3)] for x, y in g.pts],
        "start": round(g.start, 3),
        "span": round(g.span, 3),
        "color": style.color,
        "width": style.width,
        "dash": style.dash,
        "color2": style.color2,
    }


def _curve_dict(g, style, kind="curve") -> dict:
    return {
        "type": kind,
        "p": [[round(x, 3), round(y, 3)] for x, y in g.pts],
        "color": style.color,
        "width": style.width,
        "dash": style.dash,
        "color2": style.color2,
    }


def _fill_dict(g, color) -> dict:
    return {
        "type": "fill",
        "polys": [[[round(x, 3), round(y, 3)] for x, y in poly] for poly in g.polys],
        "color": color,
        **({"edge": "center"} if g.centered else {}),
    }


def _dot_dict(g, color) -> dict:
    d = {"type": "dot", "c": [round(g.x, 3), round(g.y, 3)], "color": color}
    if abs(g.r - DOT_RADIUS) > 1e-9:  # only a resized dot stores its size
        d["r"] = round(g.r, 3)
    return d


def _text_dict(text, g, color) -> dict:
    return {
        "type": "text",
        "text": text,
        "x": round(g.x, 3),
        "y": round(g.y, 3),
        "angle": round(g.angle, 3) % 360,
        "size": round(g.size, 3),
        "color": color,
    }


def _plain_dict(item, transform=None) -> dict | None:
    """Record of a simple element; with `transform`, mapped by it (a part of a symbol)."""
    d = _shape_dict(item, transform)
    if d is not None and getattr(item, "fill_color", None) is not None:
        d["fill"] = item.fill_color
    return d


def _shape_dict(item, transform=None) -> dict | None:
    if isinstance(item, ArrowItem):
        g = (
            item.geometry()
            if transform is None
            else item.mapped_geometry(item.geometry(), transform)
        )
        d = _line_dict(g.line, item.style, "arrow")
        if abs(g.head - 1.0) > 1e-9:  # only a resized arrow stores its head size
            d["head"] = round(g.head, 4)
        return d
    if isinstance(item, WireItem):
        line = item.line() if transform is None else map_line(item.line(), transform)
        return _line_dict(line, item.style, getattr(item, "KIND", "line"))
    kinds = (
        (CircleItem, lambda g: _circle_dict(g, item.style)),
        (SemicircleItem, lambda g: _semicircle_dict(g, item.style)),
        (RectItem, lambda g: _rect_dict(g, item.style, item.KIND)),
        (ArcItem, lambda g: _arc_dict(g, item.style)),
        (CurveItem, lambda g: _curve_dict(g, item.style, item.KIND)),
        (FillItem, lambda g: _fill_dict(g, item.color)),
        (DotItem, lambda g: _dot_dict(g, item.color)),
        (TextItem, lambda g: _text_dict(item.text(), g, item.color)),
    )
    for cls, make in kinds:
        if isinstance(item, cls):
            g = item.geometry()
            if transform is not None:
                g = cls.mapped_geometry(g, transform)
            return make(g)
    return None


def scene_primitives(item) -> list[dict]:
    """Lines, circles, text... of an element, in scene coordinates. A symbol is broken into
    its parts (with its position, angle and scale), so it can be saved or exploded."""
    if isinstance(item, SymbolItem):
        t = item.sceneTransform()
        parts = (_plain_dict(child, t) for child in item.parts())  # not its name
        return [d for d in parts if d is not None]
    d = _plain_dict(item)
    return [] if d is None else [d]


def shifted(d: dict, origin: QPointF) -> dict:
    """Copy of a record moved so that `origin` becomes (0, 0)."""
    d = dict(d)
    ox, oy = origin.x(), origin.y()
    if d["type"] in ("line", "arrow", "semicircle"):
        d["p1"] = [round(d["p1"][0] - ox, 3), round(d["p1"][1] - oy, 3)]
        d["p2"] = [round(d["p2"][0] - ox, 3), round(d["p2"][1] - oy, 3)]
    elif d["type"] in ("curve", "arc") or d["type"] in BOX_SHAPES:
        d["p"] = [[round(x - ox, 3), round(y - oy, 3)] for x, y in d["p"]]
    elif d["type"] == "fill":
        d["polys"] = [
            [[round(x - ox, 3), round(y - oy, 3)] for x, y in poly] for poly in d["polys"]
        ]
    elif d["type"] in ("circle", "dot"):
        d["c"] = [round(d["c"][0] - ox, 3), round(d["c"][1] - oy, 3)]
    else:
        d["x"], d["y"] = round(d["x"] - ox, 3), round(d["y"] - oy, 3)
    return d


def bounds(items) -> QRectF | None:
    rect = None
    for item in items:
        r = item.scene_bounds()
        rect = r if rect is None else rect.united(r)
    return rect


# ---------------------------------------------------------------- pages (projects)
def drawing_items(scene) -> list:
    """The drawing of a page, bottom to top. Previews, the symbol ghost next to the mouse
    and selection handles are not part of it."""
    out = []
    for item in scene.items(Qt.AscendingOrder):
        if item.parentItem() is not None or not isinstance(item, TRANSFORMABLE):
            continue
        if not item.flags() & QGraphicsItem.ItemIsSelectable:
            continue  # the symbol ghost
        out.append(item)
    return out


def item_record(item) -> dict:
    if isinstance(item, SymbolItem):
        g = item.geometry()
        sym = item.definition
        return {
            "type": "symbol",
            "name": sym.name,
            "library": sym.library,
            "x": round(g.x, 3),
            "y": round(g.y, 3),
            "angle": round(g.angle, 3) % 360,
            "scale": round(g.scale, 4),
            **({"mirror": True} if g.mirror else {}),
            **({"contact": item.definition.contact} if item.definition.contact else {}),
            **({"ref": item.ref()} if item.ref() else {}),
            **_texts_record(item.texts()),
            "items": sym.items,
        }
    return _plain_dict(item)


def _texts_record(t) -> dict:
    """Where the name was dragged to, and the symbol's fields (only what is there)."""
    d = {}
    if t.ref_at is not None:
        d["ref_at"] = [t.ref_at[0], t.ref_at[1]]
    if t.fields:
        d["fields"] = []
        for f in t.fields:
            r = {"label": f.label, "value": f.value}
            if not f.show:
                r["show"] = False
            if f.at is not None:
                r["at"] = [f.at[0], f.at[1]]
            d["fields"].append(r)
    if abs(t.size - 1.0) > 1e-9:
        d["text_size"] = round(t.size, 4)
    if t.terminals:
        d["terminals"] = list(t.terminals)
        if any(at is not None for at in t.terminals_at):
            d["terminals_at"] = [None if at is None else [at[0], at[1]] for at in t.terminals_at]
    return d


def _texts_from(d: dict) -> SymbolTexts:
    at = d.get("ref_at")
    fields = tuple(
        SymbolField(
            f["label"],
            f.get("value", ""),
            f.get("show", True) is not False,
            tuple(f["at"]) if f.get("at") else None,
        )
        for f in d.get("fields") or ()
    )
    numbers = tuple(d.get("terminals") or ())
    ats = tuple(tuple(a) if a else None for a in (d.get("terminals_at") or (None, None)))
    return SymbolTexts(
        d.get("ref", ""), tuple(at) if at else None, fields, numbers, ats, d.get("text_size", 1.0)
    )


def page_records(scene) -> list[dict]:
    return [item_record(item) for item in drawing_items(scene)]


def item_from_record(d: dict):
    """Element from a (validated) record of a project page."""
    if d["type"] == "symbol":
        definition = SymbolDef(
            d["name"],
            d["library"],
            d["items"],
            contact=d.get("contact", ""),
        )
        geom = SymbolGeom(d["x"], d["y"], d["angle"], d["scale"], d.get("mirror", False))
        return SymbolItem(definition, geom, texts=_texts_from(d))
    return item_from_dict(d)
