#!/usr/bin/env python3
"""Official probe: where the single-storey g's tail turns off its stem.

What this probe is for
----------------------
A single-storey g's stem runs down past the baseline and turns left into
its tail.  ``corpus/lowercase/g.yaml`` draws that turn as one arc quadrant
from a node on the stem's right limit to the tail's bottom, and the node's
height decides how tall the quadrant stands against its width: a node low
on the stem leaves a long plumb run and a short, wide quadrant, a turn
squarer than the bowl above it.  The settling and sample probes read the
tail's depth, its terminal and the bowl's bottom; none reads where the
turn starts.  This probe reads it on the population's ink.

The instrument
--------------
The outer (right) edge of the stem and tail, from 0.30 of the x-height
down to the tail's bottom, as its inset from the stem's plumb edge over
the quadrant's width.  The arc is drawn as a superellipse quadrant
(``resolver/curves.py``), so the construction's own model is fitted to
that profile: a quadrant whose top stands at some height on the plumb edge
and whose other end is the tail's bottom, with its exponent free.  The
fitted top is the row; the fitted exponent and the inset at half the
tail's depth ride beside it.  A profile, fitted with the construction's
own model, rather than one column (PLAN, 2026-09-28).

Pre-registration
----------------
``METHOD`` is the pre-registration document, fixed before the first
official run.  ``EXPECTED`` is the reproduction guard's table: the
population mean and the class means per row, to four decimals
(aggregates only), filled from the first run.  The replication set's
representatives need not draw a single-storey g, so the guard sweeps the
bound population.

    python tools/measure_g_tail.py --check   # reproduction guard
    python tools/measure_g_tail.py           # -> g_tail.json
"""
from __future__ import annotations

import os
import sys
from typing import Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np                                    # noqa: E402

import probe                                          # noqa: E402
import analyze_wide                                   # noqa: E402
from measure_settling import SettlingProfile          # noqa: E402
from measure_seed_queue import _single_storey_g       # noqa: E402

METHOD: Dict[str, str] = {
    "conventions": (
        "Geometry is measure_settling.SettlingProfile's always-simplified "
        "outline (`cg`); ink runs are its exact scanline runs.  Heights are "
        "over the face's descender depth (`desc`, the deepest lowercase "
        "ink), the reference g.yaml's `{ref: descender, times: ...}` form "
        "is stated in and the one g_tail_terminal_over_descender already "
        "uses; positive is DOWNWARD from the baseline, as "
        "j_turn_over_descender is."),
    "the form": (
        "Detected by structure, never by name: a face draws a single-storey "
        "g when measure_seed_queue.py's `_single_storey_g` (the settling "
        "probe's binocular test, reused) finds no eye, and its ink reaches "
        "below 0.15 of the x-height.  Every other face is absent."),
    "the profile": (
        "The stem's plumb edge is the median of the rightmost run's right "
        "end over 31 scanlines from 0.20 to 0.50 of the x-height.  The "
        "tail's bottom is the midpoint of the widest run one fiftieth of a "
        "descender above the ink bottom (j_tail_bottom_h_over_ink_width's "
        "rule).  On 81 scanlines from 0.30 of the x-height down to three "
        "hundredths of a descender above the ink bottom, the inset is the "
        "plumb edge less the rightmost run's right end, over the plumb edge "
        "less the bottom's midpoint: 0 on the plumb, 1 at the bottom's "
        "column.  A scanline with no ink gives no reading for the face."),
    "the fit": (
        "The arc's own model: an outer edge that is a superellipse "
        "quadrant from a top on the plumb edge to the bottom, inset "
        "1 - (1 - s**n)**(1/n) where s is the depth below the top over the "
        "top's height above the ink bottom (0 above the top).  The top and "
        "the exponent n are fitted by least squares on a grid -- top from "
        "-0.80 to +0.80 descenders in steps of 0.01, n from 1.60 to 5.00 in "
        "steps of 0.05 -- then refined on a grid a tenth as fine around the "
        "best cell.  The quadrant's top on the outer edge stands where the "
        "centreline's does, since the edge is the centreline offset "
        "square to a vertical tangent there."),
    "the rows": (
        "`g_tail_turn_over_descender`: the fitted top, positive downward, "
        "in descenders.  `g_tail_outer_inset_mid_over_turn_width`: the "
        "inset at half the ink depth, read off the profile, no fit.  "
        "Readings rounded to four decimals.  The fitted exponent and the "
        "fit's rms ride beside them in the sidecar, never landed.  Verdicts "
        "are tools/analyze_wide.py::analyse run unmodified."),
    "the decision rule": (
        "Fixed before the first run.  A build honours a row when its own "
        "reading, by this instrument, lies within its class's standard "
        "deviation of the class mean."),
}

