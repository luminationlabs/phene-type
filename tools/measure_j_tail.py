#!/usr/bin/env python3
"""Official probe: the lowercase j's tail — its turn, its terminal, its reach.

What `corpus/lowercase/j.yaml` declares for the tail, and what it rests on
-------------------------------------------------------------------------
Three numbers reach j's tail:

* ``turn``'s v — ``{ref: descender, times: seed(j_turn_depth)}``, the height
  at which the stem stops and the arc begins.  A **seed**: 0.35 on the coarse
  grid; ``j_turn_over_descender`` is the row this probe lands for it.
* ``tail.end``'s v — ``level(bottom)`` since 2026-11-30: the end stands
  level with the tail's own bottom, so the arc leaves it along a level run.
  It was ``tunable(tail_descent, evidence:
  free(j_tail_terminal_over_descender))``; that row stays in the artifact
  as evidence and places nothing.
* ``tail.end``'s h — ``left``: the tail's end lands on the frame's left
  limit.  Structural, and this probe measures what the population does
  with the same point (``j_tail_terminal_h_over_ink_width``) and how far the tail
  travels to get there (``j_tail_reach_over_ink_width``).

And one more: the arc's waypoint,
``through: [{h: centre, v: descender}]``.  ``centre``
is a **frame token**, so it was never anybody's choice, and
``j_tail_bottom_h_over_ink_width`` says the population puts the tail's deepest
point at **0.268** of the ink width and **never right of 0.500**.  Ours is at
0.482.

Four rows, over the bound 72-face population, with the class split
every published row carries.  Aggregates only; no per-face attribution in any
published artifact (BOUNDARIES §3).

``--check`` asserts this code reproduces every published number on its
**replication set** -- the subset the
population's own selection rule chooses, one medoid per style class, addressed
by role (``tools/replication.py``) -- and on our own builds.

    python tools/measure_j_tail.py --check   # reproduction guard
    python tools/measure_j_tail.py           # -> refdata/wide/j-tail.json

The rows this probe produces reach ``verdicts.json`` through
``tools/regenerate_evidence.py``, which regenerates that artifact whole from
every probe's ``official_run()``.
"""
from __future__ import annotations

import os
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

import probe                                                   # noqa: E402
from measure_settling import SettlingProfile                   # noqa: E402
from measure_shape_quality import (                            # noqa: E402
    OURS_SEED, _flatten, _runs, build_ours)

ROOT, WIDE, REFDATA = probe.ROOT, probe.WIDE, probe.REFDATA
bound_population = probe.bound_population
BATCH = "j-tail"

#: our own builds, the replication half of the guard: the shipped grotesque
#: genome and the humanist one.
OURS_BUILDS: Tuple[Tuple[str, str, str], ...] = (
    ("grotesque", "grotesque",
     os.path.join(ROOT, "genomes", "shipped", "neutral-grotesque.yaml")),
    ("humanist", "grotesque",
     os.path.join(ROOT, "genomes", "shipped", "humanist.yaml")),
)

#: the band over which j is a stem and nothing else, and where the plumb
#: plateau is read.  Above 0.60 x-height a face may start the stem's own
#: entry; below 0.30 nothing happens to j until the baseline.
PLATEAU_LO, PLATEAU_HI = 0.30, 0.60
#: rows in the downward scan, from the baseline to the ink bottom.
TURN_ROWS = 201
#: how far the left edge must leave the plateau to count as turned, in
#: x-heights.  measure_probe_batch.py's ``l_turn_v_over_x_height`` uses the
#: same 0.02 for the same feature on the tailed l, and this probe keeps it so
#: the two turns are one measurement made twice.
TURN_EPS = 0.02
#: the sensitivity pair reported beside the row and never landed.
TURN_EPS_ALT = (0.01, 0.04)
#: the settling probe's own terminal rule (measure_settling.TAIL_JUMP),
#: reused so this probe's h and the artifact's v describe ONE point.
TAIL_JUMP = 0.05
TERMINAL_ROWS = 200
#: how far below the terminal row the terminal's own h is read, in descenders.
TERMINAL_DROP = 0.01
#: how far above the ink bottom the tail's deepest run is read, in descenders:
#: clear of the extreme itself, where a scanline has no width to speak of.
BOTTOM_RISE = 0.02

