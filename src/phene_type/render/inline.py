"""The ``inline`` showcase renderer: a white line engraved down every stroke.

An inline display face.  The body is the standard filled letter -- exactly
what :mod:`~phene_type.render.grotesque` draws -- and a thin line of paper is
cut down the middle of every stroke wide enough to carry one, stopped short of
every free end so it stays enclosed in ink, and carried unbroken through every
junction, so each connected piece of skeleton gets one continuous white line.

The rule it draws by:

* **Where the middle is.**  The grotesque body displaces centrelines for
  overshoot and thins strokes at junctions, so the resolved centreline is not
  always the middle of the ink.  The line is placed between the body's own two
  rails instead: its edges are the rails interpolated at ``(1 ± k) / 2`` of the
  way across, ``k = inline_width``, so it is ``k`` × the local stroke weight
  wide and centred in the cross-section wherever the stroke has one.
* **Which strokes get one.**  A stroke is lined when, after its free ends
  are pulled back by ``end_gap`` × the weight there, at least ``min_span`` ×
  stem of it is left, and it stays at least ``min_weight`` × stem heavy along
  that span (read ``end_gap`` stems clear of a junction, where a stroke thins
  into its host's ink, as an arch does leaving its stem).  A dot is too short
  for a line by that rule and is drawn solid, as are a quote's short strokes.
* **Junctions.**  Every lined stroke meeting at a junction runs its line to a
  shared meeting point and a round disc there joins them.  The meeting point
  is the junction's node unless that sits too close to the outline (a joint
  drawn at the edge of the letter, as at the top of an ``M``-like stem and
  diagonal), in which case it walks into the ink along the members' mean
  direction until it has room.  A stroke end that reaches too near the
  outline is drawn back along its own middle until it has room too.

The topology changes on purpose: every separate line is one more enclosed
background region.  So the renderer declares ``topology="declared"`` and
states on every glyph how many it drew, **from structure, not from looking at
its own drawing**: the description's closed counters plus the number of
connected components of the lined strokes, joined through the junctions they
share and wherever two strokes' lines overlap without one (two stacked rings
that touch).  The build's raster count is then an independent check -- a line that
broke through a wall, failed to join at a junction or split in two fails it.

The ink never reaches past the grotesque body, so the frame check needs no
``ink_reach``.

Options, from ``genome.renderer_params["inline"]`` or the constructor
(the constructor wins; :mod:`phene_type.render.options`): ``inline_width`` (default 0.2, the line as a fraction
of the local weight; 0 draws no line and reproduces ``grotesque`` exactly),
``end_gap`` (default 1.0, in local weights), ``min_weight`` (default 0.35, in
stems) and ``min_span`` (default 0.36, in stems).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Mapping, Sequence

import numpy as np

from phene_type.evaluate.raster import flatten_contours
from phene_type.model.resolved import Junction, ResolvedGlyph
from phene_type.render import geom, grotesque
from phene_type.render import options as _opts
from phene_type.render.base import (
    Contour,
    CubicSegment,
    Point,
    Relaxations,
    RenderedGlyph,
    Renderer,
)
from phene_type.render.profiles import DEFAULT_BAND, from_contours

__all__ = ["OPTIONS", "InlineRenderer", "inline_components", "render"]

#: The line's width as a fraction of the local stroke weight.
INLINE_WIDTH = 0.2
#: How far the line stops short of a free end, in local stroke weights.
END_GAP = 1.0
#: A stroke thinner than this anywhere, in stems, carries no line.
MIN_WEIGHT = 0.35
#: Less than this left after the end gaps, in stems, and a stroke carries no
#: line: what a dot or a quote's short stroke leaves.  0.47 (2026-12-03, was
#: 0.5): a tail now runs horizontal at the round's weight, which lengthens the
#: end gap at the comma's tip and brought the shortest lined span in the
#: shipped builds and serif-slab, the comma's and the semicolon's tail on
#: the grotesque builds, from 0.516 to 0.489 stems.  0.36 (2026-12-06): the
#: comma's tail runs on from its head's foot with no hop at the baseline, and
#: is 0.381 stems of line on the grotesque builds; the threshold stays under
#: it by the same margin, so the comma and the semicolon keep their line.  The
#: humanist comma (0.297) stays unlined; the dollar sign's lowest bar piece on
#: demo-contrast (0.392) and on serif-slab (0.443) now carry the bar's
#: line through it.
MIN_SPAN = 0.36
#: Ink left on each side of the line, as a fraction of the local weight,
#: below which an end is drawn back.  The middle of a stroke has
#: ``(1 - k) / 2`` -- 0.4 at the default width.
WALL = 0.3
#: The junction disc's radius over the widest line meeting there: larger, so
#: every member's round end lies strictly inside it and no two arcs of one
#: circle reach the boolean (``hygiene.union``'s coincident-arc hazard).
DISC_GROWTH = 1.05
#: A connector from a line's end to its junction is this fraction of the
#: line's width, for the same reason.
CONNECTOR_SHRINK = 0.85
#: Fitting tolerance of the line's edges, font units.
TOLERANCE = 0.5
#: Samples along a stroke when its weight and room are read.
_SAMPLES = 48
#: Samples along a lined stroke when overlaps are looked for.
_CROSS_SAMPLES = 96


# ---------------------------------------------------------------------------
# the body's outline, for room
# ---------------------------------------------------------------------------

class _Outline:
    """The body's flattened outline: distance to it and inside-ness."""

    def __init__(self, contours: Sequence[Contour]) -> None:
        polygons = flatten_contours(contours, flatness=0.25)
        starts, ends = [], []
        for polygon in polygons:
            if len(polygon) < 2:
                continue
            starts.append(polygon)
            ends.append(np.roll(polygon, -1, axis=0))
        self.a = np.concatenate(starts) if starts else np.zeros((0, 2))
        self.b = np.concatenate(ends) if ends else np.zeros((0, 2))

    def room(self, point: Point) -> float:
        """Distance from ``point`` to the outline, negative outside the ink."""
        if not len(self.a):
            return -math.inf
        p = np.asarray(point, dtype=float)
        ab = self.b - self.a
        length2 = np.maximum((ab * ab).sum(axis=1), 1e-18)
        t = np.clip(((p - self.a) * ab).sum(axis=1) / length2, 0.0, 1.0)
        nearest = self.a + ab * t[:, None]
        distance = float(np.sqrt(((nearest - p) ** 2).sum(axis=1)).min())
        # even-odd crossing count: the body is a clean union
        ya, yb = self.a[:, 1], self.b[:, 1]
        straddles = (ya > p[1]) != (yb > p[1])
        with np.errstate(divide="ignore", invalid="ignore"):
            x_cross = self.a[:, 0] + (p[1] - ya) * ab[:, 0] / (yb - ya)
        inside = int(np.count_nonzero(straddles & (x_cross > p[0]))) % 2 == 1
        return distance if inside else -distance


