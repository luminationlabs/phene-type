#!/usr/bin/env python3
"""Official probe: the ampersand.

What this probe is for
----------------------
The ampersand is one stroke that crosses itself: a small upper loop, a
larger lower bowl, an arm leaving to the right at about mid height and a
leg running down to the lower right.  The project decided
(2026-09-15) that it ships a common default plus a tagged
alternate.  This probe says which form the population draws -- whether the
upper loop closes -- and then measures the default form's every placement
over the same 72-face wide2 bound population every other probe reads,
before the description is written.

The census that preceded this pre-registration found every one of the 72
faces drawing the same roman construction.  There is no Et-style ampersand
in the population, so the two forms are not two lineages: they are the
same shape with the upper loop closed or left open.

What is measured, and why each row exists
-----------------------------------------
* **the form**: ``ampersand_closed_share`` is 1 on a face whose mark has
  two closed counters and 0 otherwise, so its mean is the population's
  share of the closed form, which the default follows.  The open-top form
  keeps the lower bowl and loses the upper one; one face (a single
  grotesque) closes neither, and reads 0 with the open-top group because it
  does not draw the default's upper counter either.
* **the box**: ``ampersand_ink_width_over_cap_height``,
  ``ampersand_top_`` and ``ampersand_foot_over_cap_height``.
* **the pinch's COLUMN** (``ampersand_pinch_h_over_ink_width``), read
  from the two COUNTERS: the column where the lower counter's top boundary
  and the upper counter's bottom boundary come closest.  In practice that
  column is where the upper loop's counter bottoms out -- it coincides
  with the upper counter's nadir on 55 of the 57 faces that have one --
  and it locates the crossing on every one of them.  Its HEIGHT is not a
  row: the gap being bisected is 0.72 to 2.35 lowercase stems of solid
  ink, its midpoint drifts low exactly where that band is thickest
  (corr -0.385, 0.05 to 0.10 of cap on six serif faces against a spread of
  0.030), and the upper loop's own bottom wall already states the height
  to within 0.005 of cap.  A row whose precision is worse than its spread
  advertises is worse than no row.  Its first
  pre-registration read the widest run in a band instead, and the first run
  withdrew it: on 23 faces of the 72, 20 of them serif, the widest run
  there is the arm's horizontal stroke and not the merge, so the row would
  have entered the ledger meaning the crossing while carrying the arm on a
  third of the population.  The recipe above asks the counters where the
  loops pinch the white between them to nothing, which is the crossing's
  own definition and owes nothing to how wide a stroke happens to be.
* **the join**, at last, on the fifth recipe: the glyph's SKELETON
  (``tools/skeleton.py``).  Four ink recipes could not find where the
  diagonal and the bowl's rising side cross, because the two strokes are one
  run there on nearly every face; the thinned ridge's meetings are the
  letter's crossings whatever the ink does, and the lowest one in the join's
  window is the join (``ampersand_join_h_over_ink_width``,
  ``ampersand_join_v_over_cap_height``, 64 faces of 72).  With the join
  located, TEST-PLAN section b's own window is read there
  (``ampersand_join_density_ratio``): the population's density at a SHALLOW
  cross, a quantity the evaluator's cross band was never measured on.  The
  position rows are the control for the resolver's ``crossing(diagonal,
  bowl)``; the density row moves no band, because a band is moved by a rule
  designed from a reading and not by the reading.
* **the lower bowl**, read on the CENTRELINE about its counter, as the at
  sign's inner bowl is: its left and right walls
  (``ampersand_lower_left_h_``/``_right_h_over_ink_width``) at the
  counter's own centre height (``ampersand_lower_v_over_cap_height``), and
  its top and bottom walls (``ampersand_lower_top_v_``/
  ``_bottom_v_over_cap_height``) on the counter's centre column.  Every
  face that draws a lower counter lands here, whichever form it draws.
* **the upper bowl**, the same five readings about the upper counter
  (``ampersand_upper_left_h_``, ``_right_h_``, ``_v_``, ``_top_v_``,
  ``_bottom_v_``).  Only the closed form has one, so these are measured
  over that subset and land flagged as such.
* **the arm is a form, and measured as one.**  A first recipe read it on
  every closed-form face and caught the upper loop's right side on the
  twenty that draw no separable arm, so ``ampersand_armed_share`` counts
  which faces draw one (37 of 57) and the arm's height and reach
  (``ampersand_arm_v_over_cap_height``, ``ampersand_arm_h_over_ink_width``)
  are read over those faces alone -- the asterisk's path for a form a
  minority draws.  The default draws it: the bowl runs on past the
  crossing and out to the arm's tip.
* **the leg**: where its free end sits across the width
  (``ampersand_leg_h_over_ink_width``).  Its height is not a row of its
  own -- the leg reaches the ink's bottom on every face that draws one
  (within 0.033 of cap, median 0.012), which ``ampersand_foot_`` states.
* **the weight**: ``ampersand_bowl_wall_over_lc_stem``, the lower bowl's
  stroke over the lowercase stem; the answer to the role that draws it,
  consumed by nothing.  The leg's own stroke was pre-registered beside it
  and withdrawn: read at the leg's end it steps off a flat terminal or a
  serif foot and lands anywhere between 0.06 and 3.50 of a stem.

Geometry
--------
Every reading is taken on the OVERLAP-REMOVED outline.  A contour is how a
font happens to have been exported and not a part of the letterform; the
measuring stick is the shape as it renders.  ``measure_wide.ALL_CHARS``
covers the symbols, so ``WideProfile`` hands this probe cleaned geometry
for ``&`` the way it always has for the letters, and the counter census
this probe's form row rests on is a census of holes in the rendered shape.

Pre-registration
----------------
``METHOD`` is the pre-registration document, written before the official
run.  It was AMENDED ONCE, after that run and before any row reached the
ledger.  Five of the 22 rows pre-registered -- the crossing's two, the
arm's two and the leg's stroke -- were withdrawn, each because the run
showed the recipe catching a different feature on different faces; the
leg's surviving row was re-keyed from the lower counter's right edge to
its centre, which recovers two faces drawing a plain leg under an
unusually wide bowl; and the pinch's COLUMN was RE-STATED on a new
recipe, written here before it was run -- the first asked the ink how wide
its runs were, this one asks the counters where they pinch -- while the
crossing's height stayed withdrawn, the re-stated recipe having carried it
no better than the first.  What was
withdrawn is recorded above rather than deleted, and no other surviving
row had its recipe touched.  ``DOMAINS`` types every landed row, ``SUBSET`` names the rows measured
over part of the population and what that part is, and ``EXPECTED`` is the
reproduction guard's table over the replication set (one medoid per style
class, addressed by ROLE and never by face name).

``METHOD`` was AMENDED A SECOND TIME on 2026-09-21, after the character had
landed on the resolver's crossing: the three join rows were added on the
skeleton recipe, each written in ``METHOD`` before the run.  No existing
row's recipe was touched and the guard reproduced every prior cell before
the three new ones were recorded beside them.

    python tools/measure_ampersand.py --check   # reproduction guard
    python tools/measure_ampersand.py           # -> ampersand.json

The rows this probe produces reach ``verdicts.json`` through
``tools/regenerate_evidence.py``, which regenerates that artifact whole
from every probe's ``official_run()``.
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

import probe                                          # noqa: E402
import measure_wide as mw                             # noqa: E402
import skeleton                                       # noqa: E402
from measure_asterisk import _coverage                # noqa: E402  the section-b window reader

ROOT, WIDE, REFDATA = probe.ROOT, probe.WIDE, probe.REFDATA

#: how many scanlines and columns the extreme searches take.
STEPS = 240

#: the smallest angle, in degrees, at which two fitted centrelines are taken
#: to cross (METHOD, "the join").  Below it the two lines are near-parallel
#: and their meeting point is wherever the noise put it, so the face is
#: absent from both join rows rather than guessed at.
MIN_JOIN_DEGREES = 5.0

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry is measure_wide.WideProfile's: the ink bounding "
        "box comes from the ORIGINAL outline (a BoundsPen on the uncleaned "
        "glyph) and the scanlines and flattened contours run from the same "
        "cached geometry every other probe reads, which for the ampersand "
        "is OVERLAP-REMOVED -- the shape as it renders, not the contours a "
        "font was exported with.  Every quantity is a within-font ratio -- "
        "a length over the face's own cap height or lowercase stem, or a "
        "position over the mark's own ink width.  Vertical positions are "
        "font-unit heights above the BASELINE over cap height, signed.  A "
        "face that does not draw the ampersand, or draws it with an empty "
        "outline, is absent from every row."),
    "the counters": (
        "a flattened contour whose box lies inside another contour's box is "
        "a counter.  The ampersand's counters are ordered by the height of "
        "their box centre: the LOWER counter is the lowest and the UPPER "
        "counter the highest.  A face with two is drawing the closed form; "
        "a face with one is drawing the open-top form, and its one counter "
        "is the lower bowl's; a face with none draws neither counter and "
        "reads 0 for the form."),
    "the form": (
        "`ampersand_closed_share` is 1 when the mark has two counters and 0 "
        "otherwise."),
    "the bowls": (
        "each counter is read the way the at sign's inner counter is.  On "
        "the scanline at the counter's v centre, the nearest run left of "
        "the counter's h centre is the bowl's left wall and the nearest run "
        "right of it is its right wall; their midpoints over the ink width "
        "from the left edge are the `_left_h_` and `_right_h_over_ink_"
        "width` rows, and that scanline's own height over cap is the `_v_"
        "over_cap_height` row, the height the two walls are stated at.  On "
        "the column at the counter's h centre the nearest run below the "
        "counter's centre and the nearest run above it give the `_bottom_v_"
        "` and `_top_v_over_cap_height` rows as their midpoints over cap.  "
        "The lower bowl's left wall run's width over the lowercase stem is "
        "`ampersand_bowl_wall_over_lc_stem`."),
    "the crests": (
        "a loop drawn as one stroke needs the column its curve turns on, "
        "which is the at sign's `at_bowl_crown_h_over_ink_width` asked of "
        "each bowl here.  Over 240 columns across the counter's own h "
        "range, the column whose run ABOVE the counter reaches highest is "
        "`ampersand_upper_crown_h_over_ink_width`, and the column whose "
        "run BELOW the counter reaches lowest is `ampersand_lower_keel_h_"
        "over_ink_width`.  The crown is read on the upper counter and the "
        "keel on the lower, so the crown follows the closed form and the "
        "keel every face that draws a lower bowl."),
    "the pinch": (
        "the pinch's COLUMN is read from the counters rather than from "
        "the ink: over 240 columns spanning the two counters' shared h "
        "range, the column where the LOWER counter's top boundary and the "
        "UPPER counter's bottom boundary are closest is `ampersand_cross_"
        "h_over_ink_width`.  Stated this way because the crossing is the "
        "place the two loops pinch the white between them to nothing, "
        "which is a fact about the counters and not about how wide a run "
        "happens to be -- the reading the first pre-registration took, and "
        "the one it was amended to drop.  The crossing's HEIGHT is not "
        "read: the gap this column bisects is 0.72 to 2.35 lowercase "
        "stems of ink, and a midpoint of that is a worse statement of the "
        "height than the upper loop's own bottom wall already makes.  Read "
        "on the faces drawing the closed form, which are the faces having "
        "both counters."),
    "the arm": (
        "the arm is the free end the stroke rises to after it crosses the "
        "diagonal, and not every face draws one.  Over the scanlines from "
        "the crossing's height up to the upper counter's centre height, "
        "take the scanline whose rightmost run ends furthest right.  When "
        "that scanline is the band's own top the reach was still climbing "
        "where the band ran out: there is no arm, and what the search "
        "found is the upper loop's right side, whose widest point is the "
        "counter's centre height by definition.  `ampersand_armed_share` "
        "is 1 when the winning scanline lies INSIDE the band and 0 when "
        "it is the band's top, so its mean is the population's share of "
        "the armed form.  On the armed faces alone, that scanline's "
        "height over cap is `ampersand_arm_v_over_cap_height` and the "
        "run's END over the ink width `ampersand_arm_h_over_ink_width`.  "
        "Measuring the arm over the faces that draw one is the asterisk's "
        "six-pointed path: a form a minority draws states its own "
        "magnitudes over its own faces or it is not shipped.  The share "
        "is read on the closed form, whose upper counter gives the band "
        "its top."),
    "the leg": (
        "the leg is the free end at the lower right.  Below the lower "
        "counter's top wall, the lowest scanline carrying ink right of "
        "the lower counter's h CENTRE gives the leg's end, and that run's "
        "midpoint over the ink width is `ampersand_leg_h_over_ink_width`.  "
        "Keyed to the counter's centre and not to its right edge: keyed to "
        "the edge, a face whose lower bowl is wider than most carries no "
        "run beyond it and loses a leg it plainly draws."),
    "refusal": (
        "a reading that cannot be taken -- no counter where one is "
        "required, no run where the recipe names one, a zero-width "
        "denominator -- is omitted for that face rather than guessed, and "
        "the row lands over the faces that could be read."),
    "subset": (
        "the five upper-bowl rows are measured over the faces drawing the "
        "closed form.  That is 57 of 72, which clears the analyser's "
        "half-population floor, so they land as ordinary rows; the subset "
        "declaration records what they were measured over, which is not "
        "the whole population."),
    "the join, located": (
        "read from the glyph's SKELETON (tools/skeleton.py) and not from its "
        "ink, which is where the four withdrawn recipes above looked: the "
        "thinned ridge's meetings -- three or more branches by crossing "
        "number -- are the letter's crossings, and the join is the LOWEST "
        "meeting in its own window, 0.45 to 0.80 of the ink width and 0.15 "
        "to 0.45 of cap; the pinch sits above that window on every face.  "
        "Its column over the ink width and its height over cap are "
        "`ampersand_join_h_over_ink_width` and `ampersand_join_v_over_cap_"
        "height`.  The window is a locator and states no magnitude: the "
        "rows say where the meeting IS.  A face with no meeting in it is "
        "absent from all three join rows."),
    "the join's density": (
        "TEST-PLAN section b's probe, exactly as `evaluate.junctions` applies "
        "it to our own glyph: the mean ink coverage of a square window 1.5 "
        "lowercase stems on a side centred on the join, over the same window "
        "centred on the join's LONGER through-stroke at the point farthest "
        "from every node.  On this letter that stroke is the bowl, and on a "
        "reference face the point is the skeleton pixel at or below the "
        "join's height that is farthest from every meeting and free end.  "
        "Each coverage is the mean over 64 scanlines of the ink length "
        "inside the window over its side (measure_asterisk's reader).  Two "
        "refusals, decided before any face was read: a denominator point "
        "nearer than the window's half-diagonal to any meeting or end, or a "
        "join window reaching below the ink's bottom, omits the face -- the "
        "evaluator scores such a junction leniently; a population row does "
        "not guess.  The row is `ampersand_join_density_ratio`."),
    "what the join rows are for": (
        "the density row is the population's answer to a question the "
        "evaluator asks of OUR glyph with a band measured elsewhere: the "
        "cross band (0.95 to 1.385, hard cap 1.45) was read at x's oblique "
        "crossing on three faces, and our join reads 1.459 at a crossing "
        "the population draws SHALLOW -- one run over a sixth of the cap "
        "height.  This row moves no band: a band is moved by a rule designed "
        "from a reading, never by the reading itself, and until such a rule "
        "exists the join stays pinned where it reads.  The two position rows "
        "are the CONTROL for `crossing(diagonal, bowl)`: where the "
        "resolver's found node stands against where the population's "
        "meeting stands."),
}

#: the rows this probe lands, in the order they are published.
LANDED: Tuple[str, ...] = (
    "ampersand_closed_share",
    "ampersand_ink_width_over_cap_height",
    "ampersand_top_over_cap_height",
    "ampersand_foot_over_cap_height",
    "ampersand_lower_left_h_over_ink_width",
    "ampersand_lower_right_h_over_ink_width",
    "ampersand_lower_v_over_cap_height",
    "ampersand_lower_top_v_over_cap_height",
    "ampersand_lower_bottom_v_over_cap_height",
    "ampersand_lower_keel_h_over_ink_width",
    "ampersand_upper_left_h_over_ink_width",
    "ampersand_upper_right_h_over_ink_width",
    "ampersand_upper_v_over_cap_height",
    "ampersand_upper_top_v_over_cap_height",
    "ampersand_upper_bottom_v_over_cap_height",
    "ampersand_upper_crown_h_over_ink_width",
    "ampersand_pinch_h_over_ink_width",
    "ampersand_armed_share",
    "ampersand_arm_v_over_cap_height",
    "ampersand_arm_h_over_ink_width",
    "ampersand_leg_h_over_ink_width",
    "ampersand_bowl_wall_over_lc_stem",
    "ampersand_join_h_over_ink_width",
    "ampersand_join_v_over_cap_height",
    "ampersand_join_density_ratio",
)

_TYPING: Dict[str, Tuple[str, str, str, str, str]] = {
    "ampersand_closed_share": (
        "ratio", "ink", "none", "none (a share)",
        "1 on a face whose ampersand has two closed counters, 0 otherwise: "
        "the population's share of the closed form, which the default follows"),
    "ampersand_ink_width_over_cap_height": (
        "ink-width", "ink", "h", "cap height", "the ampersand's ink width"),
    "ampersand_top_over_cap_height": (
        "v-position", "ink", "v", "cap height", "the ampersand's ink top"),
    "ampersand_foot_over_cap_height": (
        "v-position", "ink", "v", "cap height", "the ampersand's ink bottom"),
    "ampersand_lower_left_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width",
        "the lower bowl's left wall on the centreline"),
    "ampersand_lower_right_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width",
        "the lower bowl's right wall on the centreline"),
    "ampersand_lower_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the lower counter's centre height: where its two walls are read"),
    "ampersand_lower_top_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the lower bowl's top wall on the centreline"),
    "ampersand_lower_bottom_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the lower bowl's bottom wall on the centreline"),
    "ampersand_upper_left_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width",
        "the upper loop's left wall on the centreline"),
    "ampersand_upper_right_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width",
        "the upper loop's right wall on the centreline"),
    "ampersand_upper_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the upper counter's centre height: where its two walls are read"),
    "ampersand_upper_top_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the upper loop's top wall on the centreline"),
    "ampersand_upper_bottom_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the upper loop's bottom wall on the centreline"),
    "ampersand_upper_crown_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width",
        "the column the upper loop's top wall crests on"),
    "ampersand_lower_keel_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width",
        "the column the lower bowl's bottom wall keels on"),
    "ampersand_pinch_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width",
        "the column at which the two counters pinch closest, which is where "
        "the upper loop's counter bottoms out: the crossing's column"),
    "ampersand_armed_share": (
        "ratio", "ink", "none", "none (a share)",
        "1 on a face whose stroke rises to an arm after the crossing, 0 on "
        "one whose loop is the widest ink above it: the population's share "
        "of the armed form, which the default follows"),
    "ampersand_arm_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the height the arm's free end reaches furthest right at"),
    "ampersand_arm_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width",
        "how far right the arm's free end reaches"),
    "ampersand_leg_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width",
        "the leg's free end on the centreline, across the width"),
    "ampersand_bowl_wall_over_lc_stem": (
        "ratio", "ink", "none", "the lowercase stem",
        "the lower bowl's stroke over the lowercase stem: the answer to the "
        "role that draws it; consumed by nothing"),
    "ampersand_join_h_over_ink_width": (
        "h-position", "centreline", "h", "own ink width",
        "the join -- where the diagonal and the bowl's rising side cross -- as "
        "the lowest meeting of the glyph's skeleton in its window; the "
        "control for the node the resolver finds by crossing(diagonal, bowl)"),
    "ampersand_join_v_over_cap_height": (
        "v-position", "centreline", "v", "cap height",
        "the height of that same meeting"),
    "ampersand_join_density_ratio": (
        "ratio", "ink", "none", "the same window on the bowl, far from any node",
        "TEST-PLAN section b's junction density at the join, read on the "
        "reference face with the evaluator's own 1.5-stem window: the "
        "population's reading of a SHALLOW cross, which the cross band was "
        "never measured on"),
}

DOMAINS: Dict[str, Dict[str, object]] = {
    name: {"axis": axis, "cross_subject": False, "domain": domain, "note": note,
           "reference": reference, "space": space, "subject": "ampersand"}
    for name, (domain, space, axis, reference, note) in _TYPING.items()
}

#: the rows measured over a SUBSET of the population, and what the subset is.
SUBSET: Dict[str, str] = {
    **{name: "the faces drawing the closed form" for name in (
        "ampersand_upper_left_h_over_ink_width",
        "ampersand_upper_right_h_over_ink_width",
        "ampersand_upper_v_over_cap_height",
        "ampersand_upper_top_v_over_cap_height",
        "ampersand_upper_bottom_v_over_cap_height",
        "ampersand_upper_crown_h_over_ink_width",
        "ampersand_pinch_h_over_ink_width",
        "ampersand_armed_share",
    )},
    **{name: "the faces drawing an arm" for name in (
        "ampersand_arm_v_over_cap_height",
        "ampersand_arm_h_over_ink_width",
    )},
}

#: the reproduction guard's table: this module's own `measure_face` over the
#: replication set, addressed by ROLE.  Filled from the first run of this
#: code over that set; it can only change if this code changes, or if the
#: population's own selection rule answers differently.
EXPECTED: Dict[str, Dict[str, float]] = {'ampersand_arm_h_over_ink_width': {'serif-representative': 1.0},
 'ampersand_arm_v_over_cap_height': {'serif-representative': 0.566013},
 'ampersand_armed_share': {'grotesque-representative': 0.0,
                           'serif-representative': 1.0},
 'ampersand_bowl_wall_over_lc_stem': {'geometric-representative': 0.999723,
                                      'grotesque-representative': 1.032017,
                                      'humanist-representative': 1.014902,
                                      'serif-representative': 1.019167},
 'ampersand_closed_share': {'geometric-representative': 0.0,
                            'grotesque-representative': 1.0,
                            'humanist-representative': 0.0,
                            'serif-representative': 1.0},
 'ampersand_foot_over_cap_height': {'geometric-representative': -0.012085,
                                    'grotesque-representative': -0.013423,
                                    'humanist-representative': -0.011165,
                                    'serif-representative': -0.01791},
 'ampersand_ink_width_over_cap_height': {'geometric-representative': 0.79003,
                                         'grotesque-representative': 0.79396,
                                         'humanist-representative': 0.920447,
                                         'serif-representative': 0.98806},
 'ampersand_join_density_ratio': {'grotesque-representative': 1.392892,
                                  'humanist-representative': 1.409306,
                                  'serif-representative': 1.239416},
 'ampersand_join_h_over_ink_width': {'grotesque-representative': 0.722222,
                                     'humanist-representative': 0.688889,
                                     'serif-representative': 0.651408},
 'ampersand_join_v_over_cap_height': {'grotesque-representative': 0.180913,
                                      'humanist-representative': 0.213747,
                                      'serif-representative': 0.183502},
 'ampersand_leg_h_over_ink_width': {'geometric-representative': 0.624089,
                                    'grotesque-representative': 0.907077,
                                    'humanist-representative': 0.928403,
                                    'serif-representative': 0.865361},
 'ampersand_lower_bottom_v_over_cap_height': {'geometric-representative': 0.038522,
                                              'grotesque-representative': 0.03929,
                                              'humanist-representative': 0.041038,
                                              'serif-representative': 0.032022},
 'ampersand_lower_keel_h_over_ink_width': {'geometric-representative': 0.443885,
                                           'grotesque-representative': 0.402422,
                                           'humanist-representative': 0.325834,
                                           'serif-representative': 0.325572},
 'ampersand_lower_left_h_over_ink_width': {'geometric-representative': 0.071796,
                                           'grotesque-representative': 0.078778,
                                           'humanist-representative': 0.069852,
                                           'serif-representative': 0.071295},
 'ampersand_lower_right_h_over_ink_width': {'geometric-representative': 0.808795,
                                            'grotesque-representative': 0.623759,
                                            'humanist-representative': 0.602392,
                                            'serif-representative': 0.542559},
 'ampersand_lower_top_v_over_cap_height': {'geometric-representative': 0.520393,
                                           'grotesque-representative': 0.513474,
                                           'humanist-representative': 0.499747,
                                           'serif-representative': 0.514225},
 'ampersand_lower_v_over_cap_height': {'geometric-representative': 0.279456,
                                       'grotesque-representative': 0.272523,
                                       'humanist-representative': 0.291347,
                                       'serif-representative': 0.299442},
 'ampersand_pinch_h_over_ink_width': {'grotesque-representative': 0.366485,
                                      'serif-representative': 0.315228},
 'ampersand_top_over_cap_height': {'geometric-representative': 1.012085,
                                   'grotesque-representative': 1.009396,
                                   'humanist-representative': 1.011165,
                                   'serif-representative': 1.023881},
 'ampersand_upper_bottom_v_over_cap_height': {'grotesque-representative': 0.511243,
                                              'serif-representative': 0.514437},
 'ampersand_upper_crown_h_over_ink_width': {'grotesque-representative': 0.410195,
                                            'serif-representative': 0.369817},
 'ampersand_upper_left_h_over_ink_width': {'grotesque-representative': 0.180877,
                                           'serif-representative': 0.175575},
 'ampersand_upper_right_h_over_ink_width': {'grotesque-representative': 0.635152,
                                            'serif-representative': 0.547187},
 'ampersand_upper_top_v_over_cap_height': {'grotesque-representative': 0.957354,
                                           'serif-representative': 0.991009},
 'ampersand_upper_v_over_cap_height': {'grotesque-representative': 0.757613,
                                       'serif-representative': 0.783756}}


# --------------------------------------------------------------------------
# geometry helpers
# --------------------------------------------------------------------------

def _mid(run) -> float:
    return (run[0] + run[1]) / 2.0


def _contour_box(contour) -> Tuple[float, float, float, float]:
    xs = [p[0] for p in contour]
    ys = [p[1] for p in contour]
    return min(xs), min(ys), max(xs), max(ys)


def _counter_contours(
        gg) -> List[Tuple[Tuple[float, float, float, float], list]]:
    """``[(box, contour)]`` for the counters, lowest box centre first.

    A flattened contour whose box lies inside another contour's box is a
    counter (METHOD, "the counters"); ordering by box centre height makes the
    first the LOWER counter and the last the UPPER one.
    """
    boxes = [_contour_box(c) for c in gg.contours]
    inner = [(b, gg.contours[i]) for i, b in enumerate(boxes)
             if any(j != i and o[0] <= b[0] and o[1] <= b[1]
                    and o[2] >= b[2] and o[3] >= b[3]
                    for j, o in enumerate(boxes))]
    return sorted(inner, key=lambda bc: (bc[0][1] + bc[0][3]) / 2.0)


def _counters(gg) -> List[Tuple[float, float, float, float]]:
    """The counter boxes, lowest box centre first."""
    return [box for box, _ in _counter_contours(gg)]


def _white_span(gg, contour, x) -> Optional[Tuple[float, float]]:
    """The counter's own white span on the vertical line at ``x``.

    The counter contour encloses white, so its interior at that column -- the
    same flattened geometry, scanned with the same nonzero rule -- is the span
    whose ends are the counter's bottom and top boundary there.  A column the
    counter does not reach has none.
    """
    runs = gg._runs([contour], x, 1)
    if not runs:
        return None
    return min(r[0] for r in runs), max(r[1] for r in runs)


def _meet(a: Tuple[Tuple[float, float], Tuple[float, float]],
          b: Tuple[Tuple[float, float], Tuple[float, float]],
          ) -> Optional[Tuple[float, float]]:
    """Where the line through ``a``'s two points meets the line through ``b``'s.

    ``None`` when the two meet at less than ``MIN_JOIN_DEGREES`` -- which
    covers the parallel case -- because a shallow crossing places its own
    meeting point wherever the two midpoints happened to fall (METHOD, "the
    join").
    """
    (ax0, ay0), (ax1, ay1) = a
    (bx0, by0), (bx1, by1) = b
    u = (ax1 - ax0, ay1 - ay0)
    v = (bx1 - bx0, by1 - by0)
    cross = u[0] * v[1] - u[1] * v[0]
    nu = math.hypot(*u)
    nv = math.hypot(*v)
    if not nu or not nv:
        return None
    # the ACUTE angle between the two directions, which is the crossing's own
    # angle whichever way round each was walked.
    sin = abs(cross) / (nu * nv)
    cos = abs(u[0] * v[0] + u[1] * v[1]) / (nu * nv)
    if math.degrees(math.atan2(sin, cos)) < MIN_JOIN_DEGREES:
        return None
    t = ((bx0 - ax0) * v[1] - (by0 - ay0) * v[0]) / cross
    return ax0 + t * u[0], ay0 + t * u[1]


def _nearest_left(runs, x) -> Optional[Tuple[float, float]]:
    return max((r for r in runs if r[1] <= x), key=lambda r: r[1],
               default=None)


def _nearest_right(runs, x) -> Optional[Tuple[float, float]]:
    return min((r for r in runs if r[0] >= x), key=lambda r: r[0],
               default=None)


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    cap, lcs = profile.cap, profile.lc_stem
    gg = profile.g("&")
    if not cap or gg is None or gg.bounds is None:
        return out
    x0, y0, x1, y1 = gg.bounds
    width, height = x1 - x0, y1 - y0
    if width <= 0 or height <= 0:
        return out

    # -- the counters and the form -----------------------------------------
    found = _counter_contours(gg)
    counters = [box for box, _ in found]
    lower = counters[0] if counters else None
    upper = counters[-1] if len(counters) >= 2 else None
    lower_top: Optional[float] = None
    out["ampersand_closed_share"] = 1.0 if len(counters) == 2 else 0.0

    # -- the box -------------------------------------------------------------
    out["ampersand_ink_width_over_cap_height"] = round(width / cap, 6)
    out["ampersand_top_over_cap_height"] = round(y1 / cap, 6)
    out["ampersand_foot_over_cap_height"] = round(y0 / cap, 6)

    # -- the bowls -----------------------------------------------------------
    for name, counter in (("lower", lower), ("upper", upper)):
        if counter is None:
            continue
        cl, cb, cr, ct = counter
        ccx, ccy = (cl + cr) / 2.0, (cb + ct) / 2.0
        out[f"ampersand_{name}_v_over_cap_height"] = round(ccy / cap, 6)
        runs = gg.h_runs(ccy)
        left = _nearest_left(runs, ccx)
        right = _nearest_right(runs, ccx)
        if left is not None:
            out[f"ampersand_{name}_left_h_over_ink_width"] = round(
                (_mid(left) - x0) / width, 6)
            if name == "lower" and lcs:
                out["ampersand_bowl_wall_over_lc_stem"] = round(
                    (left[1] - left[0]) / lcs, 6)
        if right is not None:
            out[f"ampersand_{name}_right_h_over_ink_width"] = round(
                (_mid(right) - x0) / width, 6)
        column = gg.v_runs(ccx)
        below = max((r for r in column if r[1] <= ccy), key=lambda r: r[1],
                    default=None)
        above = min((r for r in column if r[0] >= ccy), key=lambda r: r[0],
                    default=None)
        if below is not None:
            out[f"ampersand_{name}_bottom_v_over_cap_height"] = round(
                _mid(below) / cap, 6)
        if above is not None:
            out[f"ampersand_{name}_top_v_over_cap_height"] = round(
                _mid(above) / cap, 6)
            if name == "lower":
                lower_top = _mid(above)

        # -- the crests ------------------------------------------------------
        # the at sign's crown recipe asked of each bowl (METHOD, "the
        # crests"): over STEPS columns across the counter's own h range, the
        # column whose run ABOVE the counter reaches highest is the UPPER
        # loop's crown, and the column whose run BELOW it reaches lowest is
        # the LOWER bowl's keel.
        crest: Optional[Tuple[float, float]] = None
        for i in range(STEPS):
            x = cl + (cr - cl) * (i + 0.5) / STEPS
            runs_v = gg.v_runs(x)
            if name == "upper":
                over = min((r for r in runs_v if r[0] >= ccy),
                           key=lambda r: r[0], default=None)
                if over is not None and (crest is None or over[1] > crest[0]):
                    crest = (over[1], x)
            else:
                under = max((r for r in runs_v if r[1] <= ccy),
                            key=lambda r: r[1], default=None)
                if under is not None and (crest is None or under[0] < crest[0]):
                    crest = (under[0], x)
        if crest is not None:
            crest_row = ("ampersand_upper_crown_h_over_ink_width"
                         if name == "upper"
                         else "ampersand_lower_keel_h_over_ink_width")
            out[crest_row] = round((crest[1] - x0) / width, 6)

    # -- the crossing --------------------------------------------------------
    # over STEPS columns spanning the two counters' shared h range, the column
    # where the LOWER counter's top boundary and the UPPER counter's bottom
    # boundary come closest, and the middle of that gap (METHOD, "the
    # crossing").  Read on the faces drawing the closed form: the ones having
    # both counters.
    if len(found) == 2:
        (lo_box, lo_c), (up_box, up_c) = found
        span0, span1 = max(lo_box[0], up_box[0]), min(lo_box[2], up_box[2])
        best: Optional[Tuple[float, float, float]] = None
        if span1 > span0:
            for i in range(STEPS):
                x = span0 + (span1 - span0) * (i + 0.5) / STEPS
                lo_span = _white_span(gg, lo_c, x)
                up_span = _white_span(gg, up_c, x)
                if lo_span is None or up_span is None:
                    continue
                gap = up_span[0] - lo_span[1]
                if best is None or gap < best[0]:
                    best = (gap, x, (lo_span[1] + up_span[0]) / 2.0)
        if best is not None:
            out["ampersand_pinch_h_over_ink_width"] = round(
                (best[1] - x0) / width, 6)

            # -- the arm -----------------------------------------------------
            # over STEPS scanlines from the CROSSING'S HEIGHT -- the midpoint
            # of the minimal counter gap, which the block above just found --
            # up to the UPPER counter's centre height, the scanline whose
            # RIGHTMOST run ends furthest right (METHOD, "the arm").  When
            # that scanline is the band's own TOP the reach was still
            # climbing where the band ran out: no arm, and what the search
            # found is the upper loop's right side.  `ampersand_armed_share`
            # is that test; the arm's `_v_` (the winning scanline's height)
            # and `_h_` (that run's END, the reach, not its middle) rows are
            # published only on the faces the share calls armed.
            band0 = best[2]
            band1 = (up_box[1] + up_box[3]) / 2.0
            reach: Optional[Tuple[float, float, int]] = None
            if band1 > band0:
                for i in range(STEPS):
                    y = band0 + (band1 - band0) * (i + 0.5) / STEPS
                    runs = gg.h_runs(y)
                    if not runs:
                        continue
                    end = max(r[1] for r in runs)
                    if reach is None or end > reach[0]:
                        reach = (end, y, i)
            if reach is not None:
                armed = reach[2] != STEPS - 1
                out["ampersand_armed_share"] = 1.0 if armed else 0.0
                if armed:
                    out["ampersand_arm_v_over_cap_height"] = round(
                        reach[1] / cap, 6)
                    out["ampersand_arm_h_over_ink_width"] = round(
                        (reach[0] - x0) / width, 6)

    # -- the leg -------------------------------------------------------------
    # below the lower counter's top wall, the lowest scanline carrying ink
    # right of that counter's h CENTRE (METHOD, "the leg").
    if lower is not None and lower[3] > y0:
        lcx = (lower[0] + lower[2]) / 2.0
        for i in range(STEPS):
            y = y0 + (lower[3] - y0) * (i + 0.5) / STEPS
            runs = gg.h_runs(y)
            if runs and any(r[0] > lcx for r in runs):
                out["ampersand_leg_h_over_ink_width"] = round(
                    (_mid(runs[-1]) - x0) / width, 6)
                break

    # -- the join, from the skeleton (METHOD, "the join, located") ----------
    graph = skeleton.read(gg)
    skel = graph["skeleton"]
    rows, cols = skel.shape
    to_font = lambda h, v: (x0 + h * width, y0 + v * height)
    meets = [to_font(h, v) for h, v in graph["meetings"]]
    ends = [to_font(h, v) for h, v in graph["ends"]]
    window = [(x, y) for x, y in meets
              if 0.45 <= (x - x0) / width <= 0.80 and 0.15 <= y / cap <= 0.45]
    if window and lcs:
        jx, jy = min(window, key=lambda p: p[1])
        side = 1.5 * lcs
        nodes = meets + ends
        # the bowl's point farthest from every node: the skeleton pixel at or
        # below the join's height with the greatest clearance
        best = None
        for r, c in zip(*skel.nonzero()):
            px, py = to_font(c / cols, 1.0 - r / rows)
            if py > jy:
                continue
            clearance = min(math.hypot(px - nx, py - ny) for nx, ny in nodes)
            if best is None or clearance > best[0]:
                best = (clearance, px, py)
        clear = best is not None and best[0] >= side * math.sqrt(2.0) / 2.0
        if clear and jy - side / 2.0 >= y0:
            reference = _coverage(gg, best[1], best[2], side)
            if reference > 0.0:
                out["ampersand_join_h_over_ink_width"] = round((jx - x0) / width, 6)
                out["ampersand_join_v_over_cap_height"] = round(jy / cap, 6)
                out["ampersand_join_density_ratio"] = round(
                    _coverage(gg, jx, jy, side) / reference, 6)
    return {k: v for k, v in out.items() if v == v}


# --------------------------------------------------------------------------
# the probe
# --------------------------------------------------------------------------

class Ampersand(probe.Probe):
    """The ampersand."""

    module = "measure_ampersand"
    batch = "ampersand"
    out = "ampersand.json"
    landed = LANDED
    order = "landed"
    subset = SUBSET
    #: `argmin` / `argmax` are the LABELS of the faces at a row's extremes,
    #: and no landed row may carry a face name (`tests/test_face_names.py`;
    #: a kept pair writes neutral ids).  Nothing reads them: a row's own
    #: `min` and `max` are the numbers.
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("the ampersand: which form the population draws, and where "
                  "its box, its two bowls and its leg stand")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def official_run(self, **kw):
        """The base's run through ``analyse_landed``: the five upper-bowl rows
        are over the faces drawing the closed form, which clears the
        analyser's floor, so they land as ordinary rows and ``subset`` records
        what they were measured over."""
        sweep = self.sweep()
        rows = self.analyse_landed(sweep.measures)
        landed = self.stamp(rows)
        dropped = self.dropped(landed)
        self.report(landed, dropped)
        return self.header(fonts=sweep.measures, classes=sweep.classes,
                           rows=landed, dropped_rows=dropped,
                           domains=self.domains_for(landed))

    def profile(self, label, klass, path, family):
        """The plainer wide profile: this probe reads boxes and scanlines."""
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {label:26s} {klass:10s} {len(row):2d} readings", flush=True)


PROBE = Ampersand()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
