"""Strategy B: two-sided grotesque construction (ARCHITECTURE §7).

Where :mod:`phene_type.render.monoline` strokes a centerline at one width to
prove the descriptions are renderer-agnostic, this renderer is the one that has
to look like type.  It builds every segment as **two independent rails** —
a left and a right offset at their own local half-weight — and joins them at
terminals and junctions with explicit geometry.  ARCHITECTURE §7.3 lists what
"print quality" obliges a renderer to implement; each obligation has a section
below.

Nothing here is keyed to a letter.  Every decision reads a role, a junction
kind, a terminal style or a frame limit, so a letter that would need a special
case is a description-language defect, not a renderer branch (the
anti-escape-hatch rule of §7.3).

Construction, in order
----------------------
1. **Weight** (§7.1/§7.2).  ``model.weight.WeightLaw`` gives the nominal
   stroke weight from the role and the local tangent angle; the shoulder's
   ``taper`` replaces the contrast law on shoulder edges, as the table says.
2. **Junction taper** (§5.1).  At ``branch``, ``tee``, ``cross`` and
   junctions — the kinds §5.1 names — the *attaching* members thin
   as they approach the node by ``$junction.taper``, over
   ``$junction.taper_extent`` stem widths of arc length, except a straight
   member ending square on a straight through-stroke (the T's stem, the H's
   bar, the E's and F's arms; :func:`ends_square`), which the population
   holds at its plain width; a curved member (an arch) or an oblique one
   (the k's, K's and R's legs) keeps the relief.  The through-stroke
   is never thinned: a stem that narrows at mid-height is a worse fault than a
   dark joint.  At a ``cross`` both strokes pass through and both are relieved
   where they cross obliquely (the x, the X) or where either is curved
   through the node; where two straight strokes cross square (the 4, t, f,
   plus) neither is, as the population draws them
   (``tools/measure_junction_ink.py``).  Where the member arrives along its host, the relief is taken
   from the rail that faces the host's ink, in the share the host's
   centreline lies on that side of the member near the node
   (:func:`_relief_sides`): an arc leaving a loop along it thins on the
   loop's side only, so its outer rail stays the loop's own curve; a bowl
   crossing a stem keeps the symmetric relief.  A band bowl's end takes its
   ENTRY instead (:func:`_bowl_entries`): the population's thickness where
   it crosses its stem's edge, eased back over the population's reach, and a
   counter that leaves the stem along it (:func:`_counter_blend`).
3. **Overshoot** (§7.3, §4).  The resolver has already inset frame-touching
   centerlines by half a stroke, so nominal ink lands exactly on the metric
   line.  A *round* extreme must then exceed it by ``frame.overshoot``: this
   renderer displaces the centerline vertically by
   ``overshoot × |cos θ|`` over the run of the curve that owns the touching
   extreme (see :func:`_overshoot_runs`).  On a circular extreme that is
   exactly the classical construction — the circle becomes an ellipse whose
   vertical semi-axis is one overshoot longer — and it is zero wherever the
   tangent turns parallel to the metric line's normal, so straight descents,
   stems and flat cut tops are untouched.
4. **Rails**.  ``centre(u) ± half(u)·normal(u)`` fitted adaptively to cubics
   (``geom.fit_function``), one centerline cubic at a time — the path
   parameter's speed jumps at every knot — with a span shorter than
   :data:`_RAIL_MIN_SPAN` fitted together with its neighbour in arc length,
   and with fold pruning where the centerline curls tighter than the local
   half-width.
5. **Caps**.  Terminals per §5.2 (``cut`` with its resolved reference plane
   and angle, ``rounded``, ``pointed``); at a junction the rails are closed
   with a flat chord *through the node*, which lies on the through-stroke's
   centerline, so the two ink bodies overlap by half that stroke's width.  A
   member arriving on its host under :data:`_SHALLOW_SINE` has its rails
   carried onto the host's cross-section first (:func:`_seat_on_host`), so
   the chord's corners lie on the host's rails instead of past them.
6. **Junction joins**.  A junction sector wider than a straight line — the
   outside of a bend, where two rails simply stop at the node — is filled with
   a **miter**, degrading to a bevel past :data:`MITER_LIMIT_WEIGHTS`.
   **At a point (a ``vertex`` or an ``apex``) or a ``joint`` whose rails end on a
   horizontal metric line (one on it, neither past it), the miter is cut
   flat on that line, inside the limit or past it**
   (:func:`_rails_end_on_a_line`): the resolver insets such a node so its
   strokes' ink stands on the line, and a point drawn on past it is ink
   below the baseline or above the x-line that no description asks for.
7. **Union + fillets**.  The strokes and joins are unioned and every *concave*
   corner near a junction is replaced by a tangent arc — the fillet §5.3 says
   the renderer owns, since a branch join is G0 only — of the style's inside
   corner radius, which is 0 (no arc: the corner stays sharp) unless the
   genome states one (:data:`FILLET_STEMS`).  The union's operands are
   handed over in :func:`phene_type.render.geom.canonical_order`: **union input
   order is a function of geometry alone, so no rename and no reorder of a
   description can change the union's output**.  Before the fillets, every
   NICK the union left -- a convex and a concave corner closer than an
   eighth of a stem along the outline -- is filled from the convex corner,
   bridged no further than a quarter stem (:func:`_fill_nicks`).
8. **Counter regulation** (§7.3).  Closed counters are measured
   from their ``BoundarySpan`` walk and the counter-facing rail is displaced by
   at most ``counters["tolerance"]`` × the local weight toward
   ``counters["area"] × nominal``.  With ``area: 1.0`` this is a no-op by
   construction, which is the intent: the genome number, not the renderer,
   decides whether counters are opened.

Documented renderer policy constants (not registry parameters — they describe
*this* renderer's joinery, and ARCHITECTURE §5.1 fixes only the taper's
magnitude and extent as style data) can be overridden per build through
``genome.renderer_params.grotesque``: ``fillet`` (the inside corner radius,
in stem widths), ``fillet_max_depth`` (how deep the arc may cut, in stem
widths; the right-angle cut of the radius by default), ``fillet_reach`` (how far from a junction a corner still counts as its), and
``cusp_pinch``/``cusp_extent`` for the ``cusped`` spine policy.  The miter
limit and the fillet's bite cap are module constants, documented at their
definitions.
"""

from __future__ import annotations

import bisect
import math
import dataclasses
from dataclasses import dataclass
from typing import Callable, Mapping, Sequence

import numpy as np

from phene_type.model.resolved import (
    Counter,
    Cubic,
    Frame,
    Junction,
    JunctionMember,
    ResolvedGlyph,
    Segment,
    Terminal,
)
from phene_type.model.weight import WeightLaw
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
from phene_type.resolver.geometry import cubic_point, cubic_tangent, split_cubic

__all__ = [
    "ACTIVE_TERMINALS",
    "DEFAULT_TOLERANCE",
    "FILLETED_JUNCTIONS",
    "GrotesqueRenderer",
    "POINTED_TAPER_WEIGHTS",
    "SQUARE_CROSSING_DEG",
    "STRAIGHT_THROUGH_DEG",
    "SYMMETRIC_JUNCTIONS",
    "TAPERED_JUNCTIONS",
    "crosses_oblique",
    "crosses_square",
    "ends_square",
    "render",
    "tees_square",
]

#: Max deviation of a fitted rail from the exact one, font units.
DEFAULT_TOLERANCE = 0.25
#: ``pointed`` tapers to zero over this many local weights past the node (§5.2).
POINTED_TAPER_WEIGHTS = 1.5
#: Terminal styles a v0 renderer implements (§5.2 "active" rows).
ACTIVE_TERMINALS = ("sheared", "pointed", "rounded", "teardrop")
#: Junction kinds that get weight relief (ARCHITECTURE §5.1 renderer duties).
TAPERED_JUNCTIONS = ("branch", "tee", "cross")
#: Kinds with **no privileged through-stroke**: at a ``cross`` two strokes pass
#: through each other and neither is "the" stem, so §5.1's relief applies to
#: every limb, through-members included -- at an OBLIQUE crossing, or one with
#: a curved member; where two straight strokes cross square neither is relieved
#: (:data:`SQUARE_CROSSING_DEG`, :data:`STRAIGHT_THROUGH_DEG`).  Everywhere else the
#: through-stroke is exempt — a stem that narrows at mid-height is a worse
#: fault than a dark joint — which is why this is a kind test and not a
#: member test.
SYMMETRIC_JUNCTIONS = ("cross",)
#: A crossing whose two strokes meet within this many degrees of a right
#: angle is SQUARE, and neither stroke passing through it is relieved
#: (:func:`crosses_square`).  An oblique crossing keeps the relief.  Placed
#: in the gap the population's crossings leave (tools/measure_junction_ink.py,
#: 2026-12-04): the population's square crossings stand within 1.304 degrees
#: of square (`four_cross_angle_deg` 88.696 at its least, `plus_cross_angle_
#: deg` 89.753) and its oblique ones at least 5.246 off it (`x_cross_angle_
#: deg` 84.754 at its greatest, `X_cross_angle_deg` 83.594), and the
#: tolerance is the middle of that gap.  The same tolerance reads a tee
#: (:func:`ends_square`, 2026-12-05): the population's T, E, F and H tees
#: stand within 0.903 degrees of square (`H_tee_left_angle_deg` 89.097 at
#: its least), inside the square side of that gap.
SQUARE_CROSSING_DEG = 3.275
#: ... and only where both strokes are STRAIGHT through the node: a through
#: member whose centreline turns by this many degrees or more over the
#: relief's extent from the node keeps the relief.  The rows behind the
#: square tolerance are a straight stem against a straight bar; a curved
#: member's crossing angle depends on where along it the angle is read, so
#: those rows do not reach it.  0.3 degrees is the population 4's own spread
#: in that angle (`four_cross_angle_deg` sd 0.298): a member turning less
#: than that reads the same angle wherever along the extent it is read.
STRAIGHT_THROUGH_DEG = 0.3

#: Fillet radius at a concave junction corner, in stem widths: the inside
#: corner's radius.  The population draws its inside corners sharp
#: (tools/measure_crotch_radius.py, 2026-12-11): the class median is 0 in
#: every class at every site the probe reads, the square tees
#: (`H_bar_corner_radius_over_cap_stem`, `E_arm_...`, `F_arm_...`,
#: `T_crotch_...`, `t_bar_corner_radius_over_lc_stem`, `f_bar_...`) and the
#: branch crotches (`n_spring_...`, `h_spring_...`, `m_spring_...`,
#: `r_spring_...`, `R_leg_crotch_...`, `K_crotch_...`, `k_crotch_...`) alike,
#: 836 of 935 site readings under 2 per-mille of the em.  So every class
#: draws its inside corners at 0 unless its genome states a radius
#: (``renderer_params.<renderer>.fillet``, in stems; decision 2026-12-13).
#: ``tests/test_crotch_radius.py`` ties this value to the rows.
FILLET_STEMS = 0.0
#: How far from a junction's centerline position a concave corner still belongs
#: to it, in stem widths.  Comfortably past where a branch's outer rail leaves
#: the through-stroke, and far short of any unrelated feature.
FILLET_REACH_STEMS = 2.2
#: Corners turning less than this into the ink are left alone: below it the
#: "corner" is curve continuation, not a joint.
FILLET_MIN_TURN_DEG = 6.0
#: A fillet may consume at most this fraction of either adjacent outline piece.
FILLET_MAX_BITE = 0.45
#: Junction kinds that own a fillet.  ARCHITECTURE §5.3 names exactly one
#: situation: "at a ``branch`` the join is G0 only — **the renderer owns the
#: fillet**", i.e. where a stroke lands on another stroke's *flank* and leaves a
#: crevice.  A degree-2 turn (``joint``, ``tangent``) and a declared point
#: (``apex``, ``vertex``) are not that: the references draw those inside
#: corners crisp, and rounding them gives v w y "scoop" bottoms and z soft
#: inner corners.  A ``cross`` is excluded for the same reason — a reference x
#: has four sharp notches at the crossing, not a deep rounded waist.
FILLETED_JUNCTIONS = ("branch", "tee")
#: How deep a fillet may bite into the ink, per stem of its radius.  A
#: circular fillet of radius r at a corner turning t deep-cuts by
#: r*(sec(t/2) - 1), which is finite at 90° and runs away as the corner
#: sharpens: at 124° (x's crossing notch) it is 2.4x the right-angle value
#: and at 150° (a vertex) 6.5x.  The cap is exactly the right-angle value of
#: the radius drawn, so a radius stated in a genome is drawn as stated at a
#: right angle, and only the sharper corners are held back.  A genome may
#: state the cap itself as ``fillet_max_depth``, in stems.
FILLET_MAX_DEPTH_PER_RADIUS = math.sqrt(2.0) - 1.0
#: The NICK scale, in stem widths: two corners of opposite hand closer than
#: this along the union's outline are a step, and the crevice between them is
#: ink (:func:`_fill_nicks`).  It is the stretch
#: tools/measure_join_nick.py reads, over which the population draws no nick
#: (the `*_outline_nick_over_lc_stem` rows, every class mean under 0.0005 of
#: a stem).
NICK_STEMS = 0.125
#: How far past a nick's concave corner its bridge may land, in stem widths:
#: a stroke's own width, the furthest the ink of one stroke's end can stand
#: from the edge of the stroke it meets.
NICK_REACH_STEMS = 0.25
#: Samples per outline piece when walking a nick's far side.
_NICK_WALK_SAMPLES = 32
#: A far side bending back by less than this, in radians per sample, is
#: still straight: float noise on a line is not a concave turn.
_NICK_STRAIGHT_RAD = 1e-3
#: At most this many nicks are filled on one contour.
_NICK_ROUNDS = 12
#: A miter reaching further than this many local half-weights out of the node
#: degrades to a **bevel** — the classic miter limit, but calibrated against
#: the references rather than inherited from PostScript (whose default 10, and
#: SVG's 4, are both far too loose for type).  Measured: a reference v bottom
#: is wide *at the baseline* — a blunt chord about one stroke across,
#: not a needle — and the same is true of w's vertices and of the outer corner
#: of z, where the bar simply ends.  The un-clamped miters those joints would
#: need are 2.9, 3.4 and 2.2 half-weights; a right-angle corner's is
#: sqrt(2) = 1.41.  At 2.0 the letterform points bevel exactly as the
#: references draw them and ordinary square corners keep their point.
MITER_LIMIT_WEIGHTS = 2.0
#: The junction kinds whose miter :func:`_rails_end_on_a_line` cuts on the
#: line its node is inset from: a point -- two strokes meeting at one node
#: (DESCRIPTION-SPEC §3.1) -- and a ``joint``, a stroke turning.  Both are
#: placed on a line by their strokes' own ink, so their rails end on it and
#: only the miter's point can pass it: the one's flag leaves its stem at a
#: joint whose miter stood 25 to 44 units past the cap line at every style's
#: own settings (2026-12-08).  Read over the sixteen builds, the one is the
#: only glyph whose joint has its rails on a line and its point past it.
POINTS = ("vertex", "apex", "joint")
#: A rail end within this many font units of a metric line stands on it, and
#: a miter's point no further past it than this is on it: ARCHITECTURE §7.3's
#: own frame tolerance.
_RAIL_ON_LINE = 1.0
#: How far past a straight line a junction sector must open before it is joined.
_MITER_MIN_SECTOR_DEG = 1.0
#: Two anchor points closer than this are the same point: a junction patch does
#: not grow a vertex from float noise.  Well under the raster's own resolution.
_COINCIDENT = 1e-6
#: ``$spine.cusp: cusped`` pinches the spine at its inflection by this fraction
#: of the local weight, over this many stem widths of arc length.
CUSP_PINCH = 0.12
CUSP_EXTENT_STEMS = 0.6

#: Samples per segment used to find frame-touching extremes and arc lengths.
_SAMPLES = 256
#: A nominal ink edge this close to a metric line counts as touching it.
_TOUCH_TOLERANCE = 1.0
#: At a genuine round extreme the tangent is parallel to the metric line; this
#: rejects a run whose extreme is merely the end of a stroke crossing it.
_MIN_EXTREME_COSINE = 0.5
#: Curvature samples per rail when looking for offset folds.
_FOLD_SAMPLES = 96
#: **A rail turns no tighter towards its own white than a disc of this
#: many stems rolls** (:meth:`_Stroke.rounded_rail`, rule 2026-12-10).  The
#: double-storey a's bowl counter is the round counter whose stroke turns
#: tightest, and the population p05 of its least radius of curvature, read
#: over 0.15 stems of arc either side and clear of the stem's join, is 0.527
#: stems (``a_counter_least_radius_over_lc_stem``,
#: ``tools/measure_bowl_modulation.py``: population mean 0.718, serif class
#: 0.672, slab faces 0.595-0.811): nineteen faces in twenty turn their
#: counter wider, so the rule draws no turn tighter than the references and
#: leaves the counters they already turn wider alone.  Read by the same
#: instrument before the rule, the slab's a turned at 0.348 stems at its own
#: weight and 0.126 at weight 1.4, where its inner rail folded.
COUNTER_RADIUS_STEMS = 0.527
#: Samples per stroke when looking for where a rail turns tighter than the
#: counter's disc (:meth:`_Stroke.rounded_rail`).
_ROUNDING_SAMPLES = 480
#: A disc fits where no other edge comes nearer its centre than this share
#: of its radius, and its own rail beyond the stretch it rounds by more than
#: this many of ``u`` either side (the rail meets the disc there).
_DISC_FIT = 0.97
_DISC_SLACK_U = 0.01
#: Samples per stroke and side for the glyph's ink the disc reads: every
#: third of the disc's own samples, whose centreline frame it shares.
_INK_SAMPLES = 160
assert _ROUNDING_SAMPLES % _INK_SAMPLES == 0
#: A disc's arc that moves its rail by less than this many font units -- the
#: grid the outline is rounded to -- is not drawn.
_ROUNDING_GRID = 1.0
#: Flattening samples per rail piece when looking for where a folded rail's
#: two wings cross (:func:`_without_swallowtails`).
_CROSSING_SAMPLES = 16
#: A rail span shorter than this, in font units, is fitted together with its
#: neighbour rather than as a piece of its own.  The rail is fitted one
#: centreline cubic at a time (:func:`_rail`), and a ring split at a node a
#: few degrees from its extreme has a cubic a dozen units long: a rail piece
#: that short is inside the integer grid's own noise once the outline is
#: rounded (0.5 units over 15 makes a 2 degree kink on a near-vertical edge,
#: read as 5 on a 61-row scan of the nine), where the same 0.5 units over a
#: 100-unit piece is nothing.  Twenty units is under the shortest piece the
#: fitter otherwise makes on a shipped glyph and above every knot-split sliver.
_RAIL_MIN_SPAN = 20.0
#: A member arriving at its host under this sine of the angle between them
#: (30 degrees) is a shallow arrival: its own flat cap would stand across the
#: host at an angle, and its corners poke past the host's rails by
#: half-weight x sin(angle) -- 1.6 units at the nine's loop, a notch the
#: population's one-curve outer edge does not have.  Such a member's rails are
#: carried to the host's cross-section through the node instead
#: (:func:`_seat_on_host`).  A steeper arrival lands its cap inside the host.
_SHALLOW_SINE = 0.5
#: How far along the host, in stem widths, its centreline is read to decide
#: which of a member's rails faces the host's ink (:func:`_relief_sides`).
_SIDE_REACH = (0.5, 1.5)
#: Curvature samples around a closed centerline when testing it for solidity.
_LOOP_SAMPLES = 96
#: Centerline samples when sizing a cut terminal's trim to its own ink lobe.
_CUT_LOBE_SAMPLES = 96
#: How far a centerline may drift back toward its own cut plane, in font units,
#: before the lobe walk calls it a return leg rather than sampling noise.
_CUT_LOBE_SLACK = 1e-6
#: Blend width of a counter-regulation inset, as a fraction of its own span.
_INSET_BLEND = 0.15
#: Contours below this area (font units squared) are numerical slivers.
_MIN_AREA = 1.0
#: Ink is trimmed to the body box only when it escapes by more than this many
#: font units — §7.3 allows a 1-unit tolerance, and a boolean intersect that
#: fires on every glyph would re-cut clean outlines for nothing.
_BODY_SLACK = 0.5


# ---------------------------------------------------------------------------
# path sampling on the resolved centerline
# ---------------------------------------------------------------------------

def _without_degenerate(cubics: Sequence[Cubic],
                        tolerance: float = 1e-6) -> tuple[Cubic, ...]:
    """Drop zero-extent cubics (edge splitting leaves them at boundaries)."""
    kept = tuple(
        cubic for cubic in cubics
        if max(math.hypot(point[0] - cubic[0][0], point[1] - cubic[0][1])
               for point in cubic[1:]) > tolerance)
    return kept or tuple(cubics)


def _locate(cubics: Sequence[Cubic], u: float) -> tuple[int, float]:
    """Whole-path parameter ``u`` as ``(cubic index, local t)``.

    The path parameter is piecewise-uniform per cubic — the convention
    :class:`~phene_type.model.resolved.BoundarySpan` and
    :func:`phene_type.resolver.geometry.sub_path_param` already use.
    """
    count = len(cubics)
    scaled = min(max(u, 0.0), 1.0) * count
    index = min(int(scaled), count - 1)
    return index, scaled - index


def _point(cubics: Sequence[Cubic], u: float) -> Point:
    index, t = _locate(cubics, u)
    return cubic_point(cubics[index], t)


def _tangent(cubics: Sequence[Cubic], u: float) -> Point:
    index, t = _locate(cubics, u)
    return geom.unit(cubic_tangent(cubics[index], t))


# ---------------------------------------------------------------------------
# overshoot (ARCHITECTURE §4 "overshoot is outside the frame", §7.3)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _Run:
    """A displaced stretch of one centerline: ``[u0, u1]`` moved by ``amount``.

    ``amount`` is signed (font units) and is scaled pointwise by ``|cos θ|``,
    so it is full at the extreme and zero where the tangent turns vertical.
    """

    u0: float
    u1: float
    amount: float


def _frame_limits(frame: Frame) -> tuple[tuple[float, float], ...]:
    """``(y, outward sign)`` for every horizontal metric line of the frame.

    Both signs are offered for every line because a round extreme can touch a
    line from either side (a bowl's top at the x-line, a lower loop's top at
    the baseline); the touch test decides which actually happens.
    """
    lines = (frame.x_height, frame.cap_height, frame.ascender, frame.descender,
             frame.baseline)
    out: list[tuple[float, float]] = []
    for y in lines:
        for sign in (1.0, -1.0):
            if (y, sign) not in out:
                out.append((y, sign))
    return tuple(out)


def _overshoot_runs(cubics: Sequence[Cubic], half: Callable[[float], float],
                    frame: Frame, form: str, closed: bool) -> tuple[_Run, ...]:
    """Which stretches of this centerline own a frame-touching round extreme.

    A ``line`` never overshoots: ARCHITECTURE §4 is explicit that flat extremes
    land exactly on the frame and only round ones exceed it, and form is what
    tells the two apart without asking which letter this is.

    The centerline is cut into runs of constant ``sign(cos θ)`` — runs are
    therefore bounded by the points where the tangent stands perpendicular to
    the metric lines, i.e. exactly by the curve's own vertical extremes.  A run
    whose nominal ink edge reaches a metric line (within a unit) at a point
    where the tangent is nearly parallel to it has found a round extreme, and
    that whole run is displaced outward by ``overshoot × |cos θ|``.
    """
    if form == "line" or frame.overshoot <= 0.0:
        return ()
    samples = [i / _SAMPLES for i in range(_SAMPLES + 1)]
    tangents = [_tangent(cubics, u) for u in samples]
    points = [_point(cubics, u) for u in samples]
    cosines = [t[0] for t in tangents]
    radii = [half(u) for u in samples]
    # nominal topmost / bottommost ink of the stroke at each sample
    up = [p[1] + r * abs(c) for p, r, c in zip(points, radii, cosines)]
    down = [p[1] - r * abs(c) for p, r, c in zip(points, radii, cosines)]

    runs: list[tuple[int, int]] = []
    start: int | None = None
    sign = 0
    for index, cosine in enumerate(cosines):
        this = 0 if abs(cosine) <= 1e-9 else (1 if cosine > 0.0 else -1)
        if this != sign:
            if start is not None:
                runs.append((start, index - 1))
            start = index if this else None
            sign = this
    if start is not None:
        runs.append((start, len(samples) - 1))
    if closed and len(runs) >= 2 and runs[0][0] == 0 \
            and runs[-1][1] == len(samples) - 1 \
            and cosines[1] * cosines[-2] > 0.0:
        # a closed path's first and last runs are one run through the seam
        first, last = runs[0], runs[-1]
        runs = runs[1:-1] + [(last[0], first[1] + len(samples))]

    out: list[_Run] = []
    for lo, hi in runs:
        indices = [i % len(samples) for i in range(lo, hi + 1)]
        if len(indices) < 2:
            continue
        for limit, direction in _frame_limits(frame):
            edge = up if direction > 0.0 else down
            best = max(indices, key=lambda i: direction * edge[i])
            if abs(edge[best] - limit) > _TOUCH_TOLERANCE:
                continue
            if abs(cosines[best]) < _MIN_EXTREME_COSINE:
                continue
            amount = direction * frame.overshoot
            if hi >= len(samples):     # the seam-crossing run of a closed path
                out.append(_Run(samples[lo], 1.0, amount))
                out.append(_Run(0.0, samples[hi - len(samples)], amount))
            else:
                out.append(_Run(samples[lo], samples[hi], amount))
    return tuple(out)


def _displacement(runs: Sequence[_Run], cubics: Sequence[Cubic], u: float
                  ) -> float:
    """Vertical displacement of the centerline at ``u`` (font units)."""
    if not runs:
        return 0.0
    total = 0.0
    for run in runs:
        if run.u0 - 1e-9 <= u <= run.u1 + 1e-9:
            total += run.amount * abs(_tangent(cubics, u)[0])
    return total


