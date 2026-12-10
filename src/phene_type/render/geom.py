"""Geometry shared by the renderers (ARCHITECTURE §7).

Every renderer builds ink from centerlines, and everything that is *not* a
strategy decision lives here so they cannot drift:

* vector and cubic helpers (unit vectors, normals, straight-line and
  quarter-arc cubics, signed area, orientation, closure);
* the cut-terminal plane geometry of ARCHITECTURE §5.2 — the resolved
  ``shear_reference``/``shear_angle_deg`` turned into a direction, the overhang a
  slanted plane gives one side of the ink, and the bounded trim slab that keeps
  ink from crossing back over the plane;
* an **adaptive cubic fitter** for an arbitrary sampled curve
  (:func:`fit_function`), which is what a variable-width offset needs.

Why two offset engines.  :mod:`phene_type.render.monoline` offsets at one
constant distance and can therefore use closed-form end tangents (the offset of
a curve at constant distance is parallel to it).  The grotesque renderer's
rails are offset at a *varying* distance, where that is false — the rail's
tangent picks up a ``d'(u)`` term — so it fits a numerically sampled function
instead.  :func:`fit_function` is that shared engine; the constant-distance
special case stays in ``monoline`` because it is exact and proven.

Determinism: no iteration to convergence, no ``set``, no dict ordering.  Every
subdivision decision is a pure function of the sampled geometry.
"""

from __future__ import annotations

import math
from typing import Callable, Iterable, Sequence

from phene_type.model.resolved import Cubic, Terminal
from phene_type.render.base import Contour, CubicSegment, Point, UnsupportedTerminal
from phene_type.resolver.geometry import cubic_point

__all__ = [
    "KAPPA",
    "canonical_order",
    "close_contour",
    "cut_direction",
    "cut_overhang",
    "shear_plane_frame",
    "cut_trim",
    "fit_function",
    "left_normal",
    "line_cubic",
    "orient_ccw",
    "quarter_arc",
    "reverse_cubic",
    "reverse_path",
    "shift",
    "signed_area",
    "stitch",
    "unit",
]

#: Circle-from-cubics control ratio; max radial error ~2.7e-4 x radius.
KAPPA = 0.5522847498307936
#: Below this a cut plane counts as parallel to its own stroke.
_MIN_CUT_SINE = 0.05
#: How far past a cut node the beyond-the-plane trim reaches, in stroke widths.
CUT_TRIM_REACH = 0.75


# ---------------------------------------------------------------------------
# canonical order for a boolean operand set
# ---------------------------------------------------------------------------

def _cycle_key(contour: Contour) -> tuple:
    """The contour's point cycle, started at its lexicographic minimum.

    A closed contour is a *cycle* of cubics: where the sequence starts is a
    representation choice, not a fact about the shape.  Taking the smallest
    rotation removes that choice, so two contours that draw the same ink in the
    same direction get the same key however they happen to be spelled.
    """
    if not contour:
        return ()
    rotations = (tuple(contour[index:]) + tuple(contour[:index])
                 for index in range(len(contour)))
    return min(rotations)


def canonical_order(contours: Iterable[Contour]) -> tuple[Contour, ...]:
    """Order a boolean operation's operands by **geometry alone**.

    ``skia-pathops`` resolves near-coincident geometry in a way that depends
    on the order its operands
    arrive in -- the degeneracy class :func:`phene_type.hygiene.union`'s own
    docstring documents -- so as long as a renderer hands the union whatever
    order it happened to build its strokes in, the union's output is a function
    of the *description's* spelling and ordering.  Sorting the operands here
    breaks that link:

        **union input order is a function of geometry alone, so no rename and
        no reorder of a description can change the union's output.**

    The key, in order, and every part of it geometric:

    1. the contour's bounding box, ``(min x, min y, max x, max y)`` over its
       control points -- coarse, cheap and the part that separates almost every
       pair in practice;
    2. the number of cubics -- a shape fact, not a name;
    3. the signed area -- which also separates the two windings of one ring;
    4. the **rotation-canonical point cycle** (:func:`_cycle_key`) -- the
       tie-break that makes the order *total*: two contours reaching this and
       still comparing equal draw the same ink in the same direction from the
       same points, so which of them comes first cannot matter.

    Nothing here reads an id, a role, a letter or a position in any list.  The
    result is therefore invariant under any permutation of the input, which is
    what :func:`phene_type.render.grotesque.render` and its two siblings rely
    on to keep a description's *order* out of the finished outline.
    """
    def key(contour: Contour) -> tuple:
        xs = [point[0] for cubic in contour for point in cubic]
        ys = [point[1] for cubic in contour for point in cubic]
        if not xs:
            return ((0.0, 0.0, 0.0, 0.0), 0, 0.0, ())
        return ((min(xs), min(ys), max(xs), max(ys)),
                len(contour), signed_area(contour), _cycle_key(contour))

    return tuple(sorted(contours, key=key))


