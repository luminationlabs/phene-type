#!/usr/bin/env python3
"""The serif-craft probe: what a serif IS, measured, feature by feature.

Written to the additive probe
pattern (``tools/measure_digit_variants.py``, ``tools/measure_probe_batch.py``,
``tools/measure_owner_round.py``, ``tools/measure_question_tail.py``): a
pre-registered ``METHOD`` committed BEFORE the official run, a ``--check``
reproduction guard, rows for ``refdata/wide/verdicts.json`` and
``refdata/wide/domains.json``, a ``MANIFEST.md`` entry, and a census whose
facts are asserted rather than narrated.

Why this probe exists
---------------------
``docs/STATUS.md``, *the standing rules*: the language claims to be
serif/sans agnostic --
descriptions carry structure, renderers carry craft -- and nothing has ever
tested that claim with a renderer whose craft is genuinely different.  A serif
renderer is the test.  Before a renderer can draw a serif, somebody has to say
what a serif IS in numbers, and the honest place to get those numbers is the
same 72-face text-face population every other bound row is over: 34 of
those faces are serifs, in three subclasses (old-style 14, transitional 14,
slab 6).

**The population is the WHOLE 72, not the 34.**  Measured over all four style
classes,
"does this face put a serif here" stops being an assumption and becomes a
reading: a sans face's stem foot measures a plateau of 0.0 and an overhang of
0.0 because there is nothing there, and the row then states the serif/sans
contrast in one number instead of asserting it in prose.  It also keeps every
row inside the discipline `tests/test_evidence_completion.py` gates -- n >= 70,
no SUBSET-POPULATION flag, no `population` key.

What was already landed, and is therefore NOT re-measured
---------------------------------------------------------
The bound artifact already carries three of these facts, and a fourth that
fixes the contrast axis.  A second name for a measured quantity is
duplication, so they are re-read on every run, asserted by ``--check``, and
never re-landed:

* ``l_foot_left_over_lc_stem``  -- BANDED, serif mean 0.8945, sans means
  -0.12 to -0.15.  The foot serif's LEFT overhang.
* ``l_foot_right_over_lc_stem`` -- FREE, serif mean 0.9038.  Its RIGHT one.
* ``l_foot_asymmetry_over_lc_stem``          -- FREE, serif mean 0.0093 against sans 0.47
  to 0.51.  The foot serif is SYMMETRIC; a sans l's foot is not, because a
  sans l's foot is a tail or nothing.
* ``o_contrast_h_over_v``       -- BANDED, serif 0.4985, grotesque 0.8202.

So the foot serif's *span* is already a bound fact.  What no row in the
artifact states -- checked by name over all 569 -- is its **thickness**, its
**bracket**, and the whole of the **head** serif, the **cap** serif, the
**arm-end** serif and the **diagonal-foot** serif.  Those are this module's 13
rows.

The sites, and why each one is a site
-------------------------------------
A serif renderer keys on (role, terminal kind, which frame line the terminal
lands on) and never on a letter, so the probe measures one clean instance of
each such site rather than averaging a letter class:

* ``l`` at the BASELINE -- the lowercase stem foot.  The isolated lowercase
  stem: one contour, one stroke, no shoulder and no dot to confuse a run.
* ``l`` at the ASCENDER -- the lowercase stem head, in the ascender frame.
* ``i`` at the X-LINE -- the same head device in the x-height frame.  Read on
  ``i`` and not on ``n`` because ``n``'s left stem head is within a stroke of
  its own arch, and on 4 of the 34 serif faces the two runs have merged before
  the serif's widest height (measured: on those four ``n``'s head span reads
  4.14 / 4.81 / 5.23 / 5.35 stems, which is the arch, not the serif).
* ``I`` at the BASELINE and at the CAP -- the same two devices in the cap
  frame, over the cap stem, which is the normaliser a cap-frame renderer uses.
* ``T``'s LEFT ARM END -- a horizontal stroke's free terminal.  The serif
  there is perpendicular to its own stroke, i.e. vertical, which is the fact
  that makes "the serif is perpendicular to the stroke it finishes" a rule
  rather than a coincidence of stems.
* ``A``'s LEFT FOOT -- a DIAGONAL stroke landing on the baseline.

The QUANTITIES
--------------
Every length is over the frame's own stem (``lc_stem`` for the lowercase and
x-height sites, ``cap_stem`` for the cap sites), because that is the number a
renderer has in hand when it decides how far to reach.

* ``l_foot_plateau_over_lc_stem`` -- the height above the baseline over which
  the foot's ink stays within 5 % of its widest.  The FLAT SLAB.
* ``l_foot_bracket_over_lc_stem`` -- from the top of that plateau to the
  height at which the ink has come back to within 5 % of the bare stem.  The
  BRACKET.  Together the pair is the serif's whole vertical anatomy, and the
  pair separates the subclasses where the span does not.
* ``l_foot_bracket_slope_deg`` -- the slope at which the foot's top edge
  meets the stem's left flank: the bracket's ROOT.  90 is a bracket that
  turns up into the flank tangentially; a slab face's straight wedge reads
  about 11, and a flat unbracketed slab 0.
* ``l_head_span_over_lc_stem`` -- the head serif's widest ink, over the stem.
* ``l_head_left_over_lc_stem`` / ``l_head_right_over_lc_stem`` -- that widest
  ink's two overhangs, from the stem's own edges.  The pair is the head
  serif's ASYMMETRY, which is the head's whole difference from the foot.
* ``l_head_drop_over_lc_stem`` -- how far below the stroke's own top the head
  serif's widest height sits.  Zero is a flat slab sitting on the line; a
  wedge that climbs to a point has its width lower down.
* ``l_head_slope_deg`` -- the slope of the ink's top edge across the head
  serif's overhang, degrees CCW from horizontal.  The HEAD-SERIF ANGLE.
* ``i_head_left_over_lc_stem`` -- the head serif's left overhang at the
  x-line.  Its agreement with ``l_head_left_over_lc_stem`` is the evidence
  that the head serif is ONE DEVICE in two frames and not two decisions.
* ``I_foot_span_over_cap_stem`` / ``I_head_span_over_cap_stem`` -- the cap
  stem's two serifs, over the cap stem.
* ``T_arm_end_over_cap_stem`` -- the widest vertical ink extent inside the
  arm's own terminal, over the cap stem.
* ``T_arm_drop_over_cap_stem`` -- how far that terminal's ink reaches BELOW
  the arm's own lower edge.  On a sans this is 0 by construction (a flat cut
  presents the stroke and nothing else); on a serif it is the serif.
* ``A_foot_span_over_cap_stem`` -- the left leg's ink run one unit above the
  baseline, over the cap stem.

Conventions that are decisions, stated once
-------------------------------------------
* **The bands are capped at 0.30 of the frame** (x-height for the lowercase
  sites, cap height for the cap sites).  A serif and its bracket are a
  baseline-local feature; the cap keeps a runaway search on a flaring stem
  from reporting the stem's own taper as a bracket.
* **"Within 5 %"** is the plateau test and the return test.  It is reported,
  not tuned, and its two halves behave differently -- which is stated here
  rather than hidden.  The PLATEAU is insensitive: the three subclass medians
  move by at most 0.026 stems over a tolerance anywhere in 3-8 %.  The BRACKET
  is NOT: old-style's median runs 0.712 / 0.572 / 0.427 at 3 / 5 / 8 %, because
  a bracket is by definition the stretch over which the ink is *approaching*
  the stem, and where an approach is declared to have arrived is a choice.
  What does not move is the ORDERING and the separation -- old-style >
  transitional > slab at every tolerance tried, and old-style over slab by more
  than a factor of two at each -- so the row is read as a subclass separator
  and its absolute magnitude carries the tolerance with it.
* **A head with no overhang has slope 0.0 by definition.**  A stroke that
  presents a flat face has a flat face; fitting a slope across a zero-length
  run would be reporting noise as an angle.  The threshold is one font unit.
* **Spans are ink-left to ink-right of the whole glyph** at the sampled
  height, not the leftmost run.  Three of the 34 serif faces draw a foot serif
  whose underside is cupped enough to read as TWO runs one unit above the
  baseline and one run a few units higher, and taking the leftmost run there
  reports a third of the serif (measured: on the worst of the three the l
  reads 0.97 stems that way against 2.89).

Three populations, deliberately distinguished
---------------------------------------------
* the **replication set** -- the subset the population's own selection rule
  chooses, one medoid per style class, addressed by ROLE
  (``tools/replication.py``).  ``--check`` is about this set and nothing else.
  What matters here is that the set has a ``serif-representative``
  at all: a guard made only of sans faces would assert that every one of these
  rows reads zero, and would pass with the whole serif measurement
  deleted.  It is ONE serif column; the subclass separation is a claim about
  the population and is asserted where it belongs, in ``CENSUS``, over all 34
  serif faces.
* the **bound population** -- the 72-face text-face population, which
  is what ``verdicts.json`` states and ``phene-type evidence`` binds.  Every
  landed row is over that population.
* **ours** -- the shipped corpus, built and read through the same code as a
  reference face.  Reported, never landed.

    python tools/measure_serif.py --check    # reproduction guard
    python tools/measure_serif.py            # -> serif.json

The rows this probe produces reach ``verdicts.json`` through
``tools/regenerate_evidence.py``, which regenerates that artifact whole from
every probe's ``official_run()``.
"""
from __future__ import annotations

