#!/usr/bin/env python3
"""Official probes for four observations about the rendered set.

Each of the four observations is turned into a quantity the 72-face bound
population can be asked about, and the answer is written into
``refdata/wide/verdicts.json`` / ``domains.json`` under the same discipline as
``tools/measure_digit_variants.py``, ``tools/measure_probe_batch.py`` and
``tools/measure_shape_quality.py``.

The four rows, and the quantity each becomes
--------------------------------------------
1. **comma** -- whether the comma, and the marks that inherit it, carries an
   irregularity at the middle of its left side.  A comma's LEFT ink edge, walked from
   the top down, is a monotone rightward progression with **at most one riser**:
   the step where the head's wide dot gives way to the narrower tail.  Faces
   that draw the comma as one wedge have no riser at all.
   ``comma_left_edge_second_riser_over_ink_width`` is the SECOND-largest riser,
   and it is that observation as a number: a mark with one step reads exactly 0.
   The riser COUNT is reported as a census rather than a row -- it is an
   integer, and the two-sided INVARIANT/BANDED/FREE bar is not built for one.

2. **question** -- whether the question mark's tail curves back down, through
   an inflection, toward the bottom of the hook.  Two rows, because the
   question has two halves.  ``question_tail_foot_slope_deg`` is the tail's
   direction where it ends, in degrees off vertical: turning back DOWN is the
   claim that this is near zero.  ``question_tail_steepest_v_over_tail`` is the
   height at which the tail's centre path leans hardest, as a fraction of the
   tail's own band: a path whose lean peaks in the MIDDLE has turned one way
   and then the other, which is the inflection, while a plain arc's lean peaks
   at one of its own ends.  ``form: arc`` is defined in DESCRIPTION-SPEC §3.2
   as a "single G2 curved run, **no inflection**", so this pair is exactly the
   test of whether the corpus's chosen form is the population's.

3. **y** -- whether the y's curved tail starts colinear with the right
   diagonal, as an extension of it.  This is a claim about a
   TANGENT at the crotch, and the crotch's ink is the merged bottom of both
   limbs, so a run centre read there measures the V and not the tail.  Two
   probes avoid the merge from opposite sides.  ``y_right_edge_turn_max_deg``
   reads the y's RIGHT outer edge -- which the left limb never reaches, so it
   is clean through the crotch -- with a turn construction: a tail
   that continues the leg leaves the right edge straight, and one that departs
   leaves a kink.  ``y_tail_carrier_offset_max_over_ink_width`` reads the tail's
   own centre against the right limb's CARRIER (the limb's line, continued),
   below the merge: zero means the tail is still on the leg's line.  The merged
   band biases that offset NEGATIVE (the blob's centre sits toward the V's
   axis, left of the carrier), so it cannot manufacture the positive reading a
   vertical departure gives -- which is why the row is the offset's MAXIMUM.
   ``y_tail_terminal_off_leg_over_ink_width`` is the sub-population selector: a
   geometric y whose tail is the leg cut off reads ~0, a hooked tail reads a
   tenth or more, and the census reports the two subsets separately.

4. **g (binocular)** -- which side of the binocular g the link between its
   two loops stands on, left or right.  ``g_link_waist_h_over_ink_width`` ALREADY EXISTS as
   a bound row over the 46 binocular faces and is **not re-stated**: the
   quantity the question names is the one that row already states, and
   a second name for it would be duplication.  This module re-runs it,
   reports its distribution, and measures OUR OWN binocular g the same way.

Three populations, deliberately distinguished
---------------------------------------------
* the **replication set** -- the subset the population's own selection rule
  chooses, one medoid per style class, addressed by ROLE
  (``tools/replication.py``).  ``--check`` is about this set and this set only:
  it is the reproduction guard, and it is the half cheap enough to stand in the
  suite.  Two of its roles draw a **binocular** g, so it
  can carry a ``g_link_*`` column of its own; the g row's guard is that column
  *and* the census assertion over the bound population.
* the **bound population** -- the 72-face text-face population, which is
  the population ``refdata/wide/verdicts.json`` states and ``phene-type
  evidence`` binds.  Every bound row is over that population; the g census is
  over its 46-face binocular subset, detected by the eye-floor rule
  ``SettlingProfile.m_binocular_g`` documents.
* **ours** -- the shipped corpus built ``--renderer grotesque --seed 7``, one
  build per genome, read through the same code as a reference face.  Our
  numbers are reported (``ours``, ``where_we_sit``) and never bound: a verdict
  row is a fact about the population.

Pre-registration
----------------
``METHOD`` is the pre-registration document -- every probe's definition,
fixed before the official run.  ``EXPECTED`` is the replication set's
readings and ``CENSUS`` the population facts the official run asserts; a change
to either is a change to a published number and must be argued for, not
absorbed.

    python tools/measure_owner_round.py --check     # reproduction guard
    python tools/measure_owner_round.py             # -> owner-round.json

The rows this probe produces reach ``verdicts.json`` through
``tools/regenerate_evidence.py``, which regenerates that artifact whole from
every probe's ``official_run()``.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple
import json
import math
import os
import subprocess
import sys
import tempfile

import numpy as np

import probe as probe_base                                     # noqa: E402
import analyze_wide                                            # noqa: E402
from measure_settling import SettlingProfile                   # noqa: E402

ROOT, WIDE, REFDATA = probe_base.ROOT, probe_base.WIDE, probe_base.REFDATA
bound_population = probe_base.bound_population

#: The genomes whose builds are read beside the references.  The binocular g is
#: drawn by exactly two of them, which is why the list is not just the neutral.
GENOMES = ("neutral-grotesque", "humanist",
           "test-double-storey", "test-single-storey")

#: comma: scanlines across the mark's own ink height, and the band they span.
COMMA_ROWS, COMMA_V0, COMMA_V1 = 401, 0.02, 0.98
#: A left-edge step counts as a RISER at or above this fraction of the ink
#: width.  The population's own distribution is bimodal and empty in between:
#: the head-to-tail steps run 0.19..0.62 of the width and every other sampled
#: change is under 0.006, so anything from ~0.01 to ~0.15 separates them.
COMMA_RISER = 0.02
#: Sampled rows this close together belong to one riser (a step landing between
#: two sample rows splits across them).
COMMA_MERGE_ROWS = 3

#: question: rows across the tail band, and the fraction of it the foot slope
#: is fitted over.  The band starts above the taper's own point (5 %) so a
#: tapered terminal's last few rows, where the run is a handful of units wide
#: and its centre is noise, are outside the fit.
QUESTION_ROWS = 161
QUESTION_FOOT = (0.05, 0.20)
#: The smoothing window the steepest-lean search fits over, as a fraction of
#: the tail band.  Narrower reads the raster; wider cannot resolve a turn.
QUESTION_WINDOW = 0.10

#: y: rows across the right outer edge, and the band they span each side of the
#: crotch's merge height, in x-heights.
Y_EDGE_ROWS, Y_EDGE_BAND = 61, 0.30
#: How far below the merge the tail is followed when reading it against the
#: leg's carrier, in x-heights.
Y_TAIL_REACH = 0.35
#: The right limb's carrier is fitted over this band of the x-height -- clear of
#: the x-line terminal above and of the merge below on every face measured.
Y_LIMB_BAND = (0.35, 0.85)
#: A y whose tail terminal sits closer than this to the leg's own carrier is
#: the GEOMETRIC form -- the leg continued and cut -- and belongs in the census's
#: other subset.  The population's gap is wide: the twelve straight-tail faces
#: read |off| <= 0.020 and the next face up reads 0.056.
Y_STRAIGHT = 0.03

CH = {"comma": ",", "question": "?", "y": "y", "g": "g"}

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry comes from SettlingProfile.cg() (always "
        "overlap-simplified, measure_settling.py's module docstring explains "
        "why).  A mark's own ink box is the frame for its edge profiles; the "
        "BASELINE is the datum for every height stated over the x-height or "
        "the cap, because a punctuation mark's ink box carries no baseline.  "
        "Angles are reported in the glyph's own font units, not in the "
        "anisotropic description frame."),
    "comma left edge": (
        "The comma's LEFT ink edge is sampled on 401 scanlines over v "
        "0.02..0.98 of its own ink height, each row's edge taken as a fraction "
        "of the ink width.  Walking DOWN the profile, a RISER is a rightward "
        "step of at least 0.02 of the ink width between adjacent rows; steps "
        "on rows within 3 of each other are one riser (a step landing between "
        "two sample rows splits across them).  "
        "`comma_left_edge_second_riser_over_ink_width` is the second-largest "
        "riser's size, or 0 where there is at most one.  A dot-and-tail comma "
        "has exactly one riser -- the head's step -- and a wedge comma none; a "
        "second riser is a step in the middle of the tail, which is a spur, a "
        "weld seam or a pruned rail, and nothing a comma's left edge should "
        "have."),
    "question tail": (
        "The mark's PARTS are its maximal contiguous vertical ink bands (the "
        "punctuation probes' construction); the question mark reads two on "
        "every face of the bound population, and the upper one is the hook and "
        "its tail.  The TAIL BAND runs from that band's own bottom up to the "
        "lowest scanline reading two ink runs -- the arch's aperture, where the "
        "hook stops being one stroke.  The tail's path is the single run's "
        "centre at 161 heights across that band.  "
        "`question_tail_foot_slope_deg` is atan(dx/dy) of a least-squares fit "
        "over 5..20 % of the band, in degrees: 0 is a tail that ends plumb, "
        "positive one still leaning right as it descends.  "
        "`question_tail_steepest_v_over_tail` is where |dx/dy| is largest, "
        "fitted over a sliding 10 % window and reported as a fraction of the "
        "band (0 = the foot, 1 = the aperture): an inflected tail leans hardest "
        "in the middle, an uninflected one at whichever end its curvature "
        "starts."),
    "y right edge": (
        "The y's RIGHT outer edge is sampled on 61 scanlines over the band 0.30 "
        "x-heights each side of the CROTCH MERGE -- the highest row below 0.95 "
        "x-heights reading one ink run -- clipped to the ink box.  The samples "
        "are lifted into the ISOTROPIC frame ((h * W/H, v)) and the TURN at each "
        "interior sample is the signed angle between the chords either side of "
        "it, in degrees; `_turn_max_deg` is the largest |turn| and "
        "`_turn_rms_deg` the rms.  This is the `nine_outer_turn_max_deg` "
        "construction, pointed at the one edge of the y the arm never "
        "reaches, so the crotch does not contaminate it: a tail that "
        "continues the leg leaves the right edge straight through the crotch "
        "and a tail that departs leaves a kink."),
    "y carrier offset": (
        "The right limb's CARRIER is the least-squares line through its own run "
        "centre over v 0.35..0.85 of the x-height, continued past the crotch.  "
        "Below the merge the single run's centre is read at 61 heights over "
        "0.35 x-heights and differenced against the carrier, over the ink "
        "width; the row is the MAXIMUM of that difference.  Sign: positive is "
        "right of the carrier.  The rows just below the merge are the merged "
        "bottom of both limbs, whose centre sits toward the V's axis and so "
        "LEFT of the carrier -- the merge can only bias the reading negative, "
        "never positive, which is what makes a maximum safe to take over a "
        "band that includes it."),
    "y tail form": (
        "`y_tail_terminal_off_leg_over_ink_width` is the leg's carrier at the "
        "terminal's height minus the terminal run's own centre, over the ink "
        "width -- how far LEFT of the leg's line the tail ends.  It is the "
        "sub-population selector, not a quality measure: a geometric y whose "
        "tail is the leg continued and cut reads ~0 and a hooked tail a tenth "
        "or more."),
    "g link": (
        "NOT re-stated.  `g_link_waist_h_over_ink_width` is an existing bound "
        "row over the 46 binocular faces -- the horizontal centre of the "
        "narrowest ink between the eye's underside and the baseline, over the "
        "ink width -- and it is the quantity the observation is about.  This "
        "module re-runs it unchanged (`SettlingProfile.m_binocular_g`), "
        "reports its distribution over the subset, and reads OUR OWN "
        "binocular g through the same code.  Binocular detection is by the "
        "eye's FLOOR, not by counting counters; three faces draw a binocular "
        "g whose lower loop is open."),
    "ours": (
        "Our own numbers come from `phene-type build --renderer grotesque --seed "
        "7` per genome, read through the same SettlingProfile code as a "
        "reference face.  They are reported and never bound: a verdict row is "
        "a fact about the population."),
}

#: The replication set's readings, pre-registered.  Rounded to 4 places.
#:
#: The columns are the REPLICATION SET's roles, and which face each role
#: resolves to is the selection rule's answer, recomputed from the population
#: at run time (``tools/replication.py``).  The readings published against
#: named faces are archived in
#: ``refdata/replication-history/measure_owner_round.json``.
#:
#: ``g_storey`` is in the table rather than asserted in code, because the
#: replication set is not all one storey: two of its roles draw a BINOCULAR g
#: and so carry a ``g_link_waist_h_over_ink_width`` column.
EXPECTED: Dict[str, Dict[str, object]] = {
    "grotesque-representative": {
        "comma_left_edge_risers": 0.0,
        "comma_left_edge_second_riser_over_ink_width": 0.0,
        "question_tail_foot_slope_deg": 5.1116,
        "question_tail_steepest_v_over_tail": 0.5125,
        "question_tail_waist_h_over_ink_width": 0.6401,
        "question_tail_waist_v_over_cap_height": 0.5309,
        "y_right_edge_turn_max_deg": 0.0402,
        "y_right_edge_turn_rms_deg": 0.0052,
        "y_tail_carrier_offset_max_over_ink_width": -0.0057,
        "y_tail_terminal_off_leg_over_ink_width": 0.1479,
        "g_storey": "single",
    },
    "humanist-representative": {
        "comma_left_edge_risers": 1.0,
        "comma_left_edge_second_riser_over_ink_width": 0.0,
        "question_tail_foot_slope_deg": 1.2992,
        "question_tail_steepest_v_over_tail": 0.4688,
        "question_tail_waist_h_over_ink_width": 0.6433,
        "question_tail_waist_v_over_cap_height": 0.5804,
        "y_right_edge_turn_max_deg": 0.0,
        "y_right_edge_turn_rms_deg": 0.0,
        "y_tail_carrier_offset_max_over_ink_width": -0.0018,
        "y_tail_terminal_off_leg_over_ink_width": 0.0117,
        "g_storey": "binocular",
        "g_link_waist_h_over_ink_width": 0.1911,
    },
    "geometric-representative": {
        "comma_left_edge_risers": 0.0,
        "comma_left_edge_second_riser_over_ink_width": 0.0,
        "question_tail_foot_slope_deg": 10.3842,
        "question_tail_steepest_v_over_tail": 0.5437,
        "question_tail_waist_h_over_ink_width": 0.7145,
        "question_tail_waist_v_over_cap_height": 0.5095,
        "y_right_edge_turn_max_deg": 0.0,
        "y_right_edge_turn_rms_deg": 0.0,
        "y_tail_carrier_offset_max_over_ink_width": -0.007,
        "y_tail_terminal_off_leg_over_ink_width": 0.0155,
        "g_storey": "single",
    },
    "serif-representative": {
        "comma_left_edge_risers": 0.0,
        "comma_left_edge_second_riser_over_ink_width": 0.0,
        "question_tail_foot_slope_deg": -1.7446,
        "question_tail_steepest_v_over_tail": 0.7688,
        "question_tail_waist_h_over_ink_width": 0.5724,
        "question_tail_waist_v_over_cap_height": 0.8601,
        "y_right_edge_turn_max_deg": 0.4407,
        "y_right_edge_turn_rms_deg": 0.1834,
        "y_tail_carrier_offset_max_over_ink_width": -0.0114,
        "y_tail_terminal_off_leg_over_ink_width": 0.218,
        "g_storey": "binocular",
        "g_link_waist_h_over_ink_width": 0.2165,
    },
}

#: Population facts the official run asserts.
CENSUS: Dict[str, object] = {
    # comma: nobody in the population has a second riser.
    "comma_faces": 72,
    "comma_risers_0": 38,
    "comma_risers_1": 34,
    "comma_risers_2_or_more": 0,
    "comma_second_riser_max": 0.0,
    # question: the tail ends plumb and leans hardest in the middle.
    "question_faces": 72,
    "question_foot_slope_within_10deg": 58,
    "question_foot_slope_within_20deg": 68,
    "question_foot_slope_at_or_over_40deg": 0,
    "question_steepest_interior": 70,
    # y: the two tail forms, and the hooked subset's own numbers.
    "y_faces": 72,
    "y_straight_tail_faces": 12,
    "y_hooked_tail_faces": 60,
    "y_hooked_turn_max_worst": 1.4178,
    "y_hooked_carrier_offset_worst": 0.008,
    # g: the binocular subset, and which side the link is on.
    "g_binocular_faces": 46,
    "g_link_waist_min": 0.1161,
    "g_link_waist_max": 0.3499,
    "g_link_waist_over_half_faces": 0,
}

#: The rows this tool lands.  `g_link_waist_h_over_ink_width` is deliberately
#: absent: it is already a bound row and this module only re-reads it.
LANDED: Tuple[str, ...] = (
    "comma_left_edge_second_riser_over_ink_width",
    "question_tail_foot_slope_deg",
    "question_tail_steepest_v_over_tail",
    "question_tail_waist_h_over_ink_width",
    "question_tail_waist_v_over_cap_height",
    "y_right_edge_turn_max_deg",
    "y_right_edge_turn_rms_deg",
    "y_tail_carrier_offset_max_over_ink_width",
    "y_tail_terminal_off_leg_over_ink_width",
)

DOMAINS: Dict[str, Dict[str, object]] = {
    "comma_left_edge_second_riser_over_ink_width": {
        "axis": "h", "cross_subject": False, "domain": "length",
        "reference": "own ink width", "space": "ink", "subject": "comma",
        "note": ("the SECOND-largest rightward step in the comma's left ink "
                 "edge, over its own ink width; a dot-and-tail comma has one "
                 "step (the head's) and a wedge comma none, so a non-zero "
                 "reading is a spur or a seam in the middle of the tail")},
    "question_tail_foot_slope_deg": {
        "axis": "none", "cross_subject": False, "domain": "turn-angle",
        "reference": "degrees off vertical, font units", "space": "ink",
        "subject": "question",
        "note": ("the tail's direction where it ends, fitted over 5..20 % of "
                 "the tail band: 0 is a tail that ends plumb above the dot, "
                 "positive one still leaning right as it descends")},
    "question_tail_steepest_v_over_tail": {
        "axis": "v", "cross_subject": False, "domain": "v-position",
        "reference": "the tail band's own height", "space": "centreline",
        "subject": "question",
        "note": ("where the tail's centre path leans hardest, over its own "
                 "band (0 = the foot, 1 = the arch's aperture); an interior "
                 "reading is a path that turned one way and then the other, "
                 "which `form: arc` forbids by definition")},
    "question_tail_waist_h_over_ink_width": {
        "axis": "h", "cross_subject": False, "domain": "h-position",
        "reference": "own ink width", "space": "centreline",
        "subject": "question",
        "note": ("the tail's own centre where its lean peaks, over the mark's "
                 "ink width -- the waist a description places as the waypoint "
                 "an `s_curve` needs, stated where the description states it")},
    "question_tail_waist_v_over_cap_height": {
        "axis": "v", "cross_subject": False, "domain": "v-position",
        "reference": "cap height", "space": "centreline",
        "subject": "question",
        "note": ("the height of that waist over the cap -- the frame "
                 "question.yaml is written in, so the row and the placement "
                 "are in one domain")},
    "y_right_edge_turn_max_deg": {
        "axis": "none", "cross_subject": False, "domain": "turn-angle",
        "reference": "degrees, isotropic frame", "space": "ink",
        "subject": "y",
        "note": ("the largest turn between consecutive chords of the y's RIGHT "
                 "outer edge over 0.30 x-heights each side of the crotch "
                 "merge: a tail continuing the leg leaves that edge straight")},
    "y_right_edge_turn_rms_deg": {
        "axis": "none", "cross_subject": False, "domain": "turn-angle",
        "reference": "degrees, isotropic frame", "space": "ink",
        "subject": "y",
        "note": ("the rms turn over the same band -- the edge's own curvature "
                 "floor, which is what makes the maximum readable")},
    "y_tail_carrier_offset_max_over_ink_width": {
        "axis": "h", "cross_subject": False, "domain": "h-position",
        "reference": "own ink width", "space": "centreline", "subject": "y",
        "note": ("the tail's own run centre against the right limb's carrier "
                 "continued past the crotch, over the ink width, maximised "
                 "over 0.35 x-heights below the merge; positive is right of "
                 "the carrier, which is where a tail that leaves vertically "
                 "goes and where the merged band cannot put it")},
    "y_tail_terminal_off_leg_over_ink_width": {
        "axis": "h", "cross_subject": False, "domain": "h-position",
        "reference": "own ink width", "space": "centreline", "subject": "y",
        "note": ("how far LEFT of the leg's own carrier the tail terminates, "
                 "over the ink width; the sub-population selector -- a "
                 "geometric y whose tail is the leg cut off reads ~0")},
}


# --------------------------------------------------------------------------
# the probes, each written against a GlyphGeometry so the same code reads a
# reference face and our own built OTF
# --------------------------------------------------------------------------

def probe_comma(g) -> Dict[str, float]:
    """Observation 1: the risers in the comma's left ink edge."""
    x0, y0, x1, y1 = g.bounds
    width, height = x1 - x0, y1 - y0
    vs = np.linspace(COMMA_V0, COMMA_V1, COMMA_ROWS)
    hs = []
    for v in vs:
        runs = g.h_runs(y0 + v * height)
        hs.append((runs[0][0] - x0) / width if runs else float("nan"))
    hs = np.array(hs)
    if not np.isfinite(hs).all():
        return {}
    steps = hs[:-1] - hs[1:]                       # walking DOWN the profile
    risers: List[Tuple[float, int]] = []
    for index, step in enumerate(steps):
        if step <= COMMA_RISER:
            continue
        if risers and index - risers[-1][1] <= COMMA_MERGE_ROWS:
            risers[-1] = (risers[-1][0] + step, index)
        else:
            risers.append((step, index))
    sizes = sorted((size for size, _ in risers), reverse=True)
    return {"comma_left_edge_risers": float(len(sizes)),
            "comma_left_edge_second_riser_over_ink_width":
                float(sizes[1]) if len(sizes) > 1 else 0.0}


