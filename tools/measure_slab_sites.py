#!/usr/bin/env python3
"""Official probe: which structural sites a serif face finishes with a slab.

What this probe is for
----------------------
The serif renderer admits a slab by ROLE and by which metric line a stroke
ends on (``src/phene_type/render/serif.py``): any ``leg`` or ``arm`` ending on
a line, and any horizontal arm's free end.  No row stood behind that
admission for several site types, and the serif evaluation of 2026-11-23 saw
the consequences -- a foot slab on the digit seven, a serif on the free end of
the G's jaw bar, slabs on the square brackets' arms and on the percent sign's
diagonal.  This probe asks the population, site type by site type, whether a
slab is drawn there, and measures the controls where the answer is known to
be yes, so that a "no" is a reading and not a blind instrument.

The site types, described by structure
--------------------------------------
Each is read on one clean instance; the rule a renderer draws from it must
read the structure, never the character.

* **stem foot** (control): a vertical stroke's end on the baseline --
  ``n``'s left stem, ``H``'s left stem.
* **diagonal foot under an apex** (control): a diagonal descending from a
  meeting with another diagonal -- ``A``'s left foot.
* **horizontal arm's free end** (control): an arm leaving a stem at a corner
  and ending free inside the body -- ``E``'s top arm.
* **diagonal foot under a bar**: a diagonal descending from the end of a
  horizontal bar, with no stem anywhere in the glyph -- ``7``'s foot.
* **lone diagonal ends**: both free ends of a diagonal that meets nothing --
  ``/`` and ``\\`` -- and the free top of the diagonal of ``%``, which meets
  nothing either (its bowls stand clear of it).
* **a delimiter's arm end**: the free end of a horizontal arm leaving a stem
  that spans past both frame lines -- ``[``'s top arm.
* **the jaw of a bowl**: the short upright that ends a bowl's lower arm,
  below its mouth -- ``G``'s jaw.  Read as two quantities: how far ink reaches
  INWARD from the upright at its top (a bar reaches past a slab's wing), and
  how far OUTWARD (a slab across the upright's top reaches past its outer
  flank; a bar alone does not).  Where an inward bar is drawn, its free end
  is a third site: does it widen.

Pre-registration
----------------
``METHOD`` is the pre-registration document: the quantities, the heights
they are read at, and the decision rule, all fixed before the first official
run.  ``EXPECTED`` is the reproduction guard's table over the replication
set (one medoid per style class, addressed by ROLE), filled from the first
run of this code over that set.

    python tools/measure_slab_sites.py --check   # reproduction guard
    python tools/measure_slab_sites.py           # -> slab_sites.json
"""
from __future__ import annotations

import math
import os
import sys
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import probe                                          # noqa: E402
import measure_wide as mw                             # noqa: E402

