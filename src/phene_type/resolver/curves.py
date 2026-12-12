"""The five form constructors (DESCRIPTION-SPEC §3.2, ARCHITECTURE §6 stage 5).

``line``, ``arc``, ``arch``, ``s_curve`` and ``loop`` all reduce to one
machine: a **chain of cubics through classified points with shared curvature
targets at the joins**.  The chain builder gives each interior join one signed
curvature that both neighbours are solved to, so the centerline is G2 inside a
form wherever the geometry admits it (ARCHITECTURE §5.3), and it needs no
special case for an inflection: when the two sides of a join turn opposite
ways the shared target is zero, which *is* an inflection.

What differs per form is only how the points and tangents are obtained:

``line``
    one straight cubic per consecutive pair, so a through-node is exactly a
    cubic boundary.
``arc``
    the interior waypoints are extremes (a horizontal or vertical tangent,
    whichever the neighbour chord implies); an endpoint that is not itself the
    path's extreme in its direction is a **truncation** of the quadrant that
    runs on to the virtual extreme — the model the worked corpus was authored
    against (e's terminal and a's hook end both sit on the superellipse of
    their own arc to within 0.001 of the frame).
``arch``
    a two-piece curve — springing run and crown-to-descent — followed by the
    straight run into ``to``; the blend point is computed here and never
    stored.
``s_curve``
    tangents come from the authored ``tangent``, from the frame limit a
    waypoint sits on (an ink extreme has an axis-aligned tangent, which is
    what pins s's width), or from the neighbour chord; fullness is the role's
    ``tension``.
``loop``
    the closed four-extreme cycle of the ``box``.

Squareness reaches the geometry as the superellipse exponent
``2 + 4 * squareness`` (ARCHITECTURE decision 24) through :func:`kappa`, the
control-leg ratio that makes a cubic quadrant match that superellipse at its
45° point.  All coordinates are font units; all insets have already been
applied by the caller, which owns the weight law.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Mapping, Sequence

from phene_type.model.errors import Diagnostic, ResolveError
from phene_type.resolver.geometry import (
    Cubic,
    count_inflections,
    Point,
    distance,
    end_curvatures,
    hermite,
    intersect_lengths,
    nearest_on_cubics,
    normalize,
    solve_legs,
    sub,
    sub_path,
)

__all__ = [
    "bow_normal",
    "Construction",
    "anchors_for",
    "build_chain",
    "construct_arc",
    "construct_arch",
    "construct_line",
    "construct_ring",
    "construct_scurve",
    "continuation_extreme",
    "kappa",
]

_STRAIGHT_LEG = 1.0 / 3.0
#: Leg ratio used when the tangent lines do not give a usable corner (they are
#: parallel, or they meet behind an endpoint): 0.75 of the nominal ratio
#: against the chord reproduces the circular quadrant's 0.39 * chord.
_FALLBACK_LEG = 0.75
#: A span whose end tangents both lie within one degree of its chord is
#: straight (:func:`_runs_straight`): the sine of that degree.
_STRAIGHT_TOL = math.sin(math.radians(1.0))
#: Two coordinates closer than this, in font units, are ONE coordinate to the
#: arc's construction: a point this close to level with its arc's end leaves
#: it along a level run (:func:`_extreme_tangents`), and an end whose travel
#: is this close to level arrives level (:func:`_tangent_for`).  It is the
#: precision the resolver publishes a centreline at (six decimals,
#: ``resolve._round_cubic``).  Two anchors stated on one line are inset each
#: by its own reading of the weight law, and the readings agree only to the
#: arithmetic's noise: a tangent read 4e-9 degrees off level at a waypoint
#: and exactly level at the end beside it.  Under the untilted law that
#: noise moves no inset, the level stroke being the law's thinnest (its
#: slope there is zero); under a stated stress it is not, so the D's heel
#: and the waypoint beside it stood 4e-10 (1.0 degree) to 7e-10 units (2.4)
#: apart, the end's one-sided travel doubled that past a test at 1e-9, the
#: run's end read as a vertical extreme and the bowl arrived at its heel
#: upright (2026-12-11, the transitional draft at 2.4 degrees: heel 26.31
#: -> 30.87 units, the bowl's ink 5.4 units past the body box).
_LEVEL_TOL = 1e-6
#: The least height, in font units, an arch's far quadrant can be drawn at:
#: a blend closer to the crown than this stands on the crown's line, within
#: the tolerance every renderer reads a point as standing on a metric line
#: (the serif renderer's ``_ON_LINE``).  Below it the quadrant is a quarter
#: turn packed into a run the outline cannot follow: the offset's fold test
#: steps over the whole turn, the inner rail comes back as a loop, and the
#: outline encloses a sliver (read 2026-12-08 on the five sans styles:
#: refused at 0.5-1.5 units, drawn at 1.7 and above).  A quadrant that short
#: is a corner, which the arch construction does not draw, so it refuses it
#: as it refuses a blend at the crown.
ARCH_QUADRANT_FLOOR = 2.0


def kappa(exponent: float) -> float:
    """Control-leg ratio of the cubic matching a superellipse quadrant.

    A quadrant cubic with legs ``kappa * corner distance`` passes through the
    superellipse's 45° point ``2**(-1/n)``; solving
    ``(4 + 3*kappa)/8 == 2**(-1/n)`` gives this.  ``n = 2`` returns the
    classical 0.5523 circle constant, and larger exponents (squarer curves)
    return longer legs.
    """
    return (8.0 * 2.0 ** (-1.0 / exponent) - 4.0) / 3.0


@dataclass(frozen=True)
class Construction:
    """A constructed centerline plus where each authored point landed on it.

    ``anchors`` maps an authored point key (``"from"``, ``"to"``,
    ``"through[2]"``) to its whole-path parameter in ``[0, 1]``, so the
    splitter and the feature assembly never have to re-find a node.
    """

    cubics: tuple[Cubic, ...]
    anchors: Mapping[str, float] = field(default_factory=dict)
    diagnostics: tuple[Diagnostic, ...] = ()


def _path_parameter(count: int, index: int, t: float) -> float:
    return (index + t) / count if count else 0.0


# ---------------------------------------------------------------------------
# the chain builder
# ---------------------------------------------------------------------------

def _runs_straight(p0: Point, u: Point, p3: Point, v: Point) -> bool:
    """Do both end tangents lie along the chord, within :data:`_STRAIGHT_TOL`?

    Such a span IS straight: its tangent lines all but coincide, so where they
    "meet" is wherever rounding puts it, and a corner read off them sets one
    leg anywhere from the whole span to nothing -- a fold at that end.
    """
    span = distance(p0, p3)
    if span <= 0.0:
        return False
    chord = ((p3[0] - p0[0]) / span, (p3[1] - p0[1]) / span)
    return all(abs(t[0] * chord[1] - t[1] * chord[0]) < _STRAIGHT_TOL
               and t[0] * chord[0] + t[1] * chord[1] > 0.0 for t in (u, v))


def _natural_legs(p0: Point, u: Point, p3: Point, v: Point) -> tuple[float, float]:
    """Corner distances of a span, with degenerate corners replaced.

    The tangent lines give a usable corner only when they meet ahead of both
    endpoints and within a couple of chord lengths; a corner behind an endpoint
    or several chords away would otherwise become a control leg of absurd
    length.  A *short* corner distance is legitimate — it is how a bowl leaves
    a stem a few units below its own top extreme — and is kept.
    """
    span = distance(p0, p3)
    fallback = _FALLBACK_LEG * span
    lengths = intersect_lengths(p0, u, p3, v)
    if lengths is None or _runs_straight(p0, u, p3, v):
        return (_STRAIGHT_LEG * span, _STRAIGHT_LEG * span)
    usable = []
    for length in lengths:
        usable.append(length if 0.0 < length < 2.0 * span else fallback)
    return (usable[0], usable[1])


def build_chain(points: Sequence[Point], tangents: Sequence[Point], factor: float,
                *, closed: bool = False,
                end_targets: tuple[float | None, float | None] = (None, None),
                factors: Sequence[float] | None = None,
                ) -> tuple[tuple[Cubic, ...], bool]:
    """Cubics through ``points`` with ``tangents``, G2 at every interior join.

    ``factor`` is the control-leg ratio: :func:`kappa` of the superellipse
    exponent for arcs and loops, the role's ``tension`` for s-curves.
    ``factors``, when given, is that ratio PER PIECE (one entry per span, in
    order) and stands in for ``factor``: an arch whose two quadrants have
    different exponents (§3.2) is the one caller.  Returns
    the cubics and whether every join reached its target exactly (a False
    means at least one join is G1 because a leg clamped).
    """
    count = len(points)
    if count < 2:
        raise ResolveError("a curve chain needs at least two points")
    piece_count = count if closed else count - 1
    if factors is not None and len(factors) != piece_count:
        raise ResolveError(f"build_chain: {len(factors)} leg factor(s) for "
                           f"{piece_count} piece(s)")
    legs: list[tuple[float, float]] = []
    naturals: list[tuple[float, float]] = []
    for index in range(piece_count):
        p0 = points[index]
        p3 = points[(index + 1) % count]
        u = tangents[index]
        v = tangents[(index + 1) % count]
        base = _natural_legs(p0, u, p3, v)
        ratio = factor if factors is None else factors[index]
        guess = (ratio * base[0], ratio * base[1])
        legs.append(guess)
        naturals.append(end_curvatures(p0, u, guess[0], p3, v, guess[1]))

    def shared(a: float, b: float) -> float:
        """Curvature both sides of a join are solved to."""
        if abs(a) < 1e-12 or abs(b) < 1e-12:
            return a if abs(a) > abs(b) else b
        if (a > 0.0) != (b > 0.0):
            return 0.0  # opposite turns meet: this join is the inflection
        return math.copysign(math.sqrt(abs(a) * abs(b)), a)

    targets: list[list[float]] = [[naturals[i][0], naturals[i][1]]
                                  for i in range(piece_count)]
    for index in range(piece_count):
        following = (index + 1) % piece_count
        if not closed and following == 0:
            continue
        value = shared(naturals[index][1], naturals[following][0])
        targets[index][1] = value
        targets[following][0] = value
    if not closed:
        if end_targets[0] is not None:
            targets[0][0] = end_targets[0]
        if end_targets[1] is not None:
            targets[-1][1] = end_targets[1]

    cubics: list[Cubic] = []
    exact = True
    for index in range(piece_count):
        p0 = points[index]
        p3 = points[(index + 1) % count]
        u = tangents[index]
        v = tangents[(index + 1) % count]
        if _runs_straight(p0, u, p3, v):
            # a straight span carries no curvature to solve for
            d0, d1 = legs[index]
        else:
            d0, d1, ok = solve_legs(p0, u, p3, v, targets[index][0],
                                    targets[index][1], legs[index])
            exact = exact and ok
        cubics.append(hermite(p0, u, d0, p3, v, d1))
    return (tuple(cubics), exact)


# ---------------------------------------------------------------------------
# line
# ---------------------------------------------------------------------------

def bow_normal(p0: Point, p1: Point) -> Point:
    """The unit normal a positive ``camber:`` displaces toward.

    Canonical, not authoring-order-dependent: the chord is directed from its
    LOWER endpoint to its UPPER one (ties broken left-to-right), and the
    normal is the left-hand one of that direction.  This is the convention of
    the ``seven_bow_over_chord`` probe, so a declared bow and a measured bow
    carry the same sign and the §13.1 envelope check is a direct comparison.
    """
    a, b = (p0, p1) if (p0[1], p0[0]) <= (p1[1], p1[0]) else (p1, p0)
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    if length < 1e-12:
        return (0.0, 0.0)
    return (-dy / length, dx / length)


def construct_line(points: Sequence[Point], keys: Sequence[str],
                   bow: float = 0.0) -> Construction:
    """Straight run through every authored point, one cubic per span.

    Through-nodes are validated collinear (DESCRIPTION-SPEC §3.2), so making
    each of them a cubic boundary changes no geometry and makes splitting
    exact.

    ``bow`` bends the run off its own chord: a signed maximum
    perpendicular deviation, over the chord length, toward
    :func:`bow_normal`'s side.  A cubic whose two controls are displaced
    perpendicular by ``d`` reaches ``0.75 d`` at its midpoint, so the
    displacement that delivers a deviation of ``bow x chord`` is
    ``(4/3) x bow x chord``.  The endpoints do not move: a bow is a statement
    about the stroke BETWEEN its anchors, never about where they are.  Nothing
    else in the construction changes, and ``bow = 0`` reproduces the straight
    controls exactly (the neutral of every edge that does not declare one).
    """
    if len(points) < 2:
        raise ResolveError("a line needs two endpoints")
    if bow and len(points) != 2:
        raise ResolveError(
            "camber: is a statement about one chord and this line has "
            f"{len(points)} anchors; a bowed run through an interior node has "
            "no single chord to deviate from")
    cubics: list[Cubic] = []
    for index in range(len(points) - 1):
        p0, p3 = points[index], points[index + 1]
        delta = sub(p3, p0)
        c1 = (p0[0] + delta[0] / 3.0, p0[1] + delta[1] / 3.0)
        c2 = (p0[0] + 2.0 * delta[0] / 3.0, p0[1] + 2.0 * delta[1] / 3.0)
        if bow:
            normal = bow_normal(p0, p3)
            offset = (4.0 / 3.0) * bow * math.hypot(delta[0], delta[1])
            c1 = (c1[0] + normal[0] * offset, c1[1] + normal[1] * offset)
            c2 = (c2[0] + normal[0] * offset, c2[1] + normal[1] * offset)
        cubics.append((p0, c1, c2, p3))
    count = len(cubics)
    anchors = {key: _path_parameter(count, index, 0.0) if index < count else 1.0
               for index, key in enumerate(keys)}
    anchors[keys[-1]] = 1.0
    return Construction(cubics=tuple(cubics), anchors=anchors)


# ---------------------------------------------------------------------------
# arc
# ---------------------------------------------------------------------------

def _extreme_tangents(points: Sequence[Point],
                      given: Mapping[int, str] | None = None) -> list[str]:
    """Classify each point as an ``"x"`` or ``"y"`` extreme of the arc.

    An interior point is a y-extreme (horizontal tangent) when the chord of
    its neighbours is more horizontal than vertical, and an x-extreme
    otherwise; the endpoints alternate from their neighbour, which is what
    "single curved run, no inflection" means.

    ``given`` names the interior points whose kind the frame already states:
    a waypoint authored on ONE frame limit is the ink's extreme against that
    limit, so its tangent is parallel to it -- the rule ``s_curve`` has always
    applied.  A point level with the arc's end beside it is a y-extreme too:
    the arc leaves it along a level run.  So is a point above or below both
    its neighbours and beside neither (and an x-extreme the point beside both
    and level with neither): the run turns back there.  The chord decides
    only where none of these holds.
    """
    count = len(points)
    kinds: list[str] = ["" for _ in points]
    for index in range(1, count - 1):
        if given is not None and index in given:
            kinds[index] = given[index]
            continue
        # a point level with an END of the arc leaves that end along a level
        # run, so it is the arc's y-extreme whatever the chord says: the
        # chord reads the turn before it, and on a narrow glyph that turn is
        # steeper than it is wide (j's tail, its end level with its bottom)
        if any(abs(points[other][1] - points[index][1]) <= _LEVEL_TOL
               for other in (0, count - 1) if abs(other - index) == 1):
            kinds[index] = "y"
            continue
        # a point above (or below) BOTH its neighbours, and beside neither,
        # is where the run turns back in y: its y-extreme, whatever the chord
        # says.  The chord of a narrow glyph's neighbours is steeper than it
        # is wide (r's arm at a condensed width) and read the crown as a side.
        # Likewise a point left (or right) of both and level with neither.
        before, here, after = points[index - 1], points[index], points[index + 1]
        beyond = [(here[axis] > max(before[axis], after[axis]) + 1e-9
                   or here[axis] < min(before[axis], after[axis]) - 1e-9)
                  for axis in (0, 1)]
        if beyond[1] != beyond[0]:
            kinds[index] = "y" if beyond[1] else "x"
            continue
        chord = sub(points[index + 1], points[index - 1])
        kinds[index] = "y" if abs(chord[0]) >= abs(chord[1]) else "x"
    if count >= 3:
        kinds[0] = "x" if kinds[1] == "y" else "y"
        kinds[-1] = "x" if kinds[-2] == "y" else "y"
    return kinds


def _tangent_for(kind: str, travel: Point) -> Point:
    """Unit tangent of an extreme of the given kind, oriented along ``travel``.

    A y-extreme has a horizontal tangent and an x-extreme a vertical one.  When
    the relevant component of the travel direction vanishes the point is not
    really an extreme of that kind (two consecutive points at the same height,
    as at the flat top of a's hook), so the other axis is used and that span of
    the chain comes out straight.
    """
    if kind == "y":
        if abs(travel[0]) > _LEVEL_TOL:
            return (math.copysign(1.0, travel[0]), 0.0)
        return (0.0, math.copysign(1.0, travel[1]) if abs(travel[1]) > _LEVEL_TOL else 1.0)
    if abs(travel[1]) > _LEVEL_TOL:
        return (0.0, math.copysign(1.0, travel[1]))
    return (math.copysign(1.0, travel[0]) if abs(travel[0]) > _LEVEL_TOL else 1.0, 0.0)


def _virtual_extreme(points: Sequence[Point], end_index: int, neighbour_index: int,
                     kind: str, exponent: float,
                     reach: tuple[float, float, float, float] | None = None
                     ) -> Point | None:
    """The extreme the arc would reach if it ran past a non-extreme endpoint.

    The endpoint's neighbour is an extreme of the other kind, so the two of
    them span one superellipse quadrant whose centre is
    ``(neighbour[axis], virtual[other])``.  Requiring the authored endpoint to
    lie on that quadrant determines the virtual extreme's remaining coordinate,
    and the chain is truncated back to the endpoint afterwards.

    ``None`` when the endpoint *is* the arc's extreme in that direction (the
    ordinary case for a bowl closing onto a stem), or when the quadrant would
    be degenerate.

    ``reach`` -- ``(left, right, bottom, top)`` -- widens the limit past the
    arc's own points: the endpoint is the extreme only if nothing the arc's
    stroke reaches lies farther out (an arc continuing a ring's stroke
    reaches the ring's sides; ``resolve._ring_reach``).
    """
    end = points[end_index]
    neighbour = points[neighbour_index]
    axis = 0 if kind == "x" else 1
    other = 1 - axis
    direction = end[axis] - neighbour[axis]
    if abs(direction) < 1e-9:
        return None
    limit = (max(p[axis] for p in points) if direction > 0.0
             else min(p[axis] for p in points))
    if reach is not None:
        bound = reach[2 * axis + (1 if direction > 0.0 else 0)]
        limit = max(limit, bound) if direction > 0.0 else min(limit, bound)
    semi = abs(limit - neighbour[axis])
    if semi <= 1e-9:
        return None
    ratio = abs(end[axis] - neighbour[axis]) / semi
    if ratio >= 1.0 - 1e-9:
        return None
    offset = abs(end[other] - neighbour[other])
    if offset <= 1e-9:
        return None
    fraction = (1.0 - ratio ** exponent) ** (1.0 / exponent)
    if fraction >= 1.0 - 1e-12:
        return None
    other_semi = offset / (1.0 - fraction)
    if not math.isfinite(other_semi):
        return None
    sign = math.copysign(1.0, end[other] - neighbour[other])
    virtual = [0.0, 0.0]
    virtual[axis] = limit
    virtual[other] = neighbour[other] + sign * other_semi
    return (virtual[0], virtual[1])


def _level_extreme(points: Sequence[Point], end_index: int, neighbour_index: int,
                   kind: str, exponent: float, level: float) -> Point | None:
    """The extreme a cut end's quadrant runs on to, standing at ``level``.

    :func:`_virtual_extreme` holds the extreme's coordinate on the end's own
    axis (the arc's limit) and solves the other; this holds the OTHER one --
    the extreme stands level with a point the description already states
    (the bowl's far side) -- and solves how far out it lies.  The quadrant is
    centred on ``(neighbour[axis], level)``, its semi-axis on the other axis
    is the neighbour's distance from the level, and the end on it fixes the
    rest.  ``None`` where the end does not lie strictly between the
    neighbour and the level, which is no cut.
    """
    end = points[end_index]
    neighbour = points[neighbour_index]
    axis = 0 if kind == "x" else 1
    other = 1 - axis
    semi_other = abs(level - neighbour[other])
    if semi_other <= 1e-9:
        return None
    ratio = abs(end[other] - level) / semi_other
    if ratio <= 1e-9 or ratio >= 1.0 - 1e-9:
        return None
    fraction = (1.0 - ratio ** exponent) ** (1.0 / exponent)
    reach = abs(end[axis] - neighbour[axis])
    if fraction <= 1e-9 or reach <= 1e-9:
        return None
    virtual = [0.0, 0.0]
    virtual[other] = level
    virtual[axis] = neighbour[axis] + math.copysign(reach / fraction,
                                                    end[axis] - neighbour[axis])
    return (virtual[0], virtual[1])


def _onward_extreme(points: Sequence[Point], end_index: int, neighbour_index: int,
                    before_index: int, kind: str, exponent: float) -> Point | None:
    """The extreme an ``onward`` end's quadrant runs on to (§3.1).

    An end declared ``tangent: onward`` is CUT from a curve that carries on
    past it: the quadrant from the neighbouring extreme runs on to an extreme
    beyond the end, and the end's direction is that quadrant's where it is
    cut.  :func:`_virtual_extreme` already does this for an end short of its
    arc's limit; an onward end may BE the limit (t's tail ends at the
    glyph's right, cut square, while it is still rising), so the quadrant
    beyond is shaped instead like the one before it -- the stroke runs on
    in the shape it turned in: its two semi-axes in the same ratio as the
    previous quadrant's, and the end on it.

    ``None`` when there is no previous quadrant, or when the end lies level
    with the neighbouring extreme or beyond any quadrant of that shape.
    """
    end = points[end_index]
    neighbour = points[neighbour_index]
    before = points[before_index]
    along = 0 if kind == "x" else 1          # the axis the onward extreme limits
    across = 1 - along
    prior_along = abs(neighbour[along] - before[along])
    prior_across = abs(neighbour[across] - before[across])
    if prior_along <= 1e-9 or prior_across <= 1e-9:
        return None
    ratio = prior_along / prior_across
    reach = abs(end[along] - neighbour[along])
    rise = abs(end[across] - neighbour[across])
    if reach <= 1e-9 or rise <= 1e-9:
        return None

    def miss(semi: float) -> float:
        return ((reach / (ratio * semi)) ** exponent
                + (1.0 - rise / semi) ** exponent - 1.0)

    low = max(rise, reach / ratio)
    if miss(low) < 0.0:
        return None
    high = 2.0 * low
    while miss(high) >= 0.0:
        high *= 2.0
        if high > 1e7 * low:
            return None
    for _ in range(80):
        middle = 0.5 * (low + high)
        if miss(middle) >= 0.0:
            low = middle
        else:
            high = middle
    semi = 0.5 * (low + high)
    onward = [0.0, 0.0]
    onward[along] = neighbour[along] + math.copysign(ratio * semi,
                                                     end[along] - neighbour[along])
    onward[across] = neighbour[across] + math.copysign(semi,
                                                       end[across] - neighbour[across])
    return (onward[0], onward[1])


def onward_solved_point(points: Sequence[Point], *, at_start: bool, axis: int,
                        exponent: float,
                        limit_kinds: Mapping[int, str] | None = None
                        ) -> Point | None:
    """An onward end with one coordinate left to ``solve`` (§3.1).

    The end is cut from the quadrant beyond its neighbouring extreme, and
    that quadrant keeps the previous one WHOLE: the same two semi-axes, so
    the stroke runs on as the mirror of the turn it made into the extreme.
    The superellipse quadrant (``exponent``) is centred where the
    neighbour's along-tangent coordinate meets the previous extreme's
    across coordinate; ``axis`` (0 = h, 1 = v) is the coordinate solved, the
    other is the end's stated one.  Returns the end with its solved
    coordinate written, or ``None`` when the stated coordinate lies outside
    that quadrant (or on the side of the extreme the stroke came from).
    """
    if len(points) < 3:
        return None
    # the neighbour's kind is read with the end standing at the neighbour's
    # own coordinate on the solved axis, the place the constraint pass holds
    # it until now: the stated coordinate alone says nothing of the turn
    probe = list(points)
    index, near = (0, 1) if at_start else (-1, -2)
    held = list(probe[index]); held[axis] = probe[near][axis]
    probe[index] = (held[0], held[1])
    kinds = _extreme_tangents(probe, limit_kinds)
    if at_start:
        end, neighbour, before, kind = points[0], points[1], points[2], kinds[1]
    else:
        end, neighbour, before, kind = points[-1], points[-2], points[-3], kinds[-2]
    along = 0 if kind == "y" else 1      # the neighbour's tangent runs along this
    across = 1 - along
    semi_along = abs(neighbour[along] - before[along])
    semi_across = abs(neighbour[across] - before[across])
    if semi_along <= 1e-9 or semi_across <= 1e-9:
        return None
    onward = math.copysign(1.0, neighbour[along] - before[along])
    rising = math.copysign(1.0, neighbour[across] - before[across])
    solved = list(end)
    if axis == across:
        travel = (end[along] - neighbour[along]) * onward
        if travel < 0.0 or travel >= semi_along:
            return None
        share = (1.0 - (travel / semi_along) ** exponent) ** (1.0 / exponent)
        solved[across] = before[across] + rising * semi_across * share
    else:
        height = (end[across] - before[across]) * rising
        if height <= 0.0 or height > semi_across:
            return None
        share = (1.0 - (height / semi_across) ** exponent) ** (1.0 / exponent)
        solved[along] = neighbour[along] + onward * semi_along * share
    return (solved[0], solved[1])


def continuation_extreme(points: Sequence[Point], *, at_start: bool = False
                         ) -> Point | None:
    """The extreme an arc runs to *next*, past its last authored one (§3.3).

    An arc's authored points alternate x- and y-extremes (:func:`_extreme_
    tangents`), so continuing past the final one means running to the next
    extreme of the other kind -- and the arc's own points already say where
    that is: it is the limit they reach in the direction of travel, and the
    other coordinate is that limit point's own.  For e's bowl the last
    authored point is the bottom extreme and the continuation is the bowl's
    right extreme, i.e. the ring closing on itself, which is exactly the
    quadrant a designer draws the terminal onto.

    ``None`` when the last authored point already *is* the limit in the
    travel direction: there is no further quadrant, so no mouth can be cut on
    one (a resolver error at the caller, never a guess).
    """
    if len(points) < 3:
        return None
    kinds = _extreme_tangents(points)
    end_index = 0 if at_start else len(points) - 1
    neighbour_index = 1 if at_start else len(points) - 2
    axis = 0 if kinds[end_index] == "y" else 1
    travel = points[end_index][axis] - points[neighbour_index][axis]
    if abs(travel) < 1e-9:
        return None
    sign = 1.0 if travel > 0.0 else -1.0
    limit = max(points, key=lambda point: sign * point[axis])
    if sign * (limit[axis] - points[end_index][axis]) <= 1e-9:
        return None
    return limit


def _truncate(cubics: tuple[Cubic, ...], target: Point, at_start: bool
              ) -> tuple[Cubic, ...]:
    """Cut a chain back to ``target`` and pin the free end exactly on it."""
    index, t, _ = nearest_on_cubics(cubics, target)
    count = len(cubics)
    parameter = _path_parameter(count, index, t)
    if at_start:
        trimmed = list(sub_path(cubics, parameter, 1.0))
        head = trimmed[0]
        delta = sub(target, head[0])
        trimmed[0] = (target, (head[1][0] + delta[0], head[1][1] + delta[1]),
                      head[2], head[3])
    else:
        trimmed = list(sub_path(cubics, 0.0, parameter))
        tail = trimmed[-1]
        delta = sub(target, tail[3])
        trimmed[-1] = (tail[0], tail[1],
                       (tail[2][0] + delta[0], tail[2][1] + delta[1]), target)
    return tuple(trimmed)


def construct_arc(points: Sequence[Point], keys: Sequence[str], exponent: float,
                  *, via: str | None = None,
                  start_tangent: Point | None = None,
                  end_tangent: Point | None = None,
                  start_onward: bool = False,
                  end_onward: bool = False,
                  limit_kinds: Mapping[int, str] | None = None,
                  start_reach: tuple[float, float, float, float] | None = None,
                  end_reach: tuple[float, float, float, float] | None = None,
                  start_level: float | None = None,
                  end_level: float | None = None
                  ) -> Construction:
    """One G2 curved run, no inflection, superellipse curvature (§3.2).

    An endpoint that is not the arc's own extreme in its tangent direction is
    replaced by the **virtual extreme** the superellipse would reach, and the
    finished chain is truncated back to the authored endpoint; that is the
    construction the corpus was authored against and it is what gives e's
    lower terminal its rising, near-horizontal stroke instead of a vertical one.

    ``start_tangent`` / ``end_tangent`` **impose** a direction of travel at that
    end instead of deriving one.  The arc's own endpoints are otherwise always
    extremes — cardinal tangents — which is what makes a declared
    ``junction: tangent`` between an arc and a straight member unsatisfiable by
    construction: five's bowl leaves its shoulder horizontally while the drop
    arrives at −101°, and two's head arrives at its shoulder vertically while
    the diagonal leaves at −134°.  With a tangent imposed the end is no longer
    an extreme, so its virtual extreme is suppressed with it (a virtual extreme
    is the continuation *past* an endpoint that is not one, and there is
    nothing to continue past when the direction is given).

    ``start_onward`` / ``end_onward`` mark an end declared ``tangent:
    onward``: its quadrant runs on past it in the shape of the one before
    (:func:`_onward_extreme`) and the chain is truncated back to it, so the
    end arrives in the curve's own direction there and the run stays one
    curve with no inflection.

    ``limit_kinds`` maps an interior point's index to the extreme kind its
    frame limit states (:func:`_extreme_tangents`).

    ``start_reach`` / ``end_reach`` give an end the limits its stroke
    reaches beyond the arc's own points (:func:`_virtual_extreme`).

    ``start_level`` / ``end_level`` mark an end CUT from a quadrant whose
    extreme stands at that level on the other axis (:func:`_level_extreme`):
    a bowl crossing its stem's edge is cut from the ring the stem stands in
    for, whose side would turn at the height of the bowl's far side.
    """
    if len(points) < 2:
        raise ResolveError("an arc needs two endpoints")
    working = list(points)
    if len(working) >= 3:
        kinds = _extreme_tangents(working, limit_kinds)
        last = len(working) - 1
        # An end whose direction is IMPOSED is cut there, not turned: it is
        # no extreme of the arc, so the far end's limit is read without it
        # (a tail cut square past the bowl's side leaves the side the bowl's
        # own extreme).  Where the imposed end stands inside the other
        # points' extent this reads the same limit it always did.
        far = working[:-1] if end_tangent is not None else working
        near = working[1:] if start_tangent is not None else working
        prefix = (None if start_tangent is not None
                  else _level_extreme(working, 0, 1, kinds[0], exponent,
                                      start_level)
                  if start_level is not None
                  else _onward_extreme(working, 0, 1, 2, kinds[0], exponent)
                  if start_onward
                  else _virtual_extreme(far, 0, 1, kinds[0], exponent,
                                        start_reach))
        suffix = (None if end_tangent is not None
                  else _level_extreme(working, last, last - 1, kinds[-1],
                                      exponent, end_level)
                  if end_level is not None
                  else _onward_extreme(working, last, last - 1, last - 2,
                                       kinds[-1], exponent)
                  if end_onward
                  else _virtual_extreme(near, last - (len(working) - len(near)),
                                        last - 1 - (len(working) - len(near)),
                                        kinds[-1], exponent, end_reach))
    elif via is not None:
        kinds = _via_kinds(working, via)
        prefix = suffix = None
    else:
        raise ResolveError("an arc with no waypoints needs via")
    original_start, original_end = working[0], working[-1]
    if prefix is not None:
        working[0] = prefix
    if suffix is not None:
        working[-1] = suffix
    tangents = [_tangent_for(kinds[index], _travel(working, index))
                for index in range(len(working))]
    if start_tangent is not None:
        tangents[0] = start_tangent
    if end_tangent is not None:
        tangents[-1] = end_tangent
    cubics, _exact = build_chain(working, tangents, kappa(exponent))
    if prefix is not None:
        cubics = _truncate(cubics, original_start, at_start=True)
    if suffix is not None:
        cubics = _truncate(cubics, original_end, at_start=False)
    return Construction(cubics=cubics,
                        anchors=_anchors_for(cubics, points, keys))


def _travel(points: Sequence[Point], index: int) -> Point:
    """Local direction of travel at ``index``, one-sided at the chain ends."""
    ahead = (points[index + 1] if index + 1 < len(points)
             else (2 * points[index][0] - points[index - 1][0],
                   2 * points[index][1] - points[index - 1][1]))
    behind = (points[index - 1] if index > 0
              else (2 * points[index][0] - points[1][0],
                    2 * points[index][1] - points[1][1]))
    return sub(ahead, behind)


def _via_kinds(points: Sequence[Point], via: str) -> list[str]:
    """Tangent kinds for a two-point arc, bulging toward ``via``."""
    first, second = points[0], points[1]
    if via in ("up", "down"):
        higher = 0 if first[1] > second[1] else 1
        target = higher if via == "up" else 1 - higher
    else:
        righter = 0 if first[0] > second[0] else 1
        target = righter if via == "right" else 1 - righter
    kinds = ["x", "x"]
    kinds[target] = "y" if via in ("up", "down") else "x"
    kinds[1 - target] = "x" if via in ("up", "down") else "y"
    return kinds


def anchors_for(cubics: tuple[Cubic, ...], points: Sequence[Point],
                keys: Sequence[str]) -> dict[str, float]:
    """Where each authored point landed on a chain -- §3.3's open arc, cut to
    its stop parameter, rebuilds this table for the piece it kept."""
    return _anchors_for(cubics, points, keys)


def _anchors_for(cubics: tuple[Cubic, ...], points: Sequence[Point],
                 keys: Sequence[str]) -> dict[str, float]:
    anchors: dict[str, float] = {}
    count = len(cubics)
    for key, point in zip(keys, points):
        if key == keys[0]:
            anchors[key] = 0.0
            continue
        if key == keys[-1]:
            anchors[key] = 1.0
            continue
        index, t, _ = nearest_on_cubics(cubics, point)
        anchors[key] = _path_parameter(count, index, t)
    return anchors


# ---------------------------------------------------------------------------
# arch
# ---------------------------------------------------------------------------

def construct_arch(start: Point, entry: Point, apex_y: float, end: Point,
                   exponent: float, *,
                   exit_tangent: Point | None = None,
                   springing_exponent: float | None = None,
                   blend_y: float | None = None,
                   crown: float | None = None) -> Construction:
    """Springing quadrant, crown, far quadrant, and the straight run into
    ``to`` (§3.2).

    The crown sits at the horizontal midpoint of the springing stem and the
    descending one.  The arch is TWO quadrants that need not match: the
    **springing** quadrant rises from ``start`` with ``springing_exponent``
    (``exponent`` when ``None``), and the **far** quadrant comes down with
    ``exponent`` to the **blend point** — where the curve becomes the
    straight run — at height ``blend_y`` (the springing height when
    ``None``, which makes an arch with a zero entry angle symmetric about
    its crown).  All of it is computed, never stored.  The population's
    lowercase arch is the asymmetric case (ARCHITECTURE §5.3, decision 28):
    a large, rounder-than-elliptical springing quadrant centred low on the
    stem and a small elliptical far quadrant where the arch becomes the
    stem; its cap U is the symmetric one.

    ``exit_tangent`` imposes the direction of travel at the blend point, the way
    ``entry`` imposes it at the start.  With it ``None`` the blend keeps the
    cardinal exit this construction has always had — which is what makes an
    arch with a NON-zero entry angle asymmetric about its crown, the obliquity
    being applied at one springing only.  The caller decides, structurally:
    see :func:`phene_type.resolver.resolve._arch_exit_is_a_springing`.

    ``crown``, when given, is the column the crown stands at as a fraction
    of the way from ``start`` to ``end`` (``$shoulder.crown``, the
    population's `n_arch_crown_column_over_gap`), and it makes the arch
    ASYMMETRIC in construction as well as in shape: the springing quadrant
    keeps its stated superellipse -- its legs are its exponent's ``kappa``
    of its natural legs, untouched by the crown's join -- and the far
    quadrant meets it G2 at the crown by solving its own crown leg for the
    springing quadrant's crown curvature, its blend leg natural (the blend
    is G1 by contract).  A crown join the far quadrant cannot reach within
    the leg bounds :func:`~phene_type.resolver.geometry.solve_legs` uses
    falls back to the chain builder's shared solve and is named
    (``arch-crown-g1``).  Without ``crown`` the crown stands at the
    midpoint and both quadrants are solved together, as for the cap U,
    which is symmetric.
    """
    sweep = math.copysign(1.0, end[0] - start[0]) or 1.0
    rising = math.copysign(1.0, apex_y - start[1]) or 1.0
    fraction = 0.5 if crown is None else crown
    apex = (start[0] + fraction * (end[0] - start[0]), apex_y)
    blend = (end[0], start[1] if blend_y is None else blend_y)
    if (end[1] - blend[1]) * rising > 0.0:
        raise ResolveError(
            f"arch blend point {blend} falls beyond its 'to' endpoint {end}: "
            f"the straight run would have to reverse")
    if (apex_y - blend[1]) * rising <= 0.0:
        raise ResolveError(
            f"arch blend point {blend} is not below its crown {apex}: "
            f"the far quadrant would have to reverse")
    if (apex_y - blend[1]) * rising < ARCH_QUADRANT_FLOOR:
        raise ResolveError(
            f"arch blend point {blend} stands within {ARCH_QUADRANT_FLOOR:g} "
            f"units of its crown {apex}: the far quadrant is too short to "
            f"draw as a curve")
    points = [start, apex, blend]
    tangents = [normalize(entry), (sweep, 0.0),
                normalize(exit_tangent) if exit_tangent is not None
                else (0.0, -rising)]
    springing = exponent if springing_exponent is None else springing_exponent
    diagnostics: tuple[Diagnostic, ...] = ()
    held = None if crown is None else _crown_held(points, tangents, springing, exponent)
    if held is not None:
        cubics = held
    else:
        cubics, _exact = build_chain(points, tangents, kappa(exponent),
                                     factors=(kappa(springing), kappa(exponent)))
        if crown is not None:
            diagnostics = (Diagnostic(
                "warning", "arch-crown-g1", "",
                "the far quadrant cannot meet the springing quadrant's crown "
                "curvature within its leg bounds: the crown is solved jointly"),)
    # ``exact`` is False when the crown join is G1: with a springing quadrant
    # taller than it is wide (the population's lowercase arch) no leg pair
    # within the solver's bounds reaches the shared curvature, the join keeps
    # the kappa cubics' curvatures (a step under 2.2x on the shipped builds)
    # and the eye accepts it.  The failure worth a name is the CUSP -- a
    # crown whose radius is under half the stroke's weight -- and only the
    # caller knows the weight: :func:`resolve._construct_arch` reads it.
    delta = sub(end, blend)
    line = (blend, (blend[0] + delta[0] / 3.0, blend[1] + delta[1] / 3.0),
            (blend[0] + 2.0 * delta[0] / 3.0, blend[1] + 2.0 * delta[1] / 3.0), end)
    cubics = tuple(cubics) + (line,)
    return Construction(cubics=cubics, anchors={"from": 0.0, "to": 1.0,
                                                "blend": _path_parameter(
                                                    len(cubics), len(cubics) - 1, 0.0)},
                        diagnostics=diagnostics)


def _crown_held(points: Sequence[Point], tangents: Sequence[Point],
                springing: float, exponent: float) -> tuple[Cubic, Cubic] | None:
    """An asymmetric arch's two quadrants with its springing quadrant held
    on its stated superellipse and the crown G2 (:func:`construct_arch`),
    or ``None`` where the far quadrant cannot meet it.

    The far quadrant's crown curvature is ``(2/3)(u x delta - d1 (u x v)) /
    d0**2`` (:func:`~phene_type.resolver.geometry.end_curvatures`), so with
    its blend leg ``d1`` natural the crown leg ``d0`` that matches the
    springing quadrant's crown curvature is one square root; it stands
    inside the bounds :func:`~phene_type.resolver.geometry.solve_legs`
    searches (a quarter to two and a half natural legs) or the join is not
    taken."""
    start, apex, blend = points
    t0, t1, t2 = tangents
    near = _natural_legs(start, t0, apex, t1)
    legs = (kappa(springing) * near[0], kappa(springing) * near[1])
    target = end_curvatures(start, t0, legs[0], apex, t1, legs[1])[1]
    far = _natural_legs(apex, t1, blend, t2)
    natural = (kappa(exponent) * far[0], kappa(exponent) * far[1])
    delta = sub(blend, apex)
    numerator = (2.0 / 3.0) * ((t1[0] * delta[1] - t1[1] * delta[0])
                               - natural[1] * (t1[0] * t2[1] - t1[1] * t2[0]))
    if abs(target) < 1e-12 or numerator / target <= 0.0:
        return None
    lead = math.sqrt(numerator / target)
    if not 0.25 * natural[0] <= lead <= 2.5 * natural[0]:
        return None
    return (hermite(start, t0, legs[0], apex, t1, legs[1]),
            hermite(apex, t1, lead, blend, t2, natural[1]))


# ---------------------------------------------------------------------------
# s_curve
# ---------------------------------------------------------------------------

def _end_tangent(end: Point, neighbour: Point, neighbour_tangent: Point | None,
                  *, reverse: bool = False) -> Point:
    """Tangent at a chain end that keeps the first span single-signed.

    A chord tangent looks natural and is wrong: with the chord as one tangent
    the span's start curvature is forced to the *opposite* sign of its turn, so
    the curve leaves the endpoint bending the wrong way and swings back.  The
    circular-arc condition avoids that — the chord of a circular arc makes
    equal angles with the tangents at both ends — so the end tangent is the
    neighbour's tangent reflected in the chord.  With no neighbour tangent to
    reflect (both ends free) the chord itself is used.

    **The chord rule: tried and rejected, with the number.**  It was fitted
    here because the reflection over-rotates s and S's terminals —
    it leaves them at 52-58 degrees from horizontal where the references leave
    at about 30, which changes their resolved cut plane and their aperture
    throats — and the chord does fix that (s 0.8290 -> 0.8454, S's HD95 0.0556
    -> 0.0508).  But it also does exactly what this docstring says it does:
    ``s_curve-inflections`` then reports **3** inflections on both s and S where
    identity.yaml declares 1, i.e. one spurious reversal at each free end.  The
    warning is the evidence; the reflection stays, and the terminal exit angle
    is recorded instead in ``corpus/uppercase/S.yaml``.
    """
    chord = normalize(sub(neighbour, end)) if not reverse else \
        normalize(sub(end, neighbour))
    if neighbour_tangent is None or chord == (0.0, 0.0):
        return chord
    unit = normalize(neighbour_tangent)
    if (unit[0] * chord[0] + unit[1] * chord[1]) < 0.0:
        unit = (-unit[0], -unit[1])
    projection = 2.0 * (unit[0] * chord[0] + unit[1] * chord[1])
    reflected = (projection * chord[0] - unit[0], projection * chord[1] - unit[1])
    return normalize(reflected) or chord


def _circular_leg_ratio(u: Point, v: Point) -> float:
    """Leg over corner distance for a circular arc turning from ``u`` to ``v``.

    A circular arc through a turn ``theta`` has legs ``(4/3) tan(theta/4)``
    of its radius and corner distances ``tan(theta/2)`` of it; their ratio is
    the leg factor :func:`build_chain` multiplies the corner distances by.
    It tends to 2/3 as the turn vanishes and is 0.552 at a quarter turn.
    """
    turn = math.acos(max(-1.0, min(1.0, u[0] * v[0] + u[1] * v[1])))
    if turn < 1e-9:
        return 2.0 / 3.0
    return (4.0 / 3.0) * math.tan(turn / 4.0) / math.tan(turn / 2.0)


def construct_scurve(points: Sequence[Point], keys: Sequence[str],
                     tangents: Sequence[Point | None], tension: float,
                     circular_ends: tuple[bool, bool] = (False, False)
                     ) -> Construction:
    """Exactly one inflection; waypoint tangents pin the ink extremes (§3.2).

    ``tangents`` carries an authored or frame-limit-implied unit tangent per
    point and ``None`` where the neighbour chord should decide.  The chain
    builder puts the inflection exactly where the turn direction reverses.

    ``circular_ends`` -- ``(start, end)``, the edge's ``ends: circular``
    applied to whichever of its ends is free -- draws the span to that end as
    a circular arc for the turn it makes: its legs are the arc's,
    ``(4/3) tan(turn/4)`` of the radius, which is :func:`_circular_leg_ratio`
    of the corner distances, and never fuller than ``tension``.  The role's
    tension was fitted on a full-height S; on a span about one stroke width
    long it gathers the whole turn into the span's middle, where the inner
    rail folds (the tilde's ends, 2026-12-10).  Unstated, every span is drawn
    at ``tension`` exactly as before.
    """
    if len(points) < 2:
        raise ResolveError("an s_curve needs two endpoints")
    resolved: list[Point] = []
    for index, point in enumerate(points):
        given = tangents[index]
        if given is not None:
            chord = sub(points[min(index + 1, len(points) - 1)],
                        points[max(index - 1, 0)])
            oriented = given
            if chord != (0.0, 0.0) and (given[0] * chord[0] + given[1] * chord[1]) < 0:
                oriented = (-given[0], -given[1])
            resolved.append(normalize(oriented))
            continue
        if index == 0:
            resolved.append(_end_tangent(points[0], points[1], tangents[1]))
        elif index == len(points) - 1:
            resolved.append(_end_tangent(points[-1], points[-2], tangents[-2],
                                         reverse=True))
        else:
            resolved.append(normalize(sub(points[index + 1], points[index - 1])))
    factors = [tension] * (len(points) - 1)
    for piece, end, stated in ((0, 0, circular_ends[0]),
                               (len(points) - 2, len(points) - 1, circular_ends[1])):
        if stated:
            factors[piece] = min(tension, _circular_leg_ratio(
                resolved[piece], resolved[piece + 1]))
    cubics, _exact = build_chain(points, resolved, tension, factors=factors)
    inflections = count_inflections(cubics)
    diagnostics: list[Diagnostic] = []
    if inflections != 1:
        diagnostics.append(Diagnostic(
            "warning", "s_curve-inflections", "",
            f"an s_curve has exactly one inflection by definition "
            f"(DESCRIPTION-SPEC §3.2) but the authored waypoints give "
            f"{inflections}"))
        # The adjacent-chord cone is a *predictor* of a curvature reversal, and
        # this constructor can *count* reversals — so it is only reported when
        # the count agrees that something reversed.  The case that forces
        # it: the reference S and s carry a ~18 deg
        # tangent at their inflection (measured: the horizontal ink run at
        # v 0.50 over the local stroke thickness gives asin = 16.0-20.1 deg
        # on S and 18.2-19.2 on s), which lies well outside
        # the cone their own bowl-extreme waypoints span ([-36.2, -29.7] and
        # [-35.2, -28.8]) — and the constructed curve nevertheless has exactly
        # ONE inflection, so the prediction is simply false there.  Raising an
        # error on it would make the measured letterform undescribable
        # (S 0.723 -> 0.788, s 0.761 -> 0.806 once it is allowed).  When the
        # count *does* disagree the cone message is the useful explanation of
        # why, which is why it is emitted here rather than deleted.
        diagnostics.extend(_check_tangent_cones(points, tangents, resolved))
    return Construction(cubics=cubics, anchors=_anchors_for(cubics, points, keys),
                        diagnostics=tuple(diagnostics))


#: Slack around the adjacent-chord cone for authored interior tangents,
#: degrees (DESCRIPTION-SPEC §10, v0.2).
CONE_TOLERANCE_DEG = 2.0


def _check_tangent_cones(points: Sequence[Point], authored: Sequence[Point | None],
                         resolved: Sequence[Point]) -> list[Diagnostic]:
    """Authored interior tangents must lie in the adjacent-chord cone ±2°.

    A single-signed curvature span requires its chord direction to lie between
    its endpoint tangents; an authored tangent outside the cone spanned by the
    two adjacent chords therefore forces a curvature reversal on one side
    (slope −35 on s gives three inflections).  Checked here, not
    in the static validator, because the cone is a physical-space angle and
    only exists after frame conversion.
    """
    out: list[Diagnostic] = []
    for index in range(1, len(points) - 1):
        if authored[index] is None:
            continue
        tangent = resolved[index]
        before = normalize(sub(points[index], points[index - 1]))
        after = normalize(sub(points[index + 1], points[index]))
        angle_t = math.degrees(math.atan2(tangent[1], tangent[0]))
        angle_a = math.degrees(math.atan2(before[1], before[0]))
        angle_b = math.degrees(math.atan2(after[1], after[0]))
        spread = (angle_b - angle_a + 180.0) % 360.0 - 180.0
        offset = (angle_t - angle_a + 180.0) % 360.0 - 180.0
        low, high = sorted((0.0, spread))
        if not (low - CONE_TOLERANCE_DEG <= offset <= high + CONE_TOLERANCE_DEG):
            out.append(Diagnostic(
                "error", "tangent-outside-cone", "",
                f"authored tangent {angle_t:.1f}° at waypoint {index} lies "
                f"outside the adjacent-chord cone [{min(angle_a, angle_b):.1f}°, "
                f"{max(angle_a, angle_b):.1f}°] ±{CONE_TOLERANCE_DEG:g}° "
                f"(DESCRIPTION-SPEC §10: forces a curvature reversal)"))
    return out


# ---------------------------------------------------------------------------
# loop
# ---------------------------------------------------------------------------

def construct_ring(left: float, right: float, top: float, bottom: float,
                   exponent: float) -> Construction:
    """Closed G2 superellipse cycle kissing the four box extremes (§3.2).

    Walked **clockwise from the top extreme**, which is the order
    ``through`` entries on a loop are declared in.
    """
    mid_x = (left + right) / 2.0
    mid_y = (bottom + top) / 2.0
    points = [(mid_x, top), (right, mid_y), (mid_x, bottom), (left, mid_y)]
    tangents = [(1.0, 0.0), (0.0, -1.0), (-1.0, 0.0), (0.0, 1.0)]
    cubics, _exact = build_chain(points, tangents, kappa(exponent), closed=True)
    return Construction(cubics=cubics, anchors={})