def ink_bands(g, samples: int = 1200) -> List[Tuple[float, float]]:
    """The glyph's maximal contiguous vertical ink bands, bottom-up."""
    _, y0, _, y1 = g.bounds
    ys = np.linspace(y0, y1, samples)
    out: List[Tuple[float, float]] = []
    start: Optional[float] = None
    for index, y in enumerate(ys):
        if g.h_runs(y):
            if start is None:
                start = float(y)
        elif start is not None:
            out.append((start, float(ys[index - 1])))
            start = None
    if start is not None:
        out.append((start, float(ys[-1])))
    return out


def tail_path(g):
    """The question's TAIL BAND and the single run's centre across it.

    Returns ``(tv, tc, frac, span)`` -- the sampled heights, the run centres,
    each height as a fraction of the band (0 = the foot, 1 = the arch's
    aperture) and the band's own height -- or ``None`` where the mark does not
    present a readable tail.  Shared by every probe that needs a quantity
    over that band.
    """
    bands = ink_bands(g)
    if len(bands) < 2:
        return None
    lo, hi = bands[-1]
    ys = np.linspace(lo, hi, 600)
    two = [float(y) for y in ys if len(g.h_runs(y)) >= 2]
    top = min(two) if two else hi
    span = top - lo
    if span <= 0.05 * (hi - lo):
        return None
    tv = np.linspace(lo, top, QUESTION_ROWS)
    tc = []
    for y in tv:
        runs = g.h_runs(y)
        tc.append((runs[0][0] + runs[-1][1]) / 2.0
                  if len(runs) == 1 else float("nan"))
    tc = np.array(tc)
    keep = np.isfinite(tc)
    tv, tc = tv[keep], tc[keep]
    if len(tv) < 40:
        return None
    return tv, tc, (tv - tv[0]) / span, span


