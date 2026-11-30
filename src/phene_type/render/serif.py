"""Strategy C: a serif renderer.

This renderer exists to test one claim: that the descriptions are *style
agnostic* -- that they carry structure and a renderer carries craft -- so that
a renderer with genuinely different craft draws the same 79 characters with no
change upstream.  Nothing in ``corpus/`` moved to make it work.

What it draws
-------------
Everything :mod:`phene_type.render.grotesque` draws, at whatever contrast the
genome asks for, **plus a serif at every terminal whose features call for
one**.  The stroke body is grotesque's two-sided construction, reused rather
than re-derived: the weight law, the rails, the junction reliefs, the terminal
cuts and the fillets are the same machinery, and a serif house differs from a
grotesque house in its genome (contrast, widths, role weights) before it
differs in its renderer.  What is new here is the serif device and the rule
that places it.

Nothing here is keyed to a letter.  Every decision reads a **role**, a
**terminal's own resolved cut plane** and **which metric line the terminal
lands on** -- the same anti-escape-hatch rule ARCHITECTURE §7.3 puts on every
renderer, and ``tests/test_serif.py`` greps this module for glyph names.

The placement rule, in four lines
---------------------------------
1. A serif sits on the terminal's **own cut plane**.  ``Terminal`` carries the
   resolved ``shear_reference`` -- ``horizontal`` or ``vertical`` -- which is
   exactly the plane the resolver already chose by ARCHITECTURE §5.2's
   frame-limit rule.  A serif is a slab lying on that plane, so a diagonal
   landing on the baseline gets a *horizontal* foot, not one square to its own
   leg, without this module knowing that the stroke is a leg of an A.
2. A **horizontal** plane on the baseline or the descender is a **foot**: a
   symmetric slab, bracketed into the stroke on both sides -- **except that a
   wing stops at the rail of another of the letter's own strokes arriving on
   the same line**. The arriving stroke is already the ink there, and the
   bracket that would scoop back up to the flank scoops through the joint
   instead: on the humanist ``u`` that leaves a 285-unit² lens inside an open
   counter. The side is read from where the
   arriving stroke's own centreline lies, so a stroke that merely *ends on* a
   stem does not cut the far wing; where strokes arrive on both sides nothing
   is left to draw and no slab is drawn, which is ``a``'s foot and only ``a``'s.
3. A **horizontal** plane on the x-line or the ascender is a **head**.  For a
   ``stem`` or a ``shoulder`` it is the one-sided sloped wedge the population
   draws -- reaching left by ``head_reach`` and right by essentially nothing
   (``l_head_right_over_lc_stem`` is under a tenth of a stem on all 34 serif
   faces).  For a diagonal (``arm``, ``leg``) it is a symmetric flat head, and
   so it is on the **cap** line for every role: a cap stem's head serif is
   two-sided (``I_head_span_over_cap_stem`` 2.85 cap stems) where a lowercase
   ascender's is not (``l_head_span_over_lc_stem`` 1.92, all of it on one
   side).  **A head's wing stops at an arriving stroke's rail exactly as a
   foot's does** -- the cut is a fact about a slab on a horizontal line, not
   about which line: a diagonal arriving at a cap-height stem top is already
   the ink on its side, and the serif class draws no wing out over it (the
   top band's ink starts 0.35 stems INSIDE the stem's flank, class median
   over 29 faces, where a free cap head reaches 0.90 stems past it).
4. A **vertical** plane is a horizontal stroke's free end and takes an **arm**
   serif: the same slab, turned, whose whole perpendicular extent is
   ``arm_span`` and which is **clipped at any metric line the stroke's own edge
   lies on** -- which is why T's bar ends hang downward only, with no rule
   naming T, and why E's middle arm reaches both ways at half the depth.

5. **Which sites are admitted at all** is the population's slab-site census
   (``tools/measure_slab_sites.py``), read by structure: a DIAGONAL's end on
   a line takes a slab only where its stroke meets a standing stroke (a stem,
   another diagonal or a curve) -- A's, K's and x's feet do, the seven's foot
   under its bar and the free ends of a lone diagonal do not -- and a
   HORIZONTAL arm's free end only where the arm leaves a straight stroke that
   stands within the frame's lines -- E's arms do, a bowl's jaw bar and a
   delimiter's arms off a stem spanning the frame do not.

6. **A jaw** -- a straight stroke whose free end stops, cut level, off every
   metric line as one lip of a counter's mouth: the upright that ends a
   bowl's lower arm in a bar-less G -- takes a slab across its top.
   ``tools/measure_slab_sites.py`` reads ink past the upright's outer flank
   there (``G_jaw_outward_reach_over_cap_stem``, class means: serif 0.667
   cap stems, grotesque 0.004, humanist 0.011), and its ``G_jaw_bar_drawn``
   says which classes draw the upright at all.  Its two wings are the
   census's own reaches, inward (toward the glyph's middle) and outward.
   Measured over the corpus, the rule reaches that upright and nothing else:
   every other straight end cut level off a metric line (t's top, the bars
   of ``!``, ``|`` and the dollar, the plus's upright) bounds no counter.

7. **A head another stroke shares** -- that stroke's centreline leaves the
   stem's own top node -- keeps only its free wing, and only where that wing
   reaches LEFT, the side every head serif reaches: N's left stem keeps its
   left wing, the one's and the four's stems, whose flag and diagonal leave
   to the left, take no slab.  ``tools/measure_slab_sites.py``'s far-wing
   rows (:func:`_shared_from_the_left`).

Every number above is a genome dial with a measured default; the measurements
are `refdata/wide/verdicts.json`'s 13 serif rows over the
72-face population, and each default names its row at the constant.

What it does NOT draw, stated plainly
-------------------------------------
* **Ball, teardrop and flared terminals.**  ARCHITECTURE §5.2 reserves them and
  this renderer implements none: a serif face finishes ``c``, ``e``, ``s``,
  ``a``, ``f``, ``r``, ``y`` and the digits with a ball or a beak, and those
  terminals come out of here as the flat cuts the descriptions ask for.  This
  is the largest single gap between what this renderer draws and what a serif
  face looks like, and it is a *renderer* gap, not a description gap.
* **Serifs on ``bowl``, ``tail``, ``spine``, ``tittle``, ``spur``, ``ear``,
  ``link`` and ``loop`` terminals**, and on any stroke the description gives a
  ``taper:``.  A tapering stroke is one whose width the description itself
  modulates, and a device that adds width at its end contradicts it; that one
  rule is what keeps the serif off the apostrophe, the exclamation's bar and
  the digit one's flag without naming any of them.
* **The stroke-modulation craft of a high-contrast face** -- the pen-angle
  axis, the thinning of a bowl at its 45-degree quarters, the swelling of a
  stem into its bracket.  The §7.1 law with the genome's ``contrast`` is what
  is here.

The body and its serifs are unioned in
:func:`phene_type.render.geom.canonical_order`, the same statement the other
two renderers make: **union input order is a function of geometry alone, so no
rename and no reorder of a description can change the union's output**.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Mapping, Sequence

from phene_type.model.resolved import Frame, ResolvedGlyph, Terminal
from phene_type.render import geom, grotesque
from phene_type.render.base import (
    Contour,
    CubicSegment,
    Point,
    RenderedGlyph,
    Renderer,
)
from phene_type.render.profiles import DEFAULT_BAND, from_contours

__all__ = [
    "ARM_ROLES",
    "DEFAULTS",
    "ONE_SIDED_HEAD_ROLES",
    "SERIF_ROLES",
    "SerifRenderer",
    "render",
]

#: Roles whose terminal takes a serif when its cut plane lies on a **horizontal**
#: metric line.  Read from the corpus's own terminal census: these are the
#: eight sites a serif face finishes with a slab -- 26 stem
#: feet, 17 cap-frame stem heads, 10 x-line stem heads, 6 leg feet, 8 diagonal
#: tops, 4 shoulder feet, 3 diagonal feet, 2 descender feet.  ``bowl``, ``tail``,
#: ``spine``, ``tittle``, ``spur``, ``crossbar``, ``ear``, ``link`` and ``loop``
#: are excluded: those are the terminals a serif face finishes with a ball, a
#: beak or a plain cut, and drawing a slab on them would be worse than drawing
#: the cut the description asks for.
SERIF_ROLES = ("arm", "leg", "shoulder", "stem")
#: Roles whose **head** serif is the one-sided sloped wedge rather than a
#: symmetric slab.  A stem or a shoulder rising to the x-line or the ascender
#: carries the wedge; a diagonal does not, and neither does anything on the cap
#: line (see the module docstring, rule 3).
ONE_SIDED_HEAD_ROLES = ("shoulder", "stem")
#: Roles whose terminal takes a serif when its cut plane is **vertical** -- a
#: horizontal stroke's free end.  ``crossbar`` is admitted only where its own
#: stroke lies on the cap line: T's bar ends carry serifs, and the hyphen's,
#: the en and em dash's, the digit four's bar and f's and t's crossbars do not.
ARM_ROLES = ("arm", "leg")
#: A vertical-cut slab sits square on a HORIZONTAL arm wherever it ends (E's
#: three arms, F's, L's foot, T's bar).  A DIAGONAL arm -- one running off
#: the horizontal by more than the sine of one degree, the frame's own
#: "exactly" for an ``angle: horizontal`` line -- carries one only where its
#: ink reaches a metric line: K's arm at the cap corner does, and the angle
#: brackets' arms (25 degrees), the caret's (58) and the asterisk's spokes
#: (18, 54) do not.  Measured on the serif representative's compare sheets
#: (Phase 8 batches 3 and 6): those marks are drawn plain on every serif
#: face, where this renderer had slabbed each of them and, on the asterisk,
#: closed regions between neighbouring slabs.
_LEVEL_SINE = 0.01745

#: A terminal is "on" a metric line when its cut plane sits within this many
#: font units of it.  One unit is ARCHITECTURE §7.3's own frame tolerance; two
#: allows for the half-unit rounding a resolved inset can carry.
_ON_LINE = 2.0
#: Circle-from-cubics constant: the bracket is a quarter-ellipse.
_K = 0.5522847498307936
#: A serif reaching less than this many font units is not drawn at all.
_MIN_REACH = 1.0
#: Below this |sin| between a stroke and its own cut plane the ink extent along
#: the plane runs away; the stroke is then treated as lying in the plane and
#: takes no serif.  35 degrees is well below any diagonal in the corpus (the
#: shallowest is k's arm at 38.65) and well above zero.
_MIN_PLANE_SINE = 0.5736

#: The dials, in **stems of the glyph's own frame** (``style.stem_width``, which
#: the resolver has already set to the cap stem for a cap-frame glyph), with the
#: bound row each default comes from.  Every one is overridable through
#: ``genome.renderer_params.serif``.
DEFAULTS: Mapping[str, float] = {
    # l_foot_left_over_lc_stem 0.8945 / l_foot_right_over_lc_stem 0.9038
    # (serif class means; the pair's near-equality IS l_foot_asymmetry_over_lc_stem 0.0093)
    "foot_reach": 0.90,
    # l_foot_plateau_over_lc_stem, serif class mean 0.3778
    "foot_plateau": 0.38,
    # l_foot_bracket_over_lc_stem, serif class mean 0.3869
    "foot_bracket": 0.39,
    # l_foot_bracket_slope_deg, serif class mean 38.7081 (subclass medians
    # 70.87 old-style / 21.46 transitional / 11.03 slab) -- the slope at
    # which every bracket, foot, head or arm, meets its stroke's flank
    "bracket_slope_deg": 38.7,
    # l_head_left_over_lc_stem, serif class mean 0.9112
    "head_reach": 0.91,
    # l_head_right_over_lc_stem, serif class mean 0.0084 -- the head serif's
    # far side, which the population says is not there
    "head_back": 0.01,
    # l_head_slope_deg, serif class mean 9.0532 (subclass medians 12.14
    # old-style / 8.54 transitional / 0.00 slab)
    "head_slope_deg": 9.0,
    # l_head_drop_over_lc_stem, serif class mean 0.3770 -- where the head's
    # widest ink sits below the stroke top, not how deep it runs
    "head_drop": 0.38,
    # l_head_plateau_over_lc_stem, serif class mean 0.3568 -- how deep the
    # head's widest ink runs below that height: the head's own slab
    "head_plateau": 0.36,
    # (I_head_span_over_cap_stem 2.8481 - 1) / 2, the two-sided head's reach
    "cap_head_reach": 0.92,
    # T_arm_end_over_cap_stem, serif class mean 1.9596 -- the terminal's whole
    # perpendicular extent, INCLUDING the arm's own thickness, which is why it
    # is a span and not a reach: T's arm has the cap line on its upper edge, so
    # the population's 1.96 is one-sided there and must be halved where an arm
    # is free at both edges.  Applied as a per-side reach instead, E's middle
    # arm's terminal grows into its neighbour's and hygiene reports the
    # enclosed region.
    "arm_span": 1.96,
    # the arm serif's slab depth and bracket, in stems, along its own plane
    "arm_plateau": 0.38,
    "arm_bracket": 0.39,
    # A jaw's slab (rule 6): G_jaw_inward_reach_over_cap_stem and
    # G_jaw_outward_reach_over_cap_stem (tools/measure_slab_sites.py) over the
    # 31 serif faces that draw no bar (inward reach at most 1.5 stems):
    # inward 1.063, outward 0.682 cap stems past the upright's flanks
    "jaw_reach_in": 1.06,
    "jaw_reach_out": 0.68,
}


# ---------------------------------------------------------------------------
# the serif device
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _Site:
    """One terminal resolved into the frame a serif is built in.

    ``node`` is the terminal's own point on its cut plane; ``across`` a unit
    vector **in** that plane; ``into`` the unit normal pointing back along the
    stroke into the ink.  ``left`` / ``right`` are the stroke's own ink
    half-extents measured along ``across``, which is what a slanted stroke
    meeting a horizontal plane presents to it.
    """

    node: Point
    across: Point
    into: Point
    left: float
    right: float


def _line_at(frame: Frame, y: float) -> str | None:
    """Which horizontal metric line this height is on, if any."""
    for name, value in (("baseline", frame.baseline), ("x_height", frame.x_height),
                        ("cap_height", frame.cap_height),
                        ("ascender", frame.ascender),
                        ("descender", frame.descender)):
        if abs(y - value) <= _ON_LINE:
            return name
    return None


def _nearest_line(frame: Frame, y: float, within: float) -> float | None:
    """The horizontal metric line within ``within`` font units of ``y``."""
    best: tuple[float, float] | None = None
    for value in (frame.baseline, frame.x_height, frame.cap_height,
                  frame.ascender, frame.descender):
        distance = abs(y - value)
        if distance <= within and (best is None or distance < best[0]):
            best = (distance, value)
    return None if best is None else best[1]


def _line_site(stroke: "grotesque._Stroke", at_end: bool,
               line_y: float) -> _Site | None:
    """A serif site for a stroke stopping at a horizontal metric line."""
    u = 1.0 if at_end else 0.0
    travel = stroke.direction(u)
    if not at_end:
        travel = (-travel[0], -travel[1])
    sine = abs(travel[1])                # the plane is horizontal
    if sine < _MIN_PLANE_SINE:
        return None
    node = (stroke.centre(u)[0], line_y)
    normal = geom.left_normal(travel)
    half_a = stroke.half(u, "left" if at_end else "right") / sine
    half_b = stroke.half(u, "right" if at_end else "left") / sine
    across = (1.0, 0.0) if normal[0] >= 0.0 else (-1.0, 0.0)
    into = (0.0, 1.0) if travel[1] < 0.0 else (0.0, -1.0)
    return _Site(node=node, across=across, into=into, left=half_a, right=half_b)


def _plane(terminal: Terminal, travel: Point) -> Point | None:
    """The unit direction of the terminal's own resolved cut plane.

    ``geom.cut_direction`` is the shared implementation of ARCHITECTURE §5.2's
    reference rule and is used rather than re-derived, so that a serif always
    lies on exactly the plane the terminal's ink is cut on.
    """
    try:
        return geom.cut_direction(terminal, travel)
    except Exception:                      # an unsupported reference
        return None


def _site(stroke: "grotesque._Stroke", at_end: bool,
          terminal: Terminal) -> _Site | None:
    """Resolve one terminal into a serif site, or ``None`` if it has no plane."""
    u = 1.0 if at_end else 0.0
    travel = stroke.direction(u)
    if not at_end:
        travel = (-travel[0], -travel[1])
    plane = _plane(terminal, travel)
    if plane is None:
        return None
    sine = abs(travel[0] * plane[1] - travel[1] * plane[0])
    if sine < _MIN_PLANE_SINE:
        return None
    node = stroke.centre(u)
    # the two rail half-widths, projected onto the plane
    half_a = stroke.half(u, "left" if at_end else "right") / sine
    half_b = stroke.half(u, "right" if at_end else "left") / sine
    normal = geom.left_normal(travel)
    # ``across`` points the way ``normal`` does; ``half_a`` is that side's
    across = plane if (plane[0] * normal[0] + plane[1] * normal[1]) >= 0.0 \
        else (-plane[0], -plane[1])
    into = (-travel[0], -travel[1])
    # re-orthogonalise ``into`` against the plane: the slab's depth is measured
    # square to its own face, not along a slanted stroke
    dot = into[0] * across[0] + into[1] * across[1]
    into = geom.unit((into[0] - dot * across[0], into[1] - dot * across[1]))
    return _Site(node=node, across=across, into=into, left=half_a, right=half_b)


def _at(site: _Site, across: float, into: float) -> Point:
    """A point in the site's own frame, in font units."""
    return (site.node[0] + site.across[0] * across + site.into[0] * into,
            site.node[1] + site.across[1] * across + site.into[1] * into)


