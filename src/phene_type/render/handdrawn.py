"""A showcase renderer: the skeleton redrawn by a confident marker-pen hand.

Every glyph is drawn as if a person had traced its skeleton with a felt
marker: the letter leans and bounces a little, its strokes bow gently instead
of running dead straight, the pen's width breathes along each stroke, and
every end and every joint is round.  No two glyphs wobble alike -- the n's
stem and the h's stem bow differently although the resolver draws them on one
line -- and every build is byte-identical, because every irregularity is read
from :mod:`phene_type.render.noise`, seeded by the glyph's own centrelines.

The rule it draws by
--------------------
1. **Seed.**  Three independent seeds come from
   :func:`~phene_type.render.noise.geometry_seed` with salts derived from the
   ``seed`` option: one for the displacement field, one for the glyph's lean
   and bounce, one for the pen's width.  Nothing reads a name, a codepoint, a
   segment id or a parent edge.
2. **Skeleton.**  The resolved glyph is redrawn through
   :func:`~phene_type.render.deform.deform` with one smooth field: a small
   affine part (a rotation about the middle of the x-height, a slant about
   the baseline and a vertical bounce, each a lattice value from the lean
   seed) plus a low-frequency displacement read from
   :func:`~phene_type.render.noise.value_noise_2d` on two channels, whose
   feature size is :data:`FIELD_FEATURE` x-heights.  Amplitudes are fractions
   of the x-height, so every genome wobbles in proportion.  The displacement
   is scaled down by the glyph's **narrowest closed counter**: where a counter
   is narrower than :data:`COUNTER_ROOM` displacement amplitudes, the
   amplitude shrinks to fit, so a small eye cannot be pinched shut.
3. **Strokes.**  Consecutive segments that meet end to end with one tangent
   and one role are one stroke of the pen (the resolver splits a stroke where
   another attaches; that split is read from the geometry, not from the
   record that names the parent edge).  A stroke is broken where its own
   centreline turns a corner, so every piece is smooth.  Each piece is drawn
   with two rails fitted by :func:`~phene_type.render.geom.fit_function` at a
   half-width ``r(s)`` that breathes along the arc length ``s`` on
   :func:`~phene_type.render.noise.value_noise_2d` read along a slanted line
   (so it never lingers on a lattice value), on channels per
   ``Segment.order``, around the role's reference weight
   (:meth:`~phene_type.model.weight.WeightLaw.reference_weight` -- a crossbar
   is lighter than a stem, a dot is the dot device's width).  Where a rail
   would fold back on itself (curvature tighter than the half-width) the
   folded run is cut and bridged, as ``monoline`` does.  Both ends take a
   round cap of their own radius, so every terminal is round and every joint
   is the union of round ends.  A closed loop is drawn as two halves that
   overlap by one cubic, with a width that is periodic around the loop, so
   the halves' caps never sit on one another.
4. **Settling.**  An end that lands on a narrower stroke's centreline is
   eased down over two of its widths until its cap sits just inside that
   stroke, so a cap never pokes out of what it joins; a free ``tittle`` (the
   dot device) is pulled in by half its width at each free end, so the dab
   fills the dot's box instead of growing into a capsule.  Both belong to the
   hand: they take full effect from ``wobble`` :data:`SETTLE_FULL` and scale
   to nothing at rest, so ``wobble=0`` is exactly a plain round-capped stroke
   of the resolved skeleton.

What it declares
----------------
``tier = "showcase"``; ``topology`` stays ``"preserved"`` (every closed
counter the description declares is kept, and the counter rule in step 2 is
what keeps it); ``ink_reach = 0.05``.  Measured at resolve seed 7 over the
whole corpus and all five shipped genomes: at the default wobble the ink stays
inside the one stem every renderer is allowed; at ``wobble=1`` with hand
seeds 0 to 5 it reaches at most 0.025 em past it (the lean carries an
ascender or a bar sideways).  0.05 is the round value that covers that with
room for a hand seed nobody measured.

Options
-------
``wobble`` (0..1, default :data:`DEFAULT_WOBBLE`) scales every irregularity
at once; ``wobble=0`` draws the undeformed skeleton at the role widths with
round ends.  ``seed`` (a whole number in :data:`SEED_RANGE`, default 0)
picks a different hand.
Both are read from ``genome.renderer_params.handdrawn`` and may be given to
the constructor, which takes precedence (:mod:`phene_type.render.options`).
"""