import json
import math
import os
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

import probe as probe_base                                     # noqa: E402
import measure_wide as mw                                      # noqa: E402
from measure_settling import SettlingProfile                   # noqa: E402

ROOT, WIDE, REFDATA = probe_base.ROOT, probe_base.WIDE, probe_base.REFDATA
bound_population = probe_base.bound_population

#: The search band, as a fraction of the site's own frame.  See METHOD.
BAND = 0.30
#: "Within 5 %" -- the plateau test and the return-to-stem test.
NEAR = 0.05
#: An overhang under this many font units is no overhang, and its slope is 0.
FLAT = 1.0
#: Samples across a band, and across an overhang.
SAMPLES = 240
SLOPE_SAMPLES = 19

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry comes from SettlingProfile.cg() (always "
        "overlap-simplified).  Lengths at a lowercase or x-height site are "
        "over the face's own lc_stem (the median leftmost-run width of n/h/l/i "
        "at 0.50 x-height); lengths at a cap site are over its cap_stem (the "
        "median leftmost-run width of H/I at 0.30 and 0.70 cap).  Both are "
        "measure_wide.WideProfile's own normalisers, unchanged, and both are "
        "read mid-stroke where a serif's bracket cannot reach them."),
    "population": (
        "The bound 72-face text-face population, ALL FOUR CLASSES.  A "
        "sans face is measured at exactly the same sites and reads the "
        "absence: 0.0 plateau, 0.0 bracket, 0.0 overhang.  Measuring the "
        "whole population is what turns 'a serif face puts a serif here' from "
        "an assumption into a reading, and it is what keeps every row inside "
        "the n >= 70 / no-SUBSET-POPULATION discipline."),
    "stem edges": (
        "A site's own stroke edges are the leftmost h-run at 0.50 of the "
        "site's frame (0.50 x-height for l and i, 0.50 cap for I) -- "
        "mid-stroke, clear of both serifs.  Every overhang is measured from "
        "those two edges, so an overhang is the serif's own reach and not the "
        "stroke's width."),
    "the band": (
        "Every site is searched over 0.30 of its own frame from the line the "
        "stroke lands on, at 241 heights.  A serif and its bracket are a "
        "line-local feature; the cap stops a flaring stem from reporting its "
        "own taper as a bracket.  The three subclass medians of both the "
        "plateau and the bracket move by at most 0.007 stems for a band "
        "anywhere in 0.25-0.45, so the cap is a guard and not a lever."),
    "span": (
        "The ink span at a height is INK-LEFT TO INK-RIGHT of the whole glyph "
        "at that height, not the leftmost run.  14 of the 34 serif faces draw "
        "a cupped foot underside that reads as two runs at the baseline and "
        "one a few units up; the leftmost run there is a third of the serif."),
    "plateau and bracket": (
        "Walking up from the line: the PLATEAU ends at the first height whose "
        "span has fallen below 0.95 of the site's widest span, and the "
        "BRACKET ends at the first height whose span has come back within "
        "1.05 of the bare stroke.  The bracket row is the difference.  A face "
        "with no serif never exceeds 1.05 stems and reports 0.0 for both, "
        "which is the reading and not a failure.  The plateau is insensitive "
        "to the 5 % (the three subclass medians move by at most 0.026 stems "
        "over 3-8 %); the bracket is not (old-style's median runs 0.712 / "
        "0.572 / 0.427 over the same three), because where an approach is "
        "declared to have arrived is a choice.  The ORDERING old-style > "
        "transitional > slab holds at every tolerance tried."),
    "head geometry": (
        "A head site is searched DOWN from the stroke's own ink top (found by "
        "walking up from mid-frame until the run ends, so a tittle above the "
        "x-line can never be mistaken for a stem head).  The widest height in "
        "the band is the head serif's own place: its two overhangs, its span "
        "and its DROP (the widest height's distance below the ink top) are all "
        "read there.  The SLOPE is the least-squares slope of the ink's top "
        "edge at 19 x positions across the left overhang, in degrees CCW from "
        "horizontal; an overhang under one font unit has no slope and reports "
        "0.0."),
    "arm end": (
        "T's arm terminal is the FOOT SITE'S RULE TRANSPOSED onto a "
        "horizontal stroke.  The terminal's own extent "
        "(`T_arm_end_over_cap_stem`) is the WIDEST the topmost v-run reaches "
        "anywhere in the band running inward from the ink's left edge -- "
        "exactly as a foot serif's span is the widest ink in its own band "
        "above the baseline.  The band is a quarter of the glyph's ink width: "
        "comfortably past any terminal, comfortably short of T's own stem.  "
        "`T_arm_drop_over_cap_stem` is how far the ink bottom at that widest "
        "column sits BELOW the arm's own lower edge.  The pair is "
        "deliberate: the extent alone cannot distinguish a thick arm from a "
        "serifed one, and the drop alone cannot say how much of the terminal "
        "is stroke."),
    "diagonal foot": (
        "A's left leg is read as the leftmost h-run one font unit above the "
        "baseline, over the cap stem.  One unit and not zero because a foot "
        "serif's underside may sit exactly on the line and a scanline "
        "through a horizontal edge is not a measurement."),
    "not re-measured": (
        "l_foot_left_over_lc_stem, l_foot_right_over_lc_stem, "
        "l_foot_asymmetry_over_lc_stem and o_contrast_h_over_v are already bound rows "
        "stating the foot serif's two overhangs, its symmetry and the "
        "contrast axis.  They are re-read on every run of this module BY "
        "THEIR OWN BOUND PROBES -- measure_wide.WideProfile.m_tails and "
        ".m_contrast, the methods that wrote them into the artifact -- and "
        "asserted by --check.  Reproducing a landed row means running the "
        "code that landed it: a re-implementation of the same quantity "
        "reading a nearby height differs by up to 0.33 stems in the sans "
        "tail, which would be a new measurement wearing the old row's "
        "name."),
    "head plateau (amended 2026-11-24, after a scratch reading)": (
        "The head serif's own depth, which no row stated: the serif renderer "
        "had been drawing the head as deep as `l_head_drop_over_lc_stem`, "
        "and the drop is where the head's widest ink sits below the stroke "
        "top -- 0 on a flat slab -- not how deep that ink runs.  "
        "`l_head_plateau_over_lc_stem` is the foot's plateau test read "
        "DOWNWARD from the head's widest height: the plateau ends at the "
        "first height whose span has fallen below 0.95 of that widest, and "
        "never below the first height whose span is back within 1.05 of the "
        "bare stem (so a face with no head serif reads 0, as at the foot), "
        "within the same band.  Its subclass medians join the census.  "
        "Amended after a scratch run of the same quantity over the "
        "population, stated rather than hidden; it carries no threshold."),
    "bracket root (amended 2026-11-24, after a scratch reading)": (
        "How the bracket MEETS the stem, which no row stated: the plateau and "
        "bracket rows say how high the foot's anatomy runs, not at what angle "
        "its top edge arrives at the flank, and the serif renderer had drawn "
        "every bracket as a quarter-ellipse tangent to the flank -- on a slab "
        "draft, whose bracket rises 0.15 stems over a 0.9-stem wing, a turn "
        "of about 2.5 font units' radius where the slab faces draw a straight wedge "
        "meeting the flank at a corner.  `l_foot_bracket_slope_deg` is the "
        "least-squares slope, degrees above horizontal rising toward the "
        "stem, of the TOP of each column's lowest run (the foot's own ink, a "
        "run starting within one font unit of the baseline) at 19 columns "
        "from 0.02 to 0.10 lc stems out from the stem's left flank (the "
        "'stem edges' convention).  A face with fewer than 5 such columns "
        "draws no foot there and reads 0.0, as an overhang under one unit "
        "has slope 0.0 at the head.  The window starts at 0.02 stems and "
        "not at the flank: one transitional face draws a hairline hook "
        "inside the first 0.02 stems (66 degrees there, 5 past it), and the "
        "slab subclass median reads 11.03 at windows 0.01-0.08, 0.02-0.10 "
        "and 0.01-0.15 alike; the transitional median does not (39.7 / 21.5 "
        "/ 36.1), its 14 faces split between tangent and angled roots, and "
        "that is reported, not tuned.  Its subclass medians join the "
        "census.  Amended after a scratch run of the same quantity over the "
        "population, stated rather than hidden; it carries no threshold."),
    "ours": (
        "Our own numbers come from `phene-type build` per genome, read through "
        "the same SettlingProfile code as a reference face.  Reported "
        "(`ours`, `where_we_sit`) and never landed: a verdict row is a fact "
        "about the population."),
}

