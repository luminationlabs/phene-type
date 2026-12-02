"""Redraw a resolved skeleton through one point mapping (ARCHITECTURE §7.3).

A renderer may move the skeleton it is given before it strokes it -- lean it,
bulge it, wobble it.  Moving only the centrelines leaves the rest of the
record stale: junction positions and member tangents, terminal positions and
directions, and counter mouths would still describe the glyph as it was.
:func:`deform` applies one mapping ``field: Point -> Point`` to everything at
once and returns a new :class:`~phene_type.model.resolved.ResolvedGlyph` whose
records agree with the moved geometry, so a renderer that redraws the skeleton
is a few lines on top of it::

    leaning = deform(glyph, lambda p: (p[0] + 0.2 * p[1], p[1]))
    return MonolineRenderer().render(leaning)

What it does to each record, and why:

* **Centrelines.**  Every cubic is split at ``t = j / subdivide`` into equal
  parameter pieces.  Each piece keeps its end points exactly as
  ``field(end point)`` and its handles as the field's Jacobian applied to the
  original handles, which makes the piece the cubic Hermite interpolant of
  ``field(original piece)``: the right points and the right tangents at both
  ends.  An affine field is therefore reproduced exactly (to rounding), and for
  any smooth field the parameter-matched error of a piece is at most
  ``max |d⁴/ds⁴ field(B(s))| / 384`` per coordinate (the Hermite remainder), so
  it falls as ``subdivide⁻⁴``.  The Jacobian is a five-point central difference
  with a quarter-unit step, exact for any field up to a quartic.  Because a
  field is a function of the point alone and each split point is computed
  once, an end point that two segments share before stays shared after, a
  closed loop stays closed, and two pieces meeting inside a cubic meet with
  one tangent.
* **``BoundarySpan.t0``/``t1``** are untouched and stay valid: the resolver and
  every reader take a segment's parameter as piecewise-uniform per cubic
  (``(index + t) / len(centerline)``, ``resolver.geometry.sub_path_param``), and
  splitting every cubic into the same number of equal-parameter pieces maps
  ``(i + t) / n`` to exactly the same number on the new centreline.
* **Junctions**: ``position`` is mapped and every member's ``tangent_deg`` is
  re-read from the new centreline end: the first cubic's tangent at a start,
  the reverse of the last one's at an end, as the resolver reads it, with one
  difference.  Where a segment's end cubic is shrunk to a point, deform reads
  past it to the first cubic that has a direction; the resolver does not, and
  records the point's zero vector, which comes out as -180 degrees.  So even
  the identity field changes such a record -- the U's arch end reads -180 as
  resolved and -90 here -- and deform's is the right one: -90 is the
  direction the stroke actually leaves the node.
  **Terminals**: ``position`` is mapped and ``direction_deg`` re-read the same
  way; ``swell``, ``style`` and the cut plane are kept.  **Counters**:
  ``opening_chord`` is mapped; ``boundary`` is kept.
* **The field must keep orientation.**  Wherever deform reads the field's
  Jacobian -- at every split point -- its determinant must be positive, or
  deform raises ``ValueError``.  A mirror, or a wave strong enough to fold
  the glyph over itself, swaps the left and right of every stroke it
  reverses, and a counter span's ``side`` would then name the wrong rail.
  Swapping the sides instead is not attempted; a fold between two split
  points is not detected.
* **Cut planes stay as resolved.**  ``shear_reference`` names a plane:
  ``horizontal``/``vertical`` are the planes of the frame's metric lines and
  body edges (ARCHITECTURE §5.2's frame-limit rule), and the frame does not
  move, so a sheared stem still ends square on the baseline, as an oblique's
  does; ``perpendicular`` is relative to the stroke and follows the re-read
  ``direction_deg`` by itself.  ``shear_angle_deg`` is a deviation from that
  plane and is kept.
* **Tapers are kept.**  ``TaperProfile.s0``/``s1`` are arc-length fractions of
  the parent edge.  A field that stretches one part of a stroke more than
  another moves where along the new stroke a given width falls, by the ratio
  of the local stretch, but the two pieces either side of a node still name the
  same fraction there, which is the agreement the slicing exists to keep.
* **``frame`` and ``style`` are unchanged.**  The result is held to account
  like any other glyph a renderer draws: the build's frame check reads the ink
  against the reach box of the glyph it handed over -- the frame and the
  centrelines as resolved, not as moved -- so a renderer whose field carries
  ink more than a stem past that box declares the ``ink_reach`` it needs, and
  hygiene counts its closed counters against the description.

A segment with no cubics, a glyph with no segments, and a loop (``start`` and
``end`` both ``None``) need nothing special: the loop's first and last points
are one point and map to one point.

Pure and deterministic, as a renderer must be: ``field`` is called on plain
tuples, results are cached in a ``dict`` keyed by the point, and nothing
depends on a name, an id or the order of a set.
"""

