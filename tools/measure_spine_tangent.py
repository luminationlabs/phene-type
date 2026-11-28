#!/usr/bin/env python3
"""Official probe: the direction of the S's and s's spine centreline at its middle.

What this probe is for
----------------------
The corpus turns the s's spine at an inflection whose ``tangent:`` is the
role parameter ``spine.slope``: a direction of the CENTRELINE at one point.
Its row, ``s_spine_angle_deg`` (tools/measure_wide.py), reads something else:
the slope of the middles of the horizontal ink runs over 0.42-0.58 of the ink
height.  On a spine that bends through its middle, as the population's do,
those runs are long (a stroke at 20 degrees crosses a scanline over three
stroke widths) and their middles lean steeper than the centreline does -- by
seven or eight degrees on the population.  Placed at that number, our spine
left each bowl's side at a steep tangent whose line, extended, crosses the
side's own vertical just under the side waypoint, so the zero curvature the
chain builder keeps at an inflection forced a short leg there: the bowl
turned in a corner and the spine ran straight from it -- the S that reads
as a Z.  This probe reads the quantity the tangent names: the centreline
itself, thinned out of the ink, and its direction where the spine crosses
its middle.

Pre-registration
----------------
``METHOD`` is the pre-registration document, fixed before the first official
run.  ``EXPECTED`` is the reproduction guard's table over the replication set
(one medoid per style class, addressed by ROLE), filled from the first run.

    python tools/measure_spine_tangent.py --check   # reproduction guard
    python tools/measure_spine_tangent.py           # -> spine_tangent.json
"""
from __future__ import annotations

import math
import os
import sys
from collections import deque
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np                                    # noqa: E402

import probe                                          # noqa: E402
import skeleton                                       # noqa: E402
from measure_settling import SettlingProfile          # noqa: E402

METHOD: Dict[str, str] = {
    "conventions": (
        "Geometry is measure_settling.SettlingProfile's always-simplified "
        "outline (`cg`).  The centreline is tools/skeleton.py's: the glyph "
        "rasterised by nonzero winding with its long side at 400 pixels and "
        "thinned (Zhang-Suen) to a one-pixel ridge.  Heights are over the "
        "skeleton's own height; the angle is in degrees CCW from the "
        "positive x-axis, travelling upwards -- the convention of "
        "`s_spine_angle_deg`, so a back-leaning spine reads between 90 and "
        "180."),
    "the stroke": (
        "The skeleton's longest path (the far end of a breadth-first walk "
        "from the far end of another): the spine from terminal to terminal.  "
        "A serif's or a beak's spur is a shorter branch and falls off it."),
    "the sides": (
        "The upper bowl's side is the path's leftmost point above the path's "
        "mid-height, the lower bowl's its rightmost point below; where the "
        "extreme holds over several points (within 0.4 % of the height) the "
        "middle one in path order is taken.  An upper side that does not "
        "precede the lower one along the path is no reading."),
    "the middle": (
        "The height halfway between the two sides.  The path points between "
        "the sides that lie within 3 % of the skeleton's height of it are "
        "fitted with a least-squares line x = m y + b, and the angle is "
        "atan2(1, m).  Under five points is no reading.  The band is narrow "
        "because the quantity is a tangent at a point: on the population the "
        "class means move by under half a degree between 2 % and 4 %."),
    "the rows": (
        "`s_spine_centreline_angle_deg` and `S_spine_centreline_angle_deg`: "
        "the direction of the centreline where the spine crosses its middle "
        "-- the quantity the inflection's `tangent:` (spine.slope) names."),
    "the decision rule": (
        "Fixed before the first run.  A build honours a row when its own "
        "reading, by this instrument, lies within its class's standard "
        "deviation of the class mean."),
}

LANDED: Tuple[str, ...] = (
    "S_spine_centreline_angle_deg",
    "s_spine_centreline_angle_deg",
)

DOMAINS: Dict[str, Dict[str, object]] = {
    measure: {"axis": "none", "cross_subject": False, "domain": "angle",
              "space": "centreline", "reference": "degrees (no denominator)",
              "subject": measure[0],
              "note": "the spine centreline's direction at its middle, "
                      "CCW from the positive x-axis travelling upwards"}
    for measure in LANDED
}