#: The rows this tool lands.
LANDED = (
    "l_foot_plateau_over_lc_stem",
    "l_foot_bracket_over_lc_stem",
    "l_foot_bracket_slope_deg",
    "l_head_span_over_lc_stem",
    "l_head_left_over_lc_stem",
    "l_head_right_over_lc_stem",
    "l_head_drop_over_lc_stem",
    "l_head_slope_deg",
    "l_head_plateau_over_lc_stem",
    "i_head_left_over_lc_stem",
    "I_foot_span_over_cap_stem",
    "I_head_span_over_cap_stem",
    "T_arm_end_over_cap_stem",
    "T_arm_drop_over_cap_stem",
    "A_foot_span_over_cap_stem",
)

#: Read on every run, asserted by --check, never re-landed.
REVERIFIED = ("l_foot_left_over_lc_stem", "l_foot_right_over_lc_stem",
              "l_foot_asymmetry_over_lc_stem", "o_contrast_h_over_v")

_STEM_REF = "lowercase stem width"
_CAP_REF = "cap stem width"

DOMAINS: Dict[str, Dict[str, object]] = {
    "l_foot_plateau_over_lc_stem": {
        "axis": "v", "cross_subject": False, "domain": "length",
        "reference": _STEM_REF, "space": "ink", "subject": "l",
        "note": ("the height above the baseline over which the foot's ink "
                 "stays within 5 % of its widest -- the flat slab of a foot "
                 "serif, and 0 on a face that draws none")},
    "l_foot_bracket_over_lc_stem": {
        "axis": "v", "cross_subject": False, "domain": "length",
        "reference": _STEM_REF, "space": "ink", "subject": "l",
        "note": ("from the top of that plateau to the height at which the ink "
                 "has returned to within 5 % of the bare stem -- the bracket, "
                 "and 0 on a face that draws none")},
    "l_foot_bracket_slope_deg": {
        "axis": "none", "cross_subject": False, "domain": "turn-angle",
        "reference": "degrees above horizontal, rising toward the stem",
        "space": "ink", "subject": "l",
        "note": ("the slope at which the foot's top edge meets the stem's "
                 "left flank, 0.02-0.10 stems out -- 90 a bracket tangent to "
                 "the flank, 0 a flat slab, and 0 on a face that draws no "
                 "foot")},
    "l_head_span_over_lc_stem": {
        "axis": "h", "cross_subject": False, "domain": "length",
        "reference": _STEM_REF, "space": "ink", "subject": "l",
        "note": "the widest ink of the ascender head, over the stem"},
    "l_head_left_over_lc_stem": {
        "axis": "h", "cross_subject": False, "domain": "length",
        "reference": _STEM_REF, "space": "ink", "subject": "l",
        "note": ("how far the head serif's widest ink reaches LEFT of the "
                 "stem's own left edge, measured mid-stroke")},
    "l_head_right_over_lc_stem": {
        "axis": "h", "cross_subject": False, "domain": "length",
        "reference": _STEM_REF, "space": "ink", "subject": "l",
        "note": ("the same reach on the RIGHT.  The pair is the head serif's "
                 "asymmetry, which is its whole difference from the foot")},
    "l_head_drop_over_lc_stem": {
        "axis": "v", "cross_subject": False, "domain": "length",
        "reference": _STEM_REF, "space": "ink", "subject": "l",
        "note": ("how far below the stroke's own ink top the head serif's "
                 "widest height sits -- 0 for a flat slab on the line")},
    "l_head_slope_deg": {
        "axis": "none", "cross_subject": False, "domain": "turn-angle",
        "reference": "degrees CCW from horizontal, font units",
        "space": "ink", "subject": "l",
        "note": ("the slope of the ink's top edge across the head serif's "
                 "left overhang; an overhang under one font unit has no "
                 "slope and reads 0")},
    "l_head_plateau_over_lc_stem": {
        "axis": "v", "cross_subject": False, "domain": "length",
        "reference": _STEM_REF, "space": "ink", "subject": "l",
        "note": ("the depth below the head serif's widest height over which "
                 "its ink stays within 5 % of that widest -- the head's flat "
                 "slab, the foot plateau's twin read downward, and 0 on a "
                 "face that draws none")},
    "i_head_left_over_lc_stem": {
        "axis": "h", "cross_subject": False, "domain": "length",
        "reference": _STEM_REF, "space": "ink", "subject": "i",
        "note": ("the head serif's left reach at the X-LINE.  The same device "
                 "l_head_left_over_lc_stem reads at the ascender, in the "
                 "other frame")},
    "I_foot_span_over_cap_stem": {
        "axis": "h", "cross_subject": False, "domain": "length",
        "reference": _CAP_REF, "space": "ink", "subject": "I",
        "note": "the cap stem's foot serif, widest ink over the cap stem"},
    "I_head_span_over_cap_stem": {
        "axis": "h", "cross_subject": False, "domain": "length",
        "reference": _CAP_REF, "space": "ink", "subject": "I",
        "note": "the cap stem's head serif, widest ink over the cap stem"},
    "T_arm_end_over_cap_stem": {
        "axis": "v", "cross_subject": False, "domain": "length",
        "reference": _CAP_REF, "space": "ink", "subject": "T",
        "note": ("the vertical ink extent at the left arm's own end column -- "
                 "the terminal a serif renderer finishes perpendicular to a "
                 "HORIZONTAL stroke")},
    "T_arm_drop_over_cap_stem": {
        "axis": "v", "cross_subject": False, "domain": "length",
        "reference": _CAP_REF, "space": "ink", "subject": "T",
        "note": ("how far that terminal's ink bottom sits below the arm's own "
                 "lower edge; 0 on a flat cut by construction")},
    "A_foot_span_over_cap_stem": {
        "axis": "h", "cross_subject": False, "domain": "length",
        "reference": _CAP_REF, "space": "ink", "subject": "A",
        "note": ("the left leg's ink run one unit above the baseline -- a "
                 "DIAGONAL stroke's landing, over the cap stem")},
}

