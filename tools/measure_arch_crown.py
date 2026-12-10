#!/usr/bin/env python3
"""Official probe: the column at which an arch's centreline crowns, as a
fraction of the gap between its two stems, on the population.

What this probe is for
----------------------
``construct_arch`` (resolver/curves.py) places an arch's crown at the
horizontal MIDPOINT of its two stems, and the shoulder probes fit the
springing quadrant on the assumption that the crown stands in the 0.5
column (tools/measure_shoulder_notch.py, METHOD "the springing quadrant").
Neither has been read.  On our own build the two quadrants that meet at a
midpoint crown -- a tall springing quadrant and a short far one sharing one
horizontal semi-axis -- have crown radii of 117 and 652 units on their
stated legs, so the crown's G2 join has no solution with both quadrants on
their own superellipses; the leg solve bends the springing quadrant instead
and the arch leaves its stem high (`n_arch_ridge_at_fifth_over_x_height`
0.894 against the grotesque class's 0.855).  This probe reads where the
population's arch crowns, with the column FREE.

Pre-registration
----------------
``METHOD`` was written, and the instrument validated on our own builds,
before the population was read.  The validation: built with the crown
stated at 0.50, 0.55, 0.60 and 0.65 of the gap (renderer grotesque, seed 7,
`neutral-grotesque`, `humanist`, `demo-contrast`), the reader recovers the
stated column on n, h and u within 0.015 (worst case), inside the
tolerance of 0.02 stated before the run; the m's first arch read 0.030 off
on `neutral-grotesque` at 0.50 and the m is not landed.  The skeleton's
ridge fails the same test (it peaks at the 0.6 column on a build whose
crown is stated at 0.5), which is why the ridge is not read.

    python tools/measure_arch_crown.py --check   # reproduction guard
    python tools/measure_arch_crown.py           # -> arch_crown.json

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

METHOD: Dict[str, str] = {
    "conventions": (
        "Geometry is measure_wide.WideProfile's glyph and its exact scanline "
        "runs.  Every row is a column over the gap between the arch's two "
        "stems' centres, 0 at the springing stem and 1 at the far one; a "
        "face that does not draw the letter, or whose stems or arch the "
        "reader does not find as stated below, is absent from its row."),
    "the stems": (
        "one horizontal scanline at 0.25 of the x-height (0.75 for the u, "
        "whose arch hangs) must cross exactly two ink runs; their middles are "
        "the two stems' centres and their facing ends the stems' inner "
        "edges.  The springing stem is the left one of n and h and the right "
        "one of u."),
    "what is read, and why it is the centreline": (
        "at 239 columns evenly spaced between the stems' inner edges, the "
        "arch's vertical ink run -- the run with the highest top for n and "
        "h, the lowest bottom for u -- and its MIDPOINT.  A stroke drawn by "
        "offsetting a centreline by equal half-weights on its two sides has "
        "a vertical run whose midpoint is the centreline's height where the "
        "stroke runs level, which it does at the crown; a weight that varies "
        "along the arch, and an overshoot displacement that is symmetric "
        "about the crown, leave the extreme's column in place to first "
        "order.  The skeleton's ridge is not read: on our own build it "
        "peaks at the 0.6 column with the crown stated at 0.5."),
    "the crown": (
        "the column of the midpoints' extreme (highest for n and h, lowest "
        "for u), refined by the vertex of the least-squares parabola through "
        "the midpoints within 0.03 of the gap of it; the row is the vertex's "
        "column over the gap, measured from the springing stem's centre."),
    "validation (before the population was read)": (
        "on our own builds with the crown stated at 0.50, 0.55, 0.60 and 0.65 "
        "the reader returns, on n / h / u: neutral-grotesque and "
        "demo-contrast 0.485, 0.557, 0.609, 0.643; humanist 0.504, 0.554, "
        "0.590, 0.649.  The tolerance stated before the run was 0.02; the "
        "worst error is 0.015.  The m's arches read 0.470 / 0.470 at a stated "
        "0.50 on neutral-grotesque (0.030 off) and are not landed."),
    "decision rule (stated before the population was read)": (
        "the constructor's midpoint stands unless, for the n's row in a "
        "class, |class mean - 0.5| exceeds both the class's standard "
        "deviation and the instrument's tolerance, 0.02.  If it does not, "
        "the notch's shortfall has another cause and the crown is not "
        "moved to fit a different row."),
    "the rows": (
        "`<letter>_arch_crown_column_over_gap` for n, h and u: the column at "
        "which the arch's centreline crowns, as a fraction of the gap "
        "between its stems' centres from the springing stem."),
}

LETTERS: Tuple[str, ...] = ("n", "h", "u")
LANDED: Tuple[str, ...] = tuple(f"{letter}_arch_crown_column_over_gap" for letter in LETTERS)

DOMAINS: Dict[str, Dict[str, object]] = {
    f"{letter}_arch_crown_column_over_gap": {
        "axis": "h", "cross_subject": False, "domain": "h-position", "space": "centreline",
        "reference": "the gap between the arch's stems' centres", "subject": letter,
        "note": (f"the column at which the {letter}'s arch's centreline crowns (the "
                 "extreme of its vertical ink runs' midpoints), as a fraction of the "
                 "gap between its two stems' centres from the springing stem")}
    for letter in LETTERS
}

#: the reproduction guard's table, filled from the first run over the
#: replication set (see the module docstring).
EXPECTED: Dict[str, Dict[str, float]] = {'h_arch_crown_column_over_gap': {'geometric-representative': 0.530826,
                                  'grotesque-representative': 0.552736,
                                  'humanist-representative': 0.578077,
                                  'serif-representative': 0.640975},
 'n_arch_crown_column_over_gap': {'geometric-representative': 0.530826,
                                  'grotesque-representative': 0.553123,
                                  'humanist-representative': 0.578582,
                                  'serif-representative': 0.638853},
 'u_arch_crown_column_over_gap': {'geometric-representative': 0.530527,
                                  'grotesque-representative': 0.552807,
                                  'humanist-representative': 0.578173,
                                  'serif-representative': 0.637322}}

_COLUMNS = 241
_WINDOW = 0.03


def crown_column(gg, xh: float, letter: str) -> Optional[float]:
    """The arch's crown column over its stems' gap (METHOD), or ``None``."""
    if gg is None or gg.bounds is None or not xh:
        return None
    hangs = letter == "u"
    runs = gg.h_runs((0.75 if hangs else 0.25) * xh)
    if len(runs) != 2:
        return None
    (l0, l1), (r0, r1) = runs
    lc, rc = 0.5 * (l0 + l1), 0.5 * (r0 + r1)
    gap = rc - lc
    if gap <= 0 or r0 <= l1:
        return None
    xs = np.linspace(l1, r0, _COLUMNS)[1:-1]
    mids = []
    for x in xs:
        found = gg.v_runs(float(x))
        if not found:
            mids.append(np.nan)
            continue
        run = min(found, key=lambda r: r[0]) if hangs else max(found, key=lambda r: r[1])
        mids.append(0.5 * (run[0] + run[1]))
    mids = np.array(mids)
    ok = ~np.isnan(mids)
    if ok.sum() < 10:
        return None
    sign = -1.0 if hangs else 1.0
    k = int(np.nanargmax(sign * mids))
    sel = ok & (np.abs(xs - xs[k]) <= _WINDOW * gap)
    if sel.sum() < 5:
        return None
    a, b, _c = np.polyfit(xs[sel], mids[sel], 2)
    if a * sign >= 0.0:
        return None                       # no extreme: the arch does not crown
    column = (-b / (2.0 * a) - lc) / gap
    return round(float(1.0 - column if hangs else column), 6)


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    for letter in LETTERS:
        value = crown_column(profile.g(letter), profile.xh, letter)
        if value is not None and 0.0 < value < 1.0:
            out[f"{letter}_arch_crown_column_over_gap"] = value
    return out


class ArchCrown(probe.Probe):
    """Where an arch's centreline crowns across its stems' gap."""

    module = "measure_arch_crown"
    batch = "arch-crown"
    out = "arch_crown.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("the column at which an arch's centreline crowns, as a fraction "
                  "of the gap between its stems' centres, on n, h and u")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {label:26s} {klass:10s} {len(row)} reading(s)", flush=True)


PROBE = ArchCrown()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