Run = Tuple[float, float]

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry is measure_wide.WideProfile's, read as exact "
        "scanlines of the flattened outline (h_runs / v_runs).  Every length "
        "is over the frame's own stem: the lowercase stem for n, the cap stem "
        "for every other site.  A face that does not draw the character, or "
        "whose site is not found as described, is absent from that row."),
    "the flare": (
        "A slab is ink a stroke grows at its end.  Each site's FLARE is the "
        "width of the stroke's own ink run AT its end minus its width in its "
        "body, over the stem: 0 for a plain cut, about two wings' reach for "
        "a slab.  For an end on a horizontal line (a foot, a lone diagonal's "
        "ends) the end run is read 0.02 of the frame inside the ink's own "
        "extreme and the body run 0.20 of the frame inside it (0.25 for H, "
        "0.30 x-heights for n), each the run nearest the stroke's own side "
        "named per site; the percent sign's diagonal, whose top need not be "
        "the glyph's (its upper bowl can stand higher), is found as the "
        "rightmost run a quarter of the cap height under the ink top, "
        "followed upward run by overlapping run to where it stops, and read "
        "there.  For a horizontal arm's free end (E's top arm, the "
        "bracket's top arm, a jaw bar) the same is read vertically: the ink "
        "column 0.15 stems inside the arm's tip against the column halfway "
        "between the tip and the stem's flank, the run nearest the arm.  An "
        "arm leaving a stem (E's, its stem read at 0.25 cap; the bracket's, "
        "its stem read at its own mid-height) is found as the height over "
        "the glyph's top quarter where the ink run holding the stem reaches "
        "farthest from it, its tip that run's end; an arm shorter than 0.6 "
        "stems past the flank is no reading."),
    "the jaw": (
        "The bowl's right-hand ink is found at 0.15 of the cap height (the "
        "rightmost run whose centre is right of the glyph's middle) and "
        "followed upward in steps of 0.005 of the cap height along a "
        "vertical 0.3 stems inside its outer edge, until no ink holds that "
        "vertical (the mouth); following the outer flank keeps a device "
        "hanging off an inward bar from reading as the upright.  The jaw "
        "top is the last height it was found at.  The upright's flanks are "
        "its run on that vertical 1.5 stems below the jaw top.  Over the top 0.3 "
        "stems of the jaw, the run overlapping the upright gives the INWARD "
        "reach (upright's inner flank minus the run's inner end) and the "
        "OUTWARD reach (run's outer end minus the upright's outer flank), "
        "each the largest over that band, over the stem.  An inward reach "
        "above 1.5 stems is a BAR, and its free end's flare is read as for "
        "an arm."),
    "the decision rule": (
        "Fixed before the first run.  A site type carries a slab in a class "
        "where that class's median flare (or outward reach) is at least 0.30 "
        "stems; it carries none where the median is under 0.15 stems; "
        "between the two the census is UNRESOLVED and a renderer is not "
        "changed on it.  The probe is VOID for a class unless every control "
        "reads 'slab' in the serif class and 'none' in every sans class."),
    "the rows": (
        "`<site>_flare_over_<stem>` and the jaw's two reaches; all over the "
        "whole population, so the serif / sans contrast is in the row."),
    "the jaw's form (amended 2026-11-23, before its first run)": (
        "Two more readings of the jaw as found above, so that a genome can "
        "select the G's form by its class: `G_jaw_bar_drawn`, 1 where the "
        "inward reach is a BAR by the rule above (over 1.5 stems) and 0 "
        "where it is not, so a class mean is the share of the class's faces "
        "that draw the bar; and `G_jaw_top_over_cap_height`, the jaw top's "
        "height over the cap height from the baseline -- the ink top of the "
        "upright, of its slab where it carries one, of the bar where it "
        "has one.  A class draws the bar-less form when fewer than half its "
        "faces draw the bar."),
    "a shared head's far wing (amended 2026-11-24, after a scratch reading)": (
        "A stem head on the cap line whose node another stroke shares -- the "
        "stroke leaves the stem's own top, centreline from centreline -- has "
        "one free side, away from that stroke.  Its FAR WING is how far ink "
        "reaches past the stem's flank on that free side over the top 0.3 "
        "stems below the stem's ink top (nine heights, from one font unit "
        "under it), over the cap stem; the stem is the run named per site at "
        "the height named per site and its ink top is the top of the "
        "vertical run through its middle.  Sites: the one's stem (rightmost "
        "run at 0.50 cap, free side right: its flag leaves to the left), the "
        "four's stem (rightmost run at 0.60 cap, above the bar; free side "
        "right: its diagonal leaves to the left) and, the mirror control, "
        "N's left stem (leftmost run at 0.50 cap, free side left: its "
        "diagonal leaves to the right).  The decision rule is this probe's "
        "own, unchanged.  Amended after a scratch run of this exact code over "
        "the population, which is stated rather than hidden: no threshold "
        "was chosen from it, the rule is the one fixed above."),
}