#: The replication set's readings.  Filled from the official run and then
#: asserted on every subsequent one: this is a code-drift guard, not a claim.
#:
#: The columns are the REPLICATION SET's roles, and which face each role
#: resolves to is the selection rule's answer, recomputed from the population
#: at run time (``tools/replication.py``).  The columns published against
#: named faces are archived in
#: ``refdata/replication-history/measure_serif.json``.
EXPECTED: Dict[str, Dict[str, float]] = {
    "grotesque-representative": {
        "A_foot_span_over_cap_stem": 1.0631,
        "I_foot_span_over_cap_stem": 1.0,
        "I_head_span_over_cap_stem": 1.0,
        "T_arm_drop_over_cap_stem": 0.0,
        "T_arm_end_over_cap_stem": 0.8842,
        "o_contrast_h_over_v": 0.8822,
        "i_head_left_over_lc_stem": 0.0,
        "l_foot_asymmetry_over_lc_stem": 0.0,
        "l_foot_bracket_over_lc_stem": 0.0,
        "l_foot_left_over_lc_stem": 0.0,
        "l_foot_plateau_over_lc_stem": 0.0,
        "l_foot_right_over_lc_stem": 0.0,
        "l_head_drop_over_lc_stem": 0.0,
        "l_head_left_over_lc_stem": 0.0,
        "l_head_right_over_lc_stem": 0.0,
        "l_head_slope_deg": 0.0,
        "l_head_span_over_lc_stem": 1.0,
        "l_head_plateau_over_lc_stem": 0.0,
        "l_foot_bracket_slope_deg": 0.0,
    },
    "humanist-representative": {
        "A_foot_span_over_cap_stem": 0.8371,
        "I_foot_span_over_cap_stem": 1.0,
        "I_head_span_over_cap_stem": 1.0,
        "T_arm_drop_over_cap_stem": 0.0,
        "T_arm_end_over_cap_stem": 0.8402,
        "o_contrast_h_over_v": 0.7602,
        "i_head_left_over_lc_stem": 0.0,
        "l_foot_asymmetry_over_lc_stem": 0.0,
        "l_foot_bracket_over_lc_stem": 0.0,
        "l_foot_left_over_lc_stem": 0.0,
        "l_foot_plateau_over_lc_stem": 0.0,
        "l_foot_right_over_lc_stem": 0.0,
        "l_head_drop_over_lc_stem": 0.0,
        "l_head_left_over_lc_stem": 0.0,
        "l_head_right_over_lc_stem": 0.0,
        "l_head_slope_deg": 0.0,
        "l_head_span_over_lc_stem": 0.9972,
        "l_head_plateau_over_lc_stem": 0.0,
        "l_foot_bracket_slope_deg": 0.0,
    },
    "geometric-representative": {
        "A_foot_span_over_cap_stem": 1.1066,
        "I_foot_span_over_cap_stem": 1.0,
        "I_head_span_over_cap_stem": 1.0,
        "T_arm_drop_over_cap_stem": 0.0,
        "T_arm_end_over_cap_stem": 0.9467,
        "o_contrast_h_over_v": 0.9067,
        "i_head_left_over_lc_stem": 0.0,
        "l_foot_asymmetry_over_lc_stem": 0.0,
        "l_foot_bracket_over_lc_stem": 0.0,
        "l_foot_left_over_lc_stem": 0.0,
        "l_foot_plateau_over_lc_stem": 0.0,
        "l_foot_right_over_lc_stem": 0.0,
        "l_head_drop_over_lc_stem": 0.0,
        "l_head_left_over_lc_stem": 0.0,
        "l_head_right_over_lc_stem": 0.0,
        "l_head_slope_deg": 0.0,
        "l_head_span_over_lc_stem": 1.0,
        "l_head_plateau_over_lc_stem": 0.0,
        "l_foot_bracket_slope_deg": 0.0,
    },
    "serif-representative": {
        "A_foot_span_over_cap_stem": 2.3529,
        "I_foot_span_over_cap_stem": 2.9411,
        "I_head_span_over_cap_stem": 2.9411,
        "T_arm_drop_over_cap_stem": 1.2451,
        "T_arm_end_over_cap_stem": 1.8039,
        "o_contrast_h_over_v": 0.5303,
        "i_head_left_over_lc_stem": 0.9444,
        "l_foot_asymmetry_over_lc_stem": 0.0,
        "l_foot_bracket_over_lc_stem": 0.0752,
        "l_foot_left_over_lc_stem": 0.9222,
        "l_foot_plateau_over_lc_stem": 0.5398,
        "l_foot_right_over_lc_stem": 0.9222,
        "l_head_drop_over_lc_stem": 0.3827,
        "l_head_left_over_lc_stem": 0.9667,
        "l_head_right_over_lc_stem": 0.0169,
        "l_head_slope_deg": 12.6086,
        "l_head_span_over_lc_stem": 1.9836,
        "l_head_plateau_over_lc_stem": 0.4783,
        "l_foot_bracket_slope_deg": 5.0131,
    },
}