# ---------------------------------------------------------------------------
# one segment, prepared for rendering
# ---------------------------------------------------------------------------

@dataclass
class _Stroke:
    """One resolved segment with its displaced centerline and two half-widths.

    The three width modifiers are kept as data rather than closures so the
    whole stroke stays inspectable (and printable) while a build is debugged:
    ``reliefs`` are the junction tapers, ``cusp`` the optional spine pinch and
    ``insets`` the counter regulation the renderer solves for last.
    """

    segment: Segment
    cubics: tuple[Cubic, ...]
    law: WeightLaw
    arc: tuple[float, ...]                    # cumulative arc length per sample
    length: float
    closed: bool
    reliefs: tuple[tuple[bool, float, float], ...] = ()   # from_start, amount, extent
    #: Per relief, the share of it each rail takes -- ``(left, right)`` in
    #: this stroke's own frame, summing to 1.  Set by :func:`_relief_sides`;
    #: an entry absent here is split evenly, which is the symmetric relief.
    relief_sides: tuple[tuple[float, float], ...] = ()
    #: ``"start"``/``"end"`` -> the host's unit tangent at the node, for a
    #: shallow arrival on a host (:func:`_seat_on_host`).
    host_seats: dict[str, Point] = dataclasses.field(default_factory=dict)
    cusp: tuple[tuple[float, float, float], ...] = ()     # at_length, pinch, extent
    runs: tuple[_Run, ...] = ()
    insets: tuple[tuple[str, float, float, float], ...] = ()  # side, lo, hi, delta
    #: The widest nominal weight this member's own BODY leaves room
    #: for, or ``None`` where no such limit applies.  Set for ``tittle`` edges
    #: alone, because ``$dot.width`` is the one width statement whose value can
    #: exceed the box the glyph is drawn in: the dot device is shared by marks
    #: whose bodies are four different width classes, and a `stem`-class body
    #: (i) or an `xxnarrow` one whose axis sits half a stem from its right edge
    #: (j) simply has no room for the wider mark.  Stated here rather than left
    #: to ``_clamp_to_body``, which would cut the overreach off one side and
    #: leave a lopsided dot: ARCHITECTURE §7.3's frame obligation belongs to
    #: the device, and the population agrees that the tittle is the narrower
    #: mark (``i_tittle_over_period_width_ratio`` 0.9245).
    width_cap: float | None = None
    #: The multiplier on the weight law that draws a stroke seated inside a
    #: dot (``Segment.seat``) at the width its seat states where it leaves;
    #: 1 for every other stroke.  Set by :func:`_build_strokes`.
    seat_scale: float = 1.0
    #: A shoulder's ramp frame, read left to right: ``(x at the left end, x
    #: at the right end, the stroke travels upward at the left end, upward at
    #: the right end, the left end is a free terminal, the right end is)``;
    #: ``None`` on every other role.  Set by
    #: :func:`_build_strokes` from the whole PARENT edge, so a split
    #: shoulder's pieces read one ramp.
    across: tuple[float, float, bool, bool, bool, bool] | None = None
    #: the ramp's end weights, in stems, where an end CONTINUES another stroke
    #: through a tangent join -- ``(left, right)``, ``None`` for an end that
    #: does not (:func:`_shoulder_ramps`)
    across_weights: tuple[float | None, float | None] = (None, None)
    #: ``"start"``/``"end"`` -> a teardrop's swell over the stroke's last
    #: stretch: ``(u at the neck, the OUTER rail's side, its half-weight, the
    #: inner rail's half-weight at the neck, and at the ball's centre, u at
    #: the ball's centre)``.  Set by :func:`render` for an end drawn as a
    #: ball (:func:`_set_swell`).
    swells: dict[str, tuple[float, str, float, float, float, float]] = \
        dataclasses.field(default_factory=dict)
    #: ``"start"``/``"end"`` -> a cut end's declared swell: ``(the inner
    #: rail's own length as a function of the centreline's (:class:`_RailLength`),
    #: that length where the ease starts, that length at the cut, the inner
    #: rail's side, the swell, and the stroke's width where the ease starts
    #: when that is its bowl's extreme, else ``None``)``.  Set by
    #: :func:`render` for a free end that declares ``finish.swell`` and draws
    #: no ball (:func:`_set_cut_swell`).
    cut_swells: dict[str, tuple["_RailLength", float, float, str, float,
                                float | None]] = \
        dataclasses.field(default_factory=dict)
    #: A spine's WAIST: ``(u0, u1, held)`` stretches of this stroke over which
    #: the weight law reads no shallower than ``held``, the ``|sin theta|`` of
    #: the steepest point the spine reaches on that side of its inflection.
    #: Set by :func:`_spine_waists` for ``spine`` edges alone.
    waist: tuple[tuple[float, float, float], ...] = ()
    #: ``"start"``/``"end"`` -> ``(step, extent)``: how much heavier the
    #: straight stroke this CURVED one continues through a degree-2
    #: ``tangent`` junction is at the joint, by the weight law, and the arc
    #: length over which this end eases onto it.  Set by
    #: :func:`_tangent_weights`.
    continues: dict[str, tuple[float, float]] = \
        dataclasses.field(default_factory=dict)
    #: ``"start"``/``"end"`` -> ``(arc length from the end to where the
    #: centreline crosses its stem's edge, the entry weight, the reach)``:
    #: a band bowl's entry into its stem (:func:`_bowl_entries`)
    entries: dict[str, tuple[float, float, float]] = \
        dataclasses.field(default_factory=dict)
    #: ``"start"``/``"end"`` -> ``(u where the centreline crosses the stem's
    #: edge, the stem's axis point and direction there, its half-weight,
    #: the stem's centreline points)``
    blends: dict[str, tuple[float, Point, Point, float, tuple[Point, ...]]] = \
        dataclasses.field(default_factory=dict)
    #: the rail that faces the bowl's counter
    inner: str = "left"
    #: the radius, in font units, of the disc a rail's white side holds
    #: everywhere (:data:`COUNTER_RADIUS_STEMS` x the stem); 0 draws every
    #: rail as its offset.  Set by :func:`_build_strokes`.
    white_radius: float = 0.0
    #: the depth, in font units, of the deepest notch the union's nick pass
    #: fills (:data:`NICK_STEMS` x the stem, :func:`_fill_nicks`): a fold's
    #: notch no deeper than this is left to it (:func:`_bridged_spike`).
    #: Set by :func:`_build_strokes`.
    nick: float = 0.0
    #: per side, the stretches where the rail turns tighter than
    #: ``white_radius`` and takes the disc's arc instead:
    #: ``(u_a, u_b, centre, angle at u_a, sweep, radius at u_a, at u_b)``;
    #: filled on first use
    roundings: dict[str, tuple[tuple[float, ...], ...]] = \
        dataclasses.field(default_factory=dict)
    #: the glyph's ink as the disc reads it, shared by the glyph's strokes and
    #: sampled only when a disc is first tested (:class:`_GlyphInk`);
    #: ``None`` reads no other ink
    ink: "_GlyphInk | None" = None
    #: set once :func:`_build_strokes` has finished the stroke: from then on
    #: its centreline, direction, nominal weight and scale are functions of
    #: ``u`` alone, and each value is read once (:attr:`memo`)
    sealed: bool = False
    memo: dict = dataclasses.field(default_factory=dict)
    #: the centreline's point and left normal at each of the
    #: :data:`_ROUNDING_SAMPLES` + 1 even steps of ``u``, which neither the
    #: disc's scan nor the ink's sampling changes; filled on first use once
    #: the stroke is built (:meth:`_frame`)
    frame_samples: tuple | None = None

    # -- widths --------------------------------------------------------------
    def walked(self, u: float) -> float:
        """Arc length from the start of the centerline to ``u``."""
        position = min(max(u, 0.0), 1.0) * _SAMPLES
        index = min(int(position), _SAMPLES - 1)
        fraction = position - index
        return self.arc[index] + (self.arc[index + 1] - self.arc[index]) * fraction

    def exact_walked(self, u: float) -> float:
        """Arc length from the start of the centreline to ``u``, integrated
        exactly per cubic (Gauss-Legendre on the speed), so it is smooth in
        ``u`` within a cubic and exact at every knot."""
        count = len(self.cubics)
        position = min(max(u, 0.0), 1.0) * count
        index = min(int(position), count - 1)
        total = 0.0
        for k in range(index):
            total += _cubic_length(self.cubics[k], 0.0, 1.0)
        return total + _cubic_length(self.cubics[index], 0.0, position - index)

    def nominal(self, u: float) -> float:
        """:meth:`_nominal`, read once per ``u`` once the stroke is built
        (:attr:`sealed`): it reads nothing a renderer sets afterwards."""
        if not self.sealed:
            return self._nominal(u)
        memo = self.memo.setdefault("nominal", {})
        key = u
        value = memo.get(key)
        if value is None:
            value = memo[key] = self._nominal(u)
        return value

    def _nominal(self, u: float) -> float:
        """Full nominal weight at ``u`` (ARCHITECTURE §7.1 with the §7.2 table).

        A spine reads the law at its own tangent everywhere but its WAIST,
        which keeps the weight of its steepest points (:func:`_spine_waists`):
        a main stroke, not a horizontal one.  A spine weight *profile* by arc
        position is still absent, and the old reason stands: an arc-position
        profile with no angle term flattens the vertical extremes the law gets
        right (it cost S 0.04 soft IoU on the three first references).  What
        the earlier note missed is that the law's waist error grows with
        contrast: ~10 % light at the references' 0.80-0.88, the stress reversed at
        the contrast axis's far setting.
        """
        tangent = _tangent(self.cubics, u)
        if self.segment.role == "shoulder" and self.across is not None:
            # the arch's weight is a ramp along its horizontal extent
            # (:meth:`WeightLaw.shoulder_along`), not a function of the angle
            x0, x1, left_rises, right_rises, left_free, right_free = self.across
            left_weight, right_weight = self.across_weights
            span = x1 - x0
            fraction = 0.5 if abs(span) < 1e-9 else (_point(self.cubics, u)[0] - x0) / span
            weight = self.law.shoulder_along(fraction, left_rises, right_rises,
                                             left_free=left_free, right_free=right_free,
                                             left_weight=left_weight,
                                             right_weight=right_weight)
        else:
            angle = math.degrees(math.atan2(tangent[1], tangent[0]))
            for u0, u1, held in self.waist:
                # the spine's waist keeps the weight of the steepest point
                # on its side of the inflection (:func:`_spine_waists`)
                if u0 <= u <= u1 and held > abs(math.sin(math.radians(angle))):
                    angle = math.degrees(math.asin(min(1.0, held)))
            weight = self.law.weight(self.segment.role, angle)
        weight *= self.seat_scale
        if self.width_cap is not None:
            return min(weight, self.width_cap)
        return weight

    def scale(self, u: float, side: str | None = None) -> float:
        """:meth:`_scale`, read once per ``u`` once the stroke is built
        (:attr:`sealed`): it reads nothing a renderer sets afterwards."""
        if not self.sealed:
            return self._scale(u, side)
        memo = self.memo.setdefault("scale", {})
        key = (u, side)
        value = memo.get(key)
        if value is None:
            value = memo[key] = self._scale(u, side)
        return value

    def _scale(self, u: float, side: str | None = None) -> float:
        """Every width modulation, as one multiplier on the nominal weight.

        ``side`` asks for one rail's multiplier: the junction reliefs are
        taken from the rail that faces the host's ink (``relief_sides``), so
        the two rails thin differently at a shallow branch.  Without it the
        reliefs are read symmetrically, which is what the overshoot pass and
        the nominal-weight readers want.

        Three of them, and they compose pointwise because all three are
        parameterised by **arc length** along this stroke: the junction
        reliefs and the spine cusp, which are genome quantities reaching the
        renderer through presentation-side policy, and the description's own
        ``taper:``.

        ``taper:`` multiplies rather than replaces, deliberately.
        ``$shoulder.taper`` *replaces* ``contrast`` because the measured arch
        apex is heavier than the contrast law predicts and the law is wrong
        there.  Nothing here says the law is wrong: the exclamation's bar is
        vertical, the law gives it full weight, and the population says the
        *bar* narrows.  Multiplying keeps the two statements separable, so a
        genome that raises ``contrast`` still gets a stroke whose two ends
        stand in the declared ratio.
        """
        factor = 1.0
        walked = self.walked(u)
        for index, (from_start, amount, extent) in enumerate(self.reliefs):
            distance = walked if from_start else self.length - walked
            share = 0.5
            if side is not None and index < len(self.relief_sides):
                share = self.relief_sides[index][0 if side == "left" else 1]
            # a rail's share of the relief, scaled so that the two rails
            # together remove what the symmetric relief removed
            factor *= 1.0 - min(1.0, amount * 2.0 * share) * _relief(distance, extent)
        for at_length, pinch, extent in self.cusp:
            factor *= 1.0 - pinch * _relief(abs(walked - at_length), extent)
        taper = self.segment.taper
        if taper is not None:
            factor *= taper.at(walked / self.length if self.length else 0.0)
        return factor

    def half(self, u: float, side: str, *, cut_swell: bool = True) -> float:
        """Half-weight of one rail at ``u`` — the two are solved independently.

        ``cut_swell=False`` reads the rail without a cut end's declared swell
        (:func:`_set_cut_swell`), which is what that swell is measured from."""
        for which, (u_neck, outer, outer_half, inner_neck, inner_end,
                    u_ball) in self.swells.items():
            inside = (u >= u_neck) if which == "end" else (u <= u_neck)
            if not inside:
                continue
            if side == outer:
                return outer_half
            span = (u_ball - u_neck) if which == "end" else (u_neck - u_ball)
            t = (u - u_neck) / span if which == "end" else (u_neck - u) / span
            t = min(1.0, max(0.0, t))
            ease = t * t * (3.0 - 2.0 * t)
            # blended FROM the rail's own half-weight, so the edge keeps its
            # slope through the neck (the ease leaves it at 0 there), TO
            # ``inner_end``, which :func:`_set_swell` bounds by the swell's
            # tightest radius of curvature so the rail never folds; the ball's
            # disc carries the rest
            own = min(0.5 * self.nominal(u) * self.scale(u, side), inner_end)
            return own + (inner_end - own) * ease
        value = 0.5 * self.nominal(u) * self.scale(u, side)
        for which, (step, extent) in self.continues.items():
            walked = self.walked(u)
            distance = self.length - walked if which == "end" else walked
            value += 0.5 * step * self.scale(u, side) * _relief(distance, extent)
        for which, (cross, weight, reach) in self.entries.items():
            walked = self.walked(u)
            distance = self.length - walked if which == "end" else walked
            ease = 1.0 if distance <= cross else _relief(distance - cross, reach)
            if 2.0 * value > weight:
                value -= (value - 0.5 * weight) * ease
        for inset_side, lo, hi, delta in self.insets:
            if inset_side != side or not (lo <= u <= hi):
                continue
            width = max(hi - lo, 1e-9)
            blend = min(1.0, (min(u - lo, hi - u) / width) / _INSET_BLEND)
            value -= delta * blend
        if cut_swell:
            for which, (rail, s0, s1, inner, swell, base) in self.cut_swells.items():
                if side != inner:
                    continue
                # eased along the INNER RAIL'S OWN arc length (:func:`_set_cut_swell`):
                # an ease in the parameter kinks the rail at every knot, and
                # one in the centreline's arc length kinks it wherever the
                # centreline's curvature steps (an arc running on into a line)
                span = s1 - s0
                t = 1.0 if abs(span) <= 1e-9 else (rail(self.exact_walked(u)) - s0) / span
                if t <= 0.0:
                    continue
                t = min(1.0, t)
                # the quintic smootherstep: its first and second derivatives
                # vanish at both ends, so the rail leaves its own line with
                # continuous curvature and runs into the cut the same way
                ease = t * t * t * (t * (6.0 * t - 15.0) + 10.0)
                # the outer rail keeps its own line; the inner one makes up
                # the rest of the swell
                outer = "right" if inner == "left" else "left"
                if base is not None:
                    # past its bowl's extreme the stroke runs from its width
                    # there to the swell, whatever the contrast law would
                    # make of the tail's turn (:func:`_set_cut_swell`)
                    value = (base + (swell - base) * ease
                             - self.half(u, outer, cut_swell=False))
                    continue
                target = swell - self.half(u, outer, cut_swell=False)
                value += (target - value) * ease
        return max(1.0, value)

    def radius_at(self, u: float) -> float:
        """The centreline's radius of curvature at ``u`` (infinite where it is
        straight), from the turn of its tangent over a short arc."""
        du = 0.004
        a, b = max(0.0, u - du), min(1.0, u + du)
        ta, tb = _tangent(self.cubics, a), _tangent(self.cubics, b)
        turn = abs(math.atan2(ta[0] * tb[1] - ta[1] * tb[0],
                              ta[0] * tb[0] + ta[1] * tb[1]))
        length = abs(self.walked(b) - self.walked(a))
        return math.inf if turn < 1e-9 else length / turn

    # -- the displaced centerline -------------------------------------------
    def centre(self, u: float) -> Point:
        """:meth:`_centre`, read once per ``u`` once the stroke is built
        (:attr:`sealed`): it reads nothing a renderer sets afterwards."""
        if not self.sealed:
            return self._centre(u)
        memo = self.memo.setdefault("centre", {})
        key = u
        value = memo.get(key)
        if value is None:
            value = memo[key] = self._centre(u)
        return value

    def _centre(self, u: float) -> Point:
        point = _point(self.cubics, u)
        return (point[0], point[1] + _displacement(self.runs, self.cubics, u))

    def direction(self, u: float) -> Point:
        """:meth:`_direction`, read once per ``u`` once the stroke is built
        (:attr:`sealed`): it reads nothing a renderer sets afterwards."""
        if not self.sealed:
            return self._direction(u)
        memo = self.memo.setdefault("direction", {})
        key = u
        value = memo.get(key)
        if value is None:
            value = memo[key] = self._direction(u)
        return value

    def _direction(self, u: float) -> Point:
        """Unit tangent of the *displaced* centerline."""
        h = 1e-5
        lo, hi = max(0.0, u - h), min(1.0, u + h)
        if hi - lo < 1e-12:
            return _tangent(self.cubics, u)
        a, b = self.centre(lo), self.centre(hi)
        return geom.unit((b[0] - a[0], b[1] - a[1]))

    def _frame(self) -> tuple[list[Point], list[Point]]:
        """The centreline's points and left normals at ``k / n`` for every
        ``k`` up to ``n`` = :data:`_ROUNDING_SAMPLES`: what :meth:`offset_point`
        reads at those ``u``, read once for both rails and the ink."""
        if self.frame_samples is None:
            n = _ROUNDING_SAMPLES
            us = [k / n for k in range(n + 1)]
            self.frame_samples = ([self.centre(u) for u in us],
                                  [geom.left_normal(self.direction(u)) for u in us])
        return self.frame_samples

    def offset_point(self, u: float, side: str) -> Point:
        """The rail's point at ``u`` as the plain offset of the centreline."""
        normal = geom.left_normal(self.direction(u))
        distance = self.half(u, side)
        if side == "right":
            distance = -distance
        return geom.shift(self.centre(u), normal, distance)

    def rail_point(self, u: float, side: str) -> Point:
        """The rail's point at ``u``: the offset, or the disc's arc where the
        offset turns tighter than the white side holds
        (:meth:`rounded_rail`)."""
        for u_a, u_b, centre, angle, sweep, r_a, r_b in self.rounded_rail(side):
            if u_a < u < u_b:
                share = (u - u_a) / (u_b - u_a)
                theta = angle + sweep * share
                # the radius each end reads, so the arc meets the offset
                # exactly where it leaves it
                radius = r_a + (r_b - r_a) * share
                return (centre[0] + radius * math.cos(theta),
                        centre[1] + radius * math.sin(theta))
        return self.offset_point(u, side)

    def rounded(self, u: float, side: str) -> bool:
        """Whether ``u`` lies on a stretch the disc's arc replaces."""
        return any(u_a <= u <= u_b for u_a, u_b, *_ in self.rounded_rail(side))

    def _disc_is_white(self, centre: Point, radius: float, side: str,
                       u_a: float, u_b: float) -> bool:
        """Whether the disc about ``centre`` lies in the glyph's white: no
        edge of any stroke inside it but this rail's own between ``u_a`` and
        ``u_b``, and its centre in no stroke's ink.  A disc that does not fit
        -- a counter narrower than it, or a rail running inside another
        stroke's ink, as a bowl's does into its stem -- rounds nothing."""
        if self.ink is None:
            return True
        edges, owners, centres, halves = self.ink.read()
        d = np.hypot(edges[:, 0] - centre[0], edges[:, 1] - centre[1])
        mine = (owners[:, 0] == id(self)) & (owners[:, 1] == (0 if side == "left" else 1)) \
            & (owners[:, 2] >= u_a - _DISC_SLACK_U) & (owners[:, 2] <= u_b + _DISC_SLACK_U)
        if np.any((d < _DISC_FIT * radius) & ~mine):
            return False
        inside = np.hypot(centres[:, 0] - centre[0], centres[:, 1] - centre[1]) < halves
        return not bool(np.any(inside))

    def rounded_rail(self, side: str) -> tuple[tuple, ...]:
        """Where this rail turns towards its own white tighter than a disc
        of ``white_radius`` rolls, and the disc's arc that stands there.

        **A counter is never sharper than the disc it holds** (rule,
        2026-12-10; :data:`COUNTER_RADIUS_STEMS`).  The disc rolls along the
        rail's white side, its centre on the rail offset again by its radius
        along the rail's own normal; where the rail turns tighter than the
        disc, that centre's path crosses itself, and the disc rests there
        against the rail at the two points either side.  The rail between
        them is the disc's arc, tangent to the rail at both ends.  The
        offset that folds (the centreline curling tighter than the
        half-width) is the deepest case of the same thing and takes the
        same arc, so a fold leaves no corner.  Two stretches closer than the
        disc's radius are one stretch, where the disc they would share lies
        in the glyph's white; where it does not, each takes its own (rule,
        2026-12-11).  A tilted weight law (``weights.stress``) puts a kink
        in a rail where its centreline's curvature steps (the slab a's
        bowl, at its left knot, within the disc's radius of the counter's
        tight turn): merged, the two had no disc between them and the turn
        lost the disc it held untilted, 0.526 -> 0.362 stems at 3 degrees.
        A stretch reaching within the
        disc's radius of either end of the stroke is left as it is: an end
        is a cap's or a junction's, not a counter's.  A ``spine`` is never
        rounded: its turns are its own measured fullness (``s_spine_exponent``
        through ``$spine.tension``).  Nor is a stretch whose disc
        does not lie in the glyph's white (:meth:`_disc_is_white`): a
        counter narrower than the disc, or a rail running inside another
        stroke's ink, holds no disc, and an arc there would carve the
        counter or open a sliver at the join.
        """
        if side in self.roundings:
            return self.roundings[side]
        self.roundings[side] = ()
        radius = self.white_radius
        if radius <= 0.0 or self.length < 2.0 * radius or self.closed:
            return ()
        n = _ROUNDING_SAMPLES
        us = [k / n for k in range(n + 1)]
        # :meth:`offset_point` at every ``us``, its centreline frame read once
        frame_centres, frame_normals = self._frame()
        points = [geom.shift(c, m, -self.half(u, side) if side == "right"
                             else self.half(u, side))
                  for u, c, m in zip(us, frame_centres, frame_normals)]
        centres: list[Point] = []
        for k in range(n + 1):
            a, b = points[max(0, k - 1)], points[min(n, k + 1)]
            d = (b[0] - a[0], b[1] - a[1])
            length = math.hypot(*d)
            if length < 1e-9:
                d = self.direction(us[k])
                length = 1.0
            # the white side: left of travel for the left rail
            normal = (-d[1] / length, d[0] / length)
            if side == "right":
                normal = (-normal[0], -normal[1])
            centres.append((points[k][0] + radius * normal[0],
                            points[k][1] + radius * normal[1]))
        # where the rail turns towards its white tighter than the disc
        tight: list[int] = []
        for k in range(1, n):
            a, b, c = points[k - 1], points[k], points[k + 1]
            cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
            if side == "right":
                cross = -cross
            ab, bc, ca = math.dist(a, b), math.dist(b, c), math.dist(a, c)
            folded = ((b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1])) < 0.0
            if folded or (cross > 0.0 and 2.0 * cross * radius > ab * bc * ca):
                tight.append(k)
        if not tight:
            return ()
        # stretches closer than the disc's radius are one: the disc that
        # rests in one reaches over the rail between.  Each region keeps the
        # runs of tight samples it was made of, for where that shared disc
        # does not lie in the white (below)
        regions: list[list[list[int]]] = []
        for k in tight:
            if regions and k - regions[-1][-1][1] <= 2:
                regions[-1][-1][1] = k
            elif regions and (self.walked(us[k]) - self.walked(us[regions[-1][-1][1]])
                              < radius):
                regions[-1].append([k, k])
            else:
                regions.append([[k, k]])
        array = np.asarray(centres, dtype=float)

        def crossing(k0: int, k1: int) -> tuple[float, float, Point] | None:
            # the disc's centre path crosses itself around the region:
            # walking back from the region, the first segment that crosses
            # the path beyond it, at the nearest such crossing
            first = k1 + 1
            for i in range(k0 - 1, -1, -1):
                if first > n - 1:
                    return None
                p0 = array[i]
                d0 = array[i + 1] - p0
                q0 = array[first:n]
                d1 = array[first + 1:n + 1] - q0
                delta = q0 - p0
                den = d0[0] * d1[:, 1] - d0[1] * d1[:, 0]
                usable = np.abs(den) >= 1e-12
                safe = np.where(usable, den, 1.0)
                s_i = (delta[:, 0] * d1[:, 1] - delta[:, 1] * d1[:, 0]) / safe
                t_j = (delta[:, 0] * d0[1] - delta[:, 1] * d0[0]) / safe
                hits = np.nonzero(usable & (s_i >= 0.0) & (s_i <= 1.0)
                                  & (t_j >= 0.0) & (t_j <= 1.0))[0]
                if len(hits):
                    hit = int(hits[0])
                    j = first + hit
                    centre = (float(p0[0] + s_i[hit] * d0[0]),
                              float(p0[1] + s_i[hit] * d0[1]))
                    return (i + float(s_i[hit])) / n, (j + float(t_j[hit])) / n, centre
            return None

        def rests(k0: int, k1: int) -> tuple[float, float, Point] | None:
            # the disc resting across tight samples k0..k1, or None where it
            # runs into an end of the stroke or does not lie in the white
            found = crossing(k0, k1)
            if found is None:
                return None
            u_a, u_b, centre = found
            if self.walked(u_a) < radius or self.length - self.walked(u_b) < radius:
                return None                     # runs into an end
            if not self._disc_is_white(centre, radius, side, u_a, u_b):
                return None                     # the disc does not fit there
            return found

        found: list[tuple[float, float, Point]] = []
        for runs in regions:
            shared = rests(runs[0][0], runs[-1][1])
            if shared is not None:
                found.append(shared)
            elif len(runs) > 1:
                # no disc the runs would share lies in the white, so each
                # run takes its own; a later one that would overlap an
                # earlier one's arc is left as the offset draws it
                for k0, k1 in runs:
                    own = rests(k0, k1)
                    if own is not None and (not found or own[0] >= found[-1][1]):
                        found.append(own)
        out: list[tuple] = []
        for u_a, u_b, centre in found:
            pa, pb = self.offset_point(u_a, side), self.offset_point(u_b, side)
            angle_a = math.atan2(pa[1] - centre[1], pa[0] - centre[0])
            angle_b = math.atan2(pb[1] - centre[1], pb[0] - centre[0])
            sweep = (angle_b - angle_a + math.pi) % (2.0 * math.pi) - math.pi
            r_a, r_b = math.dist(pa, centre), math.dist(pb, centre)
            # a stretch the arc moves by less than the integer grid the
            # outline is rounded to is left as the offset draws it
            moved = 0.0
            for k in range(1, 16):
                share = k / 16.0
                u = u_a + (u_b - u_a) * share
                theta = angle_a + sweep * share
                radius_k = r_a + (r_b - r_a) * share
                arc = (centre[0] + radius_k * math.cos(theta),
                       centre[1] + radius_k * math.sin(theta))
                moved = max(moved, math.dist(arc, self.offset_point(u, side)))
            if moved < _ROUNDING_GRID:
                continue
            out.append((u_a, u_b, centre, angle_a, sweep, r_a, r_b))
        self.roundings[side] = tuple(out)
        return self.roundings[side]

    def curvature(self, u: float) -> float:
        """Signed curvature of the displaced centerline (positive turns left)."""
        h = 1e-3
        lo, hi = max(0.0, u - h), min(1.0, u + h)
        if hi - lo < 1e-9:
            return 0.0
        a, b, c = self.centre(lo), self.centre(0.5 * (lo + hi)), self.centre(hi)
        span = hi - lo
        d1 = ((c[0] - a[0]) / span, (c[1] - a[1]) / span)
        step = 0.5 * span
        d2 = ((c[0] - 2.0 * b[0] + a[0]) / (step * step),
              (c[1] - 2.0 * b[1] + a[1]) / (step * step))
        speed = math.hypot(d1[0], d1[1])
        if speed < 1e-9:
            return 0.0
        return (d1[0] * d2[1] - d1[1] * d2[0]) / (speed ** 3)


