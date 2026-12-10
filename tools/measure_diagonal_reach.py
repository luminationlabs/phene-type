#!/usr/bin/env python3
"""Official probe: how far a serif reaches past a diagonal stroke's end.

What this probe is for
----------------------
The serif renderer finishes the open end of a diagonal on a metric line --
the tops of v, w, x, y, V, W, X and Y, the feet of x, A and X, the ends of
k's and K's arm and leg -- with the slab it puts on a stem: on a head the
capital head's reach (``I_head_span_over_cap_stem``, 0.92 stems past each
flank), on a foot the stem foot's (``l_foot_left_over_lc_stem``, 0.90).  No
row reads a slab on a diagonal's end at all: ``A_foot_span_over_cap_stem``
reads the whole foot, both wings and the stroke between, and
``A_left_foot_flare_over_cap_stem`` (``tools/measure_slab_sites.py``) only
whether a slab is there.  Neither says how far each wing reaches, nor
whether the wing a diagonal leans over reaches as far as the wing it leans
away from.

The two sides, by geometry
--------------------------
A diagonal leaving a horizontal line makes an acute angle with it on one
side and an obtuse angle on the other.  The **inner** wing is on the acute
side: the side the stroke's centreline moves toward as it leaves the line
into the glyph (v's top-left end: its right wing; x's bottom-left foot: its
right wing; k's arm's top end: its left wing, toward the stem).  The
**outer** wing is on the obtuse side.  A renderer can read the same thing
off its own stroke's direction at the end; nothing here is keyed to a
letter, and the letters below are only where the sites are found.

Pre-registration
----------------
``METHOD`` is the pre-registration document, fixed 2026-12-05 before the
first reading of the population: the sites, the instrument, the rows and
the census.  The instrument was tried first on the serif drafts' own
builds, where the renderer's reach is known, and on no reference face.
``EXPECTED`` is the reproduction guard's table over the replication set
(one face per style class, by ROLE), filled from the first run of this
code over that set.

    python tools/measure_diagonal_reach.py --check   # reproduction guard
    python tools/measure_diagonal_reach.py           # -> diagonal_reach.json
    python tools/measure_diagonal_reach.py --ours DIR  # our <genome>.otf builds
"""
from __future__ import annotations

import json
import math
import os
import sys
from typing import Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np                                    # noqa: E402

import probe                                          # noqa: E402
import measure_wide as mw                             # noqa: E402

WIDE = probe.WIDE
Run = Tuple[float, float]

#: The sites: (character, frame, end, which run).  ``frame`` is ``lc`` (the
#: x-height and the lowercase stem) or ``cap`` (the cap height and the cap
#: stem); ``end`` is the line the stroke ends on, ``top`` (the x-line or the
#: cap line) or ``bottom`` (the baseline); ``which`` picks the stroke's ink
#: run at the sample heights, the leftmost or the rightmost.
SITES: Tuple[Tuple[str, str, str, str], ...] = (
    ("v", "lc", "top", "left"), ("v", "lc", "top", "right"),
    ("w", "lc", "top", "left"), ("w", "lc", "top", "right"),
    ("x", "lc", "top", "left"), ("x", "lc", "top", "right"),
    ("x", "lc", "bottom", "left"), ("x", "lc", "bottom", "right"),
    ("y", "lc", "top", "left"), ("y", "lc", "top", "right"),
    ("k", "lc", "top", "right"), ("k", "lc", "bottom", "right"),
    ("V", "cap", "top", "left"), ("V", "cap", "top", "right"),
    ("W", "cap", "top", "left"), ("W", "cap", "top", "right"),
    ("X", "cap", "top", "left"), ("X", "cap", "top", "right"),
    ("X", "cap", "bottom", "left"), ("X", "cap", "bottom", "right"),
    ("Y", "cap", "top", "left"), ("Y", "cap", "top", "right"),
    ("A", "cap", "bottom", "left"), ("A", "cap", "bottom", "right"),
    ("K", "cap", "top", "right"), ("K", "cap", "bottom", "right"),
)

