"""Outline hygiene: the shared, policy-free clean-up chain (ARCHITECTURE §8).

Renderers are allowed to emit overlapping contours in arbitrary directions;
this module turns that into compile-ready outlines.  The one rule that governs
everything here is that **no operation may be an aesthetic decision**: every
pass must be a no-op on outlines that are already clean, which is also what
makes ``clean(clean(x)) == clean(x)`` (the idempotence test) meaningful rather
than accidental.

The ordered passes of §8, in order and one function each:

1. :func:`union` — boolean union via ``skia-pathops``;
2. :func:`normalize_directions` — outer contours counter-clockwise, holes
   clockwise;
3. :func:`insert_extrema` — on-curve points at horizontal/vertical extremes;
4. :func:`reduce_points` — merge collinear and coincident points and drop
   degenerate segments, moving the outline by at most
   :data:`DEFAULT_TOLERANCE` units;
5. :func:`round_coordinates` — coordinates to integers;
6. :func:`check` — closed contours, nonzero area, and the raster's enclosed
   background-component count against the ResolvedGlyph's **closed** counter
   count.

After the chain reaches its fixed point, :func:`canonical_starts` starts every
contour at its lowest, then leftmost, on-curve point, so the start point --
which carries no ink but every byte of the charstring -- is fixed by the
geometry rather than by the path-boolean library's platform build.

Winding convention: ARCHITECTURE §8 fixes outer counter-clockwise / holes
clockwise, which is the TrueType convention rather than the Type 1 one; both
render identically under the nonzero rule that CFF rasterizers use, and the
document is the contract.
"""

from __future__ import annotations

import math
from functools import partial
from typing import Iterable, Sequence

import numpy as np
import pathops

from phene_type.evaluate.raster import (
    enclosed_labels,
    flatten_contours,
    polygon_bounds,
)
from phene_type.model.errors import PheneTypeError
from phene_type.model.resolved import ResolvedGlyph
from phene_type.render.base import Contour, CubicSegment, Point

__all__ = [
    "DEFAULT_TOLERANCE",
    "HygieneError",
    "canonical_starts",
    "check",
    "clean",
    "closed_counter_count",
    "count_enclosed_regions",
    "difference",
    "insert_extrema",
    "intersect",
    "normalize_directions",
    "reduce_points",
    "round_coordinates",
    "signed_area",
    "union",
]

#: Point-reduction tolerance in font units (ARCHITECTURE §8 pass 4).
DEFAULT_TOLERANCE = 0.5
#: Raster height used by the enclosed-region count of pass 6.
COUNTER_RASTER_HEIGHT = 256
#: Enclosed background components smaller than this (pixels) are antialiasing
#: noise, not counters.
_MIN_REGION_PIXELS = 6
#: A contour with less area than this (square font units) is degenerate.
_MIN_CONTOUR_AREA = 1.0
_EPS = 1e-9


class HygieneError(PheneTypeError):
    """An outline failed a hygiene sanity check (ARCHITECTURE §8 pass 6)."""


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------

def _line(p0: Point, p3: Point) -> CubicSegment:
    dx, dy = p3[0] - p0[0], p3[1] - p0[1]
    return (p0, (p0[0] + dx / 3.0, p0[1] + dy / 3.0),
            (p0[0] + 2.0 * dx / 3.0, p0[1] + 2.0 * dy / 3.0), p3)


def _reverse(contour: Contour) -> Contour:
    return tuple((c[3], c[2], c[1], c[0]) for c in reversed(contour))


def _sample(cubic: CubicSegment, t: float) -> Point:
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = cubic
    s = 1.0 - t
    a, b, c, d = s * s * s, 3.0 * s * s * t, 3.0 * s * t * t, t * t * t
    return (a * x0 + b * x1 + c * x2 + d * x3, a * y0 + b * y1 + c * y2 + d * y3)


def signed_area(contour: Contour, samples: int = 12) -> float:
    """Signed area of a closed contour; positive is counter-clockwise."""
    total = 0.0
    points: list[Point] = []
    for cubic in contour:
        points.extend(_sample(cubic, step / samples) for step in range(samples))
    for index, point in enumerate(points):
        nxt = points[(index + 1) % len(points)]
        total += point[0] * nxt[1] - nxt[0] * point[1]
    return 0.5 * total


def _is_line(cubic: CubicSegment, tolerance: float) -> bool:
    """Whether the cubic stays within ``tolerance`` of its own chord."""
    (x0, y0), c1, c2, (x3, y3) = cubic
    dx, dy = x3 - x0, y3 - y0
    length = math.hypot(dx, dy)
    if length <= _EPS:
        return max(math.hypot(c1[0] - x0, c1[1] - y0),
                   math.hypot(c2[0] - x0, c2[1] - y0)) <= tolerance
    for cx, cy in (c1, c2):
        # 3/4 bounds a cubic's deviation from its chord by its control offsets
        offset = abs((cx - x0) * dy - (cy - y0) * dx) / length
        if 0.75 * offset > tolerance:
            return False
        along = ((cx - x0) * dx + (cy - y0) * dy) / (length * length)
        if along < -tolerance / length or along > 1.0 + tolerance / length:
            return False
    return True


# ---------------------------------------------------------------------------
# pass 1: boolean union
# ---------------------------------------------------------------------------

#: Cap on the reduce/round fixed-point loop of :func:`clean` (pass 4 + 5).
_REDUCE_ROUND_PASSES = 6
#: Cap on the *whole-chain* fixed-point loop of :func:`clean` (passes 1-5).
#: Rounding to the integer grid can make two outline points that were a
#: fraction of a unit apart coincide exactly, which turns a clean contour into
#: a self-touching one that pass 1's boolean union then splits (monoline M,
#: where the left stem's top rail and the left diagonal's rail meet 0.4 units
#: apart at the cap line).  Re-running the union is the only pass that can
#: repair that, so the chain iterates itself, not just its tail.
_CHAIN_PASSES = 8

