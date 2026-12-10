#!/usr/bin/env python3
"""Official probes for shape quality, landed as verdict rows.

Five probe groups, one per shape-quality question, run over the wide
reference corpus with
the same outline machinery ``tools/measure_wide.py`` and
``tools/measure_settling.py`` use, and landed into
``refdata/wide/verdicts.json`` / ``domains.json`` under the same discipline as
``tools/measure_digit_variants.py`` and ``tools/measure_probe_batch.py``:

``R_bowl_foot_centre_over_ink_height``
    The height at which R's bowl closes onto the stem, read as
    the bowl-foot stroke's CENTRELINE.  The counter's own floor is already a
    bound row (``R_bowl_foot_over_ink_height``) and is **not** re-landed; the
    centreline is a different quantity and had no row.
``nine_outer_turn_max_deg`` / ``nine_outer_turn_rms_deg`` /
``nine_outer_extreme_v_over_ink_height`` and the three ``six_*`` twins
    The "dimple": the largest turn between consecutive chords
    of the digit's own outer edge over the band the loop and the sweep cross
    in, its rms, and the height of the edge's outer extreme.  These are the
    numbers the two join seeds were seeded from.  Those seeds are closed: the
    quantity they asked for is the ring angle at which the arc peels away from
    the loop, and `tools/measure_junction_angle.py` reads it.  The two rows
    below are kept: they are what refused the old seed's value.
``five_bowl_rise_over_ink_height`` / ``five_bowl_crown_h_over_ink_width``
    The bowl's path: how far the outer top edge RISES out of the
    corner before it crests, and where the crest sits.  Every reference rises;
    ours is monotone falling, which is that defect as a number.
``U_springing_delta_over_ink_height``
    The two springings' DISAGREEMENT.  The symmetry defect
    itself is already a bound row (``U_mirror_edge_residual_max_over_ink_width``, the same
    quantity over a narrower band) and is **not** re-landed; that the two
    springings sit at the same height is a separate claim.
``{s,S,f,o}_outline_curvature_step_ratio``
    Curvature evaluated analytically from the cubics: the mean
    jump in |k| across a join, in units of 1/cap-height, over the joins that
    are not corners.  ``o`` is the CONTROL (an unmodulated weight)
    and lands as a row for exactly that reason: the acceptance test for
    rail fairing is "s and S look like o", and a control with no
    row cannot hold a bar.

Pre-registration
----------------
``METHOD`` below is the pre-registration document, written before the official
run, and ``--check`` asserts this code reproduces **every published number**,
on both sides of the pipeline: the replication set, our own shipped glyphs, and
the 71-face spur census.  The reproduction bar is exact equality at the
published printed precision rather than a tolerance.

Three populations, deliberately distinguished:

* the **replication set** -- the subset the selection rule chooses out of the
  population, one representative per style class, addressed by ROLE and
  resolved at run time (``tools/replication.py``), plus our own shipped corpus
  built ``--renderer grotesque --seed 7``.  ``--check`` is about this set and
  this set only.
* the **census set** -- the 68 ``refdata/wide/*.ttf`` faces plus the
  population's drop-in faces (71), which is what the spur census
  globbed.
* the **bound population** -- the 72-face text-face population, which is
  the population ``verdicts.json`` states and the evidence checker binds.
  Every verdict row is over that population.

    python tools/measure_shape_quality.py --check    # reproduction guard
    python tools/measure_shape_quality.py            # -> shape-quality.json

The rows this probe produces reach ``verdicts.json`` through
``tools/regenerate_evidence.py``, which regenerates that artifact whole from
every probe's ``official_run()``.
"""
from __future__ import annotations

import glob
import math
import os
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

import probe                                                   # noqa: E402
import measure_wide as mw                                      # noqa: E402
from measure_refs import bbox_of                               # noqa: E402
from measure_settling import SettlingProfile                   # noqa: E402

ROOT, WIDE, REFDATA = probe.ROOT, probe.WIDE, probe.REFDATA

#: Where the population comes from, for the fifteen probes that import this
#: name from here rather than from ``tools/probe.py``.
bound_population = probe.bound_population

