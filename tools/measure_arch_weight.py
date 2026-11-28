#!/usr/bin/env python3
"""Official probe: the arch's weight along its length -- thin at the springing,
full on the descent -- on the population.

What this probe is for
----------------------
The arch's centreline now stands where the population's does
(`n_arch_ridge_at_fifth_over_x_height`, solved 2026-09-27) and its outer
edge still leaves the stem too near the crown (`n_shoulder_notch_over_
lc_stem` 0.73 against 1.00).  Read perpendicular to the ridge, the reason
is the ink and not the curve: the population's arch is a weight RAMP,
about half a stem where it leaves the stem and a full stem or more down
the far side, on every class, where ours holds one weight along the whole
arch.  The weight law gives a stroke its weight from the tangent's angle,
and ``$shoulder.taper`` replaces that at the crown; neither says where
along the arch the weight sits.  These rows do.

Where it is read
----------------
On the skeleton's ridge in three columns -- 0.2, 0.5 and 0.8 of the way
from the left stem's centre to the right stem's (the springing run clear of
the junction, the crown, the descent clear of the far junction) -- the
highest ridge pixel in the column above 0.45 of the x-height; the ridge's
direction there is the principal axis of the ridge pixels within 0.06 of
the gap, and the row is the ink run through the pixel along the ridge's
NORMAL, in lowercase stems.  A perpendicular run is the stroke's own
thickness whatever its angle, where a vertical run through a steep run
reads it at its secant.

Pre-registration
----------------
``METHOD`` is the pre-registration document, written before the official
run; ``LANDED`` names every row, ``DOMAINS`` types them and ``EXPECTED`` is
the reproduction guard's table over the replication set (one medoid per
style class, addressed by ROLE and never by face name), filled from the
first run of this code over that set.

    python tools/measure_arch_weight.py --check   # reproduction guard
    python tools/measure_arch_weight.py           # -> arch_weight.json

The rows reach ``verdicts.json`` through ``tools/regenerate_evidence.py``.
"""
from __future__ import annotations

import os
import sys
from typing import Dict, Optional, Tuple

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import probe                                          # noqa: E402
import measure_wide as mw                             # noqa: E402
import skeleton                                       # noqa: E402

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry is measure_wide.WideProfile's: the ink bounding "
        "box comes from the ORIGINAL outline and the filled shape is the "
        "nonzero-winding one every other instrument reads.  Every row is an "
        "ink length over the face's own lowercase stem; a face that does not "
        "draw the letter, draws it with an empty outline, or states no "
        "x-height or lowercase stem, is absent from its rows."),
    "the columns": (
        "tools/skeleton.py's ridge; the two stems' centres are the ridge's "
        "median x in the band 0.1 to 0.4 of the x-height, one on each half "
        "of the ink box; a column is a fraction of the way from the left "
        "centre to the right, and the arch's point in it is the highest "
        "ridge pixel within a fiftieth of the gap of the column and above "
        "0.45 of the x-height.  0.2 is the springing run clear of the "
        "junction (three tenths of a stem outside the stem's edge on a "
        "four-stem gap), 0.5 the crown, 0.8 the descent clear of the far "
        "junction.  The u's arch hangs the other way: its point in a column "
        "is the LOWEST ridge pixel below 0.55 of the x-height, and its rows "
        "keep the column names -- `fifth` is 0.2 of the way from the left "
        "stem, where the u's stroke travels DOWN, so the u's fifth row "
        "against the n's says whether the ramp follows the stroke's "
        "direction of travel or its position.  The r has no far stem: its "
        "columns run from the stem's centre to the ink box's RIGHT EDGE, so "
        "its `descent` column at 0.8 is the hook's tip region, and its rows "
        "would say what an arch that ends free weighs there -- and does "
        "not: on the population the r's fifth and descent columns read "
        "1.19 +/- 0.69 and 1.14 +/- 0.32, the reader finding the stem's "
        "merge on one side and the terminal's cut or ball on the other, so "
        "only the r's crown lands."),
    "spurs": (
        "a thinned ridge can carry a SPUR where a heavy stroke meets a "
        "lighter one -- a short branch from a meeting to a free end a "
        "fraction of a stem away, which is the thinning's and not the "
        "letter's (found on our own build with the descent a fifth heavier "
        "than the stem, where the crown column's highest pixel sat on the "
        "spur and the normal walked along the arch).  Before the columns "
        "are read, every free end within half a stem of a meeting is a "
        "spur's, and the ridge pixels nearer that end than the meeting is "
        "are dropped."),
    "the normal": (
        "the ridge's direction at the point is the principal axis of the "
        "ridge pixels within 0.06 of the gap of the column's x and above "
        "0.45 of the x-height; the row is the ink run through the point "
        "along that direction's normal, walked out both ways a hundredth "
        "of a stem at a time until the fill ends, over the lowercase stem."),
    "the rows": (
        "`<letter>_arch_weight_at_<fifth|crown|descent>_over_lc_stem` for n, "
        "h, u and r: the arch's thickness at 0.2, 0.5 and 0.8 of the way across. "
        "The crown row is the quantity $shoulder.taper states (the apex "
        "weight over the stem); the springing and descent rows are the "
        "profile the weight law lacks, and what a shoulder weight ramp "
        "would bind to."),
}