NEW_ROWS: Tuple[str, ...] = (
    "j_turn_over_descender",
    "j_tail_terminal_h_over_ink_width",
    "j_tail_reach_over_ink_width",
    "j_tail_bottom_h_over_ink_width",
)

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry comes from SettlingProfile.cg() (always "
        "overlap-simplified).  The glyph's frame is the union of its "
        "CONTOURS' bounding boxes and every within-glyph ratio is over that "
        "box; the descender is the FACE's own declared descender depth, the "
        "reference the `times: ... of descender` form is stated in and the "
        "one the three published j rows already use.  The "
        "stem is the run at 0.50 x-height (SettlingProfile.stem_edges, "
        "pick=right, j's stem being its rightmost run there).  Our own "
        "geometry is the built font's outlines, flattened at 32 steps per "
        "cubic, always `--renderer grotesque --seed 7`."),
    "j_turn_over_descender": (
        "j.yaml's own construction -- 'where the stem stops and the tail "
        "begins' -- read exactly as the tailed l's turn is read "
        "(measure_probe_batch.py, `l_turn_v_over_x_height`): the height at "
        "which the stem's LEFT ink edge leaves its straight plumb plateau.  "
        "The plateau is the median of the left edge over 0.30-0.60 x-height, "
        "where j is a stem and nothing else; the edge is then read on 201 "
        "rows from the baseline down to the ink bottom, taken from the run "
        "that still contains the stem's own axis so a detached terminal "
        "cannot be mistaken for the turn, and the turn is the first row whose "
        "left edge has moved more than 0.02 x-height from the plateau -- the "
        "same 0.02 the l probe uses.  Reported over the face's descender "
        "depth, POSITIVE downward: the times-of-descender multiplier the "
        "description's `{ref: descender, times: ...}` form states.  An ink "
        "tangent point sits BELOW the centreline node that produces it, "
        "which is the offset l_turn_v_over_x_height's `as:` note records for "
        "the same device; the ours column measures ours by the same rule so "
        "the two are compared like with like.  Readings at 0.01 and 0.04 "
        "x-height ride beside it in the JSON as `turn_eps_*`, diagnostic and "
        "never landed."),
    "j_tail_terminal_h_over_ink_width": (
        "the tail terminal's own ink, from ink-left, over the glyph's own "
        "ink width.  The terminal is where the published "
        "`j_tail_terminal_over_descender` puts it -- walking up from the ink "
        "bottom in 200 rows, the row at which the leftmost ink jumps RIGHT by "
        "0.05 of the ink width (measure_settling.TAIL_JUMP), i.e. where the "
        "tail's ink stops -- so the artifact's v and this h describe ONE "
        "point.  The h is the leftmost ink one hundredth of a descender below "
        "that row.  0 is a tail whose terminal IS the glyph's leftmost ink "
        "(what j.yaml's `h: ink(0.0)` draws); positive is a tail that hooks "
        "back up and to the right of its own furthest reach.  A face whose "
        "tail never lets go of the left side has no terminal row and is "
        "skipped, not guessed at -- the same count of 58 the published row "
        "reads, by the same rule."),
    "j_tail_reach_over_ink_width": (
        "how far left of the stem the tail travels: the stem's left edge at "
        "0.50 x-height minus the glyph's leftmost ink anywhere below the "
        "baseline, over the glyph's own ink width.  The published "
        "`j_tail_left_travel_over_descender` is the same numerator over the "
        "descender; this row states it over the WIDTH, which is the domain "
        "j.yaml's two h placements are in (`h: axis` against `h: ink(0.0)`) "
        "and the domain `j_stem_axis_over_ink_width` is already stated in."),
    "j_tail_bottom_h_over_ink_width": (
        "the arc waypoint's own reading: the horizontal centre of the tail's "
        "ink at its deepest -- the midpoint of the WIDEST run one fiftieth of "
        "a descender above the ink bottom, clear of the extreme itself where "
        "a scanline has no width to speak of -- from ink-left, over the "
        "glyph's own ink width.  j.yaml writes that waypoint `{h: centre, "
        "v: descender}`, and a horizontal run's midpoint at the bottom of a "
        "stroke that is horizontal there IS the stroke's centreline, so this "
        "row and the placement are in ONE domain; our own build reads 0.4824 "
        "against an authored 0.5, which is the 2% rise and nothing else.  "
        "g.yaml's header states the same quantity for the same device over "
        "the v1 fit set ('the deepest point of the tail is at h 0.43-0.57 in "
        "all three, which is what through {h 0.50, v descender} already "
        "gives') -- for g, whose tail is a different letter's."),
    "diagnostics": (
        "Never landed, per face in the JSON: `depth_over_descender` and "
        "`terminal_over_descender` (the two published rows, recomputed as a "
        "cross-check that this tool reads the same glyph the artifact does), "
        "`stem_over_width`, `plateau_over_width`, and the two alternate turn "
        "thresholds."),
}