from __future__ import annotations

import bisect
import math
from typing import Sequence

from phene_type.model.resolved import Cubic, ResolvedGlyph
from phene_type.model.weight import WeightLaw
from phene_type.render import geom
from phene_type.render import options as _options
from phene_type.render.base import (
    Contour,
    CubicSegment,
    Point,
    Relaxations,
    RenderedGlyph,
    Renderer,
)
from phene_type.render.deform import deform
from phene_type.render.noise import geometry_seed, value_noise, value_noise_2d
from phene_type.render.profiles import DEFAULT_BAND, from_contours
from phene_type.resolver.geometry import (
    cubic_curvature,
    cubic_point,
    cubic_tangent,
    split_cubic,
    sub_cubic as _sub_cubic,
)

__all__ = [
    "COUNTER_ROOM",
    "DEFAULT_WOBBLE",
    "FIELD_FEATURE",
    "HandDrawnRenderer",
    "OPTIONS",
]

#: Overall strength when neither the genome nor the constructor names one.
DEFAULT_WOBBLE = 0.7
#: Feature size of the displacement field, in x-heights.
FIELD_FEATURE = 0.8
#: Displacement amplitude at ``wobble=1``, in x-heights.
FIELD_AMPLITUDE = 0.045
#: Rotation of the whole glyph at ``wobble=1``, degrees (either way).
LEAN_DEG = 4.0
#: Slant about the baseline at ``wobble=1`` (horizontal per vertical unit).
SLANT = 0.05
#: Vertical bounce at ``wobble=1``, in x-heights.
BOUNCE = 0.04
#: Width swing at ``wobble=1``, as a fraction of the role width (either way).
WIDTH_SWING = 0.25
#: Feature size of the width noise along a stroke, in x-heights.
WIDTH_FEATURE = 0.6
#: The hand tidies its ends (see :func:`_settle`) in full from this wobble up,
#: and in proportion below it.
SETTLE_FULL = 0.25
#: A closed counter must be at least this many displacement amplitudes wide
#: for the field to run at full strength; a narrower one scales it down.
COUNTER_ROOM = 6.0

#: Two segments run on as one stroke when their tangents agree this well.
_RUN_ON_DEG = 12.0
#: A stroke is broken where its centreline turns more than this at a joint.
_CORNER_DEG = 12.0
#: Rail fitting tolerance, font units.
_TOLERANCE = 0.4
#: Arc-length samples per centreline cubic.
_ARC_SAMPLES = 24
#: Curvature samples per centreline cubic when looking for rail folds.
_FOLD_SAMPLES = 24
#: Pieces per centreline cubic in the deformation.
_SUBDIVIDE = 4

#: Second width octave's frequency, relative to the first.
_OCTAVE = 2.37
#: Slope of the line an open stroke's width is read along, in lattice cells.
_SLOPE = 0.618
#: Centreline samples per cubic when an end looks for what it lands on.
_CLAMP_SAMPLES = 16
#: An end is held a little inside the stroke it lands on, so the two caps'
#: arcs never coincide.
_CLAMP_MARGIN = 0.97
#: ... but never narrower than this share of its own half-width.
_CLAMP_FLOOR = 0.6
#: The easing runs over this many of the stroke's own widths.
_CLAMP_REACH = 2.0

_SALT_FIELD, _SALT_LEAN, _SALT_WIDTH = 1, 2, 3


# ---------------------------------------------------------------------------
# options
# ---------------------------------------------------------------------------

#: The options, constructor keywords and ``renderer_params`` keys alike.
OPTIONS = ("wobble", "seed")


def _wobble(value: object) -> float:
    return _options.number("handdrawn", "wobble", value,
                           minimum=0.0, maximum=1.0)


#: The hand seeds accepted: the signed 32-bit whole numbers.
SEED_RANGE = (-2 ** 31, 2 ** 31 - 1)


def _seed(value: object) -> int:
    _options.number("handdrawn", "seed", value, whole=True,
                    minimum=SEED_RANGE[0], maximum=SEED_RANGE[1])
    return int(value)  # type: ignore[call-overload]


