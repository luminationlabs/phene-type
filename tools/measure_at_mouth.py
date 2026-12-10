#!/usr/bin/env python3
"""Official probe: the at sign's mouth -- the white gap between the tail's tip
and the sweep's rising side, on the population.

What this probe is for
----------------------
The at sign's sweep leaves the a's stem foot, rises up the right side, goes
over the top, down the left and back along the bottom to its tail, which
ends at the lower right under the sweep's own rising side.  The region the
sweep encloses under the a is open there, between the tail's tip and the
rising side, and the population keeps it open: drawn with the smooth turn
the population reads at the foot (`at_sweep_turn_h_`/`_v_over_cap_height`,
0.15 of cap below the foot junction), our sweep passed within a stroke of
its own tail on one draft build under the uniform-width renderer and
sealed that region -- the description had no way to say how open the
mouth is (2026-09-22).  A mouth that a description states is an
APERTURE (DESCRIPTION-SPEC section 3.4): its terminal is derived from a
declared neutral throat, and the neutral is a tunable read from a
population row.  This probe is that row.

Where it is read
----------------
On the skeleton: the tail's tip is the ridge's lowest free end.  The
sweep's rising side is every ridge pixel more than two lowercase stems of
arc length from the tip along the ridge (the tail's own stroke is nearer)
that lies right of the ink's centre and above the tip; the throat point is
the nearest of them to the tip, and the mouth is the WHITE length of the
chord from the tip to that point -- the ink gap, which is what the
resolver's own throat solver measures on our builds (`_ink_throat`: the
centreline distance less what each side puts into it).

Pre-registration
----------------
``METHOD`` is the pre-registration document, written before the official
run; ``LANDED`` names the row, ``DOMAINS`` types it and ``EXPECTED`` is the
reproduction guard's table over the replication set (one medoid per style
class, addressed by ROLE and never by face name), filled from the first run
of this code over that set.

    python tools/measure_at_mouth.py --check   # reproduction guard
    python tools/measure_at_mouth.py           # -> at_mouth.json

The row reaches ``verdicts.json`` through ``tools/regenerate_evidence.py``.
"""
from __future__ import annotations

import math
import os
import sys
from typing import Dict, List, Optional, Tuple

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import probe                                          # noqa: E402
import measure_wide as mw                             # noqa: E402
import skeleton                                       # noqa: E402
from measure_departure import _walk, _NEIGHBOURS      # noqa: E402  the ridge walker

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry is measure_wide.WideProfile's: the ink bounding "
        "box comes from the ORIGINAL outline and the filled shape is the "
        "nonzero-winding one every other instrument reads.  The row is a "
        "white length over the face's own CAP HEIGHT -- the at sign's frame, "
        "so the neutral throat it binds is in frame spans as the resolver "
        "reads a neutral (the tail's own stroke is still found in lowercase "
        "stems); a face that does not draw the at sign, draws it with an "
        "empty outline, or states no lowercase stem or cap height, is "
        "absent."),
    "the tip": (
        "tools/skeleton.py: the glyph thinned to a one-pixel ridge, its free "
        "ends read by crossing number.  The tail's tip is the LOWEST free "
        "end -- usually one of two, the a's stem top being the other, and "
        "the only one on a face whose a's stem top joins its bowl; a face "
        "whose ridge has no free end is absent."),
    "the rising side": (
        "the ridge walked from the tip for two lowercase stems of arc length "
        "is the tail's own stroke and is excluded; of the remaining ridge "
        "pixels, those right of the ink box's centre and above the tip are "
        "the sweep's rising side, and the throat point is the nearest of "
        "them to the tip.  A face with no such pixel is absent."),
    "the mouth": (
        "the chord from the tip to the throat point, sampled at 200 points "
        "by the nonzero fill: the mouth is the length of its longest WHITE "
        "run, over the cap height -- the ink gap between the tail's tip and "
        "the rising side.  A chord with no white run (the tip touches the "
        "side) reads 0; a chord whose white is more than one run reads the "
        "longest, and states so in `at_mouth_runs`."),
    "the rows": (
        "`at_mouth_gap_over_cap_height`, the population's answer to how open "
        "the at sign's mouth is, bound as the neutral of the counter the "
        "description declares there; `at_mouth_runs` is evidence of the "
        "chord's shape."),
}

