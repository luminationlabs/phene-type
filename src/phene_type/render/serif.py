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
   **An end standing on a horizontal metric line keeps its slab along that
   line whatever angle its stroke leaves at**: the resolver cuts an end the
   description stands on a line on that line at any angle, and the slab
   follows the cut (:data:`_MIN_PLANE_SINE`'s exemption).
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
   faces).  A diagonal's head is rule 8's.  On the **cap** line a plumb
   stroke's head is a symmetric flat slab whatever its role: a cap stem's head serif is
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
   rows (:func:`_shared_from_the_left`).  **A stem that stands on no metric
   line at its other end** -- one that hangs from the stroke sharing its
   head, as the five's drop hangs from its flag -- takes no head slab on
   either side (:func:`_hangs_from_a_shared_head`).

   **A shared head stands flush on its line, and a shared foot on its
   line**: where the stroke sharing its top runs on above the line (a
   bowl's top carrying the round's overshoot into B's, D's, P's and R's
   stem), the body's ink above the line is cut away over the head and that
   run; where the stroke sharing its foot runs on below the line (B's and
   D's bowl bottoms carrying the overshoot into the stem's foot), the ink
   below the line is cut away over the foot and that run
   (:func:`_shared_head_cuts`; the serif class's step is 0.000 cap stems at
   either end).

8. **A diagonal's end on a horizontal line** -- a stroke leaving its line
   off the plumb, foot or head -- takes a slab whose two wings differ: the
   INNER wing, on the side the stroke leans over as it leaves the line (the
   acute angle), reaches past the flank about three times as far as the
   OUTER wing (``tools/measure_diagonal_reach.py``, serif class means 1.06
   and 0.38 lowercase stems, 1.19 and 0.48 cap stems), where a stem's foot
   and a cap head reach alike both ways.  Which side is which is the
   stroke's own direction at its end; the frame is read off the glyph's
   strokes (:func:`_tops_out_on_the_cap_line`).  **A limb that leaves a
   curve** -- the R's leg off its bowl -- draws no inner wing at its foot
   (``R_leg_foot_inner_reach_over_cap_stem``, serif class -0.005, slab
   0.076), where a limb off a straight arm keeps it (the K's and k's legs,
   slab 1.30 and 1.09): :func:`_leaves_a_curve`.

9. **Two slabs that reach toward each other share the clear space between
   their strokes and leave ``facing_clear`` stems of it open** -- a
   construction rule, stated as one: the reference population is drawn at
   one weight, so no row says how a slab face's inner serifs behave as its
   stems thicken.  Each wing keeps its measured reach where the two leave
   that much clear; where they do not, both shorten in proportion until
   they do (:func:`_share_facing_wings`).  An arm's slab,
   on an upright plane, stops at an arriving rail as a foot's does.

10. **A slab's reach is a length of the style at its own weight: a change
    of stem weight away from the style's own does not scale it** -- a
    construction rule, stated as one (rule 9 stays as its guard).  Every
    reach dial (foot, head, cap head, diagonal and curve-limb wings, an
    arm's span past its arm, a jaw's wings) is read in stems of the
    style's own ``weights.stem`` or ``weights.cap_stem``, which the genome
    states beside its dials as ``reach_stem`` and ``cap_reach_stem``
    (font units, written by ``tools/generate_genomes.py``); a genome drawn
    with other stems -- the page's weight knob, ``Genome.with_params``, a
    file whose weights were edited -- draws its slabs at those lengths
    (:func:`_reach_hold`).  The slab's depth follows rule 12.  Read on
    the four population slab faces whose downloads are variable masters,
    pinned across their weight axes (``refdata/fonts.yaml``'s weight
    instances; ``tools/measure_slab_weight.py``,
    ``refdata/wide/slab-weight.json``): the lowercase l's foot wing,
    fitted as a power of the stem, reads
    ``reach_over_weight_exponent`` median -0.063 over the four (-0.201 to
    0.000; two hold it to a unit in font units, two shorten it as they
    thicken), and held exactly is the exponent 0 inside that spread.  The
    n's inner wing keeps 0.27-0.38 of the counter at every weight.  Drawn
    in stems of the drawn weight, the slab's n at weight 1.4 reached 0.90
    stems outside each stem and 0.46 inside, where rule 9 had shortened
    the facing wings.

11. **An end that carries a slab stands level on its line or plane,
    whatever angle the style cuts its ends at** (``roles.terminal.angle``);
    the angle tilts only the ends that carry no slab.  A slab is a level
    foot, head or arm serif, and a tilted cut under it is ink the slab is
    meant to square off.  The resolver cuts every end at the style's angle
    and insets an end standing on a frame limit until its tilted face's
    corner meets the limit, so at +-30 a plumb stem's node stood a
    quarter of a stem off its line and lost its slab (the l's and the d's
    feet and heads), and a diagonal's slab lay along the tilted cut (K, V,
    k, v, A, x).  Each tilted end is levelled -- cut at no angle and
    carried along its own stroke onto the limit its face stood on -- and
    keeps the levelling only where it then takes a slab
    (:func:`_level_slabbed_ends`).  At no angle there is nothing to level.
    **A face stood on a limit only where the resolver inset it there**:
    read as the resolver reads it, at the stroke's nominal weight, its far
    corner meets the limit within ``_ON_LINE``.  An end standing on no
    limit is not carried onto one: the t's top, between the x-line and the
    cap line, was lifted 51 units onto the cap line at +-30 and given a
    capital's two-sided head.

12. **A slab's depth follows the stem drawn as a power of it, the power
    the style states** (``depth_exponent``), anchored at the style's own
    weight: plateau, bracket, head drop and head plateau, at a foot, a
    head, an arm and a jaw, stand ``(stem / own stem) ** p`` as deep in
    font units as at the style's own weight (:func:`_depth_hold`, through
    rule 10's ``reach_stem`` and ``cap_reach_stem``), so at the style's
    own weights nothing moves.  serif-slab states
    ``depth_over_weight_exponent``, the slab census of
    ``tools/measure_slab_weight.py`` (``refdata/wide/slab-weight.json``):
    median 0.769 over the four population slab faces fetched as variable
    masters (0.735 to 1.043; the one reading 1.04 spans 400-700 alone).
    The l's slab depth at half its wing reads about 1.0 stem at weight
    100 on both masters that reach it, against 0.52-0.71 at 400: a light
    slab is deep for its stem.  A style stating no exponent draws 1.0, the
    depth growing with the stem as before.  Every reading of a slab's
    depth -- the band a wing is cut in (rule 3), the facing wings' band
    (rule 9), :func:`ascender_floor` -- reads the slab's spec, so all of
    them read the depth drawn.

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
* **The rest of the stroke-modulation craft of a high-contrast face** -- a
  bowl's own tilt beyond its o's, a short quadrant that stays heavy and thins
  late toward its stem, the swelling of a stem into its bracket.  What is
  here is the §7.1 law with the genome's ``contrast`` and, on a round, the
  pen-angle axis tilted by the genome's ``weights.stress`` (2026-12-11:
  :mod:`phene_type.model.weight`; the vertical axis where the genome states
  none, which no genome does yet).