# ---------------------------------------------------------------------------
# the field
# ---------------------------------------------------------------------------

def _counter_width(glyph: ResolvedGlyph) -> float | None:
    """Narrowest clear width of the glyph's closed counters, font units.

    Each closed counter's boundary walk is sampled; the clear width is read as
    twice the smallest distance from the walk's centroid to the boundary, less
    one stroke.  A rough measure, which is all a safety margin needs.
    """
    by_id = {segment.id: segment for segment in glyph.segments}
    narrowest: float | None = None
    for counter in glyph.counters:
        if counter.type != "closed":
            continue
        points: list[Point] = []
        for span in counter.boundary:
            segment = by_id.get(span.segment)
            if segment is None or not segment.centerline:
                continue
            for k in range(17):
                points.append(_path_point(segment.centerline,
                                          span.t0 + (span.t1 - span.t0) * k / 16))
        if len(points) < 3:
            continue
        cx = sum(p[0] for p in points) / len(points)
        cy = sum(p[1] for p in points) / len(points)
        reach = min(math.hypot(p[0] - cx, p[1] - cy) for p in points)
        clear = max(2.0 * reach - float(glyph.style.stem_width), 0.0)
        narrowest = clear if narrowest is None else min(narrowest, clear)
    return narrowest


def _path_point(cubics: Sequence[Cubic], u: float) -> Point:
    """Point at a whole-centreline parameter in [0, 1], piecewise uniform."""
    n = len(cubics)
    x = min(max(u, 0.0), 1.0) * n
    i = min(int(x), n - 1)
    return cubic_point(cubics[i], x - i)


def _lattice(seed: int, channel: int) -> float:
    """One value in [-1, 1] from the noise lattice, for a per-glyph constant."""
    return value_noise(seed, channel, 0.0)


def field(glyph: ResolvedGlyph, wobble: float, salt: int = 0):
    """The point mapping that redraws ``glyph`` by hand, or ``None`` at rest."""
    if wobble <= 0.0:
        return None
    frame = glyph.frame
    xh = float(frame.x_height)
    feature = FIELD_FEATURE * xh
    amplitude = wobble * FIELD_AMPLITUDE * xh
    clear = _counter_width(glyph)
    if clear is not None:
        amplitude = min(amplitude, clear / COUNTER_ROOM)
    base = 16 * salt
    seed_field = geometry_seed(glyph, base + _SALT_FIELD)
    seed_lean = geometry_seed(glyph, base + _SALT_LEAN)
    angle = math.radians(wobble * LEAN_DEG * _lattice(seed_lean, 0))
    slant = wobble * SLANT * _lattice(seed_lean, 1)
    bounce = wobble * BOUNCE * xh * _lattice(seed_lean, 2)
    cos, sin = math.cos(angle), math.sin(angle)
    cx = 0.5 * (frame.body_left + frame.body_right)
    cy = frame.baseline + 0.5 * xh
    baseline = frame.baseline

    def mapping(point: Point) -> Point:
        x, y = point
        dx, dy = x - cx, y - cy
        u, v = x / feature, y / feature
        return (cx + cos * dx - sin * dy + slant * (y - baseline)
                + amplitude * value_noise_2d(seed_field, 0, u, v),
                cy + sin * dx + cos * dy + bounce
                + amplitude * value_noise_2d(seed_field, 1, u, v))

    return mapping


# ---------------------------------------------------------------------------
# strokes
# ---------------------------------------------------------------------------

def _is_point(cubic: Cubic) -> bool:
    return all(math.dist(cubic[0], p) <= 1e-6 for p in cubic[1:])


def _direction(cubic: Cubic, t: float) -> Point:
    return geom.unit(cubic_tangent(cubic, t))


def _turn_deg(a: Point, b: Point) -> float:
    return math.degrees(math.atan2(abs(a[0] * b[1] - a[1] * b[0]),
                                   a[0] * b[0] + a[1] * b[1]))


class _Stroke:
    """One pen stroke: drawn cubics, a role width and a noise channel."""

    def __init__(self, cubics: list[Cubic], width: float, channel: int,
                 role: str) -> None:
        self.cubics = cubics
        self.width = width
        self.channel = channel
        self.role = role