# ---------------------------------------------------------------------------
# which strokes are lined, and how they join
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _Plan:
    """One lined stroke: its stroke and the nominal span of its line."""

    index: int                     # emission order
    stroke: "grotesque._Stroke"
    u0: float
    u1: float
    free_start: bool
    free_end: bool
    closed: bool


def _weight(stroke: "grotesque._Stroke", u: float) -> float:
    return stroke.half(u, "left") + stroke.half(u, "right")


def _at_length(stroke: "grotesque._Stroke", target: float) -> float:
    """The parameter at arc length ``target`` from the stroke's start."""
    lo, hi = 0.0, 1.0
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        if stroke.walked(mid) < target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _number(key: str, value: object) -> float:
    if key == "inline_width":
        return _opts.number("inline", key, value, minimum=0.0, below=1.0)
    return _opts.number("inline", key, value, minimum=0.0)


def _options(glyph: ResolvedGlyph, given: Mapping[str, float] | None
             ) -> dict[str, float]:
    """The options for ``glyph``: ``given`` (the constructor's) wins, then
    the genome's ``renderer_params``, then the defaults."""
    given = dict(given or {})
    _opts.check_keys("inline", given, OPTIONS)
    raw = _opts.read("inline", {key: given.get(key) for key in OPTIONS},
                     glyph.style.renderer_params)
    return {key: _number(key, raw.get(key, _DEFAULTS[key]))
            for key in OPTIONS}


