#!/usr/bin/env python3
"""Official probe: how a bowl enters its stem -- where its centreline
crosses the stem's edge, at what angle, how thin it is there, and over how
long a stretch it comes back to its own weight.

What this probe is for
----------------------
``tools/measure_stem_past_bowl.py`` reads how far a stem's free end stands
past where its bowl's outer edge leaves it: the population draws a spur of
0.7-0.8 of a stem (grotesque class) where the sans builds draw a stub of a
tenth.  That row says THAT the join differs and not HOW.  A construction
that is to draw the population's join needs the join's own quantities, read
on the bowl's side of the stem where the bowl is a stroke of its own:

* where the bowl's CENTRELINE crosses the stem's edge, which on the sans
  builds stands at 0.10 of the x-height and on the references about a
  quarter;
* the angle it crosses at -- about 60 degrees off the horizontal on the
  references, 23 on the builds, whose bowls leave their stems along them;
* how thin the bowl is as it crosses: about 0.6 of a stem on the
  references, against 0.9 on the builds;
* how long a stretch of the bowl it takes to come back to its own weight.

The attach-band rows (``<l>_attach_lo_``/``_hi_over_x_height``) read the
counter's side of the same join and ``b_attach_skeleton_lo_over_x_height``
the medial axis; neither reads the bowl as a stroke.

Pre-registration
----------------
``METHOD`` is the pre-registration document.  It was written after a pilot
over the sans faces (the pilot fixed the columns' spacing and showed that a
twentieth of a stem off the edge reads the crotch's own rounding into the
thickness on the builds, so the weight is read at a quarter stem) and before
the first official run.  ``EXPECTED`` is the reproduction guard's table over
the replication set (one medoid per style class, addressed by ROLE), filled
from the first run.

    python tools/measure_bowl_entry.py --check   # reproduction guard
    python tools/measure_bowl_entry.py           # -> bowl_entry.json
"""
from __future__ import annotations

import math
import os
import sys
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import probe                                          # noqa: E402
import measure_wide as mw                             # noqa: E402
from measure_stem_past_bowl import SITES              # noqa: E402

#: the vertical scanlines outside the stem's bowl-side edge, in stems
COLUMNS: Tuple[float, ...] = tuple(round(0.05 + 0.1 * i, 2) for i in range(25))
#: the two columns the crossing is extrapolated from, and the weight's column
NEAR, FAR, WEIGHT_AT = 0.05, 0.25, 0.25
#: the ease lengths the reach is fitted over, in stems (a fit at either end
#: of the grid is no reading)
REACH_GRID: Tuple[float, ...] = tuple(round(0.5 + 0.1 * i, 1) for i in range(56))
#: the far columns the bowl's own weight is read from (the greatest of them)
FAR_COLUMNS = 5