#: the reproduction guard's table, filled from the first run over the
#: replication set (see the module docstring).
EXPECTED: Dict[str, Dict[str, float]] = {
    'S_spine_centreline_angle_deg': {'geometric-representative': 165.8463,
                                     'grotesque-representative': 163.7934,
                                     'humanist-representative': 161.239,
                                     'serif-representative': 157.524},
    's_spine_centreline_angle_deg': {'geometric-representative': 167.148,
                                     'grotesque-representative': 166.2132,
                                     'humanist-representative': 161.6068,
                                     'serif-representative': 160.1442}}

#: the raster's long side, in pixels
SIZE = 400
#: how close to the extreme a point still counts as the side, over the height
SIDE_TOL = 0.004
#: the half-band the middle's tangent is fitted over, over the height
BAND = 0.03
#: the fewest points the fit takes
MIN_POINTS = 5


def longest_path(skel: np.ndarray) -> List[Tuple[int, int]]:
    """The skeleton's longest path, as ``(row, col)`` pixels in order."""
    pts = set(map(tuple, np.argwhere(skel)))
    if not pts:
        return []

    def walk(start):
        prev = {start: None}
        queue = deque([start])
        last = start
        while queue:
            p = queue.popleft()
            last = p
            y, x = p
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    q = (y + dy, x + dx)
                    if q != p and q in pts and q not in prev:
                        prev[q] = p
                        queue.append(q)
        return last, prev

    a, _ = walk(min(pts))
    b, prev = walk(a)
    out = [b]
    while prev[out[-1]] is not None:
        out.append(prev[out[-1]])
    return out


def spine_angle(g) -> Optional[float]:
    """The centreline's direction at the spine's middle (METHOD)."""
    skel = skeleton.thin(skeleton.raster(g, SIZE))
    rows = skel.shape[0]
    path = longest_path(skel)
    if len(path) < 10:
        return None
    xy = np.array([(x, rows - y) for y, x in path], float)
    if xy[0, 1] < xy[-1, 1]:
        xy = xy[::-1]                       # from the upper terminal
    lo, hi = xy[:, 1].min(), xy[:, 1].max()
    height = hi - lo
    if height <= 0:
        return None
    mid = 0.5 * (lo + hi)
    upper = np.where(xy[:, 1] > mid)[0]
    lower = np.where(xy[:, 1] < mid)[0]
    if not len(upper) or not len(lower):
        return None
    tol = SIDE_TOL * height
    near_l = upper[xy[upper, 0] <= xy[upper, 0].min() + tol]
    near_r = lower[xy[lower, 0] >= xy[lower, 0].max() - tol]
    il, ir = int(round(np.median(near_l))), int(round(np.median(near_r)))
    if ir <= il:
        return None
    seg = xy[il:ir + 1]
    yc = 0.5 * (seg[0, 1] + seg[-1, 1])
    band = seg[np.abs(seg[:, 1] - yc) < BAND * height]
    if len(band) < MIN_POINTS:
        return None
    m, _ = np.polyfit(band[:, 1], band[:, 0], 1)
    return math.degrees(math.atan2(1.0, m))


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    for ch in ("S", "s"):
        g = profile.cg(ch)
        if g is None or g.bounds is None:
            continue
        try:
            value = spine_angle(g)
        except ValueError:                  # an empty box
            value = None
        if value is not None and math.isfinite(value):
            out[f"{ch}_spine_centreline_angle_deg"] = round(float(value), 4)
    return out


class SpineTangent(probe.Probe):
    """The spine centreline's direction at its middle."""

    module = "measure_spine_tangent"
    batch = "spine-tangent"
    out = "spine_tangent.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("the direction of the S's and s's spine centreline where it "
                  "crosses its middle, read off the thinned ink -- the "
                  "quantity the inflection's tangent names")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return SettlingProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {klass:15s} {len(row)} reading(s)", flush=True)


PROBE = SpineTangent()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