#: Population facts the official run asserts.
CENSUS: Dict[str, object] = {
    "faces": 72,
    "serif_faces": 34,
    "sans_faces": 38,
    "serif_with_foot_slab": 30,
    "sans_with_foot_slab": 2,
    "serif_with_head_overhang": 34,
    "sans_with_head_overhang": 0,
    "serif_head_right_under_a_tenth": 34,
    "serif_with_arm_end_drop": 34,
    "sans_with_arm_end_drop": 0,
    "l_foot_bracket_over_lc_stem__old-style_median": 0.5724,
    "l_foot_bracket_over_lc_stem__transitional_median": 0.2106,
    "l_foot_bracket_over_lc_stem__slab_median": 0.1522,
    "l_foot_plateau_over_lc_stem__old-style_median": 0.3139,
    "l_foot_plateau_over_lc_stem__transitional_median": 0.3797,
    "l_foot_plateau_over_lc_stem__slab_median": 0.6046,
    "l_head_slope_deg__old-style_median": 12.1366,
    "l_head_slope_deg__transitional_median": 8.5429,
    "l_head_slope_deg__slab_median": 0.0,
    "l_head_plateau_over_lc_stem__old-style_median": 0.2317,
    "l_head_plateau_over_lc_stem__transitional_median": 0.3566,
    "l_head_plateau_over_lc_stem__slab_median": 0.6114,
    "l_foot_bracket_slope_deg__old-style_median": 70.8723,
    "l_foot_bracket_slope_deg__transitional_median": 21.4606,
    "l_foot_bracket_slope_deg__slab_median": 11.0333,
}


# --------------------------------------------------------------------------
# geometry
# --------------------------------------------------------------------------

def _span(g, y) -> Optional[Tuple[float, float]]:
    """Ink-left to ink-right of the whole glyph at height ``y``."""
    runs = g.h_runs(y)
    if not runs:
        return None
    return (runs[0][0], runs[-1][1])


def _edges(g, y) -> Optional[Tuple[float, float]]:
    """The leftmost run at ``y`` -- a site's own stroke edges, mid-stroke."""
    runs = g.h_runs(y)
    return (runs[0][0], runs[0][1]) if runs else None


def _ink_top(g, x, floor: float) -> Optional[float]:
    """The highest ink at column ``x`` above ``floor``."""
    runs = g.v_runs(x)
    tops = [r[1] for r in runs if r[1] >= floor]
    return max(tops) if tops else None


def _stroke_top(g, y0: float, limit: float) -> Optional[float]:
    """Walk up from ``y0`` to the top of the run that is there.

    Used instead of the glyph's bounding box so that a tittle above the x-line
    can never be mistaken for a stem head.
    """
    if _span(g, y0) is None:
        return None
    lo, hi = y0, limit
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        if _span(g, mid) is None:
            hi = mid
        else:
            lo = mid
    return lo