def _rail(stroke: _Stroke, side: str, u0: float, u1: float, tolerance: float
          ) -> tuple[CubicSegment, ...]:
    """One rail over ``[u0, u1]`` (:func:`_rail_with_folds`)."""
    return _rail_with_folds(stroke, side, u0, u1, tolerance)[0]


def _rail_with_folds(stroke: _Stroke, side: str, u0: float, u1: float,
                     tolerance: float
                     ) -> tuple[tuple[CubicSegment, ...], list[Point]]:
    """Fit one rail over ``[u0, u1]``, one centerline cubic at a time, and
    say where it folded: the ends of each stretch :func:`_rail_span`
    dropped, which :func:`_without_swallowtails` reads on the closed
    contour.

    The path parameter is piecewise-uniform per cubic (:func:`_locate`), so its
    speed jumps at every knot by the ratio of the neighbouring cubics' lengths
    -- twelvefold on a ring split at a node eight degrees from its extreme,
    where one cubic is 0.27 stems long and its neighbours 3.3.  A fit that
    straddles such a knot chases the jump instead of the curve: the fitter
    halves down to its depth cap, and the rail comes out as a scatter of tiny
    pieces with a bump between them (10 degrees on six's outer edge, read as a
    "dimple" at its join).  Fitting each cubic's span on its own puts every
    fit on a smooth parameterisation; the pieces meet exactly at the knots
    because the rail is a function of ``u``.

    A span shorter than :data:`_RAIL_MIN_SPAN` is not fitted alone: it is
    joined to its neighbour and the two are fitted under one parameter that
    is uniform in arc length (:func:`_arc_length_parameter`), so there is no
    speed jump inside the joined span and no piece of its own for the short
    cubic.
    """
    count = len(stroke.cubics)
    knots = [k / count for k in range(1, count)]
    # a stretch the counter's disc rounds is fitted on its own: the arc
    # meets the offset tangent, but its speed in ``u`` is not the offset's
    stretches = [(u_a, u_b) for u_a, u_b, *_ in stroke.rounded_rail(side)]
    rounds = sorted({u for stretch in stretches for u in stretch})
    knots = sorted({k for k in knots
                    if not any(a < k < b for a, b in stretches)} | set(rounds))
    bounds = [u0] + [k for k in knots if u0 + 1e-9 < k < u1 - 1e-9] + [u1]
    spans: list[list[float]] = []      # [a, b, length]
    for a, b in zip(bounds, bounds[1:]):
        length = stroke.walked(b) - stroke.walked(a)
        if spans and a not in rounds and (
                length < _RAIL_MIN_SPAN or spans[-1][2] < _RAIL_MIN_SPAN):
            spans[-1][1] = b
            spans[-1][2] += length
        else:
            spans.append([a, b, length])
    pieces: list[CubicSegment] = []
    folds: list[Point] = []
    for a, b, _length in spans:
        span, span_folds = _rail_span(stroke, side, a, b, tolerance)
        pieces.extend(span)
        folds.extend(span_folds)
    return geom.stitch(pieces), folds


def _arc_length_parameter(stroke: _Stroke, u0: float, u1: float
                          ) -> Callable[[float], float]:
    """``tau in [0, 1] -> u`` over ``[u0, u1]``, uniform in arc length.

    The inverse of the centreline's arc length, evaluated exactly: the
    length of each cubic's part is a Gauss-Legendre integral of its speed and
    the inversion is Newton on that speed, so the map is smooth through the
    knots -- a 13-unit cubic beside a 300-unit one takes 4% of ``tau`` and
    the speed in ``tau`` is the same constant on both sides of their knot.
    Used where a span joins two or more cubics (:func:`_rail`); the sampled
    table ``walked`` is not smooth enough for a fit to follow.
    """
    count = len(stroke.cubics)
    lo, hi = u0 * count, u1 * count
    parts: list[tuple[int, float, float]] = []
    for index in range(int(math.floor(lo + 1e-9)), int(math.ceil(hi - 1e-9))):
        parts.append((index, max(lo, index) - index, min(hi, index + 1) - index))

    def speed(index: int, t: float) -> float:
        d = cubic_tangent(stroke.cubics[index], t)
        return math.hypot(d[0], d[1])

    def length(index: int, a: float, b: float) -> float:
        half, mid = 0.5 * (b - a), 0.5 * (a + b)
        return half * sum(w * speed(index, mid + half * x) for x, w in _GAUSS)

    starts = [0.0]
    for index, a, b in parts:
        starts.append(starts[-1] + length(index, a, b))
    total = starts[-1] or 1.0

    def u_of(tau: float) -> float:
        target = min(max(tau, 0.0), 1.0) * total
        for (index, a, b), start, end in zip(parts, starts, starts[1:]):
            if target <= end + 1e-9 or (index, a, b) == parts[-1]:
                t = a + (b - a) * (0.0 if end <= start else (target - start) / (end - start))
                for _ in range(6):                          # Newton on the arc length
                    residual = length(index, a, t) - (target - start)
                    v = speed(index, t)
                    if v <= 1e-9:
                        break
                    t = min(max(t - residual / v, a), b)
                return (index + t) / count
        return u1

    return u_of


def _rail_length_parameter(stroke: _Stroke, side: str, u0: float, u1: float,
                           samples: int = 256) -> Callable[[float], float]:
    """``tau in [0, 1] -> u`` over ``[u0, u1]``, uniform in the RAIL's own
    arc length.  Beside a stretch the counter's disc rounds, the rail runs
    far slower than its centreline (the offset's speed is ``1 - h k`` of
    it, and the disc stands where that nears 0), and a fit in the
    centreline's parameter halves itself into slivers chasing the change
    of speed; the rail's own length is even through it."""
    us = [u0 + (u1 - u0) * k / samples for k in range(samples + 1)]
    points = [stroke.rail_point(u, side) for u in us]
    cum = [0.0]
    for a, b in zip(points, points[1:]):
        cum.append(cum[-1] + math.dist(a, b))
    total = cum[-1]
    if total <= 1e-9:
        return lambda tau: u0 + (u1 - u0) * tau

    def u_of(tau: float) -> float:
        target = min(max(tau, 0.0), 1.0) * total
        k = min(max(bisect.bisect_right(cum, target) - 1, 0), samples - 1)
        span = cum[k + 1] - cum[k]
        f = 0.0 if span <= 0.0 else (target - cum[k]) / span
        return us[k] + (us[k + 1] - us[k]) * f

    return u_of


#: Gauss-Legendre nodes and weights on [-1, 1], eight points.
_GAUSS = (
    (-0.9602898564975363, 0.1012285362903763), (-0.7966664774136267, 0.2223810344533745),
    (-0.5255324099163290, 0.3137066458778873), (-0.1834346424956498, 0.3626837833783620),
    (0.1834346424956498, 0.3626837833783620), (0.5255324099163290, 0.3137066458778873),
    (0.7966664774136267, 0.2223810344533745), (0.9602898564975363, 0.1012285362903763),
)


def _rail_span(stroke: _Stroke, side: str, u0: float, u1: float,
               tolerance: float) -> tuple[CubicSegment, ...]:
    """Fit one rail over ``[u0, u1]``, dropping the stretches where it folds.

    Offsetting by ``d`` multiplies the speed by ``1 − d·κ`` (Frenet), so where
    the centerline curls tighter than the local half-width the offset reverses,
    crosses itself and leaves a spike outside the stroke.  Those stretches are
    dropped and bridged by a chord — the true offset there is a cusp, and the
    chord is within the cusp's own size of it.  It is a curvature rule, not a
    letter rule: it fires wherever a centerline curls that tightly.
    """
    count = len(stroke.cubics)
    one_cubic = int(math.floor(u0 * count + 1e-9)) == int(math.ceil(u1 * count - 1e-9)) - 1
    u_of = (lambda tau: u0 + (u1 - u0) * tau) if one_cubic \
        else _arc_length_parameter(stroke, u0, u1)
    ends = {u for u_a, u_b, *_ in stroke.rounded_rail(side) for u in (u_a, u_b)}
    if u0 in ends or u1 in ends:
        u_of = _rail_length_parameter(stroke, side, u0, u1)

    def f(tau: float) -> Point:
        return stroke.rail_point(u_of(tau), side)

    keep: list[tuple[float, float]] = []
    start: float | None = None
    step = 1.0 / _FOLD_SAMPLES
    for index in range(_FOLD_SAMPLES + 1):
        tau = index * step
        u = u_of(tau)
        signed = stroke.half(u, side) * stroke.curvature(u)
        folded = (signed > 1.0) if side == "left" else (signed < -1.0)
        # a stretch the counter's disc rounds is drawn as its arc, not dropped
        folded = folded and not stroke.rounded(u, side)
        if not folded and start is None:
            start = tau
        elif folded and start is not None:
            keep.append((start, tau - step))
            start = None
    if start is not None:
        keep.append((start, 1.0))
    keep = [(a, b) for a, b in keep if b - a > 0.5 * step]

    # where a dropped stretch begins and ends: the chord bridging it runs
    # between these, and a swallowtail's loop holds them
    folds = [f(b) for _a, b in keep if b < 1.0] \
        + [f(a) for a, _b in keep if a > 0.0]
    if not keep:
        folds = [f(0.0), f(1.0)]
    pieces: list[CubicSegment] = []
    for a, b in keep:
        pieces.extend(geom.fit_function(f, a, b, tolerance=tolerance))
    if not pieces:
        pieces = [geom.line_cubic(f(0.0), f(1.0))]
    # the rail's own two endpoints are always kept exactly, so the caps meet it
    out = list(geom.stitch(pieces))
    if math.dist(out[0][0], f(0.0)) > 1e-9:
        out.insert(0, geom.line_cubic(f(0.0), out[0][0]))
    if math.dist(out[-1][3], f(1.0)) > 1e-9:
        out.append(geom.line_cubic(out[-1][3], f(1.0)))
    return tuple(out), folds


def _without_swallowtails(contour: Sequence[CubicSegment],
                          folds: Sequence[Point],
                          inked: Callable[[Point], bool],
                          nick: float = 0.0
                          ) -> tuple[CubicSegment, ...]:
    """A stroke's closed outline with every swallowtail its rails left cut
    away.

    **Where the centreline curls tighter than the half-width, the stroke's
    outline is cut where it crosses itself around the fold, and the loop
    between, wound against the outline and enclosing only the stroke's own
    ink, is dropped** (rule, 2026-12-09).  :func:`_rail_span` drops the
    stretch where the offset runs backwards and bridges it by a chord, but
    the wings either side of that stretch already run on past each other:
    the true offset is a swallowtail, and the chord closes its tail into a
    loop wound against the stroke.  The union leaves that loop as a hole in
    the ink -- a sliver of counter cut off at the counter's tip, wider the
    deeper the fold: the s at weight 1.4 with the shortest x-height, at the
    curl from crown into spine, enclosed one or two on every shipped style.
    The edge of the ink there is the envelope: the wings up to their
    crossing.  The loop may close through the stroke's cap or the seam
    where a span ends rather than on one rail -- the slab's a, where its
    hook leaves the stem -- so the closed outline is searched, not a rail.

    A loop is a swallowtail when it holds an end of a dropped stretch
    (``folds``), turns against the outline, and its centre is the stroke's
    own ink (``inked``: within the half-width of the centreline), as every
    point the fold sweeps is.  The rest of the outline beyond a swallowtail
    also closes a loop, but one that turns with it; a loop around white is
    the rail going round a counter -- a bowl's inner rail running into its
    stem from both ends -- and keeps its crossing.  Of the swallowtails
    around a fold the outermost is cut, so the nested loops of two folds
    side by side go together.

    **Where the wings do not cross, the notch the chord and the far wing
    cut into the stroke's own ink is bridged from the near wing's end to
    the far wing's nearest pass** (rule, 2026-12-11; :func:`_bridged_spike`),
    when the notch runs deeper than ``nick`` -- the deepest the union's nick
    pass fills (:func:`_fill_nicks`), which owns the shallower ones -- and
    the gap the bridge closes is no wider.  An outline with neither is
    returned as it is.
    """
    out = list(contour)
    for fold in folds:
        flat: list[tuple[int, float, Point]] = []
        for index, piece in enumerate(out):
            for step in range(_CROSSING_SAMPLES + (index == len(out) - 1)):
                t = step / _CROSSING_SAMPLES
                flat.append((index, t, cubic_point(piece, t)))
        held = [k for k, (_i, _t, point) in enumerate(flat)
                if math.dist(point, fold) < 1e-6]
        if not held:
            continue                    # cut away with an earlier loop
        # the contour is closed: search it from half way round from the
        # fold, so a loop on either side of it lies inside the run searched
        turn = (flat[held[0]][0] + (len(out) + 1) // 2) % len(out)
        turned = out[turn:] + out[:turn]
        if turn:
            flat = []
            for index, piece in enumerate(turned):
                for step in range(_CROSSING_SAMPLES + (index == len(turned) - 1)):
                    t = step / _CROSSING_SAMPLES
                    flat.append((index, t, cubic_point(piece, t)))
            held = [k for k, (_i, _t, point) in enumerate(flat)
                    if math.dist(point, fold) < 1e-6]
        k = held[0]
        points = [point for _i, _t, point in flat]
        winding = _signed_area(points)
        crossing = _outermost_swallowtail(points, k, winding, inked)
        if crossing is None:
            bridged = _bridged_spike(turned, flat, points, k, winding, inked,
                                     nick)
            if bridged is not None:
                out = bridged
            continue
        i, j, (s, t) = crossing

        def at(k: int, share: float) -> tuple[int, float]:
            index, t0, _ = flat[k]
            next_index, t1, _ = flat[k + 1]
            if next_index != index:
                t1 = 1.0
            return index, t0 + share * (t1 - t0)

        first, ta = at(i, s)
        last, tb = at(j, t)
        ta, tb = _refine_crossing(turned[first], ta, turned[last], tb)
        head = split_cubic(turned[first], ta)[0]
        tail = split_cubic(turned[last], tb)[1]
        out = list(geom.stitch(turned[:first] + [head] + [tail]
                               + turned[last + 1:]))
    return tuple(out)


def _outermost_swallowtail(points: Sequence[Point], k: int, winding: float,
                           inked: Callable[[Point], bool]
                           ) -> tuple[int, int, tuple[float, float]] | None:
    """The widest crossing of the flattened outline ``points`` around point
    ``k`` whose loop is a swallowtail (:func:`_without_swallowtails`), as
    ``(i, j, (s, t))``: segment ``i`` at share ``s`` crosses segment ``j``
    at share ``t``.  Each segment before ``k`` is tested against all those
    after it at once."""
    array = np.asarray(points, dtype=float)
    last = len(points) - 2                          # the last segment's index
    best: tuple[int, int, tuple[float, float]] | None = None
    for i in range(k - 1, -1, -1):
        first = max(k, i + 2)
        if best is not None:
            first = max(first, i + best[1] - best[0] + 1)
        if first > last:
            continue
        p0 = array[i]
        d0 = array[i + 1] - p0
        q0 = array[first:last + 1]
        d1 = array[first + 1:last + 2] - q0
        delta = q0 - p0
        denominator = d0[0] * d1[:, 1] - d0[1] * d1[:, 0]
        usable = np.abs(denominator) >= 1e-12
        safe = np.where(usable, denominator, 1.0)
        share_i = (delta[:, 0] * d1[:, 1] - delta[:, 1] * d1[:, 0]) / safe
        share_j = (delta[:, 0] * d0[1] - delta[:, 1] * d0[0]) / safe
        hits = np.nonzero(usable & (share_i >= 0.0) & (share_i <= 1.0)
                          & (share_j >= 0.0) & (share_j <= 1.0))[0]
        for index in hits[::-1]:                    # the widest first
            j = first + int(index)
            loop = points[i + 1:j + 1]
            if _signed_area(loop) * winding < 0.0 \
                    and inked(_loop_centre(loop)):
                best = (i, j, (float(share_i[index]), float(share_j[index])))
                break
    return best


def _bridged_spike(turned: Sequence[CubicSegment],
                   flat: Sequence[tuple[int, float, Point]],
                   points: Sequence[Point], k: int, winding: float,
                   inked: Callable[[Point], bool], nick: float = 0.0
                   ) -> list[CubicSegment] | None:
    """The outline with a fold's out-and-back spike bridged, or ``None``.

    Where a fold's two wings do not cross, the chord that bridges the
    dropped stretch runs out to the far wing's start and the far wing runs
    back past the near wing's end without meeting it: no crossing closes
    a loop, and the chord and the wing between them cut a hairline notch
    of white into the stroke's own ink (the at's sweep, turning under its
    stem's foot, where the centreline's curvature steps at a knot inside
    the fold, so the far wing starts at the knot: under a stated stress of
    2.4 degrees the near wing's end stands 1.3 units above the far wing and
    the notch runs 35 units back into the stroke, 0.7 units across at its
    mouth; at 1.0 the union cut it off as a contour of its own).  The edge
    of the ink there is the near wing to its end and then the far wing
    from the point where it passes nearest that end; the run between, a
    loop wound against the outline around the stroke's own ink, is cut
    away and the gap closed by a line.  Read from the fold point ``k`` both
    ways round the flattened outline ``points``: out to where the run stops
    leaving the fold point (the notch's tip), then back to where it stops
    returning (the nearest pass).  The tip must lie deeper than ``nick``
    and the nearest pass no further than it: a shallower notch is a nick,
    which the union's nick pass already fills (:func:`_fill_nicks` -- the
    neutral grotesque's at, untilted, cuts one 9.5 units deep into its
    sweep there), and a pass wider than a nick is not a notch's mouth."""
    n = len(points)
    fold = points[k]
    for step in (1, -1):
        reach = [math.dist(fold, points[m]) for m in range(k, n if step > 0 else -1, step)]
        tip = 1
        while tip < len(reach) and reach[tip] >= reach[tip - 1]:
            tip += 1
        tip -= 1
        if tip <= 0 or tip >= len(reach) - 1 or reach[tip] <= nick:
            continue
        near = tip + 1
        while near < len(reach) and reach[near] <= reach[near - 1]:
            near += 1
        near -= 1
        if near >= len(reach) - 1 or reach[near] > min(nick, 0.5 * reach[tip]):
            continue
        m = k + step * near
        loop = points[min(k, m):max(k, m) + 1]
        centre = _loop_centre(loop)
        if not (_signed_area(loop) * winding < 0.0 and inked(centre)):
            continue
        # the nearest pass on the piece that holds it, to the cubic's own
        # parameter: a golden-section search between its neighbours
        index, t, _ = flat[m]
        lo_k, hi_k = max(0, m - 1), min(n - 1, m + 1)
        lo = flat[lo_k][1] if flat[lo_k][0] == index else 0.0
        hi = flat[hi_k][1] if flat[hi_k][0] == index else 1.0
        piece = turned[index]
        ratio = 0.5 * (math.sqrt(5.0) - 1.0)
        a, b = lo, hi
        for _ in range(60):
            c, d = b - ratio * (b - a), a + ratio * (b - a)
            if math.dist(cubic_point(piece, c), fold) < math.dist(cubic_point(piece, d), fold):
                b = d
            else:
                a = c
        t = 0.5 * (a + b)
        fold_index, fold_t, _ = flat[k]
        if step > 0:
            head = list(turned[:fold_index])
            if fold_t > 0.0:
                head.append(split_cubic(turned[fold_index], fold_t)[0])
            rest = [split_cubic(piece, t)[1]] if t < 1.0 else []
            rest += list(turned[index + 1:])
            bridge = geom.line_cubic(fold, rest[0][0] if rest else cubic_point(piece, t))
            return list(geom.stitch(head + [bridge] + rest))
        head = list(turned[:index])
        if t > 0.0:
            head.append(split_cubic(piece, t)[0])
        rest = [split_cubic(turned[fold_index], fold_t)[1]] if fold_t > 0.0 \
            else [turned[fold_index]]
        rest += list(turned[fold_index + 1:])
        bridge = geom.line_cubic(head[-1][3] if head else cubic_point(piece, t), fold)
        return list(geom.stitch(head + [bridge] + rest))
    return None


def _signed_area(loop: Sequence[Point]) -> float:
    """Twice the signed area of a closed run of points, positive
    anticlockwise."""
    return sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1)
               in zip(loop, list(loop[1:]) + [loop[0]]))


def _loop_centre(loop: Sequence[Point]) -> Point:
    """The area centroid of a closed run of points (their mean, if it
    encloses next to nothing)."""
    area = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(loop, list(loop[1:]) + [loop[0]]):
        w = x0 * y1 - x1 * y0
        area += w
        cx += (x0 + x1) * w
        cy += (y0 + y1) * w
    if abs(area) < 1e-9:
        return (sum(p[0] for p in loop) / len(loop),
                sum(p[1] for p in loop) / len(loop))
    return (cx / (3.0 * area), cy / (3.0 * area))


def _inked_by(stroke: _Stroke) -> Callable[[Point], bool]:
    """Whether a point lies within the stroke's half-width of its
    centreline (the larger side's), read at :data:`_FOLD_SAMPLES` points
    along each cubic."""
    count = len(stroke.cubics)
    samples = [(stroke.centre(u), max(stroke.half(u, "left"),
                                      stroke.half(u, "right")))
               for u in (step / (_FOLD_SAMPLES * count)
                         for step in range(_FOLD_SAMPLES * count + 1))]

    def inked(point: Point) -> bool:
        return any(math.dist(point, centre) < half
                   for centre, half in samples)
    return inked


def _refine_crossing(a: CubicSegment, ta: float, b: CubicSegment, tb: float
                     ) -> tuple[float, float]:
    """Newton steps from a flattened crossing onto the two cubics' own."""
    start = (ta, tb)
    for _ in range(16):
        pa, pb = cubic_point(a, ta), cubic_point(b, tb)
        residual = (pb[0] - pa[0], pb[1] - pa[1])
        if abs(residual[0]) < 1e-9 and abs(residual[1]) < 1e-9:
            break
        da, db = cubic_tangent(a, ta), cubic_tangent(b, tb)
        denominator = da[0] * db[1] - da[1] * db[0]
        if abs(denominator) < 1e-12:
            return start
        ta += (residual[0] * db[1] - residual[1] * db[0]) / denominator
        tb -= (residual[0] * da[1] - residual[1] * da[0]) / denominator
        if not (0.0 <= ta <= 1.0 and 0.0 <= tb <= 1.0):
            return start
    return ta, tb


# ---------------------------------------------------------------------------
# caps
# ---------------------------------------------------------------------------