METHOD: Dict[str, str] = {
    "conventions": (
        "Geometry is measure_wide.WideProfile's glyph (its overlap-removed "
        "outline where the raw one overlaps); vertical ink runs are its "
        "exact scanline runs.  Every length is over the face's own "
        "lowercase stem (WideProfile.lc_stem) and every height over its "
        "x-height.  A face that does not draw the letter, or states no "
        "x-height or lowercase stem, is absent."),
    "the sites": (
        "Those of tools/measure_stem_past_bowl.py: the join at the stem's "
        "FREE end -- a b d's foot, p q's top -- with the stem located "
        "exactly as that probe locates it (one horizontal scanline across "
        "the stem alone; its bowl-side edge is the run's end that faces the "
        "bowl)."),
    "the bowl's columns": (
        "Vertical scanlines at 0.05, 0.15, ... 2.45 stems outside the "
        "stem's bowl-side edge (25 columns).  In each, the bowl's run is "
        "the ink run nearest the stem's free end: the lowest at a foot, the "
        "highest at a top.  Its midpoint is the bowl's centreline there.  A "
        "face with a column that finds no ink is absent from every row of "
        "that site."),
    "the crossing": (
        "`<l>_bowl_entry_v_over_x_height`: the centreline extrapolated "
        "linearly from the columns at 0.05 and 0.25 stems to the edge "
        "itself, measured from the line the stem's free end stands on -- "
        "up from the baseline at a foot, down from the x-height at a top -- "
        "over the x-height.  Outside 0 to 1 the face is absent."),
    "the angle": (
        "`<l>_bowl_entry_angle_deg`: the angle off the horizontal of the "
        "line through the centreline at those two columns, in degrees, "
        "0 to 90.  Outside it the face is absent."),
    "the weight": (
        "`<l>_bowl_entry_weight_over_lc_stem`: the bowl's run at a quarter "
        "stem outside the edge, times the cosine of the centreline's angle "
        "there (from its neighbouring columns), over the lowercase stem: "
        "the stroke's thickness square to its own course.  A quarter stem "
        "and not a twentieth, because the crotch's own rounding reaches a "
        "twentieth of a stem off the edge and is a fillet's, not the "
        "stroke's (the pilot)."),
    "the reach": (
        "`<l>_bowl_entry_reach_over_lc_stem`: the thickness in every "
        "column, read as the weight is; arc length along the centreline "
        "polyline from the first column, in stems; the model t(s) = t_far - "
        "(t_far - t_0) * r(s / L), where r is the smoothstep relief (1 at "
        "0, 0 at 1 and beyond, flat at both ends), t_0 the first column's "
        "thickness and t_far the greatest of the last five; L the grid "
        "value 0.5, 0.6, ... 6.0 stems with the least squared error.  A "
        "best fit at either end of the grid is no reading and the face is "
        "absent."),
    "the decision rule": (
        "Fixed before the first run.  A build honours a row when its own "
        "reading, by this instrument, lies within its class's standard "
        "deviation of the class mean."),
}

LANDED: Tuple[str, ...] = tuple(
    f"{ch}_bowl_entry_{what}" for ch in SITES
    for what in ("v_over_x_height", "angle_deg", "weight_over_lc_stem",
                 "reach_over_lc_stem"))


def _domains() -> Dict[str, Dict[str, object]]:
    out: Dict[str, Dict[str, object]] = {}
    for ch, (end, _side) in SITES.items():
        line = "baseline" if end == "foot" else "x-height"
        out[f"{ch}_bowl_entry_v_over_x_height"] = {
            "axis": "v", "cross_subject": False, "domain": "v-position",
            "space": "centreline", "reference": "x-height", "subject": ch,
            "note": (f"the midpoint of the {ch}'s bowl's ink run, i.e. the "
                     f"stroke's own centreline, where it crosses its stem's "
                     f"edge at the stem's {end}, measured from the {line}")}
        out[f"{ch}_bowl_entry_angle_deg"] = {
            "axis": "none", "cross_subject": False, "domain": "angle",
            "space": "centreline", "reference": "degrees (no denominator)",
            "subject": ch,
            "note": (f"the angle off the horizontal of the {ch}'s bowl's "
                     f"CENTRELINE where it crosses its stem's edge at the "
                     f"stem's {end}")}
        out[f"{ch}_bowl_entry_weight_over_lc_stem"] = {
            "axis": "none", "cross_subject": False,
            "domain": "stroke-thickness", "space": "ink",
            "reference": "lowercase stem", "subject": ch,
            "note": (f"the {ch}'s bowl's thickness square to its course a "
                     f"quarter stem outside its stem's edge at the stem's "
                     f"{end}")}
        out[f"{ch}_bowl_entry_reach_over_lc_stem"] = {
            "axis": "none", "cross_subject": False, "domain": "length",
            "space": "centreline", "reference": "lowercase stem",
            "subject": ch,
            "note": (f"the arc length of the {ch}'s bowl, from its stem's "
                     f"edge at the stem's {end}, over which a smoothstep "
                     f"ease brings its thickness back to its own weight -- "
                     f"the fitted ease length")}
    return out