#: Slack on the union self-check, font units (rounding, flattening).
_UNION_TOLERANCE = 0.5


def _covers(result: Sequence[Contour], inputs: Sequence[Contour]) -> bool:
    """Does ``result`` reach at least as far as ``inputs`` in every direction?

    A union contains each of its inputs, so its ink bounds contain theirs and
    its area is at least the largest input's.  Both are cheap and both catch
    the failure mode this guards (see :func:`union`).
    """
    if not inputs:
        return True
    if not result:
        return False
    if _total_area(result) + _UNION_TOLERANCE < max(
            abs(signed_area(contour)) for contour in inputs):
        return False
    inner = polygon_bounds(flatten_contours(tuple(result)))
    outer = polygon_bounds(flatten_contours(tuple(inputs)))
    return (inner[0] <= outer[0] + _UNION_TOLERANCE
            and inner[1] <= outer[1] + _UNION_TOLERANCE
            and inner[2] >= outer[2] - _UNION_TOLERANCE
            and inner[3] >= outer[3] - _UNION_TOLERANCE)


#: How far either side of an outline the fill-agreement check reads, font
#: units: under half a unit, well clear of the boolean's own precision and
#: far inside any piece of ink a glyph draws.  Irrational, as are the
#: parameters below, so that no point read lands exactly on another line
#: of an outline whose points sit on the integer grid -- a point on a
#: boundary is inside or outside as the rounding falls, and the answer and
#: its operands may round it differently.
_PROBE_OFFSET = 1.0 / math.sqrt(5.0)
#: Where along each piece of an outline the check reads.
_PROBE_PARAMETERS = (1.0 - 1.0 / math.sqrt(2.0), 1.0 / math.sqrt(3.0),
                     1.0 / math.sqrt(2.0))


def _probe_points(contours: Sequence[Contour]) -> list[Point]:
    """Points :data:`_PROBE_OFFSET` either side of every piece of ``contours``.

    One pair at each of :data:`_PROBE_PARAMETERS` along each cubic, offset
    along its normal.  An answer whose boundary is wrong anywhere -- a chord
    drawn across a counter, a sliver missing between two strokes -- has a
    piece of outline there, and a point just beside it lands on the wrong
    side; a piece of an operand the answer lost entirely has the operand's
    own outline there."""
    points: list[Point] = []
    for contour in contours:
        for cubic in contour:
            (x0, y0), (x1, y1), (x2, y2), (x3, y3) = cubic
            if max(math.dist(cubic[0], point) for point in cubic[1:]) \
                    < _PROBE_OFFSET:
                # a piece shorter than the reach has no direction to read
                # across: a point beside it lands on its neighbours' lines
                continue
            for t in _PROBE_PARAMETERS:
                s = 1.0 - t
                dx = (3.0 * s * s * (x1 - x0) + 6.0 * s * t * (x2 - x1)
                      + 3.0 * t * t * (x3 - x2))
                dy = (3.0 * s * s * (y1 - y0) + 6.0 * s * t * (y2 - y1)
                      + 3.0 * t * t * (y3 - y2))
                length = math.hypot(dx, dy)
                if length <= _EPS:
                    continue
                x, y = _sample(cubic, t)
                nx = -dy / length * _PROBE_OFFSET
                ny = dx / length * _PROBE_OFFSET
                points.append((x + nx, y + ny))
                points.append((x - nx, y - ny))
    return points


def _whole(contours: Iterable[Contour],
           fill: "pathops.FillType" = pathops.FillType.WINDING) -> pathops.Path:
    """Every contour in one path, filled by the nonzero rule -- the fill skia's
    own booleans give each operand -- or by ``fill``."""
    path = pathops.Path(fillType=fill)
    pen = path.getPen()
    for contour in contours:
        if contour:
            _to_path(contour).draw(pen)
    return path


def _fill_agrees(result: Sequence[Contour], operands: Sequence[Contour],
                 inside) -> bool:
    """Is ``result`` ink exactly where ``inside`` says the operation's ink is?

    Read at :func:`_probe_points` beside every piece of the result and of the
    operands.  ``inside(points)`` is the answer at each point by the winding
    rule on the operands themselves (``pathops.Path.contains``, which counts
    crossings and shares nothing with the boolean engine), so the check is
    independent of the boolean it judges.  An area comparison cannot do this: a union
    that draws a chord across a counter and drops a sliver elsewhere can come
    out within a percent of the right area.
    """
    points = _probe_points(tuple(result) + tuple(operands))
    drawn = _inside(_whole(result), points)
    if drawn != inside(points):
        return False
    # and no point is inked twice: two answer contours laid over each other
    # fill the right ink and are still no outline (a stroke left unjoined
    # to the next, its edge drawn across the ink), and only there do the
    # even-odd and nonzero fills of the answer part
    return drawn == _inside(_whole(result, pathops.FillType.EVEN_ODD), points)


def _inside(path: pathops.Path, points: Sequence[Point]) -> list[bool]:
    """``path.contains`` at every point.  The playground's pathops port
    answers a whole list in one call (``contains_each``, which skia-pathops
    does not have); skia-pathops is asked one point at a time."""
    each = getattr(path, "contains_each", None)
    if each is not None:
        return list(each(points))
    return [path.contains(point) for point in points]


def _to_path(contour: Contour) -> pathops.Path:
    path = pathops.Path()
    pen = path.getPen()
    pen.moveTo(contour[0][0])
    for _, c1, c2, p3 in contour:
        pen.curveTo(c1, c2, p3)
    pen.closePath()
    return path


