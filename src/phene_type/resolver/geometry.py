"""Cubic Bézier primitives used by the form constructors.

Everything here is plain planar geometry in **font units**; nothing knows
about roles, genomes or renderers.  Curvature is *signed* (positive = turning
counter-clockwise), because the sign is what distinguishes an arc from an
inflection and the constructors rely on it.

The one non-obvious identity used throughout: for a cubic ``(P0, C1, C2, P3)``
written as ``C1 = P0 + d0*u`` and ``C2 = P3 - d1*v`` (``u`` the outgoing unit
tangent at the start, ``v`` the incoming unit tangent at the end), the signed
end curvatures are

    k0 = (2/3) * (cross(u, P3-P0) - d1*cross(u, v)) / d0**2
    k1 = (2/3) * (cross(P3-P0, v) - d0*cross(u, v)) / d1**2

which is what :func:`solve_legs` inverts to place curvature where a G2 join
needs it.
"""

from __future__ import annotations

import math
from typing import Sequence

__all__ = [
    "Cubic",
    "Point",
    "add",
    "chord_length",
    "cross",
    "cubic_curvature",
    "cubic_length",
    "cubic_point",
    "count_inflections",
    "cubic_tangent",
    "curvature_at_ends",
    "direction_deg",
    "distance",
    "end_curvatures",
    "hermite",
    "intersect_cubics",
    "intersect_lengths",
    "nearest_on_cubics",
    "normalize",
    "point_at_arc_length",
    "polyline",
    "scale",
    "solve_legs",
    "split_cubic",
    "sub_cubic",
    "sub_path",
    "sub_path_param",
]

Point = tuple[float, float]
Cubic = tuple[Point, Point, Point, Point]

_EPS = 1e-12

#: How near its own end a path's parameter may fall and still count as a
#: CROSSING rather than a meeting.  Two members that run to the same
#: declared node touch at their ends; that is the thing a crossing is not.
_HIT = 1e-9


def add(a: Point, b: Point) -> Point:
    return (a[0] + b[0], a[1] + b[1])


def sub(a: Point, b: Point) -> Point:
    return (a[0] - b[0], a[1] - b[1])


def scale(a: Point, k: float) -> Point:
    return (a[0] * k, a[1] * k)


def cross(a: Point, b: Point) -> float:
    return a[0] * b[1] - a[1] * b[0]


def dot(a: Point, b: Point) -> float:
    return a[0] * b[0] + a[1] * b[1]


def distance(a: Point, b: Point) -> float:
    return math.hypot(b[0] - a[0], b[1] - a[1])


def normalize(a: Point) -> Point:
    length = math.hypot(a[0], a[1])
    if length <= _EPS:
        return (0.0, 0.0)
    return (a[0] / length, a[1] / length)


def direction_deg(a: Point) -> float:
    """Direction of a vector, degrees CCW from +x in ``[-180, 180]``."""
    return math.degrees(math.atan2(a[1], a[0]))


def hermite(p0: Point, u: Point, d0: float, p3: Point, v: Point, d1: float) -> Cubic:
    """Cubic from endpoints, unit tangents and control-leg lengths.

    ``u`` points out of ``p0`` along the curve, ``v`` points into ``p3``.
    """
    return (p0, add(p0, scale(u, d0)), sub(p3, scale(v, d1)), p3)


def cubic_point(c: Cubic, t: float) -> Point:
    mt = 1.0 - t
    a = mt * mt * mt
    b = 3.0 * mt * mt * t
    d = 3.0 * mt * t * t
    e = t * t * t
    return (a * c[0][0] + b * c[1][0] + d * c[2][0] + e * c[3][0],
            a * c[0][1] + b * c[1][1] + d * c[2][1] + e * c[3][1])


def cubic_tangent(c: Cubic, t: float) -> Point:
    """First derivative; falls back to the next non-degenerate difference."""
    mt = 1.0 - t
    dx = 3.0 * (mt * mt * (c[1][0] - c[0][0]) + 2.0 * mt * t * (c[2][0] - c[1][0])
                + t * t * (c[3][0] - c[2][0]))
    dy = 3.0 * (mt * mt * (c[1][1] - c[0][1]) + 2.0 * mt * t * (c[2][1] - c[1][1])
                + t * t * (c[3][1] - c[2][1]))
    if math.hypot(dx, dy) > 1e-9:
        return (dx, dy)
    for probe in (t + 1e-4, t - 1e-4):
        if 0.0 <= probe <= 1.0:
            other = cubic_point(c, probe)
            here = cubic_point(c, t)
            delta = sub(other, here) if probe > t else sub(here, other)
            if math.hypot(*delta) > 1e-12:
                return delta
    return sub(c[3], c[0])