DOMAINS = _domains()

#: the reproduction guard's table, filled from the first run over the
#: replication set (see the module docstring).
EXPECTED: Dict[str, Dict[str, float]] = {
    "a_bowl_entry_v_over_x_height": {"geometric-representative": 0.1905, "grotesque-representative": 0.2238, "humanist-representative": 0.176, "serif-representative": 0.2066},
    "a_bowl_entry_angle_deg": {"geometric-representative": 47.5884, "grotesque-representative": 59.488, "humanist-representative": 40.909, "serif-representative": 44.4734},
    "a_bowl_entry_weight_over_lc_stem": {"geometric-representative": 0.7565, "grotesque-representative": 0.5399, "humanist-representative": 0.4983, "serif-representative": 0.3107},
    "a_bowl_entry_reach_over_lc_stem": {"geometric-representative": 2.3, "grotesque-representative": 2.0, "humanist-representative": 2.6},
    "b_bowl_entry_v_over_x_height": {"geometric-representative": 0.2786, "grotesque-representative": 0.2878, "humanist-representative": 0.177, "serif-representative": 0.2125},
    "b_bowl_entry_angle_deg": {"geometric-representative": 62.4473, "grotesque-representative": 66.2079, "humanist-representative": 46.6127, "serif-representative": 50.7471},
    "b_bowl_entry_weight_over_lc_stem": {"geometric-representative": 0.6734, "grotesque-representative": 0.4972, "humanist-representative": 0.5099, "serif-representative": 0.2986},
    "b_bowl_entry_reach_over_lc_stem": {"geometric-representative": 2.5, "grotesque-representative": 2.8, "humanist-representative": 2.1, "serif-representative": 2.4},
    "d_bowl_entry_v_over_x_height": {"geometric-representative": 0.2786, "grotesque-representative": 0.2879, "humanist-representative": 0.2128, "serif-representative": 0.2177},
    "d_bowl_entry_angle_deg": {"geometric-representative": 62.4491, "grotesque-representative": 66.3308, "humanist-representative": 47.0015, "serif-representative": 50.8686},
    "d_bowl_entry_weight_over_lc_stem": {"geometric-representative": 0.6729, "grotesque-representative": 0.4993, "humanist-representative": 0.5081, "serif-representative": 0.282},
    "d_bowl_entry_reach_over_lc_stem": {"geometric-representative": 2.5, "grotesque-representative": 2.8, "humanist-representative": 2.8, "serif-representative": 2.6},
    "p_bowl_entry_v_over_x_height": {"geometric-representative": 0.2778, "grotesque-representative": 0.2911, "humanist-representative": 0.2086, "serif-representative": 0.2117},
    "p_bowl_entry_angle_deg": {"geometric-representative": 62.4961, "grotesque-representative": 65.867, "humanist-representative": 47.1435, "serif-representative": 48.2626},
    "p_bowl_entry_weight_over_lc_stem": {"geometric-representative": 0.6742, "grotesque-representative": 0.4957, "humanist-representative": 0.5115, "serif-representative": 0.3108},
    "p_bowl_entry_reach_over_lc_stem": {"geometric-representative": 2.3, "grotesque-representative": 2.7, "humanist-representative": 2.8, "serif-representative": 2.7},
    "q_bowl_entry_v_over_x_height": {"geometric-representative": 0.2778, "grotesque-representative": 0.2912, "humanist-representative": 0.1668, "serif-representative": 0.207},
    "q_bowl_entry_angle_deg": {"geometric-representative": 62.4979, "grotesque-representative": 65.9899, "humanist-representative": 44.6664, "serif-representative": 48.7279},
    "q_bowl_entry_weight_over_lc_stem": {"geometric-representative": 0.6738, "grotesque-representative": 0.4981, "humanist-representative": 0.558, "serif-representative": 0.3314},
    "q_bowl_entry_reach_over_lc_stem": {"geometric-representative": 2.4, "grotesque-representative": 2.6, "humanist-representative": 2.3, "serif-representative": 2.6},
}


