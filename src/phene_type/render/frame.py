"""The frame check: how far past its frame a glyph's ink may reach.

The build driver runs it on every glyph of every renderer, after
:func:`phene_type.hygiene.clean`, whose extrema insertion makes the on-curve
points the outline's exact bounds (``docs/RENDERERS.md`` §8, ARCHITECTURE
§7.3).

The rule, stated once:

    Every on-curve point of the outline lies inside the glyph's **reach box**:
    the bounding box of the frame box (``body_left..body_right`` x
    ``descender..ascender``) together with the glyph's own centrelines, grown
    on every side by ``style.stem_width + relaxes.ink_reach * frame.upm``.

One stem width is what any stroke drawn on a centreline at the box's edge
may carry past it; a renderer that needs more declares it on the class as
``relaxes = Relaxations(ink_reach=…)``.  Everything here is pure and reads only
geometry: no glyph name, no id, no role.

Beside it, two readings the build does not check: :func:`ink_pieces` (how
many separate pieces of ink a cleaned outline draws) and
:func:`stroke_components` (how many connected strokes the skeleton has).  A
renderer that keeps the description's topology draws no more pieces than
strokes; the suite holds every shipped drawing to that
(``tests/test_ink_pieces.py``), and a renderer author can run the same
comparison on their own glyphs (``docs/RENDERERS.md`` §6).
"""

from __future__ import annotations

import math
from typing import Sequence

from phene_type.hygiene import signed_area
from phene_type.model.resolved import Cubic, ResolvedGlyph
from phene_type.render.base import Contour, FrameError, Relaxations

__all__ = ["SIDES", "check_frame", "frame_box", "ink_overflow", "ink_pieces",
           "reach_box", "stroke_components"]

#: The four sides of a box, in the order every result here lists them.
SIDES = ("left", "bottom", "right", "top")

Box = tuple[float, float, float, float]


def _extrema(cubic: Cubic) -> list[float]:
    """Parameters in (0, 1) where one coordinate of ``cubic`` turns."""
    out: list[float] = []
    for axis in (0, 1):
        p0, p1, p2, p3 = (point[axis] for point in cubic)
        # derivative / 3 = a t^2 + b t + c
        a = -p0 + 3 * p1 - 3 * p2 + p3
        b = 2 * (p0 - 2 * p1 + p2)
        c = p1 - p0
        if abs(a) < 1e-12:
            roots = [-c / b] if abs(b) > 1e-12 else []
        else:
            disc = b * b - 4 * a * c
            if disc < 0:
                roots = []
            else:
                root = math.sqrt(disc)
                roots = [(-b + root) / (2 * a), (-b - root) / (2 * a)]
        out.extend(t for t in roots if 0.0 < t < 1.0)
    return out


def _at(cubic: Cubic, t: float) -> tuple[float, float]:
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = cubic
    u = 1.0 - t
    a, b, c, d = u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t
    return (a * x0 + b * x1 + c * x2 + d * x3,
            a * y0 + b * y1 + c * y2 + d * y3)


def frame_box(glyph: ResolvedGlyph) -> Box:
    """The un-grown box: the frame box together with the centrelines' bounds.

    ``(xmin, ymin, xmax, ymax)`` in font units.  The centrelines are bounded
    exactly (their end points and turning points), not by their control
    points.
    """
    frame = glyph.frame
    xmin, xmax = frame.body_left, frame.body_right
    ymin, ymax = frame.descender, frame.ascender
    for segment in glyph.segments:
        for cubic in segment.centerline:
            points = [cubic[0], cubic[3]]
            points.extend(_at(cubic, t) for t in _extrema(cubic))
            for x, y in points:
                xmin, xmax = min(xmin, x), max(xmax, x)
                ymin, ymax = min(ymin, y), max(ymax, y)
    return (xmin, ymin, xmax, ymax)


def allowance(glyph: ResolvedGlyph, relaxes: Relaxations) -> float:
    """Font units the reach box grows by on every side."""
    return float(glyph.style.stem_width) + relaxes.ink_reach * glyph.frame.upm