def _from_path(path: pathops.Path) -> tuple[Contour, ...]:
    contours: list[Contour] = []
    current: list[CubicSegment] = []
    start: Point | None = None
    point: Point | None = None
    for verb, points in path.segments:
        if verb == "moveTo":
            start = (float(points[0][0]), float(points[0][1]))
            point = start
            current = []
        elif verb == "lineTo":
            assert point is not None
            nxt = (float(points[0][0]), float(points[0][1]))
            current.append(_line(point, nxt))
            point = nxt
        elif verb == "curveTo":
            assert point is not None
            c1 = (float(points[0][0]), float(points[0][1]))
            c2 = (float(points[1][0]), float(points[1][1]))
            nxt = (float(points[2][0]), float(points[2][1]))
            current.append((point, c1, c2, nxt))
            point = nxt
        elif verb == "qCurveTo":
            # skia degrades some cubics to quadratics; every quadratic is a
            # cubic exactly, so the conversion loses nothing.
            assert point is not None
            controls = [(float(x), float(y)) for x, y in points]
            on_curve = controls.pop()
            for index, control in enumerate(controls):
                end = (on_curve if index == len(controls) - 1
                       else ((control[0] + controls[index + 1][0]) / 2.0,
                             (control[1] + controls[index + 1][1]) / 2.0))
                current.append((
                    point,
                    (point[0] + 2.0 / 3.0 * (control[0] - point[0]),
                     point[1] + 2.0 / 3.0 * (control[1] - point[1])),
                    (end[0] + 2.0 / 3.0 * (control[0] - end[0]),
                     end[1] + 2.0 / 3.0 * (control[1] - end[1])),
                    end))
                point = end
        elif verb in ("closePath", "endPath"):
            if start is not None and point is not None and point != start:
                current.append(_line(point, start))
            if current:
                contours.append(tuple(current))
            current, start, point = [], None, None
        else:  # pragma: no cover - pathops emits no other verbs for us
            raise HygieneError(f"unexpected path verb {verb!r} from pathops")
    if current:
        contours.append(tuple(current))
    return tuple(contours)


def _reversed(contour: Contour) -> Contour:
    return tuple((piece[3], piece[2], piece[1], piece[0])
                 for piece in reversed(contour))


def _total_area(contours: Sequence[Contour]) -> float:
    return sum(abs(signed_area(contour)) for contour in contours)


def union(contours: Iterable[Contour]) -> tuple[Contour, ...]:
    """Boolean union of every contour (ARCHITECTURE §8 pass 1, decision 10).

    Each input contour is treated as a solid piece of ink, so the caller must
    hand over consistently wound contours — the monoline renderer normalizes
    every stroke to counter-clockwise for exactly this reason.  Overlaps, self
    intersections and duplicate contours all collapse here.

    **Self-check.** A union can never enclose less area than its largest input.
    skia-pathops can silently violate that when two inputs share *exactly*
    coincident geometry, which monoline manufactures by construction: every
    member ending at a junction is capped with a semicircle of the same radius
    about the same node, so two strokes meeting there present two arcs of one
    identical circle (the docstring of ``monoline._cap`` calls this "the caps
    of every member union into one disc").  Measured on w: the union drops a
    whole limb and returns a 64-unit² sliver.  Re-running the same
    boolean with the inputs wound the other way resolves the degeneracy — skia
    works in a y-down frame, so our counter-clockwise is its clockwise — and
    its output winding is unchanged (``fix_winding``), so the retry is a pure
    robustness measure and deterministic.  If neither pass validates, the
    larger is returned and the caller's sanity pass reports it.

    **The same degeneracy can RAISE instead of lying.**  The humanist genome's
    ``four`` (three contours whose every *pair* unions cleanly) makes skia's
    simplify give up with ``PathOpsError``.  It is the same coincident-geometry
    class and the same retry clears it, so the retry covers the raising path
    too -- a general robustness measure in the one module that talks to skia,
    never a per-letter branch.  If both windings
    raise, the error propagates: that would be a real defect and must not be
    swallowed.

    **Bounds and area are not enough: the answer's fill is read too.**  Two
    rings that touch at one point, each stroked as two halves, present four
    butt ends on one line where the rings meet (the eight's waist).  skia
    can answer that with an outline that keeps its bounds and its largest
    operand's area and is still wrong: under surprise dials on the neutral
    grotesque it drew a chord across the upper counter and filled it (seed
    28), or dropped a sliver of ink beside the waist and opened a third
    counter (seed 13), and the build refused the eight.  So an answer that
    passes :func:`_covers` must also agree, beside every piece of its own
    outline and of its operands, with the operands' own fill by the winding
    rule (:func:`_fill_agrees`); where it does not, the reversed winding is
    tried and taken only if it agrees.

    **Near-coincident arcs.**  Two round caps of one radius about one node,
    moved a fraction of a unit apart, are the other input skia answers
    wrongly, and the reversed winding does not mend it: the monoline D
    under a wave about 12 units across and 8 up came back with its counter
    joined to the outside by a slit at a corner (reversed, a notch and a 7
    unit² sliver there), and the handdrawn N at no wobble as two contours
    laid over each other, the right ink but its diagonal's edge drawn
    across the stem, 7 units inside the stroke's boundary.  So an answer
    must also ink no point twice (its even-odd and nonzero fills agree at
    every read: a zero-width slit skia leaves where two halves meet, which
    the later passes remove, changes neither), and after the reversed
    winding the operands are snapped to a 1/64-unit grid
    (:func:`_snapped`), where nearly coincident arcs either coincide or
    stand apart, and unioned both ways; the first answer that agrees is
    taken.  Where none agrees the first answer stands, as it did before the
    check, and the caller's sanity pass reports it.

    **The retries follow a first answer that fails its bounds too** (rule,
    2026-12-09).  A first answer that lost ink outside its operands' bounds,
    or that raised, went straight to the reversed winding, which was taken
    on its bounds alone and never read for its fill: on ``humanist``'s z
    under ``monoline``, whose diagonal and base bar end in two round caps of
    one radius about one node, the first answer failed its bounds and the
    reversed one kept them while dropping the whole base bar (and winding a
    158 unit² lens at the cap as a hole); the snapped operands answered it
    whole.  Every answer now goes through the same chain -- reversed,
    snapped, snapped reversed -- and the first that keeps its bounds and
    agrees with the operands' fill is taken; only where none does is the
    old fallback used.
    """
    kept = [contour for contour in contours if contour]
    if not kept:
        return ()
    out: tuple[Contour, ...] | None = None
    try:
        out = _skia_union(kept, reverse=False)
    except pathops.PathOpsError:
        pass
    inside = partial(_inside, _whole(kept))
    if out is not None and _covers(out, kept) \
            and _fill_agrees(out, kept, inside):
        return out
    snapped = [_snapped(contour) for contour in kept]
    for operands, reverse in ((kept, True), (snapped, False),
                              (snapped, True)):
        try:
            other = _skia_union(operands, reverse=reverse)
        except pathops.PathOpsError:
            continue
        if _covers(other, kept) and _fill_agrees(other, kept, inside):
            return other
    if out is not None and _covers(out, kept):
        return out
    other = _skia_union(kept, reverse=True)
    if out is None or _covers(other, kept):
        return other
    return other if _total_area(other) > _total_area(out) else out