def _bracket(site: _Site, outer: float, inner: float, sink: float,
             plateau: float, bracket: float,
             slope_deg: float = 90.0) -> tuple[CubicSegment, ...]:
    """The concave curve from a slab's top at its tip to the stroke flank.

    It leaves the slab level (continuing the slab's top) and **meets the
    flank at the slope the population's bracket root reads**,
    ``bracket_slope_deg`` (``l_foot_bracket_slope_deg``: a slab face's
    straight wedge meets its stem at about 11 degrees, an old-style
    bracket turns into it nearly tangentially at about 71).  The two
    tangent lines meet at a corner on the slab's top line, and the curve is
    the circle-constant cubic in that corner, bowing toward it: a scoop out
    of the ink, which is what a bracket is.  At 90 degrees the corner is the
    flank's own foot and the curve is the quarter-ellipse tangent to the
    flank; a slope shallower than the bracket's own chord cannot be met
    without an inflection and is drawn as the chord, the straight wedge.
    Drawn tangent at every slope, a bracket rising 0.15 stems over a
    0.9-stem wing turned into the flank on a radius of a few font units --
    the notch the slab draft showed at every slab.  With ``bracket`` zero
    the slab meets the flank at a right angle, the unbracketed slab form.
    """
    start = _at(site, outer, sink + plateau)
    end = _at(site, inner, sink + plateau + bracket)
    run = inner - outer
    if bracket <= 0.0 or abs(run) <= 1e-9:
        return (geom.line_cubic(start, end),)
    chord = math.atan2(bracket, abs(run))
    meet = max(math.radians(slope_deg), chord)
    # the corner the two tangent lines make, on the slab's top line
    back = 0.0 if meet >= 0.5 * math.pi else bracket / math.tan(meet)
    corner = inner - math.copysign(min(back, abs(run)), run)
    c1 = _at(site, outer + (corner - outer) * _K, sink + plateau)
    c2 = _at(site, inner + (corner - inner) * _K,
             sink + plateau + bracket * (1.0 - _K))
    return ((start, c1, c2, end),)