def _cap(stroke: _Stroke, u: float, at_end: bool, terminal: Terminal | None,
         left: Point, right: Point) -> list[CubicSegment]:
    """Close the ink across one end of a stroke, from ``first`` to ``second``.

    ``left``/``right`` are the two rails' endpoints at this end.  The cap is
    built in the **outward frame** — the direction pointing out of the stroke —
    in which the rail on the outward-left is the left rail at the stroke's end
    and the *right* rail at its start; getting that swap wrong tilts a slanted
    cut plane the wrong way, so it is done once, here.

    With no terminal — i.e. at a junction, or at the seam where a closed
    centerline was cut in two — the cap is a straight chord *through the node*.
    The node sits on the through-stroke's centerline, so a branch's ink reaches
    half that stroke's width into it and the union is solid without any
    junction-specific stitching.
    """
    node = stroke.centre(u)
    travel = stroke.direction(u)
    if not at_end:
        travel = (-travel[0], -travel[1])
    half_left, half_right = stroke.half(u, "left"), stroke.half(u, "right")
    if at_end:
        first, second, radius_first, radius_second = (
            left, right, half_left, half_right)
    else:
        first, second, radius_first, radius_second = (
            right, left, half_right, half_left)

    if terminal is None:
        return [geom.line_cubic(first, second)]
    style = terminal.style
    if style not in ACTIVE_TERMINALS:
        raise UnsupportedTerminal(
            f"terminal {terminal.id!r} asks for style {style!r}; the grotesque "
            f"renderer implements {', '.join(ACTIVE_TERMINALS)} "
            f"(ARCHITECTURE §5.2 reserves the rest)")
    outward = geom.unit(travel)
    normal = geom.left_normal(outward)
    if style == "teardrop" and ("end" if at_end else "start") in stroke.swells:
        style = "rounded"            # the swelled end of a ball closes round
    if style == "rounded":
        # §5.2: a rounded terminal extends past the node by half the weight
        radius = 0.5 * (radius_first + radius_second)
        centre = geom.shift(node, normal, 0.5 * (radius_first - radius_second))
        return [geom.quarter_arc(centre, radius, normal, outward),
                geom.quarter_arc(centre, radius, outward,
                                 (-normal[0], -normal[1]))]
    if style == "pointed":
        # §5.2: a pointed terminal tapers to zero over 1.5 local weights
        tip = geom.shift(node, outward,
                         POINTED_TAPER_WEIGHTS * (radius_first + radius_second))
        return [geom.line_cubic(first, tip), geom.line_cubic(tip, second)]
    # cut: shear along the resolved plane, which passes through the node
    over_first = geom.cut_overhang(terminal, outward, radius_first)
    over_second = geom.cut_overhang(terminal, outward, radius_second)
    if over_first == 0.0 and over_second == 0.0:
        return [geom.line_cubic(first, second)]
    corner_first = geom.shift(first, outward, over_first)
    corner_second = geom.shift(second, outward, -over_second)
    return [geom.line_cubic(first, corner_first),
            geom.line_cubic(corner_first, corner_second),
            geom.line_cubic(corner_second, second)]


#: How far back along the stroke a teardrop's neck reaches, in ball diameters:
#: the swell is read within one stem of the end (tools/measure_terminal_swell.py)
#: and a ball of about a stem, so the neck closes over about one ball's length.
TEARDROP_NECK = 1.0
#: How far the ball's centre sits back from the end, in ball radii: 0 centres
#: it on the end, so it reaches one radius past where a cut would be.  What
#: a ball draws past its end is read where the end's rows are read: R7 counts
#: it as reach (``build/reach.py``), and the f's hook end and the r's arm are
#: read on the outline that carries it.
TEARDROP_SET_BACK = 0.0
#: How far a ball at an APERTURE'S MOUTH sits back from its end, in ball
#: radii.  **A ball that closes an aperture's mouth stands inside the end it
#: replaces: its centre one radius back along the stroke, so its far side
#: reaches the end's node and no further** (rule, 2026-12-08).  The mouth is
#: placed by where its ink stops (the a's ``aperture_floor`` is the lowest
#: ink of the hook's terminal), and nothing reads a mouth's ball past its
#: node back into that placement as R7 reads a ball past the body: centred
#: on the node, the slab's a's ball bottomed 0.082 x-height under its row
#: (0.615 against 0.697) and stood 0.116 x-height over its bowl, under the
#: six slab faces' 0.149-0.280 (median 0.228).
MOUTH_BALL_SET_BACK = 1.0
#: The share of the centreline's radius of curvature a swelling inner rail
#: may take before its offset would fold back on itself.
_SWELL_FOLD = 0.9


def teardrop_drawn(stroke: "_Stroke", u: float, terminal: Terminal | None) -> bool:
    """Whether this end is drawn as a teardrop: the style asks for one, the
    description declares the end's swell, and the swell is WIDER than the
    stroke there.  Where it is not, the end is the ordinary cut and keeps every
    device a cut end carries (a serif's slab at the n's foot)."""
    if terminal is None or terminal.style != "teardrop" or terminal.swell is None:
        return False
    return float(terminal.swell) > neck_width(stroke, u, terminal)


def neck_width(stroke: "_Stroke", u: float, terminal: Terminal) -> float:
    """The stroke's width where a teardrop's neck begins: one ball diameter
    back from the end along the centreline.  The ball hides everything ahead
    of it, and every curved end is built at its bowl's extreme, where the
    contrast law makes the last half stem as heavy as a stem -- the stroke the
    eye reads into the ball is the one behind that, and the serif class's is
    there about half a stem (tools/measure_terminal_swell.py)."""
    ub = neck_parameter(stroke, u, terminal)
    return stroke.half(ub, "left") + stroke.half(ub, "right")


def neck_parameter(stroke: "_Stroke", u: float, terminal: Terminal,
                   set_back: float = TEARDROP_SET_BACK) -> float:
    """The centreline parameter one ball diameter back from the ball's
    centre at the end ``u``: where the neck begins, where the stroke under a
    drawn ball stops, and the cross-section the ball's hull closes over --
    one place for all three.  ``set_back`` is the ball's, in radii."""
    return _walked_back(stroke, u, (0.5 * set_back + TEARDROP_NECK)
                        * float(terminal.swell))


def ball_set_back(glyph: ResolvedGlyph, terminal: Terminal) -> float:
    """How far the ball at ``terminal`` sits back from its end, in radii:
    :data:`MOUTH_BALL_SET_BACK` at an aperture's mouth, else
    :data:`TEARDROP_SET_BACK`."""
    for counter in glyph.counters:
        if counter.type == "aperture" and terminal.id in counter.opening:
            return MOUTH_BALL_SET_BACK
    return TEARDROP_SET_BACK


def _walked_back(stroke: "_Stroke", u: float, target: float) -> float:
    """The centreline parameter ``target`` units of arc back from the end at
    ``u``, or the stroke's other end where it is shorter."""
    at_end = u >= 0.5
    length, ub, previous = 0.0, u, stroke.centre(u)
    while length < target:
        nxt = ub - 0.002 if at_end else ub + 0.002
        if not 0.0 <= nxt <= 1.0:
            break
        here = stroke.centre(nxt)
        length += math.dist(here, previous)
        previous, ub = here, nxt
    return ub


def _set_swell(stroke: "_Stroke", u: float, terminal: Terminal,
               set_back: float = TEARDROP_SET_BACK) -> float:
    """Give the stroke a teardrop's swell at its end ``u``; return the neck's
    parameter.

    The stroke itself swells over its last ``TEARDROP_NECK`` ball diameters:
    the OUTER rail -- on the convex side of the curve the stroke ends on --
    keeps the neck's half-weight, so the ball's outside continues the
    stroke's, and the inner rail grows smoothly to the ball's diameter, so the
    swell follows the stroke's own curve; :func:`_cap` closes the end with a
    round cap that diameter across.  A first version glued a convex hull of a
    disc onto the stroke, at a cost: a straight neck meeting a curved stroke
    at an angle.
    """
    at_end = u >= 0.5
    u_neck = neck_parameter(stroke, u, terminal, set_back)
    u_ball = _walked_back(stroke, u, 0.5 * set_back * float(terminal.swell))
    travel = stroke.direction(u_ball)
    if not at_end:
        travel = (-travel[0], -travel[1])
    outward = geom.unit(travel)
    step = 0.02 if at_end else -0.02
    back = stroke.direction(min(1.0, max(0.0, u_ball - step)))
    if not at_end:
        back = (-back[0], -back[1])
    turn = back[0] * outward[1] - back[1] * outward[0]
    # in the outward frame, the inside of the curve is the left when the
    # stroke turns left into its end; the outward-left rail is the stroke's
    # own left at its end and its right at its start
    inside_left = turn >= 0.0
    if at_end:
        inner, outer = ("left", "right") if inside_left else ("right", "left")
    else:
        inner, outer = ("right", "left") if inside_left else ("left", "right")
    outer_half = stroke.half(u_neck, outer)
    inner_neck = stroke.half(u_neck, inner)
    # on the inside of a tight curl (the r's arm, a radius of 37 units at its
    # end) an offset wider than the centreline's radius of curvature folds
    # back on itself: the inner rail grows no further than the TIGHTEST radius
    # along the swell, one bound for the whole stretch so the rail never
    # shrinks back, and the ball's disc (:func:`_ball_disc`) carries the rest
    lo, hi = (u_neck, u_ball) if at_end else (u_ball, u_neck)
    tightest = min(stroke.radius_at(lo + (hi - lo) * k / 16) for k in range(17))
    inner_end = max(inner_neck, min(float(terminal.swell) - outer_half,
                                    _SWELL_FOLD * tightest))
    stroke.swells["end" if at_end else "start"] = (
        u_neck, outer, outer_half, inner_neck, inner_end, u_ball)
    return u_neck


def _ball_disc(stroke: "_Stroke", u: float, terminal: Terminal) -> Contour:
    """The ball itself: a disc ``swell`` across at the end, tangent to the
    outer rail there, so its outside continues the stroke's and it hangs on
    the inside of the curve.  A disc and not an offset rail, because on a
    tight curl no offset can reach the ball's width without folding."""
    centre, radius = ball_centre(stroke, u, terminal)
    return geom.orient_ccw(geom.ellipse_contour(centre, radius, radius))


def ball_centre(stroke: "_Stroke", u: float, terminal: Terminal
                ) -> tuple[Point, float]:
    """The centre and radius of the ball :func:`_set_swell` set at the end
    ``u``: a radius inside the outer rail, across the centreline where the
    ball stands (its set-back from the end)."""
    _u_neck, outer, outer_half, _inner_neck, _inner_end, u_ball = \
        stroke.swells["end" if u >= 0.5 else "start"]
    normal = geom.left_normal(geom.unit(stroke.direction(u_ball)))
    to_outer = normal if outer == "left" else (-normal[0], -normal[1])
    radius = 0.5 * float(terminal.swell)
    edge = geom.shift(stroke.centre(u_ball), to_outer, outer_half)
    return geom.shift(edge, to_outer, -radius), radius


#: The longest run, in lowercase stems back from the cut, over which a cut
#: end's inner rail eases to its declared swell.  Read on the population's
#: outlines (2026-12-03, an exploratory reading, not a ledger row): the width
#: normal to the outer edge, as a function of the distance from the cut,
#: fitted by the stroke's own width plus a departure that eases out on this
#: same smootherstep over a run, puts the grotesque class's run at the hook
#: ends (a, c, f, 2, 3, 5) at a median of 3.9 stems (IQR 2.9-6.0, n 104);
#: every other group's median fit reaches the 6-stem window (the r's arm and
#: the j's and y's tails: 6.0, IQR 4.0-6.0, n 111 over the sans classes), so
#: the departure belongs to the free stroke, not to its last stem.
CUT_SWELL_RUN_STEMS = 3.9


def _cubic_length(cubic, a: float, b: float) -> float:
    """The arc length of one cubic between parameters ``a`` and ``b``."""
    if b <= a:
        return 0.0
    half, mid = 0.5 * (b - a), 0.5 * (a + b)
    total = 0.0
    for x, w in _GAUSS:
        d = cubic_tangent(cubic, mid + half * x)
        total += w * math.hypot(d[0], d[1])
    return half * total


def _u_at_length(stroke: "_Stroke", length: float) -> float:
    """The centreline parameter at exact arc length ``length`` from its start."""
    lo, hi = 0.0, 1.0
    for _ in range(48):
        mid = 0.5 * (lo + hi)
        if stroke.exact_walked(mid) < length:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


#: intervals per centreline cubic of the inner rail's own length
_CUT_SWELL_SAMPLES = 32


@dataclass(frozen=True)
class _RailLength:
    """One rail's own arc length as a function of the centreline's.

    A rail offset ``h`` to the left of a centreline of curvature ``k`` runs
    ``1 - h k`` times as fast as it (``1 + h k`` on the right), so where the
    centreline's curvature steps -- an arc running on into a line -- so does
    the rail's speed.  The speed is read at both ends of each interval, from
    inside it, and taken linear between, so the length is smooth inside a
    cubic and its slope steps only at a knot, where the centreline's
    curvature does."""

    starts: tuple[float, ...]        # centreline length at each interval's start
    lengths: tuple[float, ...]       # the rail's length there
    speeds: tuple[tuple[float, float, float], ...]   # (interval length, speed in, speed out)

    def __call__(self, s: float) -> float:
        index = max(0, min(len(self.speeds) - 1, bisect.bisect_right(self.starts, s) - 1))
        span, a, b = self.speeds[index]
        x = min(max(s - self.starts[index], 0.0), span)
        return self.lengths[index] + a * x + (0.0 if span <= 0.0 else 0.5 * (b - a) * x * x / span)


def _rail_length(stroke: "_Stroke", inner: str, plain: bool) -> _RailLength:
    """The inner rail's own length along the stroke (:class:`_RailLength`);
    ``plain`` reads the centreline's own length instead."""
    count = len(stroke.cubics)
    sign = 1.0 if inner == "left" else -1.0
    inside = 1.5e-3                       # past the curvature reader's own reach
    starts, lengths, speeds = [], [], []
    walked, length = 0.0, 0.0
    for index, cubic in enumerate(stroke.cubics):
        for j in range(_CUT_SWELL_SAMPLES):
            a, b = j / _CUT_SWELL_SAMPLES, (j + 1) / _CUT_SWELL_SAMPLES
            span = _cubic_length(cubic, a, b)
            if plain:
                speed_in = speed_out = 1.0
            else:
                ua, ub = (index + a) / count, (index + b) / count
                reach = min(inside, 0.25 * (ub - ua))
                ua, ub = ua + reach, ub - reach
                speed_in = max(1e-3, 1.0 - sign * stroke.curvature(ua) * stroke.half(ua, inner))
                speed_out = max(1e-3, 1.0 - sign * stroke.curvature(ub) * stroke.half(ub, inner))
            starts.append(walked)
            lengths.append(length)
            speeds.append((span, speed_in, speed_out))
            walked += span
            length += 0.5 * (speed_in + speed_out) * span
    return _RailLength(tuple(starts), tuple(lengths), tuple(speeds))


#: The least turn, in degrees, the centreline makes over its last lowercase
#: stem before a cut for the end to take its declared swell there.  Read on
#: the builds (2026-12-03): the ends that run straight and level into their
#: cut -- the f's hook, the j's tail -- turn 0.0-11.6 degrees over that stem
#: on the three shipped styles; every other swelled end turns 19.3 (the r's
#: arm) to 78.6.  Halfway across that gap.
CUT_SWELL_LEAST_TURN_DEG = 15.0


def cut_swell_drawn(stroke: "_Stroke", u: float, lc_stem: float) -> bool:
    """Whether the end at ``u`` takes its declared swell as a cut end.

    Two ends do not.  An end that runs straight and level into its cut
    (turning under ``CUT_SWELL_LEAST_TURN_DEG`` over its last stem): widened
    on its inner rail alone, a straight run reads as a sag toward the cut,
    not as a terminal's weight (the f's hook, the j's tail).  And an end of
    the ``tail`` role: on the population's short tails the swell and the
    tail's bottom read the same place, so a swell drawn at the cut moves the
    bottom, which the tail law places at the round's measured weight (on
    ``neutral-grotesque`` the j's bottom over its stem went from -0.97 to
    +1.14 of its class's sd; ``demo-contrast``'s j and y from 0.99 and 1.03
    of their own o's bottom to 1.46 and 1.62).  Both stay queued with their
    swell rows."""
    if stroke.segment.role == "tail":
        return False
    at_end = u >= 0.5
    total = stroke.exact_walked(1.0)
    reach = min(total, lc_stem)
    lo, hi = ((_u_at_length(stroke, total - reach), 1.0) if at_end
              else (0.0, _u_at_length(stroke, reach)))
    turning = 0.0
    previous = stroke.direction(lo)
    for k in range(1, 65):
        here = stroke.direction(lo + (hi - lo) * k / 64)
        turning += math.atan2(previous[0] * here[1] - previous[1] * here[0],
                              previous[0] * here[0] + previous[1] * here[1])
        previous = here
    return abs(math.degrees(turning)) >= CUT_SWELL_LEAST_TURN_DEG


def _set_cut_swell(stroke: "_Stroke", u: float, terminal: Terminal,
                   lc_stem: float) -> None:
    """Give a cut end its declared swell (``finish: {swell:}``).

    The swell is the stroke's width at its cut, whatever the terminal's
    style.  The inner rail eases from its own line to it over the stroke's
    last ``CUT_SWELL_RUN_STEMS`` lowercase stems, or over the whole stroke
    where it is shorter, on the quintic smootherstep along the rail's own arc
    length: it leaves its own line with continuous curvature and arrives at
    the cut the same way, with no stretch of its own before it.  The stroke
    grows or thins as the swell is wider or narrower than it.  The OUTER rail
    (on the convex side of the curve the stroke ends on) keeps its own line,
    as a teardrop's does, so the ink extreme the end was placed by stays where
    the measured rows put it; the inner rail carries the difference.  The cut
    is closed by :func:`_cap` on its own plane through the node, so neither
    the plane nor the end's position moves.

    On a ``bowl`` stroke the run stops at the bowl's last horizontal extreme
    before the cut (:func:`_bowl_extreme`; rule 2026-12-09): the extreme's
    weight is the round's, and an ease reaching past it moved it.  Over the
    stroke past the extreme the width runs from its own width there to the
    swell on the same smootherstep, the outer rail on its own line and the
    inner one carrying the rest, so the tail neither swells under the
    contrast law's turn nor dips below the narrower of its two ends.

    The share is the population's at the hook ends: read on its outlines
    (2026-12-03, exploratory), the inner edge carries 0.97 of an end's
    departure from its stroke's curve at a, c, f, 2, 3 and 5 (sans median,
    IQR 0.66-1.27, n 231).  At the r's arm and the j's and y's tails it reads
    0.73 (IQR 0.12-1.12, n 108); of those the r's arm alone takes its swell
    (:func:`cut_swell_drawn`), it is a shoulder as the a's hook is, and an
    outer rail that moved there would move what its rows placed (its end
    heading, which ``r_arm_end_deg`` reads off its outer edge).

    The ease is along the inner rail's own length, not the centreline's:
    the rail's tangent turns from the centreline's by its slope over its own
    speed, and that speed steps wherever the centreline's curvature does, so
    an ease along the centreline leaves the rail a corner there (2.9 degrees
    on demo-contrast's j, where its tail's arc runs on into a line; 0.014
    along the rail).  The rail's length depends on the ease, so it is read
    three times."""
    at_end = u >= 0.5
    swell = float(terminal.swell)
    total = stroke.exact_walked(1.0)
    run = min(total, CUT_SWELL_RUN_STEMS * lc_stem)
    u_run = _u_at_length(stroke, total - run if at_end else run)
    # a bowl's end past the bowl's extreme: the extreme is the round's, so
    # the ease runs over the stroke past it alone, from its width there
    base = None
    if stroke.segment.role == "bowl":
        extreme = _bowl_extreme(stroke, u_run, at_end)
        if extreme is not None:
            u_run = extreme
            base = (stroke.half(u_run, "left", cut_swell=False)
                    + stroke.half(u_run, "right", cut_swell=False))
    # which side is inside the curve the stroke ends on: its net turning over
    # the run, summed in small steps so a turn past 180 degrees keeps its sign
    steps = 32
    lo, hi = (u_run, 1.0) if at_end else (0.0, u_run)
    turning = 0.0
    previous = stroke.direction(lo)
    for k in range(1, steps + 1):
        here = stroke.direction(lo + (hi - lo) * k / steps)
        turning += math.atan2(previous[0] * here[1] - previous[1] * here[0],
                              previous[0] * here[0] + previous[1] * here[1])
        previous = here
    # the stroke's own left is inside the curve when it turns left along its
    # own direction, whichever end the swell is at
    inner = "left" if turning >= 0.0 else "right"
    which = "end" if at_end else "start"
    cut = 1.0 if at_end else 0.0
    # first along the centreline's own length, then along the rail's, read
    # again with the ease it gives
    s_run, s_cut = stroke.exact_walked(u_run), stroke.exact_walked(cut)
    rail = _rail_length(stroke, inner, plain=True)
    for _ in range(3):
        stroke.cut_swells[which] = (rail, rail(s_run), rail(s_cut), inner, swell,
                                    base)
        rail = _rail_length(stroke, inner, plain=False)
    stroke.cut_swells[which] = (rail, rail(s_run), rail(s_cut), inner, swell, base)


def _bowl_extreme(stroke: "_Stroke", u_run: float, at_end: bool) -> float | None:
    """The bowl's last horizontal extreme between ``u_run`` and the cut, or
    ``None``: walking back from the cut, the first point where the
    centreline runs level (its tangent's rise changes sign), found by
    bisection.  The cut's own direction is not one: the walk starts past a
    hundredth of the run."""
    cut = 1.0 if at_end else 0.0
    steps = 128

    def rise(v: float) -> float:
        return stroke.direction(v)[1]

    previous_u = cut + (u_run - cut) / steps
    previous = rise(previous_u)
    for k in range(2, steps + 1):
        here_u = cut + (u_run - cut) * k / steps
        here = rise(here_u)
        if previous == 0.0:
            return previous_u
        if (here < 0.0) != (previous < 0.0):
            lo, hi = previous_u, here_u
            for _ in range(40):
                mid = 0.5 * (lo + hi)
                if (rise(mid) < 0.0) == (previous < 0.0):
                    lo = mid
                else:
                    hi = mid
            return 0.5 * (lo + hi)
        previous_u, previous = here_u, here
    return None


#: The dot device's two forms.  ``square`` is the corpus default and the form
#: the shipped genomes draw; ``round`` is the majority form of the measured
#: population (round 54 / square 17 / lozenge 1 of 72 faces), and the form the
#: serif drafts draw by their class's own reading (``period_dot_fill_ratio``
#: serif mean 0.800, inside the census's round band).  Read off the ``tittle`` role's own style slice --
#: ``$dot.shape`` -- so it is a property of the DEVICE and not of any glyph:
#: every mark whose dot carries ``role: tittle`` switches together.
DOT_SHAPES = ("square", "round")


def seated_inside(glyph: ResolvedGlyph) -> frozenset[tuple[str, str]]:
    """The dot ends that are no weld: ``(segment id, which end)`` for a
    ``tittle`` end at a junction whose every other member leaves the dot
    from inside it (``Segment.seat``, DESCRIPTION-SPEC §3.3).  Such a stroke
    stands within the dot and states its own width, so the dot is drawn
    whole there -- a round dot as its ellipse, a square one as its square --
    as it is at a free end."""
    segments = {segment.id: segment for segment in glyph.segments}
    out: set[tuple[str, str]] = set()
    for junction in glyph.junctions:
        for member in junction.members:
            segment = segments.get(member.segment)
            if segment is None or segment.role != "tittle":
                continue
            others = [segments.get(m.segment) for m in junction.members
                      if m is not member]
            if others and all(o is not None and o.seat is not None
                              for o in others):
                out.add((member.segment, member.which_end))
    return frozenset(out)


def _dot_is_round(segment: Segment) -> bool:
    """Does this segment draw the dot device in its ``round`` form?"""
    if segment.role != "tittle":
        return False
    return str(segment.style.get("shape", "square")) == "round"


def _round_dot_contours(stroke: _Stroke, free_start: bool, free_end: bool
                        ) -> tuple[Contour, ...]:
    """The round dot: the ellipse in the square dot's own box, plus any weld.

    The centreline of a ``tittle`` edge is the dot's vertical axis and its
    length IS the dot's ink height (butt caps add nothing -- the authored size
    and the rendered ink height agree to four places), so the ink box is the
    centreline's extent by the stroke's own
    width, and the round form is the ellipse inscribed in exactly that box.
    No extent moves: only the boundary between the corners.

    A WELDED end is different, and the comma is the case that says so.  The
    period's dot is a whole mark and both its ends are free terminals, so the
    ellipse is the whole answer.  The comma's dot is welded to a tail at
    ``dot.foot``, and an ellipse pinches to a point there -- it stops
    presenting the stroke's width to the stroke it is joined to, and the void
    between the two is a counter the glyph does not declare, which the
    hygiene check catches.  So a round dot rounds its
    FREE ends and keeps the square dot's own full-width rail at a welded one:
    the ellipse plus, at each welded end, the rail rectangle up to the box's
    middle.  That is a round head on a comma, which is what the faces that
    draw one draw.
    """
    points = [stroke.centre(step / _LOOP_SAMPLES)
              for step in range(_LOOP_SAMPLES + 1)]
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    half = max(stroke.half(step / _LOOP_SAMPLES, side)
               for step in range(_LOOP_SAMPLES + 1) for side in ("left", "right"))
    left, right = min(xs) - half, max(xs) + half
    bottom, top = min(ys), max(ys)
    centre = (0.5 * (left + right), 0.5 * (bottom + top))
    out = [geom.ellipse_contour(centre, 0.5 * (right - left),
                                0.5 * (top - bottom))]
    start_at_bottom = points[0][1] <= points[-1][1]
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


def _inner_side(stroke: _Stroke) -> str:
    """Which rail of a closed centerline faces its interior."""
    turning = sum(stroke.curvature(step / _LOOP_SAMPLES)
                  for step in range(_LOOP_SAMPLES))
    return "left" if turning > 0.0 else "right"