#: The grid a union's operands are snapped to on its last retries, font
#: units: a sixty-fourth, far under the unit pass 5 rounds an outline to.
_SNAP = 1.0 / 64.0


def _snapped(contour: Contour) -> Contour:
    """``contour`` with every point on the :data:`_SNAP` grid, where two
    arcs that nearly coincide either coincide or stand apart."""
    return tuple(tuple((round(x / _SNAP) * _SNAP, round(y / _SNAP) * _SNAP)
                       for x, y in cubic) for cubic in contour)


def union_with_pieces(operands: Sequence[Contour], pieces: Sequence[Contour]
                      ) -> tuple[Contour, ...]:
    """:func:`union` of a clean outline and solid pieces laid over it,
    refused where the answer drops ink.

    ``operands`` is every contour, in the order :func:`union` is to see
    them; ``pieces`` names those that are solid pieces with no counter of
    their own -- the serif renderer's slabs -- and the rest are the body,
    an outline that is already a union (its counters wound against its
    outer contours).  :func:`union`'s
    self-check reads bounds and the largest operand's area, and skia's
    multi-operand union can drop a piece that changes neither: measured on
    ``serif-slab``'s V (its body and two head slabs), the answer came
    back as three contours enclosing 139,862 unit² where the union is
    146,671, a wedge of the right stroke under its slab simply absent and
    drawn white.  So the answer must hold the body's whole net area and
    every piece's ink (:func:`_holds`); where it does not, the pieces are
    laid on one at a time, which presents skia one outline and one slab per
    call.  Kept apart from :func:`union`: applied to every union the same
    reading moves glyphs the shipped builds draw today (neutral-grotesque's
    D, the monoline A and less among them), whether or not those lose ink
    worth drawing, and that is a change of its own.
    """
    operands = [contour for contour in operands if contour]
    solid = set(pieces)
    body = [contour for contour in operands if contour not in solid]
    pieces = [contour for contour in operands if contour in solid]
    out = union(operands)
    if _holds(out, body, pieces):
        return out
    acc: tuple[Contour, ...] = tuple(body)
    for piece in pieces:
        for reverse in (False, True):
            try:
                step = _skia_union(list(acc) + [piece], reverse=reverse)
            except pathops.PathOpsError:
                continue
            if _holds(step, acc, [piece]):
                acc = step
                break
        else:
            return out                    # the caller's sanity pass reports it
    return acc


def _skia_union(kept: Sequence[Contour], *, reverse: bool
                ) -> tuple[Contour, ...]:
    result = pathops.Path()
    pathops.union([_to_path(_reversed(c) if reverse else c) for c in kept],
                  result.getPen())
    return _from_path(result)


#: Ink a piece may leave outside the union, unit² (flattening slivers, not
#: a missing piece); the body's net area is held to the same slack.
_UNION_MISSING = 2.0


def _net_area(contours: Sequence[Contour]) -> float:
    return abs(sum(signed_area(contour) for contour in contours))


def _holds(result: Sequence[Contour], body: Sequence[Contour],
           pieces: Sequence[Contour]) -> bool:
    """Does ``result`` hold the body's net area and every piece's ink?

    Each piece is read by one two-operand difference against the result,
    the case skia handles."""
    if _net_area(result) < _net_area(body) - _UNION_MISSING:
        return False
    whole = pathops.Path()
    pen = whole.getPen()
    for contour in result:
        _to_path(contour).draw(pen)
    for piece in pieces:
        try:
            missing = pathops.op(_to_path(piece), whole,
                                 pathops.PathOp.DIFFERENCE)
        except pathops.PathOpsError:
            return False
        if _total_area(_from_path(missing)) > _UNION_MISSING:
            return False
    return True


def _contained(result: Sequence[Contour], subject: Sequence[Contour]) -> bool:
    """Does ``result`` stay inside ``subject``, in area and in bounds?

    An intersection is a subset of each of its operands, so it can never
    enclose more area than the subject nor reach outside the subject's bounds.
    The mirror of :func:`_covers`, and it guards the same skia failure from the
    other side.
    """
    if not result:
        return True
    if _total_area(result) > _total_area(subject) + _UNION_TOLERANCE:
        return False
    inner = polygon_bounds(flatten_contours(tuple(result)))
    outer = polygon_bounds(flatten_contours(tuple(subject)))
    return (inner[0] >= outer[0] - _UNION_TOLERANCE
            and inner[1] >= outer[1] - _UNION_TOLERANCE
            and inner[2] <= outer[2] + _UNION_TOLERANCE
            and inner[3] <= outer[3] + _UNION_TOLERANCE)