def _slab(site: _Site, reach_a: float, reach_b: float, sink_a: float,
          sink_b: float, plateau: float, bracket: float,
          slope_deg: float = 90.0) -> Contour | None:
    """One serif as a single closed contour spanning the stroke.

    ``a`` is the ``across`` side, ``b`` the other.  The contour runs outer-face
    on the ``a`` side, down the tip, in along the bracket, straight across the
    stroke's interior (which the stroke's own ink covers), out along the other
    bracket, up the other tip, and back across the face.  Hygiene unions it
    with the body, so the crossing chord costs nothing.
    """
    outer_a, outer_b = site.left + reach_a, -(site.right + reach_b)
    pieces: list[CubicSegment] = [
        geom.line_cubic(_at(site, outer_a, sink_a),
                        _at(site, outer_a, sink_a + plateau))]
    pieces.extend(_bracket(site, outer_a, site.left, sink_a, plateau, bracket,
                           slope_deg))
    pieces.append(geom.line_cubic(
        _at(site, site.left, sink_a + plateau + bracket),
        _at(site, -site.right, sink_b + plateau + bracket)))
    pieces.extend(geom.reverse_path(
        _bracket(site, outer_b, -site.right, sink_b, plateau, bracket,
                 slope_deg)))
    pieces.append(geom.line_cubic(_at(site, outer_b, sink_b + plateau),
                                  _at(site, outer_b, sink_b)))
    pieces.append(geom.line_cubic(_at(site, outer_b, sink_b),
                                  _at(site, outer_a, sink_a)))
    contour = geom.close_contour(tuple(pieces))
    if abs(geom.signed_area(contour)) < 1.0:
        return None
    return geom.orient_ccw(contour)