def _entry_inner_side(stroke: _Stroke) -> str:
    """Which rail of a band bowl faces its counter: where the bowl crosses
    its stem's edge, the one standing clear of the stem.

    The summed curvature (:func:`_inner_side`) reads a closed centreline's
    inside, and reads it wrong where the bowl's ends turn hard the other
    way on their run into the stem: on a bowl attached near the level of
    its far side (``$bowl.attach_inset`` from about 0.35 on the neutral
    grotesque) the run-ons' short, sharp turns outweighed the bowl and the
    counter's blend was built on the rail inside the stem.  At the crossing
    the counter side is plain: it is the rail farther from the stem's axis.
    It is read so on a bowl whose two ends meet on the stem's axis
    (:func:`_ends_meet`); elsewhere, and without a crossing, the summed
    curvature stands."""
    if not _ends_meet(stroke):
        return _inner_side(stroke)
    for uc, axis_pt, axis_dir, _half, _span in stroke.blends.values():
        normal = geom.left_normal(axis_dir)
        clear = {side: abs((stroke.rail_point(uc, side)[0] - axis_pt[0]) * normal[0]
                           + (stroke.rail_point(uc, side)[1] - axis_pt[1]) * normal[1])
                 for side in ("left", "right")}
        if abs(clear["left"] - clear["right"]) > 1e-6:
            return "left" if clear["left"] > clear["right"] else "right"
    return _inner_side(stroke)


def _loop_is_solid(stroke: _Stroke) -> bool:
    """Is this closed stroke smaller than its own weight — i.e. a filled blob?

    A loop narrower than the stroke that draws it has no inside: the ink is a
    dot, not a ring.  Drawn as a ring anyway it renders as a ring, which is why
    the i/j tittle cannot be authored in its natural ``loop`` form.  The test
    is the loop's **narrowest centerline extent**
    against its own widest nominal weight — "smaller than the stroke", stated
    literally.

    Why not the offset-fold rule that :func:`_rail` uses pointwise: a loop is a
    superellipse, and at ``$bowl.squareness`` 0.10 its flanks are flatter than
    a circle's, so a sub-stroke loop still has four short stretches where the
    inner offset does *not* reverse.  Those stretches survived rail pruning and
    left slivers — measured at stem 88 with a circular tittle: a 445-unit²
    "counter" inside a 50-unit-wide dot, and two of them inside an 88-unit one.
    They are real offsets and useless ink; the extent test removes the whole
    class instead of thresholding the slivers.

    It is a geometry rule, like the fold pruning, so it fires on any sub-stroke
    loop and on nothing else — no letter is named.
    """
    if not stroke.closed:
        return False
    points = [stroke.centre(step / _LOOP_SAMPLES) for step in range(_LOOP_SAMPLES)]
    extent = min(max(point[axis] for point in points)
                 - min(point[axis] for point in points) for axis in (0, 1))
    weight = max(stroke.half(step / _LOOP_SAMPLES, side)
                 for step in range(_LOOP_SAMPLES) for side in ("left", "right"))
    return extent <= 2.0 * weight


def _solid_loop_contour(stroke: _Stroke, tolerance: float) -> Contour:
    """The outer rail of a sub-stroke loop, closed — the filled dot."""
    outer = "right" if _inner_side(stroke) == "left" else "left"
    rail = _rail(stroke, outer, 0.0, 1.0, tolerance)
    return geom.orient_ccw(geom.close_contour(tuple(rail)))


def _stroke_contour(stroke: _Stroke, u0: float, u1: float,
                    start_terminal: Terminal | None,
                    end_terminal: Terminal | None, tolerance: float) -> Contour:
    """One closed contour: both rails over ``[u0, u1]`` plus the two caps,
    with any swallowtail a fold left cut away (:func:`_without_swallowtails`)."""
    left, folds = _rail_with_folds(stroke, "left", u0, u1, tolerance)
    right, right_folds = _rail_with_folds(stroke, "right", u0, u1, tolerance)
    folds = folds + right_folds
    if end_terminal is None and u1 == 1.0 and "end" in stroke.host_seats:
        left = _seat_on_host(left, True, stroke.centre(1.0), stroke.host_seats["end"])
        right = _seat_on_host(right, True, stroke.centre(1.0), stroke.host_seats["end"])
    if start_terminal is None and u0 == 0.0 and "start" in stroke.host_seats:
        left = _seat_on_host(left, False, stroke.centre(0.0), stroke.host_seats["start"])
        right = _seat_on_host(right, False, stroke.centre(0.0), stroke.host_seats["start"])
    if stroke.blends:
        rails = {"left": list(left), "right": list(right)}
        side = stroke.inner
        lo, hi, pre, post = u0, u1, [], []
        met = _met_blends(stroke, side)
        for which, (uc, axis_pt, axis_dir, half, span) in stroke.blends.items():
            at_end = which == "end"
            if (at_end and u1 != 1.0) or (not at_end and u0 != 0.0):
                continue
            blend = met[which] if met else _counter_blend(
                stroke, side, uc, at_end, axis_pt, axis_dir, half, span)
            if blend is None:
                continue
            if at_end:
                hi, post = uc, blend
            else:
                lo, pre = uc, [geom.reverse_path((b,))[0] for b in reversed(blend)]
        if pre or post:
            rail, side_folds = _rail_with_folds(stroke, side, lo, hi, tolerance)
            rails[side] = pre + list(rail) + post
            folds += side_folds
        left, right = tuple(rails["left"]), tuple(rails["right"])
    contour: list[CubicSegment] = list(left)
    contour += _cap(stroke, u1, True, end_terminal, left[-1][3], right[-1][3])
    contour += list(geom.reverse_path(right))
    contour += _cap(stroke, u0, False, start_terminal, left[0][0], right[0][0])
    if folds:
        contour = list(_without_swallowtails(contour, folds,
                                             _inked_by(stroke), stroke.nick))
    return geom.orient_ccw(geom.close_contour(tuple(contour)))


def _counter_blend(stroke, side, uc, at_end, axis_pt, axis_dir, half, span):
    """The counter's side of a bowl's entry: one arc, tangent to the bowl's
    counter-side rail where the bowl's centreline crosses the stem's edge and
    tangent to that edge, so the counter leaves the stem along it, as the
    population's do, where the rail itself would meet the edge at the bowl's
    crossing angle (a corner, and a straight run of the rail beyond it).
    Then a short run along the edge's normal to the stem's axis, inside the
    stem's ink, to close on the cap.  ``None`` where the rail's point does
    not stand clear of the edge.

    **The blend is bounded by the geometry it blends.**  The arc's radius is
    the rail's clearance over one less the cosine of the angle between the
    rail and the edge, so as the bowl turns toward the stem's own direction
    its tangent point on the edge runs away along it without bound -- on a
    bowl arriving within a few degrees of the edge, thousands of units past
    the glyph.  The tangent point lies on the stem's edge, so it may not pass
    the stem's own end (``span``, the stem's centreline points): a corner
    whose arc would is not one the stem can hold, and is left to the bowl's
    own rail."""
    p = stroke.rail_point(uc, side)
    d = stroke.direction(uc)
    if not at_end:
        d = (-d[0], -d[1])               # travel toward the stem
    t = geom.unit(axis_dir)
    n_e = geom.left_normal(t)
    if (p[0] - axis_pt[0]) * n_e[0] + (p[1] - axis_pt[1]) * n_e[1] < 0.0:
        n_e = (-n_e[0], -n_e[1])          # toward the counter
    edge_pt = geom.shift(axis_pt, n_e, half)
    m = geom.left_normal(d)
    if m[0] * n_e[0] + m[1] * n_e[1] < 0.0:
        m = (-m[0], -m[1])
    mn = m[0] * n_e[0] + m[1] * n_e[1]
    off = (p[0] - edge_pt[0]) * n_e[0] + (p[1] - edge_pt[1]) * n_e[1]
    if off <= 0.0 or 1.0 - mn < 1e-6:
        return None
    r = off / (1.0 - mn)
    c = geom.shift(p, m, r)
    tp = geom.shift(c, n_e, -r)
    along = (d[0] * t[0] + d[1] * t[1])
    t_dir = t if along >= 0.0 else (-t[0], -t[1])
    limit = max((q[0] - edge_pt[0]) * t_dir[0] + (q[1] - edge_pt[1]) * t_dir[1]
                for q in span)
    if (tp[0] - edge_pt[0]) * t_dir[0] + (tp[1] - edge_pt[1]) * t_dir[1] > limit:
        return None
    arc = _arc_between(p, d, tp, t_dir)
    into = geom.shift(geom.shift(tp, n_e, -half), t_dir, 0.0)
    return [arc, geom.line_cubic(tp, into)]


def _ends_meet(stroke) -> bool:
    """Whether a bowl's two ends reach its stem's axis at one point: the
    resolver's band bowl that follows its ring onto the axis at the far
    level, or is its whole ring standing on the stem (ARCHITECTURE §5.1)."""
    return math.dist(_point(stroke.cubics, 0.0), _point(stroke.cubics, 1.0)) <= 0.5


def _met_blends(stroke, side):
    """Both counter blends of a bowl whose two ends meet on its stem's axis
    (:func:`_ends_meet`), where the two would pass each other along the
    edge; ``None`` otherwise.

    **A counter's two blends into one stem edge meet; they do not cross.**
    Each blend (:func:`_counter_blend`) turns the bowl's counter-side rail
    until it runs along the stem's edge.  The higher a band bowl springs
    from its stem, the steeper it crosses the edge and the farther along it
    each blend runs: from an inset of about 0.27 on the neutral grotesque
    the upper end's blend reaches the edge below the lower end's and the
    two arcs cross; once the ends' straight runs passed the bowl's far
    level they crossed in turn, and the counter came to a point at the stem
    (23 units deep at 0.49).  The resolver now carries such a bowl's ends
    along its ring onto the axis at the far level, where they meet, and
    there both blends turn parallel to the edge at ONE point instead: the
    two arcs, each tangent to its own rail where the bowl crosses the edge,
    end at the same distance from the edge at the same place along it, both
    running along the edge there, so the counter is round through the
    meeting.  The two conditions are linear in the two radii.  Where the
    two blends just touch at the edge the meeting is that touch; as the
    bowl comes to run along the edge where it crosses (the ring tangent to
    the stem) both radii shrink to the rail's own and the meeting is the
    ring's inner rail.  From the meeting the counter's side runs square to
    the stem's axis, inside the stem's ink, to close on the cap.  A bowl
    whose ends reach the axis apart keeps its two blends as they are: a
    shipped style's g already crosses them (demo-contrast)."""
    if set(stroke.blends) != {"start", "end"} or not _ends_meet(stroke):
        return None
    frames = {}
    for which, (uc, axis_pt, axis_dir, half, _span) in stroke.blends.items():
        p = stroke.rail_point(uc, side)
        d = stroke.direction(uc)
        if which == "start":
            d = (-d[0], -d[1])
        frames[which] = (p, d, axis_pt, geom.unit(axis_dir), half)
    (p1, d1, a1, t, half1), (p2, d2, a2, t2, half2) = frames["start"], frames["end"]
    n_e = geom.left_normal(t)
    if abs(t[0] * t2[1] - t[1] * t2[0]) > 1e-3 or abs(half1 - half2) > 0.5 \
            or abs((a2[0] - a1[0]) * n_e[0] + (a2[1] - a1[1]) * n_e[1]) > 0.5:
        return None                      # not one stem edge
    if (p1[0] - a1[0]) * n_e[0] + (p1[1] - a1[1]) * n_e[1] < 0.0:
        n_e = (-n_e[0], -n_e[1])         # toward the counter
    edge = geom.shift(a1, n_e, half1)
    reads = []
    for p, d in ((p1, d1), (p2, d2)):
        m = geom.left_normal(d)
        if m[0] * n_e[0] + m[1] * n_e[1] < 0.0:
            m = (-m[0], -m[1])
        off = (p[0] - edge[0]) * n_e[0] + (p[1] - edge[1]) * n_e[1]
        if off <= 0.0:
            return None
        k = 1.0 - (m[0] * n_e[0] + m[1] * n_e[1])
        along = d[0] * t[0] + d[1] * t[1]
        reads.append((p, d, m, off, k, t if along >= 0.0 else (-t[0], -t[1])))
    (_, _, m1, off1, k1, run1), (_, _, m2, off2, k2, run2) = reads
    if run1[0] * run2[0] + run1[1] * run2[1] > 0.0:
        return None                      # the two do not run toward each other
    s1 = p1[0] * run1[0] + p1[1] * run1[1]
    s2 = p2[0] * run1[0] + p2[1] * run1[1]
    a1_ = m1[0] * run1[0] + m1[1] * run1[1]
    a2_ = m2[0] * run1[0] + m2[1] * run1[1]
    # where each blend would touch the edge, along the first one's run
    touch1 = s1 + a1_ * off1 / k1 if k1 > 1e-9 else math.inf
    touch2 = s2 + a2_ * off2 / k2 if k2 > 1e-9 else -math.inf
    if touch1 <= touch2:
        return None                      # they touch the edge apart: no meeting
    # s1 + r1 a1 = s2 + r2 a2  and  off1 - r1 k1 = off2 - r2 k2
    det = -a1_ * k2 + a2_ * k1
    if abs(det) > 1e-9:
        r1 = ((s2 - s1) * -k2 + a2_ * (off1 - off2)) / det
        r2 = (a1_ * (off1 - off2) - k1 * (s2 - s1)) / det
    else:
        r1 = r2 = -1.0
    if not (r1 >= 0.0 and r2 >= 0.0 and off1 - r1 * k1 >= -1e-6):
        if math.dist(p1, p2) > 1.0:
            return None
        r1 = r2 = 0.0                    # the two rails already meet
    out = {}
    for which, (p, d, m, off, k, run), r in (("start", reads[0], r1),
                                             ("end", reads[1], r2)):
        c = geom.shift(p, m, r)
        meet = geom.shift(c, n_e, -r)
        depth = (meet[0] - a1[0]) * n_e[0] + (meet[1] - a1[1]) * n_e[1]
        into = geom.shift(meet, n_e, -depth)
        if r > 1e-6:
            out[which] = [_arc_between(p, d, meet, run), geom.line_cubic(meet, into)]
        else:
            # the two rails already meet: both close at the one point between
            # them, so no slit is left between two square runs
            joint = (0.5 * (p1[0] + p2[0]), 0.5 * (p1[1] + p2[1]))
            depth = (joint[0] - a1[0]) * n_e[0] + (joint[1] - a1[1]) * n_e[1]
            into = geom.shift(joint, n_e, -depth)
            out[which] = ([geom.line_cubic(p, joint)] if math.dist(p, joint) > 1e-6
                          else []) + [geom.line_cubic(joint, into)]
    return out


def _seat_on_host(rail: tuple[CubicSegment, ...], at_end: bool, node: Point,
                  host_tangent: Point) -> tuple[CubicSegment, ...]:
    """Carry a rail's end along its own tangent onto the host's cross-section.

    The cross-section is the line through the node perpendicular to the
    host's tangent -- where the host's own rails are cut by a chord through
    the node.  A member's flat cap (:func:`_cap`) stands perpendicular to the
    *member*, so at a shallow arrival its corners land half-weight x
    sin(angle) past the host's rails on one side and short of them on the
    other; moved onto the cross-section, both corners lie on the host's
    rails and the union's outer edge is the host's own curve through the
    node.  The travel is bounded (a quarter stem) so a rail that runs along
    the cross-section is left alone.
    """
    normal = geom.left_normal(host_tangent)
    cubic = rail[-1] if at_end else rail[0]
    point = cubic[3] if at_end else cubic[0]
    tangent = geom.unit(cubic_tangent(cubic, 1.0 if at_end else 0.0))
    hit = _intersect(point, tangent, node, normal)
    if hit is None or math.dist(hit, point) < 1e-9 \
            or math.dist(hit, point) > 0.25 * math.dist(node, point) * 2.0:
        return rail
    outward = (hit[0] - point[0]) * tangent[0] + (hit[1] - point[1]) * tangent[1]
    if (outward > 0.0) == at_end:
        # the cross-section lies beyond the rail's end: extend to it
        if at_end:
            return tuple(rail) + (geom.line_cubic(point, hit),)
        return (geom.line_cubic(hit, point),) + tuple(rail)
    # the cross-section lies behind the rail's end: cut the last piece where
    # it crosses the section.  A line back along the rail would fold the
    # contour onto itself, which the union cannot resolve (it failed on six
    # at a joint angle of 179 degrees under the measured bowl exponent).
    def signed(t: float) -> float:
        q = cubic_point(cubic, t)
        return (q[0] - node[0]) * host_tangent[0] + (q[1] - node[1]) * host_tangent[1]
    lo, hi = 0.0, 1.0
    if signed(lo) * signed(hi) > 0.0:
        return rail
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        if signed(lo) * signed(mid) <= 0.0:
            hi = mid
        else:
            lo = mid
    t = min(max(0.5 * (lo + hi), 1e-3), 1.0 - 1e-3)
    if at_end:
        return tuple(rail[:-1]) + (_split_cubic(cubic, t)[0],)
    return (_split_cubic(cubic, t)[1],) + tuple(rail[1:])


def _cut_lobe(stroke: _Stroke, at_end: bool, node: Point, cut: Point,
              beyond: Point) -> tuple[float, float]:
    """How far this terminal's own ink lobe reaches along and beyond its plane.

    The lobe is the stretch over which the centerline **recedes** from its own
    cut plane, walking inward from the terminal.  It ends at either of two
    geometric facts, whichever comes first:

    * the centerline turns back toward the plane.  From there on the stroke is
      returning, and the ink it lays down beyond the plane belongs to that
      return leg rather than to this terminal — f's hook runs back over its own
      terminal's height, and g's tail rises over it outright;
    * the centerline is more than its own half-width clear.  From there on the
      plane misses the stroke's cross-section entirely and there is nothing
      left for this terminal to cut.

    Over that lobe the stroke's ink is everything within ``half(u)`` of
    ``centre(u)``, so ``|offset onto the plane| + half(u)`` and ``(offset
    beyond the plane) + half(u)`` bound it exactly.  A stroke whose run is
    short against its own weight — the tail of a comma is 89 units long and 88
    wide — recedes from its own cut plane for its whole length while never
    getting a half-width clear of it, and a constant reach then cuts that ink
    in half rather than clearing it, leaving the trim's own top edge exposed as
    a ledge.

    It is a geometry rule, not a letter rule: it reads the stroke's own
    centerline and weight against the plane the terminal's own declaration
    puts there.
    """
    along = beyond_reach = 0.0
    deepest = 0.0
    for step in range(_CUT_LOBE_SAMPLES + 1):
        t = step / _CUT_LOBE_SAMPLES
        u = (1.0 - t) if at_end else t
        centre = stroke.centre(u)
        offset = (centre[0] - node[0], centre[1] - node[1])
        depth = offset[0] * beyond[0] + offset[1] * beyond[1]
        half = max(stroke.half(u, "left"), stroke.half(u, "right"))
        if step and (depth > deepest + _CUT_LOBE_SLACK or depth < -half):
            break                       # returning, or clear of the plane
        deepest = min(deepest, depth)
        along = max(along, abs(offset[0] * cut[0] + offset[1] * cut[1]) + half)
        beyond_reach = max(beyond_reach, depth + half)
    return along, beyond_reach


def _cap_corner_reach(stroke: _Stroke, u: float, at_end: bool,
                      terminal: Terminal, node: Point, travel: Point,
                      cut: Point) -> float:
    """How far along its plane this end's own cut cap reaches from the node.

    :func:`_cap` closes a sheared end with two corners ON the plane, each
    where its rail, run on or cut back along the travel, meets it: a
    half-weight over the sine of the angle between the plane and the
    stroke from the node, which is more than the half-weight
    :func:`_cut_lobe` bounds the ink by whenever the plane is not square to
    the stroke.  A trim that stops short of a corner leaves the tip of the
    ink between the rail's end and that corner standing beyond the plane as
    a separate sliver (S at an aperture opened 1.05 on the neutral
    grotesque: a 10-unit triangle under its lower terminal), so the trim
    reaches at least to both corners.
    """
    outward = geom.unit(travel)
    sides = ("left", "right") if at_end else ("right", "left")
    reach = 0.0
    for side, sign in zip(sides, (1.0, -1.0)):
        rail = stroke.rail_point(u, side)
        over = geom.cut_overhang(terminal, outward, stroke.half(u, side))
        corner = geom.shift(rail, outward, sign * over)
        reach = max(reach, abs((corner[0] - node[0]) * cut[0]
                               + (corner[1] - node[1]) * cut[1]))
    return reach


def _cut_trims(stroke: _Stroke, start_terminal: Terminal | None,
               end_terminal: Terminal | None) -> tuple[Contour, ...]:
    """One trim region per ``cut`` terminal, at the *displaced* node."""
    trims: list[Contour] = []
    for terminal, at_end in ((end_terminal, True), (start_terminal, False)):
        # a teardrop end is a cut end under its ball (and IS the cut where no
        # ball is drawn): it is trimmed on the same plane
        if terminal is None or terminal.style not in ("sheared", "teardrop"):
            continue
        u = 1.0 if at_end else 0.0
        if teardrop_drawn(stroke, u, terminal):
            # the ball covers the end: a trim on the cut's plane would only
            # notch the stroke where the ball joins it (the 9's tail)
            continue
        travel = stroke.direction(u)
        if not at_end:
            travel = (-travel[0], -travel[1])
        radius = max(stroke.half(u, "left"), stroke.half(u, "right"))
        node = stroke.centre(u)
        cut, beyond = geom.shear_plane_frame(terminal, travel)
        along, depth = _cut_lobe(stroke, at_end, node, cut, beyond)
        along = max(along, _cap_corner_reach(stroke, u, at_end, terminal,
                                             node, travel, cut))
        trims.append(geom.cut_trim(terminal, node, travel, radius,
                                   reach_along=along, reach_beyond=depth))
    return tuple(trims)


# ---------------------------------------------------------------------------
# junction joins: filling the sector no stroke covers
# ---------------------------------------------------------------------------

def _member_rails(stroke: _Stroke, which_end: str
                  ) -> tuple[Point, Point, Point, float, float, Point]:
    """One member seen from its node: ``(tangent, left, right, r_l, r_r, foot)``.

    The first five are in the *outgoing* frame — the tangent points away from
    the node, as :class:`~phene_type.model.resolved.JunctionMember` reports it —
    so a member attached by its ``end`` contributes its right rail as the
    outgoing left one.  Getting that swap wrong mirrors every join.

    ``foot`` is the member's **own** node point, ``centre(u)`` on the displaced
    centerline: the midpoint of the flat chord :func:`_cap` closes this end
    with, and therefore the one point on this member's ink boundary the two
    rail endpoints are guaranteed to bracket.  It is returned because it is
    *not* in general ``junction.position``: the overshoot displacement of §7.3
    moves a member's rendered centerline off the resolved node, and a patch
    built on the resolved node instead of on the member's own foot does not
    meet that member's ink.  See :func:`_junction_patches`.
    """
    at_end = which_end == "end"
    u = 1.0 if at_end else 0.0
    travel = stroke.direction(u)
    tangent = (-travel[0], -travel[1]) if at_end else travel
    normal = geom.left_normal(tangent)
    r_left = stroke.half(u, "right" if at_end else "left")
    r_right = stroke.half(u, "left" if at_end else "right")
    node = stroke.centre(u)
    return (tangent, geom.shift(node, normal, r_left),
            geom.shift(node, normal, -r_right), r_left, r_right, node)


def _intersect(p: Point, u: Point, q: Point, v: Point) -> Point | None:
    """Where the ray ``p + s·u`` meets the ray ``q + t·v`` (``None`` if parallel)."""
    determinant = u[0] * v[1] - u[1] * v[0]
    if abs(determinant) < 1e-9:
        return None
    s = ((q[0] - p[0]) * v[1] - (q[1] - p[1]) * v[0]) / determinant
    return (p[0] + u[0] * s, p[1] + u[1] * s)


#: How far outside [0, 1] a crossing parameter may land and still count, as a
#: fraction of the segment.  A flank of a miter whose endpoint lies exactly ON
#: the limit -- which is the usual case, because that endpoint is a rail foot
#: the resolver placed on the limit -- gives t = 0 or t = 1 in exact arithmetic
#: and a few ulps outside it in floating point.  Refusing those is not "no
#: truncation": :func:`_miter_on_limit` then takes the NEXT limit out, and on a
#: frame whose ascender stands above its cap that is a flat face 15 units above
#: the cap line (measured on the humanist M).  1e-6 of a 340-unit
#: flank is 0.0003 font units, three orders below the outline's own rounding.
_CROSS_SLACK = 1e-6


def _cross_at(p: Point, q: Point, axis: int, value: float,
              slack: float = 0.0) -> Point | None:
    """Where segment ``p``-``q`` crosses ``axis == value`` (``None`` if it does not).

    With ``slack`` a parameter that lands just outside [0, 1] is clamped into
    it rather than refused; see :data:`_CROSS_SLACK` for why that matters.
    """
    span = q[axis] - p[axis]
    if abs(span) < 1e-9:
        return None
    t = (value - p[axis]) / span
    if not (-slack <= t <= 1.0 + slack):
        return None
    t = min(1.0, max(0.0, t))
    return (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)


def _on_limit(point: Point, axis: int, value: float) -> Point | None:
    """``point`` set on the limit ``axis == value`` if it stands on it.

    Rule (2026-12-09): a rail end within :data:`_RAIL_ON_LINE` of a frame
    limit stands on it (ARCHITECTURE §7.3's frame tolerance), so the miter's
    flank crosses the limit there, at the rail end itself.  The crossing
    test alone refused a flank whose end stood a hundredth of a unit past
    the limit -- the resolver's inset rounds either way -- on a flank tens
    of units long, far beyond :data:`_CROSS_SLACK`'s share of it, and the
    corner then fell to the bevel: the 2's toe on ``demo-contrast`` and
    ``serif-slab`` cut by a chamfer 54 units long where every other style
    draws the square corner on the left limit.
    """
    if abs(point[axis] - value) > _RAIL_ON_LINE:
        return None
    return (value, point[1]) if axis == 0 else (point[0], value)


