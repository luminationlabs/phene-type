#!/usr/bin/env python3
"""Official probe: how long the six's and nine's sides stand upright.

What this probe is for
----------------------
The six's left side runs up out of its loop and turns over the crown into
the head; the nine's right side, turned half round, runs down out of its loop
and turns under the bottom into the tail.  How far that side carries
UPRIGHT before it starts to turn is what makes the digit stand or stoop: a
side that turns early leans the whole stroke over the loop.  No row read it.
``six_outer_extreme_v_over_ink_height`` reads where the side is widest and
the hook-shape rows how the hook turns at its end, and neither how far the
side stands upright above (below) its widest point.  This probe reads that
on the population's ink.

Pre-registration
----------------
``METHOD`` is the pre-registration document, fixed before the first official
run.  ``EXPECTED`` is the reproduction guard's table over the replication set
(one medoid per style class, addressed by ROLE), filled from the first run.

    python tools/measure_side_upright.py --check   # reproduction guard
    python tools/measure_side_upright.py           # -> side_upright.json
"""
from __future__ import annotations

import os
import sys
from typing import Dict, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np                                    # noqa: E402

import probe                                          # noqa: E402
from measure_settling import SettlingProfile          # noqa: E402

METHOD: Dict[str, str] = {
    "conventions": (
        "Geometry is measure_settling.SettlingProfile's always-simplified "
        "outline (`cg`); ink runs are its exact horizontal scanline runs.  "
        "A face that does not draw the glyph is absent."),
    "the side": (
        "201 scanlines at 0.02 to 0.98 of the glyph's ink height.  The six's "
        "side is its LEFT outer edge -- each scanline's first run's left end "
        "-- read from the ink left over the ink width, the scanlines taken "
        "from the bottom up.  The nine's is its RIGHT outer edge -- the last "
        "run's right end -- read from the ink right over the ink width, the "
        "scanlines taken from the TOP down: the nine is read as the six "
        "turned half round.  A scanline with no ink gives the face no "
        "reading."),
    "the upright stretch": (
        "The side's extreme is the first scanline, in that order, whose "
        "reading is least.  From it the scanlines are walked on in the same "
        "order, toward the crown (the six) or the bottom (the nine), to the "
        "first whose reading has receded 0.05 of the ink width or more from "
        "the extreme's.  That scanline's distance from the glyph's ink "
        "bottom (the six) or ink top (the nine), over the ink height, is "
        "the reading: how far the side carries within a twentieth of the "
        "width of upright.  A side that never recedes so far gives no "
        "reading."),
    "the rows": (
        "`six_side_upright_over_ink_height`, "
        "`nine_side_upright_over_ink_height`."),
    "the decision rule": (
        "Fixed before the first run.  A build honours a row when its own "
        "reading, by this instrument, lies within its class's standard "
        "deviation of the class mean."),
}

LANDED: Tuple[str, ...] = (
    "six_side_upright_over_ink_height",
    "nine_side_upright_over_ink_height",
)

DOMAINS: Dict[str, Dict[str, object]] = {
    "six_side_upright_over_ink_height": {
        "axis": "v", "cross_subject": False, "domain": "v-position",
        "space": "ink", "reference": "own ink height", "subject": "six",
        "note": "the height above the six's ink bottom to which its left "
                "outer edge stays within 0.05 of the ink width of its own "
                "extreme, walking up from the extreme"},
    "nine_side_upright_over_ink_height": {
        "axis": "v", "cross_subject": False, "domain": "v-position",
        "space": "ink", "reference": "own ink height", "subject": "nine",
        "note": "the depth below the nine's ink top to which its right "
                "outer edge stays within 0.05 of the ink width of its own "
                "extreme, walking down from the extreme"},
}

#: the reproduction guard's table, filled from the first run over the
#: replication set (see the module docstring).
EXPECTED: Dict[str, Dict[str, float]] = {
    "nine_side_upright_over_ink_height": {"geometric-representative": 0.7496,
                                          "grotesque-representative": 0.7256,
                                          "humanist-representative": 0.4808,
                                          "serif-representative": 0.6008},
    "six_side_upright_over_ink_height": {"geometric-representative": 0.7496,
                                         "grotesque-representative": 0.7256,
                                         "humanist-representative": 0.4904,
                                         "serif-representative": 0.6056}}

#: scanlines, and the recession that ends the upright stretch
ROWS, RECESSION = 201, 0.05


def side_upright(g, turned: bool) -> Optional[float]:
    """How far the side stands upright, over the ink height (METHOD).

    ``turned`` reads the nine: its right edge, from the top down.
    """
    x0, y0, x1, y1 = g.bounds
    width, height = x1 - x0, y1 - y0
    if width <= 0 or height <= 0:
        return None
    levels = np.linspace(0.02, 0.98, ROWS)
    edge = []
    for level in levels:
        runs = g.h_runs((y1 - level * height) if turned
                        else (y0 + level * height))
        if not runs:
            return None
        edge.append(((x1 - runs[-1][1]) if turned else (runs[0][0] - x0))
                    / width)
    extreme = int(np.argmin(edge))
    for index in range(extreme, ROWS):
        if edge[index] - edge[extreme] >= RECESSION:
            return float(levels[index])
    return None


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    for ch, key, turned in (("6", "six_side_upright_over_ink_height", False),
                            ("9", "nine_side_upright_over_ink_height", True)):
        g = profile.cg(ch)
        if g is None or g.bounds is None:
            continue
        value = side_upright(g, turned)
        if value is not None:
            out[key] = round(value, 4)
    return out


class SideUpright(probe.Probe):
    """How long the six's and nine's sides stand upright before they turn."""

    module = "measure_side_upright"
    batch = "side-upright"
    out = "side_upright.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("how far the six's left side and the nine's right side "
                  "carry upright from their widest point before they turn "
                  "into the crown or the bottom")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return SettlingProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {klass:15s} {len(row)} reading(s)", flush=True)


PROBE = SideUpright()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