COLUMNS: Tuple[Tuple[str, float], ...] = (("fifth", 0.2), ("crown", 0.5), ("descent", 0.8))
#: the u's arch is the n's inverted: its columns read the LOWEST ridge pixel
#: below 0.55 of the x-height, and its 0.2 column is the DESCENT (the stroke
#: travels down first) where the n's is the springing
#: the r's arch has no far stem: its far end is the ink's right edge, and its
#: `descent` column (0.8 of the way there) is the hook's tip region
LETTERS: Tuple[str, ...] = ("n", "h", "u", "r")

#: The r lands its crown only: its `fifth` column falls in the stem's merge
#: (its arch is short and its frame runs to the ink's edge) and its `descent`
#: column falls on the hook's terminal, and on the population the two read
#: 1.19 +/- 0.69 and 1.14 +/- 0.32 -- the reader finding the cut, the ball
#: or the stem, not a stroke.  Withdrawn before landing.
LANDED: Tuple[str, ...] = tuple(f"{letter}_arch_weight_at_{name}_over_lc_stem"
                                for letter in LETTERS for name, _ in COLUMNS
                                if letter != "r" or name == "crown")

DOMAINS: Dict[str, Dict[str, object]] = {
    f"{letter}_arch_weight_at_{name}_over_lc_stem": {
        "axis": "none", "cross_subject": False, "domain": "weight", "space": "ink",
        "reference": "lowercase stem", "subject": letter,
        "note": (f"the {letter}'s arch's thickness perpendicular to its centreline "
                 f"{'a fifth of the way across, the springing run clear of the junction' if name == 'fifth' else ('at the crown' if name == 'crown' else 'four fifths of the way across, the descent clear of the far junction')}, "
                 "over the lowercase stem")}
    for letter in LETTERS for name, _ in COLUMNS
    if f"{letter}_arch_weight_at_{name}_over_lc_stem" in LANDED
}
DOMAINS["r_arch_weight_at_crown_over_lc_stem"]["note"] = (
    "the r's arch's thickness perpendicular to its centreline at its crown, over "
    "the lowercase stem: an arch that ends free, not in a far stem")
for _name, _ in COLUMNS:
    DOMAINS[f"u_arch_weight_at_{_name}_over_lc_stem"]["note"] = (
        "the u's arch's thickness perpendicular to its centreline "
        + {"fifth": "a fifth of the way across from the left stem, where the u's stroke travels down",
           "crown": "at its lowest point", "descent": "four fifths of the way across, where the u's stroke rises into the right stem"}[_name]
        + ", over the lowercase stem")

#: the reproduction guard's table, filled from the first run over the
#: replication set (see the module docstring).
EXPECTED: Dict[str, Dict[str, float]] = {'h_arch_weight_at_crown_over_lc_stem': {'geometric-representative': 0.9,
                                         'grotesque-representative': 0.88,
                                         'humanist-representative': 0.76,
                                         'serif-representative': 0.71},
 'h_arch_weight_at_descent_over_lc_stem': {'geometric-representative': 1.0,
                                           'grotesque-representative': 1.04,
                                           'humanist-representative': 0.92,
                                           'serif-representative': 0.99},
 'h_arch_weight_at_fifth_over_lc_stem': {'geometric-representative': 0.71,
                                         'grotesque-representative': 0.55,
                                         'humanist-representative': 0.57,
                                         'serif-representative': 0.28},
 'n_arch_weight_at_crown_over_lc_stem': {'geometric-representative': 0.9,
                                         'grotesque-representative': 0.87,
                                         'humanist-representative': 0.76,
                                         'serif-representative': 0.74},
 'n_arch_weight_at_descent_over_lc_stem': {'geometric-representative': 1.0,
                                           'grotesque-representative': 1.04,
                                           'humanist-representative': 0.92,
                                           'serif-representative': 0.99},
 'n_arch_weight_at_fifth_over_lc_stem': {'geometric-representative': 0.71,
                                         'grotesque-representative': 0.56,
                                         'humanist-representative': 0.56,
                                         'serif-representative': 0.34},
 'r_arch_weight_at_crown_over_lc_stem': {'geometric-representative': 0.87,
                                         'grotesque-representative': 0.86,
                                         'humanist-representative': 0.84,
                                         'serif-representative': 0.82},
 'r_arch_weight_at_descent_over_lc_stem': {'geometric-representative': 1.0,
                                           'grotesque-representative': 0.98,
                                           'humanist-representative': 1.0},
 'r_arch_weight_at_fifth_over_lc_stem': {'geometric-representative': 2.22,
                                         'grotesque-representative': 1.71,
                                         'humanist-representative': 1.98,
                                         'serif-representative': 0.25},
 'u_arch_weight_at_crown_over_lc_stem': {'geometric-representative': 0.92,
                                         'grotesque-representative': 0.89,
                                         'humanist-representative': 0.78,
                                         'serif-representative': 0.76},
 'u_arch_weight_at_descent_over_lc_stem': {'geometric-representative': 0.72,
                                           'grotesque-representative': 0.56,
                                           'humanist-representative': 0.57,
                                           'serif-representative': 0.35},
 'u_arch_weight_at_fifth_over_lc_stem': {'geometric-representative': 1.0,
                                         'grotesque-representative': 1.05,
                                         'humanist-representative': 0.93,
                                         'serif-representative': 0.99}}