from __future__ import annotations

import dataclasses
import math
from typing import Callable

from phene_type.model.resolved import (
    Cubic,
    Point,
    ResolvedGlyph,
    Segment,
    Terminal,
)
from phene_type.resolver.geometry import (
    cubic_point,
    cubic_tangent,
    direction_deg,
    sub_cubic,
)

__all__ = ["deform"]

#: Step of the central-difference Jacobian, in font units.  Large enough that
#: rounding in a coordinate of a few thousand units stays near 1e-12 after
#: dividing by it, small enough that the five-point stencil's truncation
#: (fifth derivative x step⁴) is far below a unit for any field a renderer
#: would draw with.
_STEP = 0.25


class _Field:
    """``field`` with its values and Jacobians cached per point."""

    def __init__(self, field: Callable[[Point], Point]) -> None:
        self._field = field
        self._values: dict[Point, Point] = {}
        self._jacobians: dict[Point, tuple[float, float, float, float]] = {}

    def point(self, p: Point) -> Point:
        key = (float(p[0]), float(p[1]))
        found = self._values.get(key)
        if found is None:
            value = self._field(key)
            try:
                x, y = float(value[0]), float(value[1])
            except (TypeError, IndexError, ValueError):
                raise ValueError(
                    f"deform: field({key}) returned {value!r}, not a point"
                ) from None
            if not (math.isfinite(x) and math.isfinite(y)):
                raise ValueError(
                    f"deform: field({key}) returned a non-finite point "
                    f"{(x, y)}")
            found = self._values[key] = (x, y)
        return found

    def jacobian(self, p: Point) -> tuple[float, float, float, float]:
        """``(dX/dx, dX/dy, dY/dx, dY/dy)`` at ``p``, five-point stencil."""
        key = (float(p[0]), float(p[1]))
        found = self._jacobians.get(key)
        if found is None:
            columns = []
            for axis in (0, 1):
                def at(k: int) -> Point:
                    shifted = list(key)
                    shifted[axis] += k * _STEP
                    return self.point((shifted[0], shifted[1]))
                m2, m1, p1, p2 = at(-2), at(-1), at(1), at(2)
                columns.append(tuple(
                    (m2[i] - 8.0 * m1[i] + 8.0 * p1[i] - p2[i]) / (12.0 * _STEP)
                    for i in (0, 1)))
            (xx, yx), (xy, yy) = columns
            determinant = xx * yy - xy * yx
            if not determinant > 0.0:
                raise ValueError(
                    f"deform: the field's Jacobian determinant at {key} is "
                    f"{determinant:g}, not positive: the field mirrors or "
                    f"folds the glyph there.  A mirroring or folding field is "
                    f"not supported, because it swaps the left and right of "
                    f"every stroke it reverses, and the records that name a "
                    f"side (a counter span's side, which renderers read to "
                    f"pick a rail) would then name the wrong one")
            found = self._jacobians[key] = (xx, xy, yx, yy)
        return found

    def handle(self, anchor: Point, offset: Point) -> Point:
        """The mapped anchor plus the Jacobian there applied to ``offset``."""
        a, b, c, d = self.jacobian(anchor)
        moved = self.point(anchor)
        return (moved[0] + a * offset[0] + b * offset[1],
                moved[1] + c * offset[0] + d * offset[1])


def _deform_cubic(cubic: Cubic, field: _Field, pieces: int) -> list[Cubic]:
    # each split point is computed once, so neighbouring pieces share it
    # exactly; the cubic's own ends are taken as given, so pieces of
    # neighbouring cubics (and of neighbouring segments) share theirs
    knots = ([cubic[0]]
             + [cubic_point(cubic, j / pieces) for j in range(1, pieces)]
             + [cubic[3]])
    out: list[Cubic] = []
    for j in range(pieces):
        part = sub_cubic(cubic, j / pieces, (j + 1) / pieces)
        start, end = knots[j], knots[j + 1]
        out.append((
            field.point(start),
            field.handle(start, (part[1][0] - part[0][0],
                                 part[1][1] - part[0][1])),
            field.handle(end, (part[2][0] - part[3][0],
                               part[2][1] - part[3][1])),
            field.point(end),
        ))
    return out


