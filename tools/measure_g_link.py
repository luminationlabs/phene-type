#!/usr/bin/env python3
"""Official probe: the double-storey g's link and loop.

What this probe is for
----------------------
A double-storey g stacks an eye over a loop and joins them with a short
link.  The settling probe (``measure_settling.py::m_binocular_g``) reads the
eye whole -- its counter, its ink box -- and of the rest only the link's
narrowest horizontal cut, the loop's depth and its side reaches.  Where the
loop's top stands, so how far the link has to run between the two storeys,
how tall the loop and its counter are, and how evenly the link carries its
weight, no row read.  All of them show on a specimen: a loop that starts at
the baseline leaves a long neck and a flat loop.  This probe reads them on
the population's ink.

Pre-registration
----------------
``METHOD`` is the pre-registration document, fixed before the first official
run.  ``EXPECTED`` is the reproduction guard's table: the population mean and
the class means per row, to four decimals (aggregates only), filled from the
first run.  The replication set's representatives need not draw a
double-storey g, so the guard sweeps the bound population.

    python tools/measure_g_link.py --check   # reproduction guard
    python tools/measure_g_link.py           # -> g_link.json
"""
from __future__ import annotations

import os
import sys
from typing import Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np                                    # noqa: E402

import probe                                          # noqa: E402
import analyze_wide                                   # noqa: E402
from measure_settling import SettlingProfile, inner_boxes  # noqa: E402

METHOD: Dict[str, str] = {
    "conventions": (
        "Geometry is measure_settling.SettlingProfile's always-simplified "
        "outline (`cg`); ink runs are its exact scanline runs.  Heights are "
        "over the face's x-height, thicknesses over its lowercase stem, as "
        "measure_settling.py's binocular-g rows are."),
    "the form": (
        "Detected by structure, never by name: a face draws a double-storey "
        "g when measure_settling.py's own binocular test finds an EYE (a "
        "counter whose floor stands above 0.25 of the x-height and whose "
        "ceiling above 0.70), and it is that probe's m_binocular_g that "
        "reads the eye, so the eye's ink bottom, ink left and ink right are "
        "exactly the landed g_counter_ink_* rows' quantities.  The LOOP is "
        "the largest other counter whose bottom lies below the baseline and "
        "whose top lies below the eye's counter floor.  A face with an eye "
        "and no such counter draws an open loop and gives only the rows "
        "that do not read the loop (none of these); a face without an eye "
        "is absent."),
    "the loop": (
        "Its ink top is read at the loop counter's own mid-column: the top "
        "of the vertical ink run immediately above the counter (the run "
        "after the white that holds the counter's mid-height).  Skipped "
        "where that run reaches the eye's counter floor: there the link "
        "comes down on the loop's middle and the run's top is not the "
        "loop's.  Its ink height is that top less the glyph's ink bottom.  "
        "Its counter's height and width are the counter's bounding box.  "
        "Its ink width is the glyph's ink extent over the scanlines from "
        "the ink bottom to the baseline or the loop's ink top, whichever is "
        "lower (61 scanlines), where only the loop is drawn."),
    "the link": (
        "Its gap is the eye's ink bottom (g_counter_ink_bottom_over_x_height"
        "'s quantity) less the loop's ink top: the height the link spans "
        "between the two storeys.  Its thickness is read on 25 scanlines "
        "over the middle 0.60 of the gap (0.20 to 0.80 of it, clear of the "
        "joins at both ends): on each scanline with exactly one ink run, the "
        "run's width times the cosine of the centreline's lean there (the "
        "run midpoints' slope, by central differences), so a leaning link "
        "is read square to its stroke.  The least and the greatest of those "
        "are the readings; fewer than five such scanlines give none.  A gap "
        "of zero or less gives no link rows."),
    "the rows": (
        "`g_loop_ink_top_over_x_height`, `g_link_gap_over_x_height`, "
        "`g_loop_ink_height_over_x_height`, "
        "`g_loop_counter_height_over_x_height`, "
        "`g_loop_counter_aspect_ratio` (counter width over counter height, "
        "as o_counter_aspect_ratio is), `g_loop_ink_width_over_x_height`, "
        "`g_loop_ink_width_over_eye_ink_width`, "
        "`g_link_thickness_min_over_lc_stem`, "
        "`g_link_thickness_max_over_lc_stem`.  Readings rounded to four "
        "decimals.  Verdicts are tools/analyze_wide.py::analyse run "
        "unmodified."),
    "the decision rule": (
        "Fixed before the first run.  A build honours a row when its own "
        "reading, by this instrument, lies within its class's standard "
        "deviation of the class mean."),
}