LANDED: Tuple[str, ...] = (
    "n_left_foot_flare_over_lc_stem",
    "H_left_foot_flare_over_cap_stem",
    "A_left_foot_flare_over_cap_stem",
    "E_top_arm_end_flare_over_cap_stem",
    "seven_foot_flare_over_cap_stem",
    "slash_foot_flare_over_cap_stem",
    "slash_top_flare_over_cap_stem",
    "backslash_foot_flare_over_cap_stem",
    "backslash_top_flare_over_cap_stem",
    "percent_diagonal_top_flare_over_cap_stem",
    "bracketleft_arm_end_flare_over_cap_stem",
    "G_jaw_inward_reach_over_cap_stem",
    "G_jaw_outward_reach_over_cap_stem",
    "G_jaw_bar_end_flare_over_cap_stem",
    "G_jaw_bar_drawn",
    "G_jaw_top_over_cap_height",
    "one_head_far_wing_over_cap_stem",
    "four_head_far_wing_over_cap_stem",
    "N_left_head_far_wing_over_cap_stem",
)

_NOTES: Dict[str, Tuple[str, str]] = {
    "n_left_foot_flare_over_lc_stem": (
        "n", "a stem's foot on the baseline (control: a serif face slabs it)"),
    "H_left_foot_flare_over_cap_stem": (
        "H", "a cap stem's foot (control)"),
    "A_left_foot_flare_over_cap_stem": (
        "A", "a diagonal's foot under an apex (control)"),
    "E_top_arm_end_flare_over_cap_stem": (
        "E", "a horizontal arm's free end leaving a stem at a corner (control)"),
    "seven_foot_flare_over_cap_stem": (
        "seven", "the foot of a diagonal descending from a horizontal bar, "
                 "with no stem in the glyph"),
    "slash_foot_flare_over_cap_stem": (
        "slash", "the lower free end of a lone diagonal"),
    "slash_top_flare_over_cap_stem": (
        "slash", "the upper free end of a lone diagonal"),
    "backslash_foot_flare_over_cap_stem": (
        "backslash", "the lower free end of a lone diagonal"),
    "backslash_top_flare_over_cap_stem": (
        "backslash", "the upper free end of a lone diagonal"),
    "percent_diagonal_top_flare_over_cap_stem": (
        "percent", "the upper free end of a diagonal that meets nothing"),
    "bracketleft_arm_end_flare_over_cap_stem": (
        "bracketleft", "the free end of an arm leaving a stem that spans "
                       "past both frame lines"),
    "G_jaw_inward_reach_over_cap_stem": (
        "G", "how far ink reaches inward from the top of the upright that "
             "ends a bowl's lower arm"),
    "G_jaw_outward_reach_over_cap_stem": (
        "G", "how far ink reaches outward past that upright's outer flank "
             "at its top: a slab across it"),
    "G_jaw_bar_end_flare_over_cap_stem": (
        "G", "where an inward bar is drawn, its free end's flare"),
    "one_head_far_wing_over_cap_stem": (
        "one", "ink past the stem's right flank at its cap-line head, which "
               "the flag shares from the left"),
    "four_head_far_wing_over_cap_stem": (
        "four", "ink past the stem's right flank at its cap-line head, which "
                "the diagonal shares from the left"),
    "N_left_head_far_wing_over_cap_stem": (
        "N", "ink past the left stem's left flank at its cap-line head, which "
             "the diagonal shares from the right (the mirror control)"),
}

DOMAINS: Dict[str, Dict[str, object]] = {
    measure: {"axis": "none", "cross_subject": False, "domain": "length",
              "space": "ink",
              "reference": ("lowercase stem" if measure.endswith("lc_stem")
                            else "cap stem"),
              "subject": subject, "note": note}
    for measure, (subject, note) in _NOTES.items()
}
DOMAINS["G_jaw_bar_drawn"] = {
    "axis": "none", "cross_subject": False, "domain": "ratio", "space": "ink",
    "reference": "1 where the face draws an inward bar, 0 where it does not",
    "subject": "G",
    "note": "whether the jaw's inward reach is a bar (over 1.5 cap stems); "
            "a class mean is the share of its faces that draw one"}
DOMAINS["G_jaw_top_over_cap_height"] = {
    "axis": "v", "cross_subject": False, "domain": "v-position",
    "space": "ink", "reference": "cap height", "subject": "G",
    "note": "the ink top of the upright that ends a bowl's lower arm"}