def _strokes(glyph: ResolvedGlyph, law: WeightLaw) -> list[_Stroke]:
    """Run segments on into pen strokes, by geometry and role alone."""
    strokes: list[_Stroke] = []
    previous = None
    for segment in glyph.segments:
        drawn = [c for c in segment.centerline if not _is_point(c)]
        if not drawn:
            continue
        current = strokes[-1] if strokes else None
        if (current is not None and previous is not None
                and previous.role == segment.role
                and math.dist(current.cubics[-1][3], drawn[0][0]) <= 1e-6
                and _turn_deg(_direction(current.cubics[-1], 1.0),
                              _direction(drawn[0], 0.0)) <= _RUN_ON_DEG):
            current.cubics.extend(drawn)
        else:
            strokes.append(_Stroke(list(drawn),
                                   float(law.reference_weight(segment.role)),
                                   segment.order, segment.role))
        previous = segment
    return strokes


def _weight_law(glyph: ResolvedGlyph) -> WeightLaw:
    params = glyph.style.params

    def read(group: str, key: str, default: float) -> float:
        return float(params.get(group, {}).get(key, default))

    return WeightLaw(
        stem=float(glyph.style.stem_width),
        contrast=float(glyph.style.contrast),
        stress=float(glyph.style.stress),
        bowl_weight=read("bowl", "weight", 1.0),
        crossbar_weight=read("crossbar", "weight", 1.0),
        shoulder_taper=read("shoulder", "taper", 1.0),
        dot_width=read("dot", "width", 1.0),
        dot_stem=glyph.style.dot_stem,
    )


class _Pen:
    """A smooth run of cubics with its arc length and half-width function."""

    def __init__(self, cubics: Sequence[Cubic], radius, s0: float) -> None:
        self.cubics = tuple(cubics)
        self.radius = radius            # arc length -> half-width
        table = [s0]
        for cubic in self.cubics:
            previous = cubic[0]
            for k in range(1, _ARC_SAMPLES + 1):
                point = cubic_point(cubic, k / _ARC_SAMPLES)
                table.append(table[-1] + math.dist(previous, point))
                previous = point
        self.table = table

    def arc(self, u: float) -> float:
        x = u * _ARC_SAMPLES
        k = min(int(x), len(self.table) - 2)
        f = x - k
        return self.table[k] + (self.table[k + 1] - self.table[k]) * f

    def frame(self, u: float) -> tuple[Point, Point, float]:
        n = len(self.cubics)
        i = min(int(u), n - 1)
        t = u - i
        cubic = self.cubics[i]
        point = cubic_point(cubic, t)
        tangent = geom.unit(cubic_tangent(cubic, t))
        return point, tangent, self.radius(self.arc(u))

    def rail(self, side: float):
        def at(u: float) -> Point:
            point, tangent, r = self.frame(u)
            return (point[0] - side * r * tangent[1],
                    point[1] + side * r * tangent[0])
        return at


def _unfolded(pen: _Pen, i: int, side: float) -> list[tuple[float, float]]:
    """Runs of cubic ``i`` (global parameters) whose ``side`` rail does not fold."""
    cubic = pen.cubics[i]
    keep: list[tuple[float, float]] = []
    start: float | None = None
    for step in range(_FOLD_SAMPLES + 1):
        t = step / _FOLD_SAMPLES
        r = pen.radius(pen.arc(i + t))
        folded = side * r * cubic_curvature(cubic, t) > 1.0
        if not folded and start is None:
            start = t
        elif folded and start is not None:
            keep.append((start, t - 1.0 / _FOLD_SAMPLES))
            start = None
    if start is not None:
        keep.append((start, 1.0))
    return [(i + a, i + b) for a, b in keep if b - a > 0.5 / _FOLD_SAMPLES]


def _rail(pen: _Pen, side: float) -> list[CubicSegment]:
    f = pen.rail(side)
    pieces: list[CubicSegment] = []
    for i in range(len(pen.cubics)):
        for a, b in _unfolded(pen, i, side):
            pieces.extend(geom.fit_function(f, a, b, tolerance=_TOLERANCE,
                                            max_depth=8))
    first, last = f(0.0), f(float(len(pen.cubics)))
    if not pieces:
        return [geom.line_cubic(first, last)]
    if math.dist(first, pieces[0][0]) > 1e-9:
        pieces.insert(0, geom.line_cubic(first, pieces[0][0]))
    if math.dist(pieces[-1][3], last) > 1e-9:
        pieces.append(geom.line_cubic(pieces[-1][3], last))
    return list(geom.stitch(pieces))