LANDED: Tuple[str, ...] = (
    "g_loop_ink_top_over_x_height",
    "g_link_gap_over_x_height",
    "g_loop_ink_height_over_x_height",
    "g_loop_counter_height_over_x_height",
    "g_loop_counter_aspect_ratio",
    "g_loop_ink_width_over_x_height",
    "g_loop_ink_width_over_eye_ink_width",
    "g_link_thickness_min_over_lc_stem",
    "g_link_thickness_max_over_lc_stem",
)


def _domain(axis: str, domain: str, reference: str, note: str
            ) -> Dict[str, object]:
    return {"axis": axis, "cross_subject": False, "domain": domain,
            "space": "ink", "reference": reference, "subject": "g",
            "note": note}


DOMAINS: Dict[str, Dict[str, object]] = {
    "g_loop_ink_top_over_x_height": _domain(
        "v", "v-position", "x-height",
        "the INK top of the double-storey g's loop: at the loop counter's "
        "mid-column, the top of the ink run immediately above the counter.  "
        "INK, as g.yaml's loop box side is: a box side is an ink extreme.  "
        "Faces whose link comes down on that column are skipped"),
    "g_link_gap_over_x_height": _domain(
        "v", "length", "x-height",
        "the height the double-storey g's link spans: the eye's ink bottom "
        "(g_counter_ink_bottom_over_x_height's quantity) less the loop's "
        "ink top (g_loop_ink_top_over_x_height's)"),
    "g_loop_ink_height_over_x_height": _domain(
        "v", "ink-height", "x-height",
        "the double-storey g's loop from its ink top to the glyph's ink "
        "bottom"),
    "g_loop_counter_height_over_x_height": _domain(
        "v", "counter-span", "x-height",
        "the height of the double-storey g's loop counter, a WHITE span"),
    "g_loop_counter_aspect_ratio": _domain(
        "none", "counter-width", "the counter's own height",
        "the loop counter's width over its height, as o_counter_aspect_ratio "
        "is; the numerator is a WHITE span, not ink"),
    "g_loop_ink_width_over_x_height": _domain(
        "h", "ink-width", "x-height",
        "the double-storey g's loop's ink extent, read below the baseline "
        "and the loop's ink top, where only the loop is drawn"),
    "g_loop_ink_width_over_eye_ink_width": _domain(
        "h", "length-ratio", "the eye's ink width",
        "the loop's ink width over the eye's (g_counter_ink_right less "
        "g_counter_ink_left's quantities, at the eye's mid-height)"),
    "g_link_thickness_min_over_lc_stem": _domain(
        "none", "stroke-thickness", "lowercase stem width",
        "the least thickness of the double-storey g's link, square to its "
        "lean, over the middle 0.60 of the gap it spans"),
    "g_link_thickness_max_over_lc_stem": _domain(
        "none", "stroke-thickness", "lowercase stem width",
        "the greatest thickness of the double-storey g's link, square to "
        "its lean, over the middle 0.60 of the gap it spans"),
}