def _miter_on_limit(frame: Frame, node: Point, a: Point, corner: Point,
                    b: Point, reach: float) -> list[Point]:
    """A too-long miter truncated on the frame limit it runs into.

    ARCHITECTURE §7.3 says ink lives inside the frame, and the references draw
    exactly that at a corner whose miter would escape: a **flat face on the
    limit**, not the bevel :data:`MITER_LIMIT_WEIGHTS` would give.  Measured:
    at 0.99 of the cap the reference M's upper-left ink spans from h 0.000 to
    between 0.185 and 0.212 over the fit set — a square corner reaching
    ink-left *at the cap line*.  The bevel instead puts it at h 0.080-0.137
    with its highest point at y = 700 of a 718 cap, and that missing 0.025 cap
    of corner is worth 0.7767 -> 0.7826 on M by itself.

    The rule is frame geometry: take the metric line or body edge that the
    miter's two flanks BOTH cross on their way out — the nearest such limit —
    and return the two crossing points in place of the miter point.  The limit
    must lie within ``reach``, the same distance the bevel already allows the
    join (:data:`MITER_LIMIT_WEIGHTS` local half-weights): a join may not grow
    just because a frame line happens to lie somewhere out along its bisector.
    Without that bound the digit 3's waist — a corner 196 units in from
    ink-left whose miter points at the left body edge — grew a flat face the
    whole way there (3: 0.800 -> 0.732).  A miter that runs out of the frame
    where the frame does not bound it still bevels, and a miter inside its own
    limit is untouched, so nothing that reads correctly moves.
    """
    candidates: list[tuple[float, list[Point]]] = []
    limits = ((1, frame.descender), (1, frame.baseline), (1, frame.x_height),
              (1, frame.cap_height), (1, frame.ascender),
              (0, frame.body_left), (0, frame.body_right))
    for axis, value in limits:
        if abs(node[axis] - value) < 1e-9 or abs(node[axis] - value) > reach:
            continue
        outside = (corner[axis] - value) * (corner[axis] - node[axis]) > 0.0
        if not outside or abs(corner[axis] - value) < 1e-9:
            continue
        if (node[axis] - value) * (corner[axis] - value) >= 0.0:
            continue                     # the node is already past the limit
        first = _on_limit(a, axis, value) or _cross_at(
            a, corner, axis, value, _CROSS_SLACK)
        second = _on_limit(b, axis, value) or _cross_at(
            corner, b, axis, value, _CROSS_SLACK)
        if first is None or second is None:
            continue
        candidates.append((abs(value - node[axis]), [first, second]))
    if not candidates:
        return []
    return min(candidates, key=lambda entry: entry[0])[1]


def _rails_end_on_a_line(frame: Frame, node: Point, a: Point, corner: Point,
                         b: Point) -> list[Point]:
    """**A miter whose rails end on a horizontal metric line -- one on it,
    neither past it -- is cut flat on that line, wherever its point falls.**

    The resolver insets a node standing on a line by its strokes' own ink
    (§3.5), so where two strokes meet in a point on the baseline -- a v's,
    a w's vertex -- the lower rail ends on the line, the other on it or
    just inside it (the w's two strokes differ), and only the miter's point
    runs past it.  Beyond :data:`MITER_LIMIT_WEIGHTS` the point was already
    cut on the line (:func:`_miter_on_limit`); inside the limit it was drawn
    whole, so a v opened by a short x-height (serif-slab at x-height 366:
    a corner 1.97 half-weights out) drew its point 62 units under the
    baseline.  Read over every genome's glyphs at its own settings, no
    in-limit miter at a point has its rails on a line and its point past
    it, so the rule moves no outline there.  Returns the two crossing
    points, or ``[]``.
    """
    for value in (frame.descender, frame.baseline, frame.x_height,
                  frame.cap_height, frame.ascender):
        side = node[1] - value
        if min(abs(a[1] - value), abs(b[1] - value)) > _RAIL_ON_LINE \
                or (a[1] - value) * side < -_RAIL_ON_LINE * abs(side) \
                or (b[1] - value) * side < -_RAIL_ON_LINE * abs(side):
            continue                    # no rail ends on it, or one passes it
        if abs(corner[1] - value) <= _RAIL_ON_LINE \
                or (corner[1] - value) * (node[1] - value) >= 0.0:
            continue                    # the point is on or inside the line
        # each rail end stands within _RAIL_ON_LINE of the line, which on a
        # short flank is further than _CROSS_SLACK's share of it: the
        # crossing is clamped onto the flank, never refused (serif-slab at
        # weight 0.4 and x-height 366: a rail end 0.0004 units under the
        # baseline on a 22-unit flank, and the v's point drawn 22 under)
        first = _cross_at(a, corner, 1, value, 1.0)
        second = _cross_at(corner, b, 1, value, 1.0)
        if first is not None and second is not None:
            return [first, second]
    return []


def _crosses(p: Point, q: Point, r: Point, t: Point) -> bool:
    """Whether the open segments ``p``-``q`` and ``r``-``t`` properly cross."""

    def side(a: Point, b: Point, c: Point) -> float:
        return ((b[0] - a[0]) * (c[1] - a[1])
                - (b[1] - a[1]) * (c[0] - a[0]))

    d1, d2 = side(p, q, r), side(p, q, t)
    d3, d4 = side(r, t, p), side(r, t, q)
    return (d1 * d2 < 0.0) and (d3 * d4 < 0.0)


def _self_crossing(polygon: Sequence[Point]) -> bool:
    """Whether any two non-adjacent edges of a closed polygon properly cross."""
    count = len(polygon)
    edges = [(polygon[i], polygon[(i + 1) % count]) for i in range(count)]
    return any(_crosses(*edges[i], *edges[j])
               for i in range(count) for j in range(i + 2, count)
               if not (i == 0 and j == count - 1))


def _hull(points: Sequence[Point]) -> list[Point]:
    """The convex hull of a handful of points, counter-clockwise (monotone chain)."""
    ordered = sorted({(round(x, 9), round(y, 9)) for x, y in points})
    if len(ordered) < 3:
        return [tuple(point) for point in ordered]

    def build(sequence):
        out: list[Point] = []
        for point in sequence:
            while len(out) >= 2:
                (ax, ay), (bx, by) = out[-2], out[-1]
                if ((bx - ax) * (point[1] - ay)
                        - (by - ay) * (point[0] - ax)) > 0.0:
                    break
                out.pop()
            out.append(point)
        return out

    lower = build(ordered)
    upper = build(reversed(ordered))
    return lower[:-1] + upper[:-1]


def _junction_patches(glyph: ResolvedGlyph, strokes: Mapping[str, _Stroke]
                      ) -> list[Contour]:
    """Ink closing every junction sector that no stroke covers.

    Sort a junction's members by their outgoing direction and walk the sectors
    between consecutive members.  A sector narrower than a straight line is
    interior — the two strokes overlap across it and the union closes it by
    itself.  A sector *wider* than 180° is the outside of a bend (the e bar
    meeting its bowl, the a hook meeting its stem, the point of a v), where the
    two flanking rails end at the node and leave a step: it is filled with a
    **miter** — the rails extended to their intersection — degrading to a
    **bevel** when the miter would run more than
    :data:`MITER_LIMIT_WEIGHTS` local weights out, which is what keeps a very
    sharp apex from growing a spike.

    This is junction geometry, not letter geometry: it reads member tangents
    and half-widths only.

    **The patch is anchored on the members' own feet, not on the resolved
    node, and every sector is walked.**  Each member closes its end with a flat
    chord through ``centre(u)`` (:func:`_cap`), and the overshoot displacement
    of §7.3 moves that centre off ``junction.position`` wherever the node lies
    inside a displaced run — 16 member-ends in the shipped corpus.  Two things
    follow, and the code above assumed neither.

    *The anchor.*  A polygon hung on ``junction.position`` starts at a point
    that is on **neither** member's cap chord.  Perpendicular displacement
    leaves the node inside the ink, so the error is invisible; displacement
    *along* a member's tangent puts the node past that member's cap, and the
    patch then touches the stroke at a point instead of overlapping it.  The
    polygon therefore runs ``foot_a → a → miter → b → foot_b``, whose back edge
    is a chord between two points each lying on its own member's boundary.

    *The narrow sector.*  A sector under 180° was skipped outright, on the
    assumption that the two strokes overlap across it.  That assumption is
    exactly "both caps pass through one point": with the feet apart the two cap
    chords are parallel slabs a few units off each other and there is a gap on
    **both** sides of the junction, not just the open one.  So every sector is
    walked, and the miter is what the wide ones additionally get — a narrow
    sector's polygon is the quadrilateral between the two half-caps and nothing
    more, because extending the rails to their intersection there would push
    ink out of the join rather than into the gap.

    Where the feet coincide — every junction in the corpus with no displaced
    member, and every displaced one whose gap the strokes really do cover — the
    narrow sector's quadrilateral is degenerate and the wide sector's extra
    vertex is dropped, so the polygon is exactly the triangle this code drew
    before.  Both tests are geometry: nothing reads a letter, a role or a
    junction kind.
    """
    patches: list[Contour] = []
    # points where two junctions stand together: the two nodes of a band
    # whose bowl's ends both run onto the stem's axis at its far level
    seen: set = set()
    shared: set = set()
    for junction in glyph.junctions:
        (shared if junction.position in seen else seen).add(junction.position)
    for junction in glyph.junctions:
        members: list[tuple[float, Point, Point, Point, float, float, Point]] = []
        for member in junction.members:
            stroke = strokes.get(member.segment)
            if stroke is None:
                continue
            if stroke.segment.seat is not None:
                # seated inside a dot: this member does not stand at the
                # node, and the dot it leaves from covers its end
                # (DESCRIPTION-SPEC §3.3)
                continue
            tangent, left, right, r_left, r_right, foot = _member_rails(
                stroke, member.which_end)
            angle = math.degrees(math.atan2(tangent[1], tangent[0])) % 360.0
            members.append((angle, tangent, left, right, r_left, r_right, foot))
        if len(members) < 2:
            continue
        members.sort(key=lambda entry: entry[0])
        for index, entry in enumerate(members):
            following = members[(index + 1) % len(members)]
            sector = (following[0] - entry[0]) % 360.0
            if len(members) == 2 and index == 1:
                sector = 360.0 - ((members[1][0] - members[0][0]) % 360.0)
            a, b = entry[2], following[3]          # the two rails facing it
            foot_a, foot_b = entry[6], following[6]
            open_sector = sector > 180.0 + _MITER_MIN_SECTOR_DEG
            if not open_sector and math.dist(foot_a, foot_b) <= _COINCIDENT:
                continue                 # the two strokes cover it themselves
            # the miter's own reach is measured from the sector's own corner,
            # i.e. the midpoint of the two feet: with one foot it is the node.
            node = (0.5 * (foot_a[0] + foot_b[0]), 0.5 * (foot_a[1] + foot_b[1]))
            limit = MITER_LIMIT_WEIGHTS * max(entry[4], following[5])
            polygon = [foot_a, a]
            corner = (_intersect(a, entry[1], b, following[1])
                      if open_sector else None)
            flat = ([] if corner is None or junction.kind not in POINTS else
                    _rails_end_on_a_line(glyph.frame, node, a, corner, b))
            if flat:
                polygon.extend(flat)
            elif corner is not None and math.dist(corner, node) <= limit:
                polygon.append(corner)
            elif corner is not None:
                polygon.extend(_miter_on_limit(glyph.frame, node, a, corner,
                                               b, limit))
            polygon.append(b)
            if math.dist(foot_b, foot_a) > _COINCIDENT:
                polygon.append(foot_b)
            if not open_sector and len(polygon) == 4 \
                    and _crosses(polygon[1], polygon[2],
                                 polygon[3], polygon[0]):
                # A NARROW sector's quadrilateral runs foot_a -> a -> b ->
                # foot_b, and that order is only simple while the two members'
                # feet are close: the wider the gap, the more the chord a->b
                # leans across the chord foot_b->foot_a, and past the crossing
                # the quadrilateral is a bowtie whose two lobes wind opposite
                # ways.  A bowtie handed to the union SUBTRACTS one lobe -- it
                # cuts a hole in ink the two strokes already cover -- which is
                # the one way a patch can make a glyph worse than no patch at
                # all.  The region the sector wants is the same either way:
                # the gap between the two half-cap chords, i.e. their convex
                # hull.  Taken only where the order really does cross, so the
                # simple case emits exactly the polygon it emitted before.
                polygon = _hull(polygon)
            elif junction.position in shared and _self_crossing(polygon):
                # The same bowtie on an OPEN sector's polygon: two members
                # whose feet stand apart on either side of a third (a band
                # bowl's two ends meeting on their stem's axis at the far
                # level, $bowl.attach_inset 0.35 on the neutral grotesque)
                # lean its chords across each other, and the lobe that winds
                # backwards cut a hole of up to 25 units² in the stem.
                # Taken only at a point where two junctions stand together:
                # elsewhere such a polygon is left as it was drawn (the
                # question mark's crosses, and is unchanged).
                polygon = _hull(polygon)
            if abs(_polygon_area([tuple(point) for point in polygon])) < 1.0:
                continue
            contour = tuple(geom.line_cubic(polygon[i], polygon[(i + 1)
                                                                % len(polygon)])
                            for i in range(len(polygon)))
            patches.append(geom.orient_ccw(contour))
    return patches


# ---------------------------------------------------------------------------
# fillets: rounding the concave corners a junction leaves behind
# ---------------------------------------------------------------------------

def _piece_length(cubic: CubicSegment, samples: int = 16) -> float:
    total = 0.0
    previous = cubic_point(cubic, 0.0)
    for step in range(1, samples + 1):
        point = cubic_point(cubic, step / samples)
        total += math.dist(point, previous)
        previous = point
    return total


def _parameter_at_length(cubic: CubicSegment, length: float,
                         from_end: bool, samples: int = 64) -> float:
    """Parameter ``length`` of arc from one end of ``cubic``."""
    points = [cubic_point(cubic, step / samples) for step in range(samples + 1)]
    if from_end:
        points.reverse()
    walked = 0.0
    for index in range(samples):
        step = math.dist(points[index], points[index + 1])
        if walked + step >= length and step > 0.0:
            t = (index + (length - walked) / step) / samples
            return 1.0 - t if from_end else t
        walked += step
    return 0.0 if from_end else 1.0


def _split_cubic(cubic: CubicSegment, t: float
                 ) -> tuple[CubicSegment, CubicSegment]:
    """De Casteljau at ``t``: the two halves are the curve, exactly.

    The first half is ``(p0, a, d, f)``.  It was ``(p0, a, b, f)`` until
    2026-11-26 -- ``b`` lies on the CONTROL polygon, not on the half's own
    -- so every piece a fillet cut back ended on a different curve with a
    different end tangent, and the fillet's arc, built on that tangent, ran
    backwards out of it: the barb in d's and p's counters and in the at
    sign's inner a (tools/measure_join_nick.py).
    """
    (p0, c1, c2, p3) = cubic
    a = tuple(p0[i] + (c1[i] - p0[i]) * t for i in range(2))
    b = tuple(c1[i] + (c2[i] - c1[i]) * t for i in range(2))
    c = tuple(c2[i] + (p3[i] - c2[i]) * t for i in range(2))
    d = tuple(a[i] + (b[i] - a[i]) * t for i in range(2))
    e = tuple(b[i] + (c[i] - b[i]) * t for i in range(2))
    f = tuple(d[i] + (e[i] - d[i]) * t for i in range(2))
    return ((p0, a, d, f), (f, e, c, p3))  # type: ignore[return-value]


def _turn(before: CubicSegment, after: CubicSegment) -> float:
    """Signed turn of the outline at the vertex between two pieces, degrees.

    Positive turns left.  Every contour the hygiene direction pass produces —
    counter-clockwise outers, clockwise holes — keeps the ink on the *left* of
    travel, so a negative turn is a corner that bites into the ink: concave.
    """
    incoming = geom.unit(cubic_tangent(before, 1.0))
    outgoing = geom.unit(cubic_tangent(after, 0.0))
    cross = incoming[0] * outgoing[1] - incoming[1] * outgoing[0]
    dot = incoming[0] * outgoing[0] + incoming[1] * outgoing[1]
    return math.degrees(math.atan2(cross, dot))


def _fillet_contour(contour: Contour, centres: Sequence[Point], radius: float,
                    reach: float, max_depth: float) -> Contour:
    """Replace concave corners near a filletable junction with tangent arcs.

    ``centres`` carries only the junctions whose kind owns a fillet
    (:data:`FILLETED_JUNCTIONS`); ``max_depth`` caps how far into the ink the
    arc may cut, which is what keeps a sharp corner from being gouged.
    """
    if len(contour) < 2 or radius <= 0.0:
        return contour
    pieces = list(contour)
    count = len(pieces)
    lengths = [_piece_length(piece) for piece in pieces]
    plans: list[tuple[int, float, float, float]] = []   # index, turn, d_in, d_out
    for index in range(count):
        before, after = pieces[index - 1], pieces[index]
        turn = _turn(before, after)
        if turn >= -FILLET_MIN_TURN_DEG:
            continue
        corner = after[0]
        if not any(math.dist(corner, centre) <= reach for centre in centres):
            continue
        half_turn = math.radians(abs(turn)) / 2.0
        effective = radius
        deepening = 1.0 / max(math.cos(half_turn), 1e-6) - 1.0
        if deepening > 0.0:
            effective = min(radius, max_depth / deepening)
        bite = effective * math.tan(half_turn)
        bite = min(bite, FILLET_MAX_BITE * lengths[index - 1],
                   FILLET_MAX_BITE * lengths[index])
        if bite <= 0.5:
            continue
        plans.append((index, turn, bite, bite))
    if not plans:
        return contour

    # Cut back each adjacent piece, then join the two new ends with one arc.
    cut_before: dict[int, float] = {}
    cut_after: dict[int, float] = {}
    for index, _turn_deg, bite, _ in plans:
        cut_before[(index - 1) % count] = bite
        cut_after[index] = bite
    trimmed: list[CubicSegment] = []
    for index, piece in enumerate(pieces):
        head = cut_after.get(index)
        tail = cut_before.get(index)
        current = piece
        if head is not None:
            t = _parameter_at_length(current, head, from_end=False)
            current = _split_cubic(current, min(max(t, 1e-6), 0.999))[1]
        if tail is not None:
            length = _piece_length(current)
            t = _parameter_at_length(current, min(tail, 0.9 * length),
                                     from_end=True)
            current = _split_cubic(current, min(max(t, 1e-3), 1.0 - 1e-6))[0]
        trimmed.append(current)

    out: list[CubicSegment] = []
    filleted = {index for index, _, _, _ in plans}
    for index, piece in enumerate(trimmed):
        if index in filleted:
            before = trimmed[index - 1]
            out.append(_arc_between(before[3], cubic_tangent(before, 1.0),
                                    piece[0], cubic_tangent(piece, 0.0)))
        out.append(piece)
    return geom.close_contour(tuple(out))


# ---------------------------------------------------------------------------
# nicks: the steps and stubs the union leaves where two strokes' edges nearly meet
# ---------------------------------------------------------------------------

def _reverse_contour(pieces: Sequence[CubicSegment]) -> list[CubicSegment]:
    return [geom.reverse_cubic(piece) for piece in reversed(pieces)]


def _bridge(pieces: Sequence[CubicSegment], convex: int, concave: int,
            ink_left: bool, reach: float) -> list[CubicSegment]:
    """Bridge a nick: from the convex corner, the line supporting the far side.

    ``convex`` and ``concave`` index the pieces those two corners start, the
    concave one AFTER the convex one in travel.  The far side is walked from
    the concave corner on, up to ``reach`` of arc, and the bridge goes from
    the convex corner to the far point the outline's outward side keeps
    swinging to -- the tangent from the corner to a convex far side, the far
    side's own end corner where it runs straight.  The walk stops where the
    far side turns concave: past that the supporting line would fill a real
    crotch, not a nick.
    """
    count = len(pieces)
    pieces = list(pieces[convex:]) + list(pieces[:convex])
    concave = (concave - convex) % count
    corner = pieces[0][0]
    sign = 1.0 if ink_left else -1.0
    best: tuple[int, float, Point] | None = None
    walked = 0.0
    previous, heading = pieces[concave][0], None
    done = False
    for index in range(concave, count):
        piece = pieces[index]
        length = _piece_length(piece)
        for step in range(1, _NICK_WALK_SAMPLES + 1):
            t = step / _NICK_WALK_SAMPLES
            if walked + length * t > reach:
                done = True
                break
            point = cubic_point(piece, t)
            move = (point[0] - previous[0], point[1] - previous[1])
            if math.hypot(move[0], move[1]) <= _COINCIDENT:
                continue
            if heading is not None:
                bend = math.atan2(heading[0] * move[1] - heading[1] * move[0],
                                  heading[0] * move[0] + heading[1] * move[1])
                if sign * bend < -_NICK_STRAIGHT_RAD:
                    done = True      # the far side turns concave
                    break
            heading, previous = move, point
            if best is not None:
                a = (best[2][0] - corner[0], best[2][1] - corner[1])
                b = (point[0] - corner[0], point[1] - corner[1])
                if sign * (a[0] * b[1] - a[1] * b[0]) >= 0.0:
                    continue
            best = (index, t, point)
        walked += length
        if done or walked > reach:
            break
    if best is None:
        return pieces
    index, t, point = best
    out = [geom.line_cubic(corner, point)]
    if t < 1.0 - 1e-9:
        out.append(_split_cubic(pieces[index], t)[1])
    return out + pieces[index + 1:]


def _fill_nicks(contour: Contour, scale: float, reach: float) -> Contour:
    """Fill every nick the union left: a convex and a concave corner closer
    than ``scale`` along the outline (ARCHITECTURE §7.3, the population's
    `*_outline_nick_over_lc_stem` rows).

    Two strokes whose edges nearly meet -- a stem's flat end four units past
    where a bowl's outer edge leaves it, a spur's foot four units under its
    stem's, a fold's last sliver -- leave the union a step: two corners of
    opposite hand a few units apart.  The population draws none at the scale
    of an eighth of a stem (every class mean under 0.0005 of a stem), so the
    crevice is ink: it is filled with the line from the convex corner that
    supports the far side (:func:`_bridge`).  A corner is a turn of at least
    :data:`FILLET_MIN_TURN_DEG`, the fillet's own threshold, and the pass
    runs before the fillets, while the union's corners are still corners.
    """
    pieces = list(contour)
    for _round in range(_NICK_ROUNDS):
        count = len(pieces)
        if count < 3:
            break
        lengths = [_piece_length(piece) for piece in pieces]
        turns = [_turn(pieces[index - 1], pieces[index]) for index in range(count)]
        corners = [index for index in range(count)
                   if abs(turns[index]) >= FILLET_MIN_TURN_DEG]
        found: tuple[int, int] | None = None
        for position, first in enumerate(corners):
            second = corners[(position + 1) % len(corners)]
            if second == first or (turns[first] > 0.0) == (turns[second] > 0.0):
                continue
            run, index = 0.0, first
            while index != second:
                run += lengths[index]
                index = (index + 1) % count
            if run <= scale:
                found = (first, second)
                break
        if found is None:
            break
        first, second = found
        if turns[first] > 0.0:
            pieces = _bridge(pieces, first, second, True, reach)
        else:
            # concave first: walk the other way, on the reversed outline
            reverse = _reverse_contour(pieces)
            pieces = _reverse_contour(_bridge(
                reverse, (count - second) % count, (count - first) % count,
                False, reach))
    return geom.close_contour(tuple(pieces))


def _arc_between(a: Point, tangent_a: Point, b: Point,
                 tangent_b: Point) -> CubicSegment:
    """A circular-ish arc from ``a`` to ``b`` tangent to both directions."""
    ta, tb = geom.unit(tangent_a), geom.unit(tangent_b)
    cross = ta[0] * tb[1] - ta[1] * tb[0]
    dot = ta[0] * tb[0] + ta[1] * tb[1]
    turn = abs(math.atan2(cross, dot))
    handle = math.dist(a, b) * (4.0 / 3.0) * math.tan(turn / 4.0) \
        / max(2.0 * math.sin(turn / 2.0), 1e-6) if turn > 1e-6 else 0.0
    return (a, geom.shift(a, ta, handle), geom.shift(b, tb, -handle), b)


# ---------------------------------------------------------------------------
# weight, taper, cusp, counter regulation
# ---------------------------------------------------------------------------

def _weight_law(glyph: ResolvedGlyph) -> WeightLaw:
    params = glyph.style.params
    return WeightLaw(
        stem=float(glyph.style.stem_width),
        contrast=float(glyph.style.contrast),
        stress=float(glyph.style.stress),
        bowl_weight=float(params["bowl"]["weight"]),
        crossbar_weight=float(params["crossbar"]["weight"]),
        shoulder_taper=float(params["shoulder"]["taper"]),
        shoulder_rise=float(params["shoulder"]["rise_weight"]),
        shoulder_fall=float(params["shoulder"]["fall_weight"]),
        dot_width=float(params["dot"]["width"]),
    )


def _arc_table(cubics: Sequence[Cubic]) -> tuple[tuple[float, ...], float]:
    """Cumulative arc length at each of :data:`_SAMPLES` + 1 parameters."""
    table = [0.0]
    previous = _point(cubics, 0.0)
    for step in range(1, _SAMPLES + 1):
        point = _point(cubics, step / _SAMPLES)
        table.append(table[-1] + math.dist(point, previous))
        previous = point
    return tuple(table), table[-1]


def _relief(distance: float, extent: float) -> float:
    """Taper falloff: 1 at the node, 0 at ``extent``, flat at both ends."""
    if extent <= 0.0:
        return 0.0
    x = min(max(distance / extent, 0.0), 1.0)
    return 1.0 - (3.0 * x * x - 2.0 * x * x * x)