#: the reproduction guard's table, filled from the first run over the
#: replication set (see the module docstring).
EXPECTED: Dict[str, Dict[str, float]] = {'G_jaw_bar_drawn': {'geometric-representative': 1.0,
                     'grotesque-representative': 1.0,
                     'humanist-representative': 0.0,
                     'serif-representative': 0.0},
 'G_jaw_top_over_cap_height': {'geometric-representative': 0.53,
                               'grotesque-representative': 0.5,
                               'humanist-representative': 0.48,
                               'serif-representative': 0.475},
 'A_left_foot_flare_over_cap_stem': {'geometric-representative': 0.0041,
                                     'grotesque-representative': 0.0223,
                                     'humanist-representative': 0.005,
                                     'serif-representative': 1.787},
 'E_top_arm_end_flare_over_cap_stem': {'geometric-representative': 0.0,
                                       'grotesque-representative': 0.0,
                                       'humanist-representative': 0.0,
                                       'serif-representative': 1.1961},
 'G_jaw_bar_end_flare_over_cap_stem': {'geometric-representative': 0.0,
                                       'grotesque-representative': 0.0},
 'G_jaw_inward_reach_over_cap_stem': {'geometric-representative': 3.1725,
                                      'grotesque-representative': 1.9499,
                                      'humanist-representative': 1.366,
                                      'serif-representative': 1.0588},
 'G_jaw_outward_reach_over_cap_stem': {'geometric-representative': 0.0,
                                       'grotesque-representative': 0.0531,
                                       'humanist-representative': 0.0,
                                       'serif-representative': 0.6645},
 'N_left_head_far_wing_over_cap_stem': {'geometric-representative': 0.0,
                                        'grotesque-representative': 0.0,
                                        'humanist-representative': 0.0,
                                        'serif-representative': 0.9019},
 'one_head_far_wing_over_cap_stem': {'geometric-representative': 0.0,
                                     'grotesque-representative': 0.0,
                                     'humanist-representative': 0.0,
                                     'serif-representative': 0.0194},
 'four_head_far_wing_over_cap_stem': {'geometric-representative': 0.0,
                                      'grotesque-representative': 0.0,
                                      'humanist-representative': 0.0,
                                      'serif-representative': 0.0},
 'H_left_foot_flare_over_cap_stem': {'geometric-representative': 0.0,
                                     'grotesque-representative': 0.0,
                                     'humanist-representative': 0.0,
                                     'serif-representative': 1.9305},
 'backslash_foot_flare_over_cap_stem': {'geometric-representative': 0.0,
                                        'grotesque-representative': 0.0,
                                        'humanist-representative': -0.043,
                                        'serif-representative': 0.0},
 'backslash_top_flare_over_cap_stem': {'geometric-representative': 0.0,
                                       'grotesque-representative': 0.0,
                                       'humanist-representative': -0.042,
                                       'serif-representative': 0.0},
 'bracketleft_arm_end_flare_over_cap_stem': {'geometric-representative': 0.0,
                                             'grotesque-representative': 0.0,
                                             'humanist-representative': -0.0174,
                                             'serif-representative': -0.0215},
 'n_left_foot_flare_over_lc_stem': {'geometric-representative': 0.0,
                                    'grotesque-representative': 0.0,
                                    'humanist-representative': 0.0,
                                    'serif-representative': 1.7222},
 'percent_diagonal_top_flare_over_cap_stem': {'geometric-representative': 0.0,
                                              'grotesque-representative': 0.0,
                                              'humanist-representative': -0.0003,
                                              'serif-representative': -0.2463},
 'seven_foot_flare_over_cap_stem': {'geometric-representative': 0.0102,
                                    'grotesque-representative': 0.0022,
                                    'humanist-representative': -0.022,
                                    'serif-representative': 0.1134},
 'slash_foot_flare_over_cap_stem': {'geometric-representative': 0.0,
                                    'grotesque-representative': 0.0,
                                    'humanist-representative': -0.0465,
                                    'serif-representative': 0.0},
 'slash_top_flare_over_cap_stem': {'geometric-representative': 0.0,
                                   'grotesque-representative': 0.0,
                                   'humanist-representative': -0.042,
                                   'serif-representative': 0.0}}

