"""Strategy A: monoline centerline expansion (ARCHITECTURE §7, v0 renderer).

The monoline renderer exists to prove two things and nothing else: that the
descriptions are renderer-agnostic, and that the resolved skeletons are right
(TEST-PLAN §f2 measures spring positions and entry angles on monoline builds,
where centerline truth is not confounded by two-sided ink separation).  It is
therefore deliberately naive:

* every segment is stroked at **one uniform width** — ``StyleSlice.stem_width``
  unless ``renderer_params["stroke_width"]`` overrides it — so the §7.1 weight
  law's axis dependence and the §7.2 role weights are *not* applied; that is
  the grotesque renderer's job.  **A declared ``taper:`` is refused here on
  exactly that policy** and not by oversight: this renderer
  draws no width statement the language makes — not ``$bowl.weight``, not the
  contrast term, not ``$junction.taper``, not the spine cusp — because its job
  is to show whether the *skeleton* is right, and a variable-width offset
  would put the one thing it exists to isolate back into the picture.  A
  tapered stroke therefore renders monoline here and tapered in ``grotesque``,
  which is the same relationship the two renderers already have to every other
  weight fact.  Recorded rather than assumed, and asserted by
  ``test_transform_alternate``: the shipped build default is this renderer, so a
  glyph's taper is visible in a grotesque build and not in a monoline one;
* junctions get **round joins by construction**: a segment end that is not a
  terminal is capped with a semicircle of the stroke's own radius, so the caps
  of every stroke meeting at a node union into exactly the disc that fills the
  joint.  No tapering, no fillets, no ink traps (ARCHITECTURE §7 v0 row).
  A member whose end stands off its junction's node -- seated on its host's
  rail (DESCRIPTION-SPEC §3.3), the M's diagonals at its top corners -- is
  joined back to the node by a straight stroke of the same width
  (:func:`seat_bridges`), so the join is still one convex round: the hull of
  the two caps, not two discs with a notch between them;
* contours overlap freely and are handed to :mod:`phene_type.hygiene` to union,
  in :func:`phene_type.render.geom.canonical_order` -- **union input order is a
  function of geometry alone, so no rename and no reorder of a description can
  change the union's output**.

What it *does* implement exactly is the terminal taxonomy of §5.2 — ``cut``
with its resolved cut reference and angle, ``rounded``, ``pointed`` — because
terminals are where a skeleton proof is still allowed to look wrong or right,
and because the reserved styles must raise
:class:`~phene_type.render.base.UnsupportedTerminal` rather than silently
degrade.

Stroke expansion
----------------
Offsetting a cubic centerline is approximate by nature (the exact offset of a
cubic is not a cubic).  Each centerline cubic is offset by fitting a cubic that
keeps the original end tangents, passes through the **exact** offset point at
the midpoint, and is then measured against the exact offset at nine interior
parameters; if the worst deviation exceeds
:data:`DEFAULT_OFFSET_TOLERANCE` the centerline is split in half and the fit
recurses.  The measured error is the parameter-matched distance
``|Q(t) − (B(t) + d·n(t))|``, which upper-bounds the true radial error, so the
guarantee is conservative.

Determinism: no iteration-to-convergence, no ``set``, no dict ordering; the
subdivision pattern is a pure function of the input geometry.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Mapping, Sequence

from phene_type.model.resolved import Cubic, ResolvedGlyph, Terminal
from phene_type.render import geom
from phene_type.render.base import (
    Contour,
    CubicSegment,
    Point,
    RenderedGlyph,
    Renderer,
    UnsupportedTerminal,
)
from phene_type.render.profiles import DEFAULT_BAND, from_contours
from phene_type.resolver.geometry import (
    cubic_curvature,
    cubic_point,
    cubic_tangent,
    split_cubic,
    sub_cubic as _sub_cubic,
)

__all__ = [
    "DEFAULT_OFFSET_TOLERANCE",
    "MAX_OFFSET_DEPTH",
    "MonolineRenderer",
    "trim_cut_terminals",
    "POINTED_TAPER_WEIGHTS",
    "offset_path",
    "render",
    "seat_bridges",
    "stroke_error",
    "stroke_path",
]

#: Max deviation of an offset curve from the true offset, in font units.
DEFAULT_OFFSET_TOLERANCE = 0.25
#: Recursion cap for offset subdivision; 12 halvings is 4096 pieces.
MAX_OFFSET_DEPTH = 12
#: ``pointed`` tapers to zero over this many local weights beyond the node
#: (ARCHITECTURE §5.2, fixed v0 constant).
POINTED_TAPER_WEIGHTS = 1.5
#: Terminal styles a v0 renderer implements (ARCHITECTURE §5.2, "active").
ACTIVE_TERMINALS = ("sheared", "pointed", "rounded", "teardrop")

#: Circle-from-cubics control ratio; max radial error ≈ 2.7e-4 · r.
_KAPPA = 0.5522847498307936
#: Parameters at which an offset fit is checked.
_ERROR_SAMPLES = tuple((i + 1) / 10.0 for i in range(9))
#: Below this a cut plane is treated as parallel to its stroke.
_MIN_CUT_SINE = 0.05
#: Curvature samples per centerline cubic when looking for offset folds.
_FOLD_SAMPLES = 64


# ---------------------------------------------------------------------------
# small vector helpers (local so the renderer stays free of resolver policy)
# ---------------------------------------------------------------------------

def _unit(v: Point) -> Point:
    length = math.hypot(v[0], v[1])
    if length <= 1e-12:
        return (1.0, 0.0)
    return (v[0] / length, v[1] / length)


def _left_normal(direction: Point) -> Point:
    """Unit normal 90° CCW from ``direction`` (the "left" side of travel)."""
    unit = _unit(direction)
    return (-unit[1], unit[0])


def _shift(point: Point, direction: Point, length: float) -> Point:
    return (point[0] + direction[0] * length, point[1] + direction[1] * length)


def _reverse_cubic(c: Cubic) -> Cubic:
    return (c[3], c[2], c[1], c[0])


def _reverse_path(cubics: Sequence[Cubic]) -> tuple[Cubic, ...]:
    return tuple(_reverse_cubic(c) for c in reversed(cubics))


def _line(p0: Point, p3: Point) -> CubicSegment:
    """A straight segment expressed as a cubic (controls at the thirds)."""
    dx, dy = p3[0] - p0[0], p3[1] - p0[1]
    return (p0, (p0[0] + dx / 3.0, p0[1] + dy / 3.0),
            (p0[0] + 2.0 * dx / 3.0, p0[1] + 2.0 * dy / 3.0), p3)


def _quarter_arc(centre: Point, radius: float, e0: Point, e1: Point
                 ) -> CubicSegment:
    """Quarter circle from ``centre + r·e0`` to ``centre + r·e1`` (e0 ⟂ e1)."""
    p0 = _shift(centre, e0, radius)
    p3 = _shift(centre, e1, radius)
    c1 = (p0[0] + _KAPPA * radius * e1[0], p0[1] + _KAPPA * radius * e1[1])
    c2 = (p3[0] + _KAPPA * radius * e0[0], p3[1] + _KAPPA * radius * e0[1])
    return (p0, c1, c2, p3)


def signed_area(contour: Contour, samples: int = 12) -> float:
    """Signed area of a closed contour; positive is counter-clockwise.

    Sampled rather than integrated in closed form: only the sign and rough
    magnitude are ever used (orientation normalization, degenerate-contour
    rejection), and a sampled polygon decides both robustly.
    """
    total = 0.0
    previous: Point | None = None
    first: Point | None = None
    for cubic in contour:
        for step in range(samples):
            point = cubic_point(cubic, step / samples)
            if previous is None:
                first = point
            else:
                total += previous[0] * point[1] - point[0] * previous[1]
            previous = point
    if previous is not None and first is not None:
        total += previous[0] * first[1] - first[0] * previous[1]
    return 0.5 * total


def _orient_ccw(contour: Contour) -> Contour:
    """Return ``contour`` running counter-clockwise.

    Every contour a renderer emits is a solid piece of ink, so making them all
    wind the same way lets the hygiene union work under the nonzero rule
    without two overlapping strokes cancelling into a hole.
    """
    if signed_area(contour) >= 0.0:
        return contour
    return tuple(_reverse_cubic(c) for c in reversed(contour))


# ---------------------------------------------------------------------------
# offsetting
# ---------------------------------------------------------------------------

def _exact_offset_point(cubic: Cubic, t: float, distance: float) -> Point:
    """The true offset of the centerline at ``t``, ``distance`` to its left."""
    return _shift(cubic_point(cubic, t),
                  _left_normal(cubic_tangent(cubic, t)), distance)


def _fit_offset(cubic: Cubic, distance: float) -> CubicSegment:
    """One cubic approximating ``cubic`` offset ``distance`` to its left.

    End points and end tangent *directions* are exact; the two handle lengths
    are solved so the fit also passes through the exact offset of the
    centerline's midpoint.  When the end tangents are parallel (a straight or
    near-straight centerline) that system is singular and the exact answer for
    a straight line — handles at the thirds — is used instead.
    """
    t0 = _unit(cubic_tangent(cubic, 0.0))
    t1 = _unit(cubic_tangent(cubic, 1.0))
    q0 = _shift(cubic[0], (-t0[1], t0[0]), distance)
    q3 = _shift(cubic[3], (-t1[1], t1[0]), distance)
    determinant = -(t0[0] * t1[1] - t0[1] * t1[0])
    chord = math.hypot(q3[0] - q0[0], q3[1] - q0[1])
    if abs(determinant) < 1e-9:
        a = b = chord
    else:
        mid = _exact_offset_point(cubic, 0.5, distance)
        vx = 8.0 * mid[0] - 4.0 * q0[0] - 4.0 * q3[0]
        vy = 8.0 * mid[1] - 4.0 * q0[1] - 4.0 * q3[1]
        # [t0x  -t1x] [a]   [vx]
        # [t0y  -t1y] [b] = [vy]
        a = (vx * -t1[1] - -t1[0] * vy) / determinant
        b = (t0[0] * vy - vx * t0[1]) / determinant
        limit = 4.0 * chord + 1e-9
        a = min(max(a, 0.0), limit)
        b = min(max(b, 0.0), limit)
    return (q0, _shift(q0, t0, a / 3.0), _shift(q3, t1, -b / 3.0), q3)


def stroke_error(cubic: Cubic, distance: float, fit: CubicSegment) -> float:
    """Worst parameter-matched deviation of ``fit`` from the true offset."""
    worst = 0.0
    for t in _ERROR_SAMPLES:
        exact = _exact_offset_point(cubic, t, distance)
        approx = cubic_point(fit, t)
        worst = max(worst, math.hypot(approx[0] - exact[0], approx[1] - exact[1]))
    return worst


def _offset_cubic(cubic: Cubic, distance: float, tolerance: float,
                  depth: int, out: list[CubicSegment]) -> None:
    fit = _fit_offset(cubic, distance)
    if depth >= MAX_OFFSET_DEPTH or stroke_error(cubic, distance, fit) <= tolerance:
        out.append(fit)
        return
    head, tail = split_cubic(cubic, 0.5)
    _offset_cubic(head, distance, tolerance, depth + 1, out)
    _offset_cubic(tail, distance, tolerance, depth + 1, out)


def _unfolded_runs(cubic: Cubic, distance: float,
                   samples: int = _FOLD_SAMPLES) -> list[tuple[float, float]]:
    """Parameter runs of ``cubic`` whose offset does not fold back on itself.

    Offsetting by ``d`` to the left multiplies the speed by ``1 − d·κ``
    (Frenet: ``dN/ds = −κ T``), so wherever the signed curvature exceeds
    ``1/d`` the offset curve *reverses* — it runs backwards, crosses itself and
    leaves a spike of ink outside the stroke.  Those runs are dropped and the
    caller bridges the gap; the true offset there is a cusp, and a chord across
    the loop is within the loop's own size of it.

    This is a curvature rule, not a letter rule: it fires wherever a centerline
    curls tighter than half the stroke width, whichever glyph that happens in.
    """
    keep: list[tuple[float, float]] = []
    start: float | None = None
    for step in range(samples + 1):
        t = step / samples
        folded = distance * cubic_curvature(cubic, t) > 1.0
        if not folded and start is None:
            start = t
        elif folded and start is not None:
            keep.append((start, t - 1.0 / samples))
            start = None
    if start is not None:
        keep.append((start, 1.0))
    return [(a, b) for a, b in keep if b - a > 1.0 / samples / 2.0]


def offset_path(cubics: Sequence[Cubic], distance: float, *,
                tolerance: float = DEFAULT_OFFSET_TOLERANCE
                ) -> tuple[CubicSegment, ...]:
    """Offset a cubic path ``distance`` to the **left** of its direction.

    Adaptive: every piece of the result is within ``tolerance`` font units of
    the true offset (under the conservative parameter-matched measure), except
    where :data:`MAX_OFFSET_DEPTH` halvings were not enough — which needs a
    curvature radius far below one unit and does not occur in font geometry.

    Folded runs (see :func:`_unfolded_runs`) are cut out and bridged with a
    straight line, and the path's own two endpoints are always kept exactly, so
    the caps still meet the offsets at the right places.
    """
    first = _exact_offset_point(cubics[0], 0.0, distance)
    last = _exact_offset_point(cubics[-1], 1.0, distance)
    out: list[CubicSegment] = []
    cursor = first
    for cubic in cubics:
        for t0, t1 in _unfolded_runs(cubic, distance):
            piece = cubic if (t0 <= 0.0 and t1 >= 1.0) else _sub_cubic(cubic, t0, t1)
            fitted: list[CubicSegment] = []
            _offset_cubic(piece, distance, tolerance, 0, fitted)
            if not fitted:
                continue
            if _apart(cursor, fitted[0][0]):
                out.append(_line(cursor, fitted[0][0]))
            out.extend(fitted)
            cursor = fitted[-1][3]
    if _apart(cursor, last) or not out:
        out.append(_line(cursor, last))
    return tuple(out)


def _apart(a: Point, b: Point, tolerance: float = 1e-9) -> bool:
    return math.hypot(a[0] - b[0], a[1] - b[1]) > tolerance


# ---------------------------------------------------------------------------
# caps
# ---------------------------------------------------------------------------

def _cut_direction(terminal: Terminal, travel: Point) -> Point:
    """Unit direction of a cut terminal's cut line (ARCHITECTURE §5.2).

    ``shear_reference`` is already resolved (never ``auto``); the resolved
    ``shear_angle_deg`` rotates the plane counter-clockwise from it.  The
    returned direction is oriented so it points to the *left* of travel, which
    makes the caller's arithmetic sign-free.
    """
    normal = _left_normal(travel)
    reference = terminal.shear_reference
    if reference == "perpendicular":
        base = normal
    elif reference == "horizontal":
        base = (1.0, 0.0)
    elif reference == "vertical":
        base = (0.0, 1.0)
    else:
        raise UnsupportedTerminal(
            f"terminal {terminal.id!r}: unresolved cut reference "
            f"{reference!r} (the resolver must emit perpendicular, horizontal "
            f"or vertical, never 'auto')")
    angle = math.radians(terminal.shear_angle_deg)
    cos, sin = math.cos(angle), math.sin(angle)
    turned = (base[0] * cos - base[1] * sin, base[0] * sin + base[1] * cos)
    if turned[0] * normal[0] + turned[1] * normal[1] < 0.0:
        turned = (-turned[0], -turned[1])
    return turned


def _cut_overhang(terminal: Terminal, travel: Point, radius: float) -> float:
    """How far the left edge runs past the node before the cut, in units.

    A cut plane at angle to the stroke lengthens one side of the ink by
    ``r·(c·d)/(c·n)`` and shortens the other by the same amount, where ``c`` is
    the cut direction, ``d`` the travel direction and ``n`` its left normal.
    A plane nearly parallel to the stroke would send that to infinity, so it is
    clamped to two radii — unreachable under the ``auto`` reference, which
    always picks the cardinal plane nearer the perpendicular.
    """
    cut = _cut_direction(terminal, travel)
    normal = _left_normal(travel)
    sine = cut[0] * normal[0] + cut[1] * normal[1]
    if abs(sine) < _MIN_CUT_SINE:
        return 0.0
    unit = _unit(travel)
    overhang = radius * (cut[0] * unit[0] + cut[1] * unit[1]) / sine
    return min(max(overhang, -2.0 * radius), 2.0 * radius)


def _cap(terminal: Terminal | None, node: Point, travel: Point, radius: float,
         left: Point, right: Point) -> list[CubicSegment]:
    """Segments closing the ink from the left edge point to the right one.

    ``travel`` points *out* of the stroke at this end; ``left``/``right`` are
    the offset paths' endpoints there.  With no terminal — i.e. at a junction —
    the cap is a semicircle, which is what makes junction joins round without
    any junction-specific code (the caps of every member union into one disc).
    """
    if terminal is None:
        style = "rounded"
    else:
        style = terminal.style
        if style not in ACTIVE_TERMINALS:
            raise UnsupportedTerminal(
                f"terminal {terminal.id!r} asks for style {style!r}; the "
                f"monoline renderer implements {', '.join(ACTIVE_TERMINALS)} "
                f"(ARCHITECTURE §5.2 reserves the rest)")
        if style == "teardrop":
            # a centreline proof has no weight to swell from: its teardrop
            # end is its own cut, the terminal the description draws
            style = "sheared"
    outward = _unit(travel)
    if style == "rounded":
        normal = _left_normal(outward)
        return [
            _quarter_arc(node, radius, normal, outward),
            _quarter_arc(node, radius, outward, (-normal[0], -normal[1])),
        ]
    if style == "pointed":
        tip = _shift(node, outward, POINTED_TAPER_WEIGHTS * 2.0 * radius)
        return [_line(left, tip), _line(tip, right)]
    assert terminal is not None and style == "sheared"
    overhang = _cut_overhang(terminal, outward, radius)
    if overhang == 0.0:
        return [_line(left, right)]
    left_end = _shift(left, outward, overhang)
    right_end = _shift(right, outward, -overhang)
    return [_line(left, left_end), _line(left_end, right_end), _line(right_end, right)]


# ---------------------------------------------------------------------------
# stroking
# ---------------------------------------------------------------------------

def _without_degenerate(cubics: Sequence[Cubic],
                        tolerance: float = 1e-6) -> tuple[Cubic, ...]:
    """Drop zero-extent cubics from a centerline.

    Edge splitting can leave a cubic whose four points coincide (a split
    exactly at a segment boundary).  It carries no direction, so offsetting it
    would emit a piece pointing wherever the tangent fallback happened to look;
    dropping it changes no geometry.  If every cubic is degenerate the path is
    a point and is kept as it is, so the caps still draw the pen's own disc.
    """
    kept = tuple(
        cubic for cubic in cubics
        if max(math.hypot(point[0] - cubic[0][0], point[1] - cubic[0][1])
               for point in cubic[1:]) > tolerance)
    return kept or tuple(cubics)


def stroke_path(cubics: Sequence[Cubic], width: float, *,
                start_terminal: Terminal | None = None,
                end_terminal: Terminal | None = None,
                tolerance: float = DEFAULT_OFFSET_TOLERANCE) -> Contour:
    """One closed contour: ``cubics`` stroked at ``width``, capped at both ends.

    ``start_terminal``/``end_terminal`` are ``None`` at a junction, where the
    cap is a semicircle (the round join of ARCHITECTURE §7's v0 row).
    """
    if width <= 0.0:
        raise ValueError(f"stroke width must be positive, got {width}")
    radius = 0.5 * width
    forward = _without_degenerate(cubics)
    if not forward:
        raise ValueError("cannot stroke an empty path")
    left = offset_path(forward, radius, tolerance=tolerance)
    right = offset_path(_reverse_path(forward), radius, tolerance=tolerance)

    end_node = forward[-1][3]
    end_travel = cubic_tangent(forward[-1], 1.0)
    start_node = forward[0][0]
    start_travel = cubic_tangent(forward[0], 0.0)
    start_travel = (-start_travel[0], -start_travel[1])

    contour: list[CubicSegment] = list(left)
    contour += _cap(end_terminal, end_node, end_travel, radius,
                    left[-1][3], right[0][0])
    contour += list(right)
    contour += _cap(start_terminal, start_node, start_travel, radius,
                    right[-1][3], left[0][0])
    return _orient_ccw(_close(tuple(contour)))


def _close(contour: Contour) -> Contour:
    """Make the contour exactly closed and free of zero-length segments."""
    kept = [c for c in contour
            if math.hypot(c[3][0] - c[0][0], c[3][1] - c[0][1]) > 1e-9
            or math.hypot(c[1][0] - c[0][0], c[1][1] - c[0][1]) > 1e-9]
    if not kept:
        return contour
    if kept[-1][3] != kept[0][0]:
        kept.append(_line(kept[-1][3], kept[0][0]))
    return tuple(kept)


#: How far from a cut node the beyond-the-plane trim reaches, in stroke widths.
_CUT_TRIM_REACH = 0.75


def _cut_trim(terminal: Terminal, node: Point, travel: Point, radius: float
              ) -> Contour:
    """The half-disc of forbidden ink just beyond one cut plane.

    ARCHITECTURE §5.2 is explicit that a ``cut`` terminal's ink ends *exactly*
    at the node, and centerline expansion cannot promise that on its own: where
    a centerline curls tighter than half the stroke width (g's tail ends at a
    curvature radius of ~17 units under an 88-unit stroke) the inner offset
    folds across the cut plane and leaves a spike of ink beyond it.

    The trim is a *half-disc*, not a half-plane, because a stroke may perfectly
    legitimately cross the infinite cut plane again further along — g's tail
    rises back over its own terminal's height on the way to the stem.  Its
    radius is :data:`_CUT_TRIM_REACH` stroke widths, comfortably larger than
    any offset fold (which is bounded by the stroke half-width) and far smaller
    than the distance to any other part of a glyph -- or, where the plane is
    oblique to the stroke, the distance from the node to the cap's own
    corners on the plane, if that is further (the sibling of the
    ``grotesque`` renderer's ``_cap_corner_reach``).  The half-disc stands on
    the plane, its arcs turning about the plane's normal: turned about the
    stroke's travel instead, as it was, an oblique plane made one arc
    shorter than a quarter and the other longer, and the trim fell short of
    one corner, leaving 22 unit² specks beyond the s's planes and 13 to 77
    beyond the tilde's.
    """
    cut = _cut_direction(terminal, travel)
    outward = _unit(travel)
    # the plane's own normal, out of the stroke: the half-disc stands on the
    # plane, so its two quarter arcs are quarters of one circle whatever
    # the angle between the plane and the stroke
    beyond = (cut[1], -cut[0])
    if beyond[0] * outward[0] + beyond[1] * outward[1] < 0.0:
        beyond = (-beyond[0], -beyond[1])
    # ... and it reaches along the plane at least to both of the cap's own
    # corners, which stand on the plane a half-width over the sine of the
    # angle between the plane and the stroke from the node (_cap)
    overhang = _cut_overhang(terminal, outward, radius)
    reach = max(_CUT_TRIM_REACH * 2.0 * radius, math.hypot(radius, overhang))
    start = _shift(node, cut, reach)
    end = _shift(node, cut, -reach)
    return _orient_ccw((
        _quarter_arc(node, reach, cut, beyond),
        _quarter_arc(node, reach, beyond, (-cut[0], -cut[1])),
        _line(end, start),
    ))


def trim_cut_terminals(contour: Contour, trims: Sequence[Contour]
                       ) -> tuple[Contour, ...]:
    """Remove any ink lying just beyond a cut terminal's plane (§5.2)."""
    from phene_type.hygiene import difference

    pieces = (contour,)
    for trim in trims:
        pieces = difference(pieces, (trim,))
        if not pieces:
            break
    return pieces


def _cut_planes(cubics: Sequence[Cubic], start_terminal: Terminal | None,
                end_terminal: Terminal | None, radius: float
                ) -> tuple[Contour, ...]:
    """One trim region per ``cut`` terminal of this centerline."""
    planes: list[Contour] = []
    if end_terminal is not None and end_terminal.style in ("sheared", "teardrop"):
        travel = _unit(cubic_tangent(cubics[-1], 1.0))
        planes.append(_cut_trim(end_terminal, cubics[-1][3], travel, radius))
    if start_terminal is not None and start_terminal.style in ("sheared", "teardrop"):
        tangent = cubic_tangent(cubics[0], 0.0)
        travel = _unit((-tangent[0], -tangent[1]))
        planes.append(_cut_trim(start_terminal, cubics[0][0], travel, radius))
    return tuple(planes)


def _halve(cubics: Sequence[Cubic]) -> tuple[tuple[Cubic, ...], tuple[Cubic, ...]]:
    """Split a closed centerline into two open halves.

    A closed loop cannot be stroked as one contour without producing an
    annulus (two contours whose relative winding matters), which would make the
    hygiene union — a plain nonzero union of same-winding pieces — collapse the
    counter.  Two round-capped halves union into exactly the same ring and keep
    every emitted contour simple.
    """
    if len(cubics) >= 2:
        middle = len(cubics) // 2
        return tuple(cubics[:middle]), tuple(cubics[middle:])
    head, tail = split_cubic(cubics[0], 0.5)
    return (head,), (tail,)


def _is_closed(cubics: Sequence[Cubic]) -> bool:
    start, end = cubics[0][0], cubics[-1][3]
    return math.hypot(end[0] - start[0], end[1] - start[1]) <= 1e-6


def _stroke_width(glyph: ResolvedGlyph) -> float:
    """Uniform stroke width: the stem, or the driver's ``stroke_width``."""
    params: Mapping[str, object] = glyph.style.renderer_params
    value = params.get("stroke_width")
    if value is None:
        return float(glyph.style.stem_width)
    return float(value)  # type: ignore[arg-type]


@dataclass(frozen=True)
class _MergedRun:
    """Contiguous pieces of one parent edge, stroked as a single path.

    Stroking per parent edge rather than per split segment removes the whole
    class of seam artifacts where sibling pieces' identical round caps meet at
    a through-node (hairline enclosures the union step can mis-resolve).
    ``id``/``end_id`` are the first and last piece ids so terminal lookup
    still addresses the true stroke ends.
    """

    id: str
    end_id: str
    centerline: tuple
    #: The parent edge's anatomy role and its resolved style slice, carried
    #: through the merge unchanged: splitting preserves both (§7.2), and the
    #: dot device's `round` form is decided on them.
    role: str = ""
    style: Mapping[str, object] = None      # type: ignore[assignment]
    #: the run's ``Segment.seat`` (DESCRIPTION-SPEC §3.3), carried through
    seat: tuple[bool, float] | None = None

    def __post_init__(self) -> None:
        if self.style is None:
            object.__setattr__(self, "style", {})

    @staticmethod
    def collect(segments) -> list["_MergedRun"]:
        """Group into runs, first-seen parent first — i.e. in emission order."""
        by_parent: dict[str, list] = {}
        order: list[str] = []
        for segment in segments:
            if segment.parent_edge not in by_parent:
                order.append(segment.parent_edge)
            by_parent.setdefault(segment.parent_edge, []).append(segment)
        runs: list[_MergedRun] = []
        for parent in order:
            pieces = by_parent[parent]
            # Path order is EMISSION order.  Sorting on the `#N` suffix
            # instead -- `(len(s.id), s.id)` -- sorts contours by NAME, and a
            # rename then rotates a start point.  `Segment.order` says the
            # same thing without reading a name.
            pieces.sort(key=lambda piece: piece.order)
            chained: list = []
            for piece in pieces:
                # keep contiguity: piece centerlines share endpoints by
                # construction (split is an exact reparametrization)
                chained.extend(piece.centerline)
            seat = next((piece.seat for piece in pieces
                         if getattr(piece, "seat", None) is not None), None)
            runs.append(_MergedRun(id=pieces[0].id, end_id=pieces[-1].id,
                                   centerline=tuple(chained),
                                   role=pieces[0].role, style=pieces[0].style,
                                   seat=seat))
        return runs


def _merged_by_parent(segments) -> list[_MergedRun]:
    return _MergedRun.collect(segments)


def _round_dot(centerline, width: float, free_start: bool, free_end: bool
               ) -> tuple[Contour, ...]:
    """The dot device's ``round`` form: the ellipse in the square dot's box.

    The same statement grotesque's ``_round_dot_contours`` makes, in this
    renderer's uniform-width terms.  A welded end keeps the square dot's rail
    so the weld still presents the stroke's full width; a free end is rounded.
    """
    xs = [point[0] for cubic in centerline for point in cubic]
    ys = [point[1] for cubic in centerline for point in cubic]
    left, right = min(xs) - 0.5 * width, max(xs) + 0.5 * width
    bottom, top = min(ys), max(ys)
    centre = (0.5 * (left + right), 0.5 * (bottom + top))
    out = [geom.ellipse_contour(centre, 0.5 * (right - left),
                                0.5 * (top - bottom))]
    start_at_bottom = centerline[0][0][1] <= centerline[-1][3][1]
    welded_bottom = not (free_start if start_at_bottom else free_end)
    welded_top = not (free_end if start_at_bottom else free_start)
    for welded, lo, hi in ((welded_bottom, bottom, centre[1]),
                           (welded_top, centre[1], top)):
        if not welded or hi <= lo:
            continue
        out.append(geom.orient_ccw(geom.close_contour((
            geom.line_cubic((left, lo), (right, lo)),
            geom.line_cubic((right, lo), (right, hi)),
            geom.line_cubic((right, hi), (left, hi)),
            geom.line_cubic((left, hi), (left, lo))))))
    return tuple(out)


def seat_bridges(glyph: ResolvedGlyph, width: float, *,
                 tolerance: float = DEFAULT_OFFSET_TOLERANCE
                 ) -> tuple[Contour, ...]:
    """The strokes that join a member's off-node end back to its junction.

    Rule (2026-12-09): this renderer's join is the union of the caps of every
    member at a node, which is one disc only where every member ends ON the
    node.  A member seated on its host's rail ends where the host's ink
    stops, a rail away from the node (the M's diagonals stand 47-53 units off
    their top corners on every shipped style), and its cap was a second disc
    beside the host's, with a notch between the two on the outline.  Each
    such end is joined to the node by a straight stroke of the join's own
    width, round-capped at both ends, so the ink at the join is the convex
    hull of the two caps.  A member seated inside a dot is not joined: it
    stands within the dot's ink by construction (DESCRIPTION-SPEC §3.3).
    """
    segments = {segment.id: segment for segment in glyph.segments}
    out: list[Contour] = []
    for junction in glyph.junctions:
        node = (float(junction.position[0]), float(junction.position[1]))
        for member in junction.members:
            segment = segments.get(member.segment)
            if segment is None or not segment.centerline:
                continue
            if getattr(segment, "seat", None) is not None:
                continue
            end = (segment.centerline[0][0] if member.which_end == "start"
                   else segment.centerline[-1][3])
            end = (float(end[0]), float(end[1]))
            if not _apart(end, node, tolerance):
                continue
            out.append(stroke_path((_line(end, node),), width,
                                   tolerance=tolerance))
    return tuple(out)


def render(glyph: ResolvedGlyph, *,
           tolerance: float = DEFAULT_OFFSET_TOLERANCE,
           band: Sequence[float] = DEFAULT_BAND) -> RenderedGlyph:
    """Render one resolved glyph by uniform centerline expansion."""
    width = _stroke_width(glyph)
    terminals: dict[tuple[str, str], Terminal] = {
        (terminal.segment, terminal.which_end): terminal
        for terminal in glyph.terminals
    }
    contours: list[Contour] = []
    from phene_type.render.grotesque import seated_inside
    unwelded = seated_inside(glyph)
    dots = [s.centerline for s in glyph.segments if s.role == "tittle"]
    for segment in _merged_by_parent(glyph.segments):
        centerline = segment.centerline
        if not centerline:
            continue
        start_terminal = terminals.get((segment.id, "start"))
        end_terminal = terminals.get((segment.end_id, "end"))
        own_width = width
        if segment.seat is not None and dots:
            # seated inside a dot this renderer draws one stroke wide: the
            # stroke is as wide as keeps its outer rail on the dot's own
            # rail, the flush statement read in uniform width
            # (DESCRIPTION-SPEC §3.3)
            at = centerline[0][0] if segment.seat[0] else centerline[-1][3]
            reach = min(abs(at[0] - cubic[0][0]) for dot in dots for cubic in dot)
            own_width = max(width - 2.0 * reach, 0.25 * width)
        if segment.role == "tittle" and str(
                segment.style.get("shape", "square")) == "round":
            # The dot device's `round` form, stated the same way in both
            # renderers: the ellipse
            # inscribed in the box the square dot fills, plus the rail
            # rectangle at any WELDED end -- see grotesque's
            # `_round_dot_contours` for why the comma needs it.
            contours.extend(_round_dot(centerline, width,
                                       start_terminal is not None
                                       or (segment.id, "start") in unwelded,
                                       end_terminal is not None
                                       or (segment.end_id, "end") in unwelded))
            continue
        if _is_closed(centerline) and start_terminal is None and end_terminal is None:
            for half in _halve(centerline):
                contours.append(stroke_path(half, width, tolerance=tolerance))
            continue
        stroke = stroke_path(
            centerline, own_width, start_terminal=start_terminal,
            end_terminal=end_terminal, tolerance=tolerance)
        planes = _cut_planes(centerline, start_terminal, end_terminal,
                             0.5 * own_width)
        contours.extend(trim_cut_terminals(stroke, planes) if planes else (stroke,))
    contours.extend(seat_bridges(glyph, width, tolerance=tolerance))
    # This renderer runs no union of its own --
    # its contours overlap freely and `hygiene.clean` unions them in the build
    # driver -- so THIS tuple is the operand set that union receives, and it is
    # handed over in `geom.canonical_order`.  Union input order is a function
    # of geometry alone, so no rename and no reorder of a description can
    # change the union's output.  Emission order still governs which stroke is
    # built when (and so which run is merged with which); the contour order of
    # the finished glyph is the union's.
    frozen = geom.canonical_order(contours)
    return RenderedGlyph(
        name=glyph.name,
        contours=frozen,
        advance=float(glyph.frame.body_right - glyph.frame.body_left),
        profiles=from_contours(frozen, glyph.frame, band=band),
    )


class MonolineRenderer(Renderer):
    """The v0 centerline-expansion renderer (ARCHITECTURE §7, strategy A)."""

    name = "monoline"

    def __init__(self, *, tolerance: float = DEFAULT_OFFSET_TOLERANCE,
                 band: Sequence[float] = DEFAULT_BAND) -> None:
        self.tolerance = float(tolerance)
        self.band = (float(band[0]), float(band[1]))

    def render(self, glyph: ResolvedGlyph) -> RenderedGlyph:
        return render(glyph, tolerance=self.tolerance, band=self.band)