def intersect(subject: Iterable[Contour], clip: Iterable[Contour]
              ) -> tuple[Contour, ...]:
    """Boolean intersection of two contour sets.

    Not part of the §8 chain — it and :func:`difference` are the shared boolean
    primitives a renderer needs when a construction has to be trimmed.  They
    live here so there is exactly one place in the codebase that talks to
    ``skia-pathops``.

    **Self-check, the mirror of :func:`union`'s.**  An intersection cannot
    enclose more area than its subject nor reach outside its bounds, and skia
    can silently violate that on the same coincident-geometry degeneracy the
    union guards — measured on a bowl whose union left two sub-unit slivers, a
    box intersect returned an outline of 2.3x the subject's area reaching 700
    units above it.  A union guarded on one side and an intersect guarded on
    neither is not a policy; the retry is the same reversed-winding pass, and
    if that fails too the subject is returned untrimmed, because ink that was
    never checked is still ink and an outline that grew under an intersect is
    not.  The raising path is covered by the same retry, on
    :func:`union`'s own precedent.
    """
    kept = [tuple(contour) for contour in subject if contour]
    clip_paths = [_to_path(contour) for contour in clip if contour]
    if not kept or not clip_paths:
        return ()
    for contours in (kept, [_reversed(contour) for contour in kept]):
        result = pathops.Path()
        try:
            pathops.intersection([_to_path(contour) for contour in contours],
                                 clip_paths, result.getPen())
        except pathops.PathOpsError:
            continue
        out = _from_path(result)
        if _contained(out, kept):
            return out
    return tuple(kept)


def _skia_difference(subject: Sequence[Contour], clip: Sequence[Contour]
                     ) -> tuple[Contour, ...]:
    result = pathops.Path()
    pathops.difference([_to_path(contour) for contour in subject],
                       [_to_path(contour) for contour in clip], result.getPen())
    return _from_path(result)


def difference(subject: Iterable[Contour], clip: Iterable[Contour]
               ) -> tuple[Contour, ...]:
    """Boolean subtraction: ``subject`` minus ``clip`` (see :func:`intersect`).

    **Self-check: the answer's fill is read against the operands'.**  skia's
    difference against a clip of several overlapping contours can return
    the wrong regions: the inline eight under demo-contrast at
    ``axes.contrast`` 0.4, its body minus the four overlapping halves of
    its two rings' lines, came back with the lower ring's inner ink as
    paper and its counter as ink.  An area comparison cannot see that --
    the swapped regions' signed areas nearly cancel -- so the answer is
    read just under half a unit either side of every piece of its own
    outline and of the operands' (:func:`_fill_agrees`): ink must stand
    exactly where the
    subject is ink and the clip is not, by the winding rule on each.  An
    answer that disagrees is computed again against the clip unioned first
    (one clean shape, the case skia handles), then with every contour wound
    the other way, and the first answer that agrees is taken.  Where none
    agrees the first answer stands, as before the check, and the caller's
    sanity pass reports it; where skia raises on every attempt, the first
    error propagates.
    """
    kept = [tuple(contour) for contour in subject if contour]
    cut = [tuple(contour) for contour in clip if contour]
    if not kept:
        return ()
    if not cut:
        return tuple(kept)
    whole_subject, whole_clip = _whole(kept), _whole(cut)

    def inside(points: Sequence[Point]) -> list[bool]:
        return [ink and not hole for ink, hole in
                zip(_inside(whole_subject, points), _inside(whole_clip, points))]

    first: tuple[Contour, ...] | None = None
    error: pathops.PathOpsError | None = None
    attempts = (
        lambda: _skia_difference(kept, cut),
        lambda: _skia_difference(kept, union(cut)),
        lambda: _skia_difference([_reversed(c) for c in kept],
                                 [_reversed(c) for c in cut]),
    )
    for attempt in attempts:
        try:
            out = attempt()
        except pathops.PathOpsError as raised:
            error = error or raised
            continue
        if first is None:
            first = out
        if _fill_agrees(out, kept + cut, inside):
            return out
    if first is None:
        assert error is not None
        raise error
    return first


# ---------------------------------------------------------------------------
# pass 2: direction normalization
# ---------------------------------------------------------------------------

def _polygon(contour: Contour) -> np.ndarray:
    """Flattened outline of one contour, for containment tests.

    A boolean union can leave a sliver whose flattened form has fewer than
    three distinct points; ``flatten_contours`` drops it entirely, so the
    fallback here rebuilds a polygon from the contour's own on-curve points.
    Such a contour is degenerate and pass 6 (:func:`check`) will say so with a
    useful message — this only keeps pass 2 from failing first with an opaque
    index error.
    """
    polygons = flatten_contours([contour], flatness=0.05)
    if polygons:
        return polygons[0]
    return np.array([cubic[0] for cubic in contour] or [(0.0, 0.0)],
                    dtype=np.float64)


def _contains(polygon: np.ndarray, point: Point) -> bool:
    """Ray-casting point-in-polygon; the point is never on the boundary here."""
    x, y = point
    xs, ys = polygon[:, 0], polygon[:, 1]
    xs2, ys2 = np.roll(xs, -1), np.roll(ys, -1)
    straddles = (ys > y) != (ys2 > y)
    if not straddles.any():
        return False
    with np.errstate(divide="ignore", invalid="ignore"):
        crossing_x = xs + (y - ys) * (xs2 - xs) / (ys2 - ys)
    return bool(np.count_nonzero(straddles & (crossing_x > x)) % 2 == 1)