def _round_cap(node: Point, outward: Point, radius: float
               ) -> list[CubicSegment]:
    normal = geom.left_normal(outward)
    back = (-normal[0], -normal[1])
    return [geom.quarter_arc(node, radius, normal, outward),
            geom.quarter_arc(node, radius, outward, back)]


def _draw(pen: _Pen) -> Contour:
    """One closed contour: the pen's two rails and a round cap at each end."""
    n = float(len(pen.cubics))
    left = _rail(pen, 1.0)
    right = geom.reverse_path(_rail(pen, -1.0))
    end_point, end_tangent, end_r = pen.frame(n)
    start_point, start_tangent, start_r = pen.frame(0.0)
    contour: list[CubicSegment] = list(left)
    contour += _round_cap(end_point, end_tangent, end_r)
    contour += list(right)
    contour += _round_cap(start_point,
                          (-start_tangent[0], -start_tangent[1]), start_r)
    return geom.orient_ccw(geom.close_contour(tuple(contour)))


def _corners(cubics: Sequence[Cubic]) -> list[list[Cubic]]:
    """Split a stroke where its centreline turns a corner."""
    runs: list[list[Cubic]] = [[cubics[0]]]
    for cubic in cubics[1:]:
        if _turn_deg(_direction(runs[-1][-1], 1.0),
                     _direction(cubic, 0.0)) > _CORNER_DEG:
            runs.append([cubic])
        else:
            runs[-1].append(cubic)
    return runs


def _length(cubics: Sequence[Cubic]) -> float:
    return _Pen(cubics, lambda s: 1.0, 0.0).table[-1]


def _breathing(half: float, swing: float, seed: int, channel: int,
               feature: float):
    """Half-width along an open stroke.

    2-D noise read along a line that crosses the lattice at a slant, so the
    width never lingers on a lattice value the way 1-D value noise does at
    every integer; a finer octave on the next channel keeps it lively.
    """
    def radius(s: float) -> float:
        x = s / feature
        wave = (0.75 * value_noise_2d(seed, 2 * channel, x, _SLOPE * x)
                + 0.25 * value_noise_2d(seed, 2 * channel + 1,
                                        _OCTAVE * x, -_SLOPE * _OCTAVE * x))
        return half * (1.0 + swing * wave)
    return radius


def _breathing_loop(half: float, swing: float, seed: int, channel: int,
                    feature: float, total: float):
    """Half-width around a closed loop: the same, read on a circle."""
    turn = 2.0 * math.pi / total
    ring = total / (2.0 * math.pi * feature)

    def radius(s: float) -> float:
        a = s * turn
        x, y = ring * math.cos(a), ring * math.sin(a)
        wave = (0.75 * value_noise_2d(seed, 2 * channel, x, y)
                + 0.25 * value_noise_2d(seed, 2 * channel + 1,
                                        x * _OCTAVE, y * _OCTAVE))
        return half * (1.0 + swing * wave)
    return radius


class _Piece:
    """A pen ready to draw, and the stroke it belongs to."""

    def __init__(self, pen: _Pen, stroke: int, loop: bool) -> None:
        self.pen = pen
        self.stroke = stroke
        self.loop = loop


def _pieces(stroke: _Stroke, index: int, swing: float, seed: int,
            feature: float) -> list[_Piece]:
    cubics = stroke.cubics
    half = 0.5 * stroke.width
    closed = (math.dist(cubics[0][0], cubics[-1][3]) <= 1e-6
              and _turn_deg(_direction(cubics[-1], 1.0),
                            _direction(cubics[0], 0.0)) <= _CORNER_DEG)
    if closed:
        while len(cubics) < 4:
            cubics = [part for c in cubics for part in split_cubic(c, 0.5)]
        total = _length(cubics)
        radius = _breathing_loop(half, swing, seed, stroke.channel, feature,
                                 total)
        middle = len(cubics) // 2
        # the halves overlap by one cubic, so their caps never coincide
        first = cubics[:middle + 1]
        second = cubics[middle:] + cubics[:1]
        return [_Piece(_Pen(first, radius, 0.0), index, True),
                _Piece(_Pen(second, radius, _length(cubics[:middle])),
                       index, True)]
    radius = _breathing(half, swing, seed, stroke.channel, feature)
    out: list[_Piece] = []
    s0 = 0.0
    for run in _corners(cubics):
        pen = _Pen(run, radius, s0)
        out.append(_Piece(pen, index, False))
        s0 = pen.table[-1]
    return out