def _plans(glyph: ResolvedGlyph, strokes: Mapping[str, "grotesque._Stroke"],
           options: Mapping[str, float]) -> list[_Plan]:
    """The lined strokes, in emission order (the skip rule)."""
    stem = float(glyph.style.stem_width)
    free = {(terminal.segment, terminal.which_end)
            for terminal in glyph.terminals}
    plans: list[_Plan] = []
    for segment in glyph.segments:
        stroke = strokes.get(segment.id)
        if stroke is None or stroke.length <= 0.0:
            continue
        free_start = (segment.id, "start") in free
        free_end = (segment.id, "end") in free
        gap = options["end_gap"]
        start = gap * _weight(stroke, 0.0) if free_start else 0.0
        stop = stroke.length - (gap * _weight(stroke, 1.0) if free_end else 0.0)
        if stop - start < options["min_span"] * stem:
            continue
        # The weight is read away from the junctions: a stroke thins where
        # it merges into its host (an arch leaving its stem), and there the
        # ink around its line is the host's.
        lo = start if free_start else min(gap * stem, 0.5 * stroke.length)
        hi = stop if free_end else max(stroke.length - gap * stem,
                                       0.5 * stroke.length)
        lo, hi = min(lo, hi), max(lo, hi)
        lightest = min(
            _weight(stroke, _at_length(stroke, lo + (hi - lo) * step / _SAMPLES))
            for step in range(_SAMPLES + 1))
        if lightest < options["min_weight"] * stem:
            continue
        plans.append(_Plan(
            index=segment.order, stroke=stroke,
            u0=_at_length(stroke, start) if free_start else 0.0,
            u1=_at_length(stroke, stop) if free_end else 1.0,
            free_start=free_start, free_end=free_end, closed=stroke.closed))
    return plans


def _junction_ends(glyph: ResolvedGlyph, plans: Sequence[_Plan]
                   ) -> list[tuple[Junction, list[tuple[_Plan, str]]]]:
    """Each junction with the lined stroke ends that meet at it."""
    by_end = {(plan.stroke.segment.id, end): plan
              for plan in plans for end in ("start", "end")}
    out = []
    for junction in glyph.junctions:
        ends = [(by_end[(member.segment, member.which_end)], member.which_end)
                for member in junction.members
                if (member.segment, member.which_end) in by_end]
        if ends:
            out.append((junction, ends))
    return out


def _crossings(plans: Sequence[_Plan], k: float) -> list[tuple[int, int]]:
    """Pairs of lined strokes whose lines overlap without a junction.

    Two strokes can share ink without the description joining them -- two
    rings stacked so they touch, a stroke laid across another.  Where their
    lines, ``k`` × the weight wide about each middle, come closer than their
    two half-widths, the lines run into each other and are one line: read
    from the strokes, not from the drawing.
    """
    samples = []
    for plan in plans:
        _, _, middle = _edges(plan.stroke, k)
        us = [plan.u0 + (plan.u1 - plan.u0) * step / _CROSS_SAMPLES
              for step in range(_CROSS_SAMPLES + 1)]
        samples.append((np.array([middle(u) for u in us]),
                        np.array([0.5 * k * _weight(plan.stroke, u)
                                  for u in us])))
    pairs = []
    for i in range(len(plans)):
        for j in range(i + 1, len(plans)):
            (a, ha), (b, hb) = samples[i], samples[j]
            gap = np.sqrt(((a[:, None, :] - b[None, :, :]) ** 2).sum(axis=2))
            if bool((gap < ha[:, None] + hb[None, :]).any()):
                pairs.append((plans[i].index, plans[j].index))
    return pairs


def _components(plans: Sequence[_Plan],
                joins: Sequence[tuple[Junction, list[tuple[_Plan, str]]]],
                k: float) -> int:
    """Connected components of the lined strokes, joined at junctions and
    wherever two lines overlap (:func:`_crossings`)."""
    parent = {plan.index: plan.index for plan in plans}

    def find(key: int) -> int:
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    groups = [[plan.index for plan, _ in ends] for _, ends in joins]
    groups += [list(pair) for pair in _crossings(plans, k)]
    for group in groups:
        first = find(group[0])
        for index in group[1:]:
            root = find(index)
            if root != first:
                parent[max(root, first)] = min(root, first)
                first = min(root, first)
    return len({find(key) for key in parent})


def inline_components(glyph: ResolvedGlyph, *,
                      options: Mapping[str, float] | None = None) -> int:
    """How many separate white lines the rule draws in ``glyph``.

    Read from the skeleton alone: the connected components of the strokes the
    skip rule lines, joined through the junctions they share.
    """
    opts = _options(glyph, options)
    if opts["inline_width"] <= 0.0:
        return 0
    strokes = grotesque._build_strokes(glyph)
    grotesque._regulate_counters(glyph, strokes)
    plans = _plans(glyph, strokes, opts)
    return _components(plans, _junction_ends(glyph, plans),
                       opts["inline_width"])


# ---------------------------------------------------------------------------
# drawing the line
# ---------------------------------------------------------------------------

def _edges(stroke: "grotesque._Stroke", k: float):
    """The line's left and right edges, and its middle, as functions of u."""
    def wrap(u: float) -> float:
        return u - 1.0 if u > 1.0 else u

    def middle(u: float) -> Point:
        a, b = stroke.rail_point(wrap(u), "left"), stroke.rail_point(wrap(u), "right")
        return (0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1]))

    def side(sign: float):
        def f(u: float) -> Point:
            a = stroke.rail_point(wrap(u), "left")
            b = stroke.rail_point(wrap(u), "right")
            m = (0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1]))
            s = sign * 0.5 * k
            return (m[0] + s * (a[0] - b[0]), m[1] + s * (a[1] - b[1]))
        return f

    return side(1.0), side(-1.0), middle