#: AGGREGATES -- population mean, then the class means, to four decimals.
#: No face is named and no per-face reading appears in this file.
EXPECTED: Dict[str, Dict[str, float]] = {
    "g_loop_ink_top_over_x_height": {"mean": 0.1483, "sans/grotesque": 0.1782, "sans/humanist": 0.1563, "sans/geometric": 0.1831, "serif": 0.1376},
    "g_link_gap_over_x_height": {"mean": 0.1816, "sans/grotesque": 0.1798, "sans/humanist": 0.1689, "sans/geometric": 0.1303, "serif": 0.1871},
    "g_loop_ink_height_over_x_height": {"mean": 0.6282, "sans/grotesque": 0.5732, "sans/humanist": 0.6203, "sans/geometric": 0.6435, "serif": 0.6434},
    "g_loop_counter_height_over_x_height": {"mean": 0.3818, "sans/grotesque": 0.3173, "sans/humanist": 0.3621, "sans/geometric": 0.3855, "serif": 0.4028},
    "g_loop_counter_aspect_ratio": {"mean": 1.7123, "sans/grotesque": 2.0728, "sans/humanist": 1.7126, "sans/geometric": 1.4821, "serif": 1.6302},
    "g_loop_ink_width_over_x_height": {"mean": 0.9611, "sans/grotesque": 0.9668, "sans/humanist": 0.933, "sans/geometric": 0.8988, "serif": 0.969},
    "g_loop_ink_width_over_eye_ink_width": {"mean": 1.2195, "sans/grotesque": 1.2068, "sans/humanist": 1.2117, "sans/geometric": 1.1468, "serif": 1.2271},
    "g_link_thickness_min_over_lc_stem": {"mean": 0.5604, "sans/grotesque": 0.6916, "sans/humanist": 0.6806, "sans/geometric": 0.759, "serif": 0.4904},
    "g_link_thickness_max_over_lc_stem": {"mean": 0.8925, "sans/grotesque": 0.9273, "sans/humanist": 0.9292, "sans/geometric": 1.1498, "serif": 0.8654},
}

#: the scanlines the link's thickness is read on, over the middle of the gap
LINK_LINES, LINK_FROM, LINK_TO, LINK_MIN = 25, 0.20, 0.80, 5
#: the scanlines the loop's ink width is read on
LOOP_LINES = 61


def _bracket_above(runs: Sequence[Tuple[float, float]], at: float):
    """The run just above the white that holds ``at``, or ``None``."""
    for i in range(len(runs) - 1):
        if runs[i][1] <= at <= runs[i + 1][0]:
            return runs[i + 1]
    return None


def _link_thickness(g, lo: float, hi: float) -> Optional[Tuple[float, float]]:
    """(least, greatest) thickness square to the link's lean (METHOD)."""
    ys, centres, widths = [], [], []
    for i in range(LINK_LINES):
        y = lo + (hi - lo) * (LINK_FROM + (LINK_TO - LINK_FROM) * i
                              / (LINK_LINES - 1))
        runs = g.h_runs(y)
        if len(runs) != 1:
            continue
        ys.append(y)
        centres.append((runs[0][0] + runs[0][1]) / 2.0)
        widths.append(runs[0][1] - runs[0][0])
    if len(ys) < LINK_MIN:
        return None
    lean = np.gradient(np.asarray(centres), np.asarray(ys))
    square = np.asarray(widths) / np.sqrt(1.0 + lean ** 2)
    return float(square.min()), float(square.max())


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    eye_rows = profile.m_binocular_g()
    if "g_counter_ink_bottom_over_x_height" not in eye_rows:
        return out
    g = profile.cg("g")
    xh = profile.xh
    x0, y0, x1, y1 = g.bounds
    eye_ink_bottom = eye_rows["g_counter_ink_bottom_over_x_height"] * xh
    eye_ink_width = (eye_rows["g_counter_ink_right_over_ink_width"]
                     - eye_rows["g_counter_ink_left_over_ink_width"]) * (x1 - x0)
    eye_floor = eye_rows["g_counter_counter_bottom_over_x_height"] * xh
    loop = None
    for box in inner_boxes(g):
        if box[1] < 0 and box[3] < eye_floor:
            area = (box[2] - box[0]) * (box[3] - box[1])
            if loop is None or area > loop[0]:
                loop = (area, box)
    if loop is None:
        return out
    ll, lb, lr, lt = loop[1]
    out["g_loop_counter_height_over_x_height"] = round((lt - lb) / xh, 4)
    out["g_loop_counter_aspect_ratio"] = round((lr - ll) / (lt - lb), 4)
    above = _bracket_above(g.v_runs((ll + lr) / 2.0), (lb + lt) / 2.0)
    top: Optional[float] = None
    if above is not None and above[1] < eye_floor:
        top = above[1]
        out["g_loop_ink_top_over_x_height"] = round(top / xh, 4)
        out["g_loop_ink_height_over_x_height"] = round((top - y0) / xh, 4)
    ceiling = min(0.0, top) if top is not None else 0.0
    lefts, rights = [], []
    for i in range(LOOP_LINES):
        runs = g.h_runs(y0 + (ceiling - y0) * i / (LOOP_LINES - 1))
        if runs:
            lefts.append(runs[0][0])
            rights.append(runs[-1][1])
    if lefts:
        width = max(rights) - min(lefts)
        out["g_loop_ink_width_over_x_height"] = round(width / xh, 4)
        if eye_ink_width > 0:
            out["g_loop_ink_width_over_eye_ink_width"] = round(
                width / eye_ink_width, 4)
    if top is not None and eye_ink_bottom > top:
        out["g_link_gap_over_x_height"] = round((eye_ink_bottom - top) / xh, 4)
        link = _link_thickness(g, top, eye_ink_bottom)
        if link is not None and profile.lc_stem:
            out["g_link_thickness_min_over_lc_stem"] = round(
                link[0] / profile.lc_stem, 4)
            out["g_link_thickness_max_over_lc_stem"] = round(
                link[1] / profile.lc_stem, 4)
    return out