def arch_weights(profile, letter: str) -> Dict[str, float]:
    gg = profile.g(letter)
    if gg is None or gg.bounds is None or not profile.xh or not profile.lc_stem:
        return {}
    x0, y0, x1, y1 = gg.bounds
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return {}
    stem, xh = profile.lc_stem, profile.xh
    size = skeleton.STEPS
    scale = (size - 8) / max(x1 - x0, y1 - y0)
    skel = skeleton.thin(skeleton.raster(gg, size))
    rows, _cols = skel.shape
    ys, xs = np.nonzero(skel)
    fx = x0 + (xs - 4) / scale
    fy = y0 + (rows - 4 - ys) / scale
    # spurs (METHOD): drop the ridge pixels nearer a spur's free end than its
    # meeting is
    ends_px, meets_px = skeleton.topology(skel)
    keep = np.ones(len(fx), bool)
    for ey, ex, _n in skeleton.cluster(ends_px, 15):
        for my, mx, _m in skeleton.cluster(meets_px, 15):
            reach = ((ey - my) ** 2 + (ex - mx) ** 2) ** 0.5
            if reach < 0.5 * stem * scale:
                keep &= ((ys - ey) ** 2 + (xs - ex) ** 2) ** 0.5 > reach
    fx, fy = fx[keep], fy[keep]
    low = ((fy > 0.6 * xh) & (fy < 0.9 * xh)) if letter == "u" else ((fy > 0.1 * xh) & (fy < 0.4 * xh))
    half = x0 + 0.5 * (x1 - x0)
    left, right = fx[low & (fx < half)], fx[low & (fx > half)]
    if not len(left) or (letter != "r" and not len(right)):
        return {}
    lx = float(np.median(left))
    rx = float(x1) if letter == "r" else float(np.median(right))
    gap = rx - lx
    if gap <= 0:
        return {}
    out: Dict[str, float] = {}
    hanging = letter == "u"
    for name, X in COLUMNS:
        column = np.abs(fx - (lx + X * gap)) < 0.02 * gap
        sel = column & ((fy < 0.55 * xh) if hanging else (fy > 0.45 * xh))
        if not sel.any():
            continue
        k = int(np.argmin(np.where(sel, fy, 1e9))) if hanging else int(np.argmax(np.where(sel, fy, -1e9)))
        px, py = float(fx[k]), float(fy[k])
        near = (np.abs(fx - px) < 0.06 * gap) & ((fy < 0.55 * xh) if hanging else (fy > 0.45 * xh))
        pts = np.column_stack((fx[near], fy[near]))
        if len(pts) < 4:
            continue
        centre = pts.mean(axis=0)
        _u, _s, vt = np.linalg.svd(pts - centre, full_matrices=False)
        d = vt[0]
        normal = (-float(d[1]), float(d[0]))

        def reach(sign: float) -> float:
            t = 0.0
            while t < 3.0 * stem:
                qx, qy = px + sign * normal[0] * t, py + sign * normal[1] * t
                if not any(a <= qx <= b for a, b in gg.h_runs(qy)):
                    return t
                t += stem / 100.0
            return t

        out[f"{letter}_arch_weight_at_{name}_over_lc_stem"] = round((reach(1.0) + reach(-1.0)) / stem, 6)
    return out


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    for letter in LETTERS:
        out.update({key: value for key, value in arch_weights(profile, letter).items()
                    if key in LANDED})
    return out


class ArchWeight(probe.Probe):
    """The arch's weight along its length."""

    module = "measure_arch_weight"
    batch = "arch-weight"
    out = "arch_weight.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("the arch's thickness perpendicular to its centreline at the "
                  "springing run, the crown and the descent, on n and h, in "
                  "lowercase stems")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {label:26s} {klass:10s} {len(row)} reading(s)", flush=True)


PROBE = ArchWeight()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