def _relief(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return 1.0 - (3.0 * x * x - 2.0 * x * x * x)


def bowl_entry(profile, ch: str) -> Optional[Dict[str, float]]:
    """The four readings for one letter (METHOD), or ``None``."""
    end, side = SITES[ch]
    g = profile.g(ch)
    stem = profile.lc_stem
    if g is None or g.bounds is None or not stem or not profile.xh:
        return None
    x0, y0, x1, y1 = g.bounds
    if ch in "bd":
        level = 0.5 * (profile.xh + y1)
    elif ch in "pq":
        level = 0.5 * (y0 + 0.0)
    else:
        level = 0.72 * profile.xh
    runs = g.h_runs(level)
    if not runs:
        return None
    left, right = runs[0] if ch in "bp" else runs[-1]
    edge, outward = (right, 1.0) if side == "left" else (left, -1.0)
    columns: List[Tuple[float, float, float]] = []      # (x, mid, run)
    for offset in COLUMNS:
        x = edge + outward * offset * stem
        found = g.v_runs(x)
        if not found:
            return None
        run = (min(found, key=lambda r: r[0]) if end == "foot"
               else max(found, key=lambda r: r[1]))
        columns.append((x, 0.5 * (run[0] + run[1]), run[1] - run[0]))
    index = {offset: i for i, offset in enumerate(COLUMNS)}
    near, far = columns[index[NEAR]], columns[index[FAR]]
    slope = (far[1] - near[1]) / (far[0] - near[0])
    at_edge = near[1] - slope * (near[0] - edge)
    height = (at_edge / profile.xh if end == "foot"
              else (profile.xh - at_edge) / profile.xh)
    angle = math.degrees(math.atan(abs(slope)))

    def thickness(i: int) -> float:
        j0, j1 = max(0, i - 1), min(len(columns) - 1, i + 1)
        local = (columns[j1][1] - columns[j0][1]) / (columns[j1][0] - columns[j0][0])
        return columns[i][2] * math.cos(math.atan(abs(local))) / stem

    weight = thickness(index[WEIGHT_AT])
    arc = [0.0]
    for a, b in zip(columns, columns[1:]):
        arc.append(arc[-1] + math.hypot(b[0] - a[0], b[1] - a[1]) / stem)
    thick = [thickness(i) for i in range(len(columns))]
    t0, t_far = thick[0], max(thick[-FAR_COLUMNS:])
    best: Optional[Tuple[float, float]] = None
    for reach in REACH_GRID:
        error = sum((t_far - (t_far - t0) * _relief(s / reach) - t) ** 2
                    for s, t in zip(arc, thick))
        if best is None or error < best[0]:
            best = (error, reach)
    out: Dict[str, float] = {}
    if 0.0 <= height <= 1.0 and 0.0 < angle < 90.0:
        out["v_over_x_height"] = height
        out["angle_deg"] = angle
        out["weight_over_lc_stem"] = weight
    if best is not None and REACH_GRID[0] < best[1] < REACH_GRID[-1]:
        out["reach_over_lc_stem"] = best[1]
    return out


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    for ch in SITES:
        found = bowl_entry(profile, ch)
        for what, value in (found or {}).items():
            out[f"{ch}_bowl_entry_{what}"] = round(value, 4)
    return out


class BowlEntry(probe.Probe):
    """How a bowl enters its stem."""

    module = "measure_bowl_entry"
    batch = "bowl-entry"
    out = "bowl_entry.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("how a bowl enters its stem at the stem's free end: where "
                  "its centreline crosses the edge, at what angle, how thin "
                  "it is there and over how long a stretch it recovers")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {klass:15s} {len(row)} reading(s)", flush=True)


PROBE = BowlEntry()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