#: the build these probes read: pinned in source because ``phene-type build``
#: defaults to monoline while ``eval`` scores grotesque.
OURS_RENDERER = "grotesque"
OURS_SEED = 7
OURS_GENOME = os.path.join(ROOT, "genomes", "shipped", "neutral-grotesque.yaml")
OURS_CORPUS = os.path.join(ROOT, "corpus")

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry comes from SettlingProfile.cg() (always "
        "overlap-simplified, measure_settling.py's module docstring explains "
        "why).  The glyph's frame is the union of its CONTOURS' bounding "
        "boxes -- which is what every wave-5 helper used -- and every quantity "
        "is a within-glyph ratio over that box, except the curvature step, "
        "whose denominator is the face's own cap height (see "
        "`outline_curvature_step`).  Our own geometry is the built font's "
        "outlines, flattened at 32 steps per cubic (16 for the R probe, 64 for "
        "the curvature probe), always `--renderer grotesque --seed 7`."),
    "R_bowl_foot_centre_over_ink_height": (
        "R's eye counter is the contour of least |shoelace area|.  Take the "
        "column 25% across that counter's own h-span; on it, take the ink run "
        "immediately below the counter's floor (the last run whose top is at "
        "or below the floor + 6 units); report that run's MIDPOINT over the "
        "glyph's own ink height.  This is the bowl-foot stroke's centreline -- "
        "'the knee' -- and it is not the counter floor, which is the shipped "
        "R_bowl_foot_over_ink_height row."),
    "outer_turn": (
        "The outer edge is sampled on 61 scanlines across the band (nine: the "
        "RIGHT edge over v 0.30..0.85; six: the LEFT edge over v 0.15..0.70), "
        "each row's edge taken as a fraction of the ink width.  The samples "
        "are lifted into the ISOTROPIC frame ((h * W/H, v)) and the TURN at "
        "each interior sample is the signed angle between the chords either "
        "side of it, in degrees.  `_turn_max_deg` is the largest |turn| and "
        "`_turn_rms_deg` the rms over the band: a curvature STEP where the "
        "loop's outer edge and the sweep's cross shows up in the first and not "
        "in the second.  `_outer_extreme_v_over_height` is the height of the "
        "sampled edge's own extreme (max h for a right edge, min for a left "
        "one) -- the loop's widest point, which is where the step vanishes."),
    "five_bowl": (
        "The 5's bowl outer TOP edge is sampled by column, 35 columns over "
        "h 0.30..0.98 of the ink width; at each column the reading is the top "
        "of the highest ink run whose top lies below 0.80 of the ink height, "
        "which selects the bowl and not the bar.  `five_bowl_crown_h_over_"
        "ink_width` is the column of the highest reading and "
        "`five_bowl_rise_over_ink_height` is that reading minus the one "
        "at h 0.30, i.e. how far the "
        "edge RISES out of the corner before it crests.  A monotone falling "
        "edge reports a rise of exactly 0 and a crest at the band's own left "
        "edge, which is what ours does."),
    "U_springing_delta_over_ink_height": (
        "201 scanlines over v 0.02..0.98; on each, the left and right outer "
        "edges as fractions of the ink width.  A side's PLATEAU is the median "
        "of its own edge over v > 0.60 (the plumb part of the stem); its "
        "SPRINGING is the highest row at which that edge has left the plateau "
        "inboard by more than 0.02 of the ink width, found by scanning down "
        "from the top.  The row is |springing_L - springing_R| over the ink "
        "height: zero means the arch springs from the same height on both "
        "sides.  The symmetry defect itself -- max|L - (1 - R)| -- is NOT "
        "landed here: U_mirror_edge_residual_max_over_ink_width already states it over the "
        "bound population, and this module reports both readings side by side "
        "as a diagnostic instead of landing a near-duplicate row."),
    "outline_curvature_step": (
        "Curvature is evaluated ANALYTICALLY from the cubics, not from a "
        "raster or a resampling.  For every join between consecutive cubics of "
        "a contour, |k| is taken at the end of one and the start of the next "
        "and the JUMP is reported in units of 1/cap-height, so 1.0 is a step "
        "of one cap-height radius's worth of curvature.  A join whose tangents "
        "also turn by more than 30 degrees is a CORNER by construction -- a "
        "terminal cut, a declared corner -- and is counted, never averaged in. "
        " The row is the MEAN over the non-corner joins of every contour of "
        "the glyph.  The denominator is OS/2's sCapHeight where the face "
        "declares one and the H-glyph cap height otherwise; every role of the "
        "replication set declares one, which is what makes the replication "
        "exact.  Reported for s, S, f and -- as the CONTROL -- o, whose weight "
        "is unmodulated."),
    "ours_skeleton": (
        "The same join reading is taken on our own RESOLVED SKELETON "
        "(each segment's centreline, open) as well as on the rendered outline, "
        "because the finding is the difference between the two.  The "
        "skeleton is ours alone and lands as a diagnostic, never as a verdict "
        "row: a reference face has no skeleton to read."),
    "spur_census": (
        "The spur census: max|L - (1 - R)| over 201 rows in "
        "v 0.02..0.98 for every face of the census set that draws a U.  A "
        "spurred cap U runs one stem on to the baseline and reads several "
        "tenths; the census reports the median, the 90th percentile and every "
        "face over 0.05.  It is a CENSUS, not a verdict row."),
}

