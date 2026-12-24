"""Shared constants and helper functions."""

import math

from PySide6.QtCore import QPointF, QRectF

# Scene units: 1 mm = 4 units
MM = 4.0
GRID = 20.0  # glavni grid = 5 mm
HALF_GRID = GRID / 2  # 10 units = 2.5 mm: the step when zoomed out
FINE_GRID = GRID / 4  # 5 units = 1.25 mm
FINEST_GRID = FINE_GRID / 4  # 1.25 units = 0.3125 mm
# When a step is wider than this on screen, the next finer one is used
SUBDIVIDE_PX = {HALF_GRID: 15, FINE_GRID: 40}

# A4 landscape: 297 x 210 mm
PAGE = QRectF(0, 0, 297 * MM, 210 * MM)


def grid_step(zoom: float) -> float:
    """Snap step for a zoom level: the closer you are, the finer it is (10 -> 5 -> 1.25)."""
    step = HALF_GRID
    for finer in (FINE_GRID, FINEST_GRID):
        if step * zoom >= SUBDIVIDE_PX[step]:
            step = finer
    return step


# With Shift, moving, drawing and resizing go in finer steps than without it, at every zoom:
# 2.5 mm -> 0.625 mm, 1.25 mm -> 0.3125 mm, 0.3125 mm -> 0.0625 mm. (The last one is a fifth,
# not a quarter: positions are stored with 3 decimals, and 0.25 is exact, 0.3125 is not.)
SHIFT_STEPS = {HALF_GRID: HALF_GRID / 4, FINE_GRID: FINEST_GRID, FINEST_GRID: 0.25}


def shift_step(zoom: float) -> float:
    """Step with Shift: always finer than without it (see SHIFT_STEPS)."""
    return SHIFT_STEPS[grid_step(zoom)]


def snap(point: QPointF, step: float = GRID) -> QPointF:
    return QPointF(round(point.x() / step) * step, round(point.y() / step) * step)


# --- staying on the paper: nothing is drawn, moved or placed outside it ---
def on_paper(p: QPointF) -> QPointF:
    """The point, moved onto the paper if it is off it."""
    return QPointF(
        min(max(p.x(), PAGE.left()), PAGE.right()), min(max(p.y(), PAGE.top()), PAGE.bottom())
    )


def into_paper(rect: QRectF, step: float) -> QPointF:
    """How far to move `rect` (in whole grid steps) so it lies on the paper; (0, 0) when it
    already does. Wider than the paper: its left/top edge goes on the paper."""

    def shift(low, high, page_low, page_high):
        if low < page_low or high - low > page_high - page_low:
            return math.ceil((page_low - low) / step - 1e-9) * step
        if high > page_high:
            return -math.ceil((high - page_high) / step - 1e-9) * step
        return 0.0

    return QPointF(
        shift(rect.left(), rect.right(), PAGE.left(), PAGE.right()),
        shift(rect.top(), rect.bottom(), PAGE.top(), PAGE.bottom()),
    )


def room_on_paper(center: QPointF, step: float) -> float:
    """The largest radius (in whole grid steps) around `center` that stays on the paper."""
    room = min(
        center.x() - PAGE.left(),
        PAGE.right() - center.x(),
        center.y() - PAGE.top(),
        PAGE.bottom() - center.y(),
    )
    return max(0.0, math.floor(room / step + 1e-9) * step)
