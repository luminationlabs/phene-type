"""The start-point rule of outline hygiene (ARCHITECTURE §8).

Every contour ``clean`` returns starts at its lowest, then leftmost, on-curve
point, whatever rotation it arrived in; a tie is broken by the rotation
itself.  The rotation is the only thing that moves: segments, direction and
contour order are untouched.  The rule exists because the path-boolean
library's platform builds place redundant collinear vertices differently on
identical input, and merging one rotated the contour, so the start point --
and every byte of the charstring -- followed the platform.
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


def _rotations(contour):
    return [tuple(contour[i:]) + tuple(contour[:i]) for i in range(len(contour))]


def _lowest_leftmost(contour):
    return min((cubic[0][1], cubic[0][0]) for cubic in contour)


# A counter-clockwise outline with a slanted bottom edge (so "lowest" and
# "leftmost" name different points) and integer coordinates throughout.
OUTER = _polygon([(100, 20), (400, 0), (420, 300), (250, 500), (80, 300)])
# A clockwise hole inside it.
HOLE = _polygon([(200, 100), (180, 250), (300, 250), (320, 100)])


def test_every_rotation_cleans_to_the_same_outline():
    outputs = {hygiene.clean((rotated,), verify=False)
               for rotated in _rotations(OUTER)}
    assert len(outputs) == 1
    (out,) = outputs
    (contour,) = out
    assert (contour[0][0][1], contour[0][0][0]) == _lowest_leftmost(contour)
    assert contour[0][0] == (400.0, 0.0)


def test_rotation_moves_nothing_but_the_start():
    for rotated in _rotations(OUTER):
        (out,) = hygiene.canonical_starts((rotated,))
        assert out in _rotations(rotated)          # same cycle, same direction
        assert out[0][0] == (400, 0)


def test_contour_order_is_untouched():
    for first, second in ((OUTER, HOLE), (HOLE, OUTER)):
        out = hygiene.canonical_starts((first, second))
        assert out[0] in _rotations(first) and out[1] in _rotations(second)


def test_a_tie_at_the_lowest_point_is_broken_by_geometry():
    """A contour can pass through its lowest point twice (it touches itself
    there); which of the two passes comes first is still fixed by the
    geometry, never by the rotation the contour arrived in."""
    pinched = _polygon([(0, 0), (50, 100), (100, 100),
                        (0, 0), (-100, 100), (-50, 100)])
    outputs = {hygiene.canonical_starts((rotated,))
               for rotated in _rotations(pinched)}
    assert len(outputs) == 1
    ((contour,),) = outputs
    assert contour[0][0] == (0, 0)
    assert contour == min(r for r in _rotations(pinched) if r[0][0] == (0, 0))


def test_an_empty_contour_passes_through():
    assert hygiene.canonical_starts(((),)) == ((),)