#: The published numbers, keyed by the column each was published for.
#: ``--check`` reproduces every one of these.
#:
#: The reference columns are the REPLICATION SET's ROLES, and which face each
#: role resolves to is the selection rule's answer, recomputed from the
#: population at run time (``tools/replication.py``).  The columns published
#: against named faces are archived in
#: ``refdata/replication-history/measure_shape_quality.json`` -- including the
#: spur census's list of faces over the 0.05 bar, which the guard checks by
#: COUNT because no tool here may spell a population face.
EXPECTED: Dict[str, object] = {
    # --- R: counter floor and the knee -----------------------------------
    "R_counter_bottom": {"grotesque-representative": 0.5013,
                         "humanist-representative": 0.5157,
                         "geometric-representative": 0.4909,
                         "serif-representative": 0.5405,
                         "ours": 0.5438},
    "R_bowl_foot_centre": {"grotesque-representative": 0.4446,
                           "humanist-representative": 0.4665,
                           "geometric-representative": 0.4373,
                           "serif-representative": 0.5029,
                           "ours": 0.4918},
    # --- the dimple ------------------------------------------------------
    "nine_turn_max": {"grotesque-representative": 1.63,
                      "humanist-representative": 1.94,
                      "geometric-representative": 1.53,
                      "serif-representative": 1.71,
                      "ours": 6.12},
    "nine_turn_rms": {"grotesque-representative": 0.81,
                      "humanist-representative": 1.20,
                      "geometric-representative": 0.79,
                      "serif-representative": 1.07,
                      "ours": 1.60},
    "nine_extreme_v": {"grotesque-representative": 0.538,
                       "humanist-representative": 0.685,
                       "geometric-representative": 0.502,
                       "serif-representative": 0.603,
                       "ours": 0.639},
    "six_turn_max": {"grotesque-representative": 1.61,
                     "humanist-representative": 1.88,
                     "geometric-representative": 1.53,
                     "serif-representative": 1.62,
                     "ours": 9.16},
    "six_turn_rms": {"grotesque-representative": 0.81,
                     "humanist-representative": 1.21,
                     "geometric-representative": 0.79,
                     "serif-representative": 1.05,
                     "ours": 1.80},
    "six_extreme_v": {"grotesque-representative": 0.462,
                      "humanist-representative": 0.333,
                      "geometric-representative": 0.498,
                      "serif-representative": 0.407,
                      "ours": 0.297},
    # --- five's bowl -----------------------------------------------------
    #: The `ours` column is the only one in this table that has moved, and
    #: its earlier readings are kept beside the live one: this table is a
    #: REPRODUCTION GUARD, and deleting a number it once published would
    #: destroy what it guards.  The two moves are `departs:` (five's bowl
    #: leaves its corner 10 degrees above the cardinal instead of flat along
    #: the frame) and the shoulder re-placement 0.60 -> 0.55, which followed
    #: from `five_shoulder_spring` reading the shoulder's INNER CORNER (ink)
    #: where the corpus spends it as the junction's CENTRELINE (skeleton) --
    #: half a stroke width of shoulder height.
    "five_crest": {"grotesque-representative": 0.6589,
                   "humanist-representative": 0.6432,
                   "geometric-representative": 0.6522,
                   "serif-representative": 0.6212,
                   "ours": 0.6425},        # earlier: 0.6612 / 0.6877
    "five_crest_h": {"grotesque-representative": 0.500,
                     "humanist-representative": 0.500,
                     "geometric-representative": 0.520,
                     "serif-representative": 0.500,
                     "ours": 0.560},       # earlier: 0.300 / 0.500
    "five_edge_h30": {"grotesque-representative": 0.6275,
                      "humanist-representative": 0.6301,
                      "geometric-representative": 0.6201,
                      "serif-representative": 0.5959,
                      "ours": 0.6304},     # earlier: 0.6612 / 0.6791
    "five_edge_h70": {"grotesque-representative": 0.6356,
                      "humanist-representative": 0.6240,
                      "geometric-representative": 0.6320,
                      "serif-representative": 0.6029,
                      "ours": 0.6360},     # earlier: 0.6313 / 0.6752
    "five_edge_h90": {"grotesque-representative": 0.5346,
                      "humanist-representative": 0.5383,
                      "geometric-representative": 0.5355,
                      "serif-representative": 0.5188,
                      "ours": 0.5893},     # earlier: 0.5769 / 0.6147
    "five_rise": {"grotesque-representative": 0.0314,
                  "humanist-representative": 0.0131,
                  "geometric-representative": 0.0321,
                  "serif-representative": 0.0253,
                  "ours": 0.0121},         # earlier: 0.0000 / 0.0086
    # --- U ---------------------------------------------------------------
    "U_mirror_max": {"grotesque-representative": 0.0013,
                     "humanist-representative": 0.0009,
                     "geometric-representative": 0.0016,
                     "serif-representative": 0.0034,
                     "ours": 0.0019},
    "U_mirror_mean": {"grotesque-representative": 0.0001,
                      "humanist-representative": 0.0001,
                      "geometric-representative": 0.0004,
                      "serif-representative": 0.0009,
                      "ours": 0.0002},
    "U_springing_l": {"grotesque-representative": 0.241,
                      "humanist-representative": 0.274,
                      "geometric-representative": 0.298,
                      "serif-representative": 0.231,
                      "ours": 0.231},
    "U_springing_r": {"grotesque-representative": 0.241,
                      "humanist-representative": 0.274,
                      "geometric-representative": 0.298,
                      "serif-representative": 0.246,
                      "ours": 0.231},
    # --- the curvature table ---------------------------------------------
    #: (joins, corners, |dk| mean) per column, and our skeleton beside it.
    "curvature": {
        "s": {"grotesque-representative": (32, 4, 0.961),
              "humanist-representative": (49, 2, 3.748),
              "geometric-representative": (34, 4, 1.859),
              "serif-representative": (41, 12, 0.882),
              "ours": (52, 4, 16.442)},
        "S": {"grotesque-representative": (39, 4, 0.946),
              "humanist-representative": (52, 2, 3.219),
              "geometric-representative": (37, 4, 1.251),
              "serif-representative": (45, 12, 0.694),
              "ours": (71, 4, 10.907)},
        "f": {"grotesque-representative": (17, 8, 3.559),
              "humanist-representative": (25, 10, 8.050),
              "geometric-representative": (18, 12, 2.072),
              "serif-representative": (45, 17, 1.483),
              "ours": (27, 12, 3.598)},
        "o": {"grotesque-representative": (24, 0, 0.460),
              "humanist-representative": (26, 0, 0.187),
              "geometric-representative": (24, 0, 0.342),
              "serif-representative": (24, 0, 0.284),
              "ours": (27, 0, 0.274)},
    },
    "skeleton": {"s": (5, 0, 0.000), "S": (5, 0, 0.000), "o": (3, 0, 0.000)},
    # --- the spur census over the 71-face census set ----------------------
    #: ``n_over_0_05`` is the "every face over 0.05" list reduced to its
    #: COUNT: a tool may not spell a population face, so the list is archived
    #: in
    #: ``refdata/replication-history/measure_shape_quality.json``.  With
    #: ``max`` checked beside it the pair still pins the same finding.
    "spur_census": {"n": 71, "median": 0.0048, "p90": 0.0244,
                    "n_over_0_05": 1, "max": 0.0601},
}

#: the rows this tool lands in the bound artifact, in artifact order.
NEW_ROWS: Tuple[str, ...] = (
    "R_bowl_foot_centre_over_ink_height",
    "S_outline_curvature_step_ratio",
    "U_springing_delta_over_ink_height",
    "f_outline_curvature_step_ratio",
    "five_bowl_crown_h_over_ink_width",
    "five_bowl_rise_over_ink_height",
    "nine_outer_extreme_v_over_ink_height",
    "nine_outer_turn_max_deg",
    "nine_outer_turn_rms_deg",
    "o_outline_curvature_step_ratio",
    "s_outline_curvature_step_ratio",
    "six_outer_extreme_v_over_ink_height",
    "six_outer_turn_max_deg",
    "six_outer_turn_rms_deg",
)

