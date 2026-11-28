#!/usr/bin/env python3
"""Official probe: how the six's head and the nine's tail turn into their ends.

What this probe is for
----------------------
The six's head and the nine's tail are the same stroke turned half round: an
arc that leaves the digit's loop, turns over the crown (the six) or the
bottom (the nine) and ends free.  Two things about that stroke had no row.
Where the nine's tail turns -- the column of its bottom -- was not measured
at all: the corpus wrote ``h: centre``, where the six's crown reads its own
row (``six_arc_crown_over_ink_width``).  And how the stroke spends its turn
between that extreme and its end was not read: a hook whose last stretch
curls tight reads as a claw, one that turns evenly as a hook.  This probe
reads both on the population's ink.

Pre-registration
----------------
``METHOD`` is the pre-registration document, fixed before the first official
run.  ``EXPECTED`` is the reproduction guard's table over the replication set
(one medoid per style class, addressed by ROLE), filled from the first run.

    python tools/measure_hook_shape.py --check   # reproduction guard
    python tools/measure_hook_shape.py           # -> hook_shape.json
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
from measure_seed_queue import _ink_crest             # noqa: E402
from measure_settling import SettlingProfile          # noqa: E402
from measure_spine_tangent import longest_path        # noqa: E402

METHOD: Dict[str, str] = {
    "conventions": (
        "Geometry is measure_settling.SettlingProfile's always-simplified "
        "outline (`cg`).  The centreline is tools/skeleton.py's: the glyph "
        "rasterised by nonzero winding with its long side at 400 pixels and "
        "thinned (Zhang-Suen) to a one-pixel ridge.  A face that does not "
        "draw the glyph is absent."),
    "the bottom's column": (
        "`nine_arc_bottom_over_ink_width`: the column of the nine's own ink "
        "bottom, over its ink width from ink-left, by measure_seed_queue's "
        "crest rule (`_ink_crest`, the plateau's midpoint) -- the reader "
        "`six_arc_crown_over_ink_width` takes on the six's ink top.  Nothing "
        "of a lining nine stands below its tail, so the glyph's ink bottom "
        "IS the tail's."),
    "the stroke": (
        "The skeleton's longest path (tools/measure_spine_tangent.py's), "
        "oriented to start at the free end: for the six the path end with "
        "the larger x + y (the head, upper right), for the nine the one with "
        "the smaller (the tail, lower left)."),
    "the turn": (
        "From the free end, five points on the path at arc lengths 0, W, "
        "2W, 3W and 4W, W = 0.12 of the path's height.  The turn is the sum "
        "of the three angles between the four successive chords' directions "
        "(each folded into [0, 180]), in degrees: how far the stroke's "
        "direction swings over its last 0.48 of the path's height.  A path "
        "shorter than 4W gives no reading.  A skeleton's tip at a cut end "
        "forks toward the cut's corners, and the longest path follows one; "
        "the bias is the instrument's and our builds are read with it too."),
    "the rows": (
        "`nine_arc_bottom_over_ink_width`, `six_head_turn_deg`, "
        "`nine_tail_turn_deg`."),
    "the decision rule": (
        "Fixed before the first run.  A build honours a row when its own "
        "reading, by this instrument, lies within its class's standard "
        "deviation of the class mean."),
}

LANDED: Tuple[str, ...] = (
    "nine_arc_bottom_over_ink_width",
    "six_head_turn_deg",
    "nine_tail_turn_deg",
)

DOMAINS: Dict[str, Dict[str, object]] = {
    "nine_arc_bottom_over_ink_width": {
        "axis": "h", "cross_subject": False, "domain": "h-position",
        "space": "centreline", "reference": "own ink width", "subject": "nine",
        "note": "the column of the nine's own ink bottom, from ink-left, by "
                "the crest rule: the column the tail turns at"},
    "six_head_turn_deg": {
        "axis": "none", "cross_subject": False, "domain": "angle",
        "space": "centreline", "reference": "degrees (no denominator)",
        "subject": "six",
        "note": "how far the six's head's centreline turns over its last "
                "0.48 of the glyph's height, from the free end"},
    "nine_tail_turn_deg": {
        "axis": "none", "cross_subject": False, "domain": "angle",
        "space": "centreline", "reference": "degrees (no denominator)",
        "subject": "nine",
        "note": "how far the nine's tail's centreline turns over its last "
                "0.48 of the glyph's height, from the free end"},
}

#: the reproduction guard's table, filled from the first run over the
#: replication set (see the module docstring).
EXPECTED: Dict[str, Dict[str, float]] = {
    "nine_arc_bottom_over_ink_width": {"geometric-representative": 0.4708,
                                       "grotesque-representative": 0.4667,
                                       "humanist-representative": 0.2792,
                                       "serif-representative": 0.1375},
    "nine_tail_turn_deg": {"geometric-representative": 68.449,
                           "grotesque-representative": 60.914,
                           "humanist-representative": 31.673,
                           "serif-representative": 25.082},
    "six_head_turn_deg": {"geometric-representative": 68.449,
                          "grotesque-representative": 68.736,
                          "humanist-representative": 29.381,
                          "serif-representative": 18.036}}

#: the raster's long side, in pixels
SIZE = 400
#: the step along the stroke, over the path's height, and how many
STEP, STEPS = 0.12, 4


def hook_turn(g, head: bool) -> Optional[float]:
    """Degrees the free stroke turns over its last STEPS * STEP (METHOD)."""
    skel = skeleton.thin(skeleton.raster(g, SIZE))
    rows = skel.shape[0]
    path = longest_path(skel)
    if len(path) < 10:
        return None
    xy = np.array([(x, rows - y) for y, x in path], float)
    first, last = xy[0].sum(), xy[-1].sum()
    if (last > first) if head else (last < first):
        xy = xy[::-1]
    along = np.r_[0.0, np.cumsum(np.hypot(*np.diff(xy, axis=0).T))]
    step = STEP * (xy[:, 1].max() - xy[:, 1].min())
    if step <= 0 or along[-1] < STEPS * step:
        return None
    points = [xy[min(int(np.searchsorted(along, k * step)), len(xy) - 1)]
              for k in range(STEPS + 1)]
    headings = [math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
                for a, b in zip(points, points[1:])]
    return sum(abs((p - q + 180.0) % 360.0 - 180.0)
               for p, q in zip(headings, headings[1:]))


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    bottom = _ink_crest(profile, "9", "bottom")
    if bottom is not None and math.isfinite(bottom):
        out["nine_arc_bottom_over_ink_width"] = round(float(bottom), 4)
    for ch, key, head in (("6", "six_head_turn_deg", True),
                          ("9", "nine_tail_turn_deg", False)):
        g = profile.cg(ch)
        if g is None or g.bounds is None:
            continue
        value = hook_turn(g, head)
        if value is not None and math.isfinite(value):
            out[key] = round(float(value), 3)
    return out


class HookShape(probe.Probe):
    """Where the nine's tail turns, and how the six's and nine's hooks turn."""

    module = "measure_hook_shape"
    batch = "hook-shape"
    out = "hook_shape.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("the column the nine's tail turns at, and how far the "
                  "six's head and the nine's tail turn over their last "
                  "stretch, read off the thinned ink")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return SettlingProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {klass:15s} {len(row)} reading(s)", flush=True)


PROBE = HookShape()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