#: Read and reported per site, never pooled into a row: the R's leg ends in
#: a kick or a curl on many serif faces rather than on a slab.
GUARD_SITES: Tuple[Tuple[str, str, str, str], ...] = (
    ("R", "cap", "bottom", "right"),
)

#: The two sample heights the stroke's flanks are fitted through, and the
#: height the end's ink run is read at, all as fractions of the frame
#: (x-height or cap height) in from the line or from the end's own extreme.
NEAR, FAR, END = 0.20, 0.30, 0.02
#: A run at one sample height more than this many times as wide as at the
#: other holds a second stroke there (the A's bar, at 0.30 of the cap
#: height on four of the six slab faces), and the site is no reading.
WIDER = 1.5
#: The step, in frames, the end's extreme is followed out in.
STEP = 0.0025
#: A stroke whose centre moves less than this many frames between the two
#: sample heights is plumb, not diagonal, and is no reading.
PLUMB = 0.005

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry is measure_wide.WideProfile's, read as exact "
        "scanlines of the flattened outline (h_runs).  The frame F is the "
        "face's x-height (WideProfile.xh) for a lowercase site and its cap "
        "height (WideProfile.cap) for a capital; the stem is WideProfile's "
        "lc_stem or cap_stem, the same pair.  A face that does not draw the "
        "character, or whose site is not found as described, is absent "
        "from that site."),
    "the stroke": (
        "At NEAR = 0.20 F and FAR = 0.30 F in from the line the site ends on "
        "(the x-line or the cap line for a top end, the baseline for a "
        "bottom end), the stroke is the leftmost or the rightmost ink run "
        "(SITES).  Its two flanks are the straight lines through that run's "
        "left ends and through its right ends at the two heights; its centre "
        "the line through the runs' middles.  A centre moving less than "
        "PLUMB = 0.005 F between the two heights is a plumb stroke and no "
        "reading."),
    "the end": (
        "From the NEAR height the stroke is followed toward its line in "
        "steps of 0.0025 F, at each step the run holding the stroke's "
        "extrapolated centre (or, failing that, the run nearest it), until "
        "no run there overlaps the extrapolated flanks: the last height "
        "found is the end's own extreme.  The END run is the run holding "
        "the extrapolated centre at END = 0.02 F inside that extreme."),
    "the reach": (
        "Each wing's reach is how far the END run reaches past the "
        "extrapolated flank on its side taken at the end's extreme (where "
        "the stroke ends: a wing's tip is plumb and a flank leans, so the "
        "flank at the END height would read a slab square on its line one "
        "wing long and the other short), over the frame's stem: negative where the end stops inside its own flank (a cut "
        "end).  The INNER wing is on the side the stroke's centre moves "
        "toward from NEAR to FAR -- the side the stroke leans over as it "
        "leaves its line, the acute angle -- and the OUTER wing on the "
        "other."),
    "the rows": (
        "Per face, each row is the median of that face's readings over the "
        "sites of its frame (SITES; the R's leg, GUARD_SITES, is read and "
        "reported and pooled into no row): "
        "`lc_diagonal_end_inner_reach_over_lc_stem`, "
        "`lc_diagonal_end_outer_reach_over_lc_stem`, "
        "`cap_diagonal_end_inner_reach_over_cap_stem`, "
        "`cap_diagonal_end_outer_reach_over_cap_stem`.  Over the whole "
        "population, so the serif / sans contrast is in the row; verdicts "
        "are tools/analyze_wide.py::analyse run unmodified."),
    "the census": (
        "Reported, not landed: each row's median over the serif class and "
        "over each serif subclass (faces.json `substyle`); the same split "
        "into head (top) and foot (bottom) sites; and each site's own "
        "median over the slab subclass and the serif class, both wings, "
        "over the frame's stem and over the stroke's own thickness (the "
        "runs' mean width at NEAR and FAR times the sine of the centre's "
        "angle).  A renderer that reads a row takes its pooled median; "
        "where the census's head and foot medians differ by more than the "
        "row's serif-class standard deviation, the pooling is reported as "
        "not holding instead."),
    "amended 2026-12-05, after the first run": (
        "The first run read the A's feet on four of the six slab faces at an "
        "angle of about 18 degrees: their bar stands at 0.30 of the cap "
        "height, so the leftmost run at FAR held the leg and the bar "
        "together and the flanks were fitted through the bar's end.  A site "
        "whose run at one sample height is more than WIDER = 1.5 times as "
        "wide as at the other holds a second stroke there and is no "
        "reading.  The heights, the sites and the rows are unchanged; the "
        "amendment is the instrument's fault, found on its own drawing."),
    "the second round (2026-12-05)": (
        "Three LIMB feet -- a diagonal that leaves another stroke along its "
        "length and ends on the baseline -- are landed as rows of their own, "
        "read by the same instrument at the same sites: the R's leg, which "
        "leaves a curve (its bowl), and the K's and the k's legs, which "
        "leave a straight stroke (their arm).  "
        "`R_leg_foot_inner_reach_over_cap_stem`, "
        "`R_leg_foot_outer_reach_over_cap_stem`, "
        "`K_leg_foot_inner_reach_over_cap_stem` and "
        "`k_leg_foot_inner_reach_over_lc_stem`.  The R's two medians were "
        "already in the first run's census (the R's leg was its guard), so "
        "this round lands numbers that were seen, not predicted.  The "
        "decision rule is the slab-site census's, fixed before this round's "
        "rows were computed: an inner wing is drawn at a site in a group "
        "whose median is at least 0.30 stems, none where it is under 0.15, "
        "and between the two the site is unresolved."),
}