# ---------------------------------------------------------------------------
# vectors
# ---------------------------------------------------------------------------

def unit(v: Point) -> Point:
    """``v`` scaled to length 1; a zero vector degrades to ``(1, 0)``."""
    length = math.hypot(v[0], v[1])
    if length <= 1e-12:
        return (1.0, 0.0)
    return (v[0] / length, v[1] / length)


def left_normal(direction: Point) -> Point:
    """Unit normal 90° counter-clockwise from ``direction`` (its left side)."""
    u = unit(direction)
    return (-u[1], u[0])


def shift(point: Point, direction: Point, length: float) -> Point:
    """``point`` moved ``length`` along ``direction`` (which need not be unit)."""
    return (point[0] + direction[0] * length, point[1] + direction[1] * length)


def reverse_cubic(c: Cubic) -> Cubic:
    return (c[3], c[2], c[1], c[0])


def reverse_path(cubics: Sequence[Cubic]) -> tuple[Cubic, ...]:
    return tuple(reverse_cubic(c) for c in reversed(cubics))


def line_cubic(p0: Point, p3: Point) -> CubicSegment:
    """A straight segment expressed as a cubic (controls at the thirds)."""
    dx, dy = p3[0] - p0[0], p3[1] - p0[1]
    return (p0, (p0[0] + dx / 3.0, p0[1] + dy / 3.0),
            (p0[0] + 2.0 * dx / 3.0, p0[1] + 2.0 * dy / 3.0), p3)


def quarter_arc(centre: Point, radius: float, e0: Point, e1: Point
                ) -> CubicSegment:
    """Quarter circle from ``centre + r·e0`` to ``centre + r·e1`` (e0 ⟂ e1)."""
    p0 = shift(centre, e0, radius)
    p3 = shift(centre, e1, radius)
    c1 = (p0[0] + KAPPA * radius * e1[0], p0[1] + KAPPA * radius * e1[1])
    c2 = (p3[0] + KAPPA * radius * e0[0], p3[1] + KAPPA * radius * e0[1])
    return (p0, c1, c2, p3)


def ellipse_contour(centre: Point, rx: float, ry: float) -> Contour:
    """A closed ellipse, four cubics, inscribed in ``centre ± (rx, ry)``.

    The round dot the punctuation census counts (54 faces of 72 draw the
    period's dot round, fill ratio 0.74-0.87 against a circle's pi/4 = 0.785).
    It is a *form* of the dot device, not a size: the ellipse is inscribed in
    exactly the ink box the square dot fills, so switching the device's shape
    moves no extent, only the boundary between the corners.
    """
    ex, ey = (1.0, 0.0), (0.0, 1.0)
    quarters = []
    for e0, e1 in ((ex, ey), (ey, (-ex[0], -ex[1])),
                   ((-ex[0], -ex[1]), (-ey[0], -ey[1])),
                   ((-ey[0], -ey[1]), ex)):
        p0 = (centre[0] + rx * e0[0], centre[1] + ry * e0[1])
        p3 = (centre[0] + rx * e1[0], centre[1] + ry * e1[1])
        c1 = (p0[0] + KAPPA * rx * e1[0], p0[1] + KAPPA * ry * e1[1])
        c2 = (p3[0] + KAPPA * rx * e0[0], p3[1] + KAPPA * ry * e0[1])
        quarters.append((p0, c1, c2, p3))
    return orient_ccw(close_contour(tuple(quarters)))