# ---------------------------------------------------------------------------
# the placement rule
# ---------------------------------------------------------------------------

def _number(glyph: ResolvedGlyph, key: str) -> float:
    value = glyph.style.renderer_params.get(key)
    return float(DEFAULTS[key]) if value is None else float(value)


def _clip_at_frame(site: _Site, reach_a: float, reach_b: float,
                   frame: Frame) -> tuple[float, float]:
    """Drop the side of an arm serif that would cross a metric line.

    An arm's serif is symmetric where the arm is free and one-sided where the
    arm's own edge lies on a metric line -- which is ARCHITECTURE §7.3's frame
    obligation doing the work, not a rule about any letter.  T's bar has the
    cap line along its top edge, so its terminal hangs downward; E's middle arm
    has neither edge on a line, so its terminal reaches both ways.
    """
    lines = (frame.baseline, frame.x_height, frame.cap_height, frame.ascender,
             frame.descender)
    edge_a = _at(site, site.left, 0.0)[1]
    edge_b = _at(site, -site.right, 0.0)[1]
    for line in lines:
        if abs(edge_a - line) <= _ON_LINE and edge_a > edge_b:
            reach_a = 0.0
        if abs(edge_b - line) <= _ON_LINE and edge_b > edge_a:
            reach_b = 0.0
        if abs(edge_a - line) <= _ON_LINE and edge_a < edge_b:
            reach_a = 0.0
        if abs(edge_b - line) <= _ON_LINE and edge_b < edge_a:
            reach_b = 0.0
    return reach_a, reach_b


#: Samples per stroke when its ink coverage of a metric line is measured.  The
#: quantity wanted is *where along the line the ink starts*, to about a font
#: unit; a stroke is a handful of cubics and 48 rail trapezoids resolve that on
#: every stroke in the corpus, the shallowest arch included.
_COVER_SAMPLES = 48


def _span_on_line(quad: Sequence[Point], y: float) -> tuple[float, float] | None:
    """The x-interval one rail trapezoid covers on the horizontal line ``y``."""
    crossings: list[float] = []
    count = len(quad)
    for index in range(count):
        (x0, y0), (x1, y1) = quad[index], quad[(index + 1) % count]
        if (y0 - y) * (y1 - y) > 0.0:
            continue                      # both ends on the same side
        if abs(y1 - y0) < 1e-12:
            crossings.extend((x0, x1))    # the edge lies in the line
            continue
        t = (y - y0) / (y1 - y0)
        if -1e-9 <= t <= 1.0 + 1e-9:
            crossings.append(x0 + (x1 - x0) * t)
    if len(crossings) < 2:
        return None
    return (min(crossings), max(crossings))


def _ink_spans(stroke: "grotesque._Stroke", y: float) -> tuple[tuple[float, float], ...]:
    """Where one stroke's own ink crosses the horizontal line ``y``.

    The stroke's two rails, sampled and walked as trapezoids, intersected with
    the line: the result is the set of x-intervals the stroke covers there.  It
    reads the same rails :mod:`grotesque` draws — half-weights, junction
    reliefs and counter insets included — so a stroke that has been thinned at
    a joint is measured thinned.
    """
    spans: list[tuple[float, float]] = []
    previous: tuple[Point, Point] | None = None
    for index in range(_COVER_SAMPLES + 1):
        u = index / _COVER_SAMPLES
        centre = stroke.centre(u)
        normal = geom.left_normal(stroke.direction(u))
        left, right = stroke.half(u, "left"), stroke.half(u, "right")
        rail_a = (centre[0] + normal[0] * left, centre[1] + normal[1] * left)
        rail_b = (centre[0] - normal[0] * right, centre[1] - normal[1] * right)
        if previous is not None:
            span = _span_on_line((previous[0], rail_a, rail_b, previous[1]), y)
            if span is not None:
                spans.append(span)
        previous = (rail_a, rail_b)
    return tuple(spans)