def _round_end(centre: Point, edge_from: Point, edge_to: Point
               ) -> list[CubicSegment]:
    """A semicircle from one edge point round to the other about ``centre``.

    The bulge is on the side a counter-clockwise walk from ``edge_from`` to
    ``edge_to`` turns through, which is outward at either end of a band
    walked left edge forward, right edge back.
    """
    radius = math.dist(centre, edge_from)
    if radius < 1e-6:
        return [geom.line_cubic(edge_from, edge_to)]
    e0 = geom.unit((edge_from[0] - centre[0], edge_from[1] - centre[1]))
    out = (e0[1], -e0[0])                    # e0 turned clockwise
    e1 = (-e0[0], -e0[1])
    return [geom.quarter_arc(centre, radius, e0, out),
            geom.quarter_arc(centre, radius, out, e1)]


def _band(stroke: "grotesque._Stroke", k: float, u0: float, u1: float
          ) -> Contour:
    """The line along ``[u0, u1]``, round at both ends."""
    left, right, middle = _edges(stroke, k)
    forward = geom.fit_function(left, u0, u1, tolerance=TOLERANCE)
    back = geom.reverse_path(geom.fit_function(right, u0, u1,
                                               tolerance=TOLERANCE))
    pieces: list[CubicSegment] = list(forward)
    pieces += _round_end(middle(u1), forward[-1][3], back[0][0])
    pieces += list(back)
    pieces += _round_end(middle(u0), back[-1][3], forward[0][0])
    return geom.orient_ccw(geom.close_contour(geom.stitch(pieces)))


def _disc(centre: Point, radius: float) -> Contour:
    return geom.orient_ccw(geom.ellipse_contour(centre, radius, radius))


def _capsule(a: Point, b: Point, radius: float) -> Contour:
    """A straight band from ``a`` to ``b``, round at both ends."""
    direction = geom.unit((b[0] - a[0], b[1] - a[1]))
    normal = geom.left_normal(direction)
    a_left, a_right = geom.shift(a, normal, radius), geom.shift(a, normal, -radius)
    b_left, b_right = geom.shift(b, normal, radius), geom.shift(b, normal, -radius)
    pieces = [geom.line_cubic(a_left, b_left)]
    pieces += _round_end(b, b_left, b_right)
    pieces.append(geom.line_cubic(b_right, a_right))
    pieces += _round_end(a, a_right, a_left)
    return geom.orient_ccw(geom.close_contour(tuple(pieces)))


def _drawn_back(stroke: "grotesque._Stroke", k: float, u_end: float,
                u_other: float, outline: _Outline) -> float:
    """Walk an end of the line back along the stroke until it has room."""
    _, _, middle = _edges(stroke, k)
    steps = 64
    for step in range(steps + 1):
        u = u_end + (u_other - u_end) * step / (2 * steps)
        weight = _weight(stroke, u)
        if outline.room(middle(u)) >= (0.5 * k + WALL) * weight:
            return u
    return u_end + 0.5 * (u_other - u_end)


def _meeting_point(junction: Junction, need: float,
                   reach: float, outline: _Outline) -> Point:
    """Where the lines at a junction meet: the node, or inward from it."""
    node = junction.position
    if outline.room(node) >= need:
        return node
    sx = sum(math.cos(math.radians(m.tangent_deg)) for m in junction.members)
    sy = sum(math.sin(math.radians(m.tangent_deg)) for m in junction.members)
    if math.hypot(sx, sy) < 1e-6:
        return node
    direction = geom.unit((sx, sy))
    best, best_room = node, outline.room(node)
    steps = 48
    for step in range(1, steps + 1):
        candidate = geom.shift(node, direction, reach * step / steps)
        room = outline.room(candidate)
        if room >= need:
            return candidate
        if room > best_room:
            best, best_room = candidate, room
    return best