DOMAINS: Dict[str, Dict[str, object]] = {
    "R_bowl_foot_centre_over_ink_height": {
        "axis": "v", "cross_subject": False, "domain": "v-position",
        "reference": "own ink height", "space": "ink", "subject": "R",
        "note": ("the bowl-foot STROKE's centreline where the bowl closes on "
                 "the stem -- 'the knee' -- over the glyph's own ink height; "
                 "R_bowl_foot_over_ink_height is the counter's FLOOR, a different "
                 "quantity in the same domain")},
    "U_springing_delta_over_ink_height": {
        "axis": "v", "cross_subject": False, "domain": "length",
        "reference": "own ink height", "space": "ink", "subject": "U",
        "note": ("|left springing - right springing| over the ink height: how "
                 "far apart the arch's two springings sit.  Zero means the "
                 "arch springs from the same height on both sides")},
    "five_bowl_crown_h_over_ink_width": {
        "axis": "h", "cross_subject": False, "domain": "h-position",
        "reference": "own ink width", "space": "ink", "subject": "five",
        "note": ("where the bowl's outer top edge crests, over the glyph's "
                 "own ink width; a monotone falling edge reports the band's "
                 "own left limit (0.30)")},
    "five_bowl_rise_over_ink_height": {
        "axis": "v", "cross_subject": False, "domain": "length",
        "reference": "own ink height", "space": "ink", "subject": "five",
        "note": ("how far the bowl's outer top edge RISES out of the corner "
                 "before it crests, over the glyph's own ink height; 0 means "
                 "it never rises")},
    "nine_outer_extreme_v_over_ink_height": {
        "axis": "v", "cross_subject": False, "domain": "v-position",
        "reference": "own ink height", "space": "ink", "subject": "nine",
        "note": ("the height of the right outer edge's own extreme over "
                 "v 0.30..0.85 -- the loop's widest point")},
    "nine_outer_turn_max_deg": {
        "axis": "none", "cross_subject": False, "domain": "turn-angle",
        "reference": "degrees, isotropic frame", "space": "ink",
        "subject": "nine",
        "note": ("the largest turn between consecutive chords of the right "
                 "outer edge over v 0.30..0.85: a curvature STEP where the "
                 "loop and the sweep cross reads here and nowhere else")},
    "nine_outer_turn_rms_deg": {
        "axis": "none", "cross_subject": False, "domain": "turn-angle",
        "reference": "degrees, isotropic frame", "space": "ink",
        "subject": "nine",
        "note": ("the rms turn over the same band -- the edge's own curvature "
                 "floor, which is what makes the maximum readable")},
    "six_outer_extreme_v_over_ink_height": {
        "axis": "v", "cross_subject": False, "domain": "v-position",
        "reference": "own ink height", "space": "ink", "subject": "six",
        "note": ("the height of the left outer edge's own extreme over "
                 "v 0.15..0.70 -- the loop's widest point")},
    "six_outer_turn_max_deg": {
        "axis": "none", "cross_subject": False, "domain": "turn-angle",
        "reference": "degrees, isotropic frame", "space": "ink",
        "subject": "six",
        "note": ("the largest turn between consecutive chords of the left "
                 "outer edge over v 0.15..0.70")},
    "six_outer_turn_rms_deg": {
        "axis": "none", "cross_subject": False, "domain": "turn-angle",
        "reference": "degrees, isotropic frame", "space": "ink",
        "subject": "six",
        "note": "the rms turn over the same band",
    },
}
for _ch, _subject, _what in (("s", "s", "the lowercase s"),
                             ("S", "S", "the cap S"),
                             ("f", "f", "the f"),
                             ("o", "o", "the o -- the round's CONTROL, an "
                                        "unmodulated weight")):
    DOMAINS[f"{_subject}_outline_curvature_step_ratio"] = {
        "axis": "none", "cross_subject": False, "domain": "curvature-step",
        "reference": "1/cap height", "space": "outline", "subject": _subject,
        "note": (f"mean jump in |curvature| across a join of {_what}'s "
                 "rendered outline, in units of 1/cap-height, over the joins "
                 "that are not corners (tangents turning by more than 30 "
                 "degrees are corners by construction and are counted, not "
                 "averaged)"),
    }


# --------------------------------------------------------------------------
# geometry helpers -- the frame rule
# --------------------------------------------------------------------------

def contour_box(g) -> Tuple[float, float, float, float]:
    """The union of the glyph's contours' bounding boxes."""
    xs: List[float] = []
    ys: List[float] = []
    for contour in g.contours:
        b = bbox_of(contour)
        xs += [b[0], b[2]]
        ys += [b[1], b[3]]
    return min(xs), min(ys), max(xs), max(ys)


def _shoelace(contour) -> float:
    a = 0.0
    n = len(contour)
    for i in range(n):
        x0, y0 = contour[i]
        x1, y1 = contour[(i + 1) % n]
        a += x0 * y1 - x1 * y0
    return abs(a) / 2.0


# --------------------------------------------------------------------------
# the probes, each written against a (h_runs, v_runs, contours, box) view so
# the same code reads a reference face and our own built outline
# --------------------------------------------------------------------------

def probe_R(contours, h_runs, v_runs) -> Dict[str, float]:
    """The counter floor and the bowl-foot centreline."""
    xs = [p[0] for c in contours for p in c]
    ys = [p[1] for c in contours for p in c]
    x0, y0, y1 = min(xs), min(ys), max(ys)
    height = y1 - y0
    k = min(range(len(contours)), key=lambda i: _shoelace(contours[i]))
    cx = [p[0] for p in contours[k]]
    cy = [p[1] for p in contours[k]]
    counter = (min(cx), min(cy), max(cx), max(cy))
    out = {"R_counter_bottom_over_height": (counter[1] - y0) / height}
    column = counter[0] + 0.25 * (counter[2] - counter[0])
    below = [q for q in v_runs(column) if q[1] <= counter[1] + 6]
    if below:
        run = max(below, key=lambda q: q[1])
        out["R_bowl_foot_centre_over_ink_height"] = (
            (0.5 * (run[0] + run[1]) - y0) / height)
        out["R_bowl_foot_run_lo"] = (run[0] - y0) / height
        out["R_bowl_foot_run_hi"] = (run[1] - y0) / height
    return out