LANDED: Tuple[str, ...] = (
    "g_tail_turn_over_descender",
    "g_tail_outer_inset_mid_over_turn_width",
)


def _domain(axis: str, domain: str, reference: str, space: str, note: str
            ) -> Dict[str, object]:
    return {"axis": axis, "cross_subject": False, "domain": domain,
            "space": space, "reference": reference, "subject": "g",
            "note": note}


DOMAINS: Dict[str, Dict[str, object]] = {
    "g_tail_turn_over_descender": _domain(
        "v", "v-position", "descender depth", "centreline",
        "where the single-storey g's tail turns off its stem: the top of "
        "the superellipse quadrant fitted to the stem's and tail's outer "
        "edge, positive downward from the baseline, in descenders.  The "
        "quadrant's top on the edge stands where the centreline's turn "
        "does, so it is the height g.yaml's `turn` node states"),
    "g_tail_outer_inset_mid_over_turn_width": _domain(
        "h", "h-position", "the turn's own width", "ink",
        "how far the stem's and tail's outer edge has left the stem's plumb "
        "edge at half the g's ink depth, over the plumb edge less the "
        "tail's bottom column: 0 still plumb, 1 at the bottom's column"),
}

#: AGGREGATES -- population mean, then the class means, to four decimals.
#: No face is named and no per-face reading appears in this file.
EXPECTED: Dict[str, Dict[str, float]] = {
    "g_tail_turn_over_descender": {"mean": -0.0828, "sans/grotesque": -0.1111, "sans/humanist": -0.0768, "sans/geometric": -0.072, "serif": -0.058},
    "g_tail_outer_inset_mid_over_turn_width": {"mean": 0.1104, "sans/grotesque": 0.1113, "sans/humanist": 0.0927, "sans/geometric": 0.1214, "serif": 0.1062},
}

#: the profile: where it is read and how finely
PLATEAU_FROM, PLATEAU_TO, PLATEAU_LINES = 0.20, 0.50, 31
PROFILE_TOP, PROFILE_LINES, PROFILE_FLOOR = 0.30, 81, 0.03
BOTTOM_RISE = 0.02
#: the fit's coarse grid
TOP_LO, TOP_HI, TOP_STEP = -0.80, 0.80, 0.01
N_LO, N_HI, N_STEP = 1.60, 5.00, 0.05
#: a face draws a descending tail when its ink reaches this far down
TAIL_DEPTH = 0.15


def _model(ys: np.ndarray, top: float, bottom: float, n: float) -> np.ndarray:
    s = np.clip((top - ys) / (top - bottom), 0.0, 1.0)
    return 1.0 - (1.0 - s ** n) ** (1.0 / n)


def _fit(ys: np.ndarray, insets: np.ndarray, bottom: float, dsc: float
         ) -> Tuple[float, float, float]:
    """``(top in descenders, positive up; exponent; rms)`` by grid search."""
    def search(tops, ns):
        best = None
        for t in tops:
            top = t * dsc
            if top <= bottom:
                continue
            for n in ns:
                err = float(np.mean((_model(ys, top, bottom, n) - insets) ** 2))
                if best is None or err < best[0]:
                    best = (err, float(t), float(n))
        return best

    def grid(lo, hi, step):
        return np.round(np.arange(lo, hi + step / 2, step), 6)

    coarse = search(grid(TOP_LO, TOP_HI, TOP_STEP), grid(N_LO, N_HI, N_STEP))
    _, t0, n0 = coarse
    fine = search(grid(t0 - TOP_STEP, t0 + TOP_STEP, TOP_STEP / 10),
                  grid(max(N_LO, n0 - N_STEP), n0 + N_STEP, N_STEP / 10))
    err, top, n = fine
    return top, n, float(np.sqrt(err))


