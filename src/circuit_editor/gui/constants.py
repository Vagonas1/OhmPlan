"""Shared constants and helper functions."""

from PySide6.QtCore import QPointF, QRectF

# Scene units: 1 mm = 4 units
MM = 4.0
GRID = 20.0  # glavni grid = 5 mm
FINE_GRID = GRID / 4  # 5 units = 1.25 mm
FINEST_GRID = FINE_GRID / 4  # 1.25 units = 0.3125 mm
SUBDIVIDE_PX = 40  # when a grid step on screen is wider than this, a finer grid is used

# A4 landscape: 297 x 210 mm
PAGE = QRectF(0, 0, 297 * MM, 210 * MM)


def grid_step(zoom: float) -> float:
    """Snap step for a zoom level: the closer you are, the denser the dots (20 -> 5 -> 1.25).
    It always snaps to the finest dots visible on screen."""
    step = GRID
    for finer in (FINE_GRID, FINEST_GRID):
        if step * zoom >= SUBDIVIDE_PX:
            step = finer
    return step


# With Shift, moving, drawing and resizing go in finer steps than without it, at every zoom:
# 5 mm -> 1.25 mm, 1.25 mm -> 0.3125 mm, 0.3125 mm -> 0.0625 mm. (The last one is a fifth,
# not a quarter: positions are stored with 3 decimals, and 0.25 is exact, 0.3125 is not.)
SHIFT_STEPS = {GRID: FINE_GRID, FINE_GRID: FINEST_GRID, FINEST_GRID: 0.25}


def shift_step(zoom: float) -> float:
    """Step with Shift: always finer than without it (see SHIFT_STEPS)."""
    return SHIFT_STEPS[grid_step(zoom)]


def snap(point: QPointF, step: float = GRID) -> QPointF:
    return QPointF(round(point.x() / step) * step, round(point.y() / step) * step)