def normalize_directions(contours: Sequence[Contour]) -> tuple[Contour, ...]:
    """Outer contours counter-clockwise, holes clockwise (§8 pass 2).

    Nesting depth decides: after the union no two contours cross, so a single
    point of one contour is inside another or not, and the parity of how many
    contours contain it says whether it is ink or counter.

    **Only a contour larger than another can contain it.**  A contour nested
    inside another encloses less area than it, so a smaller one is never
    counted, whatever the ray cast says.  The probe is the contour's first
    point, a vertex, and the union can leave it shared with a sliver where
    two strokes meet: the ray cast from a shared vertex can count it inside
    the sliver, and a counter read one level too deep is wound as ink
    (serif-slab's d and g at weight 0.4, width 1.3 and x-height 366: the
    counter's first point shared with a 6 unit² sliver where the bowl meets
    the stem, read 2026-12-08).  Only that miscount changes: a contour no
    smaller one was counted around reads exactly as before.
    """
    contours = tuple(contours)
    if not contours:
        return ()
    polygons = [_polygon(contour) for contour in contours]
    sizes = [abs(signed_area(contour)) for contour in contours]
    out: list[Contour] = []
    for index, contour in enumerate(contours):
        probe = contour[0][0]
        depth = sum(1 for other, polygon in enumerate(polygons)
                    if other != index and sizes[other] > sizes[index]
                    and _contains(polygon, probe))
        want_ccw = depth % 2 == 0
        area = signed_area(contour)
        out.append(contour if (area >= 0.0) == want_ccw else _reverse(contour))
    return tuple(out)


# ---------------------------------------------------------------------------
# pass 3: extrema insertion
# ---------------------------------------------------------------------------

def _extrema_parameters(cubic: CubicSegment) -> tuple[float, ...]:
    """Interior ``t`` where the cubic's x or y derivative vanishes."""
    found: list[float] = []
    for axis in (0, 1):
        p0, c1, c2, p3 = (point[axis] for point in cubic)
        a = c1 - p0
        b = c2 - c1
        c = p3 - c2
        qa = a - 2.0 * b + c
        qb = 2.0 * (b - a)
        qc = a
        if abs(qa) <= _EPS:
            if abs(qb) > _EPS:
                found.append(-qc / qb)
            continue
        disc = qb * qb - 4.0 * qa * qc
        if disc < 0.0:
            continue
        root = math.sqrt(disc)
        found.extend(((-qb + root) / (2.0 * qa), (-qb - root) / (2.0 * qa)))
    inside = sorted(t for t in found if 1e-6 < t < 1.0 - 1e-6)
    # collapse near-duplicates so a double root does not split twice
    unique: list[float] = []
    for t in inside:
        if not unique or t - unique[-1] > 1e-6:
            unique.append(t)
    return tuple(unique)


def _split(cubic: CubicSegment, t: float) -> tuple[CubicSegment, CubicSegment]:
    p0, p1, p2, p3 = cubic
    a = (p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t)
    b = (p1[0] + (p2[0] - p1[0]) * t, p1[1] + (p2[1] - p1[1]) * t)
    d = (p2[0] + (p3[0] - p2[0]) * t, p2[1] + (p3[1] - p2[1]) * t)
    e = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
    f = (b[0] + (d[0] - b[0]) * t, b[1] + (d[1] - b[1]) * t)
    g = (e[0] + (f[0] - e[0]) * t, e[1] + (f[1] - e[1]) * t)
    return (p0, a, e, g), (g, f, d, p3)


def insert_extrema(contours: Sequence[Contour]) -> tuple[Contour, ...]:
    """Put on-curve points at every horizontal and vertical extreme (§8 pass 3).

    A segment that is already a straight line has no interior extreme by this
    test, so lines are never split — which is what keeps the pass a no-op on
    clean outlines.
    """
    out: list[Contour] = []
    for contour in contours:
        pieces: list[CubicSegment] = []
        for cubic in contour:
            parameters = _extrema_parameters(cubic)
            remaining = cubic
            consumed = 0.0
            for t in parameters:
                local = (t - consumed) / (1.0 - consumed)
                if not 1e-6 < local < 1.0 - 1e-6:
                    continue
                head, remaining = _split(remaining, local)
                pieces.append(head)
                consumed = t
            pieces.append(remaining)
        out.append(tuple(pieces))
    return tuple(out)


# ---------------------------------------------------------------------------
# pass 4: point reduction
# ---------------------------------------------------------------------------

def _is_needle(first: CubicSegment, second: CubicSegment, tolerance: float,
               samples: int = 9) -> bool:
    """Whether ``second`` retraces ``first`` to within ``tolerance`` — a spike.

    A boolean union leaves one wherever two strokes touch along a line instead
    of crossing: the boundary walks out along one stroke's edge and back along
    the other's, enclosing a sliver thinner than a unit.  Such a sliver holds
    no ink any rasterizer can draw, and the union itself removes it on a second
    run — so leaving it in would break the chain's idempotence as well as ship
    an unrepresentable feature.
    """
    for step in range(samples + 1):
        t = step / samples
        a = _sample(first, 1.0 - t)
        b = _sample(second, t)
        if math.hypot(a[0] - b[0], a[1] - b[1]) > tolerance:
            return False
    return True


def _drop_needles(contour: Contour, tolerance: float) -> Contour:
    """Remove pairs of consecutive segments that retrace each other."""
    current = list(contour)
    changed = True
    while changed and len(current) >= 4:
        changed = False
        count = len(current)
        for index in range(count):
            following = (index + 1) % count
            if not _is_needle(current[index], current[following], tolerance):
                continue
            keep = [current[(following + 1 + step) % count]
                    for step in range(count - 2)]
            # the pair's two loose ends were within tolerance of each other;
            # close the gap so the contour stays continuous
            anchor = current[index][0]
            first = keep[0]
            keep[0] = (anchor, first[1], first[2], first[3])
            last = keep[-1]
            keep[-1] = (last[0], last[1], last[2], anchor)
            current = keep
            changed = True
            break
    return tuple(current)