def inline_contours(glyph: ResolvedGlyph, body: Sequence[Contour],
                    options: Mapping[str, float]) -> tuple[tuple[Contour, ...], int]:
    """The white line's pieces (to subtract) and how many lines they make."""
    k = options["inline_width"]
    if k <= 0.0:
        return (), 0
    strokes = grotesque._build_strokes(glyph)
    grotesque._regulate_counters(glyph, strokes)
    plans = _plans(glyph, strokes, options)
    joins = _junction_ends(glyph, plans)
    outline = _Outline(body)

    # each lined end at a junction is drawn back until it has room
    spans: dict[int, list[float]] = {plan.index: [plan.u0, plan.u1]
                                     for plan in plans}
    pieces: list[Contour] = []
    for plan in plans:
        if plan.closed:
            continue
        lo, hi = plan.u0, plan.u1
        spans[plan.index] = [
            _drawn_back(plan.stroke, k, lo, hi, outline),
            _drawn_back(plan.stroke, k, hi, lo, outline)]
    for plan in plans:
        if plan.closed:
            # two overlapping halves, so no seam meets itself
            pieces.append(_band(plan.stroke, k, 0.0, 0.55))
            pieces.append(_band(plan.stroke, k, 0.5, 1.05))
            continue
        lo, hi = spans[plan.index]
        if hi - lo > 1e-6:
            pieces.append(_band(plan.stroke, k, lo, hi))

    for junction, ends in joins:
        halves = []
        weights = []
        for plan, which in ends:
            u = spans[plan.index][0 if which == "start" else 1]
            weight = _weight(plan.stroke, u)
            weights.append(weight)
            halves.append((plan, u, 0.5 * k * weight))
        radius = DISC_GROWTH * max(h for _, _, h in halves)
        need = radius + WALL * max(weights)
        point = _meeting_point(junction, need, max(weights), outline)
        pieces.append(_disc(point, radius))
        for plan, u, half in halves:
            _, _, middle = _edges(plan.stroke, k)
            end = middle(u)
            if math.dist(end, point) > 1e-6:
                pieces.append(_capsule(end, point, CONNECTOR_SHRINK * half))
    return tuple(pieces), _components(plans, joins, k)


#: The options, constructor keywords and ``renderer_params`` keys alike.
OPTIONS = ("inline_width", "end_gap", "min_weight", "min_span")

_DEFAULTS: Mapping[str, float] = {
    "inline_width": INLINE_WIDTH,
    "end_gap": END_GAP,
    "min_weight": MIN_WEIGHT,
    "min_span": MIN_SPAN,
}


def render(glyph: ResolvedGlyph, *, options: Mapping[str, float] | None = None,
           tolerance: float = grotesque.DEFAULT_TOLERANCE,
           band: Sequence[float] = DEFAULT_BAND) -> RenderedGlyph:
    """Render one glyph: the grotesque body with its white line cut out."""
    from phene_type import hygiene

    opts = _options(glyph, options)
    drawn = grotesque.render(glyph, tolerance=tolerance, band=band)
    body = drawn.contours
    declared = sum(1 for counter in glyph.counters if counter.type == "closed")
    cut, lines = inline_contours(glyph, body, opts)
    if cut:
        # The pieces overlap (a ring's two halves share their rails where
        # they overlap; two rings' lines run into each other), and skia's
        # difference against overlapping clip contours is not reliable: on
        # two touching rings it once returned a ring's inner ink as paper.
        # So the line is unioned into one clean shape first -- the case
        # skia's union handles, under hygiene.union's own self-check -- and
        # that one shape is cut out of the body.
        line = hygiene.union(geom.canonical_order(cut))
        body = hygiene.normalize_directions(hygiene.difference(body, line))
    return RenderedGlyph(
        name=glyph.name,
        contours=tuple(body),
        advance=drawn.advance,
        profiles=from_contours(tuple(body), glyph.frame, band=band)
        if cut else drawn.profiles,
        closed_counters=declared + lines,
    )


class InlineRenderer(Renderer):
    """An inline display face: the grotesque letter with a white line in it."""

    name = "inline"
    tier = "showcase"
    relaxes = Relaxations(topology="declared")

    def __init__(self, *, inline_width: float | None = None,
                 end_gap: float | None = None,
                 min_weight: float | None = None,
                 min_span: float | None = None,
                 tolerance: float = grotesque.DEFAULT_TOLERANCE,
                 band: Sequence[float] = DEFAULT_BAND,
                 **unknown: object) -> None:
        _opts.check_keys("inline", unknown, OPTIONS)
        given = {"inline_width": inline_width, "end_gap": end_gap,
                 "min_weight": min_weight, "min_span": min_span}
        #: the options given here, which win over the genome's
        self.options = {key: _number(key, value)
                        for key, value in given.items() if value is not None}
        self.tolerance = float(tolerance)
        self.band = (float(band[0]), float(band[1]))

    def render(self, glyph: ResolvedGlyph) -> RenderedGlyph:
        return render(glyph, options=self.options, tolerance=self.tolerance,
                      band=self.band)