def _second_derivative(c: Cubic, t: float) -> Point:
    mt = 1.0 - t
    return (6.0 * (mt * (c[2][0] - 2 * c[1][0] + c[0][0])
                   + t * (c[3][0] - 2 * c[2][0] + c[1][0])),
            6.0 * (mt * (c[2][1] - 2 * c[1][1] + c[0][1])
                   + t * (c[3][1] - 2 * c[2][1] + c[1][1])))


def cubic_curvature(c: Cubic, t: float) -> float:
    """Signed curvature at ``t`` (1/font units); positive turns CCW."""
    first = cubic_tangent(c, t)
    second = _second_derivative(c, t)
    speed = math.hypot(*first)
    if speed <= 1e-9:
        return 0.0
    return cross(first, second) / (speed ** 3)


def split_cubic(c: Cubic, t: float) -> tuple[Cubic, Cubic]:
    """De Casteljau split; both halves are exact reparametrizations."""
    p0, p1, p2, p3 = c
    a = (p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t)
    b = (p1[0] + (p2[0] - p1[0]) * t, p1[1] + (p2[1] - p1[1]) * t)
    d = (p2[0] + (p3[0] - p2[0]) * t, p2[1] + (p3[1] - p2[1]) * t)
    e = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
    f = (b[0] + (d[0] - b[0]) * t, b[1] + (d[1] - b[1]) * t)
    g = (e[0] + (f[0] - e[0]) * t, e[1] + (f[1] - e[1]) * t)
    return (p0, a, e, g), (g, f, d, p3)


def sub_cubic(c: Cubic, t0: float, t1: float) -> Cubic:
    """The piece of ``c`` between ``t0`` and ``t1``, exactly (no re-shaping)."""
    if t0 > t1:
        return _reverse(sub_cubic(c, t1, t0))
    if t0 <= 0.0 and t1 >= 1.0:
        return c
    _, tail = split_cubic(c, t0) if t0 > 0.0 else (None, c)
    if t1 >= 1.0:
        return tail
    scaled = (t1 - t0) / (1.0 - t0) if t0 < 1.0 else 0.0
    head, _ = split_cubic(tail, scaled)
    return head


def _reverse(c: Cubic) -> Cubic:
    return (c[3], c[2], c[1], c[0])


def polyline(cubics: tuple[Cubic, ...], per_curve: int = 48) -> list[Point]:
    """Uniformly sampled polyline, endpoints included, no duplicates at joins."""
    points: list[Point] = []
    for index, c in enumerate(cubics):
        start = 0 if index == 0 else 1
        for step in range(start, per_curve + 1):
            points.append(cubic_point(c, step / per_curve))
    return points


def cubic_length(c: Cubic, samples: int = 64) -> float:
    """Polyline approximation of arc length."""
    total = 0.0
    previous = cubic_point(c, 0.0)
    for step in range(1, samples + 1):
        current = cubic_point(c, step / samples)
        total += distance(previous, current)
        previous = current
    return total


def chord_length(cubics: tuple[Cubic, ...]) -> float:
    """Arc length of a whole path."""
    return sum(cubic_length(c) for c in cubics)


def intersect_lengths(p0: Point, u: Point, p3: Point, v: Point
                      ) -> tuple[float, float] | None:
    """Distances from ``p0`` and to ``p3`` of the tangent lines' intersection.

    Returns ``None`` when the tangents are parallel.  A negative distance means
    the intersection lies behind that endpoint, which the constructors treat as
    "no usable corner".
    """
    denominator = cross(u, v)
    if abs(denominator) < 1e-9:
        return None
    delta = sub(p3, p0)
    len_a = cross(delta, v) / denominator
    len_b = cross(u, delta) / denominator
    return (len_a, len_b)


def end_curvatures(p0: Point, u: Point, d0: float, p3: Point, v: Point, d1: float
                   ) -> tuple[float, float]:
    """Signed curvatures at both ends of the cubic :func:`hermite` would build."""
    delta = sub(p3, p0)
    s = cross(u, v)
    k0 = (2.0 / 3.0) * (cross(u, delta) - d1 * s) / max(d0 * d0, _EPS)
    k1 = (2.0 / 3.0) * (cross(delta, v) - d0 * s) / max(d1 * d1, _EPS)
    return (k0, k1)