#: the flare's two heights, as fractions of the frame inside the ink extreme
END_AT, BODY_AT = 0.02, 0.20
#: the decision rule's two bars, in stems (METHOD)
SLAB, NONE = 0.30, 0.15
#: an inward reach over this many stems is a BAR (METHOD, "the jaw")
BAR = 1.5
#: the jaw's form readings, which the slab decision rule does not read
FORM_ROWS = ("G_jaw_bar_drawn", "G_jaw_top_over_cap_height")


def _nearest(runs: List[Run], x: float) -> Optional[Run]:
    if not runs:
        return None
    return min(runs, key=lambda r: 0.0 if r[0] <= x <= r[1]
               else min(abs(r[0] - x), abs(r[1] - x)))


def _pick(runs: List[Run], side: str) -> Optional[Run]:
    if not runs:
        return None
    if side == "left":
        return min(runs, key=lambda r: r[0])
    if side == "right":
        return max(runs, key=lambda r: r[1])
    return max(runs, key=lambda r: r[1] - r[0])


def foot_flare(g, frame: float, stem: float, side: str, *, end: str = "bottom",
               body_at: float = BODY_AT) -> Optional[float]:
    """An end on a horizontal line: end run minus body run, over the stem."""
    x0, y0, x1, y1 = g.bounds
    sign = 1.0 if end == "bottom" else -1.0
    extreme = y0 if end == "bottom" else y1
    body = _pick(g.h_runs(extreme + sign * body_at * frame), side)
    if body is None:
        return None
    tip = _nearest(g.h_runs(extreme + sign * END_AT * frame),
                   0.5 * (body[0] + body[1]))
    if tip is None:
        return None
    return ((tip[1] - tip[0]) - (body[1] - body[0])) / stem


def arm_flare(g, stem: float, flank: float, tip: float, y_arm: float
              ) -> Optional[float]:
    """A horizontal arm's free end: end column minus body column, over the
    stem.  ``flank`` is the stem's flank the arm leaves, ``tip`` its free
    end's x, ``y_arm`` a height inside the arm."""
    inward = 1.0 if tip > flank else -1.0
    end_x = tip - inward * 0.15 * stem
    mid_x = 0.5 * (flank + tip)
    end = _nearest(g.v_runs(end_x), y_arm)
    mid = _nearest(g.v_runs(mid_x), y_arm)
    if end is None or mid is None or not (mid[0] <= y_arm <= mid[1]):
        return None
    return ((end[1] - end[0]) - (mid[1] - mid[0])) / stem


def top_arm_flare(g, stem: float, frame_mid: float) -> Optional[float]:
    """The top arm of a glyph whose stem is its leftmost ink (E, [).

    The arm's height is where the ink run holding the stem reaches farthest
    right over the glyph's top quarter; its tip is that run's right end."""
    x0, y0, x1, y1 = g.bounds
    stem_run = _pick(g.h_runs(frame_mid), "left")
    if stem_run is None:
        return None
    best: Optional[Tuple[float, float]] = None
    steps = 60
    for k in range(steps + 1):
        y = y1 - 0.25 * (y1 - y0) * k / steps
        for r in g.h_runs(y):
            if r[0] <= stem_run[1] and r[1] >= stem_run[0]:
                if best is None or r[1] > best[0] + 1e-6:
                    best = (r[1], y)
    if best is None:
        return None
    tip, y_arm = best
    if tip - stem_run[1] < 0.6 * stem:
        return None
    return arm_flare(g, stem, stem_run[1], tip, y_arm)