#: Heights sampled across a slab's own depth when the arriving ink is measured.
#: The rail that matters is a curve, and it enters the slab's band somewhere
#: between the metric line and the top of the bracket -- for the humanist
#: ``u`` at 37 of the band's 65 units, which is why measuring on the line alone
#: finds nothing.
_BAND_SAMPLES = 6


def _arriving_spans(strokes: Mapping[str, "grotesque._Stroke"], own: str,
                    y0: float, y1: float
                    ) -> tuple[tuple[tuple[float, float], ...], ...]:
    """Every OTHER stroke's ink coverage of the band ``y0``..``y1``.

    The band is the slab's own reach into the glyph -- its plateau plus its
    bracket -- because that is the region the wing occupies and therefore the
    region an arriving stroke can be in the way of.  Measuring on the metric
    line alone is not enough and the corpus says why: an arch coming down onto
    the baseline has usually left the line again before it reaches the stem it
    joins, so at the line there is nothing there and a third of the way up the
    bracket there is.

    Kept **grouped by stroke**, because the side a stroke arrives from is a
    fact about that stroke and cannot be read off a pooled list of intervals.
    """
    out: list[tuple[tuple[float, float], ...]] = []
    # Emission order, not `sorted(strokes)` -- `strokes` is keyed in the
    # order `grotesque._build_strokes` walked `glyph.segments`.  The result is
    # order-free either way (the caller accumulates a `min` over the groups),
    # so this is the contract being kept rather than a number moving.
    for segment_id, stroke in strokes.items():
        if segment_id == own:
            continue
        spans: list[tuple[float, float]] = []
        for index in range(_BAND_SAMPLES + 1):
            y = y0 + (y1 - y0) * index / _BAND_SAMPLES
            spans.extend(_ink_spans(stroke, y))
        if spans:
            out.append(tuple(spans))
    return tuple(out)


def _arrivals(strokes: Mapping[str, "grotesque._Stroke"], own: str
              ) -> Callable[[float, float], Sequence[tuple[float, float]]]:
    """A probe over one glyph's OTHER strokes, memoised per band.

    Handed to :func:`_on_a_line` so the placement rule can ask "is any of this
    letter's own ink in the way here?" without being given the letter.
    """
    cache: dict[tuple[float, float], tuple[tuple[float, float], ...]] = {}

    def probe(y0: float, y1: float) -> Sequence[tuple[float, float]]:
        key = (round(y0, 6), round(y1, 6))
        if key not in cache:
            cache[key] = _arriving_spans(strokes, own, y0, y1)
        return cache[key]

    return probe


def _cut_at_an_arriving_rail(site: _Site, reach_a: float, reach_b: float,
                             arriving: Sequence[tuple[float, float]]
                             ) -> tuple[float, float]:
    """**A slab's wing stops at the rail of an arriving stroke** -- at a foot
    and at a head alike (the head is the same slab on another line).

    A serif face draws a foot slab reaching both ways from its stroke — and
    where another of the letter's own strokes comes down onto the same metric
    line, the wing on that side is *not* drawn out over it: the arriving stroke
    is already the ink there, and the bracket that would scoop back up to the
    flank scoops through the joint instead.  Measured on the humanist house's
    ``u``: the right stem's foot slab reached 76 units into the arch, its
    bracket crossed the arch's inner rail twice, and the union kept the
    284.9 unit² lens between them — an enclosed region the resolved glyph does
    not declare, which is hygiene's own pass-6 failure.

    The rule is keyed to the **feature and nothing else**: *another stroke of
    this glyph covers this metric line on this side*.  It reads no glyph name,
    no role of the arriving stroke and no letter's topology — only the rails
    :mod:`grotesque` is about to draw.  A wing with nothing arriving under it
    keeps its full measured reach, which is every foot serif on ``l``, ``i``,
    ``E``, ``H``, ``I``, ``T``, ``k``'s leg and the rest.

    Both wings are cut the same way and each independently: the limit on a side
    is the distance from the stroke's own edge to where the arriving ink
    starts, and it is zero where that ink already reaches the edge -- which is
    the joint case, and is why ``u``'s left wing goes away entirely rather than
    being shortened.

    **A wing is only cut on the side the other stroke actually comes from**,
    and that side is read from where the arriving stroke's own CENTRELINE lies,
    not from where its ink happens to end.  Without that the rule cuts both
    wings off every joined foot in the corpus: a stroke that joins a stem ends
    ON the stem's centreline, so half its own width of ink spills past the far
    flank, and a pooled interval test reads that spill as ink arriving from the
    far side.  ``a``'s and ``d``'s bowls are the cases that showed it -- their
    outer wings, with nothing beyond them but the body edge, were being cut to
    nothing by their own joint.
    """
    axis = site.across[0]
    if abs(axis) < 0.5:                    # not a horizontal plane; no wings
        return reach_a, reach_b
    node = site.node[0]
    for stroke_spans in arriving:
        spans = [tuple(sorted(((x0 - node) * axis, (x1 - node) * axis)))
                 for x0, x1 in stroke_spans]
        centres = [0.5 * (lo + hi) for lo, hi in spans]
        if any(centre > site.left for centre in centres):
            starts = [max(lo, site.left) for lo, hi in spans if hi > site.left]
            if starts:
                reach_a = min(reach_a, max(0.0, min(starts) - site.left))
        if any(centre < -site.right for centre in centres):
            ends = [min(hi, -site.right) for lo, hi in spans if lo < -site.right]
            if ends:
                reach_b = min(reach_b, max(0.0, -site.right - max(ends)))
    return reach_a, reach_b


def _no_arrivals(y0: float, y1: float) -> tuple[tuple[float, float], ...]:
    """The arriving-ink probe a caller that has no other strokes supplies."""
    return ()