def curvature_at_ends(c: Cubic) -> tuple[float, float]:
    """Signed curvature at ``t = 0`` and ``t = 1`` of an existing cubic."""
    return (cubic_curvature(c, 0.0), cubic_curvature(c, 1.0))


def solve_legs(p0: Point, u: Point, p3: Point, v: Point, target0: float,
               target1: float, guess: tuple[float, float]
               ) -> tuple[float, float, bool]:
    """Leg lengths giving the requested signed end curvatures.

    The two curvature equations reduce to one: the start-curvature equation is
    linear in ``d1``, so substituting it into the end-curvature equation leaves
    a single continuous function of ``d0`` whose root is bracketed by a scan and
    found by bisection.  (Iterating the two equations alternately looks
    natural and diverges: the product of the cross-derivatives exceeds 1 for
    ordinary bowl quadrants.)

    ``guess`` is the span's NATURAL legs: the caller's leg factor times the
    distances from each endpoint to the corner where the two tangent lines
    meet (``curves._natural_legs``).  Natural legs that already give both
    requested curvatures (to the tolerance ``exact`` is judged by) are kept
    as they are, and no root is searched for.  This is the case of two
    adjacent quadrants that mirror each other -- their natural curvatures
    are equal, so the shared target is each one's own -- where the scan's
    first bracketed root is a short leg against a long one (35 against a
    natural 113) that bends the span out of the arc it is a quadrant of.

    Otherwise the scan takes the FIRST root it brackets, and that rule is
    knowingly left as it was: where the natural legs are not exact, the first
    root can be spurious too (the 5's tail, the 3's ends, the bowl joins of
    a, b, d, p, q and B).  Taking the root nearest the natural legs there
    moves those glyphs and is held for its own change.

    Returns ``(d0, d1, exact)``; ``exact`` is False when no root exists in the
    feasible range, in which case the caller's guess is kept and the join is G1
    rather than G2.
    """
    delta = sub(p3, p0)
    span = max(math.hypot(*delta), _EPS)
    s = cross(u, v)
    if abs(s) < 1e-9:
        # parallel tangents: the piece is straight-ish and carries no curvature
        return (guess[0], guess[1], abs(target0) < 1e-12 and abs(target1) < 1e-12)
    if _gives(p0, u, guess[0], p3, v, guess[1], target0, target1):
        return (guess[0], guess[1], True)
    sigma = math.copysign(1.0, s)
    magnitude = abs(s)
    a_term = cross(u, delta) * sigma
    b_term = cross(delta, v) * sigma
    t0 = target0 * sigma
    t1 = target1 * sigma
    # bound the search to a sane multiple of the natural legs: an unbounded
    # solution to an unreachable curvature pair produces a crossed control
    # polygon (a visible wiggle) rather than a better join
    lo = max(1e-6 * span, 0.25 * guess[0])
    hi = min(4.0 * span, 2.5 * guess[0])
    if t0 > 0.0:
        hi = min(hi, math.sqrt(max(a_term, 0.0) / (1.5 * t0)))
    hi = max(hi, lo * 1.000001)
    if hi <= lo or a_term <= 0.0:
        return (guess[0], guess[1], False)

    def leg_b(d0: float) -> float:
        return (a_term - 1.5 * t0 * d0 * d0) / magnitude

    def residual(d0: float) -> float | None:
        d1 = leg_b(d0)
        if d1 <= lo:
            return None
        return (2.0 / 3.0) * (b_term - d0 * magnitude) / (d1 * d1) - t1

    samples = 256
    previous_x: float | None = None
    previous_y: float | None = None
    bracket: tuple[float, float] | None = None
    best: tuple[float, float] | None = None
    for step in range(samples + 1):
        x = lo + (hi - lo) * step / samples
        y = residual(x)
        if y is None:
            continue
        if best is None or abs(y) < best[1]:
            best = (x, abs(y))
        if previous_y is not None and (y > 0.0) != (previous_y > 0.0):
            bracket = (previous_x, x)  # type: ignore[assignment]
            break
        previous_x, previous_y = x, y
    if bracket is None:
        # unreachable curvature pair: keep the natural legs, which give a sane
        # shape, and let the caller know the join is G1 rather than G2
        return (guess[0], guess[1], False)
    low, high = bracket
    low_value = residual(low)
    for _ in range(80):
        middle = 0.5 * (low + high)
        value = residual(middle)
        if value is None:
            break
        if low_value is not None and (value > 0.0) == (low_value > 0.0):
            low, low_value = middle, value
        else:
            high = middle
        if high - low < 1e-12 * span:
            break
    d0 = 0.5 * (low + high)
    d1 = min(max(leg_b(d0), 0.25 * guess[1]), 2.5 * guess[1])
    return (d0, d1, _gives(p0, u, d0, p3, v, d1, target0, target1))