def read_tail(g, xh: float, dsc: float) -> Dict[str, float]:
    """The readings over one scanline-capable outline (METHOD)."""
    out: Dict[str, float] = {}
    if g is None or g.bounds is None or xh <= 0 or dsc <= 0:
        return out
    x0, y0, x1, y1 = g.bounds
    if y0 > -TAIL_DEPTH * xh:
        return out
    edges = []
    for i in range(PLATEAU_LINES):
        runs = g.h_runs(xh * (PLATEAU_FROM + (PLATEAU_TO - PLATEAU_FROM)
                              * i / (PLATEAU_LINES - 1)))
        if runs:
            edges.append(runs[-1][1])
    if not edges:
        return out
    plateau = float(np.median(edges))
    floor_runs = g.h_runs(y0 + BOTTOM_RISE * dsc)
    if not floor_runs:
        return out
    widest = max(floor_runs, key=lambda r: r[1] - r[0])
    bottom_x = (widest[0] + widest[1]) / 2.0
    span = plateau - bottom_x
    if span <= 0:
        return out
    ys = np.linspace(PROFILE_TOP * xh, y0 + PROFILE_FLOOR * dsc, PROFILE_LINES)
    insets = []
    for y in ys:
        runs = g.h_runs(float(y))
        if not runs:
            return out
        insets.append((plateau - runs[-1][1]) / span)
    top, n, rms = _fit(ys, np.asarray(insets), y0, dsc)
    out["g_tail_turn_over_descender"] = round(-top, 4)
    mid = g.h_runs(y0 / 2.0)
    if mid:
        out["g_tail_outer_inset_mid_over_turn_width"] = round(
            (plateau - mid[-1][1]) / span, 4)
    out["fit_exponent"] = round(n, 4)
    out["fit_rms"] = round(rms, 4)
    return out


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    if _single_storey_g(profile) is not True or not profile.desc:
        return {}
    return read_tail(profile.cg("g"), float(profile.xh),
                     abs(float(profile.desc)))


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


def _diagnostics(measures: Dict[str, Dict[str, float]],
                 classes: Dict[str, str]) -> Dict[str, object]:
    """Aggregates of the readings that never become rows."""
    out: Dict[str, object] = {}
    for name in ("fit_exponent", "fit_rms"):
        by: Dict[str, List[float]] = {}
        for label, row in measures.items():
            if name in row:
                by.setdefault(classes[label], []).append(row[name])
        vals = [v for vs in by.values() for v in vs]
        if vals:
            out[name] = {
                "n": len(vals), "mean": round(float(np.mean(vals)), 4),
                "sd": round(float(np.std(vals)), 4),
                "classes": {k: {"n": len(v),
                                "mean": round(float(np.mean(v)), 4)}
                            for k, v in sorted(by.items())}}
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


class GTail(probe.Probe):
    """Where the single-storey g's tail turns off its stem."""

    module = "measure_g_tail"
    batch = "g-tail"
    out = "g_tail.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    subset = {m: "faces whose g is single-storey" for m in LANDED}
    round_note = ("where the single-storey g's tail turns off its stem: the "
                  "top of the quadrant fitted to its outer edge, and how far "
                  "that edge has left the plumb at half the tail's depth")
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
                           diagnostics=_diagnostics(sweep.measures,
                                                    sweep.classes),
                           rows=landed, dropped_rows=dropped,
                           domains=self.domains_for(landed))

    check = staticmethod(_check)

    def arguments(self, ap):
        ap.add_argument("--print-expected", action="store_true",
                        help="print the aggregate table this code measures")

    def dispatch(self, args):
        return _print_expected() if args.print_expected else None


PROBE = GTail()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