def probe_question(g, cap: float = 1.0) -> Dict[str, float]:
    """Observation 2: does the tail recurve, and does it end plumb?"""
    path = tail_path(g)
    if path is None:
        return {}
    tv, tc, frac, span = path
    sel = (frac >= QUESTION_FOOT[0]) & (frac <= QUESTION_FOOT[1])
    if sel.sum() < 4:
        return {}
    foot = math.degrees(math.atan(np.polyfit(tv[sel], tc[sel], 1)[0]))
    window = max(3, int(QUESTION_WINDOW * len(tv)))
    best: Optional[Tuple[float, float]] = None
    for index in range(len(tv) - window):
        slope = np.polyfit(tv[index:index + window],
                           tc[index:index + window], 1)[0]
        here = (abs(slope), float(frac[index + window // 2]))
        if best is None or here[0] > best[0]:
            best = here
    # the WAIST, in the terms a description places a waypoint in: the tail's
    # centre where its lean peaks, over the mark's ink width, and that point's
    # height over the CAP -- which is the frame question.yaml is written in.
    index = min(range(len(frac)), key=lambda i: abs(frac[i] - best[1]))
    x0, y0, x1, y1 = g.bounds
    return {"question_tail_foot_slope_deg": foot,
            "question_tail_steepest_v_over_tail": best[1],
            "question_tail_waist_h_over_ink_width": float((tc[index] - x0)
                                                      / (x1 - x0)),
            "question_tail_waist_v_over_cap_height": float(tv[index] / cap)}


def probe_y(g, xh: float) -> Dict[str, float]:
    """Observation 3: does the tail continue the right limb, or leave it?"""
    x0, y0, x1, y1 = g.bounds
    width, height = x1 - x0, y1 - y0
    lv = np.linspace(Y_LIMB_BAND[0] * xh, Y_LIMB_BAND[1] * xh, 41)
    lc = []
    for y in lv:
        runs = g.h_runs(y)
        lc.append((runs[-1][0] + runs[-1][1]) / 2.0
                  if len(runs) >= 2 else float("nan"))
    lc = np.array(lc)
    if not np.isfinite(lc).all():
        return {}
    slope, intercept = np.polyfit(lv, lc, 1)

    merge: Optional[float] = None
    for y in np.linspace(0.95 * xh, -0.05 * xh, 800):
        if len(g.h_runs(y)) < 2:
            merge = float(y)
            break
    if merge is None:
        return {}

    v0 = max((merge - Y_EDGE_BAND * xh - y0) / height, 0.02)
    v1 = min((merge + Y_EDGE_BAND * xh - y0) / height, 0.98)
    vs = np.linspace(v0, v1, Y_EDGE_ROWS)
    hs = []
    for v in vs:
        runs = g.h_runs(y0 + v * height)
        hs.append((runs[-1][1] - x0) / width if runs else float("nan"))
    hs = np.array(hs)
    if not np.isfinite(hs).all():
        return {}
    aspect = width / height
    pts = np.array([[h * aspect, v] for h, v in zip(hs, vs)])
    turns = []
    for index in range(1, len(pts) - 1):
        a, b = pts[index] - pts[index - 1], pts[index + 1] - pts[index]
        turns.append(math.degrees(
            math.atan2(a[0] * b[1] - a[1] * b[0], a @ b)))
    if not turns:
        return {}

    offsets = []
    for index in range(61):
        y = merge - Y_TAIL_REACH * xh * index / 60.0
        if y < y0:
            break
        runs = g.h_runs(y)
        if len(runs) != 1:
            continue
        centre = (runs[0][0] + runs[0][1]) / 2.0
        offsets.append((centre - (slope * y + intercept)) / width)
    if not offsets:
        return {}

    runs = g.h_runs(y0 + 0.02 * height)
    if not runs:
        return {}
    foot = y0 + 0.02 * height
    terminal = ((slope * foot + intercept)
                - (runs[-1][0] + runs[-1][1]) / 2.0) / width
    return {"y_right_edge_turn_max_deg": abs(max(turns, key=abs)),
            "y_right_edge_turn_rms_deg":
                float(np.sqrt(np.mean(np.square(turns)))),
            "y_tail_carrier_offset_max_over_ink_width": float(max(offsets)),
            "y_tail_terminal_off_leg_over_ink_width": float(terminal),
            "y_crotch_merge_v_over_x_height": merge / xh}


def probe_g(profile: SettlingProfile) -> Dict[str, object]:
    """Observation 4: re-read the shipped `g_link_*` rows, and the storey."""
    values = profile.m_binocular_g()
    out: Dict[str, object] = {k: v for k, v in values.items() if "link" in k}
    out["g_storey"] = profile.census.get("g_storey")
    return out


def measure_face(profile: SettlingProfile) -> Dict[str, object]:
    """Every probe over one face, keyed by measure name."""
    out: Dict[str, object] = {}
    comma = profile.cg(CH["comma"])
    if comma is not None:
        out.update(probe_comma(comma))
    question = profile.cg(CH["question"])
    if question is not None:
        out.update(probe_question(question, profile.cap))
    why = profile.cg(CH["y"])
    if why is not None and profile.xh:
        out.update(probe_y(why, profile.xh))
    out.update(probe_g(profile))
    return out


# --------------------------------------------------------------------------
# populations
# --------------------------------------------------------------------------

def reference_profiles() -> List[Tuple[str, SettlingProfile]]:
    """The replication set, by role (``tools/replication.py``)."""
    return PROBE.replication_profiles()


def our_profiles(directory: Optional[str] = None
                 ) -> List[Tuple[str, SettlingProfile]]:
    """One build per genome, `--renderer grotesque --seed 7`, read as a face."""
    made = directory is None
    directory = directory or tempfile.mkdtemp(prefix="phene-type-owner-round-")
    out = []
    for genome in GENOMES:
        path = os.path.join(directory, f"{genome}.otf")
        if made or not os.path.exists(path):
            subprocess.run(
                [sys.executable, "-m", "phene_type.cli", "build",
                 "--genome", genome, "--renderer", "grotesque", "--seed", "7",
                 "--no-specimens", "--out", path],
                cwd=ROOT, check=True, capture_output=True)
        out.append((genome, SettlingProfile(path, genome, "grotesque", None)))
    return out


# --------------------------------------------------------------------------
# the reproduction guard
# --------------------------------------------------------------------------

def check() -> int:
    """Assert this code reproduces every number this module published."""
    bad: List[str] = []
    for label, profile in reference_profiles():
        want = EXPECTED.get(label)
        if want is None:
            continue
        got = measure_face(profile)
        print(f"  {label}")
        for measure, expect in sorted(want.items()):
            value = got.get(measure)
            value = round(float(value), 4) if isinstance(value, float) else value
            mark = "OK " if value == expect else "BAD"
            if value != expect:
                bad.append(f"{label}/{measure}: {value!r} != {expect!r}")
            print(f"    [{mark}] {measure:46s} {value}")
    binocular = sum(1 for column in EXPECTED.values()
                    if column.get("g_storey") == "binocular")
    print(f"\n  {binocular} of {len(EXPECTED)} role(s) draw a binocular g, so "
          f"the replication set carries a g_link_* column of its own")
    if bad:
        print("\nREPRODUCTION FAILED:")
        for line in bad:
            print("  " + line)
        return 1
    print("  reproduction guard: every pre-registered reference value matched")
    return 0


# --------------------------------------------------------------------------
# the official run
# --------------------------------------------------------------------------

def censuses(measures: Dict[str, Dict[str, object]]) -> Dict[str, object]:
    """The population facts this module states, computed."""
    def column(name: str) -> List[float]:
        return [float(row[name]) for row in measures.values()
                if isinstance(row.get(name), float) and np.isfinite(row[name])]

    risers = [int(row["comma_left_edge_risers"]) for row in measures.values()
              if "comma_left_edge_risers" in row]
    second = column("comma_left_edge_second_riser_over_ink_width")
    foot = column("question_tail_foot_slope_deg")
    steep = column("question_tail_steepest_v_over_tail")
    off = {label: float(row["y_tail_terminal_off_leg_over_ink_width"])
           for label, row in measures.items()
           if isinstance(row.get("y_tail_terminal_off_leg_over_ink_width"), float)}
    straight = [l for l, v in off.items() if abs(v) < Y_STRAIGHT]
    hooked = [l for l, v in off.items() if abs(v) >= Y_STRAIGHT]
    hooked_turn = [float(measures[l]["y_right_edge_turn_max_deg"])
                   for l in hooked]
    hooked_off = [float(measures[l]["y_tail_carrier_offset_max_over_ink_width"])
                  for l in hooked]
    binocular = [l for l, row in measures.items()
                 if row.get("g_storey") == "binocular"]
    waist = [float(measures[l]["g_link_waist_h_over_ink_width"]) for l in binocular
             if isinstance(measures[l].get("g_link_waist_h_over_ink_width"), float)]
    return {
        "comma_faces": len(risers),
        "comma_risers_0": sum(1 for r in risers if r == 0),
        "comma_risers_1": sum(1 for r in risers if r == 1),
        "comma_risers_2_or_more": sum(1 for r in risers if r >= 2),
        "comma_second_riser_max": round(max(second), 4) if second else None,
        "question_faces": len(foot),
        "question_foot_slope_within_10deg": sum(1 for v in foot if abs(v) <= 10),
        "question_foot_slope_within_20deg": sum(1 for v in foot if abs(v) <= 20),
        "question_foot_slope_at_or_over_40deg":
            sum(1 for v in foot if abs(v) >= 40),
        "question_steepest_interior":
            sum(1 for v in steep if 0.15 <= v <= 0.85),
        "y_faces": len(off),
        "y_straight_tail_faces": len(straight),
        "y_hooked_tail_faces": len(hooked),
        "y_hooked_turn_max_worst": round(max(hooked_turn), 4),
        "y_hooked_carrier_offset_worst": round(max(hooked_off), 4),
        "y_straight_tail_labels": sorted(straight),
        "g_binocular_faces": len(binocular),
        "g_link_waist_min": round(min(waist), 4),
        "g_link_waist_max": round(max(waist), 4),
        "g_link_waist_median": round(float(np.median(waist)), 4),
        "g_link_waist_over_half_faces": sum(1 for v in waist if v > 0.5),
        "g_binocular_labels": sorted(binocular),
    }


def where_we_sit(ours: Dict[str, Dict[str, object]],
                 measures: Dict[str, Dict[str, object]]) -> Dict[str, object]:
    """Our own reading against the population's, per bound measure."""
    out: Dict[str, object] = {}
    for measure in LANDED + ("g_link_waist_h_over_ink_width",):
        values = np.array([float(row[measure]) for row in measures.values()
                           if isinstance(row.get(measure), float)
                           and np.isfinite(row[measure])])
        if not len(values):
            continue
        entry: Dict[str, object] = {
            "population": {"n": int(len(values)),
                           "min": round(float(values.min()), 4),
                           "median": round(float(np.median(values)), 4),
                           "max": round(float(values.max()), 4)}}
        for genome, row in ours.items():
            value = row.get(measure)
            if not isinstance(value, float) or not np.isfinite(value):
                continue
            entry[genome] = {
                "value": round(float(value), 4),
                "percentile": round(float((values < value).mean() * 100), 1),
                "outside_population": bool(value < values.min()
                                           or value > values.max())}
        out[measure] = entry
    return out


def question_only_run() -> Dict[str, object]:
    """The question's own probes over the bound population, and nothing else.

    Restricting the run to one glyph is a cost decision and nothing else --
    same probe, same population, same rows.
    """
    print("measuring the question over the bound population ...")
    measures: Dict[str, Dict[str, object]] = {}
    classes: Dict[str, str] = {}
    for label, klass, path, family in bound_population():
        try:
            profile = SettlingProfile(path, label, klass, family)
            glyph = profile.cg(CH["question"])
            if glyph is None:
                continue
            measures[label] = probe_question(glyph, profile.cap)
        except Exception as exc:                    # noqa: BLE001 - reported
            print(f"  !! {label}: {type(exc).__name__}: {exc}")
            continue
        classes[label] = klass
    print(f"  {len(measures)} face(s)")
    wanted = ("question_tail_waist_h_over_ink_width",
              "question_tail_waist_v_over_cap_height")
    blob = {"fonts": {label: {**analyze_wide.axes_of(label),
                              "measures": {k: v for k, v in row.items()
                                           if k in wanted
                                           and isinstance(v, (int, float))
                                           and np.isfinite(v)}}
                      for label, row in measures.items()}}
    rows, _pop = analyze_wide.analyse(blob)
    rows = [r for r in rows if r["measure"] in wanted]
    for row in rows:
        row["batch"] = "owner-round"
        row["corpus"] = "wide2"
    rows.sort(key=lambda r: r["measure"])
    for row in rows:
        print(f"  {row['measure']:40s} {row['verdict']:10s} n={row['n']} "
              f"mean={row['mean']:.5f} min={row['min']:.5f} "
              f"max={row['max']:.5f} sd={row['sd']:.5f}")
    return {"rows": rows, "domains": {m: DOMAINS[m] for m in wanted},
            "fonts": measures}


class OwnerRound(probe_base.Probe):
    """The four rendered-set observations, as measured rows."""

    module = "measure_owner_round"
    batch = "owner-round"
    out = "owner-round.json"
    landed = LANDED
    keep = "finite"
    sort_keys = False
    method = METHOD
    domains = DOMAINS
    round_note = ("owner observation round "
                  "(docs/research/RENDER-FEEDBACK.md), 2026-09-03")
    population_note = probe_base.LEDGER_NOTE

    measure_face = staticmethod(measure_face)
    check = staticmethod(check)

    def official_run(self, our_dir: Optional[str] = None, **kw):
        sweep = self.sweep(banner="measuring the bound population ...",
                           skip_empty=False,
                           note="  {n} face(s)")

        print("measuring the replication set ...")
        primaries = {label: measure_face(p)
                     for label, p in self.replication_profiles()}

        print("measuring our own builds ...")
        ours = {genome: measure_face(p)
                for genome, p in our_profiles(our_dir)}

        census = censuses(sweep.measures)
        bad = [f"{key}: {census.get(key)!r} != {expect!r}"
               for key, expect in CENSUS.items() if census.get(key) != expect]
        if bad:
            print("\nPRE-REGISTERED CENSUS FAILED:")
            for line in bad:
                print("  " + line)
            raise SystemExit(1)
        print(f"  censuses: {len(CENSUS)} pre-registered facts, all "
              f"reproduced")

        rows, _pop = self.analyse(sweep.measures)
        landed = self.stamp(rows)
        self.report_missing(landed)
        counts = {v: sum(1 for r in landed if r["verdict"] == v)
                  for v in ("INVARIANT", "BANDED", "FREE")}
        print(f"  rows: {len(landed)}  "
              + "  ".join(f"{k} {v}" for k, v in counts.items()))

        return self.header(
            pre_registered={"references": EXPECTED, "census": CENSUS},
            census=census, primaries=primaries, ours=ours,
            where_we_sit=where_we_sit(ours, sweep.measures),
            fonts=sweep.measures, rows=landed,
            domains={m: DOMAINS[m] for m in LANDED},
            not_landed={
                "g_link_waist_h_over_ink_width": (
                    "already a bound row over the same 46-face subset and "
                    "the same quantity; re-run and reported here, never "
                    "re-stated"),
                "comma_left_edge_risers": (
                    "an integer count; reported as a census, in the shape "
                    "the spur census takes"),
                "y_crotch_merge_v_over_x_height": (
                    "an input to the two y rows' own bands, reported so the "
                    "bands can be reconstructed; not a claim about the "
                    "letterform")})

    def arguments(self, ap):
        ap.add_argument("--our-builds", default=None,
                        help="a directory of pre-built <genome>.otf files "
                             "(default: build them into a temporary "
                             "directory)")
        ap.add_argument("--only-question", action="store_true",
                        help="measure and land the question's two waist rows "
                             "only")

    def run_kwargs(self, args):
        return {"our_dir": args.our_builds}

    def dispatch(self, args):
        if not args.only_question:
            return None
        blob = question_only_run()
        with open(os.path.join(WIDE, "owner-round-waist.json"), "w") as fh:
            json.dump(blob, fh, indent=1)
        return 0

PROBE = OwnerRound()
probe_base.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
