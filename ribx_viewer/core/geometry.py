"""Ligging van leidingen en de plaats van waarnemingen op de leiding (RD)."""

from __future__ import annotations

import math

from .model import Inspection, Line

MIN_PIPE_M = 0.5
"""Kortere leidingen gelden als onbruikbaar (begin en eind op dezelfde plek)."""

_RD_X = (0.0, 300_000.0)
_RD_Y = (300_000.0, 625_000.0)


def line_length(line: Line) -> float:
    """Lengte van een lijn in meters."""
    return sum(math.dist(a, b) for a, b in zip(line, line[1:]))


def _oriented(
    line: Line,
    node1_xy: tuple[float, float] | None,
    node2_xy: tuple[float, float] | None,
) -> Line:
    """Draai de lijn om als hij duidelijk van AAF naar AAD loopt.

    De afstand van een waarneming wordt gemeten vanaf AAD (of AAF); een omgekeerde
    AXY zou alle waarnemingen spiegelen.
    """
    if not node1_xy or not node2_xy:
        return line
    as_is = math.dist(line[0], node1_xy) + math.dist(line[-1], node2_xy)
    reversed_ = math.dist(line[0], node2_xy) + math.dist(line[-1], node1_xy)
    return line[::-1] if reversed_ + MIN_PIPE_M < as_is else line


def ribx_line(insp: Inspection) -> Line | None:
    """De ligging uit de RibX zelf.

    Eerst de `AXY`, anders een rechte lijn tussen de putten; None als geen van
    beide bruikbaar is (te weinig punten of korter dan `MIN_PIPE_M`).
    """
    if len(insp.curve) >= 2 and line_length(insp.curve) >= MIN_PIPE_M:
        return _oriented(list(insp.curve), insp.node1_xy, insp.node2_xy)
    if insp.node1_xy and insp.node2_xy:
        straight = [insp.node1_xy, insp.node2_xy]
        if line_length(straight) >= MIN_PIPE_M:
            return straight
    return None


def measured_from_end(insp: Inspection) -> bool:
    """Waar als de inspectie bij de eindput (AAF) begon, zodat de afstand vanaf het eind
    loopt."""
    return insp.start_node == insp.node2 and insp.start_node != insp.node1


def point_at(line: Line, distance: float, from_end: bool) -> tuple[float, float]:
    """Het punt op afstand `distance` langs de lijn, begrensd tot begin en eind.

    Args:
        line: De lijn, minstens één punt.
        distance: Afstand in meters.
        from_end: Meet vanaf het laatste punt in plaats van het eerste.
    """
    points = list(reversed(line)) if from_end else list(line)
    remaining = max(distance, 0.0)
    for a, b in zip(points, points[1:]):
        segment = math.dist(a, b)
        if segment > 0 and remaining <= segment:
            t = remaining / segment
            return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
        remaining -= segment
    return points[-1]


def in_netherlands(xy: tuple[float, float]) -> bool:
    """Waar als het punt binnen het bereik van RD ligt."""
    x, y = xy
    return _RD_X[0] <= x <= _RD_X[1] and _RD_Y[0] <= y <= _RD_Y[1]
