#!/usr/bin/env python3
"""Official probe: how the 2's head turns into its diagonal.

What this probe is for
----------------------
The 2's head is an arc that comes over the top, down the right side, and
turns into the diagonal; the corpus declares that joint ``junction:
tangent``, the resolver's rule for which is that the arc takes the straight
member's direction there.  Our 2 did not: its shoulder node was authored ON
the right limit below the head's right extreme, which is also on the right
limit, so bending the arc's end to the diagonal would push ink out of the
body box, the blend was declined, and the joint was drawn as a corner --
the turn of the whole shoulder taken at one point.  No row said where the
population's centreline finishes that turn, or how sharp the turn is.  This
probe reads both on the centreline, thinned out of the ink.

Pre-registration
----------------
``METHOD`` is the pre-registration document, fixed before the first official
run.  ``EXPECTED`` is the reproduction guard's table over the replication set
(one medoid per style class, addressed by ROLE), filled from the first run.

    python tools/measure_two_shoulder.py --check   # reproduction guard
    python tools/measure_two_shoulder.py           # -> two_shoulder.json
"""
from __future__ import annotations

import math
import os
import sys
from typing import Dict, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np                                    # noqa: E402

import probe                                          # noqa: E402
import skeleton                                       # noqa: E402
from measure_settling import SettlingProfile          # noqa: E402
from measure_spine_tangent import longest_path        # noqa: E402

METHOD: Dict[str, str] = {
    "conventions": (
        "Geometry is measure_settling.SettlingProfile's always-simplified "
        "outline (`cg`).  The centreline is tools/skeleton.py's: the glyph "
        "rasterised by nonzero winding with its long side at 400 pixels and "
        "thinned (Zhang-Suen) to a one-pixel ridge.  Positions are carried "
        "back to font units through the raster's own scale and margin and "
        "stated over the glyph's ink box.  A face that does not draw the "
        "glyph is absent."),
    "the stroke": (
        "The skeleton's longest path (tools/measure_spine_tangent.py's): "
        "from the head's free end to the bar's far end, oriented to run "
        "downward.  Each point is replaced by the mean of itself and its "
        "five neighbours each way along the path, so a direction is read "
        "over a stretch of about a stroke's width at 400 pixels and not "
        "off single pixels."),
    "the right extreme": (
        "The path's rightmost point above its mid-height, the head's own "
        "side: where the extreme holds over several points (within 0.4 % "
        "of the path's height) the middle one in path order is taken, as "
        "tools/measure_spine_fullness.py takes its extremes."),
    "the diagonal": (
        "The path points after the right extreme lying between 0.20 and "
        "0.45 of the path's height, fitted with a least-squares line "
        "x = m y + b: the diagonal's own direction, clear of the shoulder "
        "above and the bar below.  Under five points is no reading."),
    "the turn": (
        "From the right extreme to the first point of the diagonal's band, "
        "the path's direction (central differences of the smoothed points, "
        "unwrapped) turns from straight down toward the diagonal's.  The "
        "TOTAL is the diagonal's direction less straight down.  "
        "`two_shoulder_max_turn_deg` is the largest turn the path makes over "
        "any stretch of 0.05 of the path's height measured along the arc -- "
        "a corner concentrates the total there, a sweep spreads it.  The "
        "SHOULDER is the first point by which 90 % of the total has been "
        "turned: where the head has become the diagonal.  "
        "`two_shoulder_skeleton_v_over_ink_height` and "
        "`two_shoulder_skeleton_h_over_ink_width` are its height and its "
        "distance from the ink's left, over the ink box."),
    "the decision rule": (
        "Fixed before the first run.  A build honours a row when its own "
        "reading, by this instrument, lies within its class's standard "
        "deviation of the class mean."),
}

LANDED: Tuple[str, ...] = (
    "two_shoulder_max_turn_deg",
    "two_shoulder_skeleton_v_over_ink_height",
    "two_shoulder_skeleton_h_over_ink_width",
)

DOMAINS: Dict[str, Dict[str, object]] = {
    "two_shoulder_max_turn_deg": {
        "axis": "none", "cross_subject": False, "domain": "turn-angle",
        "reference": "degrees of turn over 0.05 of the path's height of arc",
        "space": "centreline", "subject": "2",
        "note": ("the sharpest the 2's centreline turns between its head's "
                 "right extreme and its diagonal: a corner reads the whole "
                 "shoulder's turn, a sweep a fraction of it")},
    "two_shoulder_skeleton_v_over_ink_height": {
        "axis": "v", "cross_subject": False, "domain": "position",
        "reference": "the glyph's ink height", "space": "centreline",
        "subject": "2",
        "note": ("the height at which the 2's centreline has turned 90 % of "
                 "the way from its head's right side into its diagonal")},
    "two_shoulder_skeleton_h_over_ink_width": {
        "axis": "h", "cross_subject": False, "domain": "position",
        "reference": "the glyph's ink width, from its left",
        "space": "centreline", "subject": "2",
        "note": ("the same point's distance from the ink's left, over the "
                 "ink width")},
}