def _on_a_line(glyph: ResolvedGlyph, site: _Site, role: str, reference: str,
               arriving: Callable[[float, float],
                                  Sequence[tuple[float, float]]] = _no_arrivals
               ) -> Contour | None:
    """The serif a site's own features call for, or ``None`` for none.

    Shared by the two doors a stroke's end comes through -- a ``Terminal``, and
    a degree-2 ``joint`` junction where a stem simply stops and another stroke
    starts (:func:`_junction_serifs`).  Both are the same feature to a serif:
    a stroke ending on a metric line.
    """
    stem = float(glyph.style.stem_width)
    frame = glyph.frame
    line = _line_at(frame, site.node[1])

    if reference == "horizontal":
        if role not in SERIF_ROLES or line is None:
            return None
        plateau = _number(glyph, "foot_plateau") * stem
        bracket = _number(glyph, "foot_bracket") * stem
        if line in ("baseline", "descender"):
            reach = _number(glyph, "foot_reach") * stem
            reach_a = reach_b = reach
            sink_a = sink_b = 0.0
        elif line == "cap_height" or role not in ONE_SIDED_HEAD_ROLES:
            reach = _number(glyph, "cap_head_reach") * stem
            reach_a = reach_b = reach
            sink_a = sink_b = 0.0
        else:
            # the one-sided sloped wedge: it reaches to the glyph's LEFT, which
            # is the side the population puts it on (l_head_right 0.0084)
            reach = _number(glyph, "head_reach") * stem
            back = _number(glyph, "head_back") * stem
            slope = math.radians(_number(glyph, "head_slope_deg"))
            drop = _number(glyph, "head_drop") * stem
            leftward = site.across[0] < 0.0
            reach_a, reach_b = (reach, back) if leftward else (back, reach)
            sink = max(0.0, min(drop, reach * math.tan(slope)))
            sink_a, sink_b = (sink, 0.0) if leftward else (0.0, sink)
            # the wedge's tip face: from where its sloped top meets the tip
            # down to the foot of the head's own slab, which runs
            # `head_plateau` below the widest height `head_drop` names.
            # Reading the drop alone as the depth drew a flat slab head
            # (drop 0) a tenth of a stem thick.
            plateau = max(0.1 * stem,
                          drop + _number(glyph, "head_plateau") * stem - sink)
        # A wing stops at the rail of another of the letter's own strokes
        # arriving on the same line -- at a head exactly as at a foot: the
        # slab occupies the band from the line to the top of its bracket, and
        # a stroke that is already the ink there is not drawn over.
        depth = site.into[1] * (max(sink_a, sink_b) + plateau + bracket)
        reach_a, reach_b = _cut_at_an_arriving_rail(
            site, reach_a, reach_b,
            arriving(site.node[1], site.node[1] + depth))
    elif reference == "vertical":
        # a `crossbar` joins the arm roles only where its own stroke lies on
        # the CAP line -- within one stem width of it, because the resolver has
        # already inset the bar's centreline by half its own weight so that its
        # ink lands on the line.  Measured over the corpus that admits T's two
        # bar ends and nothing else: f's and t's bars sit 23 units under the
        # x-line, the three dashes and the digit four's bar are nowhere near a
        # line, and a serif face draws no serif on any of them.
        allowed = role in ARM_ROLES or (
            role == "crossbar"
            and _nearest_line(frame, site.node[1], stem) == frame.cap_height)
        if not allowed:
            return None
        span = _number(glyph, "arm_span") * stem
        plateau = _number(glyph, "arm_plateau") * stem
        bracket = _number(glyph, "arm_bracket") * stem
        spare = max(0.0, span - (site.left + site.right))
        clipped = _clip_at_frame(site, 1.0, 1.0, frame)
        sides = sum(1 for value in clipped if value > 0.0)
        share = spare / sides if sides else 0.0
        reach_a, reach_b = (share * clipped[0], share * clipped[1])
        sink_a = sink_b = 0.0
    else:
        return None                     # `perpendicular`: no plane to sit on

    if max(reach_a, reach_b) < _MIN_REACH:
        return None
    return _slab(site, reach_a, reach_b, sink_a, sink_b, plateau, bracket,
                 _number(glyph, "bracket_slope_deg"))


def _meets_a_standing_stroke(glyph: ResolvedGlyph, segment_id: str) -> bool:
    """Does this stroke meet another stroke that is not a level line?

    **A diagonal's end on a metric line takes a slab only where its stroke
    meets a standing stroke** -- a stem, another diagonal or a curve,
    anywhere along its edge; a straight horizontal bar does not count.  ``tools/measure_slab_sites.py`` reads the population site by site:
    a diagonal descending from an apex (A's foot) is slabbed on 34 of 34
    serif faces (median flare 1.78 cap stems), while a diagonal that meets
    only a horizontal bar (the foot of the seven: median 0.01, under 0.15
    stems on 29 of 34) and a diagonal that meets nothing at all (both ends
    of the slash and the backslash, the top of the percent sign's diagonal:
    under 0.15 on 34 of 34) are drawn plain.  The pieces of the stroke's own
    edge, split at a ``through:`` node, are not another stroke.
    """
    by_id = {segment.id: segment for segment in glyph.segments}
    own = by_id[segment_id].parent_edge
    for junction in glyph.junctions:
        members = junction.members
        if not any(by_id[member.segment].parent_edge == own
                   for member in members if member.segment in by_id):
            continue
        for member in members:
            other = by_id.get(member.segment)
            if other is None or other.parent_edge == own:
                continue
            level = (other.form == "line" and abs(math.sin(math.radians(
                member.tangent_deg))) <= _LEVEL_SINE)
            if not level:
                return True
    return False


def _arm_leaves_a_framed_stem(glyph: ResolvedGlyph,
                              strokes: Mapping[str, "grotesque._Stroke"],
                              segment_id: str, at_end: bool) -> bool:
    """Does this arm's fixed end leave a straight stroke inside the frame?

    **A horizontal arm's free end takes a slab only where the arm leaves a
    straight stroke that stands within the frame's lines.**
    ``tools/measure_slab_sites.py``: an arm leaving a stem at a corner (E's
    top arm) grows a slab on 34 of 34 serif faces (median flare 1.20 cap
    stems); an arm leaving a stem that reaches past BOTH the baseline and
    the cap line (the square bracket's) is drawn plain on 34 of 34; and the
    jaw of a bowl carries no inward bar with a slabbed end -- 31 of 34 serif
    faces draw no bar there at all (inward reach under 1.5 stems, median
    1.03, a slab's wing), and the 3 that do leave its end plain.  So an arm
    whose fixed end meets only a curve, or only a stem spanning the frame,
    takes none.
    """
    by_id = {segment.id: segment for segment in glyph.segments}
    own = by_id[segment_id].parent_edge
    fixed = "start" if at_end else "end"
    frame = glyph.frame
    for junction in glyph.junctions:
        members = junction.members
        if not any(m.segment == segment_id and m.which_end == fixed
                   for m in members):
            continue
        for member in members:
            other = by_id.get(member.segment)
            if other is None or other.parent_edge == own:
                continue
            if other.form != "line":
                continue
            stroke = strokes.get(other.id)
            if stroke is None:
                return True
            ys = (stroke.centre(0.0)[1], stroke.centre(1.0)[1])
            spans = (max(ys) > frame.cap_height + _ON_LINE
                     and min(ys) < frame.baseline - _ON_LINE)
            if not spans:
                return True
    return False