#: Expected readings, four significant places, over the replication set.
#: The reference columns are the REPLICATION SET's roles -- which face each
#: role resolves to is the selection rule's answer, recomputed from the
#: population at run time (``tools/replication.py``) -- and they are FIXED:
#: they move only if this code or that answer moves.  ``None`` is a face the
#: probe's own guards skip: the geometric representative's j has no turn and
#: no terminal row, because its tail never leaves the stem's plumb.
#:
#: The two ``ours`` columns are LIVE reproduction guards on our own builds.
#: The ``diagnosis`` and ``was`` numbers beside them are what the same guard
#: read before j's dials and its ledger rows were settled, kept because
#: deleting the number a guard was written against destroys what it guards;
#: a ``was`` list is oldest first.  Re-read 2026-11-30 when the j's tail end
#: came to stand level with its own bottom (the turn and reach cells had
#: already drifted from the recorded column).
EXPECTED: Dict[str, Dict[str, Optional[float]]] = {
    "j_turn_over_descender": {
        "grotesque-representative": 0.4256,
        "humanist-representative": 0.4787,
        "geometric-representative": None,
        "serif-representative": 0.46,
        "ours/grotesque": 0.6529,          # diagnosis: 0.6554; was 0.5867
        "ours/humanist": 0.6398},          # diagnosis: 0.6403; was 0.5715, 0.5821
    "j_tail_terminal_h_over_ink_width": {
        "grotesque-representative": 0.0,
        "humanist-representative": 0.0349,
        "geometric-representative": None,
        "serif-representative": 0.1339,
        "ours/grotesque": 0.0,             # diagnosis: 0.0001; was 0.0001
        "ours/humanist": 0.0034},          # diagnosis: 0.3123; was 0.3186, 0.3309
    "j_tail_reach_over_ink_width": {
        "grotesque-representative": 0.4575,
        "humanist-representative": 0.508,
        "geometric-representative": 0.0,
        "serif-representative": 0.6357,
        "ours/grotesque": 0.5848,          # diagnosis: 0.5932; was 0.5932, 0.5905
        "ours/humanist": 0.5837},          # diagnosis: 0.595; was 0.5955, 0.5882
    "j_tail_bottom_h_over_ink_width": {
        "grotesque-representative": 0.1632,
        "humanist-representative": 0.2693,
        "geometric-representative": 0.5,
        "serif-representative": 0.3195,
        "ours/grotesque": 0.2582,          # diagnosis: 0.4824; was 0.3296, 0.3348
        "ours/humanist": 0.2638},          # diagnosis: 0.4869; was 0.2943, 0.2973
}

#: The bound population's aggregates over the 72-face text-face
#: population: the landed rows' own numbers, which can only move if this code
#: or the population moves.
EXPECTED_POPULATION: Dict[str, Dict[str, float]] = {
    "j_turn_over_descender": {"n": 71, "mean": 0.4832, "min": 0.25,
                              "max": 0.7},
    "j_tail_terminal_h_over_ink_width": {"n": 58, "mean": 0.0498, "min": 0.0,
                                     "max": 0.1867},
    "j_tail_reach_over_ink_width": {"n": 72, "mean": 0.5696, "min": 0.0,
                                "max": 0.7476},
    "j_tail_bottom_h_over_ink_width": {"n": 72, "mean": 0.2682, "min": 0.0301,
                                   "max": 0.5},
}