def _is_point(cubic: Cubic) -> bool:
    """A cubic whose four points coincide: it has no direction at all."""
    return all(math.dist(cubic[0], p) <= 1e-9 for p in cubic[1:])


def _away(segment: Segment, which_end: str) -> float | None:
    """Direction pointing away from the node along the segment, degrees.

    The resolver's reading (``resolve._outgoing``) -- the first cubic's
    tangent at its start, or the reverse of the last cubic's at its end --
    except that a cubic shrunk to a point carries no direction, so this
    reading starts at the first cubic that does (the dollar's body opens with
    such a cubic at the node where the bar crosses it).  The resolver reads
    the point's zero vector there instead; see the module docstring.
    """
    drawn = [cubic for cubic in segment.centerline if not _is_point(cubic)]
    if not drawn:
        return None
    if which_end == "start":
        return direction_deg(cubic_tangent(drawn[0], 0.0))
    tangent = cubic_tangent(drawn[-1], 1.0)
    return direction_deg((-tangent[0], -tangent[1]))


def _turned(angle_deg: float, at: Point, field: _Field) -> float:
    """``angle_deg`` carried through the field's Jacobian at ``at``.

    Only reached when a record names a segment the glyph does not carry,
    which the resolver never emits; it keeps the record consistent anyway.
    """
    a, b, c, d = field.jacobian(at)
    u = (math.cos(math.radians(angle_deg)), math.sin(math.radians(angle_deg)))
    return direction_deg((a * u[0] + b * u[1], c * u[0] + d * u[1]))


def deform(glyph: ResolvedGlyph, field: Callable[[Point], Point], *,
           subdivide: int = 4) -> ResolvedGlyph:
    """``glyph`` redrawn through ``field``, every record kept consistent.

    ``field`` maps a point in font units to a point in font units and must be
    pure and smooth (it is differentiated numerically), and must keep
    orientation: a Jacobian determinant that is not positive at a split point
    raises ``ValueError``.  Every centreline cubic
    becomes ``subdivide`` cubics; see the module docstring for the accuracy
    and for what happens to each record.
    """
    if isinstance(subdivide, bool) or not isinstance(subdivide, int) \
            or subdivide < 1:
        raise ValueError(
            f"deform: subdivide must be a whole number >= 1, got {subdivide!r}")
    mapped = _Field(field)

    segments = tuple(
        dataclasses.replace(segment, centerline=tuple(
            piece for cubic in segment.centerline
            for piece in _deform_cubic(cubic, mapped, subdivide)))
        for segment in glyph.segments)
    by_id = {segment.id: segment for segment in segments}

    def away(segment_id: str, which_end: str, old: float, at: Point) -> float:
        segment = by_id.get(segment_id)
        angle = _away(segment, which_end) if segment is not None else None
        return angle if angle is not None else _turned(old, at, mapped)

    junctions = tuple(
        dataclasses.replace(
            junction,
            position=mapped.point(junction.position),
            members=tuple(
                dataclasses.replace(member, tangent_deg=away(
                    member.segment, member.which_end, member.tangent_deg,
                    junction.position))
                for member in junction.members))
        for junction in glyph.junctions)

    def outward(terminal: Terminal) -> float:
        # a terminal points OUT of the stroke: the reverse of the member
        # convention, folded into [-180, 180) as the resolver folds it
        inward = away(terminal.segment, terminal.which_end,
                      terminal.direction_deg + 180.0, terminal.position)
        return (inward + 360.0) % 360.0 - 180.0

    terminals = tuple(
        dataclasses.replace(terminal,
                            position=mapped.point(terminal.position),
                            direction_deg=outward(terminal))
        for terminal in glyph.terminals)

    counters = tuple(
        dataclasses.replace(counter, opening_chord=(
            None if counter.opening_chord is None else
            (mapped.point(counter.opening_chord[0]),
             mapped.point(counter.opening_chord[1]))))
        for counter in glyph.counters)

    return dataclasses.replace(glyph, segments=segments, junctions=junctions,
                               terminals=terminals, counters=counters)