def diagonal_top_flare(g, cap: float, stem: float) -> Optional[float]:
    """The upper free end of a diagonal standing right of its glyph's other
    ink (the percent sign's): found as the rightmost run a quarter of the
    cap height under the ink top and followed upward, run overlapping run,
    to where it stops; then read as an end on a horizontal line, 0.02 and
    0.20 of the cap height under that end."""
    x0, y0, x1, y1 = g.bounds
    run = _pick(g.h_runs(y1 - 0.25 * cap), "right")
    if run is None:
        return None
    y, top = y1 - 0.25 * cap, None
    while y < y1 + 1.0:
        nxt = [r for r in g.h_runs(y) if r[0] <= run[1] and r[1] >= run[0]]
        if not nxt:
            break
        run, top = max(nxt, key=lambda r: r[1]), y
        y += 0.005 * cap
    if top is None:
        return None
    body = _nearest(g.h_runs(top - BODY_AT * cap), 0.5 * (run[0] + run[1]))
    tip = _nearest(g.h_runs(top - END_AT * cap), 0.5 * (run[0] + run[1]))
    if body is None or tip is None:
        return None
    return ((tip[1] - tip[0]) - (body[1] - body[0])) / stem


def jaw(g, cap: float, stem: float) -> Dict[str, float]:
    """The jaw's inward and outward reach, and a bar's end flare (METHOD)."""
    x0, y0, x1, y1 = g.bounds
    middle = 0.5 * (x0 + x1)

    def right_run(y):
        runs = [r for r in g.h_runs(y) if 0.5 * (r[0] + r[1]) > middle]
        return max(runs, key=lambda r: r[1]) if runs else None

    def holding(y, x):
        return next((r for r in g.h_runs(y) if r[0] <= x <= r[1]), None)

    y = 0.15 * cap
    start = right_run(y)
    if start is None:
        return {}
    # followed up its OUTER flank: a point a third of a stem inside the
    # bowl's right-hand ink, so a device hanging off an inward bar is not
    # mistaken for the upright going on
    probe_x = start[1] - 0.3 * stem
    top = y
    while y < 0.85 * cap:
        y += 0.005 * cap
        if holding(y, probe_x) is None:
            break
        top = y
    else:
        return {}
    upright = holding(top - 1.5 * stem, probe_x)
    if upright is None:
        return {}
    inward = outward = -math.inf
    best: Optional[Run] = None
    steps = 8
    for k in range(steps + 1):
        yy = top - 0.3 * stem * k / steps
        for r in g.h_runs(yy):
            if r[1] >= upright[0] and r[0] <= upright[1]:
                if upright[0] - r[0] > inward:
                    inward, best = upright[0] - r[0], r
                outward = max(outward, r[1] - upright[1])
    if not math.isfinite(inward):
        return {}
    out = {"G_jaw_inward_reach_over_cap_stem": inward / stem,
           "G_jaw_outward_reach_over_cap_stem": outward / stem,
           "G_jaw_bar_drawn": 1.0 if inward > BAR * stem else 0.0,
           "G_jaw_top_over_cap_height": top / cap}
    if inward > BAR * stem and best is not None:
        flare = arm_flare(g, stem, upright[0], best[0], top - 0.25 * stem)
        if flare is not None:
            out["G_jaw_bar_end_flare_over_cap_stem"] = flare
    return out


