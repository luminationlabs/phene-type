#!/usr/bin/env python3
"""Official probes for the punctuation marks.

**Measurement only** — this module
authors no glyph and lands no ledger row.  It measures twelve marks
(colon, semicolon, question mark, exclamation mark, hyphen, en
dash, em dash, the four typographic quotes plus the apostrophe, and the
parentheses) against the two marks the corpus already draws (period, comma)
and against the dot the tittle registry already owns (i's).

Why the dot family is measured as *congruences* and not only as positions
-------------------------------------------------------------------------
``ports:``/``as:`` let the
semicolon compose the period's dot and the comma's dot-and-tail rather
than restate them.  A composition is a **claim about the population**: it says
the two marks are one device.  This module measures that claim rather than
assuming it, glyph by glyph, in three independent ways —

* **size**, as a ratio of ink boxes (``*_over_period_width_ratio`` etc.);
* **placement**, as a signed delta in x-heights (``*_top_delta``);
* **shape and placement together**, as an ink defect: ``1 - IoU`` of the two
  marks rasterised in one frame (``*_ink_defect``, ``*_shape_defect``).

The three disagree exactly where a face does something interesting, and the
disagreement is the finding.  A face whose colon dots are the period's *size*
but sit above the baseline reads 1.00 on the ratio and 0.53 on the ink defect,
and it is the ink defect that is telling the truth about the mark.

Two populations, deliberately distinguished
-------------------------------------------
* the **replication set** — one medoid per style class, chosen by the
  population's own selection rule and addressed by ROLE
  (``grotesque-representative``, ``humanist-representative``,
  ``geometric-representative``, ``serif-representative``), never by face name;
  ``tools/replication.py`` resolves it at run time.  ``--check`` is about this
  set only: it is the reproduction guard, cheap enough to stand in the test
  suite, and it is the half that pins the METHOD.
* the **bound population** — the 72-face wide2 text-face population, which is
  the population ``refdata/wide/verdicts.json`` states and ``phene-type
  evidence`` binds.  Every landed row is over *that* population, and the
  censuses are over it too (``CENSUS`` below, asserted by the official run).

Pre-registration
----------------
``METHOD`` is the pre-registration document: every probe's definition, written
**before** the official run.  ``EXPECTED`` and ``CENSUS`` are the published
numbers; ``--check`` asserts this code reproduces the reference readings
exactly and the official run asserts the population censuses.

    python tools/measure_punctuation.py --check     # reproduction guard
    python tools/measure_punctuation.py             # -> punctuation.json

The rows this probe produces reach ``verdicts.json`` through
``tools/regenerate_evidence.py``, which regenerates that artifact whole from
every probe's ``official_run()``.
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

import probe as probe_base                                     # noqa: E402
from measure_settling import SettlingProfile                   # noqa: E402

ROOT, WIDE, REFDATA = probe_base.ROOT, probe_base.WIDE, probe_base.REFDATA
bound_population = probe_base.bound_population

#: the marks measured here, and the two the corpus already draws.
CH: Dict[str, str] = {
    "period": ".", "comma": ",", "colon": ":", "semicolon": ";",
    "question": "?", "exclam": "!", "hyphen": "-", "endash": "–",
    "emdash": "—", "quoteleft": "‘", "quoteright": "’",
    "quotedblleft": "“", "quotedblright": "”",
    "apostrophe": "'", "quotedbl": '"', "parenleft": "(", "parenright": ")",
}

#: scanline resolutions.  BAND_SAMPLES finds the gaps between a mark's parts;
#: the edges it brackets are then bisected BISECT times, so the reported band
#: edge is exact to 2**-BISECT of the glyph's ink height.
BAND_SAMPLES = 1500
BISECT = 24
#: the ink-defect raster: RASTER x RASTER over the union of the two ink boxes
#: plus a 6% margin.
RASTER = 192
#: congruence census thresholds, pre-registered.  A size ratio inside
#: 1 +/- SIZE_EPS and a placement delta inside PLACE_EPS x-heights is "the
#: same mark"; a defect at or under DEFECT_EPS is "the same ink".
SIZE_EPS = 0.02
PLACE_EPS = 0.005
DEFECT_EPS = 0.05
#: the axis-bend threshold that separates a straight-axis quote (a wedge or a
#: rectangle) from a comma-derived one.  The population's own distribution has
#: its widest gap here: twelve faces at or under 0.014 and the next at 0.043.
BEND_STRAIGHT = 0.02
#: fill ratio = ink area / ink-box area.  A circle reads pi/4 = 0.785, a
#: rectangle 1.0, a lozenge 0.5.  The bands below are the population's own.
FILL_ROUND = (0.74, 0.87)
FILL_SQUARE = 0.90

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry comes from SettlingProfile.cg() (always "
        "overlap-simplified, measure_settling.py's module docstring explains "
        "why).  Every quantity is either a within-font ratio (a length over "
        "the face's own x-height, cap height, lowercase stem width or em) or "
        "a ratio of two of this module's own lengths.  Vertical positions are "
        "font-unit heights above the BASELINE, not fractions of the glyph's "
        "own ink box: a punctuation mark's own ink box carries no baseline, "
        "and the baseline is the datum every one of these marks is placed "
        "against.  Advances and sidebearings come from hmtx and the exact "
        "contour bounding box (BoundsPen), never from lsb."),
    "bands": (
        "A mark's PARTS are its maximal contiguous vertical ink bands: the "
        "glyph's ink height is sampled at 1500 scanlines, the gaps between "
        "inked scanlines are found, and each gap edge is bisected 24 times "
        "against the ink.  The colon, the semicolon, the question mark and "
        "the exclamation mark all read exactly two bands on every face of the "
        "bound population, and so does i.  `columns` is the same construction "
        "along x, and is how the two marks of a double quote are separated."),
    "size ratios": (
        "`<a>_over_<b>_width_ratio` / `_height_ratio` are the two ink boxes' "
        "widths and heights divided, inside one face.  1.000 means the two "
        "marks are drawn the same size; the ratio says nothing about where "
        "they sit."),
    "placement deltas": (
        "`<a>_over_<b>_top_delta` and `_depth_delta` are the two marks' ink "
        "tops (or ink bottoms) subtracted, over the face's x-height.  0.000 "
        "means the two marks are placed at the same height.  Signed: positive "
        "is higher."),
    "ink defects": (
        "1 - IoU of two marks rasterised into ONE frame at 192x192 over the "
        "union of their ink boxes plus a 6% margin, the ink read from the "
        "same scanline runs every other probe uses.  Two alignments, and the "
        "row name says which: `_ink_defect` is POSITION-PRESERVING (x "
        "relative to each mark's own ink-box centre, y absolute from the "
        "baseline) and so answers 'is this the same mark, drawn in the same "
        "place'; `_shape_defect` is CENTRE-ALIGNED (both ink boxes' centres "
        "coincide) and so answers 'is this the same mark' about a part the "
        "design deliberately moves -- an upper dot, a raised comma.  "
        "`_turn_defect` and `_mirror_defect` apply a 180-degree turn or an x "
        "flip to the second mark before the centre-aligned comparison."),
    "fill ratio": (
        "ink area (the scanline integral over 400 rows) divided by the ink "
        "box's area.  It is the dot family's FORM census: a circle reads "
        "pi/4 = 0.785, a rectangle 1.0, a lozenge 0.5.  Independent of size, "
        "of position and of the raster's alignment."),
    "exclam bar taper": (
        "the bar is the exclamation mark's upper band.  Its top width is the "
        "mean ink width over eleven scanlines from 3% to 13% BELOW the bar's "
        "top, its foot width the mean over eleven scanlines from 3% to 13% "
        "ABOVE the bar's bottom (clear of both terminals' own cuts), and "
        "`exclam_bar_taper_ratio` is foot/top.  Below 1 the bar narrows "
        "downward."),
    "question arch": (
        "the hook is the question mark's upper band.  A scanline that cuts "
        "the bowl's aperture reads TWO ink runs (the arch's two limbs); one "
        "that does not reads one.  `question_arch_rows_frac` is the fraction "
        "of 600 scanlines through the hook that read two or more, and the "
        "arch's left terminal is the lowest such scanline.  Five faces of the "
        "bound population read ZERO -- their hook's left terminal is level "
        "with the crest, so no horizontal line separates it -- which is why "
        "`question_hook_leftmost_v_over_cap_height`, the height at which the hook "
        "reaches its leftmost ink, is landed beside it: that quantity reads "
        "on every face and says the same thing (high = a tight curl, low = an "
        "arch that descends to the lower left)."),
    "question tail": (
        "`question_tail_lean_over_ink_width` is the ink-run centre at 30% of the "
        "hook's own height minus the centre at 6%, over the hook's ink width: "
        "0 is a plumb stem below the bowl, positive a stroke that still "
        "leans right as it descends."),
    "quote form": (
        "for a single quote mark: `taper_ratio` is the mean ink width over "
        "the top 15% of the mark divided by the mean over the bottom 15% "
        "(1.0 = a parallel-sided mark, large = a mark that tapers to a tail), "
        "and `axis_bend_over_width` is the maximum residual of a "
        "least-squares straight line fitted to the ink centroid at 200 "
        "heights over the mark's middle 80%, over the mark's ink width (0 = a "
        "straight axis, i.e. a wedge or a rectangle; large = a hooked, "
        "comma-derived axis)."),
    "paren thickness": (
        "PERPENDICULAR, not the horizontal cut: the scanline run's width at a "
        "height, divided by sqrt(1 + slope^2) where the slope is the outer "
        "edge's own dx/dy there (a central difference over 1% of the span).  "
        "`parenleft_thickness_over_lc_stem` is that at mid-span and "
        "`parenleft_terminal_over_waist_thickness_ratio` the mean of 12% and "
        "88% over it."),
    "spacing": (
        "`_advance_over_em` is hmtx's advance over the em.  "
        "`_sidebearing_mean_over_lc_stem` is the mean of the left sidebearing "
        "(ink-left) and the right (advance minus ink-right), over the "
        "lowercase stem width, which is the unit the letters' own spacing "
        "system is calibrated in.  The pair ratios "
        "(`colon_over_period_advance_ratio` and friends) are the spacing-"
        "class question asked directly: do two marks share one advance?"),
}

#: the replication set's readings, four significant places.  The columns are
#: the REPLICATION SET's ROLES, and which face each role resolves to is the
#: selection rule's answer, recomputed from the population at run time
#: (``tools/replication.py``).  Every value below is this module's own
#: ``measure_face`` over that set; the readings published against named faces
#: are archived in ``refdata/replication-history/measure_punctuation.json``.
#: These are FIXED: they are what the roles' faces measure and they can only
#: change if this code, or the rule's answer, changes.
EXPECTED: Dict[str, Dict[str, float]] = {
    "period_dot_width_over_lc_stem": {
        "grotesque-representative": 1.5,
        "humanist-representative": 1.4006,
        "geometric-representative": 1.2933,
        "serif-representative": 1.5889},
    "period_dot_fill_ratio": {
        "grotesque-representative": 0.7883,
        "humanist-representative": 0.7886,
        "geometric-representative": 1.0,
        "serif-representative": 0.789},
    "period_dot_top_over_x_height": {
        "grotesque-representative": 0.2299,
        "humanist-representative": 0.233,
        "geometric-representative": 0.204,
        "serif-representative": 0.2663},
    "colon_lower_over_period_height_ratio": {
        "grotesque-representative": 1.0,
        "humanist-representative": 1.0,
        "geometric-representative": 1.0,
        "serif-representative": 1.0},
    "colon_dot_gap_over_x_height": {
        "grotesque-representative": 0.4821,
        "humanist-representative": 0.4926,
        "geometric-representative": 0.592,
        "serif-representative": 0.4329},
    "colon_upper_dot_top_over_x_height": {
        "grotesque-representative": 0.9535,
        "humanist-representative": 0.9733,
        "geometric-representative": 1.0,
        "serif-representative": 0.9898},
    "semicolon_lower_over_comma_height_ratio": {
        "grotesque-representative": 1.0,
        "humanist-representative": 1.0,
        "geometric-representative": 1.0,
        "serif-representative": 1.0},
    "semicolon_over_colon_upper_dot_top_delta": {
        "grotesque-representative": 0.0,
        "humanist-representative": 0.0,
        "geometric-representative": 0.0,
        "serif-representative": 0.0},
    "exclam_bar_taper_ratio": {
        "grotesque-representative": 0.896,
        "humanist-representative": 0.8012,
        "geometric-representative": 0.6452,
        "serif-representative": 0.485},
    "exclam_height_over_cap_height": {
        "grotesque-representative": 1.0,
        "humanist-representative": 1.0,
        "geometric-representative": 1.0,
        "serif-representative": 1.0239},
    "question_height_over_cap_height": {
        "grotesque-representative": 1.0134,
        "humanist-representative": 1.0112,
        "geometric-representative": 1.0121,
        "serif-representative": 1.0239},
    "question_hook_leftmost_v_over_cap_height": {
        "grotesque-representative": 0.7494,
        "humanist-representative": 0.9102,
        "geometric-representative": 0.705,
        "serif-representative": 0.9409},
    "hyphen_centre_over_x_height": {
        "grotesque-representative": 0.5689,
        "humanist-representative": 0.5918,
        "geometric-representative": 0.591,
        "serif-representative": 0.5234},
    "endash_advance_over_n_advance_ratio": {
        "grotesque-representative": 0.8463,
        "humanist-representative": 1.0394,
        "geometric-representative": 1.0777,
        "serif-representative": 0.7994},
    "emdash_advance_over_m_advance_ratio": {
        "grotesque-representative": 1.1416,
        "humanist-representative": 0.9647,
        "geometric-representative": 1.2788,
        "serif-representative": 0.8524},
    "emdash_advance_over_em": {
        "grotesque-representative": 1.0,
        "humanist-representative": 0.7935,
        "geometric-representative": 1.11,
        "serif-representative": 0.814},
    "endash_over_hyphen_thickness_ratio": {
        "grotesque-representative": 1.0,
        "humanist-representative": 0.8609,
        "geometric-representative": 0.9178,
        "serif-representative": 1.0},
    "quoteright_taper_ratio": {
        "grotesque-representative": 1.4039,
        "humanist-representative": 1.2566,
        "geometric-representative": 1.363,
        "serif-representative": 2.0263},
    "quoteright_axis_bend_over_ink_width": {
        "grotesque-representative": 0.0,
        "humanist-representative": 0.209,
        "geometric-representative": 0.0,
        "serif-representative": 0.2947},
    "apostrophe_axis_bend_over_ink_width": {
        "grotesque-representative": 0.0,
        "humanist-representative": 0.0002,
        "geometric-representative": 0.0,
        "serif-representative": 0.0006},
    "parenleft_top_over_ascender_ratio": {
        "grotesque-representative": 1.0611,
        "humanist-representative": 1.053,
        "geometric-representative": 1.0,
        "serif-representative": 1.0204},
    "parenleft_thickness_over_lc_stem": {
        "grotesque-representative": 1.0167,
        "humanist-representative": 0.8683,
        "geometric-representative": 1.0133,
        "serif-representative": 1.0},
    "i_tittle_over_period_width_ratio": {
        "grotesque-representative": 0.9296,
        "humanist-representative": 1.016,
        "geometric-representative": 0.8351,
        "serif-representative": 0.944},
    "comma_head_over_period_ink_defect": {
        "grotesque-representative": 0.336,
        "humanist-representative": 0.093,
        "geometric-representative": 0.1802,
        "serif-representative": 0.1169},
}

#: the pre-registered censuses over the BOUND population.  The official run
#: asserts every one of them.  A fact about which faces do something is
#: pre-registered as a COUNT -- no tool names a population face -- and the
#: lists themselves stay in the run's own output, where per-face readings
#: belong (BOUNDARIES §3).
CENSUS: Dict[str, object] = {
    "faces": 72,
    # the dot family's form
    "period_dot_round": 54,
    "period_dot_square": 17,
    "period_dot_other_n": 1,
    # the congruences the ports:/as: composition rests on
    "colon_lower_is_period": 64,
    "colon_dots_same_size": 71,
    "semicolon_lower_is_comma": 66,
    "semicolon_upper_at_colon_upper": 68,
    "question_dot_size_is_period": 50,
    "exclam_dot_size_is_period": 51,
    "i_tittle_size_is_period": 13,
    "comma_head_is_period": 10,
    # the alternate-existence facts
    "quoteright_straight_axis": 12,
    "apostrophe_straight_axis": 64,
    "apostrophe_is_quoteright_glyph": 0,
    "quotedblright_single_mark_n": 2,
    "question_arch_uncut_n": 5,
    "exclam_bar_narrows_downward": 68,
    "parenleft_above_cap": 64,
    "quoteleft_is_turned_quoteright": 69,
    "parenright_is_mirrored_parenleft": 66,
    "dashes_share_one_height": 52,
}


# --------------------------------------------------------------------------
# geometry
# --------------------------------------------------------------------------

def _edge(g, y_dry: float, y_wet: float) -> float:
    for _ in range(BISECT):
        mid = (y_dry + y_wet) / 2.0
        if g.h_runs(mid):
            y_wet = mid
        else:
            y_dry = mid
    return (y_dry + y_wet) / 2.0


def bands(g, n: int = BAND_SAMPLES) -> List[Tuple[float, float]]:
    """Maximal contiguous vertical ink bands, low to high, in font units."""
    x0, y0, x1, y1 = g.bounds
    ys = [y0 + (y1 - y0) * (i + 0.5) / n for i in range(n)]
    ink = [bool(g.h_runs(y)) for y in ys]
    segs: List[Tuple[int, int]] = []
    start: Optional[int] = None
    for i, v in enumerate(ink):
        if v and start is None:
            start = i
        elif not v and start is not None:
            segs.append((start, i - 1))
            start = None
    if start is not None:
        segs.append((start, len(ink) - 1))
    out = []
    for a, b in segs:
        lo = y0 if a == 0 else _edge(g, ys[a - 1], ys[a])
        hi = y1 if b == len(ys) - 1 else _edge(g, ys[b + 1], ys[b])
        out.append((lo, hi))
    if out:
        out[0] = (y0, out[0][1])
        out[-1] = (out[-1][0], y1)
    return out


def _xedge(g, x_dry: float, x_wet: float) -> float:
    for _ in range(BISECT):
        mid = (x_dry + x_wet) / 2.0
        if g.v_runs(mid):
            x_wet = mid
        else:
            x_dry = mid
    return (x_dry + x_wet) / 2.0


def columns(g, n: int = BAND_SAMPLES) -> List[Tuple[float, float]]:
    """Maximal contiguous horizontal ink columns, left to right."""
    x0, y0, x1, y1 = g.bounds
    xs = [x0 + (x1 - x0) * (i + 0.5) / n for i in range(n)]
    ink = [bool(g.v_runs(x)) for x in xs]
    segs: List[Tuple[int, int]] = []
    start: Optional[int] = None
    for i, v in enumerate(ink):
        if v and start is None:
            start = i
        elif not v and start is not None:
            segs.append((start, i - 1))
            start = None
    if start is not None:
        segs.append((start, len(ink) - 1))
    out = []
    for a, b in segs:
        lo = x0 if a == 0 else _xedge(g, xs[a - 1], xs[a])
        hi = x1 if b == len(xs) - 1 else _xedge(g, xs[b + 1], xs[b])
        out.append((lo, hi))
    if out:
        out[0] = (x0, out[0][1])
        out[-1] = (out[-1][0], x1)
    return out


def band_x(g, lo: float, hi: float, n: int = 400
           ) -> Optional[Tuple[float, float]]:
    los, his = [], []
    for i in range(n):
        y = lo + (hi - lo) * (i + 0.5) / n
        runs = g.h_runs(y)
        if not runs:
            continue
        los.append(runs[0][0])
        his.append(runs[-1][1])
    if not los:
        return None
    return min(los), max(his)


def band_box(g, lo: float, hi: float
             ) -> Optional[Tuple[float, float, float, float]]:
    xr = band_x(g, lo, hi)
    return None if xr is None else (xr[0], lo, xr[1], hi)


def ink_width_at(g, y: float) -> float:
    return sum(b - a for a, b in g.h_runs(y))


def ink_area(g, y0: float, y1: float, n: int = 400) -> float:
    dy = (y1 - y0) / n
    return sum(sum(b - a for a, b in g.h_runs(y0 + dy * (i + 0.5))) * dy
               for i in range(n))


def fill_ratio(g, box: Tuple[float, float, float, float]) -> float:
    x0, y0, x1, y1 = box
    return ink_area(g, y0, y1) / ((x1 - x0) * (y1 - y0))


def centroid_at(g, y: float) -> Optional[float]:
    runs = g.h_runs(y)
    tot = sum(b - a for a, b in runs)
    if tot <= 0:
        return None
    return sum((a + b) / 2.0 * (b - a) for a, b in runs) / tot


# --------------------------------------------------------------------------
# the ink defect
# --------------------------------------------------------------------------

def mask(g, box, lo: float, hi: float, res: int = RASTER) -> np.ndarray:
    """Binary mask of the ink of band [lo,hi] inside ``box``."""
    x0, y0, x1, y1 = box
    m = np.zeros((res, res), bool)
    for j in range(res):
        y = y0 + (y1 - y0) * (j + 0.5) / res
        if not (lo <= y <= hi):
            continue
        for a, b in g.h_runs(y):
            ia = int(math.ceil((a - x0) / (x1 - x0) * res - 0.5))
            ib = int(math.floor((b - x0) / (x1 - x0) * res - 0.5))
            if ib >= 0 and ia < res:
                m[j, max(0, ia):min(res, ib + 1)] = True
    return m


def defect(gA, bandA, gB, bandB, align: str = "position",
           transform: Optional[str] = None, res: int = RASTER) -> float:
    """1 - IoU of two ink bands under a stated alignment (METHOD)."""
    boxA, cxA = bandA
    boxB, cxB = bandB
    if align == "position":
        ax0, ay0, ax1, ay1 = boxA[0] - cxA, boxA[1], boxA[2] - cxA, boxA[3]
        bx0, by0, bx1, by1 = boxB[0] - cxB, boxB[1], boxB[2] - cxB, boxB[3]
        offA, offB = (cxA, 0.0), (cxB, 0.0)
    else:
        acx, acy = (boxA[0] + boxA[2]) / 2.0, (boxA[1] + boxA[3]) / 2.0
        bcx, bcy = (boxB[0] + boxB[2]) / 2.0, (boxB[1] + boxB[3]) / 2.0
        ax0, ay0 = boxA[0] - acx, boxA[1] - acy
        ax1, ay1 = boxA[2] - acx, boxA[3] - acy
        bx0, by0 = boxB[0] - bcx, boxB[1] - bcy
        bx1, by1 = boxB[2] - bcx, boxB[3] - bcy
        offA, offB = (acx, acy), (bcx, bcy)
    if transform == "turn":
        bx0, bx1 = -bx1, -bx0
        by0, by1 = -by1, -by0
    elif transform == "mirror":
        bx0, bx1 = -bx1, -bx0
    x0, x1 = min(ax0, bx0), max(ax1, bx1)
    y0, y1 = min(ay0, by0), max(ay1, by1)
    px, py = (x1 - x0) * 0.06 + 1e-6, (y1 - y0) * 0.06 + 1e-6
    box = (x0 - px, y0 - py, x1 + px, y1 + py)
    mA = mask(gA, (box[0] + offA[0], box[1] + offA[1],
                   box[2] + offA[0], box[3] + offA[1]),
              boxA[1], boxA[3], res)
    if transform == "turn":
        mB = mask(gB, (-box[2] + offB[0], -box[3] + offB[1],
                       -box[0] + offB[0], -box[1] + offB[1]),
                  boxB[1], boxB[3], res)[::-1, ::-1]
    elif transform == "mirror":
        mB = mask(gB, (-box[2] + offB[0], box[1] + offB[1],
                       -box[0] + offB[0], box[3] + offB[1]),
                  boxB[1], boxB[3], res)[:, ::-1]
    else:
        mB = mask(gB, (box[0] + offB[0], box[1] + offB[1],
                       box[2] + offB[0], box[3] + offB[1]),
                  boxB[1], boxB[3], res)
    union = np.logical_or(mA, mB).sum()
    if not union:
        return float("nan")
    return round(1.0 - float(np.logical_and(mA, mB).sum()) / union, 6)


# --------------------------------------------------------------------------
# the per-face probe
# --------------------------------------------------------------------------

def advance(profile, ch: str) -> float:
    return float(profile.fp.hmtx[profile.fp.gname(ch)][0])


def measure_face(profile) -> Dict[str, object]:      # noqa: C901
    """Every probe over one face."""
    out: Dict[str, object] = {}
    xh, cap, lcs, upem = profile.xh, profile.cap, profile.lc_stem, profile.upem
    if not (xh and cap and lcs):
        return out
    G = {}
    for key, ch in CH.items():
        g = profile.cg(ch)
        if g is None or g.bounds is None:
            return {}
        G[key] = g
    adv = {k: advance(profile, c) for k, c in CH.items()}
    for k in ("n", "m"):
        adv[k] = advance(profile, k)

    def bx(key):
        return G[key].bounds

    def centre(box):
        return (box[0] + box[2]) / 2.0

    # ---- period: the family's unit ------------------------------------
    px0, py0, px1, py1 = bx("period")
    pw, ph = px1 - px0, py1 - py0
    out["period_dot_width_over_lc_stem"] = pw / lcs
    out["period_dot_height_over_lc_stem"] = ph / lcs
    out["period_dot_ink_height_over_x_height"] = ph / xh
    out["period_dot_top_over_x_height"] = py1 / xh
    out["period_dot_foot_over_x_height"] = py0 / xh
    out["period_dot_aspect_ratio"] = ph / pw
    out["period_dot_fill_ratio"] = fill_ratio(G["period"], bx("period"))
    period_band = (bx("period"), centre(bx("period")))

    # ---- comma --------------------------------------------------------
    cx0, cy0, cx1, cy1 = bx("comma")
    out["comma_ink_depth_over_x_height"] = cy0 / xh
    out["comma_ink_top_over_x_height"] = cy1 / xh
    out["comma_width_over_lc_stem"] = (cx1 - cx0) / lcs
    comma_band = (bx("comma"), centre(bx("comma")))
    head = band_x(G["comma"], 0.0, cy1)
    if head is not None:
        out["comma_head_over_period_ink_defect"] = defect(
            G["comma"], ((head[0], 0.0, head[1], cy1),
                         (head[0] + head[1]) / 2.0),
            G["period"], period_band, "position")

    # ---- i's tittle: the registry's own dot ----------------------------
    gi = profile.cg("i")
    if gi is not None and gi.bounds is not None:
        ib = bands(gi)
        out["i_bands"] = len(ib)
        if len(ib) == 2:
            tit = band_box(gi, *ib[1])
            out["i_tittle_ink_height_over_x_height"] = (tit[3] - tit[1]) / xh
            out["i_tittle_gap_over_x_height"] = (tit[1] - xh) / xh
            out["i_tittle_top_over_x_height"] = tit[3] / xh
            out["i_tittle_over_period_width_ratio"] = (tit[2] - tit[0]) / pw
            out["i_tittle_over_period_height_ratio"] = (tit[3] - tit[1]) / ph
            out["i_tittle_fill_ratio"] = fill_ratio(gi, tit)
            out["i_tittle_over_period_shape_defect"] = defect(
                gi, (tit, centre(tit)), G["period"], period_band, "centre")

    # ---- colon ---------------------------------------------------------
    cb = bands(G["colon"])
    out["colon_bands"] = len(cb)
    if len(cb) == 2:
        low, up = band_box(G["colon"], *cb[0]), band_box(G["colon"], *cb[1])
        cc = centre(bx("colon"))
        out["colon_lower_dot_top_over_x_height"] = low[3] / xh
        out["colon_lower_dot_foot_over_x_height"] = low[1] / xh
        out["colon_upper_dot_foot_over_x_height"] = up[1] / xh
        out["colon_upper_dot_top_over_x_height"] = up[3] / xh
        out["colon_dot_gap_over_x_height"] = (up[1] - low[3]) / xh
        out["colon_lower_over_period_width_ratio"] = (low[2] - low[0]) / pw
        out["colon_lower_over_period_height_ratio"] = (low[3] - low[1]) / ph
        out["colon_lower_over_period_top_delta"] = (low[3] - py1) / xh
        out["colon_upper_over_lower_dot_height_ratio"] = \
            (up[3] - up[1]) / (low[3] - low[1])
        out["colon_upper_over_lower_dot_width_ratio"] = \
            (up[2] - up[0]) / (low[2] - low[0])
        out["colon_lower_over_period_ink_defect"] = defect(
            G["colon"], (low, cc), G["period"], period_band, "position")
        out["colon_upper_over_period_shape_defect"] = defect(
            G["colon"], (up, cc), G["period"], period_band, "centre")

    # ---- semicolon ------------------------------------------------------
    sb = bands(G["semicolon"])
    out["semicolon_bands"] = len(sb)
    if len(sb) == 2:
        low = band_box(G["semicolon"], *sb[0])
        up = band_box(G["semicolon"], *sb[1])
        sc = centre(bx("semicolon"))
        out["semicolon_upper_dot_top_over_x_height"] = up[3] / xh
        out["semicolon_upper_dot_foot_over_x_height"] = up[1] / xh
        out["semicolon_gap_over_x_height"] = (up[1] - low[3]) / xh
        out["semicolon_upper_over_period_height_ratio"] = (up[3] - up[1]) / ph
        out["semicolon_upper_over_period_width_ratio"] = (up[2] - up[0]) / pw
        out["semicolon_upper_over_period_shape_defect"] = defect(
            G["semicolon"], (up, sc), G["period"], period_band, "centre")
        out["semicolon_ink_depth_over_x_height"] = low[1] / xh
        out["semicolon_lower_top_over_x_height"] = low[3] / xh
        out["semicolon_lower_over_comma_height_ratio"] = \
            (low[3] - low[1]) / (cy1 - cy0)
        out["semicolon_lower_over_comma_width_ratio"] = \
            (low[2] - low[0]) / (cx1 - cx0)
        out["semicolon_lower_over_comma_depth_delta"] = (low[1] - cy0) / xh
        out["semicolon_lower_over_comma_ink_defect"] = defect(
            G["semicolon"], (low, sc), G["comma"], comma_band, "position")
        if "colon_upper_dot_top_over_x_height" in out:
            out["semicolon_over_colon_upper_dot_top_delta"] = \
                up[3] / xh - out["colon_upper_dot_top_over_x_height"]

    # ---- question -------------------------------------------------------
    qb = bands(G["question"])
    out["question_bands"] = len(qb)
    qx0, qy0, qx1, qy1 = bx("question")
    out["question_height_over_cap_height"] = qy1 / cap
    if len(qb) == 2:
        dot = band_box(G["question"], *qb[0])
        hook = band_box(G["question"], *qb[1])
        qc = centre(bx("question"))
        hw = hook[2] - hook[0]
        out["question_dot_top_over_x_height"] = dot[3] / xh
        out["question_dot_foot_over_x_height"] = dot[1] / xh
        out["question_dot_gap_over_x_height"] = (hook[1] - dot[3]) / xh
        out["question_over_period_dot_height_ratio"] = (dot[3] - dot[1]) / ph
        out["question_over_period_dot_width_ratio"] = (dot[2] - dot[0]) / pw
        out["question_dot_over_period_shape_defect"] = defect(
            G["question"], (dot, qc), G["period"], period_band, "centre")
        lo, hi = qb[1]
        n = 600
        multi = [lo + (hi - lo) * (i + 0.5) / n for i in range(n)
                 if len(G["question"].h_runs(lo + (hi - lo) * (i + 0.5) / n)) >= 2]
        out["question_arch_rows_frac"] = len(multi) / n
        if multi:
            y_end = min(multi)
            runs = G["question"].h_runs(y_end)
            out["question_arch_left_terminal_v_over_cap_height"] = y_end / cap
            out["question_arch_left_terminal_h_over_ink_width"] = \
                ((runs[0][0] + runs[0][1]) / 2.0 - hook[0]) / hw
            out["question_arch_split_v_over_cap_height"] = max(multi) / cap
        bestx, besty = None, None
        for i in range(n):
            y = lo + (hi - lo) * (i + 0.5) / n
            rr = G["question"].h_runs(y)
            if rr and (bestx is None or rr[0][0] < bestx):
                bestx, besty = rr[0][0], y
        if besty is not None:
            out["question_hook_leftmost_v_over_cap_height"] = besty / cap

        def tail_centre(f):
            rr = G["question"].h_runs(lo + (hi - lo) * f)
            return None if not rr else (rr[0][0] + rr[-1][1]) / 2.0

        c_lo, c_hi = tail_centre(0.06), tail_centre(0.30)
        if c_lo is not None and c_hi is not None:
            out["question_tail_lean_over_ink_width"] = (c_hi - c_lo) / hw
        runs = G["question"].h_runs(lo + (hi - lo) * 0.02)
        if runs:
            out["question_stem_foot_h_over_ink_width"] = \
                ((runs[0][0] + runs[-1][1]) / 2.0 - hook[0]) / hw
            out["question_stem_foot_width_over_lc_stem"] = \
                sum(b - a for a, b in runs) / lcs
        out["question_hook_foot_over_cap_height"] = hook[1] / cap
        out["question_hook_width_over_cap_height"] = hw / cap

    # ---- exclam ---------------------------------------------------------
    eb = bands(G["exclam"])
    out["exclam_bands"] = len(eb)
    out["exclam_height_over_cap_height"] = bx("exclam")[3] / cap
    if len(eb) == 2:
        dot = band_box(G["exclam"], *eb[0])
        bar = band_box(G["exclam"], *eb[1])
        ec = centre(bx("exclam"))
        out["exclam_dot_top_over_x_height"] = dot[3] / xh
        out["exclam_dot_gap_over_x_height"] = (bar[1] - dot[3]) / xh
        out["exclam_over_period_dot_height_ratio"] = (dot[3] - dot[1]) / ph
        out["exclam_over_period_dot_width_ratio"] = (dot[2] - dot[0]) / pw
        out["exclam_dot_over_period_shape_defect"] = defect(
            G["exclam"], (dot, ec), G["period"], period_band, "centre")
        blo, bhi = eb[1]
        span = bhi - blo
        wtop = float(np.mean([ink_width_at(G["exclam"], bhi - span * f)
                              for f in np.linspace(0.03, 0.13, 11)]))
        wbot = float(np.mean([ink_width_at(G["exclam"], blo + span * f)
                              for f in np.linspace(0.03, 0.13, 11)]))
        out["exclam_bar_top_width_over_lc_stem"] = wtop / lcs
        out["exclam_bar_foot_width_over_lc_stem"] = wbot / lcs
        out["exclam_bar_taper_ratio"] = wbot / wtop
        out["exclam_bar_foot_over_x_height"] = blo / xh
        out["exclam_bar_span_over_cap_height"] = span / cap

    # ---- dashes ---------------------------------------------------------
    hb = profile.cg("H")
    bar_t = None
    if hb is not None and hb.bounds is not None:
        hx0, _, hx1, _ = hb.bounds
        runs = hb.v_runs((hx0 + hx1) / 2.0)
        if len(runs) == 1:
            bar_t = runs[0][1] - runs[0][0]
    dash = {}
    for key in ("hyphen", "endash", "emdash"):
        dx0, dy0, dx1, dy1 = bx(key)
        dash[key] = (dx1 - dx0, (dy0 + dy1) / 2.0, dy1 - dy0)
        out[f"{key}_ink_width_over_em"] = (dx1 - dx0) / upem
        out[f"{key}_centre_over_x_height"] = (dy0 + dy1) / 2.0 / xh
        out[f"{key}_thickness_over_lc_stem"] = (dy1 - dy0) / lcs
        out[f"{key}_advance_over_em"] = adv[key] / upem
    out["hyphen_centre_over_cap_height"] = dash["hyphen"][1] / cap
    out["endash_over_hyphen_centre_delta"] = \
        (dash["endash"][1] - dash["hyphen"][1]) / xh
    out["emdash_over_hyphen_centre_delta"] = \
        (dash["emdash"][1] - dash["hyphen"][1]) / xh
    out["endash_over_hyphen_ink_width_ratio"] = \
        dash["endash"][0] / dash["hyphen"][0]
    out["emdash_over_endash_ink_width_ratio"] = \
        dash["emdash"][0] / dash["endash"][0]
    out["endash_over_hyphen_thickness_ratio"] = \
        dash["endash"][2] / dash["hyphen"][2]
    out["emdash_over_hyphen_thickness_ratio"] = \
        dash["emdash"][2] / dash["hyphen"][2]
    if bar_t:
        out["hyphen_over_H_bar_thickness_ratio"] = dash["hyphen"][2] / bar_t
    out["endash_advance_over_n_advance_ratio"] = adv["endash"] / adv["n"]
    out["emdash_advance_over_m_advance_ratio"] = adv["emdash"] / adv["m"]
    out["endash_ink_over_n_advance_ratio"] = dash["endash"][0] / adv["n"]
    out["emdash_ink_over_m_advance_ratio"] = dash["emdash"][0] / adv["m"]
    out["hyphen_advance_over_n_advance_ratio"] = adv["hyphen"] / adv["n"]

    # ---- quotes ---------------------------------------------------------
    def mark_shape(g, box):
        x0_, y0_, x1_, y1_ = box
        h, w = y1_ - y0_, x1_ - x0_
        n = 200
        vs = [(i + 0.5) / n for i in range(n)]
        ws = [ink_width_at(g, y0_ + h * v) for v in vs]
        cs = [centroid_at(g, y0_ + h * v) for v in vs]
        top = float(np.mean([x for x, v in zip(ws, vs) if v > 0.85]))
        bot = float(np.mean([x for x, v in zip(ws, vs) if v < 0.15]))
        sel = [(v, c) for v, c in zip(vs, cs)
               if c is not None and 0.10 <= v <= 0.90]
        bend = float("nan")
        if len(sel) > 5:
            vv = np.array([s[0] for s in sel])
            cc = np.array([s[1] for s in sel])
            sl, ic = np.linalg.lstsq(
                np.vstack([vv, np.ones_like(vv)]).T, cc, rcond=None)[0]
            bend = float(np.max(np.abs(cc - (sl * vv + ic)))) / w
        return {"taper": top / bot if bot > 0 else float("inf"),
                "bend": bend, "h": h, "w": w}

    for key in ("quoteright", "quoteleft", "apostrophe"):
        b = bx(key)
        sh = mark_shape(G[key], b)
        out[f"{key}_marks"] = len(columns(G[key]))
        out[f"{key}_height_over_cap_height"] = sh["h"] / cap
        out[f"{key}_top_over_cap_height"] = b[3] / cap
        out[f"{key}_foot_over_cap_height"] = b[1] / cap
        out[f"{key}_width_over_lc_stem"] = sh["w"] / lcs
        out[f"{key}_taper_ratio"] = sh["taper"]
        out[f"{key}_axis_bend_over_ink_width"] = sh["bend"]
        out[f"{key}_advance_over_em"] = adv[key] / upem
    qr, ql, ap = bx("quoteright"), bx("quoteleft"), bx("apostrophe")
    out["quoteright_over_comma_height_ratio"] = (qr[3] - qr[1]) / (cy1 - cy0)
    out["quoteright_over_comma_width_ratio"] = (qr[2] - qr[0]) / (cx1 - cx0)
    out["quoteright_over_comma_shape_defect"] = defect(
        G["quoteright"], (qr, centre(qr)), G["comma"], comma_band, "centre")
    out["quoteleft_over_quoteright_height_ratio"] = \
        (ql[3] - ql[1]) / (qr[3] - qr[1])
    out["quoteleft_over_quoteright_turn_defect"] = defect(
        G["quoteleft"], (ql, centre(ql)), G["quoteright"], (qr, centre(qr)),
        "centre", transform="turn")
    out["apostrophe_over_quoteright_height_ratio"] = \
        (ap[3] - ap[1]) / (qr[3] - qr[1])
    out["apostrophe_over_quoteright_width_ratio"] = \
        (ap[2] - ap[0]) / (qr[2] - qr[0])
    out["apostrophe_over_quoteright_shape_defect"] = defect(
        G["apostrophe"], (ap, centre(ap)), G["quoteright"], (qr, centre(qr)),
        "centre")
    out["apostrophe_is_quoteright_glyph"] = bool(
        profile.fp.gname("'") == profile.fp.gname("’"))
    for key, single in (("quotedblright", "quoteright"),
                        ("quotedblleft", "quoteleft"),
                        ("quotedbl", "apostrophe")):
        cols = columns(G[key])
        b, sbx = bx(key), bx(single)
        out[f"{key}_marks"] = len(cols)
        out[f"{key}_advance_over_em"] = adv[key] / upem
        out[f"{key}_over_single_width_ratio"] = \
            (b[2] - b[0]) / (sbx[2] - sbx[0])
        if len(cols) == 2:
            out[f"{key}_gap_over_lc_stem"] = (cols[1][0] - cols[0][1]) / lcs
            out[f"{key}_mark_width_over_single_ratio"] = (
                ((cols[0][1] - cols[0][0]) + (cols[1][1] - cols[1][0])) / 2.0
                / (sbx[2] - sbx[0]))

    # ---- parentheses -----------------------------------------------------
    for key in ("parenleft", "parenright"):
        b = bx(key)
        out[f"{key}_top_over_cap_height"] = b[3] / cap
        out[f"{key}_foot_over_cap_height"] = b[1] / cap
        out[f"{key}_span_over_cap_height"] = (b[3] - b[1]) / cap
        out[f"{key}_ink_width_over_cap_height"] = (b[2] - b[0]) / cap
        out[f"{key}_bow_over_span_ratio"] = (b[2] - b[0]) / (b[3] - b[1])
        out[f"{key}_advance_over_em"] = adv[key] / upem
        out[f"{key}_lsb_over_lc_stem"] = b[0] / lcs
        out[f"{key}_rsb_over_lc_stem"] = (adv[key] - b[2]) / lcs
        out[f"{key}_top_over_ascender_ratio"] = b[3] / profile.asc
        out[f"{key}_foot_over_descender_ratio"] = b[1] / profile.desc
    g, b = G["parenleft"], bx("parenleft")
    span = b[3] - b[1]

    def perp(vfrac: float) -> Optional[float]:
        y = b[1] + span * vfrac
        runs = g.h_runs(y)
        dy = span * 0.01
        r0, r1 = g.h_runs(y - dy), g.h_runs(y + dy)
        if len(runs) != 1 or len(r0) != 1 or len(r1) != 1:
            return None
        slope = (r1[0][0] - r0[0][0]) / (2 * dy)
        return (runs[0][1] - runs[0][0]) / math.sqrt(1 + slope * slope)

    t_mid, t_hi, t_lo = perp(0.50), perp(0.88), perp(0.12)
    if t_mid:
        out["parenleft_thickness_over_lc_stem"] = t_mid / lcs
        if t_hi and t_lo:
            out["parenleft_terminal_over_waist_thickness_ratio"] = \
                (t_hi + t_lo) / 2.0 / t_mid
    best, besty = None, None
    for i in range(400):
        y = b[1] + span * (i + 0.5) / 400
        runs = g.h_runs(y)
        if runs and (best is None or runs[0][0] < best):
            best, besty = runs[0][0], y
    if besty is not None:
        out["parenleft_waist_v_over_span"] = (besty - b[1]) / span
    pr_ = bx("parenright")
    out["parenright_over_parenleft_span_ratio"] = \
        (pr_[3] - pr_[1]) / (b[3] - b[1])
    out["parenright_over_parenleft_mirror_defect"] = defect(
        G["parenright"], (pr_, centre(pr_)), G["parenleft"], (b, centre(b)),
        "centre", transform="mirror")

    # ---- spacing ----------------------------------------------------------
    for key in ("period", "comma", "colon", "semicolon", "question", "exclam",
                "hyphen", "quoteright", "quotedblright", "parenleft"):
        box = bx(key)
        out[f"{key}_advance_over_em"] = adv[key] / upem
        out[f"{key}_sidebearing_mean_over_lc_stem"] = \
            (box[0] + (adv[key] - box[2])) / 2.0 / lcs
    out["colon_over_period_advance_ratio"] = adv["colon"] / adv["period"]
    out["semicolon_over_comma_advance_ratio"] = adv["semicolon"] / adv["comma"]
    out["question_over_exclam_advance_ratio"] = adv["question"] / adv["exclam"]
    out["period_advance_over_n_advance_ratio"] = adv["period"] / adv["n"]
    out["parenleft_advance_over_n_advance_ratio"] = adv["parenleft"] / adv["n"]

    return {k: (round(v, 6) if isinstance(v, float) else v)
            for k, v in out.items()}


# --------------------------------------------------------------------------
# the rows this tool lands
# --------------------------------------------------------------------------

#: Excluded from the artifact deliberately: the categorical counts
#: (`*_bands`, `*_marks`, `i_bands`, `apostrophe_is_quoteright_glyph`), which
#: are censuses and say nothing as a
#: verdict; `question_arch_left_terminal_h_over_ink_width`, which is 0 by
#: construction (the hook's leftmost ink IS the hook band's ink-left) and so
#: belongs beside analyze_wide.DEGENERATE; and the parenright duplicates of
#: parenleft rows, which the mirror rows already state.
LANDED: Tuple[str, ...] = (
    # -- the dot family ---------------------------------------------------
    "period_dot_width_over_lc_stem",
    "period_dot_height_over_lc_stem",
    "period_dot_ink_height_over_x_height",
    "period_dot_top_over_x_height",
    "period_dot_foot_over_x_height",
    "period_dot_aspect_ratio",
    "period_dot_fill_ratio",
    "comma_ink_depth_over_x_height",
    "comma_ink_top_over_x_height",
    "comma_width_over_lc_stem",
    "comma_head_over_period_ink_defect",
    "i_tittle_ink_height_over_x_height",
    "i_tittle_gap_over_x_height",
    "i_tittle_top_over_x_height",
    "i_tittle_fill_ratio",
    "i_tittle_over_period_width_ratio",
    "i_tittle_over_period_height_ratio",
    "i_tittle_over_period_shape_defect",
    # -- colon -------------------------------------------------------------
    "colon_lower_dot_top_over_x_height",
    "colon_lower_dot_foot_over_x_height",
    "colon_upper_dot_foot_over_x_height",
    "colon_upper_dot_top_over_x_height",
    "colon_dot_gap_over_x_height",
    "colon_lower_over_period_width_ratio",
    "colon_lower_over_period_height_ratio",
    "colon_lower_over_period_top_delta",
    "colon_lower_over_period_ink_defect",
    "colon_upper_over_lower_dot_width_ratio",
    "colon_upper_over_lower_dot_height_ratio",
    "colon_upper_over_period_shape_defect",
    # -- semicolon ---------------------------------------------------------
    "semicolon_upper_dot_top_over_x_height",
    "semicolon_upper_dot_foot_over_x_height",
    "semicolon_gap_over_x_height",
    "semicolon_upper_over_period_width_ratio",
    "semicolon_upper_over_period_height_ratio",
    "semicolon_upper_over_period_shape_defect",
    "semicolon_over_colon_upper_dot_top_delta",
    "semicolon_ink_depth_over_x_height",
    "semicolon_lower_top_over_x_height",
    "semicolon_lower_over_comma_width_ratio",
    "semicolon_lower_over_comma_height_ratio",
    "semicolon_lower_over_comma_depth_delta",
    "semicolon_lower_over_comma_ink_defect",
    # -- question ----------------------------------------------------------
    "question_height_over_cap_height",
    "question_dot_top_over_x_height",
    "question_dot_foot_over_x_height",
    "question_dot_gap_over_x_height",
    "question_over_period_dot_width_ratio",
    "question_over_period_dot_height_ratio",
    "question_dot_over_period_shape_defect",
    "question_arch_rows_frac",
    "question_arch_left_terminal_v_over_cap_height",
    "question_arch_split_v_over_cap_height",
    "question_hook_leftmost_v_over_cap_height",
    "question_hook_foot_over_cap_height",
    "question_hook_width_over_cap_height",
    "question_stem_foot_h_over_ink_width",
    "question_stem_foot_width_over_lc_stem",
    "question_tail_lean_over_ink_width",
    # -- exclam ------------------------------------------------------------
    "exclam_height_over_cap_height",
    "exclam_bar_span_over_cap_height",
    "exclam_bar_foot_over_x_height",
    "exclam_bar_top_width_over_lc_stem",
    "exclam_bar_foot_width_over_lc_stem",
    "exclam_bar_taper_ratio",
    "exclam_dot_top_over_x_height",
    "exclam_dot_gap_over_x_height",
    "exclam_over_period_dot_width_ratio",
    "exclam_over_period_dot_height_ratio",
    "exclam_dot_over_period_shape_defect",
    # -- dashes ------------------------------------------------------------
    "hyphen_ink_width_over_em",
    "endash_ink_width_over_em",
    "emdash_ink_width_over_em",
    "hyphen_centre_over_x_height",
    "hyphen_centre_over_cap_height",
    "endash_over_hyphen_centre_delta",
    "emdash_over_hyphen_centre_delta",
    "hyphen_thickness_over_lc_stem",
    "endash_over_hyphen_thickness_ratio",
    "emdash_over_hyphen_thickness_ratio",
    "hyphen_over_H_bar_thickness_ratio",
    "endash_over_hyphen_ink_width_ratio",
    "emdash_over_endash_ink_width_ratio",
    "endash_advance_over_n_advance_ratio",
    "emdash_advance_over_m_advance_ratio",
    "endash_ink_over_n_advance_ratio",
    "emdash_ink_over_m_advance_ratio",
    "hyphen_advance_over_n_advance_ratio",
    "endash_advance_over_em",
    "emdash_advance_over_em",
    "hyphen_advance_over_em",
    # -- quotes ------------------------------------------------------------
    "quoteright_height_over_cap_height",
    "quoteright_top_over_cap_height",
    "quoteright_foot_over_cap_height",
    "quoteright_width_over_lc_stem",
    "quoteright_taper_ratio",
    "quoteright_axis_bend_over_ink_width",
    "quoteright_over_comma_width_ratio",
    "quoteright_over_comma_height_ratio",
    "quoteright_over_comma_shape_defect",
    "quoteleft_top_over_cap_height",
    "quoteleft_taper_ratio",
    "quoteleft_axis_bend_over_ink_width",
    "quoteleft_over_quoteright_height_ratio",
    "quoteleft_over_quoteright_turn_defect",
    "apostrophe_top_over_cap_height",
    "apostrophe_height_over_cap_height",
    "apostrophe_width_over_lc_stem",
    "apostrophe_taper_ratio",
    "apostrophe_axis_bend_over_ink_width",
    "apostrophe_over_quoteright_width_ratio",
    "apostrophe_over_quoteright_height_ratio",
    "apostrophe_over_quoteright_shape_defect",
    "quotedblright_gap_over_lc_stem",
    "quotedblright_over_single_width_ratio",
    "quotedblright_mark_width_over_single_ratio",
    "quotedbl_gap_over_lc_stem",
    "quotedbl_over_single_width_ratio",
    # -- parentheses -------------------------------------------------------
    "parenleft_top_over_cap_height",
    "parenleft_foot_over_cap_height",
    "parenleft_span_over_cap_height",
    "parenleft_ink_width_over_cap_height",
    "parenleft_bow_over_span_ratio",
    "parenleft_waist_v_over_span",
    "parenleft_thickness_over_lc_stem",
    "parenleft_terminal_over_waist_thickness_ratio",
    "parenleft_top_over_ascender_ratio",
    "parenleft_foot_over_descender_ratio",
    "parenright_over_parenleft_span_ratio",
    "parenright_over_parenleft_mirror_defect",
    # -- spacing -----------------------------------------------------------
    "period_advance_over_em",
    "comma_advance_over_em",
    "colon_advance_over_em",
    "semicolon_advance_over_em",
    "question_advance_over_em",
    "exclam_advance_over_em",
    "quoteright_advance_over_em",
    "quotedblright_advance_over_em",
    "parenleft_advance_over_em",
    "period_sidebearing_mean_over_lc_stem",
    "comma_sidebearing_mean_over_lc_stem",
    "colon_sidebearing_mean_over_lc_stem",
    "semicolon_sidebearing_mean_over_lc_stem",
    "question_sidebearing_mean_over_lc_stem",
    "exclam_sidebearing_mean_over_lc_stem",
    "hyphen_sidebearing_mean_over_lc_stem",
    "quoteright_sidebearing_mean_over_lc_stem",
    "quotedblright_sidebearing_mean_over_lc_stem",
    "parenleft_sidebearing_mean_over_lc_stem",
    "parenleft_lsb_over_lc_stem",
    "parenleft_rsb_over_lc_stem",
    "parenright_lsb_over_lc_stem",
    "parenright_rsb_over_lc_stem",
    "colon_over_period_advance_ratio",
    "semicolon_over_comma_advance_ratio",
    "question_over_exclam_advance_ratio",
    "period_advance_over_n_advance_ratio",
    "parenleft_advance_over_n_advance_ratio",
)


def _subject(measure: str) -> str:
    head = measure.split("_")[0]
    return {"i": "i"}.get(head, head)


#: per-row domain sidecar entries.  `(domain, space, axis, reference, note)`
#: keyed by a suffix rule, with per-row overrides where the suffix is not
#: enough.  Written explicitly rather than through measure_settling's
#: `build_domains` because these names are this module's own and the sidecar
#: must state what the probe actually divided by.
_SUFFIX_DOMAIN: Tuple[Tuple[str, Tuple[str, str, str, str]], ...] = (
    ("_over_x_height", ("v-position", "ink", "v", "x-height")),
    ("_over_cap_height", ("v-position", "ink", "v", "cap height")),
    ("_over_span", ("v-position", "ink", "v", "the mark's own ink span")),
    ("_over_em", ("length", "ink", "h", "em")),
    ("_over_lc_stem", ("stroke-thickness", "ink", "none",
                       "lowercase stem width")),
    ("_over_ink_width", ("h-position", "ink", "h", "own ink width")),
    ("_delta", ("v-position delta", "ink", "v", "x-height")),
    ("_defect", ("area-defect", "ink", "none", "none (a bounded residual)")),
    ("_frac", ("scanline-fraction", "ink", "none",
               "none (a fraction of scanlines)")),
    ("_ratio", ("length-ratio", "ink", "none",
                "the second named quantity, in the same face")),
)

#: rows the suffix rule types wrongly, corrected by hand.
_DOMAIN_OVERRIDE: Dict[str, Tuple[str, str, str, str]] = {
    "period_dot_width_over_lc_stem": ("ink-width", "ink", "h",
                                      "lowercase stem width"),
    "period_dot_height_over_lc_stem": ("ink-height", "ink", "v",
                                       "lowercase stem width"),
    "comma_width_over_lc_stem": ("ink-width", "ink", "h",
                                 "lowercase stem width"),
    "quoteright_width_over_lc_stem": ("ink-width", "ink", "h",
                                      "lowercase stem width"),
    "apostrophe_width_over_lc_stem": ("ink-width", "ink", "h",
                                      "lowercase stem width"),
    "period_dot_ink_height_over_x_height": ("ink-height", "ink", "v",
                                            "x-height"),
    "i_tittle_ink_height_over_x_height": ("ink-height", "ink", "v",
                                          "x-height"),
    "i_tittle_gap_over_x_height": ("length", "ink", "v", "x-height"),
    "colon_dot_gap_over_x_height": ("length", "ink", "v", "x-height"),
    "semicolon_gap_over_x_height": ("length", "ink", "v", "x-height"),
    "question_dot_gap_over_x_height": ("length", "ink", "v", "x-height"),
    "exclam_dot_gap_over_x_height": ("length", "ink", "v", "x-height"),
    "exclam_bar_span_over_cap_height": ("ink-height", "ink", "v", "cap height"),
    "parenleft_span_over_cap_height": ("ink-height", "ink", "v", "cap height"),
    "parenleft_ink_width_over_cap_height": ("ink-width", "ink", "h", "cap height"),
    "question_hook_width_over_cap_height": ("ink-width", "ink", "h", "cap height"),
    "hyphen_ink_width_over_em": ("ink-width", "ink", "h", "em"),
    "endash_ink_width_over_em": ("ink-width", "ink", "h", "em"),
    "emdash_ink_width_over_em": ("ink-width", "ink", "h", "em"),
    "hyphen_thickness_over_lc_stem": ("stroke-thickness", "ink", "v",
                                      "lowercase stem width"),
    "quotedblright_gap_over_lc_stem": ("length", "ink", "h",
                                       "lowercase stem width"),
    "quotedbl_gap_over_lc_stem": ("length", "ink", "h",
                                  "lowercase stem width"),
    "parenleft_lsb_over_lc_stem": ("length", "ink", "h",
                                   "lowercase stem width"),
    "parenleft_rsb_over_lc_stem": ("length", "ink", "h",
                                   "lowercase stem width"),
    "parenright_lsb_over_lc_stem": ("length", "ink", "h",
                                    "lowercase stem width"),
    "parenright_rsb_over_lc_stem": ("length", "ink", "h",
                                    "lowercase stem width"),
    "period_sidebearing_mean_over_lc_stem": ("length", "ink", "h",
                                             "lowercase stem width"),
    "comma_sidebearing_mean_over_lc_stem": ("length", "ink", "h",
                                            "lowercase stem width"),
    "colon_sidebearing_mean_over_lc_stem": ("length", "ink", "h",
                                            "lowercase stem width"),
    "semicolon_sidebearing_mean_over_lc_stem": ("length", "ink", "h",
                                                "lowercase stem width"),
    "question_sidebearing_mean_over_lc_stem": ("length", "ink", "h",
                                               "lowercase stem width"),
    "exclam_sidebearing_mean_over_lc_stem": ("length", "ink", "h",
                                             "lowercase stem width"),
    "hyphen_sidebearing_mean_over_lc_stem": ("length", "ink", "h",
                                             "lowercase stem width"),
    "quoteright_sidebearing_mean_over_lc_stem": ("length", "ink", "h",
                                                 "lowercase stem width"),
    "quotedblright_sidebearing_mean_over_lc_stem": ("length", "ink", "h",
                                                    "lowercase stem width"),
    "parenleft_sidebearing_mean_over_lc_stem": ("length", "ink", "h",
                                                "lowercase stem width"),
    "question_stem_foot_width_over_lc_stem": ("stroke-thickness", "ink", "h",
                                              "lowercase stem width"),
    "exclam_bar_top_width_over_lc_stem": ("stroke-thickness", "ink", "h",
                                          "lowercase stem width"),
    "exclam_bar_foot_width_over_lc_stem": ("stroke-thickness", "ink", "h",
                                           "lowercase stem width"),
    "parenleft_thickness_over_lc_stem": ("stroke-thickness", "ink", "none",
                                         "lowercase stem width"),
    "period_advance_over_em": ("length", "ink", "h", "em"),
    "comma_advance_over_em": ("length", "ink", "h", "em"),
    "colon_advance_over_em": ("length", "ink", "h", "em"),
    "semicolon_advance_over_em": ("length", "ink", "h", "em"),
    "question_advance_over_em": ("length", "ink", "h", "em"),
    "exclam_advance_over_em": ("length", "ink", "h", "em"),
    "hyphen_advance_over_em": ("length", "ink", "h", "em"),
    "endash_advance_over_em": ("length", "ink", "h", "em"),
    "emdash_advance_over_em": ("length", "ink", "h", "em"),
    "quoteright_advance_over_em": ("length", "ink", "h", "em"),
    "quotedblright_advance_over_em": ("length", "ink", "h", "em"),
    "parenleft_advance_over_em": ("length", "ink", "h", "em"),
    "question_stem_foot_h_over_ink_width": ("h-position", "ink", "h",
                                        "the hook's own ink width"),
    "question_tail_lean_over_ink_width": ("h-position delta", "ink", "h",
                                      "the hook's own ink width"),
    "quoteright_axis_bend_over_ink_width": ("edge-residual", "centreline", "h",
                                        "the mark's own ink width"),
    "quoteleft_axis_bend_over_ink_width": ("edge-residual", "centreline", "h",
                                       "the mark's own ink width"),
    "apostrophe_axis_bend_over_ink_width": ("edge-residual", "centreline", "h",
                                        "the mark's own ink width"),
    "parenleft_waist_v_over_span": ("v-position", "ink", "v",
                                    "the paren's own ink span"),
    "period_dot_fill_ratio": ("coverage-ratio", "ink", "none",
                              "the mark's own ink-box area"),
    "i_tittle_fill_ratio": ("coverage-ratio", "ink", "none",
                            "the mark's own ink-box area"),
    "period_dot_aspect_ratio": ("length-ratio", "ink", "none",
                                "the mark's own ink width"),
    "question_arch_rows_frac": ("scanline-fraction", "ink", "none",
                                "none (a fraction of scanlines)"),
}

#: per-row prose.  Every landed row has one; `official_run` asserts it.
NOTES: Dict[str, str] = {}


def _note(text: str, *names: str) -> None:
    for n in names:
        NOTES[n] = text


_note("the period's own dot, measured as ink: its box, its fill and where it "
      "sits against the baseline and the x-line.  This is the family's unit: "
      "every other dot in the round is stated as a ratio to it",
      "period_dot_width_over_lc_stem", "period_dot_height_over_lc_stem",
      "period_dot_ink_height_over_x_height", "period_dot_top_over_x_height",
      "period_dot_foot_over_x_height", "period_dot_aspect_ratio")
_note("the period dot's FORM: ink area over ink-box area, so a circle reads "
      "0.785, a rectangle 1.0 and a lozenge 0.5.  The population is bimodal "
      "and this row is the census's quantity",
      "period_dot_fill_ratio", "i_tittle_fill_ratio")
_note("the comma's own ink extent against the baseline and the x-line.  INK, "
      "not skeleton: the authored tip node sits about half a stroke width "
      "inside the ink bottom, so `comma_tip_depth` is NOT settled by this row",
      "comma_ink_depth_over_x_height", "comma_ink_top_over_x_height",
      "comma_width_over_lc_stem")
_note("the comma's ink AT AND ABOVE the baseline against the period's dot, in "
      "place: the population's answer to the corpus's own claim that the "
      "comma's head IS the period's dot",
      "comma_head_over_period_ink_defect")
_note("i's tittle, the dot the tittle registry owns, measured exactly as the "
      "registry's two envelopes name it: the dot's own ink height over the "
      "x-height, and its ink bottom minus the x-line over the x-height",
      "i_tittle_ink_height_over_x_height", "i_tittle_gap_over_x_height",
      "i_tittle_top_over_x_height")
_note("i's tittle against the period's dot -- the congruence the corpus "
      "already asserts by drawing both from $tittle.size",
      "i_tittle_over_period_width_ratio", "i_tittle_over_period_height_ratio",
      "i_tittle_over_period_shape_defect")
_note("the colon's two dots against the baseline and the x-line",
      "colon_lower_dot_top_over_x_height", "colon_lower_dot_foot_over_x_height",
      "colon_upper_dot_foot_over_x_height", "colon_upper_dot_top_over_x_height",
      "colon_dot_gap_over_x_height")
_note("the colon's LOWER dot against the period: the congruence a "
      "`use: {device: period/dot}` composition would be claiming",
      "colon_lower_over_period_width_ratio",
      "colon_lower_over_period_height_ratio",
      "colon_lower_over_period_top_delta",
      "colon_lower_over_period_ink_defect")
_note("the colon's two dots against each other: whether one dot device, "
      "instantiated twice, is what the population draws",
      "colon_upper_over_lower_dot_width_ratio",
      "colon_upper_over_lower_dot_height_ratio",
      "colon_upper_over_period_shape_defect")
_note("the semicolon's upper dot against the baseline, and against the "
      "period's dot and the colon's upper dot -- the two devices the "
      "LANGUAGE-GAPS-2 §3 composition would port",
      "semicolon_upper_dot_top_over_x_height",
      "semicolon_upper_dot_foot_over_x_height", "semicolon_gap_over_x_height",
      "semicolon_upper_over_period_width_ratio",
      "semicolon_upper_over_period_height_ratio",
      "semicolon_upper_over_period_shape_defect",
      "semicolon_over_colon_upper_dot_top_delta")
_note("the semicolon's LOWER element against the comma: the round's central "
      "empirical question, since the `ports:`/`as:` design has the semicolon "
      "compose the comma's dot-and-tail outright",
      "semicolon_ink_depth_over_x_height", "semicolon_lower_top_over_x_height",
      "semicolon_lower_over_comma_width_ratio",
      "semicolon_lower_over_comma_height_ratio",
      "semicolon_lower_over_comma_depth_delta",
      "semicolon_lower_over_comma_ink_defect")
_note("the question mark's overall height and its dot, the dot stated against "
      "the period's",
      "question_height_over_cap_height", "question_dot_top_over_x_height",
      "question_dot_foot_over_x_height", "question_dot_gap_over_x_height",
      "question_over_period_dot_width_ratio",
      "question_over_period_dot_height_ratio",
      "question_dot_over_period_shape_defect")
_note("the question mark's hook: where its bowl's aperture is cut by a "
      "horizontal line, where its left limb ends, where its leftmost ink is, "
      "and where the stroke below the bowl stops and how far it leans",
      "question_arch_rows_frac", "question_arch_left_terminal_v_over_cap_height",
      "question_arch_split_v_over_cap_height", "question_hook_leftmost_v_over_cap_height",
      "question_hook_foot_over_cap_height", "question_hook_width_over_cap_height",
      "question_stem_foot_h_over_ink_width",
      "question_stem_foot_width_over_lc_stem", "question_tail_lean_over_ink_width")
_note("the exclamation mark's bar: its extent, and its width at top and foot "
      "-- the taper ratio is foot over top, so below 1 the bar narrows "
      "downward",
      "exclam_height_over_cap_height", "exclam_bar_span_over_cap_height",
      "exclam_bar_foot_over_x_height", "exclam_bar_top_width_over_lc_stem",
      "exclam_bar_foot_width_over_lc_stem", "exclam_bar_taper_ratio")
_note("the exclamation mark's dot, stated against the period's",
      "exclam_dot_top_over_x_height", "exclam_dot_gap_over_x_height",
      "exclam_over_period_dot_width_ratio",
      "exclam_over_period_dot_height_ratio",
      "exclam_dot_over_period_shape_defect")
_note("the three dashes' ink lengths and heights, and the two folklore "
      "identities (en = n's advance, em = m's advance / one em) tested "
      "directly",
      "hyphen_ink_width_over_em", "endash_ink_width_over_em",
      "emdash_ink_width_over_em", "hyphen_centre_over_x_height",
      "hyphen_centre_over_cap_height", "endash_over_hyphen_centre_delta",
      "emdash_over_hyphen_centre_delta",
      "endash_over_hyphen_ink_width_ratio",
      "emdash_over_endash_ink_width_ratio",
      "endash_advance_over_n_advance_ratio",
      "emdash_advance_over_m_advance_ratio",
      "endash_ink_over_n_advance_ratio", "emdash_ink_over_m_advance_ratio",
      "hyphen_advance_over_n_advance_ratio")
_note("the dashes' weight: their own thickness, the two dashes against the "
      "hyphen, and the hyphen against H's crossbar -- the crossbar-weight "
      "comparison the round was asked for",
      "hyphen_thickness_over_lc_stem", "endash_over_hyphen_thickness_ratio",
      "emdash_over_hyphen_thickness_ratio",
      "hyphen_over_H_bar_thickness_ratio")
_note("the right single quote's box, its position against the cap line and "
      "its FORM: taper (top width over foot width) and axis bend (how far the "
      "ink centroid departs from a straight line)",
      "quoteright_height_over_cap_height", "quoteright_top_over_cap_height",
      "quoteright_foot_over_cap_height", "quoteright_width_over_lc_stem",
      "quoteright_taper_ratio", "quoteright_axis_bend_over_ink_width")
_note("the right single quote against the comma: whether the quote is the "
      "comma raised, which is what a `use:` composition would claim",
      "quoteright_over_comma_width_ratio", "quoteright_over_comma_height_ratio",
      "quoteright_over_comma_shape_defect")
_note("the left single quote, and whether it is the right one turned through "
      "180 degrees",
      "quoteleft_top_over_cap_height", "quoteleft_taper_ratio",
      "quoteleft_axis_bend_over_ink_width",
      "quoteleft_over_quoteright_height_ratio",
      "quoteleft_over_quoteright_turn_defect")
_note("the apostrophe (U+0027) as its own mark, and against the right single "
      "quote (U+2019) -- measured, not assumed",
      "apostrophe_top_over_cap_height", "apostrophe_height_over_cap_height",
      "apostrophe_width_over_lc_stem", "apostrophe_taper_ratio",
      "apostrophe_axis_bend_over_ink_width",
      "apostrophe_over_quoteright_width_ratio",
      "apostrophe_over_quoteright_height_ratio",
      "apostrophe_over_quoteright_shape_defect")
_note("the double quotes: the white gap between the two marks, and whether "
      "each mark is the single quote at full size",
      "quotedblright_gap_over_lc_stem", "quotedblright_over_single_width_ratio",
      "quotedblright_mark_width_over_single_ratio",
      "quotedbl_gap_over_lc_stem", "quotedbl_over_single_width_ratio")
_note("the left parenthesis's extent: where it starts and stops against the "
      "cap line, the ascender and the descender, how far it bows and where "
      "the bow is widest",
      "parenleft_top_over_cap_height", "parenleft_foot_over_cap_height",
      "parenleft_span_over_cap_height", "parenleft_ink_width_over_cap_height",
      "parenleft_bow_over_span_ratio", "parenleft_waist_v_over_span",
      "parenleft_top_over_ascender_ratio",
      "parenleft_foot_over_descender_ratio")
_note("the left parenthesis's PERPENDICULAR thickness at the waist, and the "
      "terminals' thickness over it -- 1.0 is a monoline paren",
      "parenleft_thickness_over_lc_stem",
      "parenleft_terminal_over_waist_thickness_ratio")
_note("the right parenthesis against the left: same span, and the same ink "
      "under an x flip",
      "parenright_over_parenleft_span_ratio",
      "parenright_over_parenleft_mirror_defect")
_note("advance width over the em: the spacing system's first coordinate for "
      "each mark",
      "period_advance_over_em", "comma_advance_over_em", "colon_advance_over_em",
      "semicolon_advance_over_em", "question_advance_over_em",
      "exclam_advance_over_em", "hyphen_advance_over_em",
      "endash_advance_over_em", "emdash_advance_over_em",
      "quoteright_advance_over_em", "quotedblright_advance_over_em",
      "parenleft_advance_over_em")
_note("the mean of the two sidebearings, in lowercase stem widths -- the unit "
      "the letters' own spacing is calibrated in, so the punctuation classes "
      "can be read against them",
      "period_sidebearing_mean_over_lc_stem",
      "comma_sidebearing_mean_over_lc_stem",
      "colon_sidebearing_mean_over_lc_stem",
      "semicolon_sidebearing_mean_over_lc_stem",
      "question_sidebearing_mean_over_lc_stem",
      "exclam_sidebearing_mean_over_lc_stem",
      "hyphen_sidebearing_mean_over_lc_stem",
      "quoteright_sidebearing_mean_over_lc_stem",
      "quotedblright_sidebearing_mean_over_lc_stem",
      "parenleft_sidebearing_mean_over_lc_stem")
_note("the parentheses' two sidebearings separately: unlike every other mark "
      "here they are asymmetric by design, and the pair's asymmetry is the "
      "spacing fact",
      "parenleft_lsb_over_lc_stem", "parenleft_rsb_over_lc_stem",
      "parenright_lsb_over_lc_stem", "parenright_rsb_over_lc_stem")
_note("do two marks share one advance?  The spacing-class question asked "
      "directly, and against n's advance for the letters' own scale",
      "colon_over_period_advance_ratio", "semicolon_over_comma_advance_ratio",
      "question_over_exclam_advance_ratio",
      "period_advance_over_n_advance_ratio",
      "parenleft_advance_over_n_advance_ratio")


def domains_for(measures: Sequence[str]) -> Dict[str, Dict[str, object]]:
    out: Dict[str, Dict[str, object]] = {}
    for name in measures:
        typed = _DOMAIN_OVERRIDE.get(name)
        if typed is None:
            for suffix, entry in _SUFFIX_DOMAIN:
                if name.endswith(suffix):
                    typed = entry
                    break
        if typed is None:
            raise SystemExit(f"no domain rule for {name}")
        if name not in NOTES:
            raise SystemExit(f"no note for {name}")
        domain, space, axis, reference = typed
        subject = _subject(name)
        out[name] = {
            "axis": axis,
            "cross_subject": ("_over_period" in name or "_over_comma" in name
                              or "_over_colon" in name
                              or "_over_quoteright" in name
                              or "_over_parenleft" in name
                              or "_over_hyphen" in name
                              or "_over_endash" in name
                              or "_over_single" in name
                              or "_over_H_bar" in name
                              or "_advance_ratio" in name),
            "domain": domain,
            "note": NOTES[name],
            "reference": reference,
            "space": space,
            "subject": subject,
        }
    return out


# --------------------------------------------------------------------------
# the reproduction guard
# --------------------------------------------------------------------------

def replication_set() -> List[Tuple[str, SettlingProfile]]:
    """The replication set, by role (``tools/replication.py``).

    One medoid per style class, chosen by the population's own selection rule
    and addressed by role, never by face name.  A role whose font file is not
    on this machine is one fewer column.
    """
    return PROBE.replication_profiles()


def check() -> int:
    """Assert this code reproduces the published reference readings."""
    faces = {role: got for role, got in
             ((role, measure_face(profile))
              for role, profile in replication_set()) if got}
    bad: List[str] = []
    print(f"the replication set: {len(faces)} role(s) "
          + (", ".join(sorted(faces)) or "none on this machine; skipped"))
    for measure, expect in sorted(EXPECTED.items()):
        live = [role for role in expect if measure in faces.get(role, {})]
        got = {role: round(float(faces[role][measure]), 4) for role in live}
        ok = got == {role: round(expect[role], 4) for role in live}
        if not ok:
            bad.append(f"{measure}: {got!r} != {expect!r}")
        print(f"  [{'OK ' if ok else 'BAD'}] {measure:46s} "
              + "  ".join(f"{f} {v}" for f, v in sorted(got.items())))
    if bad:
        print("\nREPRODUCTION FAILED:")
        for line in bad:
            print("  " + line)
        return 1
    print("\nreproduction: every pre-registered reference reading reproduced")
    return 0


# --------------------------------------------------------------------------
# the censuses
# --------------------------------------------------------------------------

def censuses(measures: Dict[str, Dict[str, object]]) -> Dict[str, object]:
    """The categorical facts: counts, per class."""
    def where(pred):
        return sorted(f for f, v in measures.items() if pred(v))

    def size_eq(v, a, b):
        return (abs(v.get(a, 9e9) - 1) <= SIZE_EPS
                and abs(v.get(b, 9e9) - 1) <= SIZE_EPS)

    round_ = where(lambda v: FILL_ROUND[0] <= v.get("period_dot_fill_ratio", 0)
                   <= FILL_ROUND[1])
    square = where(lambda v: v.get("period_dot_fill_ratio", 0) >= FILL_SQUARE)
    other = sorted(set(measures) - set(round_) - set(square))
    return {
        "faces": len(measures),
        "period_dot_round": len(round_),
        "period_dot_square": len(square),
        "period_dot_other": other,
        "period_dot_other_n": len(other),
        "period_dot_square_faces": square,
        "colon_lower_is_period": len(where(
            lambda v: size_eq(v, "colon_lower_over_period_width_ratio",
                              "colon_lower_over_period_height_ratio")
            and abs(v.get("colon_lower_over_period_top_delta", 9e9))
            <= PLACE_EPS)),
        "colon_dots_same_size": len(where(
            lambda v: size_eq(v, "colon_upper_over_lower_dot_width_ratio",
                              "colon_upper_over_lower_dot_height_ratio"))),
        "semicolon_lower_is_comma": len(where(
            lambda v: size_eq(v, "semicolon_lower_over_comma_width_ratio",
                              "semicolon_lower_over_comma_height_ratio")
            and abs(v.get("semicolon_lower_over_comma_depth_delta", 9e9))
            <= PLACE_EPS)),
        "semicolon_upper_at_colon_upper": len(where(
            lambda v: abs(v.get("semicolon_over_colon_upper_dot_top_delta",
                                9e9)) <= PLACE_EPS)),
        "question_dot_size_is_period": len(where(
            lambda v: size_eq(v, "question_over_period_dot_width_ratio",
                              "question_over_period_dot_height_ratio"))),
        "exclam_dot_size_is_period": len(where(
            lambda v: size_eq(v, "exclam_over_period_dot_width_ratio",
                              "exclam_over_period_dot_height_ratio"))),
        "i_tittle_size_is_period": len(where(
            lambda v: size_eq(v, "i_tittle_over_period_width_ratio",
                              "i_tittle_over_period_height_ratio"))),
        "comma_head_is_period": len(where(
            lambda v: v.get("comma_head_over_period_ink_defect", 9e9)
            <= DEFECT_EPS)),
        "quoteright_straight_axis": len(where(
            lambda v: v.get("quoteright_axis_bend_over_ink_width", 9e9)
            <= BEND_STRAIGHT)),
        "quoteright_straight_axis_faces": where(
            lambda v: v.get("quoteright_axis_bend_over_ink_width", 9e9)
            <= BEND_STRAIGHT),
        "apostrophe_straight_axis": len(where(
            lambda v: v.get("apostrophe_axis_bend_over_ink_width", 9e9)
            <= BEND_STRAIGHT)),
        "apostrophe_is_quoteright_glyph": len(where(
            lambda v: bool(v.get("apostrophe_is_quoteright_glyph")))),
        "quotedblright_single_mark": where(
            lambda v: v.get("quotedblright_marks") == 1),
        "quotedblright_single_mark_n": len(where(
            lambda v: v.get("quotedblright_marks") == 1)),
        "question_arch_uncut": where(
            lambda v: v.get("question_arch_rows_frac") == 0.0),
        "question_arch_uncut_n": len(where(
            lambda v: v.get("question_arch_rows_frac") == 0.0)),
        "exclam_bar_narrows_downward": len(where(
            lambda v: v.get("exclam_bar_taper_ratio", 9e9) < 0.98)),
        "parenleft_above_cap": len(where(
            lambda v: v.get("parenleft_top_over_cap_height", 0) > 1.001)),
        "quoteleft_is_turned_quoteright": len(where(
            lambda v: v.get("quoteleft_over_quoteright_turn_defect", 9e9)
            <= DEFECT_EPS)),
        "parenright_is_mirrored_parenleft": len(where(
            lambda v: v.get("parenright_over_parenleft_mirror_defect", 9e9)
            <= DEFECT_EPS)),
        "dashes_share_one_height": len(where(
            lambda v: abs(v.get("endash_over_hyphen_centre_delta", 9e9))
            <= PLACE_EPS
            and abs(v.get("emdash_over_hyphen_centre_delta", 9e9))
            <= PLACE_EPS)),
        "bands": {key: sorted({v.get(f"{key}_bands") for v in
                               measures.values()})
                  for key in ("colon", "semicolon", "question", "exclam")},
    }


# --------------------------------------------------------------------------
# the settling analyses
# --------------------------------------------------------------------------

#: (where, what, measure, authored value, detail).  This tool lands NO ledger
#: row -- an uncited ledger row is an `orphan-observation` and no description
#: is authored here -- so these are settling analyses of values the corpus
#: ALREADY carries, against the measures that exist for them.
SETTLING_REGISTER: Tuple[Tuple[str, str, str, float, str], ...] = (
    ("params.yaml tittle.size", "the tittle registry's dot height, in frame "
     "units, consumed by i, j, period and comma",
     "i_tittle_ink_height_over_x_height", 0.18,
     "i's own dot's ink height over the x-height -- the quantity the "
     "registry's `unobserved` envelope names in words"),
    ("params.yaml tittle.gap", "the clear space between the x-line and the "
     "dot's foot, in frame units",
     "i_tittle_gap_over_x_height", 0.16,
     "i's dot's ink bottom minus the x-line, over the x-height -- again the "
     "envelope's own words"),
    ("period.yaml dot.top", "the period's dot height, drawn from "
     "$tittle.size by name",
     "period_dot_ink_height_over_x_height", 0.18,
     "the period's own ink height over the x-height"),
)

#: settling questions this tool CANNOT answer, and why.  Recorded because a
#: silent omission is the failure mode.
SETTLING_REFUSED: Tuple[Tuple[str, str, str], ...] = (
    ("comma_tip_depth", "comma_tip_v_over_x_height",
     "DOMAIN MISMATCH, not a missing measurement.  `comma_tip_depth` places a "
     "SKELETON node (the tail's tip) and this row reads the comma's INK "
     "bottom.  The two differ by the stroke's own half-width at the tip, "
     "which is exactly the error the five-corner diagnosis found and "
     "corrected.  The seed's pre-registered probe name, "
     "`comma_tip_v_over_x_height`, is deliberately NOT used here: "
     "landing an ink row under it would make the ledger's own settling "
     "pointer state a denominator and a space the probe does not use."),
    ("comma_tip_reach", "comma_tip_h_over_ink_width",
     "Same domain mismatch on the h axis, and additionally the comma's tip is "
     "not separable in the ink domain on a face whose tail ends in a curve "
     "rather than a point."),
    ("comma_fullness", "comma_stroke_h_over_ink_width",
     "The seed controls a Bezier through-point.  Nothing in the ink domain is "
     "that point; the corner diagnosis's rule (a row must measure what the "
     "declaration states, in the same space) forbids aiming this seed at an "
     "ink reading of the tail's belly without a junction model this "
     "module does not have."),
)


def settling_report(rows: Sequence[Dict]) -> List[Dict]:
    by = {r["measure"]: r for r in rows}
    out = []
    for where, what, measure, authored, detail in SETTLING_REGISTER:
        r = by.get(measure)
        if r is None:
            out.append({"where": where, "what": what, "measure": measure,
                        "verdict": "UNSETTLED",
                        "settles": "**UNSETTLED** -- the probe did not "
                                   "classify this measure",
                        "detail": detail})
            continue
        delta = abs(r["mean"] - authored)
        inside = "INSIDE" if delta <= r["tol"] else "OUTSIDE"
        out.append({
            "where": where, "what": what, "measure": measure,
            "verdict": r["verdict"],
            "value": (f"mean {r['mean']:.3f}, range {r['range']:.3f}, "
                      f"n {r['n']}, tol {r['tol']:.3f}"),
            "settles": (f"**{r['verdict']}, {r['mean']:.3f}** "
                        f"(range {r['range']:.3f} over {r['n']} faces)"),
            "detail": (f"`{measure}` -- {detail}; the corpus's {authored:.2f} "
                       f"sits {delta:.3f} from the mean -- {inside} the row's "
                       f"own tolerance ({r['tol']:.3f})."),
        })
    for seed, probe, why in SETTLING_REFUSED:
        out.append({"where": "observations/observed.yaml", "what": seed,
                    "measure": probe, "verdict": "NOT SETTLED BY THIS ROUND",
                    "settles": "**NOT SETTLED** -- see detail",
                    "detail": why})
    return out


# --------------------------------------------------------------------------
# our own build, measured like for like
# --------------------------------------------------------------------------

#: the quantities our own font can be read on today.  The corpus draws only
#: the period and the comma of these marks, plus i's tittle -- so the
#: like-for-like column is exactly the dot family's, which is where the
#: settling analyses live.
OURS: Tuple[str, ...] = (
    "period_dot_width_over_lc_stem",
    "period_dot_height_over_lc_stem",
    "period_dot_ink_height_over_x_height",
    "period_dot_top_over_x_height",
    "period_dot_aspect_ratio",
    "period_dot_fill_ratio",
    "comma_ink_depth_over_x_height",
    "comma_ink_top_over_x_height",
    "comma_width_over_lc_stem",
    "comma_head_over_period_ink_defect",
    "i_tittle_ink_height_over_x_height",
    "i_tittle_gap_over_x_height",
    "i_tittle_top_over_x_height",
    "i_tittle_fill_ratio",
    "i_tittle_over_period_width_ratio",
    "i_tittle_over_period_height_ratio",
    "i_tittle_over_period_shape_defect",
)


class _OurGlyph:
    """A GlyphGeometry-shaped view of one of our own built outlines."""

    def __init__(self, contours, steps: int = 64):
        from measure_shape_quality import _flatten, _runs
        self._runs_fn = _runs
        self.polys = _flatten(contours, steps)
        xs = [p[0] for c in self.polys for p in c]
        ys = [p[1] for c in self.polys for p in c]
        self.contours = self.polys
        self.bounds = (min(xs), min(ys), max(xs), max(ys))

    def h_runs(self, y):
        return self._runs_fn(self.polys, y, 0)

    def v_runs(self, x):
        return self._runs_fn(self.polys, x, 1)


def ours() -> Dict[str, float]:
    """The dot family over our own build -- grotesque, seed 7, pinned."""
    from measure_shape_quality import build_ours

    result = build_ours()
    frame = result.resolved["period"].frame
    xh, cap = frame.x_height, frame.cap_height
    G = {name: _OurGlyph(result.outlines[name])
         for name in ("period", "comma", "i", "l")}
    runs = G["l"].h_runs(xh / 2.0)
    lcs = runs[0][1] - runs[0][0]

    out: Dict[str, float] = {}
    px0, py0, px1, py1 = G["period"].bounds
    pw, ph = px1 - px0, py1 - py0
    period_band = (G["period"].bounds, (px0 + px1) / 2.0)
    out["period_dot_width_over_lc_stem"] = pw / lcs
    out["period_dot_height_over_lc_stem"] = ph / lcs
    out["period_dot_ink_height_over_x_height"] = ph / xh
    out["period_dot_top_over_x_height"] = py1 / xh
    out["period_dot_aspect_ratio"] = ph / pw
    out["period_dot_fill_ratio"] = fill_ratio(G["period"], G["period"].bounds)

    cx0, cy0, cx1, cy1 = G["comma"].bounds
    out["comma_ink_depth_over_x_height"] = cy0 / xh
    out["comma_ink_top_over_x_height"] = cy1 / xh
    out["comma_width_over_lc_stem"] = (cx1 - cx0) / lcs
    head = band_x(G["comma"], 0.0, cy1)
    if head is not None:
        out["comma_head_over_period_ink_defect"] = defect(
            G["comma"], ((head[0], 0.0, head[1], cy1),
                         (head[0] + head[1]) / 2.0),
            G["period"], period_band, "position")

    ib = bands(G["i"])
    if len(ib) == 2:
        tit = band_box(G["i"], *ib[1])
        out["i_tittle_ink_height_over_x_height"] = (tit[3] - tit[1]) / xh
        out["i_tittle_gap_over_x_height"] = (tit[1] - xh) / xh
        out["i_tittle_top_over_x_height"] = tit[3] / xh
        out["i_tittle_fill_ratio"] = fill_ratio(G["i"], tit)
        out["i_tittle_over_period_width_ratio"] = (tit[2] - tit[0]) / pw
        out["i_tittle_over_period_height_ratio"] = (tit[3] - tit[1]) / ph
        out["i_tittle_over_period_shape_defect"] = defect(
            G["i"], (tit, (tit[0] + tit[2]) / 2.0), G["period"], period_band,
            "centre")
    return {k: round(v, 6) for k, v in out.items()}


def where_we_sit(mine: Dict[str, float],
                 measures: Dict[str, Dict[str, object]]) -> Dict[str, object]:
    """Our percentile in the bound population, per quantity."""
    out = {}
    for name in OURS:
        if name not in mine:
            continue
        vals = sorted(float(row[name]) for row in measures.values()
                      if isinstance(row.get(name), (int, float)))
        if not vals:
            continue
        below = sum(1 for v in vals if v < mine[name])
        out[name] = {
            "ours": mine[name],
            "n": len(vals),
            "percentile": round(100.0 * below / len(vals), 1),
            "population_min": round(vals[0], 6),
            "population_median": round(vals[len(vals) // 2], 6),
            "population_max": round(vals[-1], 6),
        }
    return out


# --------------------------------------------------------------------------
# the official run
# --------------------------------------------------------------------------

class Punctuation(probe_base.Probe):
    """The punctuation measurements."""

    module = "measure_punctuation"
    batch = "punctuation"
    out = "punctuation.json"
    landed = LANDED
    keep = "finite"
    sort_keys = False
    method = METHOD
    round_note = "the punctuation marks, measured against period and comma"
    population_note = probe_base.LEDGER_NOTE

    measure_face = staticmethod(measure_face)
    check = staticmethod(check)

    def domains_for(self, rows):
        return domains_for([r["measure"] for r in rows])

    def official_run(self, **kw):
        sweep = self.sweep(guard=False)

        replication_rows = {role: measure_face(p)
                            for role, p in self.replication_profiles()}
        mine = ours()
        print(f"  ours (--renderer grotesque --seed 7): "
              f"{len(mine)} quantities")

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
            census=census, replication_set=replication_rows, ours=mine,
            where_we_sit=where_we_sit(mine, sweep.measures),
            fonts=sweep.measures, rows=landed,
            domains=self.domains_for(landed),
            settling=settling_report(landed),
            ledger_note=(
                "this module lands NO ledger row.  A ledger row cited by no "
                "description is an `orphan-observation`, and this module "
                "authors no description."))


PROBE = Punctuation()
probe_base.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