#: the reproduction guard's table, filled from the first run over the
#: replication set (see the module docstring).
EXPECTED: Dict[str, Dict[str, float]] = {
    'two_shoulder_max_turn_deg': {'geometric-representative': 18.3056,
                                  'grotesque-representative': 12.8043,
                                  'humanist-representative': 12.4557,
                                  'serif-representative': 11.6397},
    'two_shoulder_skeleton_h_over_ink_width': {
        'geometric-representative': 0.7346,
        'grotesque-representative': 0.7465,
        'humanist-representative': 0.709,
        'serif-representative': 0.652},
    'two_shoulder_skeleton_v_over_ink_height': {
        'geometric-representative': 0.4991,
        'grotesque-representative': 0.5281,
        'humanist-representative': 0.4796,
        'serif-representative': 0.4694}}

#: the raster's long side, in pixels (skeleton.raster's margin is 4)
SIZE = 400
MARGIN = 4
#: the smoothing half-window, in path points
SMOOTH = 5
#: how close to the extreme a point still counts as on it, over the height
PLATEAU = 0.004
#: the diagonal's band, over the path's height
BAND = (0.20, 0.45)
#: the stretch of arc the sharpest turn is read over, over the path's height
WINDOW = 0.05
#: the share of the total turn that makes the shoulder
DONE = 0.90


def shoulder(g) -> Optional[Dict[str, float]]:
    """The 2's shoulder readings on its centreline (METHOD)."""
    x0, y0, x1, y1 = g.bounds
    w, h = x1 - x0, y1 - y0
    scale = (SIZE - 8) / max(w, h)
    skel = skeleton.thin(skeleton.raster(g, SIZE))
    rows = skel.shape[0]
    path = longest_path(skel)
    if len(path) < 20:
        return None
    xy = np.array([(x, rows - y) for y, x in path], float)
    if xy[0, 1] < xy[-1, 1]:
        xy = xy[::-1]
    sm = np.array([xy[max(0, i - SMOOTH):i + SMOOTH + 1].mean(0)
                   for i in range(len(xy))])
    lo, hi = sm[:, 1].min(), sm[:, 1].max()
    height = hi - lo
    upper = np.where(sm[:, 1] > lo + 0.5 * height)[0]
    if not len(upper):
        return None
    right = sm[upper, 0].max()
    near = upper[sm[upper, 0] >= right - PLATEAU * height]
    r = int(round(float(np.median(near))))
    band = [i for i in range(r, len(sm))
            if lo + BAND[0] * height <= sm[i, 1] <= lo + BAND[1] * height]
    if len(band) < 5:
        return None
    m = float(np.polyfit(sm[band, 1], sm[band, 0], 1)[0])
    diagonal = math.degrees(math.atan2(-1.0, -m))      # travelling down
    stretch = sm[r:band[0] + 1]
    if len(stretch) < 6:
        return None
    step = np.gradient(stretch, axis=0)
    heading = np.degrees(np.unwrap(np.arctan2(step[:, 1], step[:, 0])))
    arc = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(stretch, axis=0).T))])
    total = -90.0 - diagonal
    if total <= 0.0:
        return None
    turned = -90.0 - heading
    sharpest = 0.0
    for i in range(len(arc)):
        j = int(np.searchsorted(arc, arc[i] + WINDOW * height))
        if j < len(arc):
            sharpest = max(sharpest, abs(float(heading[j] - heading[i])))
    done = np.where(turned >= DONE * total)[0]
    k = int(done[0]) if len(done) else len(stretch) - 1
    px, py = stretch[k]
    fx = x0 + (px - MARGIN) / scale
    fy = y0 + (py - MARGIN) / scale
    return {"two_shoulder_max_turn_deg": sharpest,
            "two_shoulder_skeleton_v_over_ink_height": (fy - y0) / h,
            "two_shoulder_skeleton_h_over_ink_width": (fx - x0) / w}


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    g = profile.cg("2")
    if g is None or g.bounds is None:
        return {}
    try:
        found = shoulder(g)
    except ValueError:                      # an empty box
        return {}
    if not found:
        return {}
    return {k: round(float(v), 4) for k, v in found.items()
            if math.isfinite(v)}


class TwoShoulder(probe.Probe):
    """How the 2's head turns into its diagonal, on its centreline."""

    module = "measure_two_shoulder"
    batch = "two-shoulder"
    out = "two_shoulder.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("how the 2's head turns into its diagonal: the sharpest "
                  "turn of the centreline between the head's right side and "
                  "the diagonal, and where that turn is done")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return SettlingProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {klass:15s} {len(row)} reading(s)", flush=True)


PROBE = TwoShoulder()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