POOLED: Tuple[str, ...] = (
    "lc_diagonal_end_inner_reach_over_lc_stem",
    "lc_diagonal_end_outer_reach_over_lc_stem",
    "cap_diagonal_end_inner_reach_over_cap_stem",
    "cap_diagonal_end_outer_reach_over_cap_stem",
)

#: The second round: limb feet read site by site, ``{row: (site, wing)}``.
LIMB_ROWS: Dict[str, Tuple[str, str]] = {
    "R_leg_foot_inner_reach_over_cap_stem": ("R_bottom_right", "inner"),
    "R_leg_foot_outer_reach_over_cap_stem": ("R_bottom_right", "outer"),
    "K_leg_foot_inner_reach_over_cap_stem": ("K_bottom_right", "inner"),
    "k_leg_foot_inner_reach_over_lc_stem": ("k_bottom_right", "inner"),
}

LANDED: Tuple[str, ...] = POOLED + tuple(LIMB_ROWS)


def _domain(frame: str, side: str) -> Dict[str, object]:
    stem = "lowercase" if frame == "lc" else "cap"
    lean = ("leans over (the acute angle)" if side == "inner"
            else "leans away from (the obtuse angle)")
    return {
        "axis": "h", "cross_subject": True, "domain": "length", "space": "ink",
        "reference": f"{stem} stem",
        "subject": f"{frame} diagonal ends",
        "note": (f"how far the ink at a diagonal stroke's end on a metric "
                 f"line reaches past the stroke's extrapolated flank on the "
                 f"side the stroke {lean}, over the {stem} stem: the median "
                 f"over a face's {frame} sites (tools/measure_diagonal_"
                 f"reach.py SITES); 0 for a cut end, a slab's wing on a "
                 f"serif face"),
    }


def _limb_domain(measure: str) -> Dict[str, object]:
    site, wing = LIMB_ROWS[measure]
    stem = "cap" if measure.endswith("cap_stem") else "lowercase"
    return {
        "axis": "h", "cross_subject": False, "domain": "length",
        "space": "ink", "reference": f"{stem} stem",
        "subject": measure.split("_")[0],
        "note": (f"the {wing} wing at the foot of the leg (tools/measure_"
                 f"diagonal_reach.py site {site}): how far the ink reaches "
                 f"past the leg's extrapolated flank on the baseline, over "
                 f"the {stem} stem"),
    }