def head_far_wing(g, stem: float, y_mid: float, side: str
                  ) -> Optional[float]:
    """A shared cap-line head's free wing (METHOD, "a shared head's far
    wing"): the stem is the ``side``-most run at ``y_mid``, its ink top the
    top of the vertical run through its middle, and the wing the farthest
    ink past its ``side`` flank over the top 0.3 stems, over the stem."""
    runs = g.h_runs(y_mid)
    if not runs:
        return None
    stem_run = (min(runs, key=lambda r: r[0]) if side == "left"
                else max(runs, key=lambda r: r[1]))
    middle = 0.5 * (stem_run[0] + stem_run[1])
    column = [r for r in g.v_runs(middle) if r[0] <= y_mid <= r[1]]
    if not column:
        return None
    top = column[0][1]
    best = -math.inf
    steps = 8
    for k in range(steps + 1):
        y = top - 1.0 - 0.3 * stem * k / steps
        for r in g.h_runs(y):
            if r[1] >= stem_run[0] and r[0] <= stem_run[1]:
                reach = (r[1] - stem_run[1] if side == "right"
                         else stem_run[0] - r[0])
                best = max(best, reach)
    return best / stem if math.isfinite(best) else None


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    lcs, caps = profile.lc_stem, profile.cap_stem
    cap, xh = profile.cap, profile.xh
    if not (lcs and caps and cap and xh):
        return out

    def put(key, value):
        if value is not None and math.isfinite(value):
            out[key] = round(float(value), 6)

    def g(ch):
        geom = profile.g(ch)
        return geom if geom is not None and geom.bounds is not None else None

    if g("n"):
        put("n_left_foot_flare_over_lc_stem",
            foot_flare(g("n"), xh, lcs, "left", body_at=0.30))
    if g("H"):
        put("H_left_foot_flare_over_cap_stem",
            foot_flare(g("H"), cap, caps, "left", body_at=0.25))
    if g("A"):
        put("A_left_foot_flare_over_cap_stem",
            foot_flare(g("A"), cap, caps, "left"))
    if g("E"):
        put("E_top_arm_end_flare_over_cap_stem",
            top_arm_flare(g("E"), caps, 0.25 * cap))
    if g("7"):
        put("seven_foot_flare_over_cap_stem",
            foot_flare(g("7"), cap, caps, "widest"))
    for ch, name in (("/", "slash"), ("\\", "backslash")):
        if g(ch):
            put(f"{name}_foot_flare_over_cap_stem",
                foot_flare(g(ch), cap, caps, "widest", end="bottom"))
            put(f"{name}_top_flare_over_cap_stem",
                foot_flare(g(ch), cap, caps, "widest", end="top"))
    if g("%"):
        put("percent_diagonal_top_flare_over_cap_stem",
            diagonal_top_flare(g("%"), cap, caps))
    if g("["):
        geom = g("[")
        put("bracketleft_arm_end_flare_over_cap_stem",
            top_arm_flare(geom, caps, 0.5 * (geom.bounds[1] + geom.bounds[3])))
    if g("G"):
        for key, value in jaw(g("G"), cap, caps).items():
            put(key, value)
    for ch, name, at, side in (("1", "one_head", 0.50, "right"),
                               ("4", "four_head", 0.60, "right"),
                               ("N", "N_left_head", 0.50, "left")):
        if g(ch):
            put(f"{name}_far_wing_over_cap_stem",
                head_far_wing(g(ch), caps, at * cap, side))
    return out


def decide(values: List[float]) -> str:
    """The decision rule (METHOD) over one class's readings."""
    if not values:
        return "no reading"
    values = sorted(values)
    n = len(values)
    median = (values[n // 2] if n % 2
              else 0.5 * (values[n // 2 - 1] + values[n // 2]))
    if median >= SLAB:
        return "slab"
    if median < NONE:
        return "none"
    return "UNRESOLVED"


class SlabSites(probe.Probe):
    """Which structural sites a serif face finishes with a slab."""

    module = "measure_slab_sites"
    batch = "slab-sites"
    out = "slab_sites.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("whether a serif face slabs a stroke end, site type by site "
                  "type, read as the ink an end grows over the stroke's body, "
                  "in stems, with stem feet, A's foot and E's arm as controls")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {label:26s} {klass:15s} {len(row)} reading(s)", flush=True)

    def official_run(self, **kw):
        blob = super().official_run(**kw)
        census: Dict[str, Dict[str, object]] = {}
        classes = blob["classes"]
        for measure in LANDED:
            if measure in FORM_ROWS:
                continue                # a form reading, not a flare
            census[measure] = {}
            for klass in sorted(set(classes.values())):
                vals = [row[measure] for label, row in blob["fonts"].items()
                        if classes[label] == klass and measure in row]
                census[measure][klass] = {"n": len(vals), "reading": decide(vals)}
        blob["census"] = census
        for measure, cells in census.items():
            print(f"  {measure:44s} " + "  ".join(
                f"{k} {v['reading']} ({v['n']})" for k, v in cells.items()))
        return blob


PROBE = SlabSites()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