def foot_site(g, stem: float, frame: float) -> Dict[str, float]:
    """Plateau, bracket and widest span at a stroke's landing on the baseline."""
    band = BAND * frame
    heights = [band * i / SAMPLES for i in range(SAMPLES + 1)]
    profile = [(y, _span(g, y)) for y in heights]
    profile = [(y, s[1] - s[0]) for y, s in profile if s is not None]
    if not profile:
        return {}
    widest = max(w for _, w in profile)
    plateau = reach = 0.0
    for y, w in profile:
        if w <= (1.0 + NEAR) * stem:
            reach = y
            break
        reach = y
    for y, w in profile:
        if w < (1.0 - NEAR) * widest:
            plateau = y
            break
        plateau = y
    plateau = min(plateau, reach)
    return {"span": widest / stem, "plateau": plateau / stem,
            "bracket": (reach - plateau) / stem}


#: The bracket root's window, in stems out from the stem's left flank.
ROOT_WINDOW = (0.02, 0.10)


def bracket_root(g, stem: float, edges: Tuple[float, float]) -> float:
    """The slope at which the foot's top edge meets the stem's left flank.

    METHOD's "bracket root": the top of each column's lowest run -- the
    foot's own ink, a run starting within one font unit of the baseline --
    at ``SLOPE_SAMPLES`` columns across ``ROOT_WINDOW``, fitted by least
    squares; degrees above horizontal, rising toward the stem.  Fewer than
    five such columns is no foot, and reads 0.0.
    """
    xs: List[float] = []
    ys: List[float] = []
    lo, hi = ROOT_WINDOW
    for i in range(SLOPE_SAMPLES):
        out = (lo + (hi - lo) * i / (SLOPE_SAMPLES - 1)) * stem
        runs = [r for r in g.v_runs(edges[0] - out) if r[0] <= FLAT]
        if runs:
            xs.append(out)
            ys.append(runs[0][1])
    if len(xs) < 5:
        return 0.0
    return math.degrees(math.atan(-float(np.polyfit(xs, ys, 1)[0])))


def head_site(g, stem: float, frame: float, top: float,
              edges: Tuple[float, float]) -> Dict[str, float]:
    """Span, the two overhangs, the drop and the slope at a stroke's head."""
    band = BAND * frame
    best: Optional[Tuple[float, float, Tuple[float, float]]] = None
    for i in range(SAMPLES + 1):
        y = top - band * i / SAMPLES
        s = _span(g, y)
        if s is None:
            continue
        width = s[1] - s[0]
        if best is None or width > best[1]:
            best = (y, width, s)
    if best is None:
        return {}
    y, width, s = best
    # the head's plateau (METHOD, amended 2026-11-24): walking DOWN from the
    # widest height, the foot's two tests read the other way up
    plateau = reach = y
    for i in range(SAMPLES + 1):
        yy = y - band * i / SAMPLES
        if yy < top - band:
            break
        span = _span(g, yy)
        if span is None:
            break
        here = span[1] - span[0]
        if here <= (1.0 + NEAR) * stem:
            reach = yy
            break
        reach = yy
    for i in range(SAMPLES + 1):
        yy = y - band * i / SAMPLES
        if yy < top - band:
            break
        span = _span(g, yy)
        if span is None or span[1] - span[0] < (1.0 - NEAR) * width:
            plateau = yy
            break
        plateau = yy
    plateau = max(plateau, reach)
    left, right = edges[0] - s[0], s[1] - edges[1]
    slope = 0.0
    if left > FLAT:
        xs: List[float] = []
        ys: List[float] = []
        for i in range(1, SLOPE_SAMPLES + 1):
            x = s[0] + (edges[0] - s[0]) * i / (SLOPE_SAMPLES + 1)
            found = _ink_top(g, x, y - band)
            if found is not None:
                xs.append(x)
                ys.append(found)
        if len(xs) >= 5:
            slope = math.degrees(math.atan(float(np.polyfit(xs, ys, 1)[0])))
    return {"span": width / stem, "left": left / stem, "right": right / stem,
            "drop": (top - y) / stem, "slope": slope,
            "plateau": (y - plateau) / stem}


def arm_site(g, cap_stem: float) -> Dict[str, float]:
    """T's left arm terminal: its widest extent, and its drop below the arm.

    The foot site's rule, transposed onto a horizontal stroke.  The terminal's
    own extent is the WIDEST the topmost v-run reaches anywhere in the band
    running inward from the ink's left edge -- exactly as a foot serif's span
    is the widest ink in its own band above the baseline.  The band is a
    quarter of the glyph's ink width, which is comfortably past any terminal
    and comfortably short of T's own stem.
    """
    bounds = g.bounds
    if bounds is None:
        return {}
    x0, _y0, x1, _y1 = bounds
    width = x1 - x0
    inside = g.v_runs(x0 + 0.25 * width)
    if not inside:
        return {}
    arm = max(inside, key=lambda r: r[1])
    best: Optional[Tuple[float, float]] = None
    for i in range(SAMPLES + 1):
        x = x0 + 1.0 + (0.25 * width - 1.0) * i / SAMPLES
        runs = g.v_runs(x)
        if not runs:
            continue
        run = max(runs, key=lambda r: r[1])
        here = run[1] - run[0]
        if best is None or here > best[0]:
            best = (here, run[0])
    if best is None:
        return {}
    return {"end": best[0] / cap_stem, "drop": (arm[0] - best[1]) / cap_stem}