def probe_outer_edge(contours, h_runs, side: str, v0: float, v1: float,
                     n: int = 61) -> Dict[str, float]:
    """The outer edge's turn statistics and its own extreme."""
    xs = [p[0] for c in contours for p in c]
    ys = [p[1] for c in contours for p in c]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    width, height = x1 - x0, y1 - y0
    vs = np.linspace(v0, v1, n)
    hs = []
    for v in vs:
        runs = h_runs(y0 + v * height)
        if not runs:
            hs.append(float("nan"))
            continue
        edge = runs[-1][1] if side == "right" else runs[0][0]
        hs.append((edge - x0) / width)
    hs = np.array(hs)
    if not np.isfinite(hs).all():
        return {}
    aspect = width / height
    pts = np.array([[h * aspect, v] for h, v in zip(hs, vs)])
    turns = []
    for i in range(1, len(pts) - 1):
        a = pts[i] - pts[i - 1]
        b = pts[i + 1] - pts[i]
        turns.append(math.degrees(math.atan2(a[0] * b[1] - a[1] * b[0], a @ b)))
    if not turns:
        return {}
    extreme = int(np.argmax(hs)) if side == "right" else int(np.argmin(hs))
    return {
        "turn_max_deg": abs(max(turns, key=abs)),
        "turn_rms_deg": float(np.sqrt(np.mean(np.square(turns)))),
        "outer_extreme_v_over_ink_height": float(vs[extreme]),
    }


def probe_five(contours, v_runs) -> Dict[str, float]:
    """The bowl's outer top edge -- its crest and its rise."""
    xs = [p[0] for c in contours for p in c]
    ys = [p[1] for c in contours for p in c]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    width, height = x1 - x0, y1 - y0
    hs = np.linspace(0.30, 0.98, 35)
    tops = []
    for h in hs:
        runs = v_runs(x0 + h * width)
        cand = [q for q in runs if (q[1] - y0) / height < 0.80]
        tops.append((max(q[1] for q in cand) - y0) / height if cand
                    else float("nan"))
    tops = np.array(tops)
    if not np.isfinite(tops).all():
        return {}
    k = int(np.argmax(tops))
    return {
        "five_bowl_crest_over_height": float(tops[k]),
        "five_bowl_crown_h_over_ink_width": float(hs[k]),
        "five_bowl_rise_over_ink_height": float(tops[k] - tops[0]),
        "five_bowl_edge_h30": float(tops[0]),
        "five_bowl_edge_h70": float(tops[int(np.argmin(abs(hs - 0.70)))]),
        "five_bowl_edge_h90": float(tops[int(np.argmin(abs(hs - 0.90)))]),
    }


def probe_U(contours, h_runs) -> Dict[str, float]:
    """The mirror defect (diagnostic) and the springings' delta."""
    xs = [p[0] for c in contours for p in c]
    ys = [p[1] for c in contours for p in c]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    width, height = x1 - x0, y1 - y0
    vs = np.linspace(0.02, 0.98, 201)
    left, right = [], []
    for v in vs:
        runs = h_runs(y0 + v * height)
        if not runs:
            left.append(np.nan)
            right.append(np.nan)
            continue
        left.append((runs[0][0] - x0) / width)
        right.append((runs[-1][1] - x0) / width)
    left = np.array(left)
    right = np.array(right)
    defect = np.abs(left - (1.0 - right))
    ok = np.isfinite(defect)
    if not ok.any():
        return {}

    def springing(edge: np.ndarray, sign: int) -> float:
        band = [i for i, v in enumerate(vs) if v > 0.60]
        plateau = np.nanmedian(edge[band])
        for i in range(len(vs) - 1, -1, -1):
            if np.isfinite(edge[i]) and (edge[i] - plateau) * sign > 0.02:
                return float(vs[i])
        return float("nan")

    sl = springing(left, +1)
    sr = springing(right, -1)
    out = {
        "U_edge_mirror_defect_max": float(np.nanmax(defect[ok])),
        "U_edge_mirror_defect_mean": float(np.nanmean(defect[ok])),
    }
    if math.isfinite(sl) and math.isfinite(sr):
        out["U_springing_l_over_height"] = sl
        out["U_springing_r_over_height"] = sr
        out["U_springing_delta_over_ink_height"] = abs(sl - sr)
    return out


# --------------------------------------------------------------------------
# exact curvature from the cubics
# --------------------------------------------------------------------------

def _d1(cubic, t: float) -> np.ndarray:
    p0, c1, c2, p3 = [np.array(p, dtype=float) for p in cubic]
    mt = 1.0 - t
    return 3 * mt * mt * (c1 - p0) + 6 * mt * t * (c2 - c1) + 3 * t * t * (p3 - c2)


def _d2(cubic, t: float) -> np.ndarray:
    p0, c1, c2, p3 = [np.array(p, dtype=float) for p in cubic]
    mt = 1.0 - t
    return 6 * mt * (c2 - 2 * c1 + p0) + 6 * t * (p3 - 2 * c2 + c1)


def _kappa(cubic, t: float) -> float:
    a = _d1(cubic, t)
    b = _d2(cubic, t)
    norm = (a[0] ** 2 + a[1] ** 2) ** 1.5
    return 0.0 if norm < 1e-12 else float((a[0] * b[1] - a[1] * b[0]) / norm)


def joins(path: Sequence, closed: bool, cap: float) -> List[Tuple[float, float]]:
    """(|dk| * cap, tangent turn in degrees) for every join of one path."""
    out: List[Tuple[float, float]] = []
    n = len(path)
    for i in (range(n) if closed else range(n - 1)):
        c = path[i]
        d = path[(i + 1) % n]
        ta, tb = _d1(c, 1.0), _d1(d, 0.0)
        if math.hypot(*ta) < 1e-9 or math.hypot(*tb) < 1e-9:
            continue
        angle = abs(math.degrees(math.atan2(ta[0] * tb[1] - ta[1] * tb[0],
                                            ta @ tb)))
        out.append((abs(_kappa(c, 1.0) - _kappa(d, 0.0)) * cap, angle))
    return out


#: a join whose tangents turn by more than this is a CORNER by construction.
CORNER_DEG = 30.0