# --------------------------------------------------------------------------
# the probe
# --------------------------------------------------------------------------

def _left_of_stem_run(runs: Sequence[Tuple[float, float]],
                      axis: float) -> Optional[float]:
    """The left edge of the run that still contains the stem's own axis."""
    for a, b in runs:
        if a <= axis <= b:
            return a
    return None


def probe_j(runs_at: Callable[[float], Sequence[Tuple[float, float]]],
            x0: float, x1: float, y0: float, xh: float, dsc: float,
            stem: Tuple[float, float]) -> Dict[str, float]:
    """Every quantity of this probe from one scanline function over j."""
    width = x1 - x0
    out: Dict[str, float] = {}
    if width <= 0 or xh <= 0 or dsc <= 0 or y0 >= 0:
        return out
    sl, sr = stem
    axis = (sl + sr) / 2.0
    out["stem_over_width"] = (sr - sl) / width
    out["depth_over_descender"] = -y0 / dsc

    # -- the plumb plateau, over the band where j is a stem and nothing else
    plateau_rows = []
    for i in range(41):
        y = xh * (PLATEAU_LO + (PLATEAU_HI - PLATEAU_LO) * i / 40.0)
        got = _left_of_stem_run(runs_at(y), axis)
        if got is not None:
            plateau_rows.append(got)
    if not plateau_rows:
        return out
    plateau = float(np.median(plateau_rows))
    out["plateau_over_width"] = (plateau - x0) / width

    # -- the turn: the first row below the baseline whose left edge has left
    #    that plateau by more than eps
    def turn_at(eps_xh: float) -> Optional[float]:
        for i in range(TURN_ROWS):
            y = -(-y0) * i / (TURN_ROWS - 1)
            got = _left_of_stem_run(runs_at(y), axis)
            if got is None:
                return -y / dsc          # the stem's run is gone: it turned
            if plateau - got > eps_xh * xh:
                return -y / dsc
        return None

    got = turn_at(TURN_EPS)
    if got is not None:
        out["j_turn_over_descender"] = got
    for eps in TURN_EPS_ALT:
        alt = turn_at(eps)
        if alt is not None:
            out[f"turn_eps_{eps}"] = alt

    # -- the tail's furthest reach left of the stem
    far = None
    for i in range(TURN_ROWS):
        y = y0 + (0.0 - y0) * i / (TURN_ROWS - 1)
        runs = runs_at(y)
        if runs and (far is None or runs[0][0] < far):
            far = runs[0][0]
    if far is not None:
        out["j_tail_reach_over_ink_width"] = (sl - far) / width

    # -- the terminal: the settling probe's rule, and this probe's h at the
    # same point
    def ink_left(y: float) -> Optional[float]:
        runs = runs_at(y)
        return runs[0][0] if runs else None

    prev = ink_left(y0 + 1e-6)
    top: Optional[float] = None
    for i in range(1, TERMINAL_ROWS + 1):
        y = y0 + (0.0 - y0) * i / TERMINAL_ROWS
        v = ink_left(y)
        if v is None:
            top = y
            break
        if prev is not None and v - prev > TAIL_JUMP * width:
            top = y - (0.0 - y0) / TERMINAL_ROWS
            break
        prev = v
    if top is not None:
        out["terminal_over_descender"] = top / dsc
        at = ink_left(top - TERMINAL_DROP * dsc)
        if at is not None:
            out["j_tail_terminal_h_over_ink_width"] = (at - x0) / width

    # -- the arc waypoint: where the tail is, horizontally, at its deepest
    bottom = runs_at(y0 + BOTTOM_RISE * dsc)
    if bottom:
        run = max(bottom, key=lambda r: r[1] - r[0])
        out["j_tail_bottom_h_over_ink_width"] = (
            (run[0] + run[1]) / 2.0 - x0) / width
    return out


def measure_face(profile: SettlingProfile) -> Dict[str, float]:
    g = profile.cg("j")
    if g is None or g.bounds is None or not profile.desc or not profile.xh:
        return {}
    stem = profile.stem_edges("j", 0.50, "right")
    if stem is None or stem[1] <= stem[0]:
        return {}
    x0, y0, x1, _ = g.bounds
    return probe_j(g.h_runs, x0, x1, y0, float(profile.xh),
                   abs(float(profile.desc)), (stem[0], stem[1]))