DOMAINS: Dict[str, Dict[str, object]] = {
    **{m: _domain(m.split("_")[0], m.split("_")[3]) for m in POOLED},
    **{m: _limb_domain(m) for m in LIMB_ROWS}}

#: The reproduction guard's table, ``{measure: {role: value}}`` over the
#: replication set, filled from the first run of this code over that set.
EXPECTED: Dict[str, Dict[str, float]] = {
    "lc_diagonal_end_inner_reach_over_lc_stem": {"grotesque-representative": 0.0446, "humanist-representative": 0.0524, "geometric-representative": 0.0718, "serif-representative": 1.1898},
    "lc_diagonal_end_outer_reach_over_lc_stem": {"grotesque-representative": -0.0656, "humanist-representative": -0.063, "geometric-representative": -0.0758, "serif-representative": 0.4265},
    "cap_diagonal_end_inner_reach_over_cap_stem": {"grotesque-representative": 0.0879, "humanist-representative": 0.0895, "geometric-representative": 0.1277, "serif-representative": 1.1982},
    "cap_diagonal_end_outer_reach_over_cap_stem": {"grotesque-representative": -0.1027, "humanist-representative": -0.0937, "geometric-representative": -0.1278, "serif-representative": 0.5437},
    "R_leg_foot_inner_reach_over_cap_stem": {"grotesque-representative": 0.0841, "humanist-representative": 0.1074, "geometric-representative": 0.1112, "serif-representative": -0.2369},
    "R_leg_foot_outer_reach_over_cap_stem": {"grotesque-representative": -0.0856, "humanist-representative": -0.1085, "geometric-representative": -0.115, "serif-representative": 0.6639},
    "K_leg_foot_inner_reach_over_cap_stem": {"grotesque-representative": 0.1115, "humanist-representative": 0.1337, "geometric-representative": 0.1325, "serif-representative": 1.147},
    "k_leg_foot_inner_reach_over_lc_stem": {"grotesque-representative": 0.0972, "humanist-representative": 0.0956, "geometric-representative": 0.093, "serif-representative": 0.0669},
}


# --------------------------------------------------------------------------
# the instrument
# --------------------------------------------------------------------------

def _pick(runs: Sequence[Run], which: str) -> Optional[Run]:
    if not runs:
        return None
    return runs[0] if which == "left" else runs[-1]


def _holding(runs: Sequence[Run], x: float) -> Optional[Run]:
    """The run holding ``x``, or the nearest one."""
    if not runs:
        return None
    for run in runs:
        if run[0] <= x <= run[1]:
            return run
    return min(runs, key=lambda r: min(abs(r[0] - x), abs(r[1] - x)))


def read_site(g, frame: float, stem: float, end: str, which: str
              ) -> Optional[Dict[str, float]]:
    """One site's two wings (METHOD), or ``None`` where it is not found."""
    if g is None or not frame or not stem:
        return None
    line = frame if end == "top" else 0.0
    inward = -1.0 if end == "top" else 1.0
    y_near = line + inward * NEAR * frame
    y_far = line + inward * FAR * frame
    near, far = _pick(g.h_runs(y_near), which), _pick(g.h_runs(y_far), which)
    if near is None or far is None:
        return None
    if max(near[1] - near[0], far[1] - far[0]) > \
            WIDER * min(near[1] - near[0], far[1] - far[0]):
        return None                    # one of the two runs holds a bar
    dy = y_far - y_near

    def at(a: float, b: float, y: float) -> float:
        return a + (b - a) * (y - y_near) / dy

    def left(y):
        return at(near[0], far[0], y)

    def right(y):
        return at(near[1], far[1], y)

    def centre(y):
        return 0.5 * (left(y) + right(y))

    shift = centre(y_far) - centre(y_near)
    if abs(shift) < PLUMB * frame:
        return None
    # follow the stroke out to its end's own extreme
    extreme = None
    k = 0
    while True:
        y = y_near - inward * k * STEP * frame
        if (y - line) * inward < -0.25 * frame:
            break                                  # far past the line: give up
        runs = g.h_runs(y)
        run = _holding(runs, centre(y))
        if run is None or run[1] < left(y) or run[0] > right(y):
            break
        extreme = y
        k += 1
    if extreme is None or extreme == y_near:
        return None
    y_end = extreme + inward * END * frame
    run = _holding(g.h_runs(y_end), centre(y_end))
    if run is None or run[1] < left(y_end) or run[0] > right(y_end):
        return None
    # the wings are read against the flanks where the stroke ENDS, the
    # line a slab's face lies on: a wing's tip is plumb and a flank leans,
    # so against the flanks at the END height a slab square on its line
    # reads one wing long and the other short by END / tan(angle) frames
    reach_left = left(extreme) - run[0]
    reach_right = run[1] - right(extreme)
    # the stroke leans the way its centre moves going in: that wing is inner
    inner, outer = ((reach_right, reach_left) if shift > 0
                    else (reach_left, reach_right))
    width = 0.5 * ((near[1] - near[0]) + (far[1] - far[0]))
    sine = abs(dy) / math.hypot(dy, shift)
    thick = width * sine
    angle = math.degrees(math.atan2(abs(dy), abs(shift)))
    return {"inner": inner / stem, "outer": outer / stem,
            "inner_thick": inner / thick if thick else float("nan"),
            "outer_thick": outer / thick if thick else float("nan"),
            "angle": angle}