def _merge_once(contour: Contour, tolerance: float) -> Contour | None:
    """One merge of two consecutive collinear line segments, or ``None``."""
    count = len(contour)
    if count < 3:
        return None
    for index in range(count):
        first = contour[index]
        second = contour[(index + 1) % count]
        if not (_is_line(first, tolerance) and _is_line(second, tolerance)):
            continue
        p0, joint, p3 = first[0], first[3], second[3]
        dx, dy = p3[0] - p0[0], p3[1] - p0[1]
        length = math.hypot(dx, dy)
        if length <= _EPS:
            continue
        deviation = abs((joint[0] - p0[0]) * dy - (joint[1] - p0[1]) * dx) / length
        if deviation > tolerance:
            continue
        # both pieces must run forwards along the merged chord
        forward = all(0.0 - _EPS <= ((point[0] - p0[0]) * dx
                                     + (point[1] - p0[1]) * dy) / (length * length)
                      <= 1.0 + _EPS for point in (joint,))
        if not forward:
            continue
        merged = _line(p0, p3)
        rest = [contour[(index + 2 + step) % count] for step in range(count - 2)]
        return (merged, *rest)
    return None


def _drop_degenerate(contour: Contour, tolerance: float) -> Contour:
    """Remove segments that fit inside a ``tolerance`` disc, keeping closure."""
    kept: list[CubicSegment] = []
    for cubic in contour:
        extent = max(math.hypot(point[0] - cubic[0][0], point[1] - cubic[0][1])
                     for point in cubic[1:])
        if extent <= tolerance and len(contour) - len(kept) > 3:
            continue
        if kept and kept[-1][3] != cubic[0]:
            previous = kept[-1]
            kept[-1] = (previous[0], previous[1], previous[2], cubic[0])
        kept.append(cubic)
    if not kept:
        return contour
    if kept[-1][3] != kept[0][0]:
        last = kept[-1]
        kept[-1] = (last[0], last[1], last[2], kept[0][0])
    return tuple(kept)


def reduce_points(contours: Sequence[Contour], *,
                  tolerance: float = DEFAULT_TOLERANCE) -> tuple[Contour, ...]:
    """Merge collinear points and drop degenerate segments (§8 pass 4).

    The outline never moves by more than ``tolerance``: a joint is removed only
    when it lies within that distance of the chord that replaces it, and a
    segment is dropped only when the whole segment fits inside a disc of that
    radius.
    """
    out: list[Contour] = []
    for contour in contours:
        current = _drop_needles(_drop_degenerate(contour, tolerance), tolerance)
        for _ in range(len(current) + 1):
            merged = _merge_once(current, tolerance)
            if merged is None:
                break
            current = merged
        if _fits_in_tolerance(current, tolerance):
            continue  # a whole contour smaller than the tolerance is not ink
        out.append(current)
    return tuple(out)


def _fits_in_tolerance(contour: Contour, tolerance: float) -> bool:
    """Whether the entire contour fits inside a ``tolerance``-sized box."""
    xs = [point[0] for cubic in contour for point in cubic]
    ys = [point[1] for cubic in contour for point in cubic]
    return (max(xs) - min(xs) <= 2.0 * tolerance
            and max(ys) - min(ys) <= 2.0 * tolerance)


# ---------------------------------------------------------------------------
# pass 5: rounding
# ---------------------------------------------------------------------------

def _round(value: float) -> float:
    """Round half away from zero, so the result never depends on the platform."""
    return float(math.floor(value + 0.5) if value >= 0 else math.ceil(value - 0.5))


def _is_straight(cubic: CubicSegment) -> bool:
    """Whether all four points of the segment are exactly collinear."""
    (x0, y0), _, _, (x3, y3) = cubic
    dx, dy = x3 - x0, y3 - y0
    scale = max(abs(dx), abs(dy), 1.0)
    for cx, cy in cubic[1:3]:
        if abs((cx - x0) * dy - (cy - y0) * dx) > 1e-9 * scale * scale:
            return False
    return True


def round_coordinates(contours: Sequence[Contour]) -> tuple[Contour, ...]:
    """Round every coordinate to an integer (§8 pass 5).

    Straight segments are then rewritten with their control points at the
    *rounded* thirds of the integer chord.  That canonicalization is what makes
    the whole chain a fixpoint: without it a line inherited from a curve keeps
    whatever control points the curve had, and a second run — where the same
    line arrives from the boolean union as a genuine ``lineTo`` — would place
    them one unit apart.

    Segments and contours that collapse under rounding are dropped: an outline
    carrying a zero-area contour is not compile-ready, and a counter smaller
    than one square unit is not representable at this UPM.
    """
    out: list[Contour] = []
    for contour in contours:
        rounded: list[CubicSegment] = []
        for cubic in contour:
            snapped = tuple((_round(x), _round(y)) for x, y in cubic)
            if len(set(snapped)) == 1:
                continue  # the whole segment rounded onto one point
            if _is_straight(snapped):  # type: ignore[arg-type]
                line = _line(snapped[0], snapped[3])  # type: ignore[index]
                snapped = (line[0], (_round(line[1][0]), _round(line[1][1])),
                           (_round(line[2][0]), _round(line[2][1])), line[3])
            rounded.append(snapped)  # type: ignore[arg-type]
        if len(rounded) < 2 or abs(signed_area(tuple(rounded))) < _MIN_CONTOUR_AREA:
            continue
        if rounded[-1][3] != rounded[0][0]:
            last = rounded[-1]
            rounded[-1] = (last[0], last[1], last[2], rounded[0][0])
        for index in range(len(rounded) - 1):
            if rounded[index][3] != rounded[index + 1][0]:
                following = rounded[index + 1]
                rounded[index + 1] = (rounded[index][3], following[1],
                                      following[2], following[3])
        out.append(tuple(rounded))
    return tuple(out)


# ---------------------------------------------------------------------------
# pass 6: sanity
# ---------------------------------------------------------------------------

def _fill_mask(contours: Sequence[Contour], height_px: int) -> np.ndarray:
    """Binary ink mask of the outline at roughly ``height_px`` rows."""
    from phene_type.evaluate.raster import rasterize_contours

    polygons = flatten_contours(contours, flatness=0.05)
    if not polygons:
        return np.zeros((1, 1), dtype=bool)
    xmin, ymin, xmax, ymax = polygon_bounds(polygons)
    span = max(xmax - xmin, ymax - ymin, 1.0)
    scale = height_px / span
    margin = 2
    width = int(math.ceil((xmax - xmin) * scale)) + 2 * margin
    height = int(math.ceil((ymax - ymin) * scale)) + 2 * margin
    coverage = rasterize_contours(
        contours, width=width, height=height, sx=scale, sy=scale,
        tx=-xmin * scale + margin, ty=-ymin * scale + margin)
    return coverage > 0.5