def curvature_step(all_joins: Sequence[Tuple[float, float]]
                   ) -> Optional[Dict[str, float]]:
    smooth = [j for j, a in all_joins if a <= CORNER_DEG]
    corners = [1 for j, a in all_joins if a > CORNER_DEG]
    if not smooth:
        return None
    return {"joins": float(len(all_joins)), "corners": float(len(corners)),
            "step_mean": float(np.mean(smooth)),
            "step_p90": float(np.percentile(smooth, 90)),
            "step_max": float(max(smooth))}


class _CubicPen:
    """Collect a glyph's contours as lists of cubics (lines promoted)."""

    def __init__(self, glyph_set):
        from fontTools.pens.basePen import BasePen

        outer = self

        class Pen(BasePen):
            def __init__(self, gs):
                super().__init__(gs)
                self.cur: List = []
                self.pt = (0.0, 0.0)
                self.start = (0.0, 0.0)

            def _moveTo(self, p):
                self.cur = []
                self.pt = p
                self.start = p

            def _lineTo(self, p):
                a, b = self.pt, p
                self.cur.append((a,
                                 (a[0] + (b[0] - a[0]) / 3,
                                  a[1] + (b[1] - a[1]) / 3),
                                 (a[0] + 2 * (b[0] - a[0]) / 3,
                                  a[1] + 2 * (b[1] - a[1]) / 3),
                                 b))
                self.pt = p

            def _curveToOne(self, c1, c2, p):
                self.cur.append((self.pt, c1, c2, p))
                self.pt = p

            def _closePath(self):
                if self.pt != self.start:
                    self._lineTo(self.start)
                if self.cur:
                    outer.contours.append(self.cur)
                self.cur = []

            def _endPath(self):
                if self.cur:
                    outer.contours.append(self.cur)
                self.cur = []

        self.contours: List[List] = []
        self.pen = Pen(glyph_set)


def face_cap_height(profile: SettlingProfile) -> float:
    """OS/2's declared cap height where there is one, else the measured cap."""
    try:
        os2 = profile.fp.font["OS/2"]
        declared = getattr(os2, "sCapHeight", None)
        if declared:
            return float(declared)
    except Exception:
        pass
    return float(profile.cap or profile.upem * 0.7)


def probe_curvature_face(profile: SettlingProfile, ch: str
                         ) -> Optional[Dict[str, float]]:
    name = profile.fp.gname(ch)
    if name is None:
        return None
    try:
        collector = _CubicPen(profile.fp.glyph_set)
        profile.fp.glyph_set[name].draw(collector.pen)
    except Exception:
        return None
    cap = face_cap_height(profile)
    js: List[Tuple[float, float]] = []
    for contour in collector.contours:
        js += joins(contour, True, cap)
    return curvature_step(js)


# --------------------------------------------------------------------------
# reading one reference face
# --------------------------------------------------------------------------

CURVATURE_GLYPHS = (("s", "s"), ("S", "S"), ("f", "f"), ("o", "o"))


def measure_face(profile: SettlingProfile) -> Dict[str, float]:
    """Every probe over one face, keyed by measure name."""
    out: Dict[str, float] = {}

    g = profile.cg("R")
    if g is not None:
        try:
            out.update(probe_R(g.contours, g.h_runs, g.v_runs))
        except Exception:
            pass

    for ch, subject, side, v0, v1 in (("9", "nine", "right", 0.30, 0.85),
                                      ("6", "six", "left", 0.15, 0.70)):
        g = profile.cg(ch)
        if g is None:
            continue
        try:
            got = probe_outer_edge(g.contours, g.h_runs, side, v0, v1)
        except Exception:
            continue
        for key, value in got.items():
            out[f"{subject}_outer_{key}" if key.startswith("turn")
                else f"{subject}_{key}"] = value

    g = profile.cg("5")
    if g is not None:
        try:
            out.update(probe_five(g.contours, g.v_runs))
        except Exception:
            pass

    g = profile.cg("U")
    if g is not None:
        try:
            out.update(probe_U(g.contours, g.h_runs))
        except Exception:
            pass

    for ch, subject in CURVATURE_GLYPHS:
        got = probe_curvature_face(profile, ch)
        if got is None:
            continue
        out[f"{subject}_outline_curvature_step_ratio"] = got["step_mean"]
        out[f"{subject}_outline_curvature_joins"] = got["joins"]
        out[f"{subject}_outline_curvature_corners"] = got["corners"]
    return out


# --------------------------------------------------------------------------
# reading our own shipped glyphs
# --------------------------------------------------------------------------

def _flatten(contours, steps: int) -> List[List[Tuple[float, float]]]:
    polys = []
    for contour in contours:
        pts: List[Tuple[float, float]] = []
        for (p0, c1, c2, p3) in contour:
            for i in range(steps):
                t = i / steps
                mt = 1 - t
                pts.append((
                    mt ** 3 * p0[0] + 3 * mt * mt * t * c1[0]
                    + 3 * mt * t * t * c2[0] + t ** 3 * p3[0],
                    mt ** 3 * p0[1] + 3 * mt * mt * t * c1[1]
                    + 3 * mt * t * t * c2[1] + t ** 3 * p3[1]))
        if len(pts) >= 3:
            polys.append(pts)
    return polys


def _runs(polys, v: float, axis: int):
    other = 1 - axis
    crossings = []
    for contour in polys:
        n = len(contour)
        for i in range(n):
            a = contour[i]
            b = contour[(i + 1) % n]
            if a[other] == b[other]:
                continue
            if (a[other] <= v < b[other]) or (b[other] <= v < a[other]):
                t = (v - a[other]) / (b[other] - a[other])
                crossings.append((a[axis] + t * (b[axis] - a[axis]),
                                  1 if b[other] > a[other] else -1))
    crossings.sort()
    out = []
    wind = 0
    start = 0.0
    for pos, direction in crossings:
        prev = wind
        wind += direction
        if prev == 0 and wind != 0:
            start = pos
        elif prev != 0 and wind == 0:
            out.append((start, pos))
    return [r for r in out if r[1] - r[0] > 1e-9]