def measure_ours(result) -> Dict[str, float]:
    glyph = result.resolved["j"]
    frame = glyph.frame
    polys = _flatten(result.outlines["j"], steps=32)
    xs = [p[0] for c in polys for p in c]
    ys = [p[1] for c in polys for p in c]

    def runs_at(y: float):
        return _runs(polys, y, 0)

    stem_runs = runs_at(frame.x_height * 0.50)
    if not stem_runs:
        return {}
    sl, sr = stem_runs[-1]
    return probe_j(runs_at, min(xs), max(xs), min(ys), float(frame.x_height),
                   abs(float(frame.descender)), (sl, sr))


# --------------------------------------------------------------------------
# reports
# --------------------------------------------------------------------------

def _print_rows(rows: Sequence[Dict], missing: Sequence[str]) -> None:
    for r in rows:
        classes = " ".join(
            f"{k[:4]} {v['mean']:.4f} (n {v['n']})"
            for k, v in sorted(r["classes"].items()) if v.get("n"))
        print(f"  {r['verdict']:9s} {r['measure']:30s} n {r['n']:2d}  "
              f"mean {r['mean']:7.4f}  sd {r['sd']:6.4f}  "
              f"[{r['min']:7.4f}, {r['max']:7.4f}]  eta2 {r['eta2']:.3f}")
        print(f"      {classes}")
    for measure in missing:
        print(f"  DROPPED   {measure}: too sparse for the landing bar")


DOMAINS: Dict[str, Dict[str, object]] = {
    "j_turn_over_descender": {
        "axis": "v",
        "cross_subject": False,
        "domain": "v-position",
        "note": ("where the stem's LEFT INK EDGE leaves its plumb plateau -- "
                 "the tailed l's own construction for the same feature "
                 "(l_turn_v_over_x_height), over the FACE's descender, the "
                 "reference V2 §2.6's `times: ... of descender` form is "
                 "stated in.  An ink tangent point sits below the centreline "
                 "node that produces it"),
        "reference": "descender depth",
        "space": "ink",
        "subject": "j",
    },
    "j_tail_terminal_h_over_ink_width": {
        "axis": "h",
        "cross_subject": False,
        "domain": "h-position",
        "note": ("the tail terminal's own ink from ink-left, over the "
                 "glyph's own ink width, read at the row batch 0b's "
                 "j_tail_terminal_over_descender calls the terminal: the two "
                 "rows are the h and the v of ONE point.  0 is a terminal "
                 "that IS the glyph's leftmost ink"),
        "reference": "own ink width",
        "space": "ink",
        "subject": "j",
    },
    "j_tail_bottom_h_over_ink_width": {
        "axis": "h",
        "cross_subject": False,
        "domain": "h-position",
        "note": ("the horizontal centre of the tail's ink at its deepest -- "
                 "the midpoint of the widest run a fiftieth of a descender "
                 "above the ink bottom -- from ink-left, over the glyph's own "
                 "ink width.  The arc waypoint j.yaml writes `{h: centre, "
                 "v: descender}`, read off the population; a bottom run's "
                 "midpoint is the stroke's own centreline, so the row and the "
                 "placement are in one domain"),
        "reference": "own ink width",
        "space": "ink",
        "subject": "j",
    },
    "j_tail_reach_over_ink_width": {
        "axis": "h",
        "cross_subject": False,
        "domain": "length",
        "note": ("the stem's left edge at 0.50 x-height minus the glyph's "
                 "leftmost ink below the baseline, over the glyph's own ink "
                 "width -- j_tail_left_travel_over_descender's numerator "
                 "over the width instead of the descender"),
        "reference": "own ink width",
        "space": "ink",
        "subject": "j",
    },
}