def count_enclosed_regions(contours: Sequence[Contour], *,
                           height_px: int = COUNTER_RASTER_HEIGHT) -> int:
    """Enclosed background components of the rasterized outline (TEST-PLAN §f0).

    The background's 8-connected components are labelled; the ones the canvas
    border reaches (the rasterizer keeps it clear by a margin) are the outer
    sea, and what is left are the counters.
    """
    ink = _fill_mask(contours, height_px)
    labels, enclosed = enclosed_labels(~ink)
    sizes = np.bincount(labels.ravel(), minlength=len(enclosed) + 1)
    return sum(1 for label in enclosed
               if int(sizes[label]) >= _MIN_REGION_PIXELS)


def closed_counter_count(glyph: ResolvedGlyph) -> int:
    """How many ``closed`` counters the resolved glyph declares."""
    return sum(1 for counter in glyph.counters if counter.type == "closed")


def check(contours: Sequence[Contour], *, glyph: ResolvedGlyph | None = None,
          closed_counters: int | None = None, name: str = "<glyph>") -> None:
    """Sanity pass (§8 pass 6); raises :class:`HygieneError` on failure."""
    for index, contour in enumerate(contours):
        if not contour:
            raise HygieneError(f"{name}: contour {index} is empty")
        if contour[-1][3] != contour[0][0]:
            raise HygieneError(
                f"{name}: contour {index} is not closed "
                f"({contour[-1][3]} != {contour[0][0]})")
        for previous, following in zip(contour, contour[1:]):
            if previous[3] != following[0]:
                raise HygieneError(
                    f"{name}: contour {index} is broken between segments "
                    f"({previous[3]} != {following[0]})")
        if abs(signed_area(contour)) < _MIN_CONTOUR_AREA:
            raise HygieneError(
                f"{name}: contour {index} has effectively zero area")
    expected = closed_counters
    if expected is None and glyph is not None:
        expected = closed_counter_count(glyph)
    if expected is not None and contours:
        found = count_enclosed_regions(contours)
        if found != expected:
            raise HygieneError(
                f"{name}: rasterized outline encloses {found} region(s) but the "
                f"resolved glyph declares {expected} closed counter(s)")


# ---------------------------------------------------------------------------
# canonical start point
# ---------------------------------------------------------------------------

def canonical_starts(contours: Sequence[Contour]) -> tuple[Contour, ...]:
    """Start every closed contour at its lowest, then leftmost, on-curve point.

    Where a contour starts is a representation choice, not ink, and the chain
    above leaves it to whatever skia-pathops and :func:`_merge_once` happen to
    do: a merge rotates the contour to begin at the merged chord, so one
    redundant collinear vertex in the union's output -- which skia's
    platform builds place differently on identical input -- moves the start
    and with it every byte of the charstring.  Rotating to a point fixed by
    the geometry alone takes that choice away; the segments, their direction
    and the contour order are untouched.
    """
    out: list[Contour] = []
    for contour in contours:
        if not contour:
            out.append(contour)
            continue
        lowest = min((cubic[0][1], cubic[0][0]) for cubic in contour)
        # a contour can pass through its lowest point twice; the rotation
        # itself breaks that tie, so the choice is still geometry alone
        out.append(min(tuple(contour[index:]) + tuple(contour[:index])
                       for index, cubic in enumerate(contour)
                       if (cubic[0][1], cubic[0][0]) == lowest))
    return tuple(out)


# ---------------------------------------------------------------------------
# the chain
# ---------------------------------------------------------------------------

def clean(contours: Iterable[Contour], *, glyph: ResolvedGlyph | None = None,
          tolerance: float = DEFAULT_TOLERANCE, verify: bool = True,
          name: str | None = None,
          closed_counters: int | None = None) -> tuple[Contour, ...]:
    """Run the whole §8 chain; ``verify`` toggles the pass-6 sanity checks.

    ``closed_counters``, when given, is the count the sanity pass checks the
    outline against instead of ``glyph``'s declared closed counters
    (:func:`check`).

    Idempotent: ``clean(clean(x)) == clean(x)``, because every pass is a no-op
    on its own output.
    """
    label = name or (glyph.name if glyph is not None else "<glyph>")
    result = tuple(contours)
    # The chain is iterated as a whole, not just its tail.  Two feedbacks make
    # a single sweep short of the fixed point the contract claims:
    #
    # * passes 4 and 5 feed each other — rounding to integers makes segments
    #   collinear that were not collinear before, and merging them moves
    #   control points back off the integer grid (the monoline `c` defect);
    # * pass 5 feeds pass 1 — rounding can move two outline points that were a
    #   fraction of a unit apart onto the *same* integer, turning a simple
    #   contour into a self-touching one, and only the boolean union can split
    #   that back into the separate contours a second `clean` would produce
    #   (the monoline `M` defect: the left stem's rail and the left
    #   diagonal's rail arrive at the cap line 0.4 units apart).
    #
    # Both caps are guards, never reached in practice.
    for _ in range(_CHAIN_PASSES):
        stage = union(result)
        stage = normalize_directions(stage)
        stage = insert_extrema(stage)
        for _ in range(_REDUCE_ROUND_PASSES):
            reduced = round_coordinates(reduce_points(stage, tolerance=tolerance))
            if reduced == stage:
                break
            stage = reduced
        if stage == result:
            break
        result = stage
    # The start point is chosen from the geometry, never left to the union and
    # the merges: see canonical_starts.
    result = canonical_starts(result)
    if verify:
        check(result, glyph=glyph, closed_counters=closed_counters,
              name=label)
    return result