def _is_a_jaw(glyph: ResolvedGlyph, stroke: "grotesque._Stroke",
              terminal: Terminal) -> bool:
    """A straight stroke's free end off every metric line, cut level, that is
    one lip of a counter's mouth (rule 6)."""
    if stroke.segment.form != "line" or terminal.shear_reference != "horizontal":
        return False
    if _line_at(glyph.frame, terminal.position[1]) is not None:
        return False
    return any(terminal.id in counter.opening for counter in glyph.counters)


def _jaw_slab(glyph: ResolvedGlyph, site: _Site) -> Contour | None:
    """Rule 6: the slab across a jaw's top, its wings the census's reaches."""
    stem = float(glyph.style.stem_width)
    middle = 0.5 * (glyph.frame.body_left + glyph.frame.body_right)
    inward_is_a = (middle - site.node[0]) * site.across[0] >= 0.0
    reach_in = _number(glyph, "jaw_reach_in") * stem
    reach_out = _number(glyph, "jaw_reach_out") * stem
    reach_a, reach_b = (reach_in, reach_out) if inward_is_a \
        else (reach_out, reach_in)
    plateau = _number(glyph, "foot_plateau") * stem
    bracket = _number(glyph, "foot_bracket") * stem
    return _slab(site, reach_a, reach_b, 0.0, 0.0, plateau, bracket,
                 _number(glyph, "bracket_slope_deg"))


def _serif_for(glyph: ResolvedGlyph, stroke: "grotesque._Stroke",
               terminal: Terminal, at_end: bool,
               strokes: Mapping[str, "grotesque._Stroke"] | None = None
               ) -> Contour | None:
    """The serif this terminal's features call for, or ``None`` for none.

    ``strokes`` is the glyph's other strokes, from which the arriving-rail cut
    (:func:`_cut_at_an_arriving_rail`) is measured.  Omitting it draws the
    serif with no cut.
    """
    if stroke.segment.taper is not None:
        return None                     # the description modulates this width
    site = _site(stroke, at_end, terminal)
    if site is None:
        return None
    role = stroke.segment.role
    if _is_a_jaw(glyph, stroke, terminal):
        return _jaw_slab(glyph, site)
    sine = abs(math.sin(math.radians(terminal.direction_deg)))
    cosine = abs(math.cos(math.radians(terminal.direction_deg)))
    if terminal.shear_reference == "horizontal" and role in ("arm", "leg") \
            and sine > _LEVEL_SINE and cosine > _LEVEL_SINE \
            and not _meets_a_standing_stroke(glyph, stroke.segment.id):
        return None                     # a diagonal standing on nothing
    if terminal.shear_reference == "vertical" and role in ARM_ROLES \
            and sine <= _LEVEL_SINE and strokes is not None \
            and not _arm_leaves_a_framed_stem(glyph, strokes,
                                              stroke.segment.id, at_end):
        return None                     # an arm off a curve or a spanning stem
    if terminal.shear_reference == "vertical" \
            and stroke.segment.role in ARM_ROLES \
            and abs(math.sin(math.radians(terminal.direction_deg))) > _LEVEL_SINE:
        # a diagonal arm: its face's two corners, along the plane
        corners = (site.node[1] + site.across[1] * site.right,
                   site.node[1] - site.across[1] * site.left)
        if not any(_line_at(glyph.frame, corner) for corner in corners):
            return None                 # off every line: no slab
    return _on_a_line(glyph, site, stroke.segment.role,
                      terminal.shear_reference,
                      _arrivals(strokes, stroke.segment.id))


def _shared_from_the_left(junction, member,
                          strokes: Mapping[str, "grotesque._Stroke"]) -> bool:
    """Does another stroke share this head's node and leave it to the left?

    **A head whose node another stroke shares draws its free wing only where
    that wing reaches LEFT** -- the side every head serif reaches (the
    lowercase head's whole reach is on the left, ``l_head_right_over_lc_stem``
    0.008).  ``tools/measure_slab_sites.py`` reads the free wing at three
    such heads over the serif class: N's left stem, its diagonal leaving to
    the right, slabs it on the left (median 0.90 cap stems, 34 faces); the
    one's stem, its flag leaving to the left, and the four's, its diagonal
    leaving to the left, draw nothing on the right (median 0.00 on 34 and 33
    faces).  The wing on the sharing stroke's own side is already cut by
    :func:`_cut_at_an_arriving_rail`, so a head shared from the left takes
    no slab at all.  "Shares" is read off the geometry: the other stroke's
    centreline ends ON the junction's node, centreline to centreline -- a
    stroke seated on the stem's rail instead (M's diagonals) leaves the
    stem's top its own and is not a sharer.
    """
    for other in junction.members:
        if other is member or other.segment == member.segment:
            continue
        stroke = strokes.get(other.segment)
        if stroke is None:
            continue
        end = stroke.centre(1.0 if other.which_end == "end" else 0.0)
        if math.dist(end, junction.position) > _ON_LINE:
            continue
        if math.cos(math.radians(other.tangent_deg)) < -_LEVEL_SINE:
            return True
    return False