def _gives(p0: Point, u: Point, d0: float, p3: Point, v: Point, d1: float,
           target0: float, target1: float) -> bool:
    """Whether legs ``(d0, d1)`` reach both target curvatures, to 1e-6."""
    achieved = end_curvatures(p0, u, d0, p3, v, d1)
    return (abs(achieved[0] - target0) <= 1e-6 * max(1.0, abs(target0))
            and abs(achieved[1] - target1) <= 1e-6 * max(1.0, abs(target1)))


def nearest_on_cubics(cubics: tuple[Cubic, ...], target: Point,
                      coarse: int = 96) -> tuple[int, float, float]:
    """Nearest point of a path to ``target``: ``(cubic index, t, distance)``.

    A coarse sample followed by a golden-section refinement; deterministic and
    good to well under a font unit for the curve sizes used here.
    """
    best = (0, 0.0, float("inf"))
    for index, c in enumerate(cubics):
        for step in range(coarse + 1):
            t = step / coarse
            d = distance(cubic_point(c, t), target)
            if d < best[2]:
                best = (index, t, d)
    index, t, _ = best
    c = cubics[index]
    lo = max(0.0, t - 1.0 / coarse)
    hi = min(1.0, t + 1.0 / coarse)
    ratio = (math.sqrt(5.0) - 1.0) / 2.0
    a, b = lo, hi
    x1 = b - ratio * (b - a)
    x2 = a + ratio * (b - a)
    f1 = distance(cubic_point(c, x1), target)
    f2 = distance(cubic_point(c, x2), target)
    for _ in range(60):
        if f1 < f2:
            b, x2, f2 = x2, x1, f1
            x1 = b - ratio * (b - a)
            f1 = distance(cubic_point(c, x1), target)
        else:
            a, x1, f1 = x1, x2, f2
            x2 = a + ratio * (b - a)
            f2 = distance(cubic_point(c, x2), target)
        if b - a < 1e-10:
            break
    t = 0.5 * (a + b)
    return (index, t, distance(cubic_point(c, t), target))


def intersect_cubics(a: tuple[Cubic, ...], b: tuple[Cubic, ...],
                     coarse: int = 64) -> list[tuple[float, float, Point]]:
    """Every place two paths CROSS: ``(a's parameter, b's, the point)``.

    In order along ``a``, duplicates merged, the same shape of answer
    :func:`phene_type.resolver.derive.iso_roots` returns for a path and an
    iso-line -- this is the same question asked of two paths.  Returning all
    of them rather than one is deliberate: a caller that needs exactly one
    crossing has to be able to SAY SO and be refused when the description is
    ambiguous, which is §2.0 item 13's rule for every other derivation.

    A crossing is where the paths meet with neither of them ENDING there.
    Two members that run to the same declared node touch at it; that is a
    meeting and not a crossing, and the test that separates them is on the
    PATH parameter, not on the flattening's segment parameter -- a
    flattening dense enough to be accurate puts a sample exactly on the
    crossing whenever the two curves are symmetric about it, and that hit is
    a real crossing sitting on a segment boundary.

    The polyline hit is refined by Newton steps on the two parameters, which
    converges in a few iterations where the curves cross transversally.  A
    TANGENTIAL touch has no well-defined crossing and is not reported: the
    Newton step is singular there, which is the same degeneracy
    ``along-degenerate`` and the aperture's throat already refuse rather
    than guess at.
    """
    if not a or not b:
        return []
    pa, pb = polyline(a, per_curve=coarse), polyline(b, per_curve=coarse)
    span_a, span_b = len(pa) - 1, len(pb) - 1
    if span_a <= 0 or span_b <= 0:
        return []
    hits: list[tuple[float, float]] = []
    for i in range(span_a):
        p0, d0 = pa[i], sub(pa[i + 1], pa[i])
        for j in range(span_b):
            q0, d1 = pb[j], sub(pb[j + 1], pb[j])
            denominator = cross(d0, d1)
            if abs(denominator) < _EPS:
                continue                       # parallel here
            delta = sub(q0, p0)
            s_ = cross(delta, d1) / denominator
            u_ = cross(delta, d0) / denominator
            if not (0.0 <= s_ <= 1.0 and 0.0 <= u_ <= 1.0):
                continue                       # the segments miss
            hits.append(((i + s_) / span_a, (j + u_) / span_b))

    def at(path: tuple[Cubic, ...], parameter: float) -> tuple[Point, Point]:
        count = len(path)
        scaled = min(max(parameter, 0.0), 1.0) * count
        index = min(int(scaled), count - 1)
        t = scaled - index
        return cubic_point(path[index], t), cubic_tangent(path[index], t)

    out: list[tuple[float, float, Point]] = []
    for ta, tb in hits:
        ok = True
        for _ in range(24):
            point_a, tangent_a = at(a, ta)
            point_b, tangent_b = at(b, tb)
            residual = sub(point_b, point_a)
            if abs(residual[0]) < 1e-9 and abs(residual[1]) < 1e-9:
                break
            # d(point)/d(path parameter): `at` scales the parameter by the
            # cubic COUNT, so the chain rule multiplies by it.  Dividing here
            # is right only for a one-cubic path, which is exactly the shape
            # a unit test reaches for and the shape no real member has.
            ja, jb = scale(tangent_a, float(len(a))), scale(tangent_b, float(len(b)))
            denominator = cross(ja, jb)
            if abs(denominator) < _EPS:
                ok = False                     # tangential: nothing to find
                break
            ta += cross(residual, jb) / denominator
            tb += cross(residual, ja) / denominator
            if not (0.0 <= ta <= 1.0 and 0.0 <= tb <= 1.0):
                ok = False                     # refined off the end
                break
        if not ok or not (_HIT < ta < 1.0 - _HIT and _HIT < tb < 1.0 - _HIT):
            continue                           # off the end, or a shared END
        point, _ = at(a, ta)
        if any(abs(ta - seen) < 1e-6 for seen, _, _ in out):
            continue                           # one crossing found twice
        out.append((ta, tb, point))
    out.sort(key=lambda hit: hit[0])
    return out