LANDED: Tuple[str, ...] = ("at_mouth_gap_over_cap_height", "at_mouth_runs")

DOMAINS: Dict[str, Dict[str, object]] = {
    "at_mouth_gap_over_cap_height": {
        "axis": "none", "cross_subject": False, "domain": "length", "space": "ink",
        "reference": "cap height", "subject": "at",
        "note": ("the white gap between the at sign's tail tip and the sweep's rising "
                 "side, along the chord from the tip to the nearest ridge point of the "
                 "side, over the cap height: the mouth of the region the sweep encloses "
                 "under the a, the neutral throat of the description's aperture there")},
    "at_mouth_runs": {
        "axis": "none", "cross_subject": False, "domain": "count", "space": "ink",
        "reference": "none", "subject": "at",
        "note": "how many white runs the mouth chord crosses; evidence of the chord's shape"},
}

#: the reproduction guard's table, filled from the first run over the
#: replication set (see the module docstring).
EXPECTED: Dict[str, Dict[str, float]] = {'at_mouth_gap_over_cap_height': {'geometric-representative': 0.108145,
                                  'grotesque-representative': 0.151035,
                                  'humanist-representative': 0.161766,
                                  'serif-representative': 0.200424},
 'at_mouth_runs': {'geometric-representative': 1.0,
                   'grotesque-representative': 1.0,
                   'humanist-representative': 1.0,
                   'serif-representative': 1.0}}

_TAIL_STEMS = 2.0


def _inked(gg, x: float, y: float) -> bool:
    return any(lo <= x <= hi for lo, hi in gg.h_runs(y))


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    gg = profile.g("@")
    if gg is None or gg.bounds is None or not profile.lc_stem or not profile.cap:
        return {}
    x0, y0, x1, y1 = gg.bounds
    width, height = x1 - x0, y1 - y0
    if width <= 0 or height <= 0:
        return {}
    graph = skeleton.read(gg)
    skel = graph["skeleton"]
    rows, cols = skel.shape
    ends = graph["ends"]
    if not ends:
        return {}
    h, v = min(ends, key=lambda e: e[1])
    ys, xs = np.nonzero(skel)
    k = int(np.argmin((ys - (1.0 - v) * rows) ** 2 + (xs - h * cols) ** 2))
    tip = (int(ys[k]), int(xs[k]))
    px = profile.lc_stem * cols / width
    tail = set(_walk(skel, tip, None, _TAIL_STEMS * px))
    tip_font = (x0 + tip[1] / cols * width, y0 + (1.0 - tip[0] / rows) * height)
    best: Optional[Tuple[float, Tuple[float, float]]] = None
    for r, c in zip(ys, xs):
        if (int(r), int(c)) in tail:
            continue
        point = (x0 + c / cols * width, y0 + (1.0 - r / rows) * height)
        if point[0] < x0 + 0.5 * width or point[1] <= tip_font[1]:
            continue
        d = math.dist(point, tip_font)
        if best is None or d < best[0]:
            best = (d, point)
    if best is None:
        return {}
    _d, throat = best
    samples = 200
    white: List[float] = []
    run = 0.0
    step = math.dist(tip_font, throat) / samples
    for i in range(samples + 1):
        t = i / samples
        x, y = tip_font[0] + (throat[0] - tip_font[0]) * t, tip_font[1] + (throat[1] - tip_font[1]) * t
        if _inked(gg, x, y):
            if run > 0.0:
                white.append(run)
            run = 0.0
        else:
            run += step
    if run > 0.0:
        white.append(run)
    gap = max(white) if white else 0.0
    return {"at_mouth_gap_over_cap_height": round(gap / profile.cap, 6),
            "at_mouth_runs": float(len(white))}


class AtMouth(probe.Probe):
    """The at sign's mouth, between its tail's tip and its rising side."""

    module = "measure_at_mouth"
    batch = "at-mouth"
    out = "at_mouth.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("the white gap between the at sign's tail tip and the sweep's rising "
                  "side, read on the skeleton and the ink: the mouth the description "
                  "declares there")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {label:26s} {klass:10s} {len(row)} reading(s)", flush=True)


PROBE = AtMouth()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