def _junction_serifs(glyph: ResolvedGlyph,
                     strokes: Mapping[str, "grotesque._Stroke"]
                     ) -> list[Contour]:
    """Serifs on the stems that end at a ``joint`` instead of at a terminal.

    A ``Terminal`` is a *free* stroke end, and a serif renderer that reads only
    terminals draws **no serif at all on B and D** -- their stems begin and end
    where a bowl attaches, so both ends are junctions.  The same is true of the
    top of E, F, P, R, M and N and of the heel of B, D, E and L: seventeen
    sites in the shipped corpus, every one of which a serif face finishes with
    a full slab, and an eighteenth, the double-storey a's stem foot, which the
    spur leaving it finishes instead (both wings stop at an arriving rail).  The terminal/junction line is drawn exactly where a SANS
    renderer needs it -- a free end needs a cap, a meeting needs a join -- and
    a serif needs a third thing the language did not name: *this stroke stops
    here*, whether or not something else starts.

    ``JunctionMember.stop`` is that third thing: the corpus's own statement
    (``terminals: {<node>: {stop: true}}``) that the strokes meeting at a node
    END there, read here rather than guessed at from the graph.  The rest is
    the device's own business: a serif slabs a **stem** head,
    on a metric line, where the stroke is not tapered and does not lie flat
    along the line it ends on.  The ``tangent`` joints (g, j and f's turns,
    where a stem flows into a tail), the ``tee`` under T's bar, the ``vertex``
    bottoms of v, w and M and the ``apex`` of A and W author no stop and are
    excluded by the corpus rather than by a kind test.  The junction's own
    position is half a stroke inside the line (the resolver's frame inset), so
    the serif is built on the LINE and not on the node: a serif's face lies on
    the metric line, which is what makes it level with the bowl beside it.
    """
    out: list[Contour] = []
    stem = float(glyph.style.stem_width)
    by_id = {segment.id: segment for segment in glyph.segments}
    for junction in glyph.junctions:
        if not any(member.stop for member in junction.members):
            continue
        line_y = _nearest_line(glyph.frame, junction.position[1], stem)
        if line_y is None:
            continue
        for member in junction.members:
            segment = by_id.get(member.segment)
            stroke = strokes.get(member.segment)
            if segment is None or stroke is None or segment.role != "stem":
                continue
            if not member.stop:
                continue                # a through-stroke does not stop here
            if segment.taper is not None:
                continue
            if abs(math.sin(math.radians(member.tangent_deg))) < _MIN_PLANE_SINE:
                continue
            site = _line_site(stroke, member.which_end == "end", line_y)
            if site is None:
                continue
            if site.into[1] < 0.0 and _shared_from_the_left(
                    junction, member, strokes):
                continue                # a shared head's far wing is a left one
            contour = _on_a_line(glyph, site, segment.role, "horizontal",
                                 _arrivals(strokes, segment.id))
            if contour is not None:
                out.append(contour)
    return out


def serif_contours(glyph: ResolvedGlyph) -> tuple[Contour, ...]:
    """Every serif this glyph's features call for, terminals and corners both."""
    strokes = grotesque._build_strokes(glyph)
    out: list[Contour] = []
    for terminal in glyph.terminals:
        stroke = strokes.get(terminal.segment)
        if stroke is None:
            continue
        if grotesque.teardrop_drawn(stroke, 1.0 if terminal.which_end == "end"
                                    else 0.0, terminal):
            # a ball is the end's finish: a slab on top of it is two finishes
            continue
        contour = _serif_for(glyph, stroke, terminal,
                             terminal.which_end == "end", strokes)
        if contour is not None:
            out.append(contour)
    out.extend(_junction_serifs(glyph, strokes))
    return tuple(out)


# ---------------------------------------------------------------------------
# the renderer
# ---------------------------------------------------------------------------

def render(glyph: ResolvedGlyph, *,
           tolerance: float = grotesque.DEFAULT_TOLERANCE,
           band: Sequence[float] = DEFAULT_BAND) -> RenderedGlyph:
    """Render one resolved glyph as a serif face."""
    from phene_type import hygiene

    body = grotesque.render(glyph, tolerance=tolerance, band=band)
    serifs = serif_contours(glyph)
    if not serifs:
        return body
    # THE SERIF IS NOT CLAMPED TO THE BODY BOX, and that is a decision.
    # ARCHITECTURE §7.3's frame obligation exempts "terminal styles that extend
    # past their node" (its own clause (b)), and §5.2 describes the reserved
    # `serif` style as exactly that -- "serif as attached component".  The
    # stroke BODY is still clamped: `grotesque.render` has already done it, and
    # a stroke escaping its box is a defect where a serif escaping it is the
    # device.  Clamping the serif too cuts it off: the descriptions place a
    # lowercase stem at `h: left`, i.e. with its own ink on the body's left
    # edge, which is where a SANS stem's ink starts -- so n's, m's, h's, p's
    # and r's head and foot serifs would be cut clean off while l's (a
    # `stem`-class body with its stroke at `h: centre`) survived.  The body
    # box as the descriptions declare it cannot hold a serif, no genome can
    # widen it (a class width does not move a stroke pinned to an edge), and
    # drawing a mutilated serif to respect it would hide that instead of
    # reporting it.  The genome's width is therefore the BODY, and the ink
    # this renderer draws past it is read off before a width binds a row:
    # tools/generate_genomes.py rule R7 takes each member's ink-width row
    # less the slab ink drawn past that glyph's body, so the drawn ink lands
    # on the row its class measures.
    # Geometry-canonical operand order, the
    # same statement `grotesque.render` makes -- see `geom.canonical_order`.
    # The union is the one that refuses an answer dropping a slab or body ink:
    # a slab meets its stroke along coincident lines, the degenerate case
    # for skia, and on the slab V it lost a wedge of the stroke.
    merged = hygiene.normalize_directions(hygiene.union_with_pieces(
        geom.canonical_order(tuple(body.contours) + serifs), serifs))
    # the operand set `hygiene.clean` unions in the build driver, canonical
    frozen = geom.canonical_order(grotesque._substantial(merged))
    return RenderedGlyph(
        name=glyph.name,
        contours=frozen,
        advance=body.advance,
        profiles=from_contours(frozen, glyph.frame, band=band),
    )


class SerifRenderer(Renderer):
    """The serif renderer (ARCHITECTURE §7, strategy C)."""

    name = "serif"

    def __init__(self, *, tolerance: float = grotesque.DEFAULT_TOLERANCE,
                 band: Sequence[float] = DEFAULT_BAND) -> None:
        self.tolerance = float(tolerance)
        self.band = (float(band[0]), float(band[1]))

    def render(self, glyph: ResolvedGlyph) -> RenderedGlyph:
        return render(glyph, tolerance=self.tolerance, band=self.band)