def _samples(pen: _Pen) -> list[tuple[Point, float]]:
    out = []
    n = len(pen.cubics)
    steps = _CLAMP_SAMPLES * n
    for k in range(steps + 1):
        point, _, r = pen.frame(k * n / steps)
        out.append((point, r))
    return out


def _end_radius(point: Point, own: float, others) -> float | None:
    """The half-width an end must not exceed to stay inside what it meets.

    An end that lands on another stroke's centreline (within its own
    half-width) is held inside that stroke's ink there: its cap's disc must
    fit in the other's, so its radius is at most the other's half-width less
    the distance between them.  ``None`` when nothing narrower is met.
    """
    limit: float | None = None
    for samples in others:
        best = min(samples, key=lambda item: math.dist(item[0], point))
        d = math.dist(best[0], point)
        if d > own:
            continue
        room = best[1] - d
        if room < own:
            room *= _CLAMP_MARGIN
            limit = room if limit is None else min(limit, room)
    if limit is None:
        return None
    return max(limit, _CLAMP_FLOOR * own)


def _clamped(radius, s_start: float, s_end: float, start_cut: float,
             end_cut: float, reach: float):
    """``radius`` eased down by ``*_cut`` at the ends, over ``reach`` units."""
    def eased(s: float) -> float:
        r = radius(s)
        if start_cut > 0.0:
            r -= start_cut * _ease(1.0 - (s - s_start) / reach)
        if end_cut > 0.0:
            r -= end_cut * _ease(1.0 - (s_end - s) / reach)
        return r
    return eased