def build_ours(corpus_dir: str = OURS_CORPUS, genome_path: str = OURS_GENOME):
    """Our own build: grotesque, seed 7, renderer pinned in source."""
    from pathlib import Path

    from phene_type.build.driver import build
    from phene_type.schema.loader import load_corpus, load_genome

    corpus = load_corpus(Path(corpus_dir))
    genome = load_genome(Path(genome_path))
    return build(corpus, genome, renderer=OURS_RENDERER, seed=OURS_SEED)


def measure_ours(result) -> Dict[str, float]:
    """Every probe over our own shipped glyphs."""
    out: Dict[str, float] = {}

    polys = _flatten(result.outlines["R"], steps=16)
    out.update(probe_R(polys, lambda y: _runs(polys, y, 0),
                       lambda x: _runs(polys, x, 1)))

    for name, subject, side, v0, v1 in (("nine", "nine", "right", 0.30, 0.85),
                                        ("six", "six", "left", 0.15, 0.70)):
        polys = _flatten(result.outlines[name], steps=32)
        got = probe_outer_edge(polys, lambda y: _runs(polys, y, 0),
                               side, v0, v1)
        for key, value in got.items():
            out[f"{subject}_outer_{key}" if key.startswith("turn")
                else f"{subject}_{key}"] = value

    polys = _flatten(result.outlines["five"], steps=32)
    out.update(probe_five(polys, lambda x: _runs(polys, x, 1)))

    polys = _flatten(result.outlines["U"], steps=32)
    out.update(probe_U(polys, lambda y: _runs(polys, y, 0)))

    for name, subject in CURVATURE_GLYPHS:
        glyph = result.resolved[name]
        cap = glyph.frame.cap_height
        outline: List[Tuple[float, float]] = []
        for contour in result.outlines[name]:
            outline += joins(list(contour), True, cap)
        got = curvature_step(outline)
        if got is not None:
            out[f"{subject}_outline_curvature_step_ratio"] = got["step_mean"]
            out[f"{subject}_outline_curvature_joins"] = got["joins"]
            out[f"{subject}_outline_curvature_corners"] = got["corners"]
        skeleton: List[Tuple[float, float]] = []
        for segment in glyph.segments:
            skeleton += joins(list(segment.centerline), False, cap)
        got = curvature_step(skeleton)
        if got is not None:
            out[f"{subject}_skeleton_curvature_step_ratio"] = got["step_mean"]
            out[f"{subject}_skeleton_curvature_joins"] = got["joins"]
            out[f"{subject}_skeleton_curvature_corners"] = got["corners"]
    return out


# --------------------------------------------------------------------------
# populations
# --------------------------------------------------------------------------

def census_set() -> List[Tuple[str, str, Optional[str]]]:
    """The 68 ``refdata/wide/*.ttf`` faces plus the population's drop-ins."""
    out = [(os.path.basename(p)[:-4], p, None)
           for p in sorted(glob.glob(os.path.join(WIDE, "*.ttf")))]
    for label, fname, family in mw.KNOWN:
        path = os.path.join(REFDATA, fname)
        if os.path.exists(path):
            out.append((label, path, family))
    return out


# --------------------------------------------------------------------------
# the reproduction guard
# --------------------------------------------------------------------------

def _ref_profiles():
    """The REPLICATION SET, by role -- every guard's reference columns.

    ``tools/replication.py`` answers with the subset the selection rule
    chooses, one medoid per style class, addressed by role.
    """
    return PROBE.replication_profiles()


def spur_census() -> Dict[str, object]:
    """The spur census, over the 71-face census set."""
    values: List[Tuple[str, float]] = []
    for label, path, family in census_set():
        try:
            profile = SettlingProfile(path, label, "?", family)
            g = profile.cg("U")
            if g is None:
                continue
            got = probe_U(g.contours, g.h_runs)
        except Exception:
            continue
        if "U_edge_mirror_defect_max" in got:
            values.append((label, got["U_edge_mirror_defect_max"]))
    vals = [v for _, v in values]
    over = sorted([(l, v) for l, v in values if v > 0.05], key=lambda r: -r[1])
    return {"n": len(values), "median": float(np.median(vals)),
            "p90": float(np.percentile(vals, 90)), "max": float(max(vals)),
            "over_0_05": [{"face": l, "defect": round(v, 6)} for l, v in over]}