def _through_edges(glyph: ResolvedGlyph, junction: Junction) -> frozenset[str]:
    """Parent edges that pass *through* the junction (two members there).

    Edge splitting is what makes this unambiguous:
    a stroke that continues through a node contributes both an incoming and an
    outgoing member, an attaching stroke only one.
    """
    counts: dict[str, int] = {}
    by_id = {segment.id: segment for segment in glyph.segments}
    for member in junction.members:
        segment = by_id.get(member.segment)
        if segment is None:
            continue
        counts[segment.parent_edge] = counts.get(segment.parent_edge, 0) + 1
    through = frozenset(edge for edge, count in counts.items() if count >= 2)
    # Two members of two edges that run straight on (within
    # _MITER_MIN_SECTOR_DEG) are one stroke continuing, whether or not
    # another stroke also passes through: the y's right diagonal turning into
    # its tail, or the plus's upright described as two halves meeting at the
    # bar it crosses.
    members = [m for m in junction.members if m.segment in by_id
               and by_id[m.segment].parent_edge not in through]
    for index, a in enumerate(members):
        for b in members[index + 1:]:
            ea, eb = by_id[a.segment].parent_edge, by_id[b.segment].parent_edge
            if ea != eb and abs(((a.tangent_deg - b.tangent_deg) % 360.0)
                                - 180.0) <= _MITER_MIN_SECTOR_DEG:
                return through | frozenset((ea, eb))
    return through


def _turn_from_node(segment: Segment, which_end: str, reach: float) -> float:
    """How far, in degrees, a member's centreline direction turns between
    the node and ``reach`` font units of arc away from it."""
    points: list[tuple[float, float]] = []
    for cubic in segment.centerline:
        points.extend(_point((cubic,), step / 64) for step in range(64))
    points.append(tuple(segment.centerline[-1][3]))
    if which_end == "end":
        points.reverse()
    if len(points) < 3:
        return 0.0
    walked = 0.0
    far = len(points) - 1
    for index in range(1, len(points)):
        walked += math.dist(points[index - 1], points[index])
        if walked >= reach:
            far = index
            break
    ax, ay = points[1][0] - points[0][0], points[1][1] - points[0][1]
    bx, by = (points[far][0] - points[far - 1][0], points[far][1] - points[far - 1][1])
    return abs(math.degrees(math.atan2(ax * by - ay * bx, ax * bx + ay * by)))


def _straight_lines(glyph: ResolvedGlyph, junction: Junction,
                    members: Sequence[JunctionMember]) -> list[float] | None:
    """The lines ``members`` draw through the node, or ``None`` where one of
    them is not straight there.

    A member's line is its tangent modulo 180 degrees; members within
    _MITER_MIN_SECTOR_DEG of each other draw one line.  A member is straight
    when its centreline turns by less than :data:`STRAIGHT_THROUGH_DEG` over
    the relief's own extent from the node."""
    by_id = {segment.id: segment for segment in glyph.segments}
    reach = float(junction.style.get("taper_extent", 0.0)) * float(glyph.style.stem_width)
    lines: list[float] = []
    for member in members:
        segment = by_id.get(member.segment)
        if segment is None:
            continue
        if _turn_from_node(segment, member.which_end, reach) >= STRAIGHT_THROUGH_DEG:
            return None
        axis = member.tangent_deg % 180.0
        if not any(_line_apart(axis, other) <= _MITER_MIN_SECTOR_DEG for other in lines):
            lines.append(axis)
    return lines


def _line_apart(a: float, b: float) -> float:
    """The angle between two lines given as directions modulo 180, 0-90."""
    apart = abs(a - b) % 180.0
    return min(apart, 180.0 - apart)


def _through_members(glyph: ResolvedGlyph, junction: Junction) -> list[JunctionMember]:
    by_id = {segment.id: segment for segment in glyph.segments}
    through = _through_edges(glyph, junction)
    return [m for m in junction.members
            if m.segment in by_id and by_id[m.segment].parent_edge in through]


def crosses_square(glyph: ResolvedGlyph, junction: Junction) -> bool:
    """Two STRAIGHT strokes pass through the node and cross within
    :data:`SQUARE_CROSSING_DEG` of a right angle.

    The strokes are the through members' directions taken as lines (their
    tangents modulo 180 degrees), those within _MITER_MIN_SECTOR_DEG of each
    other one stroke; exactly two lines must remain.  Every through member
    must be straight through the node: its centreline turns by less than
    :data:`STRAIGHT_THROUGH_DEG` over the relief's own extent from it."""
    lines = _straight_lines(glyph, junction, _through_members(glyph, junction))
    if lines is None or len(lines) != 2:
        return False
    return _line_apart(lines[0], lines[1]) >= 90.0 - SQUARE_CROSSING_DEG


def crosses_oblique(glyph: ResolvedGlyph, junction: Junction) -> bool:
    """Two STRAIGHT strokes pass through the node and cross off square: the
    reading of :func:`crosses_square`, with the two lines standing more than
    :data:`SQUARE_CROSSING_DEG` from a right angle.  A crossing with a curved
    member is neither square nor oblique.  Read by section b's oblique-
    crossing band; it changes no drawing."""
    lines = _straight_lines(glyph, junction, _through_members(glyph, junction))
    if lines is None or len(lines) != 2:
        return False
    return _line_apart(lines[0], lines[1]) < 90.0 - SQUARE_CROSSING_DEG


def ends_square(glyph: ResolvedGlyph, junction: Junction,
                segment_id: str, which_end: str) -> bool:
    """A STRAIGHT stroke ends square on a STRAIGHT stroke at a tee or branch:
    the square-crossing reading (:func:`crosses_square`) with one of the two
    strokes ending at the node instead of passing through it.

    The member ``(segment_id, which_end)`` must end at the node (its edge does
    not pass through), the junction must have exactly one stroke passing
    through it, and the ending member and every through member must be
    straight there (:data:`STRAIGHT_THROUGH_DEG` over the relief's extent);
    the ending member's line and the through stroke's must stand within
    :data:`SQUARE_CROSSING_DEG` of a right angle."""
    if junction.kind in SYMMETRIC_JUNCTIONS:
        return False
    by_id = {segment.id: segment for segment in glyph.segments}
    segment = by_id.get(segment_id)
    if segment is None or segment.parent_edge in _through_edges(glyph, junction):
        return False
    ending = [m for m in junction.members
              if m.segment == segment_id and m.which_end == which_end]
    hosts = _straight_lines(glyph, junction, _through_members(glyph, junction))
    own = _straight_lines(glyph, junction, ending)
    if hosts is None or own is None or len(hosts) != 1 or len(own) != 1:
        return False
    return _line_apart(own[0], hosts[0]) >= 90.0 - SQUARE_CROSSING_DEG


def tees_square(glyph: ResolvedGlyph, junction: Junction) -> bool:
    """Every stroke ending at a tee or branch ends square on a straight
    through stroke (:func:`ends_square`), and at least one does: no limb of
    the junction is relieved."""
    if junction.kind not in TAPERED_JUNCTIONS or junction.kind in SYMMETRIC_JUNCTIONS:
        return False
    by_id = {segment.id: segment for segment in glyph.segments}
    through = _through_edges(glyph, junction)
    ending = [m for m in junction.members
              if m.segment in by_id and by_id[m.segment].parent_edge not in through]
    return bool(ending) and all(ends_square(glyph, junction, m.segment, m.which_end)
                                for m in ending)


def _inflection(stroke: _Stroke) -> float | None:
    """Parameter of the first curvature sign change, if the stroke has one."""
    previous = 0
    for step in range(_SAMPLES + 1):
        u = step / _SAMPLES
        value = stroke.curvature(u)
        sign = 0 if abs(value) < 1e-9 else (1 if value > 0 else -1)
        if sign and previous and sign != previous:
            return u
        if sign:
            previous = sign
    return None


def _spine_waists(strokes: Mapping[str, _Stroke]) -> None:
    """Give every spine its waist: the weight its steepest points carry.

    The rule: under the §7.1 law a stroke is thick where it runs vertical and
    thin where it runs horizontal, and a spine's waist -- the stretch between
    its inflection and the steepest point it reaches on either side -- is a
    main stroke, not a horizontal one: it keeps the weight of those steepest
    points.  On an S or s they are the bowls' sides, where the tangent stands
    vertical, so the whole spine from side to side carries the stem and only
    the crown and base arcs thin by ``contrast``.

    The population says so on both counts (tools/measure_wide.py's spine
    probe, the 78 manifest faces): ``S_spine_over_lc_stem`` reads 0.97 to 1.40
    stems and ``s_spine_over_lc_stem`` 0.90 to 1.62 -- never lighter than a
    stem by more than a tenth, and HEAVIER the more contrasted the face (r
    -0.41 against ``o_contrast_h_over_v``; 1.17 / 1.23 over the 31 faces under
    0.6, 1.09 / 1.12 over the 40 above 0.75) -- while ``S_crown_over_spine``
    tracks the contrast at r 0.96.  The bare law read the waist at its own
    shallow tangent (the centreline crosses at 15 degrees on the grotesque),
    which at ``contrast`` 0.52 drew the spine at 0.61 stems under bowls of
    one: the stress reversed.

    The steepest point is found by walking out of the inflection, on the
    whole PARENT edge (the dollar's bar splits its spine into pieces), while
    ``|sin theta|`` keeps rising.  A spine whose inflection is already its
    steepest point -- the tilde's, which runs out of it towards horizontal
    crest and trough, the brace's, which turns on a vertical run -- has no
    waist, and the law reads it unchanged.
    """
    groups: dict[str, list[_Stroke]] = {}
    for stroke in sorted(strokes.values(), key=lambda item: item.segment.order):
        if stroke.segment.role == "spine":
            groups.setdefault(stroke.segment.parent_edge, []).append(stroke)
    for pieces in groups.values():
        samples: list[tuple[int, float, float, int]] = []   # piece, u, |sin|, sign
        for index, piece in enumerate(pieces):
            for step in range(_SAMPLES + 1):
                u = step / _SAMPLES
                tangent = _tangent(piece.cubics, u)
                value = piece.curvature(u)
                sign = 0 if abs(value) < 1e-9 else (1 if value > 0 else -1)
                samples.append((index, u, abs(tangent[1]), sign))
        turn, previous = None, 0
        for position, (_, _, _, sign) in enumerate(samples):
            if sign and previous and sign != previous:
                turn = position
                break
            if sign:
                previous = sign
        if turn is None:
            continue
        # the sign change is read on the first sample past the inflection, so
        # the inflection lies between it and the sample before: take the
        # shallower of the two
        if turn > 0 and samples[turn - 1][2] < samples[turn][2]:
            turn -= 1
        lo = turn
        while lo > 0 and samples[lo - 1][2] >= samples[lo][2]:
            lo -= 1
        hi = turn
        while hi < len(samples) - 1 and samples[hi + 1][2] >= samples[hi][2]:
            hi += 1
        spans: dict[int, list[tuple[float, float, float]]] = {}
        for first, last, held in ((lo, turn, samples[lo][2]),
                                  (turn, hi, samples[hi][2])):
            if last <= first:
                continue
            for index in range(len(pieces)):
                inside = [samples[k][1] for k in range(first, last + 1)
                          if samples[k][0] == index]
                if inside:
                    spans.setdefault(index, []).append((min(inside), max(inside), held))
        for index, found in spans.items():
            pieces[index].waist = tuple(found)


# ---------------------------------------------------------------------------
# the renderer
# ---------------------------------------------------------------------------

def _renderer_number(glyph: ResolvedGlyph, key: str, default: float) -> float:
    value = glyph.style.renderer_params.get(key)
    return default if value is None else float(value)  # type: ignore[arg-type]


def _attachments(glyph: ResolvedGlyph
                 ) -> dict[tuple[str, str], tuple[Junction, bool]]:
    """``(segment id, which end) -> (junction, is a through member)``."""
    out: dict[tuple[str, str], tuple[Junction, bool]] = {}
    by_id = {segment.id: segment for segment in glyph.segments}
    for junction in glyph.junctions:
        through = _through_edges(glyph, junction)
        for member in junction.members:
            segment = by_id.get(member.segment)
            if segment is None:
                continue
            out[(member.segment, member.which_end)] = (
                junction, segment.parent_edge in through)
    return out


def _dot_width_cap(segment: Segment, cubics: Sequence[Cubic],
                   glyph: ResolvedGlyph) -> float | None:
    """``$dot.width``'s second clause: as wide as the body leaves room for.

    A dot is drawn at ``$dot.width`` of the stem *or* as wide as its own body
    admits, whichever is less.  The room is measured from the member's own
    centreline: twice the smaller of the two clearances to the body limits, so
    the mark stays centred on the axis its description put it on.  Returns
    ``None`` for every role but ``tittle``, so nothing else in the corpus can
    reach it.
    """
    if segment.role != "tittle":
        return None
    xs = [point[0] for cubic in cubics for point in cubic]
    room = min(min(xs) - float(glyph.frame.body_left),
               float(glyph.frame.body_right) - max(xs))
    return max(2.0 * room, 0.0)


def _build_strokes(glyph: ResolvedGlyph) -> dict[str, _Stroke]:
    """Every segment with weight, junction taper, cusp and overshoot applied."""
    law = _weight_law(glyph)
    stem = float(glyph.style.stem_width)
    attachments = _attachments(glyph)
    spine_params = glyph.style.params.get("spine", {})
    cusped = str(spine_params.get("cusp", "smooth")) == "cusped"
    cusp_pinch = _renderer_number(glyph, "cusp_pinch", CUSP_PINCH)
    cusp_extent = _renderer_number(glyph, "cusp_extent", CUSP_EXTENT_STEMS) * stem

    strokes: dict[str, _Stroke] = {}
    for segment in glyph.segments:
        if not segment.centerline:
            continue
        cubics = _without_degenerate(segment.centerline)
        table, length = _arc_table(cubics)

        reliefs: list[tuple[bool, float, float]] = []
        for which_end in ("start", "end"):
            found = attachments.get((segment.id, which_end))
            if found is None:
                continue
            junction, is_through = found
            if junction.kind not in TAPERED_JUNCTIONS:
                continue
            if is_through and (junction.kind not in SYMMETRIC_JUNCTIONS
                               or crosses_square(glyph, junction)):
                continue
            if not is_through and ends_square(glyph, junction, segment.id, which_end):
                continue
            if _is_entry(glyph, segment, junction):
                continue
            amount = float(junction.style.get("taper", 0.0))
            extent = float(junction.style.get("taper_extent", 0.0)) * stem
            if amount > 0.0 and extent > 0.0:
                reliefs.append((which_end == "start", amount, extent))

        # A dot's width is not a property of the stroke that draws it, and
        # it is not `$dot.width`
        # either -- it is `$dot.width` in LOWERCASE stems, expressed against
        # this glyph's own stem, which in a cap-framed host is `cap_stem`.  The
        # resolver resolves that into the segment's style slice; this
        # renderer reads the answer and does not re-derive it.
        stroke_law = law if segment.role != "tittle" else dataclasses.replace(
            law, dot_width=float(segment.style["width"]))
        stroke = _Stroke(
            segment=segment,
            cubics=cubics,
            law=stroke_law,
            arc=table,
            length=length,
            closed=segment.start is None and segment.end is None
            and math.dist(cubics[0][0], cubics[-1][3]) <= 1e-6,
            reliefs=tuple(reliefs),
            width_cap=_dot_width_cap(segment, cubics, glyph),
            # a spine's turns are its own row's (`s_spine_exponent`, through
            # `$spine.tension`), not a counter's: the disc rounds no spine
            white_radius=0.0 if segment.role == "spine" else _renderer_number(
                glyph, "counter_radius", COUNTER_RADIUS_STEMS) * stem,
            nick=NICK_STEMS * stem,
        )
        if segment.seat is not None:
            # leaves a dot from inside it: the law, scaled to the width the
            # seat states where it leaves (DESCRIPTION-SPEC §3.3)
            at_start, width = segment.seat
            own = stroke.nominal(0.0 if at_start else 1.0)
            if own > 0.0:
                stroke.seat_scale = width / own
        if cusped and segment.role == "spine":
            found = _inflection(stroke)
            if found is not None:
                stroke.cusp = ((stroke.walked(found), cusp_pinch, cusp_extent),)
        strokes[segment.id] = stroke
    _spine_waists(strokes)
    _apply_overshoot(glyph, strokes)
    _bowl_entries(glyph, strokes, attachments)
    _relief_sides(glyph, strokes, attachments)
    _shoulder_ramps(glyph, strokes)
    _tangent_weights(glyph, strokes)
    for stroke in strokes.values():
        stroke.sealed = True
    _glyph_ink(strokes)
    return strokes


def _glyph_ink(strokes: Mapping[str, _Stroke]) -> None:
    """Give the glyph's strokes their shared ink (:class:`_GlyphInk`), as
    they stand now that they are built, and drop any disc read before it."""
    if all(stroke.white_radius <= 0.0 for stroke in strokes.values()):
        return
    ink = _GlyphInk(strokes)
    for stroke in strokes.values():
        stroke.ink = ink
        stroke.roundings.clear()        # read again, against the ink
        stroke.frame_samples = None     # read again, on the built stroke


class _GlyphInk:
    """Every stroke's edges and centreline, sampled, for the counter's disc
    to read (:meth:`_Stroke._disc_is_white`): read as the strokes stood when
    they were built, but only once a disc is first tested -- most glyphs
    hold no stretch tight enough to ask.  The widths a renderer sets on a
    stroke after it is built (a ball's swell, a cut end's swell, a counter's
    regulation) are set aside while the ink is sampled."""

    def __init__(self, strokes: Mapping[str, _Stroke]) -> None:
        self.strokes = tuple(strokes.values())
        self.built = tuple((dict(stroke.swells), dict(stroke.cut_swells),
                            stroke.insets) for stroke in self.strokes)
        self.arrays: tuple | None = None

    def read(self) -> tuple:
        if self.arrays is None:
            self.arrays = self._sample()
        return self.arrays

    def _sample(self) -> tuple:
        edges: list[Point] = []
        owners: list[tuple[float, float, float]] = []
        centres: list[Point] = []
        halves: list[float] = []
        step = _ROUNDING_SAMPLES // _INK_SAMPLES
        for stroke, (swells, cut_swells, insets) in zip(self.strokes, self.built):
            later = (stroke.swells, stroke.cut_swells, stroke.insets)
            stroke.swells, stroke.cut_swells, stroke.insets = swells, cut_swells, insets
            try:
                frame_centres, frame_normals = stroke._frame()
                for k in range(_INK_SAMPLES + 1):
                    u = k / _INK_SAMPLES
                    centre = frame_centres[k * step]
                    normal = frame_normals[k * step]
                    left = stroke.half(u, "left")
                    right = stroke.half(u, "right")
                    edges.append(geom.shift(centre, normal, left))
                    owners.append((id(stroke), 0, u))
                    edges.append(geom.shift(centre, normal, -right))
                    owners.append((id(stroke), 1, u))
                    centres.append(centre)
                    halves.append(min(left, right))
            finally:
                stroke.swells, stroke.cut_swells, stroke.insets = later
        return (np.asarray(edges, dtype=float), np.asarray(owners, dtype=float),
                np.asarray(centres, dtype=float), np.asarray(halves, dtype=float))


def _is_entry(glyph: ResolvedGlyph, segment: Segment, junction: Junction) -> bool:
    """A bowl's end at a band junction on its stem: the junction carries the
    bowl's entry (``entry_weight`` in its style, set by the resolver on the
    nodes a ``band(...)`` generates and on no other)."""
    if segment.role != "bowl" or "entry_weight" not in junction.style:
        return False
    hosts = _through_edges(glyph, junction)
    return any(s.parent_edge in hosts and s.role == "stem" for s in glyph.segments)


def _bowl_entries(glyph: ResolvedGlyph, strokes: dict[str, _Stroke],
                  attachments: Mapping[tuple[str, str], tuple[Junction, bool]]
                  ) -> None:
    """**A band bowl enters its stem at its entry weight.**  Where its
    centreline crosses the stem's edge the bowl is ``$bowl.entry_weight``
    stems thick (``b_bowl_entry_weight_over_lc_stem``, read square to its
    course a quarter stem out: 0.60 over the population, against 0.9 on the
    builds that took the junction's relief), held from there into the stem
    and eased back to its own weight over ``$bowl.entry_reach`` stems of arc
    (the population's fitted smoothstep ease, 2.5 in the grotesque class).
    It replaces the junction relief at that end: the relief is the
    renderer's guess at a joint's ink, the entry is the population's
    reading.  A bowl already thinner there keeps its own weight."""
    stem = float(glyph.style.stem_width)
    for sid, stroke in strokes.items():
        for which in ("start", "end"):
            found = attachments.get((sid, which))
            if found is None or found[1] or not _is_entry(glyph, stroke.segment, found[0]):
                continue
            hosts = [h for h in _host_strokes(found[0], strokes, glyph, stroke)
                     if h.segment.role == "stem"]
            # a stem piece of no length (between a band's two nodes seated
            # at one point) has no direction to read an edge from
            hosts = [h for h in hosts if h.length > _COINCIDENT] or hosts
            # each host sample's point is placed once: the bisection below
            # asks about the same samples some forty times
            samples = [(h, step / _SAMPLES, _point(h.cubics, step / _SAMPLES))
                       for h in hosts for step in range(_SAMPLES + 1)]
            cross = 0.0
            def gap(u):
                c = stroke.centre(u)
                host, hu, at = min(samples, key=lambda hs: math.dist(hs[2], c))
                return math.dist(at, c) - 0.5 * host.nominal(hu), host, hu
            prev = 0.0 if which == "start" else 1.0
            uc = None
            for step in range(1, _SAMPLES + 1):
                u = step / _SAMPLES if which == "start" else 1.0 - step / _SAMPLES
                if gap(u)[0] >= 0.0:
                    lo, hi = prev, u
                    for _ in range(30):
                        mid = 0.5 * (lo + hi)
                        if gap(mid)[0] >= 0.0:
                            hi = mid
                        else:
                            lo = mid
                    uc = hi
                    break
                prev = u
            if uc is not None:
                walked = stroke.walked(uc)
                cross = walked if which == "start" else stroke.length - walked
                _g, host, hu = gap(uc)
                stroke.blends[which] = (uc, _point(host.cubics, hu), host.direction(hu),
                                        0.5 * host.nominal(hu),
                                        tuple(point for h in hosts for cubic in h.cubics
                                              for point in (cubic[0], cubic[3])))
            junction = found[0]
            stroke.entries[which] = (cross,
                                     float(junction.style["entry_weight"]) * stem,
                                     float(junction.style["entry_reach"]) * stem)
            stroke.inner = _entry_inner_side(stroke)


def _continues(junction: Junction) -> bool:
    """Whether a degree-2 junction is one stroke CONTINUING another.

    A ``tangent`` junction is, by its kind.  So is any other degree-2 join
    whose two members leave the node in opposite directions -- a straight
    line through it, to within :data:`_MITER_MIN_SECTOR_DEG`, the angle under
    which :func:`_junction_patches` already reads a sector as no corner at
    all: the double-storey a's ``joint`` where its hook rises straight out of
    its stem (90 against -90 degrees).  A corner the description declares
    and the geometry does not turn is a continuation, and two weights there
    are a step in both rails -- the hook was drawn 3 units wider than its
    stem at the join, a nick the population does not draw
    (`a_outline_nick_over_lc_stem`).
    """
    if len(junction.members) != 2:
        return False
    if junction.kind == "tangent":
        return True
    a, b = junction.members
    return abs(((a.tangent_deg - b.tangent_deg) % 360.0) - 180.0) \
        <= _MITER_MIN_SECTOR_DEG


def _tangent_weights(glyph: ResolvedGlyph, strokes: dict[str, _Stroke]) -> None:
    """**At a degree-2 junction where one stroke continues another**
    (:func:`_continues`) **the curved member arrives at the
    straight member's weight**, as the resolver makes it arrive in the
    straight member's direction (``resolver.resolve._blend_tangents``): the
    difference the weight law makes between the two at the joint is eased
    out of the curved stroke over its last stretch, its own modulation
    (the law's angle term, its reliefs) kept.

    One tangent and two weights is a step in both rails: two's head is a
    ``bowl`` and its diagonal a ``leg``, and the weight law gives the two
    roles different weights at the same angle -- 86.3 against 83.6 units on
    the neutral grotesque, 90.5 against 80.9 on the slab draft -- which a
    corner hid and a tangent join shows.  The ease runs over one of the
    straight stroke's own widths of arc (:func:`_relief`'s ease, the junction
    reliefs' shape).  Keyed on
    the junction kind and the member forms, as the direction rule is: the
    line dictates because it has no freedom.  A ``tittle`` dictates its
    dot's width: the comma's tail leaves its head's foot at the head's own
    width, so neither flank steps where the two meet (on the slab draft a
    ledge 8 units long at the baseline, a dent in the tail's inner edge and
    a 3-unit step on the outer while the tail started at its own weight).
    Where the law already gives the two the same weight
    at the joint -- J, U, f, g, j and t, a stem flowing into a tail or an
    arch, both vertical there -- there is no step and nothing is eased.
    """
    for junction in glyph.junctions:
        if not _continues(junction):
            continue
        a, b = junction.members
        for curved, straight in ((a, b), (b, a)):
            arc = strokes.get(curved.segment)
            line = strokes.get(straight.segment)
            if arc is None or line is None:
                continue
            if arc.segment.form == "line" or line.segment.form != "line":
                continue
            if arc.segment.seat is not None or line.segment.seat is not None:
                # a stroke seated inside a dot states its own width where it
                # leaves, and the dot dictates nothing (DESCRIPTION-SPEC §3.3)
                continue
            if line.length <= 1e-6:
                # a piece of no length (a band node standing at the stem's
                # tangent end, DESCRIPTION-SPEC §3.3) has no direction and
                # no weight of its own to impose
                continue
            at = 1.0 if straight.which_end == "end" else 0.0
            own = 1.0 if curved.which_end == "end" else 0.0
            step = line.nominal(at) - arc.nominal(own)
            if step == 0.0:
                continue
            arc.continues[curved.which_end] = (step, line.nominal(at))