def population_report(measures: Dict[str, Dict[str, float]],
                      classes: Dict[str, str]) -> Dict[str, object]:
    """Aggregates for the diagnostic quantities, which never become rows."""
    out: Dict[str, object] = {}
    names = sorted({m for row in measures.values() for m in row})
    for name in names:
        if name in NEW_ROWS:
            continue
        vals = [row[name] for row in measures.values() if name in row]
        if len(vals) < 2:
            continue
        by_class: Dict[str, List[float]] = {}
        for label, row in measures.items():
            if name in row:
                by_class.setdefault(classes[label], []).append(row[name])
        out[name] = {
            "n": len(vals),
            "min": round(float(min(vals)), 4),
            "max": round(float(max(vals)), 4),
            "mean": round(float(np.mean(vals)), 4),
            "sd": round(float(np.std(vals)), 4),
            "classes": {k: {"n": len(v), "mean": round(float(np.mean(v)), 4)}
                        for k, v in sorted(by_class.items())},
        }
    return out


class JTail(probe.Probe):
    """The lowercase j's tail."""

    module = "measure_j_tail"
    batch = BATCH
    out = "j-tail.json"
    landed = NEW_ROWS
    keep = "landed"
    order = "landed"
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = "the lowercase j's tail: its turn, its terminal, its reach"
    population_note = (probe.REPLICATION_NOTE
                       + probe.ours_note(OURS_SEED, OURS_BUILDS, ROOT))

    measure_face = staticmethod(measure_face)
    report = staticmethod(_print_rows)

    def official_run(self, **kw):
        sweep = self.sweep()
        rows, _pop = self.analyse(sweep.measures)
        landed = self.stamp(rows)
        dropped = self.dropped(landed)
        _print_rows(landed, dropped)

        # j's builds differ by GENOME, not by renderer: the shared
        # `build_ours` pins the renderer and takes the genome.
        ours = self.ours(measure_ours, OURS_BUILDS,
                         lambda r, g: build_ours(genome_path=g))
        refs = {label: measure_face(p)
                for label, p in self.replication_profiles()}

        print("\nours, against the population's own rows:")
        for measure in NEW_ROWS:
            row = next((r for r in landed if r["measure"] == measure), None)
            mine = "  ".join(f"{n} {ours[n].get(measure, float('nan')):.4f}"
                             for n in ours)
            if row:
                print(f"  {measure:30s} mean {row['mean']:7.4f}   "
                      f"ours: {mine}")

        return self.header(
            ours=ours, replication_set=refs, fonts=sweep.measures,
            diagnostics=population_report(sweep.measures, sweep.classes),
            rows=landed, dropped_rows=dropped,
            domains=self.domains_for(landed))

    def check(self) -> int:
        """Assert this code reproduces every number in ``EXPECTED``."""
        bad: List[str] = []

        def want(name, got, expect) -> None:
            got_r = round(got, 4) if isinstance(got, float) else got
            if got_r != expect:
                bad.append(f"{name}: {got_r!r} != {expect!r}")
            print(f"  [{'OK ' if got_r == expect else 'BAD'}] "
                  f"{name:52s} {got_r}")

        print("the replication set")
        faces = {label: measure_face(p)
                 for label, p in self.replication_profiles()}
        for name, renderer, genome in OURS_BUILDS:
            faces[f"ours/{name}"] = measure_ours(
                build_ours(genome_path=genome))
        for measure, column in EXPECTED.items():
            for face, expect in column.items():
                if face not in faces:
                    print(f"  -- {face}: not on disk; skipped")
                    continue
                want(f"{face}/{measure}", faces[face].get(measure), expect)

        print("the bound population")
        if not os.path.exists(os.path.join(WIDE, "metrics-wide2.json")):
            print("  -- refdata/wide/ is not populated; skipped")
        else:
            got = self.sweep(banner=None).measures
            for measure, expect in EXPECTED_POPULATION.items():
                vals = [row[measure] for row in got.values() if measure in row]
                want(f"{measure}.n", float(len(vals)), float(expect["n"]))
                if vals:
                    want(f"{measure}.mean", float(np.mean(vals)),
                         expect["mean"])
                    want(f"{measure}.min", float(min(vals)), expect["min"])
                    want(f"{measure}.max", float(max(vals)), expect["max"])

        if bad:
            print("\nREPRODUCTION FAILED:")
            for line in bad:
                print("  " + line)
            return 1
        print("\nall reproduced")
        return 0


PROBE = JTail()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
