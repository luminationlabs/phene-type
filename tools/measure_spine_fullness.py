#!/usr/bin/env python3
"""Official probe: how full the S's and s's bowls are, as a superellipse exponent.

What this probe is for
----------------------
The s's spine is one double curve from terminal to terminal, and how full
its two bowls are is the role parameter ``spine.tension``: the control-leg
ratio the chain builder gives every span, which in a quadrant whose ends are
horizontal and vertical is the leg-to-corner ratio ``kappa(n)`` of the
superellipse ``|x|^n + |y|^n = 1`` the cubic matches
(``phene_type.resolver.curves.kappa``).  No row stated it: the dial was
fitted by sweep, the capital S took a cap-frame value of its own (0.88
against the lowercase's 0.60), and the S came out with corner-filled bowls
the s does not have.  This probe reads the quantity: the exponent of the two
OUTER quadrants of the spine's centreline -- the upper bowl's crown, from its
top to its left side, and the lower bowl's base, from its bottom to its
right side -- by the reading ``tools/measure_exponent.py`` gives the o's
ring, applied to the spine's own skeleton.

Pre-registration
----------------
``METHOD`` is the pre-registration document, fixed before the first official
run.  ``EXPECTED`` is the reproduction guard's table over the replication set
(one medoid per style class, addressed by ROLE), filled from the first run.

    python tools/measure_spine_fullness.py --check   # reproduction guard
    python tools/measure_spine_fullness.py           # -> spine_fullness.json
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
from measure_exponent import _quadrant                # noqa: E402
from measure_settling import SettlingProfile          # noqa: E402
from measure_spine_tangent import longest_path        # noqa: E402

METHOD: Dict[str, str] = {
    "conventions": (
        "Geometry is measure_settling.SettlingProfile's always-simplified "
        "outline (`cg`).  The centreline is tools/skeleton.py's: the glyph "
        "rasterised by nonzero winding with its long side at 400 pixels and "
        "thinned (Zhang-Suen) to a one-pixel ridge.  A face that does not "
        "draw the glyph is absent."),
    "the stroke": (
        "The skeleton's longest path, tools/measure_spine_tangent.py's: the "
        "spine from terminal to terminal, so a serif's or a beak's spur, a "
        "shorter branch, falls off it."),
    "the extremes": (
        "On the path: its topmost and bottommost points, the leftmost point "
        "above the path's mid-height (the upper bowl's side) and the "
        "rightmost point below it (the lower bowl's side).  An extreme is "
        "a PLATEAU on a raster -- a crown runs flat over a dozen pixels at "
        "400 -- so each is the middle, in path order, of the path points "
        "within 0.4 % of the path's height of the extreme value, "
        "tools/measure_spine_tangent.py's rule for its sides.  Taking the "
        "first pixel instead moves a quadrant's reading by up to 0.3, and "
        "in opposite directions on the crown and the base."),
    "the quadrants": (
        "The crown is the box between the topmost point and the upper side, "
        "the base the box between the bottommost point and the lower side.  "
        "Each is read by tools/measure_exponent.py's quadrant reader, the "
        "one `o_ring_exponent` takes: within the box each path point has "
        "coordinates (u, w) in [0, 1] from the vertical extreme's column and "
        "the horizontal extreme's row, the point nearest the diagonal "
        "u == w gives t = (u + w) / 2, and the exponent is -ln 2 / ln t.  A "
        "t outside (0.3, 0.99) is no reading."),
    "the rows": (
        "`<g>_spine_crown_exponent` and `<g>_spine_base_exponent` for g in "
        "S and s, and `<g>_spine_exponent`, the mean of the two -- the "
        "median of two quadrants, as `b_bowl_exponent` is -- landed only "
        "where both quadrants read.  `s_spine_exponent` is the quantity "
        "`spine.tension` names, through kappa(n): one dial gives every span "
        "of the double curve its legs, so the row it answers to is both "
        "bowls' together."),
    "the decision rule": (
        "Fixed before the first run.  A build honours a row when its own "
        "reading, by this instrument, lies within its class's standard "
        "deviation of the class mean."),
}

LANDED: Tuple[str, ...] = (
    "S_spine_crown_exponent",
    "S_spine_base_exponent",
    "S_spine_exponent",
    "s_spine_crown_exponent",
    "s_spine_base_exponent",
    "s_spine_exponent",
)

_NOTES = {
    "crown": "the superellipse exponent of the spine centreline's upper "
             "outer quadrant, from the crown to the upper bowl's left side",
    "base": "the superellipse exponent of the spine centreline's lower "
            "outer quadrant, from the base to the lower bowl's right side",
    "both": "the mean of the spine centreline's crown and base exponents; "
            "`spine.tension` is kappa(n) of this row on the s",
}

DOMAINS: Dict[str, Dict[str, object]] = {
    measure: {"axis": "none", "cross_subject": False, "domain": "ratio",
              "space": "centreline",
              "reference": "none (a superellipse exponent)",
              "subject": measure[0],
              "note": _NOTES["crown" if "crown" in measure
                             else "base" if "base" in measure else "both"]}
    for measure in LANDED
}

#: the reproduction guard's table, filled from the first run over the
#: replication set (see the module docstring).
EXPECTED: Dict[str, Dict[str, float]] = {
    'S_spine_base_exponent': {'geometric-representative': 2.327,
                              'grotesque-representative': 2.1577,
                              'humanist-representative': 2.2889,
                              'serif-representative': 2.3604},
    'S_spine_crown_exponent': {'geometric-representative': 2.3073,
                               'grotesque-representative': 2.1675,
                               'humanist-representative': 2.1822,
                               'serif-representative': 2.3058},
    'S_spine_exponent': {'geometric-representative': 2.3171,
                         'grotesque-representative': 2.1626,
                         'humanist-representative': 2.2355,
                         'serif-representative': 2.3331},
    's_spine_base_exponent': {'geometric-representative': 2.3981,
                              'grotesque-representative': 2.2319,
                              'humanist-representative': 2.3554,
                              'serif-representative': 2.38},
    's_spine_crown_exponent': {'geometric-representative': 2.4045,
                               'grotesque-representative': 2.2187,
                               'humanist-representative': 2.2407,
                               'serif-representative': 2.3869},
    's_spine_exponent': {'geometric-representative': 2.4013,
                         'grotesque-representative': 2.2253,
                         'humanist-representative': 2.298,
                         'serif-representative': 2.3834}}

#: the raster's long side, in pixels
SIZE = 400
#: how close to the extreme a point still counts as on it, over the height
PLATEAU = 0.004


def _plateau(xy: np.ndarray, index: np.ndarray, axis: int, sign: float,
             tol: float) -> np.ndarray:
    """The middle, in path order, of the points of *index* on the extreme."""
    values = sign * xy[index, axis]
    near = index[values >= values.max() - tol]
    return xy[int(round(float(np.median(near))))]


def spine_exponents(g) -> Tuple[Optional[float], Optional[float]]:
    """``(crown, base)``: the spine centreline's two outer quadrants (METHOD)."""
    skel = skeleton.thin(skeleton.raster(g, SIZE))
    rows = skel.shape[0]
    path = longest_path(skel)
    if len(path) < 10:
        return None, None
    xy = np.array([(x, rows - y) for y, x in path], float)
    lo, hi = xy[:, 1].min(), xy[:, 1].max()
    mid, tol = 0.5 * (lo + hi), PLATEAU * (hi - lo)
    every = np.arange(len(xy))
    upper, lower = every[xy[:, 1] > mid], every[xy[:, 1] < mid]
    if not len(upper) or not len(lower):
        return None, None
    top, bottom = _plateau(xy, every, 1, 1.0, tol), _plateau(xy, every, 1, -1.0, tol)
    left, right = _plateau(xy, upper, 0, -1.0, tol), _plateau(xy, lower, 0, 1.0, tol)
    return _quadrant(xy, top, left), _quadrant(xy, bottom, right)


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    for ch in ("S", "s"):
        g = profile.cg(ch)
        if g is None or g.bounds is None:
            continue
        try:
            crown, base = spine_exponents(g)
        except ValueError:                  # an empty box
            continue
        for part, value in (("crown", crown), ("base", base)):
            if value is not None and math.isfinite(value):
                out[f"{ch}_spine_{part}_exponent"] = round(float(value), 4)
        if (crown is not None and base is not None
                and math.isfinite(crown) and math.isfinite(base)):
            out[f"{ch}_spine_exponent"] = round(0.5 * (crown + base), 4)
    return out


class SpineFullness(probe.Probe):
    """How full the spine's bowls are: their outer quadrants' exponent."""

    module = "measure_spine_fullness"
    batch = "spine-fullness"
    out = "spine_fullness.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("how full the S's and s's bowls are: the superellipse "
                  "exponent of the spine centreline's crown and base "
                  "quadrants, read off the thinned ink -- the quantity "
                  "spine.tension names through kappa(n)")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return SettlingProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {klass:15s} {len(row)} reading(s)", flush=True)


PROBE = SpineFullness()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