def site_key(site: Tuple[str, str, str, str]) -> str:
    ch, _frame, end, which = site
    return f"{ch}_{end}_{which}"


def read_sites(profile, sites=SITES) -> Dict[str, Dict[str, float]]:
    """``{site key: reading}`` for every site found on one face."""
    out: Dict[str, Dict[str, float]] = {}
    for site in sites:
        ch, frame_name, end, which = site
        frame = profile.xh if frame_name == "lc" else profile.cap
        stem = profile.lc_stem if frame_name == "lc" else profile.cap_stem
        try:
            got = read_site(profile.g(ch), frame, stem, end, which)
        except Exception as exc:                          # noqa: BLE001
            getattr(profile, "failures", []).append(
                f"{site_key(site)}: {type(exc).__name__}: {exc}")
            continue
        if got is not None and all(np.isfinite(v) for v in got.values()):
            out[site_key(site)] = got
    return out


def rows_of(readings: Dict[str, Dict[str, float]]) -> Dict[str, float]:
    """The four per-face rows: medians over each frame's sites (METHOD)."""
    out: Dict[str, float] = {}
    for frame_name in ("lc", "cap"):
        keys = [site_key(s) for s in SITES if s[1] == frame_name]
        stem = "lc_stem" if frame_name == "lc" else "cap_stem"
        for side in ("inner", "outer"):
            values = [readings[k][side] for k in keys if k in readings]
            if values:
                out[f"{frame_name}_diagonal_end_{side}_reach_over_{stem}"] = \
                    round(float(np.median(values)), 6)
    for measure, (site, wing) in LIMB_ROWS.items():
        if site in readings:
            out[measure] = round(float(readings[site][wing]), 6)
    return out


def measure_face(profile) -> Dict[str, float]:
    """``{row: value}`` for one face; the per-site readings are kept on the
    profile for the census."""
    readings = read_sites(profile, SITES + GUARD_SITES)
    profile.diagonal_sites = readings
    return rows_of(readings)


# --------------------------------------------------------------------------
# the census
# --------------------------------------------------------------------------

def _median(values: List[float]) -> Optional[float]:
    return round(float(np.median(values)), 4) if values else None