def measure_face(profile: SettlingProfile) -> Dict[str, float]:
    """Every row of this module, plus the four it re-verifies, for one face."""
    out: Dict[str, float] = {}
    stem, cap_stem = profile.lc_stem, profile.cap_stem

    glyph = profile.cg("l")
    if glyph is not None and stem:
        edges = _edges(glyph, 0.50 * profile.xh)
        foot = foot_site(glyph, stem, profile.xh)
        if foot:
            out["l_foot_plateau_over_lc_stem"] = foot["plateau"]
            out["l_foot_bracket_over_lc_stem"] = foot["bracket"]
        if edges:
            out["l_foot_bracket_slope_deg"] = bracket_root(glyph, stem, edges)
        top = _stroke_top(glyph, 0.50 * profile.xh, profile.asc + 0.4 * profile.xh)
        if edges and top is not None:
            head = head_site(glyph, stem, profile.xh, top, edges)
            if head:
                out["l_head_span_over_lc_stem"] = head["span"]
                out["l_head_left_over_lc_stem"] = head["left"]
                out["l_head_right_over_lc_stem"] = head["right"]
                out["l_head_drop_over_lc_stem"] = head["drop"]
                out["l_head_slope_deg"] = head["slope"]
                out["l_head_plateau_over_lc_stem"] = head["plateau"]

    glyph = profile.cg("i")
    if glyph is not None and stem:
        edges = _edges(glyph, 0.50 * profile.xh)
        top = _stroke_top(glyph, 0.50 * profile.xh, profile.xh + 0.2 * profile.xh)
        if edges and top is not None:
            head = head_site(glyph, stem, profile.xh, top, edges)
            if head:
                out["i_head_left_over_lc_stem"] = head["left"]

    glyph = profile.cg("I")
    if glyph is not None and cap_stem:
        edges = _edges(glyph, 0.50 * profile.cap)
        foot = foot_site(glyph, cap_stem, profile.cap)
        if foot:
            out["I_foot_span_over_cap_stem"] = foot["span"]
        top = _stroke_top(glyph, 0.50 * profile.cap, profile.cap + 0.3 * profile.cap)
        if edges and top is not None:
            head = head_site(glyph, cap_stem, profile.cap, top, edges)
            if head:
                out["I_head_span_over_cap_stem"] = head["span"]

    glyph = profile.cg("T")
    if glyph is not None and cap_stem:
        arm = arm_site(glyph, cap_stem)
        if arm:
            out["T_arm_end_over_cap_stem"] = arm["end"]
            out["T_arm_drop_over_cap_stem"] = arm["drop"]

    glyph = profile.cg("A")
    if glyph is not None and cap_stem:
        run = glyph.h_runs(1.0)
        if run:
            out["A_foot_span_over_cap_stem"] = (run[0][1] - run[0][0]) / cap_stem

    # The four re-verified rows are read by THEIR OWN BOUND PROBES -- the
    # WideProfile methods that wrote them into the artifact -- and never by a
    # second implementation here.  Reproducing a landed row means running the
    # code that landed it; a re-implementation reading a nearby height differs
    # by up to 0.33 stems in the sans tail (measured), and that would be a new
    # measurement wearing the old row's name.
    # ``WideProfile.m_tails`` is reached UNBOUND on purpose: SettlingProfile
    # overrides the name with its own tail probe, and it is the base class's
    # method that wrote l_foot_* into the artifact.
    for probe in (mw.WideProfile.m_tails, mw.WideProfile.m_contrast):
        try:
            found = probe(profile)
        except Exception as exc:                          # noqa: BLE001
            profile.failures.append(f"reverify: {type(exc).__name__}: {exc}")
            continue
        for measure in REVERIFIED:
            value = found.get(measure)
            if value is not None:
                out[measure] = value

    return {k: float(v) for k, v in out.items()
            if isinstance(v, (int, float)) and np.isfinite(v)}


# --------------------------------------------------------------------------
# the reproduction guard
# --------------------------------------------------------------------------

def replication_profiles() -> List[Tuple[str, SettlingProfile]]:
    """The replication set, by role (``tools/replication.py``)."""
    return PROBE.replication_profiles()


def check() -> int:
    """Assert this code reproduces every number this module published."""
    if not EXPECTED:
        print("  no pre-registered readings yet: run the official pass first")
        return 1
    bad: List[str] = []
    for label, profile in replication_profiles():
        want = EXPECTED.get(label)
        if not want:
            continue
        got = measure_face(profile)
        print(f"  {label}")
        for measure, expect in sorted(want.items()):
            value = got.get(measure)
            value = round(float(value), 4) if isinstance(value, float) else value
            mark = "OK " if value == expect else "BAD"
            if value != expect:
                bad.append(f"{label}/{measure}: {value!r} != {expect!r}")
            tag = "  (re-verified)" if measure in REVERIFIED else ""
            print(f"    [{mark}] {measure:34s} {value}{tag}")
    if bad:
        print("\nREPRODUCTION FAILED:")
        for line in bad:
            print("  " + line)
        return 1
    print("  reproduction guard: every pre-registered reading matched, "
          "including the four rows it re-verifies")
    return 0


# --------------------------------------------------------------------------
# the official run
# --------------------------------------------------------------------------

def _column(measures: Dict[str, Dict[str, float]], name: str,
            labels: Optional[Sequence[str]] = None) -> List[float]:
    keys = labels if labels is not None else list(measures)
    return [float(measures[k][name]) for k in keys
            if name in measures.get(k, {}) and np.isfinite(measures[k][name])]


def censuses(measures: Dict[str, Dict[str, float]],
             classes: Dict[str, str],
             subclasses: Dict[str, str]) -> Dict[str, object]:
    """The population facts this module states, computed."""
    serif = [k for k in measures if classes.get(k) == "serif"]
    sans = [k for k in measures if classes.get(k) != "serif"]

    def present(label: str) -> bool:
        row = measures[label]
        return float(row.get("l_foot_plateau_over_lc_stem", 0.0)) > 0.0

    out: Dict[str, object] = {
        "faces": len(measures),
        "serif_faces": len(serif),
        "sans_faces": len(sans),
        # the site census: how many faces of each class put a serif here
        "serif_with_foot_slab": sum(1 for k in serif if present(k)),
        "sans_with_foot_slab": sum(1 for k in sans if present(k)),
        "serif_with_head_overhang": sum(
            1 for k in serif
            if float(measures[k].get("l_head_left_over_lc_stem", 0.0)) > 0.5),
        "sans_with_head_overhang": sum(
            1 for k in sans
            if float(measures[k].get("l_head_left_over_lc_stem", 0.0)) > 0.5),
        "serif_head_right_under_a_tenth": sum(
            1 for k in serif
            if abs(float(measures[k].get("l_head_right_over_lc_stem", 9.0))) < 0.10),
        "serif_with_arm_end_drop": sum(
            1 for k in serif
            if float(measures[k].get("T_arm_drop_over_cap_stem", 0.0)) > 0.5),
        "sans_with_arm_end_drop": sum(
            1 for k in sans
            if float(measures[k].get("T_arm_drop_over_cap_stem", 0.0)) > 0.5),
    }
    for name in ("l_foot_bracket_over_lc_stem", "l_foot_plateau_over_lc_stem",
                 "l_head_slope_deg", "l_head_plateau_over_lc_stem",
                 "l_foot_bracket_slope_deg"):
        for group in ("old-style", "transitional", "slab"):
            labels = [k for k in serif if subclasses.get(k) == group]
            values = _column(measures, name, labels)
            key = f"{name}__{group}_median"
            out[key] = round(float(np.median(values)), 4) if values else None
    return out