def _shoulder_ramps(glyph: ResolvedGlyph, strokes: dict[str, _Stroke]) -> None:
    """Give every shoulder stroke its ramp frame, per PARENT edge.

    An end that is a HOOK has no far stem and no down-stroke to ramp to: the
    arch keeps the crown's weight to its tip.  A free terminal is a hook when
    it stays on the CROWN'S HALF of the glyph -- nearer the crown's height
    than the glyph's opposite extreme (its skeleton's lowest point under a
    crown at the top, its highest over a crown at the bottom) -- since a
    stroke that has not come half way down from its crown has not descended
    to a foot: the r's arm, the f's and the double-storey a's hooks.  The
    n's arch ends at a free terminal too, its foot on the baseline past the
    straight descent, and the u's at its left top under a bottom crown;
    those ends are the ramp's full end.  (The rule first read "nearer the
    crown than the arch's other end", which the a failed: its hook curls
    down past the height where its shoulder leaves the stem -- 376 against
    388 on the neutral grotesque -- and took the n's springing weight,
    0.41 stems, reading `a_hook_terminal_swell_over_lc_stem` 0.53 against
    the population's 0.58 to 1.33.)  The population's r could not say what
    its tip weighs (its columns read the terminal's cut), so the hook is the
    structural reading and not a row.
    """
    terminal_nodes = {terminal.id for terminal in glyph.terminals}
    skeleton_ys = [point[1] for stroke in strokes.values() for cubic in stroke.cubics
                   for point in (cubic[0], cubic[3])]
    groups: dict[str, list[_Stroke]] = {}
    for stroke in sorted(strokes.values(), key=lambda item: item.segment.order):
        if stroke.segment.role == "shoulder":
            groups.setdefault(stroke.segment.parent_edge, []).append(stroke)
    for pieces in groups.values():
        first, last = pieces[0].cubics[0], pieces[-1].cubics[-1]
        x0, x1 = first[0][0], last[3][0]
        start_dir = cubic_tangent(first, 0.0)
        end_dir = cubic_tangent(last, 1.0)
        # The ramp is the pen's, not the description's: read LEFT TO RIGHT --
        # writing order -- an arch's thin end is the one where the stroke
        # travels upward (the n's springing, the u's rise into its right
        # stem: `u_arch_weight_at_descent_over_lc_stem` 0.54 against its
        # left side's 0.96).  A description may draw the u from either
        # stem; the ramp does not change with it.
        ys = [point[1] for piece in pieces for cubic in piece.cubics for point in (cubic[0], cubic[3])]
        y_start, y_end = first[0][1], last[3][1]
        crown_y = max(ys) if max(ys) - max(y_start, y_end) >= min(y_start, y_end) - min(ys) else min(ys)
        crown_on_top = crown_y == max(ys)
        far_y = min(skeleton_ys) if crown_on_top else max(skeleton_ys)
        half_way = 0.5 * (crown_y + far_y)
        start_free = pieces[0].segment.start in terminal_nodes \
            and (y_start > half_way) == crown_on_top
        end_free = pieces[-1].segment.end in terminal_nodes \
            and (y_end > half_way) == crown_on_top
        left_free, right_free = start_free, end_free
        if x1 < x0:
            x0, x1 = x1, x0
            start_dir, end_dir = (-end_dir[0], -end_dir[1]), (-start_dir[0], -start_dir[1])
            left_free, right_free = right_free, left_free
        frame = (x0, x1, start_dir[1] >= 0.0, end_dir[1] >= 0.0, left_free, right_free)
        start_weight = _continued_weight(glyph, strokes, pieces[0], "start")
        end_weight = _continued_weight(glyph, strokes, pieces[-1], "end")
        weights = ((start_weight, end_weight) if x1 >= x0 and
                   first[0][0] <= last[3][0] else (end_weight, start_weight))
        for piece in pieces:
            piece.across = frame
            piece.across_weights = weights


def _continued_weight(glyph: ResolvedGlyph, strokes: dict[str, _Stroke],
                      piece: _Stroke, which: str) -> float | None:
    """The weight, in stems, of the stroke a shoulder CONTINUES at one end, or
    ``None``.  A shoulder whose end continues (:func:`_continues`) a
    stroke of another parent edge (the f's hook out of its stem) carries that
    stroke on; its ramp end is that stroke's own nominal weight there, so the
    width does not jump at the join."""
    node = piece.segment.start if which == "start" else piece.segment.end
    junction = next((j for j in glyph.junctions if j.id == node), None)
    if junction is None or not _continues(junction):
        return None
    for member in junction.members:
        other = strokes.get(member.segment)
        if other is None or other.segment.parent_edge == piece.segment.parent_edge:
            continue
        u = 1.0 if member.which_end == "end" else 0.0
        return other.nominal(u) / float(other.law.stem)
    return None


def _relief_sides(glyph: ResolvedGlyph, strokes: dict[str, _Stroke],
                  attachments: Mapping[tuple[str, str], tuple[Junction, bool]]
                  ) -> None:
    """Which rail of an attaching member faces its host, and how it arrives.

    Two readings per relieved member end, both of the host's centreline near
    the node and nothing else.  The **seat**: a member whose direction is
    within :data:`_SHALLOW_SINE` of the host's records the host's tangent,
    and its cap is carried onto the host's cross-section
    (:func:`_seat_on_host`).  The **side**, read for seated arrivals only:
    the host's centreline between :data:`_SIDE_REACH` stems of its nearest
    point, projected on the member's normal at its end; the share of it on
    each side is the share of the relief that rail takes.  A loop left by an
    arc along it reads all on the side the loop curves to, so the arc thins
    where its ink doubles the loop's and its outer rail stays the loop's own
    curve; an arch springing up its stem reads about 0.7 / 0.3.  A member
    that crosses its host keeps the symmetric relief.
    """
    stem = float(glyph.style.stem_width)
    for sid, stroke in strokes.items():
        for which in ("start", "end"):
            found = attachments.get((sid, which))
            if found is None:
                continue
            junction, is_through = found
            if is_through or junction.kind not in ("branch", "tee", "tangent"):
                continue
            seat = _host_tangent_at(stroke, which, junction, strokes, glyph)
            if seat is None:
                continue
            travel = stroke.direction(0.0 if which == "start" else 1.0)
            if abs(travel[0] * seat[1] - travel[1] * seat[0]) < _SHALLOW_SINE:
                stroke.host_seats[which] = seat
        # The side is read only for a seated arrival.  Where a member crosses
        # its host -- a bowl on a stem, a bar through a stem -- both rails
        # face the host's ink alike and the symmetric relief is the one the
        # junction-density row was bound on; reading a side there would let
        # a short host arm tilt the relief for no reason the population
        # states (it moved the plus and the number sign).
        sides: list[tuple[float, float]] = []
        for from_start, _amount, _extent in stroke.reliefs:
            which = "start" if from_start else "end"
            junction, _through = attachments[(sid, which)]
            if which in stroke.host_seats:
                sides.append(_host_side(stroke, which, junction, strokes, glyph, stem))
            else:
                sides.append((0.5, 0.5))
        stroke.relief_sides = tuple(sides)


def _host_strokes(junction: Junction, strokes: Mapping[str, _Stroke],
                  glyph: ResolvedGlyph, member: _Stroke) -> list[_Stroke]:
    hosts = _through_edges(glyph, junction)
    return [stroke for stroke in strokes.values()
            if stroke.segment.parent_edge in hosts and stroke is not member]


def _host_side(stroke: _Stroke, which: str, junction: Junction,
               strokes: Mapping[str, _Stroke], glyph: ResolvedGlyph, stem: float
               ) -> tuple[float, float]:
    u = 0.0 if which == "start" else 1.0
    node = stroke.centre(u)
    normal = geom.left_normal(stroke.direction(u))
    positive = negative = 0.0
    for host in _host_strokes(junction, strokes, glyph, stroke):
        points = [_point(host.cubics, step / _SAMPLES) for step in range(_SAMPLES + 1)]
        # offsets are read from the host's own nearest point, not the node:
        # a member seated on the host's RAIL has the whole host half a
        # weight to one side of its node, which is the seat and not a side
        foot = min(points, key=lambda point: math.dist(point, node))
        for point in points:
            distance = math.dist(point, foot) / stem
            if _SIDE_REACH[0] <= distance <= _SIDE_REACH[1]:
                offset = ((point[0] - foot[0]) * normal[0]
                          + (point[1] - foot[1]) * normal[1])
                positive += max(offset, 0.0)
                negative += max(-offset, 0.0)
    if positive + negative <= 0.0:
        return (0.5, 0.5)
    left = positive / (positive + negative)
    return (left, 1.0 - left)


def _host_tangent_at(stroke: _Stroke, which: str, junction: Junction,
                     strokes: Mapping[str, _Stroke], glyph: ResolvedGlyph
                     ) -> Point | None:
    """The host's unit tangent where its centreline passes nearest the node."""
    node = stroke.centre(0.0 if which == "start" else 1.0)
    best: tuple[float, _Stroke, float] | None = None
    for host in _host_strokes(junction, strokes, glyph, stroke):
        for step in range(_SAMPLES + 1):
            u = step / _SAMPLES
            distance = math.dist(_point(host.cubics, u), node)
            if best is None or distance < best[0]:
                best = (distance, host, u)
    if best is None:
        return None
    return best[1].direction(best[2])


def _apply_overshoot(glyph: ResolvedGlyph, strokes: dict[str, _Stroke]) -> None:
    """Give every stroke its overshoot runs, computed per **parent edge**.

    The resolver splits an edge at its through-nodes, so o's bowl is one
    segment but binocular g's eye is two.  A round extreme belongs to the
    *edge*, not to whichever piece happens to contain it: computing the runs
    per segment lets two pieces of one curve disagree about the displacement at
    the node they share, which opens a hairline slit there (found on binocular
    g's eye at its ear).  So the pieces are re-joined, the runs are found once
    on the whole edge, and each run is then cut back into per-piece parameter
    ranges.
    """
    groups: dict[str, list[_Stroke]] = {}
    # `strokes` is built by walking `glyph.segments`, which the resolver
    # emits in declaration order with a split edge's pieces adjacent and in
    # path order, so `Segment.order` is that path order.  Sorting the ids on
    # their `#N` suffix instead would order contours by NAME.
    for stroke in sorted(strokes.values(), key=lambda item: item.segment.order):
        groups.setdefault(stroke.segment.parent_edge, []).append(stroke)
    for pieces in groups.values():
        joined: list[Cubic] = []
        spans: list[tuple[int, int]] = []
        for piece in pieces:
            spans.append((len(joined), len(piece.cubics)))
            joined.extend(piece.cubics)
        total = len(joined)
        if not total:
            continue

        def half(u: float, pieces=pieces, spans=spans, total=total) -> float:
            position = min(max(u, 0.0), 1.0) * total
            index = min(int(position), total - 1)
            for piece, (offset, count) in zip(pieces, spans):
                if offset <= index < offset + count:
                    local = (index - offset + (position - index)) / count
                    return 0.5 * piece.nominal(local) * piece.scale(local)
            return 0.5 * pieces[-1].nominal(1.0)

        closed = math.dist(joined[0][0], joined[-1][3]) <= 1e-6
        runs = _overshoot_runs(tuple(joined), half, glyph.frame,
                               pieces[0].segment.form, closed)
        for piece, (offset, count) in zip(pieces, spans):
            lo, hi = offset / total, (offset + count) / total
            local: list[_Run] = []
            for run in runs:
                a, b = max(run.u0, lo), min(run.u1, hi)
                if b - a <= 1e-9:
                    continue
                local.append(_Run((a * total - offset) / count,
                                  (b * total - offset) / count, run.amount))
            piece.runs = tuple(local)


def _substantial(contours: Sequence[Contour]) -> tuple[Contour, ...]:
    """Drop contours with no meaningful area.

    A boolean union is entitled to leave a sliver where two rails cross at a
    very shallow angle (observed at a's bowl foot, area 0.003 units²).  It is
    not ink, and every downstream pass — hygiene's own direction and sanity
    passes included — is entitled to assume a contour has an inside.
    """
    return tuple(contour for contour in contours
                 if contour and abs(geom.signed_area(contour)) >= _MIN_AREA)


def _polygon_area(points: Sequence[Point]) -> float:
    total = 0.0
    for index, point in enumerate(points):
        following = points[(index + 1) % len(points)]
        total += point[0] * following[1] - following[0] * point[1]
    return 0.5 * total


def counter_walk(counter: Counter, strokes: Mapping[str, _Stroke],
                 samples: int = 64) -> list[Point]:
    """The counter's rendered boundary, sampled along the rails that line it."""
    walk: list[Point] = []
    for span in counter.boundary:
        stroke = strokes.get(span.segment)
        if stroke is None:
            continue
        for step in range(samples + 1):
            u = span.t0 + (span.t1 - span.t0) * (step / samples)
            walk.append(stroke.rail_point(u, span.side))
    return walk


def _regulate_counters(glyph: ResolvedGlyph, strokes: Mapping[str, _Stroke]
                       ) -> None:
    """Move counter-facing rails toward ``counters["area"] × nominal`` (§7.3).

    The displacement is uniform along each bounding span and capped at
    ``counters["tolerance"]`` × the local weight, so an unreachable target
    yields the closest legal counter rather than a distorted letter.  With the
    genome's ``area: 1.0`` the target *is* the nominal area and every
    displacement is exactly zero — the renderer does not invent an opinion the
    genome did not state.  Outer rails never move: only the side of each
    :class:`~phene_type.model.resolved.BoundarySpan` that faces the counter.
    """
    target_ratio = float(glyph.style.counters.get("area", 1.0))
    tolerance = float(glyph.style.counters.get("tolerance", 0.0))
    if tolerance <= 0.0 or abs(target_ratio - 1.0) < 1e-12:
        return
    for counter in glyph.counters:
        if counter.type != "closed":
            continue
        walk = counter_walk(counter, strokes)
        if len(walk) < 3:
            continue
        area = abs(_polygon_area(walk))
        perimeter = sum(math.dist(walk[i], walk[(i + 1) % len(walk)])
                        for i in range(len(walk)))
        if area <= 0.0 or perimeter <= 0.0:
            continue
        # dA ~ perimeter x normal displacement, to first order
        shift = (target_ratio * area - area) / perimeter
        for span in counter.boundary:
            stroke = strokes.get(span.segment)
            if stroke is None:
                continue
            limit = tolerance * stroke.nominal(0.5 * (span.t0 + span.t1))
            delta = min(max(shift, -limit), limit)
            if abs(delta) < 1e-9:
                continue
            lo, hi = min(span.t0, span.t1), max(span.t0, span.t1)
            stroke.insets = stroke.insets + ((span.side, lo, hi, delta),)


def _cubic_axis_range(cubic: CubicSegment, axis: int) -> tuple[float, float]:
    """The true ``(min, max)`` of one cubic along ``axis`` — its ink, not hull.

    The extrema of a cubic Bezier are its two endpoints plus whichever roots of
    the derivative — a quadratic — fall inside ``[0, 1]``.  A control point can
    sit well outside all of them, which is why the control polygon is only ever
    a bound and never a measurement.
    """
    p0, p1, p2, p3 = (point[axis] for point in cubic)
    lo, hi = min(p0, p3), max(p0, p3)
    a = -p0 + 3.0 * p1 - 3.0 * p2 + p3
    b = 2.0 * (p0 - 2.0 * p1 + p2)
    c = p1 - p0
    roots: tuple[float, ...]
    if abs(a) < 1e-12:
        roots = () if abs(b) < 1e-12 else (-c / b,)
    else:
        discriminant = b * b - 4.0 * a * c
        if discriminant < 0.0:
            roots = ()
        else:
            root = math.sqrt(discriminant)
            roots = ((-b + root) / (2.0 * a), (-b - root) / (2.0 * a))
    for t in roots:
        if 0.0 < t < 1.0:
            s = 1.0 - t
            value = (s * s * s * p0 + 3.0 * s * s * t * p1
                     + 3.0 * s * t * t * p2 + t * t * t * p3)
            lo, hi = min(lo, value), max(hi, value)
    return lo, hi


def _clamp_to_body(contours: Sequence[Contour], frame: Frame
                   ) -> tuple[Contour, ...]:
    """Trim ink to the body box's two vertical limits (ARCHITECTURE §7.3).

    §7.3's frame obligation is normative: *all* ink lies within the body box,
    the only stated exceptions being vertical (round overshoot, terminal styles
    that extend past their node).  Nominal ink obeys that by construction — the
    corpus validator refuses a description that places it outside, and the
    resolver insets every frame-touching centerline by half its role's weight.
    **Joinery** does not: a miter at a corner whose node sits on a frame limit
    reaches out along the bisector, past the limit, by as much as the miter
    limit allows (measured on the digit four, whose crossbar/diagonal corner is
    authored at ink-left: the miter ran 36 units outside the body box).

    Clamping is the general answer rather than a special miter rule because the
    obligation is stated about ink, not about miters: any construction that
    reaches past a vertical body limit is over-reaching, and the limit is where
    the references put the face — a horizontal limit is a *flat* boundary in
    every grotesque, so a truncated corner there is the correct letterform, not
    a compromise.  Vertical limits are untouched: overshoot legitimately
    exceeds them, and §7.3 says so.

    This is frame geometry, not letter geometry: it reads two numbers off the
    frame.

    **The escape test reads the INK, not the control polygon.**  §7.3's
    obligation is stated about ink and a cubic's off-curve points are not ink;
    testing the control hull makes the clamp fire on glyphs whose ink is
    comfortably inside, and firing it is not free — a boolean intersect against
    a box re-cuts every contour, including the sub-unit slivers a union leaves
    behind, and those are exactly the inputs a boolean is least reliable on.
    :func:`_cubic_axis_range` gives each piece its own extrema, so the test is
    exact and the clamp runs only where ink really is outside.
    """
    from phene_type import hygiene

    if not contours:
        return tuple(contours)
    left, right = float(frame.body_left), float(frame.body_right)
    reach = [_cubic_axis_range(cubic, 0) for contour in contours
             for cubic in contour]
    if min(lo for lo, _ in reach) >= left - _BODY_SLACK \
            and max(hi for _, hi in reach) <= right + _BODY_SLACK:
        return tuple(contours)
    ys = [point[1] for contour in contours for cubic in contour
          for point in cubic]
    span = max(ys) - min(ys) + 1.0
    corners = ((left, min(ys) - span), (right, min(ys) - span),
               (right, max(ys) + span), (left, max(ys) + span))
    box = geom.orient_ccw(tuple(
        geom.line_cubic(corners[i], corners[(i + 1) % len(corners)])
        for i in range(len(corners))))
    return geom.canonical_order(_substantial(hygiene.normalize_directions(
        hygiene.intersect(geom.canonical_order(contours), (box,)))))


def render(glyph: ResolvedGlyph, *, tolerance: float = DEFAULT_TOLERANCE,
           band: Sequence[float] = DEFAULT_BAND) -> RenderedGlyph:
    """Render one resolved glyph by two-sided construction."""
    from phene_type import hygiene

    strokes = _build_strokes(glyph)
    _regulate_counters(glyph, strokes)

    terminals: dict[tuple[str, str], Terminal] = {
        (terminal.segment, terminal.which_end): terminal
        for terminal in glyph.terminals
    }
    contours: list[Contour] = []
    #: teardrops are a terminal style that reaches past its node, which the
    #: frame obligation exempts as it exempts a serif's slab (§7.3 (b)): they
    #: join the ink AFTER the body clamp
    balls: list[Contour] = []
    unwelded = seated_inside(glyph)
    for segment in glyph.segments:
        stroke = strokes.get(segment.id)
        if stroke is None:
            continue
        start_terminal = terminals.get((segment.id, "start"))
        end_terminal = terminals.get((segment.id, "end"))
        if _dot_is_round(segment):
            # §4.1's alternate form of the dot device.  It replaces the stroked
            # rails outright rather than modifying them: a round dot has no
            # rails and no butt caps, it is one closed boundary (plus, at a
            # welded end, the rail rectangle that keeps the weld full width).
            contours.extend(_round_dot_contours(
                stroke,
                start_terminal is not None or (segment.id, "start") in unwelded,
                end_terminal is not None or (segment.id, "end") in unwelded))
            continue
        if stroke.closed and start_terminal is None and end_terminal is None \
                and _loop_is_solid(stroke):
            # Smaller than its own weight: there is no inner boundary to draw.
            contours.append(_solid_loop_contour(stroke, tolerance))
            continue
        if stroke.closed and start_terminal is None and end_terminal is None:
            # A closed centerline stroked in one piece would be an annulus,
            # whose two contours only union correctly if their relative winding
            # is respected; two half-strokes union into exactly the same ring
            # and keep every emitted contour simple (the monoline finding).
            spans = ((0.0, 0.5), (0.5, 1.0))
        else:
            spans = ((0.0, 1.0),)
        # under a drawn ball the stroke stops at the neck: the ball's hull
        # starts at that very cross-section, and the curled last half stem
        # the contrast law makes heavy would otherwise poke out of the ball
        if spans == ((0.0, 1.0),):
            ball_start = teardrop_drawn(stroke, 0.0, start_terminal)
            ball_end = teardrop_drawn(stroke, 1.0, end_terminal)
            lo = _set_swell(stroke, 0.0, start_terminal, ball_set_back(
                glyph, start_terminal)) if ball_start else 0.0
            hi = _set_swell(stroke, 1.0, end_terminal, ball_set_back(
                glyph, end_terminal)) if ball_end else 1.0
            # an end that declares a swell and draws no ball is cut at it,
            # where it turns into its cut (:func:`cut_swell_drawn`)
            lc_stem = float(glyph.style.dot_stem or glyph.style.stem_width)
            for terminal, u, ball in ((start_terminal, 0.0, ball_start),
                                      (end_terminal, 1.0, ball_end)):
                if terminal is not None and terminal.swell is not None and not ball \
                        and cut_swell_drawn(stroke, u, lc_stem):
                    _set_cut_swell(stroke, u, terminal, lc_stem)
            if lo < hi:
                spans = ((lo, hi),)
            # the swelled end itself reaches past its node, which the frame
            # obligation exempts as it exempts a serif's slab (§7.3 (b)): it
            # joins the ink after the body clamp
            # a ball set back from its end closes the stroke across its
            # centre, where its round cap and its disc stand
            if ball_start:
                balls.append(_stroke_contour(stroke, stroke.swells["start"][5],
                                             lo, start_terminal, None, tolerance))
                balls.append(_ball_disc(stroke, 0.0, start_terminal))
            if ball_end:
                balls.append(_stroke_contour(stroke, hi, stroke.swells["end"][5],
                                             None, end_terminal, tolerance))
                balls.append(_ball_disc(stroke, 1.0, end_terminal))
        for u0, u1 in spans:
            contour = _stroke_contour(
                stroke, u0, u1,
                start_terminal if u0 == 0.0 else None,
                end_terminal if u1 == 1.0 else None, tolerance)
            trims = _cut_trims(
                stroke, start_terminal if u0 == 0.0 else None,
                end_terminal if u1 == 1.0 else None)
            if trims:
                pieces: tuple[Contour, ...] = (contour,)
                for trim in trims:
                    pieces = hygiene.difference(pieces, (trim,))
                    if not pieces:
                        break
                contours.extend(pieces)
            else:
                contours.append(contour)

    contours.extend(_junction_patches(glyph, strokes))

    stem = float(glyph.style.stem_width)
    fillet = _renderer_number(glyph, "fillet", FILLET_STEMS)
    radius = fillet * stem
    reach = _renderer_number(glyph, "fillet_reach", FILLET_REACH_STEMS) * stem
    centres = tuple(junction.position for junction in glyph.junctions
                    if junction.kind in FILLETED_JUNCTIONS)
    max_depth = _renderer_number(
        glyph, "fillet_max_depth", fillet * FILLET_MAX_DEPTH_PER_RADIUS) * stem
    # The union's operands are handed over in
    # `geom.canonical_order` -- by bounding box, cubic count, signed area and
    # rotation-canonical point cycle, all of them geometry.  skia resolves
    # near-coincident geometry differently depending on the order its operands
    # arrive in, so without this the union's output is a function of the order
    # this loop happened to build its strokes in, and therefore of how the
    # description is spelled.  With it, **union input order is a function of
    # geometry alone, so no rename and no reorder of a description can change
    # the union's output.**  Emission order still governs which stroke is built
    # when, and the contour ORDER of the finished glyph is the union's.
    merged = hygiene.normalize_directions(
        _substantial(hygiene.union(geom.canonical_order(
            _substantial(contours)))))
    merged = tuple(_fill_nicks(contour, NICK_STEMS * stem, NICK_REACH_STEMS * stem)
                   for contour in merged)
    if centres and radius > 0.0:
        merged = tuple(_fillet_contour(contour, centres, radius, reach, max_depth)
                       for contour in merged)
    frozen = _clamp_to_body(merged, glyph.frame)
    if balls:
        frozen = hygiene.normalize_directions(_substantial(hygiene.union(
            geom.canonical_order(_substantial(tuple(frozen) + tuple(balls))))))
    return RenderedGlyph(
        name=glyph.name,
        contours=frozen,
        advance=float(glyph.frame.body_right - glyph.frame.body_left),
        profiles=from_contours(frozen, glyph.frame, band=band),
    )


class GrotesqueRenderer(Renderer):
    """The two-sided renderer (ARCHITECTURE §7, strategy B)."""

    name = "grotesque"

    def __init__(self, *, tolerance: float = DEFAULT_TOLERANCE,
                 band: Sequence[float] = DEFAULT_BAND) -> None:
        self.tolerance = float(tolerance)
        self.band = (float(band[0]), float(band[1]))

    def render(self, glyph: ResolvedGlyph) -> RenderedGlyph:
        return render(glyph, tolerance=self.tolerance, band=self.band)