def sub_path_param(cubics: tuple[Cubic, ...], index: int, t: float) -> float:
    """Whole-path parameter in ``[0, 1]`` of ``(cubic index, t)``.

    The path parameter is piecewise-uniform per cubic — the same convention
    :class:`~phene_type.model.resolved.BoundarySpan` uses.
    """
    count = len(cubics)
    if count == 0:
        return 0.0
    return (index + t) / count


def sub_path(cubics: tuple[Cubic, ...], t0: float, t1: float) -> tuple[Cubic, ...]:
    """The piece of a path between two whole-path parameters, in walk order."""
    if t1 < t0:
        return tuple(_reverse(c) for c in reversed(sub_path(cubics, t1, t0)))
    count = len(cubics)
    lo = max(0.0, min(1.0, t0)) * count
    hi = max(0.0, min(1.0, t1)) * count
    out: list[Cubic] = []
    for index, c in enumerate(cubics):
        start = max(lo, index)
        end = min(hi, index + 1)
        if end - start <= 1e-12:
            continue
        out.append(sub_cubic(c, start - index, end - index))
    return tuple(out)


def count_inflections(cubics: Sequence[Cubic], per_curve: int = 24,
                      floor: float = 1e-9) -> int:
    """Sign changes of the signed curvature along a path.

    Curvature magnitudes below ``floor`` are treated as straight and do not
    start or end a sign run, so a straight span between two same-turning
    curves is not miscounted as two inflections.
    """
    signs: list[int] = []
    for index, cubic in enumerate(cubics):
        for step in range(per_curve + 1):
            if index and step == 0:
                continue
            value = cubic_curvature(cubic, step / per_curve)
            if abs(value) <= floor:
                continue
            sign = 1 if value > 0.0 else -1
            if not signs or signs[-1] != sign:
                signs.append(sign)
    return max(0, len(signs) - 1)


def point_at_arc_length(cubics: Sequence[Cubic], length: float, *,
                        from_end: bool, samples_per_curve: int = 64) -> Point:
    """The point ``length`` of arc **back** from one end of a path.

    Used to reposition an aperture's mouth terminal along the stroke it
    belongs to; ``length`` beyond the path returns the far endpoint.
    """
    points: list[Point] = []
    for index, cubic in enumerate(cubics):
        for step in range(samples_per_curve + 1):
            if index and step == 0:
                continue
            points.append(cubic_point(cubic, step / samples_per_curve))
    if from_end:
        points.reverse()
    walked = 0.0
    for previous, current in zip(points, points[1:]):
        step = distance(previous, current)
        if walked + step >= length:
            remainder = (length - walked) / step if step > 0 else 0.0
            return (previous[0] + (current[0] - previous[0]) * remainder,
                    previous[1] + (current[1] - previous[1]) * remainder)
        walked += step
    return points[-1]