def where_we_sit(ours: Dict[str, Dict[str, float]],
                 measures: Dict[str, Dict[str, float]],
                 classes: Dict[str, str]) -> Dict[str, object]:
    """Our own reading against the population's, per measure."""
    out: Dict[str, object] = {}
    serif = [k for k in measures if classes.get(k) == "serif"]
    for measure in LANDED + REVERIFIED:
        values = np.array(_column(measures, measure))
        serif_values = np.array(_column(measures, measure, serif))
        if not len(values):
            continue
        entry: Dict[str, object] = {
            "population": {"n": int(len(values)),
                           "mean": round(float(values.mean()), 4),
                           "min": round(float(values.min()), 4),
                           "median": round(float(np.median(values)), 4),
                           "max": round(float(values.max()), 4)}}
        if len(serif_values):
            entry["serif"] = {
                "n": int(len(serif_values)),
                "mean": round(float(serif_values.mean()), 4),
                "min": round(float(serif_values.min()), 4),
                "median": round(float(np.median(serif_values)), 4),
                "max": round(float(serif_values.max()), 4)}
        for genome, row in ours.items():
            value = row.get(measure)
            if not isinstance(value, float) or not np.isfinite(value):
                continue
            entry[genome] = {
                "value": round(float(value), 4),
                "serif_percentile":
                    round(float((serif_values < value).mean() * 100), 1)
                    if len(serif_values) else None,
                "outside_serif_range": bool(
                    len(serif_values)
                    and (value < serif_values.min() or value > serif_values.max()))}
        out[measure] = entry
    return out


def our_profiles(directory: Optional[str]
                 ) -> List[Tuple[str, SettlingProfile]]:
    """Our own builds, if a directory of ``<genome>.otf`` files is given."""
    if not directory:
        return []
    out = []
    for name in sorted(os.listdir(directory)):
        if not name.endswith(".otf"):
            continue
        path = os.path.join(directory, name)
        label = name[:-4]
        try:
            out.append((label, SettlingProfile(path, label, "serif", label)))
        except Exception as exc:                          # noqa: BLE001
            print(f"  !! {label}: {type(exc).__name__}: {exc}")
    return out


class Serif(probe_base.Probe):
    """The serif-craft probe."""

    module = "measure_serif"
    batch = "serif"
    out = "serif.json"
    landed = LANDED
    keep = "finite"
    order = "landed"
    sort_keys = False
    method = METHOD
    domains = DOMAINS
    round_note = "the serif renderer probe"
    population_note = probe_base.LEDGER_NOTE

    measure_face = staticmethod(measure_face)
    check = staticmethod(check)

    def on_face(self, label, klass, face, row):
        self._subclasses[label] = self._faces.get(label, {}).get("substyle",
                                                                 "?")

    def official_run(self, our_dir: Optional[str] = None, **kw):
        self._faces = json.load(open(os.path.join(WIDE, "faces.json")))
        self._subclasses = {}
        sweep = self.sweep(banner="measuring the bound population ...",
                           note="  {n} face(s)")
        subclasses = self._subclasses

        print("measuring the replication set ...")
        replication_readings = {label: measure_face(p)
                                for label, p in self.replication_profiles()}

        print("measuring our own builds ...")
        ours = {label: measure_face(p) for label, p in our_profiles(our_dir)}

        # The re-verification, stated as an assertion rather than as prose:
        # this run's reading of each already-bound row must reproduce that
        # row's own published population statistics.  A probe that adds rows
        # to a band must show the band's existing rows still say what they
        # said.
        bound = {row["measure"]: row for row in
                 json.load(open(os.path.join(WIDE, "verdicts.json")))}
        drift: List[str] = []
        for measure in REVERIFIED:
            row = bound.get(measure)
            values = np.array(_column(sweep.measures, measure))
            if row is None or not len(values):
                drift.append(f"{measure}: no bound row or no readings")
                continue
            for stat, got in (("n", float(len(values))),
                              ("mean", values.mean()),
                              ("min", values.min()), ("max", values.max())):
                if abs(float(row[stat]) - float(got)) > 1e-5:
                    drift.append(f"{measure}/{stat}: {got!r} != {row[stat]!r}")
        if drift:
            print("\nRE-VERIFICATION FAILED (a bound row no longer "
                  "reproduces):")
            for line in drift:
                print("  " + line)
            raise SystemExit(1)
        print(f"  re-verification: {len(REVERIFIED)} bound row(s) reproduce "
              f"their own n / mean / min / max to 1e-5")

        census = censuses(sweep.measures, sweep.classes, subclasses)
        bad = [f"{key}: {census.get(key)!r} != {expect!r}"
               for key, expect in CENSUS.items() if census.get(key) != expect]
        if bad:
            print("\nPRE-REGISTERED CENSUS FAILED:")
            for line in bad:
                print("  " + line)
            raise SystemExit(1)
        if CENSUS:
            print(f"  censuses: {len(CENSUS)} pre-registered facts, all "
                  f"reproduced")

        rows = self.stamp(self.analyse(sweep.measures)[0])
        self.report_missing(rows)
        for row in rows:
            serif = row["classes"].get("serif", {}).get("mean", float("nan"))
            grot = row["classes"].get("grotesque", {}).get("mean",
                                                           float("nan"))
            print(f"  {row['measure']:32s} {row['verdict']:10s} "
                  f"n={row['n']} mean={row['mean']:8.4f} "
                  f"sd={row['sd']:7.4f} serif={serif:8.4f} grot={grot:8.4f}")

        return self.header(
            pre_registered={"references": EXPECTED, "census": CENSUS,
                            "band": BAND, "near": NEAR, "flat_units": FLAT},
            census=census, subclasses=subclasses,
            replication=replication_readings, ours=ours,
            where_we_sit=where_we_sit(ours, sweep.measures, sweep.classes),
            fonts=sweep.measures, rows=rows,
            domains={m: DOMAINS[m] for m in LANDED},
            not_landed={
                measure: ("re-read on every run of this module and asserted "
                          "by --check; already a bound row, and a second name "
                          "for a measured quantity is the duplication this "
                          "house has refused three times")
                for measure in REVERIFIED})

    def arguments(self, ap):
        ap.add_argument("--our-builds", default=None,
                        help="a directory of <genome>.otf files")

    def run_kwargs(self, args):
        return {"our_dir": args.our_builds}


PROBE = Serif()
probe_base.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
