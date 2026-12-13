"""Tests voor de ligging van leidingen en waarnemingen."""

from __future__ import annotations

import math

from ribx_viewer.core.geometry import (
    in_netherlands,
    line_length,
    measured_from_end,
    point_at,
    ribx_line,
)
from ribx_viewer.core.model import Inspection

P1 = (100000.0, 450000.0)
P2 = (100030.0, 450040.0)


def _insp(**kwargs) -> Inspection:
    values = {"node1": "P1", "node2": "P2", "start_node": "P1"}
    values.update(kwargs)
    return Inspection(number=1, **values)


def test_curve_used():
    curve = [(0.0, 0.0), (30.0, 0.0), (30.0, 40.0)]
    assert ribx_line(_insp(curve=curve, node1_xy=P1, node2_xy=P2)) == curve


def test_unusable_curve_and_same_nodes():
    xy = (84721.5, 447313.0)
    assert ribx_line(_insp(curve=[xy], node1_xy=xy, node2_xy=xy)) is None


def test_straight_between_nodes():
    assert ribx_line(_insp(node1_xy=P1, node2_xy=P2)) == [P1, P2]


def test_nodes_too_close():
    assert ribx_line(_insp(node1_xy=P1, node2_xy=(P1[0] + 0.3, P1[1]))) is None


def test_point_at_on_bend():
    line = [(0.0, 0.0), (30.0, 0.0), (30.0, 40.0)]
    assert line_length(line) == 70.0
    assert point_at(line, 40, False) == (30.0, 10.0)


def test_from_end():
    assert measured_from_end(_insp(start_node="P2")) is True
    assert measured_from_end(_insp(start_node="P1")) is False
    line = [P1, P2]
    x, y = point_at(line, 10, True)
    assert math.isclose(math.dist((x, y), P2), 10.0)
    assert math.isclose(math.dist((x, y), P1), 40.0)


def test_clamped():
    line = [P1, P2]
    assert point_at(line, 60, False) == P2
    assert point_at(line, -1, False) == P1


def test_in_netherlands():
    assert in_netherlands((100000, 450000)) is True
    assert in_netherlands((0, 0)) is False
    assert in_netherlands((300001, 450000)) is False


def test_reversed_curve_oriented_from_node1():
    curve = [(30.0, 40.0), (15.0, 20.0), (0.0, 0.0)]
    insp = _insp(curve=curve, node1_xy=(0.0, 0.0), node2_xy=(30.0, 40.0))
    assert ribx_line(insp) == [(0.0, 0.0), (15.0, 20.0), (30.0, 40.0)]