The body and its serifs are unioned in
:func:`phene_type.render.geom.canonical_order`, the same statement the other
two renderers make: **union input order is a function of geometry alone, so no
rename and no reorder of a description can change the union's output**.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Callable, Mapping, Sequence

from phene_type.model.resolved import Frame, ResolvedGlyph, Terminal
from phene_type.render import geom, grotesque
from phene_type.render.base import (
    Contour,
    CubicSegment,
    Point,
    Relaxations,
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
    "SlabSite",
    "render",
    "slab_sites",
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
#: takes no serif.  35 degrees is well below any diagonal in the corpus at a
#: style's own settings (the shallowest is k's arm at 38.65) and well above
#: zero.  **An end cut on a horizontal metric line's plane is exempt: its
#: slab lies along the line whatever angle the stroke leaves it at** (rule,
#: 2026-12-07), because the resolver cuts an end the description stands on
#: a line on that line at any angle; under the floor the k's arm lost its
#: slab from 35 degrees down (serif-slab at weight 0.4) and, cut upright
#: under 30, took a slab turned a quarter.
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
    # A diagonal's end on a horizontal line (rule 8): each wing past the
    # stroke's flank at the line, INNER on the side the stroke leans over
    # (the acute angle), OUTER on the other; tools/measure_diagonal_reach.py,
    # serif class means: lc_diagonal_end_inner_reach_over_lc_stem 1.064,
    # lc_diagonal_end_outer_reach_over_lc_stem 0.375, and in the cap frame
    # cap_diagonal_end_inner_reach_over_cap_stem 1.194,
    # cap_diagonal_end_outer_reach_over_cap_stem 0.477
    "diagonal_reach_inner": 1.06,
    "diagonal_reach_outer": 0.38,
    "cap_diagonal_reach_inner": 1.19,
    "cap_diagonal_reach_outer": 0.48,
    # ... except the inner wing of a limb that leaves a curve (rule 8's
    # second clause): R_leg_foot_inner_reach_over_cap_stem, serif class
    # median -0.0045 (mean 0.0016, n 68) -- no wing
    "curve_limb_reach_inner": 0.0,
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
    # Two slabs reaching toward each other keep at least this much white
    # between their wing tips (rule 9, a CONSTRUCTION rule: the population
    # is drawn at one weight, so no row reads it).  0.2 stems sits under the
    # narrowest gap any genome draws at its own settings -- the draft
    # transitional k's leg foot against its stem foot, 0.223 stems; the
    # slab's h and n 0.587 -- so the rule moves no outline at a style's own
    # settings, and at the weight knob's top (serif-slab's stem 127 units)
    # it keeps 25 units open, about six pixels of hygiene's 256-row raster.
    "facing_clear": 0.2,
    # Rule 12: the power of the stem a slab's depth follows away from the
    # style's own weight.  1.0 -- the depth grows with the stem drawn -- is
    # the construction a style states nothing for; serif-slab states the
    # slab census (tools/measure_slab_weight.py).
    "depth_exponent": 1.0,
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
    meeting a horizontal plane presents to it.  ``lean`` is the horizontal
    part of the stroke's own direction leaving its end into the glyph: zero
    for a plumb stroke, and its sign is the side a diagonal leans over.
    """

    node: Point
    across: Point
    into: Point
    left: float
    right: float
    lean: float = 0.0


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
          terminal: Terminal, frame: Frame | None = None) -> _Site | None:
    """Resolve one terminal into a serif site, or ``None`` if it has no plane.

    With ``frame``, an end cut on the horizontal plane through a metric line
    has a site at any angle (:data:`_MIN_PLANE_SINE`)."""
    u = 1.0 if at_end else 0.0
    travel = stroke.direction(u)
    if not at_end:
        travel = (-travel[0], -travel[1])
    plane = _plane(terminal, travel)
    if plane is None:
        return None
    sine = abs(travel[0] * plane[1] - travel[1] * plane[0])
    node = stroke.centre(u)
    on_its_line = (frame is not None
                   and terminal.shear_reference == "horizontal"
                   and terminal.shear_angle_deg == 0.0
                   and _line_at(frame, node[1]) is not None)
    if sine < _MIN_PLANE_SINE and not (on_its_line and sine > 1e-6):
        return None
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
    return _Site(node=node, across=across, into=into, left=half_a, right=half_b,
                 lean=-travel[0])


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


@dataclass(frozen=True)
class _SlabSpec:
    """One serif before it is drawn: its site and :func:`_slab`'s numbers.

    Kept apart from the contour so that the glyph's slabs can be read
    together before any is drawn (:func:`_share_facing_wings`)."""

    site: _Site
    reach_a: float
    reach_b: float
    sink_a: float
    sink_b: float
    plateau: float
    bracket: float
    slope_deg: float

    def contour(self) -> Contour | None:
        if max(self.reach_a, self.reach_b) < _MIN_REACH:
            return None
        return _slab(self.site, self.reach_a, self.reach_b, self.sink_a,
                     self.sink_b, self.plateau, self.bracket, self.slope_deg)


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


def _reach_hold(glyph: ResolvedGlyph) -> float:
    """Rule 10: what a slab's reach, read in the glyph's own stems, is
    multiplied by to keep its length at the style's own weight.

    ``reach_stem`` and ``cap_reach_stem`` (``genome.renderer_params.serif``,
    font units) are the stems the style's reaches are a length of -- its
    own ``weights.stem`` and ``weights.cap_stem``, which
    ``tools/generate_genomes.py`` writes beside its reach dials.  A glyph
    is drawn at the lowercase stem (``stem_width`` equals ``dot_stem``,
    which is ``weights.stem`` on every glyph) or at the cap stem; the hold
    is that frame's reference over the stem drawn.  A genome stating
    neither draws its reaches in its own stems, exactly as before: the hold
    is 1.0, and at the style's own weights it is 1.0 by construction,
    which multiplies exactly.
    """
    stem = float(glyph.style.stem_width)
    params = glyph.style.renderer_params
    lowercase = params.get("reach_stem")
    if lowercase is None or stem <= 0.0:
        return 1.0
    dot = glyph.style.dot_stem
    capital = params.get("cap_reach_stem")
    if dot is not None and stem != float(dot) and capital is not None:
        return float(capital) / stem
    return float(lowercase) / stem


def _depth_hold(glyph: ResolvedGlyph) -> float:
    """Rule 12: what a slab's depth, read in the glyph's own stems, is
    multiplied by to follow the stem drawn as its ``depth_exponent`` power.

    The depth dials are stems of the style's own weight; a slab drawn at
    another stem stands ``(stem / own) ** p`` as deep in font units as at
    its own, so in the glyph's own stems the dial is multiplied by
    ``(own / stem) ** (1 - p)`` -- :func:`_reach_hold`'s anchor, raised to
    ``1 - p``.  At the style's own weights the anchor is 1.0 and so is the
    hold, exactly; at ``p`` 1.0 the power is 0 and the hold is 1.0 at every
    weight (the depth follows the stem, the construction before the rule).
    """
    exponent = _number(glyph, "depth_exponent")
    return _reach_hold(glyph) ** (1.0 - exponent)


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


def _rails(stroke: "grotesque._Stroke", vertical: bool = False
           ) -> tuple[tuple[Point, Point], ...]:
    """One stroke's two rails, sampled along it: the points
    :func:`_ink_spans` walks as trapezoids.  They do not depend on the line
    asked about, so a caller reading many lines samples them once."""
    rails: list[tuple[Point, Point]] = []
    for index in range(_COVER_SAMPLES + 1):
        u = index / _COVER_SAMPLES
        centre = stroke.centre(u)
        normal = geom.left_normal(stroke.direction(u))
        left, right = stroke.half(u, "left"), stroke.half(u, "right")
        rail_a = (centre[0] + normal[0] * left, centre[1] + normal[1] * left)
        rail_b = (centre[0] - normal[0] * right, centre[1] - normal[1] * right)
        if vertical:                    # the line x = y: read with axes swapped
            rail_a, rail_b = (rail_a[1], rail_a[0]), (rail_b[1], rail_b[0])
        rails.append((rail_a, rail_b))
    return tuple(rails)


def _spans_of_rails(rails: Sequence[tuple[Point, Point]], y: float
                    ) -> tuple[tuple[float, float], ...]:
    """Where the ink between sampled rails crosses the horizontal line
    ``y``: one x-interval per trapezoid the line meets."""
    spans: list[tuple[float, float]] = []
    for previous, (rail_a, rail_b) in zip(rails, rails[1:]):
        span = _span_on_line((previous[0], rail_a, rail_b, previous[1]), y)
        if span is not None:
            spans.append(span)
    return tuple(spans)


def _ink_spans(stroke: "grotesque._Stroke", y: float,
               vertical: bool = False) -> tuple[tuple[float, float], ...]:
    """Where one stroke's own ink crosses the horizontal line ``y``.

    The stroke's two rails, sampled and walked as trapezoids, intersected with
    the line: the result is the set of x-intervals the stroke covers there.  It
    reads the same rails :mod:`grotesque` draws — half-weights, junction
    reliefs and counter insets included — so a stroke that has been thinned at
    a joint is measured thinned.
    """
    return _spans_of_rails(_rails(stroke, vertical), y)


#: Heights sampled across a slab's own depth when the arriving ink is measured.
#: The rail that matters is a curve, and it enters the slab's band somewhere
#: between the metric line and the top of the bracket -- for the humanist
#: ``u`` at 37 of the band's 65 units, which is why measuring on the line alone
#: finds nothing.
_BAND_SAMPLES = 6


def _arriving_spans(strokes: Mapping[str, "grotesque._Stroke"], own: str,
                    y0: float, y1: float, vertical: bool = False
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
        rails = _rails(stroke, vertical)        # once for the band's lines
        for index in range(_BAND_SAMPLES + 1):
            y = y0 + (y1 - y0) * index / _BAND_SAMPLES
            spans.extend(_spans_of_rails(rails, y))
        if spans:
            out.append(tuple(spans))
    return tuple(out)


def _arrivals(strokes: Mapping[str, "grotesque._Stroke"], own: str
              ) -> Callable[[float, float], Sequence[tuple[float, float]]]:
    """A probe over one glyph's OTHER strokes, memoised per band.

    Handed to :func:`_on_a_line` so the placement rule can ask "is any of this
    letter's own ink in the way here?" without being given the letter.
    """
    cache: dict[tuple[float, float, bool],
                tuple[tuple[float, float], ...]] = {}

    def probe(y0: float, y1: float, vertical: bool = False
              ) -> Sequence[tuple[float, float]]:
        key = (round(y0, 6), round(y1, 6), vertical)
        if key not in cache:
            cache[key] = _arriving_spans(strokes, own, y0, y1, vertical)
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
    k = 0 if abs(site.across[0]) >= 0.5 else 1
    axis = site.across[k]
    if abs(axis) < 0.5:                    # not a cardinal plane; no wings
        return reach_a, reach_b
    node = site.node[k]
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


def _no_arrivals(y0: float, y1: float,
                 vertical: bool = False) -> tuple[tuple[float, float], ...]:
    """The arriving-ink probe a caller that has no other strokes supplies."""
    return ()


def _on_a_line(glyph: ResolvedGlyph, site: _Site, role: str, reference: str,
               arriving: Callable[[float, float],
                                  Sequence[tuple[float, float]]] = _no_arrivals,
               cap_frame: bool = False,
               leaves_a_curve: bool = False) -> Contour | None:
    """The serif a site's own features call for, or ``None`` for none."""
    spec = _on_a_line_spec(glyph, site, role, reference, arriving, cap_frame,
                           leaves_a_curve)
    return None if spec is None else spec.contour()


def _on_a_line_spec(glyph: ResolvedGlyph, site: _Site, role: str,
                    reference: str,
                    arriving: Callable[[float, float],
                                       Sequence[tuple[float, float]]]
                    = _no_arrivals,
                    cap_frame: bool = False,
                    leaves_a_curve: bool = False) -> _SlabSpec | None:
    """:func:`_on_a_line`'s serif, not yet drawn.

    Shared by the two doors a stroke's end comes through -- a ``Terminal``, and
    a degree-2 ``joint`` junction where a stem simply stops and another stroke
    starts (:func:`_junction_serifs`).  Both are the same feature to a serif:
    a stroke ending on a metric line.
    """
    stem = float(glyph.style.stem_width)
    hold = _reach_hold(glyph)
    deep = stem * _depth_hold(glyph)
    frame = glyph.frame
    line = _line_at(frame, site.node[1])

    if reference == "horizontal":
        if role not in SERIF_ROLES or line is None:
            return None
        plateau = _number(glyph, "foot_plateau") * deep
        bracket = _number(glyph, "foot_bracket") * deep
        if abs(site.lean) > _LEVEL_SINE:
            # rule 8: a diagonal's end, foot or head, by its frame
            frame_key = "cap_" if cap_frame else ""
            inner = _number(glyph, "curve_limb_reach_inner"
                            if leaves_a_curve
                            else f"{frame_key}diagonal_reach_inner") \
                * stem * hold
            outer = _number(glyph, f"{frame_key}diagonal_reach_outer") \
                * stem * hold
            inner_is_a = site.across[0] * site.lean > 0.0
            reach_a, reach_b = (inner, outer) if inner_is_a else (outer, inner)
            sink_a = sink_b = 0.0
        elif line in ("baseline", "descender"):
            reach = _number(glyph, "foot_reach") * stem * hold
            reach_a = reach_b = reach
            sink_a = sink_b = 0.0
        elif line == "cap_height" or role not in ONE_SIDED_HEAD_ROLES:
            reach = _number(glyph, "cap_head_reach") * stem * hold
            reach_a = reach_b = reach
            sink_a = sink_b = 0.0
        else:
            # the one-sided sloped wedge: it reaches to the glyph's LEFT, which
            # is the side the population puts it on (l_head_right 0.0084)
            reach = _number(glyph, "head_reach") * stem * hold
            back = _number(glyph, "head_back") * stem * hold
            slope = math.radians(_number(glyph, "head_slope_deg"))
            drop = _number(glyph, "head_drop") * deep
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
                          drop + _number(glyph, "head_plateau") * deep - sink)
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
        plateau = _number(glyph, "arm_plateau") * deep
        bracket = _number(glyph, "arm_bracket") * deep
        spare = max(0.0, span - (site.left + site.right)) * hold
        clipped = _clip_at_frame(site, 1.0, 1.0, frame)
        sides = sum(1 for value in clipped if value > 0.0)
        share = spare / sides if sides else 0.0
        reach_a, reach_b = (share * clipped[0], share * clipped[1])
        sink_a = sink_b = 0.0
        # an arm's slab stops at an arriving rail as a foot's does, read
        # along its own (upright) plane over the band it occupies
        depth = site.into[0] * (plateau + bracket)
        reach_a, reach_b = _cut_at_an_arriving_rail(
            site, reach_a, reach_b,
            arriving(site.node[0], site.node[0] + depth, True))
    else:
        return None                     # `perpendicular`: no plane to sit on

    if max(reach_a, reach_b) < _MIN_REACH:
        return None
    return _SlabSpec(site, reach_a, reach_b, sink_a, sink_b, plateau, bracket,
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
    return _jaw_spec(glyph, site).contour()


def _jaw_spec(glyph: ResolvedGlyph, site: _Site) -> _SlabSpec:
    """:func:`_jaw_slab`'s serif, not yet drawn."""
    stem = float(glyph.style.stem_width)
    middle = 0.5 * (glyph.frame.body_left + glyph.frame.body_right)
    inward_is_a = (middle - site.node[0]) * site.across[0] >= 0.0
    hold = _reach_hold(glyph)
    reach_in = _number(glyph, "jaw_reach_in") * stem * hold
    reach_out = _number(glyph, "jaw_reach_out") * stem * hold
    reach_a, reach_b = (reach_in, reach_out) if inward_is_a \
        else (reach_out, reach_in)
    deep = stem * _depth_hold(glyph)
    plateau = _number(glyph, "foot_plateau") * deep
    bracket = _number(glyph, "foot_bracket") * deep
    return _SlabSpec(site, reach_a, reach_b, 0.0, 0.0, plateau, bracket,
                     _number(glyph, "bracket_slope_deg"))


def _serif_for(glyph: ResolvedGlyph, stroke: "grotesque._Stroke",
               terminal: Terminal, at_end: bool,
               strokes: Mapping[str, "grotesque._Stroke"] | None = None,
               cap_frame: bool = False) -> Contour | None:
    """The serif this terminal's features call for, or ``None`` for none.

    ``strokes`` is the glyph's other strokes, from which the arriving-rail cut
    (:func:`_cut_at_an_arriving_rail`) is measured.  Omitting it draws the
    serif with no cut.
    """
    spec = _terminal_spec(glyph, stroke, terminal, at_end, strokes, cap_frame)
    return None if spec is None else spec.contour()


def _terminal_spec(glyph: ResolvedGlyph, stroke: "grotesque._Stroke",
                   terminal: Terminal, at_end: bool,
                   strokes: Mapping[str, "grotesque._Stroke"] | None = None,
                   cap_frame: bool = False) -> _SlabSpec | None:
    """:func:`_serif_for`'s serif, not yet drawn, or ``None`` for none."""
    if stroke.segment.taper is not None:
        return None                     # the description modulates this width
    site = _site(stroke, at_end, terminal, glyph.frame)
    if site is None:
        return None
    role = stroke.segment.role
    if _is_a_jaw(glyph, stroke, terminal):
        return _jaw_spec(glyph, site)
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
    return _on_a_line_spec(glyph, site, stroke.segment.role,
                           terminal.shear_reference,
                           _arrivals(strokes, stroke.segment.id), cap_frame,
                           _leaves_a_curve(glyph, stroke.segment.id))


def _leaves_a_curve(glyph: ResolvedGlyph, segment_id: str) -> bool:
    """Does this stroke leave a curved stroke along that stroke's length?

    **A limb that leaves a curve draws no inner wing at its foot** (rule 8's
    second clause).  ``tools/measure_diagonal_reach.py``'s limb rows: the
    R's leg, which leaves its bowl, reads -0.005 cap stems inner over the
    serif class (0.076 over the slab faces) against 0.458 outer, where the
    K's and the k's legs, which leave a straight arm, read 0.579 and 0.252
    (slab 1.304 and 1.086).  "Leaves along its length" is read off the
    junction: another stroke's pieces both end and start there (the curve
    passes through the root) while the limb itself ends there -- a limb
    that passes through the junction is a crossing, not a root.  A stroke that
    only starts at the root -- the y's tail at its crotch -- is not a host
    the limb leaves.
    """
    by_id = {segment.id: segment for segment in glyph.segments}
    own = by_id[segment_id].parent_edge
    for junction in glyph.junctions:
        mine = [m for m in junction.members if m.segment in by_id
                and by_id[m.segment].parent_edge == own]
        if len(mine) != 1:
            continue                    # not here, or passing through (a crossing)
        ends: dict[str, set[str]] = {}
        for member in junction.members:
            other = by_id.get(member.segment)
            if other is None or other.parent_edge == own \
                    or other.form == "line":
                continue
            ends.setdefault(other.parent_edge, set()).add(member.which_end)
        if any(found == {"start", "end"} for found in ends.values()):
            return True
    return False


def _sharing_tangents(junction, member,
                      strokes: Mapping[str, "grotesque._Stroke"]):
    """The tangents of the strokes that share this head's node: their
    centreline ends ON the junction's node (see :func:`_shared_from_the_left`)."""
    for other in junction.members:
        if other is member or other.segment == member.segment:
            continue
        stroke = strokes.get(other.segment)
        if stroke is None:
            continue
        end = stroke.centre(1.0 if other.which_end == "end" else 0.0)
        if math.dist(end, junction.position) > _ON_LINE:
            continue
        yield other.tangent_deg


def _hangs_from_a_shared_head(glyph: ResolvedGlyph, junction, member,
                              strokes: Mapping[str, "grotesque._Stroke"]
                              ) -> bool:
    """Does this stem hang from the stroke that shares its head?

    **A shared head whose stem stands on no metric line at its other end
    takes no slab at all.**  Read over the population with
    ``measure_slab_sites.head_far_wing`` (2026-12-05): the left wing at the
    head of a stem a stroke leaves to the right reads 0.93 cap stems over
    the serif class where the stem also stands on the baseline -- E, F, B
    (0.928, 0.913, 0.926; 36 of 36 faces over the probe's 0.30 bar each),
    P, R, D (0.928) -- and -0.102 at the five's drop, which ends where its
    bowl leaves it, off every line (0 of 34 faces over the bar; slab faces
    -0.144, 0 of 6).  A sans reads 0.00 at all seven.  The rule reads the
    stem's far end against the frame's lines, the way a head is read, and
    whether any stroke shares the node; nothing else.  The stem is its
    whole edge: the pieces a ``through:`` node splits it into (E's stem at
    its waist) are one stroke, and any of their ends may be its far end.
    """
    stem = float(glyph.style.stem_width)
    own = next(segment.parent_edge for segment in glyph.segments
               if segment.id == member.segment)
    for segment in glyph.segments:
        piece = strokes.get(segment.id)
        if segment.parent_edge != own or piece is None:
            continue
        for t in (0.0, 1.0):
            end = piece.centre(t)
            if math.dist(end, junction.position) <= _ON_LINE:
                continue
            if _nearest_line(glyph.frame, end[1], stem) is not None:
                return False
    return any(True for _ in _sharing_tangents(junction, member, strokes))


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
    return any(math.cos(math.radians(tangent)) < -_LEVEL_SINE
               for tangent in _sharing_tangents(junction, member, strokes))


def _shared_head_cuts(glyph: ResolvedGlyph,
                      strokes: Mapping[str, "grotesque._Stroke"]
                      ) -> tuple[Contour, ...]:
    """The stroke body's ink over a shared head's line, to be cut away.

    **A shared head stands flush on its line** (rule 7's third clause).  A
    bowl leaving a stem's top -- B, D, P, R -- carries the round's
    overshoot along its flat top into the joint, so the stroke body tops out
    above the cap line (726 units on serif-slab) while the head's slab lies
    on it (716): a step from the slab's wing up onto the stem.  The serif
    class draws that top flush and on the line: the topmost ink one stem
    right of the stem's flank stands 0.000 cap stems from the head's, and
    the head's on the cap line (medians over 34 serif faces for each of B,
    D, P and R; over the 6 slab faces 0.000, range 0.000-0.016).  So the
    body's ink above the line is cut away over the head and the run of the
    sharing stroke that leaves it above the line -- from the slab's far tip
    to where the sharer's own ink comes down to the line.  The overshoot is
    a round's, at its extreme; a head is not one.  An arm lying on the line
    (E, F) has nothing above it and is not cut.

    **A shared foot stands flush on its line** the same way, mirrored: B's
    and D's bowl bottoms carry the overshoot along their flat bottoms into
    the heel, 9 units under the baseline on serif-slab while the foot slab
    lies on it.  The serif class stands the foot on the baseline: the lowest
    ink under the stem's centre and one stem right of its flank both stand
    on the line (medians over 34 serif faces for B and D: step 0.000 cap
    stems, the foot 0.005 above the line, inside the reading's pixel; the
    6 slab faces 0.000, every face).  E's and L's arms lie on the line and
    are not cut.
    """
    out: list[Contour] = []
    stem = float(glyph.style.stem_width)
    frame = glyph.frame
    by_id = {segment.id: segment for segment in glyph.segments}
    for junction in glyph.junctions:
        if not any(member.stop for member in junction.members):
            continue
        line_y = _nearest_line(frame, junction.position[1], stem)
        if line_y is None:
            continue                    # no line: nothing to cut
        # a head stands under its line, a foot over it; the sharer's ink to
        # cut is beyond the line on the far side from the stem
        head = junction.position[1] <= line_y
        beyond = 1.0 if head else -1.0
        for member in junction.members:
            segment = by_id.get(member.segment)
            stroke = strokes.get(member.segment)
            if segment is None or stroke is None or segment.role != "stem" \
                    or not member.stop:
                continue
            site = _line_site(stroke, member.which_end == "end", line_y)
            if site is None or site.into[1] * beyond >= 0.0:
                continue
            band = line_y + 0.5 * beyond
            spans = sorted(span for other in junction.members
                           if other.segment != member.segment
                           and other.segment in strokes
                           for span in _ink_spans(strokes[other.segment],
                                                  band))
            lo = site.node[0] - site.right - 2.0 * stem
            hi = site.node[0] + site.left
            reach = hi
            for x0, x1 in spans:        # the run leaving the stem, above the line
                if x0 <= reach + 0.5:
                    reach = max(reach, x1)
            if reach <= hi + 1.0:
                continue                # nothing of the sharer stands above
            top = line_y + beyond * (frame.overshoot + 2.0 * stem)
            out.append(geom.orient_ccw(geom.close_contour((
                geom.line_cubic((lo, line_y), (reach, line_y)),
                geom.line_cubic((reach, line_y), (reach, top)),
                geom.line_cubic((reach, top), (lo, top)),
                geom.line_cubic((lo, top), (lo, line_y))))))
    return tuple(out)


def _junction_serifs(glyph: ResolvedGlyph,
                     strokes: Mapping[str, "grotesque._Stroke"]
                     ) -> list[Contour]:
    """The contours of :func:`_junction_specs`, each drawn alone."""
    drawn = (spec.contour() for _where, spec in _junction_specs(glyph, strokes))
    return [contour for contour in drawn if contour is not None]


def _junction_specs(glyph: ResolvedGlyph,
                    strokes: Mapping[str, "grotesque._Stroke"]
                    ) -> list[tuple[str, _SlabSpec]]:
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
    out: list[tuple[str, _SlabSpec]] = []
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
            if site.into[1] < 0.0 and _hangs_from_a_shared_head(
                    glyph, junction, member, strokes):
                continue                # a stem hanging from its head's sharer
            spec = _on_a_line_spec(glyph, site, segment.role, "horizontal",
                                   _arrivals(strokes, segment.id))
            if spec is not None:
                out.append((f"{junction.id}/{segment.id}", spec))
    return out


def _tops_out_on_the_cap_line(glyph: ResolvedGlyph,
                              strokes: Mapping[str, "grotesque._Stroke"]
                              ) -> bool:
    """Is this glyph in the cap frame?  Read off its strokes: the highest
    end of a centreline stands nearer the cap line than the x-line or the
    ascender.  A stroke ending on a line ends ON it (a slab's node is there)
    and an apex stands within half a stroke of it; a rail corner does not
    serve, as a diagonal's corner stands half its width past the line.
    ``Frame`` carries no frame kind, and a diagonal's foot on the baseline
    is the one site whose reach needs it (rule 8); a frame whose ascender
    is its cap line reads every ascender as a cap, the same assumption rule
    3 makes of a head."""
    top = None
    for stroke in strokes.values():
        for u in (0.0, 1.0):
            y = stroke.centre(u)[1]
            top = y if top is None else max(top, y)
    if top is None:
        return False
    frame = glyph.frame
    nearest = min((frame.x_height, frame.cap_height, frame.ascender),
                  key=lambda line: abs(top - line))
    return nearest == frame.cap_height


@dataclass(frozen=True)
class SlabSite:
    """One serif this renderer draws, with the site it is built on.

    ``where`` names the end: a terminal's id, or ``<junction>/<segment>``
    for a stem stopping at a joint.  ``node`` is the point on the slab's
    face the device is built from, ``across`` the unit direction the slab
    lies along (its face's plane), and ``contour`` the serif itself.  A
    slab lying along a horizontal metric line has ``across`` horizontal
    and ``node`` on that line.
    """

    where: str
    node: Point
    across: Point
    contour: Contour


# ---------------------------------------------------------------------------
# rule 11: an end that carries a slab stands level
# ---------------------------------------------------------------------------

def _face_reach(stroke: "grotesque._Stroke", terminal: Terminal, at_end: bool,
                axis: int) -> tuple[Point, float]:
    """The end's outward travel and how far its cut face reaches past the
    node along ``axis``, in the travel's sense, read as the resolver reads
    it when it insets an end to a frame limit: the stroke's nominal weight
    at the end (its weight law), ``(w/2)|p.d|/|p x u|`` (the resolver's
    ``_ink_extent``), not the rails drawn."""
    u = 1.0 if at_end else 0.0
    travel = stroke.direction(u)
    if not at_end:
        travel = (-travel[0], -travel[1])
    plane = _plane(terminal, travel)
    if plane is None:
        return travel, 0.0
    sine = abs(travel[0] * plane[1] - travel[1] * plane[0])
    if sine < 1e-6:
        return travel, 0.0
    weight = stroke.law.weight(stroke.segment.role,
                               math.degrees(math.atan2(travel[1], travel[0])))
    return travel, 0.5 * weight * abs(plane[axis]) / sine


def _moved_end(segment, at_end: bool, delta: Point):
    """``segment`` with its end (or start) carried by ``delta``, along with
    the control point beside it, so a straight end stays straight."""
    cubics = list(segment.centerline)
    if at_end:
        p0, c1, c2, p3 = cubics[-1]
        cubics[-1] = (p0, c1, (c2[0] + delta[0], c2[1] + delta[1]),
                      (p3[0] + delta[0], p3[1] + delta[1]))
    else:
        p0, c1, c2, p3 = cubics[0]
        cubics[0] = ((p0[0] + delta[0], p0[1] + delta[1]),
                     (c1[0] + delta[0], c1[1] + delta[1]), c2, p3)
    return replace(segment, centerline=tuple(cubics))


def _level_candidate(glyph: ResolvedGlyph, strokes, terminal: Terminal):
    """``(terminal, delta)`` for one end cut at an angle, levelled: its
    plane at no angle and, where its tilted face stood on a frame limit
    (a metric line for a horizontal cut, the body's edge for an upright
    one), its node carried along its stroke onto that limit."""
    stroke = strokes.get(terminal.segment)
    if stroke is None or terminal.shear_reference not in (
            "horizontal", "vertical"):
        return None
    at_end = terminal.which_end == "end"
    axis = 1 if terminal.shear_reference == "horizontal" else 0
    travel, reach = _face_reach(stroke, terminal, at_end, axis)
    if abs(travel[axis]) < 1e-6:
        return None
    frame = glyph.frame
    limits = ((frame.descender, frame.baseline, frame.x_height,
               frame.cap_height, frame.ascender) if axis == 1
              else (frame.body_left, frame.body_right))
    node = stroke.centre(1.0 if at_end else 0.0)
    sense = 1.0 if travel[axis] >= 0.0 else -1.0
    # the limit the tilted face stands on: the resolver insets an end on a
    # limit until its face's far corner meets it, so that corner, read as
    # the resolver reads it (_face_reach), lands on the limit; an end it
    # did not inset -- the t's top, standing between the x-line and the cap
    # line, 51 units under the cap line with a 26-unit face -- stands on
    # none, and is not carried onto one
    target = None
    for value in limits:
        if abs(node[axis] + sense * reach - value) <= _ON_LINE:
            target = value
            break
    delta = (0.0, 0.0)
    if target is not None:
        t = (target - node[axis]) / travel[axis]
        if t > 0.0:
            delta = (travel[0] * t, travel[1] * t)
    position = (round(terminal.position[0] + delta[0], 6),
                round(terminal.position[1] + delta[1], 6))
    return replace(terminal, shear_angle_deg=0.0, position=position), delta


def _with(glyph: ResolvedGlyph, levelled: Mapping[str, tuple]) -> ResolvedGlyph:
    """``glyph`` with the levelled terminals, each segment carrying the
    moves of both its ends."""
    segments = {segment.id: segment for segment in glyph.segments}
    terminals = []
    for terminal in glyph.terminals:
        if terminal.id not in levelled:
            terminals.append(terminal)
            continue
        level, delta = levelled[terminal.id]
        terminals.append(level)
        if delta != (0.0, 0.0):
            segments[terminal.segment] = _moved_end(
                segments[terminal.segment], terminal.which_end == "end",
                delta)
    return replace(glyph, terminals=tuple(terminals),
                   segments=tuple(segments[segment.id]
                                  for segment in glyph.segments))


def _level_slabbed_ends(glyph: ResolvedGlyph) -> ResolvedGlyph:
    """Rule 11: **an end that carries a slab stands level on its line or
    plane, whatever angle the style cuts its ends at**; the angle tilts
    only the ends that carry no slab.

    The resolver cuts every end at ``roles.terminal.angle`` and insets a
    node standing on a line until its tilted face's corner touches the
    line, so at an angle a plumb stem's node stood off its line (the l's
    and d's feet and heads lost their slabs at +-30) and a diagonal's slab
    lay along the tilted cut (K, V, k, v).  A slab is a level foot or
    head: an end that would take one is cut at no angle and carried along
    its own stroke onto the limit its face stood on; an end that would
    not keeps its angle.  At no angle there is nothing to level, and the
    glyph is returned as it came.
    """
    tilted = [t for t in glyph.terminals if t.shear_angle_deg != 0.0]
    if not tilted:
        return glyph
    strokes = grotesque._build_strokes(glyph)
    levelled = {}
    for terminal in tilted:
        candidate = _level_candidate(glyph, strokes, terminal)
        if candidate is not None:
            levelled[terminal.id] = candidate
    if not levelled:
        return glyph
    trial = _with(glyph, levelled)
    taken = {site.where for site in _slab_sites_as_cut(trial)}
    kept = {key: value for key, value in levelled.items() if key in taken}
    return _with(glyph, kept) if kept else glyph


def serif_contours(glyph: ResolvedGlyph) -> tuple[Contour, ...]:
    """Every serif this glyph's features call for, terminals and corners both."""
    return tuple(slab.contour for slab in slab_sites(glyph))


def slab_sites(glyph: ResolvedGlyph) -> tuple[SlabSite, ...]:
    """:func:`serif_contours`, each serif with the site it stands on, its
    ends levelled first (rule 11)."""
    return _slab_sites_as_cut(_level_slabbed_ends(glyph))


def _slab_sites_as_cut(glyph: ResolvedGlyph) -> tuple[SlabSite, ...]:
    """:func:`slab_sites` on the glyph's ends as they are cut."""
    strokes = grotesque._build_strokes(glyph)
    cap_frame = _tops_out_on_the_cap_line(glyph, strokes)
    specs: list[tuple[str, _SlabSpec]] = []
    for terminal in glyph.terminals:
        stroke = strokes.get(terminal.segment)
        if stroke is None:
            continue
        if grotesque.teardrop_drawn(stroke, 1.0 if terminal.which_end == "end"
                                    else 0.0, terminal):
            # a ball is the end's finish: a slab on top of it is two finishes
            continue
        spec = _terminal_spec(glyph, stroke, terminal,
                              terminal.which_end == "end", strokes, cap_frame)
        if spec is not None:
            specs.append((terminal.id, spec))
    specs.extend(_junction_specs(glyph, strokes))
    out: list[SlabSite] = []
    for where, spec in _share_facing_wings(glyph, specs):
        contour = spec.contour()
        if contour is not None:
            out.append(SlabSite(where, spec.site.node, spec.site.across,
                                contour))
    return tuple(out)


def ascender_floor(glyph: ResolvedGlyph) -> float | None:
    """The lowest ascender above which every head slab this glyph stands
    on its ascender keeps the whole of the wings it has here, or ``None``
    for none.

    A head's band runs from its line down by the slab's depth (its sink,
    plateau and bracket), and a wing stops at the rail of another of the
    letter's strokes whose ink is in that band on its side (rule 3,
    :func:`_cut_at_an_arriving_rail`).  Lowering the ascender lowers the
    band onto whatever stands below it -- the d's bowl, whose top meets
    the stem at the x-height -- and the wing shortens, then goes (on
    serif-slab the d's head lost its wing whole from ascender 562).  Read
    here at the glyph's own settings: the highest point under the head
    where another stroke's ink would shorten a wing it draws by more than
    ``_MIN_REACH``, plus the band's depth, is the ascender at and under
    which the head no longer keeps its wing.
    """
    glyph = _level_slabbed_ends(glyph)
    frame = glyph.frame
    strokes = grotesque._build_strokes(glyph)
    cap_frame = _tops_out_on_the_cap_line(glyph, strokes)
    floor: float | None = None
    for terminal in glyph.terminals:
        stroke = strokes.get(terminal.segment)
        if stroke is None or grotesque.teardrop_drawn(
                stroke, 1.0 if terminal.which_end == "end" else 0.0, terminal):
            continue
        spec = _terminal_spec(glyph, stroke, terminal,
                              terminal.which_end == "end", strokes, cap_frame)
        if spec is None or spec.site.into[1] >= 0.0 \
                or abs(spec.site.node[1] - frame.ascender) > _ON_LINE:
            continue
        whole = (spec.reach_a, spec.reach_b)
        drawn = [side for side in (0, 1) if whole[side] >= _MIN_REACH]
        if not drawn:
            continue
        depth = _depth(spec)
        # The other strokes' rails are sampled once: the scan below asks
        # about several hundred lines, and a rail does not move with the
        # line.  One line a group, as `_arriving_spans` reads a band of no
        # height.
        others = [_rails(other) for segment_id, other in strokes.items()
                  if segment_id != stroke.segment.id]
        y = spec.site.node[1] - depth
        while y > frame.baseline:
            arriving = tuple(spans for spans in (
                _spans_of_rails(rails, y) for rails in others) if spans)
            reach_a, reach_b = _cut_at_an_arriving_rail(
                spec.site, spec.reach_a, spec.reach_b, arriving)
            cut = (reach_a, reach_b)
            if any(cut[side] < whole[side] - _MIN_REACH for side in drawn):
                level = y + depth
                floor = level if floor is None else max(floor, level)
                break
            y -= 0.5
    return floor


def ball_clearance(glyph: ResolvedGlyph) -> float | None:
    """How far each ball this glyph draws at an aperture's mouth stands
    clear of the letter's other strokes, less one pixel of the raster the
    closed-counter check reads, in font units: the least of them, or
    ``None`` where no mouth ends in a ball.

    Read from geometry alone, with no outline drawn: the ball is the disc
    :func:`grotesque._ball_disc` draws -- ``swell`` across, tangent to the
    stroke's outer rail, its centre a radius inside it and, at a mouth, a
    radius back from the end (:func:`grotesque.ball_centre`,
    ``MOUTH_BALL_SET_BACK``) -- and a
    stroke's ink is its centreline swept by its half-width.  Where the
    clearance falls under a pixel of hygiene's counter raster
    (``COUNTER_RASTER_HEIGHT`` rows over the glyph's larger extent), the
    check sees the mouth closed and refuses the glyph: on serif-slab the a's
    ball, centred on its end, closed on its bowl at openness 0.68 as the
    aperture lever narrowed the mouth; standing back from it, it reads 7.2
    units clear at openness 0 and 35.2 at 0.68.
    """
    from phene_type.hygiene import COUNTER_RASTER_HEIGHT
    mouths = {node for counter in glyph.counters if counter.type == "aperture"
              for node in counter.opening}
    if not any(terminal.id in mouths for terminal in glyph.terminals):
        return None                 # no end at a mouth: no strokes to build
    strokes = grotesque._build_strokes(glyph)
    least: float | None = None
    for terminal in glyph.terminals:
        stroke = strokes.get(terminal.segment)
        u = 1.0 if terminal.which_end == "end" else 0.0
        if terminal.id not in mouths or stroke is None \
                or not grotesque.teardrop_drawn(stroke, u, terminal):
            continue
        grotesque._set_swell(stroke, u, terminal,
                             grotesque.ball_set_back(glyph, terminal))
        centre, radius = grotesque.ball_centre(stroke, u, terminal)
        xs: list[float] = []
        ys: list[float] = []
        nearest: float | None = None
        for segment_id, other in strokes.items():
            for index in range(_CLEARANCE_SAMPLES + 1):
                v = index / _CLEARANCE_SAMPLES
                point = other.centre(v)
                half = max(other.half(v, "left"), other.half(v, "right"))
                xs += [point[0] - half, point[0] + half]
                ys += [point[1] - half, point[1] + half]
                if segment_id == terminal.segment:
                    continue
                gap = math.dist(point, centre) - half - radius
                nearest = gap if nearest is None else min(nearest, gap)
        if nearest is None:
            continue
        pixel = max(max(xs) - min(xs), max(ys) - min(ys)) / COUNTER_RASTER_HEIGHT
        clear = nearest - pixel
        least = clear if least is None else min(least, clear)
    return least


#: Samples along each stroke when a ball's clearance is read: the bowl the
#: slab's a's ball closes on is 400 units of arc, so 128 samples space the
#: reading about 3 units apart, under the counter raster's pixel.
_CLEARANCE_SAMPLES = 128


def _wings_along(spec: _SlabSpec, axis: Point
                 ) -> tuple[float, float, float, float]:
    """A slab along ``axis``: ``(low edge, low wing, high edge, high
    wing)`` -- where its stroke's ink meets the plane on the low and the
    high side, measured along ``axis`` from the origin, and the wing it
    reaches past that edge on each side."""
    site = spec.site
    sense = site.across[0] * axis[0] + site.across[1] * axis[1]
    centre = site.node[0] * axis[0] + site.node[1] * axis[1]
    if sense > 0.0:
        return (centre - site.right, spec.reach_b,
                centre + site.left, spec.reach_a)
    return (centre - site.left, spec.reach_a,
            centre + site.right, spec.reach_b)


def _with_wing(spec: _SlabSpec, axis: Point, high: bool,
               reach: float) -> _SlabSpec:
    """``spec`` with its wing on the high (or low) side of ``axis`` set to
    ``reach``."""
    sense = spec.site.across[0] * axis[0] + spec.site.across[1] * axis[1]
    on_a = high == (sense > 0.0)
    if on_a:
        return replace(spec, reach_a=reach)
    return replace(spec, reach_b=reach)


def _depth(spec: _SlabSpec) -> float:
    """How deep a slab stands into its stroke from its face: its plateau,
    its bracket and the deeper of its sinks."""
    return max(spec.sink_a, spec.sink_b) + spec.plateau + spec.bracket


def _share_facing_wings(glyph: ResolvedGlyph,
                        specs: Sequence[tuple[str, _SlabSpec]]
                        ) -> list[tuple[str, _SlabSpec]]:
    """**Two slabs that reach toward each other share the clear space
    between their strokes, and leave ``facing_clear`` stems of it open.**

    A construction rule, not a measured one: the reference population is
    drawn at one weight (every face's ``usWeightClass`` is 400 or 500), so
    no row says how a slab face's inner serifs behave as its stems thicken
    or its counters narrow.  Each wing is drawn at its measured reach where
    the two reaches leave at least ``facing_clear`` stems (:data:`DEFAULTS`)
    clear between their tips; where they do not, both wings are shortened
    in proportion to their reaches until they do, and to nothing where the
    strokes themselves stand closer than that.  Without it
    the n's and h's inner foot wings met under the arch from 1.15 times the
    slab's weight and closed the space between them into a counter the
    letter does not have, and the k's, x's, v's and y's, A's, K's and X's
    from 1.25 to 1.4.

    "On one line" is read off the sites: two slabs lying along parallel
    planes (their ``across`` parallel) on the same side (their ``into``
    alike) whose depths overlap -- each slab occupies the band from its face
    to its bracket's top, and two slabs whose bands share any of it are in
    each other's way along the plane: two feet on the baseline, and the two
    arm serifs hanging and rising toward each other between the E's or the
    F's arms, whose ends stand at different reaches.  Only neighbours along
    the plane face each other.
    """
    stem = float(glyph.style.stem_width)
    clear = _number(glyph, "facing_clear") * stem
    out = [list(item) for item in specs]
    groups: list[list[int]] = []
    for index, (_where, spec) in enumerate(specs):
        site = spec.site
        for group in groups:
            first = specs[group[0]][1].site
            parallel = abs(first.across[0] * site.across[1]
                           - first.across[1] * site.across[0]) < 1e-6
            alike = (first.into[0] * site.into[0]
                     + first.into[1] * site.into[1]) > 0.999
            offset = ((site.node[0] - first.node[0]) * first.into[0]
                      + (site.node[1] - first.node[1]) * first.into[1])
            depth = min(_depth(specs[group[0]][1]), _depth(spec))
            if parallel and alike and abs(offset) < max(depth, _ON_LINE):
                group.append(index)
                break
        else:
            groups.append([index])
    for group in groups:
        if len(group) < 2:
            continue
        first = specs[group[0]][1].site
        axis = (abs(first.across[0]), abs(first.across[1]))
        order = sorted(group, key=lambda i: _wings_along(out[i][1], axis)[0])
        for low, high in zip(order, order[1:]):
            _, _, low_edge, low_wing = _wings_along(out[low][1], axis)
            high_edge, high_wing, _, _ = _wings_along(out[high][1], axis)
            room = max(0.0, high_edge - low_edge - clear)
            if low_wing + high_wing <= room:
                continue
            share = room / (low_wing + high_wing)
            out[low][1] = _with_wing(out[low][1], axis, True, low_wing * share)
            out[high][1] = _with_wing(out[high][1], axis, False,
                                      high_wing * share)
    return [(where, spec) for where, spec in out]


# ---------------------------------------------------------------------------
# the renderer
# ---------------------------------------------------------------------------

def render(glyph: ResolvedGlyph, *,
           tolerance: float = grotesque.DEFAULT_TOLERANCE,
           band: Sequence[float] = DEFAULT_BAND) -> RenderedGlyph:
    """Render one resolved glyph as a serif face."""
    from phene_type import hygiene

    glyph = _level_slabbed_ends(glyph)      # rule 11
    body = grotesque.render(glyph, tolerance=tolerance, band=band)
    serifs = tuple(slab.contour for slab in _slab_sites_as_cut(glyph))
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
    # rule 7's third clause: a shared head stands flush on its line
    cuts = _shared_head_cuts(glyph, grotesque._build_strokes(glyph))
    if cuts:
        merged = hygiene.normalize_directions(
            hygiene.difference(merged, cuts))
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
    #: Rule 10 holds a slab's reach at the style's own weight, so at a
    #: lighter stem a slab on the body's edge stands past the contract's
    #: one drawn stem by its reach less that stem -- always less than the
    #: reach itself.  0.1 em holds the longest reach any serif genome
    #: states on a frame edge (the cap head, 0.92 of the own cap stem: 87
    #: units on serif-slab, 92 on the transitional draft) at any weight;
    #: measured past the one stem at weights 0.4, 0.3 and 0.2 of
    #: serif-slab's own, 49.8, 59.3 and 68.8 units (N, J, M, U, H).
    relaxes = Relaxations(ink_reach=0.1)

    def __init__(self, *, tolerance: float = grotesque.DEFAULT_TOLERANCE,
                 band: Sequence[float] = DEFAULT_BAND) -> None:
        self.tolerance = float(tolerance)
        self.band = (float(band[0]), float(band[1]))

    def render(self, glyph: ResolvedGlyph) -> RenderedGlyph:
        return render(glyph, tolerance=self.tolerance, band=self.band)