def analyse(measures: Dict[str, Dict[str, float]]) -> List[Dict]:
    rows = PROBE.analyse_landed(measures)
    rank = {m: i for i, m in enumerate(LANDED)}
    rows.sort(key=lambda r: rank[r["measure"]])
    return rows


def _aggregates(rows: Sequence[Dict]) -> Dict[str, Dict[str, float]]:
    out: Dict[str, Dict[str, float]] = {}
    for r in rows:
        cell = {"mean": round(float(r["mean"]), 4)}
        for klass in analyze_wide.CLASSES:
            entry = r["classes"].get(klass)
            if entry and entry.get("n"):
                cell[klass] = round(float(entry["mean"]), 4)
        out[r["measure"]] = cell
    return out


def _check() -> int:
    """The pre-registered aggregates reproduce over the bound population."""
    rows = analyse(PROBE.sweep().measures)
    got = _aggregates(rows)
    bad: List[str] = []
    for measure, want in EXPECTED.items():
        have = got.get(measure)
        if have is None:
            bad.append(f"{measure}: not measured")
            continue
        for key, value in want.items():
            if have.get(key) != value:
                bad.append(f"{measure}.{key}: {have.get(key)!r} != {value!r}")
    if bad or not EXPECTED:
        print("REPRODUCTION FAILED:" if bad else "no EXPECTED table")
        for line in bad:
            print("  " + line)
        return 1
    print(f"reproduction: {sum(len(v) for v in EXPECTED.values())} "
          f"pre-registered aggregates reproduced")
    return 0


def _print_expected() -> int:
    rows = analyse(PROBE.sweep().measures)
    print("EXPECTED = {")
    for measure, cell in _aggregates(rows).items():
        body = ", ".join(f'"{k}": {v!r}' for k, v in cell.items())
        print(f'    "{measure}": {{{body}}},')
    print("}")
    return 0


class GLink(probe.Probe):
    """The double-storey g's link and loop."""

    module = "measure_g_link"
    batch = "g-link"
    out = "g_link.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    subset = {m: "faces whose g is binocular" for m in LANDED}
    round_note = ("where the double-storey g's loop starts, so how long its "
                  "link runs, how tall its loop and loop counter stand, and "
                  "how evenly its link carries its weight")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return SettlingProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {klass:15s} {len(row)} reading(s)", flush=True)

    def official_run(self, **kw):
        sweep = self.sweep()
        rows = analyse(sweep.measures)
        landed = self.stamp([dict(r) for r in rows])
        dropped = self.dropped(landed)
        self.report(landed, dropped)
        return self.header(fonts=sweep.measures, classes=sweep.classes,
                           rows=landed, dropped_rows=dropped,
                           domains=self.domains_for(landed))

    check = staticmethod(_check)

    def arguments(self, ap):
        ap.add_argument("--print-expected", action="store_true",
                        help="print the aggregate table this code measures")

    def dispatch(self, args):
        return _print_expected() if args.print_expected else None


PROBE = GLink()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
