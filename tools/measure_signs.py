#!/usr/bin/env python3
"""Official probe: the number sign and the percent sign.

What this probe is for
----------------------
Two more characters of the printable-ASCII set are built from parts the
corpus already draws: the number sign is two leaning uprights crossed by two
bars, and the percent sign is two rings and a diagonal.  The batch's plan
(2026-09-16) asked for their rings and lines to be tied by symmetry, and
``docs/PLAN.md``'s standing rule is that no character ships with an unmeasured value -- so
every magnitude the two descriptions need is measured here, over the same
72-face bound population every other probe reads, before either is written.
The one structural question the descriptions turn on is answered here too:
both marks are drawn about the frame's own centre (their ink centres read
0.49 of cap over the 72 faces, and their ink runs from the baseline to the
cap line), which is what lets a description generate the second upright,
the second bar and the second ring by point symmetry about ``centre``.

What is measured, and why each row exists
-----------------------------------------
* **the number sign's box**: ``numbersign_ink_width_over_cap_height`` and
  ``numbersign_top_``/``_foot_over_cap_height``.
* **its uprights**: where the LEFT upright's centre stands across the ink
  width near the top and near the foot
  (``numbersign_upright_top_h_``/``_foot_h_over_ink_width``), which is the
  lean; the right upright is the left one turned about the centre, and
  ``numbersign_upright_gap_over_ink_width`` (the two centres' distance at
  those same stations) is the evidence that the turn lands it where the
  population draws it.
* **its bars**: the upper bar's centreline height
  (``numbersign_upper_bar_v_over_cap_height``), which the description
  places; the lower bar's (``numbersign_lower_bar_v_over_cap_height``) is
  the evidence for its being the upper bar turned about the centre.
* **its evidence rows**: ``numbersign_bar_over_upright_thickness_ratio``
  (the bars take the crossbar role's weight law), ``numbersign_centre_v_over_
  cap_height`` (the ink centre, against the frame's 0.5) and
  ``numbersign_point_symmetry_defect`` (1 - IoU of the mark and itself
  turned 180 degrees about its ink centre).  Nothing consumes them.
* **the percent sign's box**: ``percent_ink_width_over_cap_height`` and
  ``percent_top_``/``_foot_over_cap_height``.
* **its two rings**: each ring's four centreline extremes
  (``percent_upper_ring_left_h_``/``_right_h_over_ink_width``,
  ``percent_upper_ring_top_v_``/``_bottom_v_over_cap_height``, and the same
  four for ``percent_lower_ring_``) -- the ``box:`` a ``ring`` edge is drawn
  to, read on the CENTRELINE because that is what a ring's box states
  (DESCRIPTION-SPEC §3.2), and placed and sized from the percent sign's own
  readings, never from the 8's.  The lower ring is measured in its own
  right rather than generated: a ring's box has no image under a
  ``symmetry:``, so the description states both.
* **its diagonal**: both ends' centreline positions
  (``percent_diagonal_top_h_``/``_foot_h_over_ink_width``) and the ink top
  and bottom (``percent_diagonal_top_v_``/``_foot_v_over_cap_height``).
* **its evidence rows**: ``percent_ring_wall_over_lc_stem`` (the rings'
  stroke against the lowercase stem: the bowl role's weight law is what
  draws them), ``percent_centre_v_over_cap_height`` and
  ``percent_point_symmetry_defect``, the population's own answer to whether
  the lower half is the upper half turned, consumed by nothing.

Pre-registration
----------------
``METHOD`` is the pre-registration document, written before the official
run; ``DOMAINS`` types every landed row and ``EXPECTED`` is the
reproduction guard's table over the replication set (one medoid per style
class, addressed by ROLE and never by face name).

    python tools/measure_signs.py --check   # reproduction guard
    python tools/measure_signs.py           # -> signs.json

The rows this probe produces reach ``verdicts.json`` through
``tools/regenerate_evidence.py``, which regenerates that artifact whole from
every probe's ``official_run()``.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import probe                                          # noqa: E402
import measure_wide as mw                             # noqa: E402

ROOT, WIDE, REFDATA = probe.ROOT, probe.WIDE, probe.REFDATA

#: the characters measured here.
CH: Dict[str, str] = {"numbersign": "#", "percent": "%"}

#: where along the number sign's own ink height its uprights are read, as
#: fractions of the height from the ink bottom: above the upper bar and
#: below the lower bar, and symmetric about the middle so that the two
#: readings are one turn's two images.
UPRIGHT_LOW, UPRIGHT_HIGH = 0.03, 0.97

#: a horizontal scanline reading a single run longer than this fraction of
#: the number sign's ink width is inside a bar; the bars are the two
#: intervals of height where that holds.
BAR_MIN_SPAN = 0.6

#: how many scanlines the bar search takes across the ink height.
BAR_STEPS = 240

#: where the percent sign's diagonal ends are read, as fractions of its ink
#: height from the ink bottom.
DIAGONAL_LOW, DIAGONAL_HIGH = 0.05, 0.95

#: a contour whose box is narrower and shorter than this fraction of the
#: mark's own box is a ring or its counter, not the diagonal.
RING_MAX_EXTENT = 0.6

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry is measure_wide.WideProfile's: the ink bounding "
        "box comes from the ORIGINAL outline (a BoundsPen on the uncleaned "
        "glyph) and the scanlines and flattened contours run from the same "
        "cached geometry every other probe reads.  Every quantity is a "
        "within-font ratio -- a length over the face's own cap height or "
        "lowercase stem, a position over the mark's own ink width, or a "
        "ratio of two of this module's own lengths.  Vertical positions are "
        "font-unit heights above the BASELINE over cap height, signed.  A "
        "face that does not draw a character, or draws it with an empty "
        "outline, is absent from that row's n."),
    "boxes": (
        "`<mark>_ink_width_over_cap_height` is the ink box's width over cap "
        "height; `<mark>_top_over_cap_height` and `_foot_` are the ink box's "
        "top and bottom over cap height; `<mark>_centre_v_over_cap_height` "
        "is the box's own v centre over cap."),
    "the number sign's uprights": (
        "horizontal scanlines at 0.03 and 0.97 of the ink height above the "
        "ink bottom; a cut that reads exactly two ink runs gives the two "
        "uprights, and the LEFT run's midpoint over the ink width from the "
        "left edge is `numbersign_upright_foot_h_` / "
        "`numbersign_upright_top_h_over_ink_width`.  "
        "`numbersign_upright_gap_over_ink_width` is the right midpoint minus "
        "the left, averaged over the two stations.  A cut reading other than "
        "two runs lands that station's readings only."),
    "the number sign's bars": (
        "240 horizontal scanlines across the ink height; a scanline that "
        "reads exactly one run longer than 0.6 of the ink width is inside a "
        "bar (the uprights lean, so a column through the centre is not a "
        "safe place to read them: on 21 of 72 faces an upright piece merges "
        "with a bar there).  The scanlines that qualify fall into runs of "
        "consecutive heights, and exactly two such runs give "
        "`numbersign_lower_bar_v_` and `_upper_bar_v_over_cap_height` as "
        "their midpoints over cap.  `numbersign_bar_over_upright_thickness_"
        "ratio` is the two bars' mean height over the mean horizontal chord "
        "of the two upright runs at 0.5 of the ink height -- a chord, not a "
        "perpendicular thickness, because both are read the same way and "
        "only their ratio is published."),
    "the percent sign's rings": (
        "the flattened contours whose box is narrower AND shorter than 0.6 "
        "of the mark's own box and whose box centre lies left of and above "
        "the mark's centre are the upper ring and its counter, and those "
        "right of and below it the lower ring and its counter; the union of "
        "each set's boxes is that ring's outer box.  Through a ring box's "
        "centre a horizontal scanline gives the ring's left and right walls "
        "(the first and last runs inside the box) and a vertical scanline "
        "its bottom and top walls likewise; `percent_<ring>_ring_left_h_` / "
        "`_right_h_over_ink_width` are the left and right walls' midpoints "
        "over the ink width from the left edge, `percent_<ring>_ring_top_v_` "
        "/ `_bottom_v_over_cap_height` the top and bottom walls' midpoints "
        "over cap.  `percent_ring_wall_over_lc_stem` is the upper ring's "
        "left wall run's width over the lowercase stem.  A face whose ring "
        "is joined to the diagonal in one contour lands no reading for that "
        "ring: it has no box of its own to read."),
    "the percent sign's diagonal": (
        "at 0.95 of the ink height the RIGHTMOST horizontal run whose "
        "midpoint lies right of the mark's centre is the diagonal's upper "
        "end (the upper ring stands to the left; a face whose diagonal stops "
        "below that height lands no reading); "
        "`percent_diagonal_top_h_over_ink_width` is its midpoint over the "
        "ink width, and `percent_diagonal_top_v_over_cap_height` the top of "
        "the highest vertical run on the column through that midpoint.  At "
        "0.05 the LEFTMOST run whose midpoint lies left of the centre is "
        "the lower end (the lower ring stands to "
        "the right): `percent_diagonal_foot_h_over_ink_width` and "
        "`percent_diagonal_foot_v_over_cap_height` likewise, the bottom of "
        "the lowest run."),
    "the symmetries": (
        "`<mark>_point_symmetry_defect` is measure_wide.symmetry_defect's "
        "`point` reading: 1 - IoU of the mark and its own image turned 180 "
        "degrees about its ink-box centre, over 240 scanlines."),
    "refusal": (
        "PRE-REGISTERED: a row whose reading the population does not settle "
        "-- fewer than the analyser's minimum n, or a verdict the kind its "
        "consumer needs cannot take -- holds its character back.  The "
        "character is not shipped on a value nothing measured."),
    "verdicts": (
        "tools/analyze_wide.py::analyse, run unmodified at the probe base's "
        "defaults: grain 'class', the tolerance ladder by domain."),
}

#: the rows this probe lands, in the order it reports them.
LANDED: Tuple[str, ...] = (
    "numbersign_ink_width_over_cap_height",
    "numbersign_top_over_cap_height",
    "numbersign_foot_over_cap_height",
    "numbersign_upright_top_h_over_ink_width",
    "numbersign_upright_foot_h_over_ink_width",
    "numbersign_upright_gap_over_ink_width",
    "numbersign_upper_bar_v_over_cap_height",
    "numbersign_lower_bar_v_over_cap_height",
    "numbersign_bar_over_upright_thickness_ratio",
    "numbersign_centre_v_over_cap_height",
    "numbersign_point_symmetry_defect",
    "percent_ink_width_over_cap_height",
    "percent_top_over_cap_height",
    "percent_foot_over_cap_height",
    "percent_upper_ring_left_h_over_ink_width",
    "percent_upper_ring_right_h_over_ink_width",
    "percent_upper_ring_top_v_over_cap_height",
    "percent_upper_ring_bottom_v_over_cap_height",
    "percent_lower_ring_left_h_over_ink_width",
    "percent_lower_ring_right_h_over_ink_width",
    "percent_lower_ring_top_v_over_cap_height",
    "percent_lower_ring_bottom_v_over_cap_height",
    "percent_diagonal_top_h_over_ink_width",
    "percent_diagonal_top_v_over_cap_height",
    "percent_diagonal_foot_h_over_ink_width",
    "percent_diagonal_foot_v_over_cap_height",
    "percent_ring_wall_over_lc_stem",
    "percent_centre_v_over_cap_height",
    "percent_point_symmetry_defect",
)

#: `(domain, space, axis, reference, note)` per landed row.
_TYPING: Dict[str, Tuple[str, str, str, str, str]] = {
    "numbersign_ink_width_over_cap_height": (
        "ink-width", "ink", "h", "cap height", "the number sign's ink width"),
    "numbersign_top_over_cap_height": (
        "v-position", "ink", "v", "cap height", "the number sign's ink top"),
    "numbersign_foot_over_cap_height": (
        "v-position", "ink", "v", "cap height", "the number sign's ink bottom"),
    "numbersign_upright_top_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width",
        "the left upright's centre near the top, 0.97 of the ink height up"),
    "numbersign_upright_foot_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width",
        "the left upright's centre near the foot, 0.03 of the ink height up"),
    "numbersign_upright_gap_over_ink_width": (
        "h-position", "ink", "h", "own ink width",
        "the two uprights' centres apart: the evidence that the right one "
        "is the left one turned about the centre; consumed by nothing"),
    "numbersign_upper_bar_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the upper bar's centreline height"),
    "numbersign_lower_bar_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the lower bar's centreline height: the evidence that it is the "
        "upper bar turned about the centre; consumed by nothing"),
    "numbersign_bar_over_upright_thickness_ratio": (
        "ratio", "ink", "none", "its own upright chord",
        "the bars' thickness over the uprights' horizontal chord; the "
        "answer to the crossbar role's weight law, consumed by nothing"),
    "numbersign_centre_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the number sign's ink centre against the frame's own 0.5: the "
        "evidence for `about: centre`; consumed by nothing"),
    "numbersign_point_symmetry_defect": (
        "area-defect", "ink", "none", "none (a bounded residual)",
        "1 - IoU of the number sign and itself turned 180 degrees about "
        "its ink centre: the evidence for `symmetry: point`"),
    "percent_ink_width_over_cap_height": (
        "ink-width", "ink", "h", "cap height", "the percent sign's ink width"),
    "percent_top_over_cap_height": (
        "v-position", "ink", "v", "cap height", "the percent sign's ink top"),
    "percent_foot_over_cap_height": (
        "v-position", "ink", "v", "cap height", "the percent sign's ink bottom"),
    "percent_upper_ring_left_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width",
        "the upper ring's left wall on the centreline"),
    "percent_upper_ring_right_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width",
        "the upper ring's right wall on the centreline"),
    "percent_upper_ring_top_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the upper ring's top wall on the centreline"),
    "percent_upper_ring_bottom_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the upper ring's bottom wall on the centreline"),
    "percent_lower_ring_left_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width",
        "the lower ring's left wall on the centreline"),
    "percent_lower_ring_right_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width",
        "the lower ring's right wall on the centreline"),
    "percent_lower_ring_top_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the lower ring's top wall on the centreline"),
    "percent_lower_ring_bottom_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the lower ring's bottom wall on the centreline"),
    "percent_diagonal_top_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width",
        "the diagonal's upper end on the centreline, 0.95 of the ink height up"),
    "percent_diagonal_top_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the diagonal's ink top"),
    "percent_diagonal_foot_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width",
        "the diagonal's lower end on the centreline, 0.05 of the ink height up"),
    "percent_diagonal_foot_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the diagonal's ink bottom"),
    "percent_ring_wall_over_lc_stem": (
        "ratio", "ink", "none", "the lowercase stem",
        "the upper ring's left wall over the lowercase stem: the answer to "
        "the bowl role's weight law drawing the rings, consumed by nothing"),
    "percent_centre_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the percent sign's ink centre against the frame's own 0.5: the "
        "evidence for `about: centre`; consumed by nothing"),
    "percent_point_symmetry_defect": (
        "area-defect", "ink", "none", "none (a bounded residual)",
        "1 - IoU of the percent sign and itself turned 180 degrees about "
        "its ink centre: the evidence for `symmetry: point`"),
}

DOMAINS: Dict[str, Dict[str, object]] = {
    name: {
        "axis": axis,
        "cross_subject": False,
        "domain": domain,
        "note": note,
        "reference": reference,
        "space": space,
        "subject": name.split("_", 1)[0],
    }
    for name, (domain, space, axis, reference, note) in _TYPING.items()
}

#: the reproduction guard's table: this module's own `measure_face` over the
#: replication set, addressed by ROLE.  Filled from the first run of this
#: code over that set; it can only change if this code changes, or if the
#: population's own selection rule answers differently.
EXPECTED: Dict[str, Dict[str, float]] = {'numbersign_bar_over_upright_thickness_ratio': {'geometric-representative': 1.005128,
                                                 'grotesque-representative': 1.003988,
                                                 'humanist-representative': 0.893594,
                                                 'serif-representative': 1.597917},
 'numbersign_centre_v_over_cap_height': {'geometric-representative': 0.460725,
                                         'grotesque-representative': 0.5,
                                         'humanist-representative': 0.5,
                                         'serif-representative': 0.485075},
 'numbersign_foot_over_cap_height': {'geometric-representative': 0.037764,
                                     'grotesque-representative': 0.0,
                                     'humanist-representative': 0.0,
                                     'serif-representative': 0.0},
 'numbersign_ink_width_over_cap_height': {'geometric-representative': 0.741692,
                                          'grotesque-representative': 0.82349,
                                          'humanist-representative': 0.733389,
                                          'serif-representative': 0.710448},
 'numbersign_lower_bar_v_over_cap_height': {'geometric-representative': 0.302115,
                                            'grotesque-representative': 0.325,
                                            'humanist-representative': 0.341667,
                                            'serif-representative': 0.329447},
 'numbersign_point_symmetry_defect': {'geometric-representative': 0.009821,
                                      'grotesque-representative': 0.025643,
                                      'humanist-representative': 0.141668,
                                      'serif-representative': 0.060765},
 'numbersign_top_over_cap_height': {'geometric-representative': 0.883686,
                                    'grotesque-representative': 1.0,
                                    'humanist-representative': 1.0,
                                    'serif-representative': 0.970149},
 'numbersign_upper_bar_v_over_cap_height': {'geometric-representative': 0.619335,
                                            'grotesque-representative': 0.672917,
                                            'humanist-representative': 0.658333,
                                            'serif-representative': 0.646766},
 'numbersign_upright_foot_h_over_ink_width': {'geometric-representative': 0.24002,
                                              'grotesque-representative': 0.193822,
                                              'humanist-representative': 0.181987,
                                              'serif-representative': 0.186975},
 'numbersign_upright_gap_over_ink_width': {'geometric-representative': 0.368635,
                                           'grotesque-representative': 0.42665,
                                           'humanist-representative': 0.375599,
                                           'serif-representative': 0.430672},
 'numbersign_upright_top_h_over_ink_width': {'geometric-representative': 0.391106,
                                             'grotesque-representative': 0.38075,
                                             'humanist-representative': 0.426842,
                                             'serif-representative': 0.384454},
 'percent_centre_v_over_cap_height': {'geometric-representative': 0.496979,
                                      'grotesque-representative': 0.498322,
                                      'humanist-representative': 0.498953,
                                      'serif-representative': 0.48806},
 'percent_diagonal_foot_h_over_ink_width': {'geometric-representative': 0.227924,
                                            'grotesque-representative': 0.188002,
                                            'humanist-representative': 0.153554,
                                            'serif-representative': 0.244057},
 'percent_diagonal_foot_v_over_cap_height': {'geometric-representative': -0.018127,
                                             'grotesque-representative': 0.0,
                                             'humanist-representative': 0.0,
                                             'serif-representative': -0.036268},
 'percent_diagonal_top_h_over_ink_width': {'geometric-representative': 0.770762,
                                           'grotesque-representative': 0.803335,
                                           'humanist-representative': 0.842684,
                                           'serif-representative': 0.7623},
 'percent_diagonal_top_v_over_cap_height': {'geometric-representative': 1.012085,
                                            'grotesque-representative': 1.0,
                                            'humanist-representative': 1.0,
                                            'serif-representative': 0.992494},
 'percent_foot_over_cap_height': {'geometric-representative': -0.018127,
                                  'grotesque-representative': -0.019463,
                                  'humanist-representative': -0.011863,
                                  'serif-representative': -0.038806},
 'percent_ink_width_over_cap_height': {'geometric-representative': 1.149547,
                                       'grotesque-representative': 1.04094,
                                       'humanist-representative': 0.995813,
                                       'serif-representative': 1.28209},
 'percent_lower_ring_bottom_v_over_cap_height': {'geometric-representative': 0.030967,
                                                 'grotesque-representative': 0.0245,
                                                 'humanist-representative': 0.029311},
 'percent_lower_ring_left_h_over_ink_width': {'geometric-representative': 0.645863,
                                              'grotesque-representative': 0.672792,
                                              'humanist-representative': 0.60442},
 'percent_lower_ring_right_h_over_ink_width': {'geometric-representative': 0.959262,
                                               'grotesque-representative': 0.950677,
                                               'humanist-representative': 0.951641},
 'percent_lower_ring_top_v_over_cap_height': {'geometric-representative': 0.516616,
                                              'grotesque-representative': 0.395299,
                                              'humanist-representative': 0.446614},
 'percent_point_symmetry_defect': {'geometric-representative': 0.030336,
                                   'grotesque-representative': 0.062266,
                                   'humanist-representative': 0.034401,
                                   'serif-representative': 0.22123},
 'percent_ring_wall_over_lc_stem': {'geometric-representative': 0.813329,
                                    'grotesque-representative': 0.85,
                                    'humanist-representative': 0.778706},
 'percent_top_over_cap_height': {'geometric-representative': 1.012085,
                                 'grotesque-representative': 1.016107,
                                 'humanist-representative': 1.00977,
                                 'serif-representative': 1.014925},
 'percent_upper_ring_bottom_v_over_cap_height': {'geometric-representative': 0.478097,
                                                 'grotesque-representative': 0.601681,
                                                 'humanist-representative': 0.551293},
 'percent_upper_ring_left_h_over_ink_width': {'geometric-representative': 0.040081,
                                              'grotesque-representative': 0.049323,
                                              'humanist-representative': 0.048706},
 'percent_upper_ring_right_h_over_ink_width': {'geometric-representative': 0.353481,
                                               'grotesque-representative': 0.327208,
                                               'humanist-representative': 0.395933},
 'percent_upper_ring_top_v_over_cap_height': {'geometric-representative': 0.963746,
                                              'grotesque-representative': 0.97248,
                                              'humanist-representative': 0.968944}}


# --------------------------------------------------------------------------
# geometry helpers
# --------------------------------------------------------------------------

def _box(profile, ch: str):
    gg = profile.g(ch)
    if gg is None or gg.bounds is None:
        return None, None
    x0, y0, x1, y1 = gg.bounds
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return None, None
    return gg, (x0, y0, x1, y1)


def _mid(run) -> float:
    return (run[0] + run[1]) / 2.0


def _contour_box(contour) -> Tuple[float, float, float, float]:
    xs = [p[0] for p in contour]
    ys = [p[1] for p in contour]
    return min(xs), min(ys), max(xs), max(ys)


def _ring_box(gg, box, upper: bool) -> Optional[Tuple[float, float, float, float]]:
    """A ring's outer box: the union of the small contours on its side."""
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    width, height = x1 - x0, y1 - y0
    boxes: List[Tuple[float, float, float, float]] = []
    for contour in gg.contours:
        bx0, by0, bx1, by1 = _contour_box(contour)
        if bx1 - bx0 > RING_MAX_EXTENT * width or by1 - by0 > RING_MAX_EXTENT * height:
            continue
        left, above = (bx0 + bx1) / 2.0 < cx, (by0 + by1) / 2.0 > cy
        if (left and above) if upper else (not left and not above):
            boxes.append((bx0, by0, bx1, by1))
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def _bars(gg, box) -> List[Tuple[float, float]]:
    """The number sign's bars as height intervals, bottom first."""
    x0, y0, x1, y1 = box
    width, height = x1 - x0, y1 - y0
    inside: List[float] = []
    for i in range(BAR_STEPS):
        y = y0 + height * (i + 0.5) / BAR_STEPS
        runs = gg.h_runs(y)
        if len(runs) == 1 and runs[0][1] - runs[0][0] > BAR_MIN_SPAN * width:
            inside.append(y)
    step = height / BAR_STEPS
    bars: List[Tuple[float, float]] = []
    for y in inside:
        if bars and y - bars[-1][1] <= step * 1.5:
            bars[-1] = (bars[-1][0], y)
        else:
            bars.append((y, y))
    return [(a - step / 2.0, b + step / 2.0) for a, b in bars]


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    cap, lcs = profile.cap, profile.lc_stem
    if not cap:
        return out

    # -- the number sign ---------------------------------------------------
    gg, box = _box(profile, "#")
    if box is not None:
        x0, y0, x1, y1 = box
        width, height = x1 - x0, y1 - y0
        out["numbersign_ink_width_over_cap_height"] = round(width / cap, 6)
        out["numbersign_top_over_cap_height"] = round(y1 / cap, 6)
        out["numbersign_foot_over_cap_height"] = round(y0 / cap, 6)
        out["numbersign_centre_v_over_cap_height"] = round((y0 + y1) / 2.0 / cap, 6)
        gaps: List[float] = []
        for name, frac in (("foot", UPRIGHT_LOW), ("top", UPRIGHT_HIGH)):
            runs = gg.h_runs(y0 + height * frac)
            if len(runs) == 2:
                out[f"numbersign_upright_{name}_h_over_ink_width"] = round(
                    (_mid(runs[0]) - x0) / width, 6)
                gaps.append((_mid(runs[1]) - _mid(runs[0])) / width)
        if len(gaps) == 2:
            out["numbersign_upright_gap_over_ink_width"] = round(sum(gaps) / 2.0, 6)
        bars = _bars(gg, box)
        uprights = gg.h_runs(y0 + height * 0.5)
        if len(bars) == 2:
            out["numbersign_lower_bar_v_over_cap_height"] = round(_mid(bars[0]) / cap, 6)
            out["numbersign_upper_bar_v_over_cap_height"] = round(_mid(bars[1]) / cap, 6)
            if len(uprights) == 2:
                bar = sum(b - a for a, b in bars) / 2.0
                chord = sum(b - a for a, b in uprights) / 2.0
                if chord > 0:
                    out["numbersign_bar_over_upright_thickness_ratio"] = round(bar / chord, 6)
        point = mw.symmetry_defect(gg, "point")
        if point is not None:
            out["numbersign_point_symmetry_defect"] = round(point, 6)

    # -- the percent sign --------------------------------------------------
    gg, box = _box(profile, "%")
    if box is not None:
        x0, y0, x1, y1 = box
        width, height = x1 - x0, y1 - y0
        out["percent_ink_width_over_cap_height"] = round(width / cap, 6)
        out["percent_top_over_cap_height"] = round(y1 / cap, 6)
        out["percent_foot_over_cap_height"] = round(y0 / cap, 6)
        out["percent_centre_v_over_cap_height"] = round((y0 + y1) / 2.0 / cap, 6)
        for which, upper in (("upper", True), ("lower", False)):
            ring = _ring_box(gg, box, upper)
            if ring is None:
                continue
            rx0, ry0, rx1, ry1 = ring
            rcx, rcy = (rx0 + rx1) / 2.0, (ry0 + ry1) / 2.0
            hruns = [r for r in gg.h_runs(rcy) if r[0] >= rx0 - 1 and r[1] <= rx1 + 1]
            vruns = [r for r in gg.v_runs(rcx) if r[0] >= ry0 - 1 and r[1] <= ry1 + 1]
            if len(hruns) >= 2:
                left, right = hruns[0], hruns[-1]
                out[f"percent_{which}_ring_left_h_over_ink_width"] = round((_mid(left) - x0) / width, 6)
                out[f"percent_{which}_ring_right_h_over_ink_width"] = round((_mid(right) - x0) / width, 6)
                if lcs and upper:
                    out["percent_ring_wall_over_lc_stem"] = round((left[1] - left[0]) / lcs, 6)
            if len(vruns) >= 2:
                out[f"percent_{which}_ring_bottom_v_over_cap_height"] = round(_mid(vruns[0]) / cap, 6)
                out[f"percent_{which}_ring_top_v_over_cap_height"] = round(_mid(vruns[-1]) / cap, 6)
        cx = (x0 + x1) / 2.0
        high = [r for r in gg.h_runs(y0 + height * DIAGONAL_HIGH) if _mid(r) > cx]
        if high:
            h = _mid(high[-1])
            out["percent_diagonal_top_h_over_ink_width"] = round((h - x0) / width, 6)
            column = gg.v_runs(h)
            if column:
                out["percent_diagonal_top_v_over_cap_height"] = round(
                    max(r[1] for r in column) / cap, 6)
        low = [r for r in gg.h_runs(y0 + height * DIAGONAL_LOW) if _mid(r) < cx]
        if low:
            h = _mid(low[0])
            out["percent_diagonal_foot_h_over_ink_width"] = round((h - x0) / width, 6)
            column = gg.v_runs(h)
            if column:
                out["percent_diagonal_foot_v_over_cap_height"] = round(
                    min(r[0] for r in column) / cap, 6)
        point = mw.symmetry_defect(gg, "point")
        if point is not None:
            out["percent_point_symmetry_defect"] = round(point, 6)

    return {k: v for k, v in out.items() if v == v}


# --------------------------------------------------------------------------
# the probe
# --------------------------------------------------------------------------

class Signs(probe.Probe):
    """The number sign and the percent sign."""

    module = "measure_signs"
    batch = "signs"
    out = "signs.json"
    landed = LANDED
    order = "landed"
    #: `argmin` / `argmax` are the LABELS of the faces at a row's extremes,
    #: and no landed row may carry a face name (`tests/test_face_names.py`;
    #: a kept pair writes neutral ids).  Nothing reads them: a row's own
    #: `min` and `max` are the numbers.
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("the number sign and the percent sign: where each stands "
                  "against the cap frame, where the uprights, bars, rings and "
                  "diagonal sit, and the symmetry each is drawn about")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        """The plainer wide profile: this probe reads boxes and scanlines."""
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {label:26s} {klass:10s} {len(row):2d} readings", flush=True)


PROBE = Signs()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