def _ease(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return x * x * (3.0 - 2.0 * x)


def _settle(pieces: list[_Piece], strength: float) -> None:
    """Ease every end that lands on a narrower stroke inside it.

    ``strength`` in [0, 1] is how much of the cut is taken: the tidying
    belongs to the hand, so it grows with the wobble and is nothing at rest.
    """
    if strength <= 0.0:
        return
    samples = [_samples(piece.pen) for piece in pieces]
    for index, piece in enumerate(pieces):
        if piece.loop:
            continue
        pen = piece.pen
        others = [samples[j] for j, other in enumerate(pieces)
                  if other.stroke != piece.stroke]
        n = float(len(pen.cubics))
        cuts = []
        for u in (0.0, n):
            point, _, r = pen.frame(u)
            limit = _end_radius(point, r, others)
            cuts.append(0.0 if limit is None else strength * (r - limit))
        if cuts[0] > 0.0 or cuts[1] > 0.0:
            reach = max(min(_CLAMP_REACH * 2.0 * pen.radius(pen.table[0]),
                            0.5 * (pen.table[-1] - pen.table[0])), 1e-6)
            pen.radius = _clamped(pen.radius, pen.table[0], pen.table[-1],
                                  cuts[0], cuts[1], reach)


def _dab(stroke: _Stroke, others: list[_Stroke], strength: float) -> None:
    """Shorten a free dot so its round ends stay inside the dot's own box.

    A ``tittle`` stroke is the dot device, drawn as a box the length of its
    centreline; a pen drawing it with round ends would add half a width at
    each.  A free end (no other stroke meets it) is pulled in by that half
    width (times ``strength``, the same share :func:`_settle` takes), leaving
    at least a point, so the dab fills the box.
    """
    if strength <= 0.0:
        return
    cubics = stroke.cubics
    start, end = cubics[0][0], cubics[-1][3]
    length = _length(cubics)
    half = 0.5 * stroke.width

    def free(point: Point) -> bool:
        return all(math.dist(p, point) > half
                   for other in others for c in other.cubics
                   for p in (c[0], c[3], cubic_point(c, 0.5)))

    pull = min(strength * half, 0.5 * length - 0.5)
    pull_start = pull if free(start) else 0.0
    pull_end = pull if free(end) else 0.0
    if pull_start <= 0.0 and pull_end <= 0.0:
        return
    pen = _Pen(cubics, lambda s: 1.0, 0.0)
    a = _param_at(pen, max(pull_start, 0.0))
    b = _param_at(pen, length - max(pull_end, 0.0))
    if b - a <= 1e-6:
        return
    stroke.cubics = _sub_path(cubics, a, b)


def _param_at(pen: _Pen, s: float) -> float:
    table = pen.table
    k = min(max(bisect.bisect_left(table, s) - 1, 0), len(table) - 2)
    span = table[k + 1] - table[k]
    f = 0.0 if span <= 0.0 else (s - table[k]) / span
    return (k + min(max(f, 0.0), 1.0)) / _ARC_SAMPLES


def _sub_path(cubics: Sequence[Cubic], a: float, b: float) -> list[Cubic]:
    out: list[Cubic] = []
    for i, cubic in enumerate(cubics):
        lo, hi = max(a - i, 0.0), min(b - i, 1.0)
        if hi - lo <= 1e-9:
            continue
        out.append(_sub_cubic(cubic, lo, hi))
    return out


# ---------------------------------------------------------------------------
# the renderer
# ---------------------------------------------------------------------------

class HandDrawnRenderer(Renderer):
    """The skeleton redrawn by a marker-pen hand (a showcase renderer)."""

    name = "handdrawn"
    tier = "showcase"
    #: measured: at most 0.025 em past the one-stem allowance (wobble 1,
    #: hand seeds 0-5, every shipped genome); 0 at the default wobble
    relaxes = Relaxations(ink_reach=0.05)

    def __init__(self, *, wobble: float | None = None, seed: int | None = None,
                 band: Sequence[float] = DEFAULT_BAND,
                 **unknown: object) -> None:
        _options.check_keys("handdrawn", unknown, OPTIONS)
        self.wobble = None if wobble is None else _wobble(wobble)
        self.seed = None if seed is None else _seed(seed)
        self.band = (float(band[0]), float(band[1]))

    def options(self, glyph: ResolvedGlyph) -> tuple[float, int]:
        """``(wobble, seed)`` for ``glyph``: constructor, then genome, then default."""
        raw = _options.read("handdrawn",
                            {"wobble": self.wobble, "seed": self.seed},
                            glyph.style.renderer_params)
        return (_wobble(raw.get("wobble", DEFAULT_WOBBLE)),
                _seed(raw.get("seed", 0)))

    def redraw(self, glyph: ResolvedGlyph) -> ResolvedGlyph:
        """The skeleton as the hand draws it (``glyph`` itself at rest)."""
        wobble, seed = self.options(glyph)
        mapping = field(glyph, wobble, seed)
        if mapping is None:
            return glyph
        return deform(glyph, mapping, subdivide=_SUBDIVIDE)

    def render(self, glyph: ResolvedGlyph) -> RenderedGlyph:
        wobble, seed = self.options(glyph)
        width_seed = geometry_seed(glyph, 16 * seed + _SALT_WIDTH)
        drawn = self.redraw(glyph)
        law = _weight_law(glyph)
        feature = WIDTH_FEATURE * float(glyph.frame.x_height)
        swing = wobble * WIDTH_SWING
        strokes = _strokes(drawn, law)
        strength = min(1.0, wobble / SETTLE_FULL)
        for index, stroke in enumerate(strokes):
            if stroke.role == "tittle":
                _dab(stroke, strokes[:index] + strokes[index + 1:], strength)
        pieces = [piece for index, stroke in enumerate(strokes)
                  for piece in _pieces(stroke, index, swing, width_seed,
                                       feature)]
        _settle(pieces, strength)
        contours = [_draw(piece.pen) for piece in pieces]
        frozen = geom.canonical_order(contours)
        return RenderedGlyph(
            name=glyph.name,
            contours=frozen,
            advance=float(glyph.frame.body_right - glyph.frame.body_left),
            profiles=from_contours(frozen, glyph.frame, band=self.band),
        )