def reach_box(glyph: ResolvedGlyph, relaxes: Relaxations = Relaxations()
              ) -> Box:
    """The box every on-curve point of the glyph's outline must lie in."""
    grow = allowance(glyph, relaxes)
    xmin, ymin, xmax, ymax = frame_box(glyph)
    return (xmin - grow, ymin - grow, xmax + grow, ymax + grow)


def ink_overflow(outline: Sequence[Contour], glyph: ResolvedGlyph
                 ) -> dict[str, float]:
    """How far the outline's on-curve points reach past :func:`frame_box`.

    One entry per side of :data:`SIDES`, in font units, 0.0 where the ink
    stays inside.  An empty outline overflows nowhere.
    """
    xmin, ymin, xmax, ymax = frame_box(glyph)
    over = dict.fromkeys(SIDES, 0.0)
    for contour in outline:
        for cubic in contour:
            for x, y in (cubic[0], cubic[3]):
                over["left"] = max(over["left"], xmin - x)
                over["bottom"] = max(over["bottom"], ymin - y)
                over["right"] = max(over["right"], x - xmax)
                over["top"] = max(over["top"], y - ymax)
    return over


def check_frame(outline: Sequence[Contour], glyph: ResolvedGlyph,
                relaxes: Relaxations = Relaxations(), *,
                name: str | None = None) -> None:
    """Raise :class:`FrameError` when the outline leaves its reach box.

    A glyph with no segments, or an empty outline, has nothing to check
    here; the build driver refuses an empty outline for a glyph that has
    segments before it gets this far.
    """
    if not glyph.segments or not outline:
        return
    grow = allowance(glyph, relaxes)
    over = ink_overflow(outline, glyph)
    side = max(SIDES, key=lambda key: (over[key] - grow, -SIDES.index(key)))
    excess = over[side] - grow
    if excess <= 0:
        return
    box = reach_box(glyph, relaxes)
    bound = {"left": ("x", box[0]), "bottom": ("y", box[1]),
             "right": ("x", box[2]), "top": ("y", box[3])}[side]
    stem = float(glyph.style.stem_width)
    raise FrameError(
        f"{name or glyph.name}: ink reaches {excess:.1f} font units past the "
        f"{side} of its reach box ({bound[0]} = {bound[1]:.1f}: the frame and "
        f"centrelines grown by {grow:.1f} = stem {stem:.1f} + ink_reach "
        f"{relaxes.ink_reach:g} x upm {glyph.frame.upm}); a renderer that "
        f"draws further declares it as Renderer.relaxes = "
        f"Relaxations(ink_reach=...)")


# ---------------------------------------------------------------------------
# pieces of ink against connected strokes -- a reading, not a build check
# ---------------------------------------------------------------------------

def stroke_components(glyph: ResolvedGlyph) -> int:
    """How many connected strokes the glyph's skeleton has.

    Two segments are connected when a junction lists both as members, or
    when an end of one lies on an end of the other.  An i is two (stem and
    dot), an o one, a glyph with no segments none.
    """
    parent = {segment.id: segment.id for segment in glyph.segments}

    def root(key: str) -> str:
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    for junction in glyph.junctions:
        members = [m.segment for m in junction.members if m.segment in parent]
        for member in members[1:]:
            parent[root(member)] = root(members[0])
    ends = [(segment.id, point) for segment in glyph.segments
            if segment.centerline
            for point in (segment.centerline[0][0], segment.centerline[-1][3])]
    for index, (first, a) in enumerate(ends):
        for second, b in ends[index + 1:]:
            if math.dist(a, b) < 1e-6:
                parent[root(first)] = root(second)
    return len({root(key) for key in parent})


def ink_pieces(outline: Sequence[Contour]) -> int:
    """How many separate pieces of ink a cleaned outline draws.

    The contours wound as the largest one is are the outer ones, each a
    piece; a counter is wound against them.  It reads winding, so it wants
    an outline after :func:`phene_type.hygiene.clean`, whose union and
    direction pass leave every outer contour wound one way.
    """
    areas = [signed_area(contour) for contour in outline]
    if not areas:
        return 0
    outer = math.copysign(1.0, max(areas, key=abs))
    return sum(1 for area in areas if area * outer > 0.0)