def signed_area(contour: Contour, samples: int = 12) -> float:
    """Signed area of a closed contour; positive is counter-clockwise.

    Sampled rather than integrated in closed form: only the sign and rough
    magnitude are ever used, and a sampled polygon decides both robustly.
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


def orient_ccw(contour: Contour) -> Contour:
    """``contour`` running counter-clockwise.

    Every contour a renderer emits is a solid piece of ink, so making them all
    wind the same way lets the hygiene union work under the nonzero rule
    without two overlapping strokes cancelling into a hole.
    """
    if signed_area(contour) >= 0.0:
        return contour
    return tuple(reverse_cubic(c) for c in reversed(contour))


def close_contour(contour: Contour, tolerance: float = 1e-9) -> Contour:
    """Drop zero-length pieces and join the last point back to the first."""
    kept = [c for c in contour
            if math.hypot(c[3][0] - c[0][0], c[3][1] - c[0][1]) > tolerance
            or math.hypot(c[1][0] - c[0][0], c[1][1] - c[0][1]) > tolerance]
    if not kept:
        return contour
    if kept[-1][3] != kept[0][0]:
        kept.append(line_cubic(kept[-1][3], kept[0][0]))
    return tuple(kept)


# ---------------------------------------------------------------------------
# cut terminals (ARCHITECTURE §5.2)
# ---------------------------------------------------------------------------

def cut_direction(terminal: Terminal, travel: Point) -> Point:
    """Unit direction of a cut terminal's cut line.

    ``shear_reference`` is already resolved (never ``auto``); ``shear_angle_deg``
    rotates the plane counter-clockwise from it.  The result is oriented to the
    *left* of travel, which makes the callers' arithmetic sign-free.
    """
    normal = left_normal(travel)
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


def cut_overhang(terminal: Terminal, travel: Point, radius: float) -> float:
    """How far the *left* edge runs past the node before the cut, in units.

    A cut plane at an angle to the stroke lengthens one side of the ink by
    ``r·(c·d)/(c·n)`` and shortens the other by the same amount, where ``c`` is
    the cut direction, ``d`` the outward travel direction and ``n`` its left
    normal.  ``radius`` is the half-width *on that side*, so a two-sided stroke
    passes its left and right half-widths separately.  A plane nearly parallel
    to the stroke would send the ratio to infinity, so it is clamped to two
    radii — unreachable under the ``auto`` reference, which always picks the
    cardinal plane nearer the perpendicular, and passed by an end standing on
    a metric line, which is cut on that line at any angle (the resolver's
    ``_MIN_LINE_CUT_SINE``): its overhang is the face's own, unclamped.
    """
    cut = cut_direction(terminal, travel)
    normal = left_normal(travel)
    sine = cut[0] * normal[0] + cut[1] * normal[1]
    if abs(sine) < _MIN_CUT_SINE:
        return 0.0
    forward = unit(travel)
    overhang = radius * (cut[0] * forward[0] + cut[1] * forward[1]) / sine
    if terminal.shear_reference == "horizontal":
        return overhang
    return min(max(overhang, -2.0 * radius), 2.0 * radius)


def shear_plane_frame(terminal: Terminal, travel: Point) -> tuple[Point, Point]:
    """The cut plane's two unit axes: ``(along, beyond)``.

    ``along`` runs in the plane, ``beyond`` is its normal pointing *out* of the
    stroke — the side on which a ``cut`` terminal forbids ink.
    """
    cut = cut_direction(terminal, travel)
    beyond = (cut[1], -cut[0])          # unit normal of the plane...
    if beyond[0] * travel[0] + beyond[1] * travel[1] < 0.0:
        beyond = (-beyond[0], -beyond[1])   # ...pointing out of the stroke
    return cut, beyond


def cut_trim(terminal: Terminal, node: Point, travel: Point, radius: float,
             *, reach_along: float | None = None,
             reach_beyond: float | None = None) -> Contour:
    """The slab of forbidden ink just beyond one cut plane (§5.2).

    A ``cut`` terminal's ink ends *exactly* at the node, and stroke expansion
    cannot promise that on its own: where a centerline curls tighter than half
    the stroke width the inner rail folds across the cut plane and leaves a
    spike beyond it.  The trim is bounded rather than a half-plane, because a
    stroke may legitimately cross the infinite plane again further along (g's
    tail rises back over its own terminal's height).

    The **default** box reaches :data:`CUT_TRIM_REACH` stroke widths along the
    plane and the same distance past it.  That default is a constant, and a
    constant cannot promise to hold a fold: the offset's excursion is bounded
    by the stroke half-width *normal* to the centerline but not *along* the
    plane, so on a stroke whose centerline runs far along its own cut plane the
    fold escapes the box and what is left of it hangs above the trim's own top
    edge as a ledge.  ``reach_along`` / ``reach_beyond`` let the caller pass the
    stroke's own ink lobe — the true bound, ``max(|offset onto the plane| +
    half)`` over the terminal's lobe — and the box is then the *larger* of the
    two, so the trim can only ever grow and can only ever remove ink the
    terminal's own declaration forbids.
    """
    reach = CUT_TRIM_REACH * 2.0 * radius
    along = reach if reach_along is None else max(reach, reach_along)
    depth = reach if reach_beyond is None else max(reach, reach_beyond)
    cut, beyond = shear_plane_frame(terminal, travel)
    a = shift(node, cut, along)
    b = shift(node, cut, -along)
    c = shift(b, beyond, depth)
    d = shift(a, beyond, depth)
    return orient_ccw((line_cubic(a, b), line_cubic(b, c),
                       line_cubic(c, d), line_cubic(d, a)))


# ---------------------------------------------------------------------------
# adaptive cubic fitting of a sampled curve
# ---------------------------------------------------------------------------

#: Parameters at which a fit is checked against the function it approximates.
_ERROR_SAMPLES = tuple((i + 1) / 10.0 for i in range(9))
#: Central-difference step for tangents, in units of the parameter interval.
_DERIVATIVE_STEP = 1e-5
#: Recursion cap; 12 halvings is 4096 pieces.
MAX_FIT_DEPTH = 12


def _tangent(f: Callable[[float], Point], u: float, lo: float, hi: float
             ) -> Point:
    """Numerical tangent of ``f`` at ``u``, one-sided at the interval ends."""
    h = _DERIVATIVE_STEP * max(hi - lo, 1e-9)
    if u - h < lo:
        a, b, c = f(u), f(u + h), f(u + 2.0 * h)
        return ((-3.0 * a[0] + 4.0 * b[0] - c[0]) / (2.0 * h),
                (-3.0 * a[1] + 4.0 * b[1] - c[1]) / (2.0 * h))
    if u + h > hi:
        a, b, c = f(u), f(u - h), f(u - 2.0 * h)
        return ((3.0 * a[0] - 4.0 * b[0] + c[0]) / (2.0 * h),
                (3.0 * a[1] - 4.0 * b[1] + c[1]) / (2.0 * h))
    a, b = f(u - h), f(u + h)
    return ((b[0] - a[0]) / (2.0 * h), (b[1] - a[1]) / (2.0 * h))


def _fit_once(f: Callable[[float], Point], u0: float, u1: float,
              lo: float, hi: float) -> CubicSegment:
    """One cubic through ``f(u0)`` and ``f(u1)`` with exact end tangents.

    The two handle lengths are solved so the cubic also passes through the
    curve's midpoint; when the end tangents are parallel that system is
    singular and the straight-line answer (handles at the thirds) is used.
    """
    p0, p3 = f(u0), f(u1)
    t0 = unit(_tangent(f, u0, lo, hi))
    t1 = unit(_tangent(f, u1, lo, hi))
    determinant = -(t0[0] * t1[1] - t0[1] * t1[0])
    chord = math.hypot(p3[0] - p0[0], p3[1] - p0[1])
    if abs(determinant) < 1e-9:
        a = b = chord
    else:
        mid = f(0.5 * (u0 + u1))
        vx = 8.0 * mid[0] - 4.0 * p0[0] - 4.0 * p3[0]
        vy = 8.0 * mid[1] - 4.0 * p0[1] - 4.0 * p3[1]
        a = (vx * -t1[1] + t1[0] * vy) / determinant
        b = (t0[0] * vy - vx * t0[1]) / determinant
        limit = 4.0 * chord + 1e-9
        a = min(max(a, 0.0), limit)
        b = min(max(b, 0.0), limit)
    return (p0, shift(p0, t0, a / 3.0), shift(p3, t1, -b / 3.0), p3)


def fit_error(f: Callable[[float], Point], u0: float, u1: float,
              fit: CubicSegment) -> float:
    """Worst parameter-matched deviation of ``fit`` from ``f`` on ``[u0, u1]``."""
    worst = 0.0
    for t in _ERROR_SAMPLES:
        exact = f(u0 + (u1 - u0) * t)
        approx = cubic_point(fit, t)
        worst = max(worst, math.hypot(approx[0] - exact[0], approx[1] - exact[1]))
    return worst


def fit_function(f: Callable[[float], Point], u0: float, u1: float, *,
                 tolerance: float, max_depth: int = MAX_FIT_DEPTH
                 ) -> tuple[CubicSegment, ...]:
    """Approximate ``f`` on ``[u0, u1]`` by cubics within ``tolerance`` units.

    The measure is the parameter-matched distance ``|Q(t) − f(u(t))|``, which
    upper-bounds the true geometric deviation, so the guarantee is
    conservative.  Halving is unconditional and depth-capped, which makes the
    subdivision pattern a pure function of the geometry.
    """
    out: list[CubicSegment] = []
    _fit_recursive(f, u0, u1, u0, u1, tolerance, 0, max_depth, out)
    return tuple(out)


def _fit_recursive(f: Callable[[float], Point], a: float, b: float,
                   lo: float, hi: float, tolerance: float, depth: int,
                   max_depth: int, out: list[CubicSegment]) -> None:
    fit = _fit_once(f, a, b, lo, hi)
    if depth >= max_depth or fit_error(f, a, b, fit) <= tolerance:
        out.append(fit)
        return
    middle = 0.5 * (a + b)
    _fit_recursive(f, a, middle, lo, hi, tolerance, depth + 1, max_depth, out)
    _fit_recursive(f, middle, b, lo, hi, tolerance, depth + 1, max_depth, out)


def stitch(pieces: Iterable[CubicSegment]) -> tuple[CubicSegment, ...]:
    """Bridge any gaps between consecutive pieces with straight segments."""
    out: list[CubicSegment] = []
    for piece in pieces:
        if out and math.hypot(piece[0][0] - out[-1][3][0],
                              piece[0][1] - out[-1][3][1]) > 1e-9:
            out.append(line_cubic(out[-1][3], piece[0]))
        out.append(piece)
    return tuple(out)
