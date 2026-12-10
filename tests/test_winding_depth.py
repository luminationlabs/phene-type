"""The winding rule of outline hygiene (ARCHITECTURE §8 pass 2).

``normalize_directions`` winds a contour as ink or counter by how many other
contours contain one of its points.  Only a contour larger than another can
contain it: a counter whose first point is a vertex it shares with a sliver
the union left beside it is not counted inside the sliver, so it stays a
counter (serif-slab's d and g at weight 0.4, width 1.3 and x-height 366).
"""

from __future__ import annotations

from phene_type import hygiene


def _line(p0, p3):
    (x0, y0), (x3, y3) = p0, p3
    return (p0, (x0 + (x3 - x0) / 3, y0 + (y3 - y0) / 3),
            (x0 + 2 * (x3 - x0) / 3, y0 + 2 * (y3 - y0) / 3), p3)


def _polygon(points):
    return tuple(_line(points[i], points[(i + 1) % len(points)])
                 for i in range(len(points)))


# Ink, a counter inside it whose first point is its top-left corner, and a
# sliver of 5 units² sharing that corner, reaching right across the
# counter's top edge: a ray cast rightward from the shared corner crosses the
# sliver's far edge once and reads the corner inside it.
INK = _polygon([(0, -100), (300, -100), (300, 200), (0, 200)])
COUNTER = _polygon([(100, 100), (100, 0), (200, 0), (200, 100)])
SLIVER = _polygon([(100, 100), (105, 101), (105, 99)])


def _ccw(contour) -> bool:
    return hygiene.signed_area(contour) >= 0.0


def test_a_counter_sharing_its_first_point_with_a_sliver_stays_a_counter():
    ink, counter, _sliver = hygiene.normalize_directions((INK, COUNTER, SLIVER))
    assert _ccw(ink)
    assert not _ccw(counter), "the counter was wound as ink"


def test_a_contour_inside_a_larger_one_reads_as_before():
    """The rule changes only the count of smaller containers: a hole in ink
    and an island in the hole read as they always did."""
    island = _polygon([(130, 30), (170, 30), (170, 70), (130, 70)])
    ink, counter, inner = hygiene.normalize_directions(
        (INK, COUNTER, island))
    assert _ccw(ink) and not _ccw(counter) and _ccw(inner)