def _check() -> int:
    """Assert this code reproduces every published number."""
    bad: List[str] = []

    def want(name: str, got, expect, places: int = 4) -> None:
        got_r = (round(got, places) if isinstance(got, float) else got)
        mark = "OK " if got_r == expect else "BAD"
        if got_r != expect:
            bad.append(f"{name}: {got_r!r} != {expect!r}")
        print(f"  [{mark}] {name:46s} {got_r}")

    faces: Dict[str, Dict[str, float]] = {}
    for label, profile in _ref_profiles():
        faces[label] = measure_face(profile)
    print(f"replication set: {len(faces)} role(s) "
          f"({', '.join(faces) or 'none on this machine'}) + our own build")
    print(f"  ours: --renderer {OURS_RENDERER} --seed {OURS_SEED}, "
          f"{os.path.relpath(OURS_GENOME, ROOT)}")
    faces["ours"] = measure_ours(build_ours())

    scalar = (
        ("R_counter_bottom", "R_counter_bottom_over_height", 4),
        ("R_bowl_foot_centre", "R_bowl_foot_centre_over_ink_height", 4),
        ("nine_turn_max", "nine_outer_turn_max_deg", 2),
        ("nine_turn_rms", "nine_outer_turn_rms_deg", 2),
        ("nine_extreme_v", "nine_outer_extreme_v_over_ink_height", 3),
        ("six_turn_max", "six_outer_turn_max_deg", 2),
        ("six_turn_rms", "six_outer_turn_rms_deg", 2),
        ("six_extreme_v", "six_outer_extreme_v_over_ink_height", 3),
        ("five_crest", "five_bowl_crest_over_height", 4),
        ("five_crest_h", "five_bowl_crown_h_over_ink_width", 3),
        ("five_edge_h30", "five_bowl_edge_h30", 4),
        ("five_edge_h70", "five_bowl_edge_h70", 4),
        ("five_edge_h90", "five_bowl_edge_h90", 4),
        ("five_rise", "five_bowl_rise_over_ink_height", 4),
        ("U_mirror_max", "U_edge_mirror_defect_max", 4),
        ("U_mirror_mean", "U_edge_mirror_defect_mean", 4),
        ("U_springing_l", "U_springing_l_over_height", 3),
        ("U_springing_r", "U_springing_r_over_height", 3),
    )
    for published, measure, places in scalar:
        table = EXPECTED[published]
        for face, expect in table.items():
            if face not in faces:
                print(f"  -- {published}/{face}: not on this machine; skipped")
                continue
            want(f"{published}/{face}", faces[face].get(measure),
                 expect, places)

    for subject, table in EXPECTED["curvature"].items():
        for face, expect in table.items():
            row = faces.get(face)
            if row is None:
                print(f"  -- curvature/{subject}/{face}: not on this machine; "
                      "skipped")
                continue
            got = (int(row.get(f"{subject}_outline_curvature_joins", -1)),
                   int(row.get(f"{subject}_outline_curvature_corners", -1)),
                   round(row.get(f"{subject}_outline_curvature_step_ratio",
                                 float("nan")), 3))
            want(f"curvature/{subject}/{face}", got, table[face])
    for subject, expect in EXPECTED["skeleton"].items():
        row = faces["ours"]
        got = (int(row.get(f"{subject}_skeleton_curvature_joins", -1)),
               int(row.get(f"{subject}_skeleton_curvature_corners", -1)),
               round(row.get(f"{subject}_skeleton_curvature_step_ratio",
                             float("nan")), 3))
        want(f"skeleton/{subject}/ours", got, expect)

    print("\ncensus set (the spur census)")
    census = spur_census()
    expect = EXPECTED["spur_census"]
    want("spur_census/n", census["n"], expect["n"])
    want("spur_census/median", census["median"], expect["median"])
    want("spur_census/p90", census["p90"], expect["p90"])
    want("spur_census/max", census["max"], expect["max"])
    want("spur_census/n_over_0_05", len(census["over_0_05"]),
         expect["n_over_0_05"])

    if bad:
        print("\nREPRODUCTION FAILED:")
        for line in bad:
            print("  " + line)
        return 1
    print("\nreproduction: every published number reproduced")
    return 0


# --------------------------------------------------------------------------
# the official run
# --------------------------------------------------------------------------

#: (where, what, measure, authored value, detail) -- our own settling line
#: for every row a ledger row's own provenance cites.
SETTLING_REGISTER = (
    ("nine's dimple", "nine's join -- the "
     "branch point, chosen by the consequence this row measures",
     "nine_outer_turn_max_deg", 6.12,
     "the largest turn in nine's right outer edge over v 0.30-0.85, which is "
     "the dimple this probe answers"),
    ("six's dimple", "six's join -- the same, "
     "one digit over",
     "six_outer_turn_max_deg", 9.16,
     "the largest turn in six's left outer edge over v 0.15-0.70"),
)


def settling_report(rows: Sequence[Dict]) -> List[Dict]:
    """Our own settling line for each row a ledger row's provenance cites."""
    by = {r["measure"]: r for r in rows}
    out = []
    for where, what, measure, ours, detail in SETTLING_REGISTER:
        r = by.get(measure)
        if r is None:
            out.append({"where": where, "what": what, "measure": measure,
                        "verdict": "UNSETTLED",
                        "settles": "**UNSETTLED** -- the probe found the "
                                   "feature on too few faces to classify",
                        "detail": detail})
            continue
        delta = abs(ours - r["mean"])
        inside = "INSIDE" if delta <= r["tol"] else "OUTSIDE"
        out.append({
            "where": where, "what": what, "measure": measure,
            "verdict": r["verdict"],
            "value": (f"mean {r['mean']:.3f}, range {r['range']:.3f}, "
                      f"n {r['n']}, tol {r['tol']:.3f}"),
            "settles": (f"**{r['verdict']}, {r['mean']:.3f}** "
                        f"(range {r['range']:.3f} over {r['n']} faces)"),
            "detail": (f"`{measure}` -- {detail}; OUR OWN value {ours:.3f} "
                       f"sits {delta:.3f} from the population mean -- "
                       f"{inside} the row's own tolerance ({r['tol']:.3f}).  "
                       f"This row is the seed's CONSEQUENCE, not the seed: "
                       f"the branch point itself is inside the ink and stays "
                       f"unmeasured."),
        })
    return out


class ShapeQuality(probe.Probe):
    """The shape-quality readings."""

    module = "measure_shape_quality"
    batch = "wave5"
    out = "shape-quality.json"
    landed = NEW_ROWS
    keep = "landed"
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = "the shape-quality probe"
    population_note = (
        "verdict rows are over the 72-face text-face population "
        "(measure_wide2.py's population filter); `pre_registered` is over "
        "the replication set's roles plus our own build "
        f"(--renderer {OURS_RENDERER} --seed {OURS_SEED}); `spur_census` "
        "is over the 71-face census set (the 68 refdata/wide/*.ttf faces "
        "plus the population's drop-ins)")

    measure_face = staticmethod(measure_face)
    check = staticmethod(_check)

    def official_run(self, **kw):
        sweep = self.sweep(skip_empty=False)
        rows, _pop = self.analyse(sweep.measures)
        landed = self.stamp(rows)
        dropped = self.dropped(landed)
        self.report(landed, dropped)

        ours = measure_ours(build_ours())
        refs = {label: measure_face(p)
                for label, p in self.replication_profiles()}

        return self.header(
            ours=ours, replication_set=refs, spur_census=spur_census(),
            fonts=sweep.measures, rows=landed, dropped_rows=dropped,
            domains=self.domains_for(landed),
            settling=settling_report(landed))


PROBE = ShapeQuality()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