def census(sites: Dict[str, Dict[str, Dict[str, float]]],
           measures: Dict[str, Dict[str, float]],
           classes: Dict[str, str],
           subclasses: Dict[str, str]) -> Dict[str, object]:
    """The census METHOD names, computed."""
    serif = [k for k in measures if classes.get(k) == "serif"]
    groups = {"serif": serif}
    for sub in ("old-style", "transitional", "slab"):
        groups[sub] = [k for k in serif if subclasses.get(k) == sub]
    out: Dict[str, object] = {"faces": {g: len(v) for g, v in groups.items()}}
    rows: Dict[str, Dict[str, Optional[float]]] = {}
    for measure in LANDED:
        rows[measure] = {g: _median([measures[k][measure] for k in labels
                                     if measure in measures[k]])
                         for g, labels in groups.items()}
    out["rows"] = rows
    split: Dict[str, Dict[str, Optional[float]]] = {}
    for frame_name in ("lc", "cap"):
        for part in ("top", "bottom"):
            keys = [site_key(s) for s in SITES
                    if s[1] == frame_name and s[2] == part]
            for side in ("inner", "outer"):
                cell = {}
                for g, labels in groups.items():
                    per_face = []
                    for label in labels:
                        values = [sites[label][k][side] for k in keys
                                  if k in sites.get(label, {})]
                        if values:
                            per_face.append(float(np.median(values)))
                    cell[g] = _median(per_face)
                split[f"{frame_name}_{part}_{side}"] = cell
    out["head_and_foot"] = split
    per_site: Dict[str, Dict[str, object]] = {}
    for site in SITES + GUARD_SITES:
        key = site_key(site)
        cell: Dict[str, object] = {}
        for g in ("serif", "slab"):
            labels = [k for k in groups[g] if key in sites.get(k, {})]
            cell[g] = {
                "n": len(labels),
                **{q: _median([sites[k][key][q] for k in labels])
                   for q in ("inner", "outer", "inner_thick", "outer_thick",
                             "angle")}}
        per_site[key] = cell
    out["sites"] = per_site
    return out


def our_readings(directory: Optional[str]) -> Dict[str, Dict[str, object]]:
    """Our own ``<genome>.otf`` builds, read with the same instrument."""
    out: Dict[str, Dict[str, object]] = {}
    if not directory:
        return out
    for name in sorted(os.listdir(directory)):
        if not name.endswith(".otf"):
            continue
        profile = mw.WideProfile(os.path.join(directory, name), name[:-4],
                                 "serif", None)
        rows = measure_face(profile)
        out[name[:-4]] = {"rows": rows, "sites": profile.diagonal_sites}
    return out


class DiagonalReach(probe.Probe):
    """How far a serif reaches past a diagonal stroke's end, each wing."""

    module = "measure_diagonal_reach"
    batch = "diagonal-reach"
    out = "diagonal_reach.json"
    landed = LANDED
    keep = "finite"
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("the serif's reach past each flank of a diagonal stroke's "
                  "end, inner and outer, lowercase and capital")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        """The plainer wide profile: this probe reads ink runs only."""
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        self._sites[label] = face.diagonal_sites
        self._subclasses[label] = self._faces.get(label, {}).get("substyle",
                                                                 "?")

    def official_run(self, ours: Optional[str] = None, **kw):
        self._faces = json.load(open(os.path.join(WIDE, "faces.json")))
        self._sites: Dict[str, Dict[str, Dict[str, float]]] = {}
        self._subclasses: Dict[str, str] = {}
        sweep = self.sweep()
        rows, _pop = self.analyse(sweep.measures)
        landed = self.stamp(rows)
        dropped = self.dropped(landed)
        self.report(landed, dropped)
        found = census(self._sites, sweep.measures, sweep.classes,
                       self._subclasses)
        for measure, cell in found["rows"].items():
            print(f"  {measure:44s} " + "  ".join(
                f"{g} {v}" for g, v in cell.items()))
        return self.header(census=found, ours=our_readings(ours),
                           classes=sweep.classes, rows=landed,
                           dropped_rows=dropped,
                           domains=self.domains_for(landed))

    def arguments(self, ap):
        ap.add_argument("--ours", default=None,
                        help="a directory of our <genome>.otf builds, read "
                             "beside the population")
        ap.add_argument("--ours-only", default=None,
                        help="read only a directory of our builds and print")

    def dispatch(self, args):
        if not args.ours_only:
            return None
        print(json.dumps(our_readings(args.ours_only), indent=1))
        return 0

    def run_kwargs(self, args):
        return {"ours": args.ours}


PROBE = DiagonalReach()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
