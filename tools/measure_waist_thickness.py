#!/usr/bin/env python3
"""Official probe: how thick the B's waist is against its outer bars.

What this probe is for
----------------------
The B's two bowls meet the stem at one waist.  Whether that waist is ONE
stroke -- the bowls sharing it, as a single horizontal of the glyph's own
weight -- or two strokes stacked a little apart is a question about ink, and
no row asked it: ``B_waist_over_cap_height`` reads where the waist is, the
counter rows where the counters stop, and neither how thick the ink between
them is.  This probe reads that thickness against the same glyph's top and
bottom bars, so the reading is free of weight, contrast and size: a waist
drawn as one bar of the glyph's horizontal weight reads 1.

Pre-registration
----------------
``METHOD`` is the pre-registration document, fixed before the first official
run.  ``EXPECTED`` is the reproduction guard's table over the replication set
(one medoid per style class, addressed by ROLE), filled from the first run.

    python tools/measure_waist_thickness.py --check   # reproduction guard
    python tools/measure_waist_thickness.py           # -> waist_thickness.json
"""
from __future__ import annotations

import os
import statistics
import sys
from typing import Dict, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import probe                                          # noqa: E402
from measure_settling import SettlingProfile          # noqa: E402

METHOD: Dict[str, str] = {
    "conventions": (
        "Geometry is measure_settling.SettlingProfile's always-simplified "
        "outline (`cg`); ink runs are its exact vertical scanline runs.  A "
        "face that does not draw the B is absent."),
    "the columns": (
        "Five vertical cuts at 0.40, 0.45, 0.50, 0.55 and 0.60 of the B's "
        "ink width from its ink left: between the stem and the bowls' "
        "turns, where the top bar, the waist and the bottom bar are each "
        "crossed once.  A cut that does not cross exactly three ink runs "
        "(a serif, a spur, a waist that is not a bar) gives no reading."),
    "the ratio": (
        "At each cut, the middle run's length over the mean of the top and "
        "bottom runs' lengths: the waist's thickness in units of the same "
        "glyph's outer horizontals, so the stroke weight, the contrast and "
        "the size cancel.  The row is the median of the cuts that read; a "
        "face where none reads is absent."),
    "the row": (
        "`B_waist_thickness_ratio`.  A waist that is one bar of the outer "
        "bars' weight reads 1; two bars stacked a gap apart read 1 plus the "
        "gap over the bar."),
    "the decision rule": (
        "Fixed before the first run.  A build honours the row when its own "
        "reading, by this instrument, lies within its class's standard "
        "deviation of the class mean."),
}

LANDED: Tuple[str, ...] = ("B_waist_thickness_ratio",)

DOMAINS: Dict[str, Dict[str, object]] = {
    "B_waist_thickness_ratio": {
        "axis": "v", "cross_subject": False, "domain": "ratio",
        "space": "ink", "reference": "the B's own top and bottom bars",
        "subject": "B",
        "note": "the vertical ink thickness of the B's waist, between its "
                "counters, over the mean thickness of its top and bottom "
                "bars at the same cuts"},
}

#: the reproduction guard's table, filled from the first run over the
#: replication set (see the module docstring).
EXPECTED: Dict[str, Dict[str, float]] = {
    "B_waist_thickness_ratio": {"geometric-representative": 0.9577,
                                "grotesque-representative": 0.9525,
                                "humanist-representative": 0.9125,
                                "serif-representative": 0.9756}}

#: where the cuts are, as fractions of the ink width from the ink left
CUTS = (0.40, 0.45, 0.50, 0.55, 0.60)


def waist_ratio(g) -> Optional[float]:
    """The B's waist over its outer bars, the median over the cuts (METHOD)."""
    x0, _y0, x1, _y1 = g.bounds
    readings = []
    for fraction in CUTS:
        runs = sorted(g.v_runs(x0 + (x1 - x0) * fraction))
        if len(runs) != 3:
            continue
        bottom, middle, top = runs
        outer = 0.5 * ((top[1] - top[0]) + (bottom[1] - bottom[0]))
        if outer > 0:
            readings.append((middle[1] - middle[0]) / outer)
    return statistics.median(readings) if readings else None


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    g = profile.cg("B")
    if g is None or g.bounds is None:
        return {}
    value = waist_ratio(g)
    return {} if value is None else {"B_waist_thickness_ratio": round(value, 4)}


class WaistThickness(probe.Probe):
    """How thick the B's waist is, against its own outer bars."""

    module = "measure_waist_thickness"
    batch = "waist-thickness"
    out = "waist_thickness.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("how thick the B's waist is: the ink between its counters "
                  "over its top and bottom bars at the same cuts -- one "
                  "shared bar reads 1, two stacked bars more")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return SettlingProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {klass:15s} {len(row)} reading(s)", flush=True)


PROBE = WaistThickness()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
