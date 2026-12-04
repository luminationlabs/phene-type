#!/usr/bin/env python3
"""Official probe: how heavy a tail is through its turn.

What this probe is for
----------------------
A ``tail`` edge takes a reference weight from the weight law
(``model/weight.py``; ARCHITECTURE §7.2): the stem's, where a ``bowl`` or
``loop`` edge takes ``$bowl.weight`` times the stem, and the contrast law
thins either as its centreline turns horizontal.  Nothing measured says
which a tail is drawn at -- the stem's weight, the round's, or thinner, like
a horizontal run.  This probe reads it on the population's ink, at the
tails the population draws by structure: the single-storey g's tail, the
j's tail, the y's tail, the t's foot, the J's hook, the comma's tail and the
question mark's tail.

The instrument
--------------
One reader for every site.  The tail's OUTER edge -- the edge on the turn's
convex side -- is walked from a point on the plain stroke above the turn,
down through the turn, and at each point the stroke's thickness is read
along the edge's inward normal, and the edge's direction as an angle from
the plumb: 0 running straight down the stem, 90 running horizontally at
the turn's bottom.  The thickness where the edge first runs at 45 degrees
and where it first runs horizontal is read over the face's stem, and
separately over the same reading on the face's round -- the o's (the O's,
for a capital-framed site) lower right quadrant, walked down from its right
extreme by the same reader -- so a tail drawn as heavy as the round reads 1
there whatever the face's contrast.

Pre-registration
----------------
``METHOD`` is the pre-registration document, fixed before the first
official run.  ``EXPECTED`` is the reproduction guard's table, filled from
the first run: population and class means per row, four decimals.

    python tools/measure_tail_weight.py --check   # reproduction guard
    python tools/measure_tail_weight.py           # -> tail_weight.json
"""
from __future__ import annotations

import math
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
        "outline (`cg`), flattened, resampled every fortieth of a stem.  "
        "Heights are over the site's own frame: the x-height for g j y t "
        "and the comma, the cap height for J and the question mark.  A "
        "lowercase-framed site is read over the lowercase stem and the o, a "
        "capital-framed one over the cap stem and the O (WideProfile's "
        "lc_stem and cap_stem)."),
    "the sites": (
        "Named by structure.  g: the single-storey g only "
        "(measure_seed_queue.py's `_single_storey_g`), its stem's right edge "
        "from 0.30 of the x-height down into the tail.  j: the stem's right "
        "edge from 0.30 of the x-height down.  y: the right stroke's outer "
        "edge from 0.50 of the x-height down.  t: the glyph mirrored left "
        "for right, so its foot turns as the others do; the stem's left edge "
        "from 0.30 of the x-height down.  J: the stem's right edge from 0.50 "
        "of the cap height down.  question: the right edge from the "
        "rightmost ink above the dot's top down.  comma: the right edge from "
        "half way up the ink above the baseline down.  The o and the O: the "
        "outer edge from its right extreme at half its ink height down.  A "
        "plain stroke's edge is the median of the rightmost run's right end "
        "over 31 scanlines from 0.20 to 0.50 of the frame (0.40 to 0.70 for "
        "J); the walk starts at the outline point nearest that edge at the "
        "start height and goes the way the outline goes down."),
    "the walk": (
        "The edge's direction at a point is the chord from three samples "
        "behind to three ahead; its angle phi from the plumb is "
        "atan2(-dx, -dy) in degrees, 0 running down and 90 running left.  "
        "The thickness at a point is the distance along the inward normal "
        "to the first crossing of the outline, kept when the crossing's "
        "midpoint lies in ink and the distance is over a tenth of a stem.  "
        "The walk ends when the edge first runs at 95 degrees or more, at a "
        "corner (the outline's own direction turning more than 20 degrees "
        "from one sample to the next: a cut end), or after three times the frame's "
        "height of edge.  A reading at an angle is the thickness where the "
        "walk FIRST reaches that angle, interpolated between the two samples "
        "either side; a walk that ends first gives no reading there, so a "
        "straight tail (a y drawn as a straight limb, a t with no foot) "
        "reads nothing at the bottom and is absent from that row."),
    "the rows": (
        "For each site s: `s_tail_weight_45_over_lc_stem` (cap_stem for J "
        "and question), the thickness where the outer edge runs at 45 "
        "degrees over the stem; `s_tail_weight_bottom_over_lc_stem`, the "
        "same where it first runs horizontal; `s_tail_weight_45_over_o_45` "
        "(O_45 for J and question), over the round's own 45-degree reading, "
        "and `s_tail_weight_bottom_over_o_bottom`, over the round's bottom.  "
        "The question mark's and the comma's tails do not run horizontal "
        "and carry the 45-degree rows only.  The round itself: "
        "`o_round_weight_45_over_lc_stem`, `o_round_weight_bottom_over_lc_"
        "stem` and the O's over the cap stem.  Readings rounded to four "
        "decimals; the least thickness between the walk's first 10 and "
        "first 90 degrees rides in the sidecar, never landed.  Verdicts are "
        "tools/analyze_wide.py::analyse run unmodified, a row over the faces "
        "that draw its site landing as a subset."),
    "the decision rule": (
        "Fixed before the first run.  A tail is drawn at the round's weight "
        "where its rows over the round read 1 within the class's sd at both "
        "angles in every class; at the stem's where they read the stem's "
        "rows over the round's (1 / bowl.weight); neither where they read "
        "otherwise, and then the rows over the stem are the tail's own "
        "values.  Whether the contrast axis thins a tail as it thins the "
        "round is read off the bottom rows: a tail thinned like the round "
        "keeps its row over the round's bottom flat across the classes' "
        "contrast."),
}

#: (site, character, frame, round, start height, plateau band, mirrored,
#:  reads the bottom)
SITES: Tuple[Tuple[str, str, str, str, float, Tuple[float, float], bool, bool], ...] = (
    ("g", "g", "x", "o", 0.30, (0.20, 0.50), False, True),
    ("j", "j", "x", "o", 0.30, (0.20, 0.50), False, True),
    ("y", "y", "x", "o", 0.50, (0.50, 0.80), False, True),
    ("t", "t", "x", "o", 0.30, (0.20, 0.50), True, True),
    ("J", "J", "cap", "O", 0.50, (0.40, 0.70), False, True),
    ("question", "?", "cap", "O", None, None, False, False),
    ("comma", ",", "x", "o", None, None, False, False),
)


def _rows_for(site: str, frame: str, bottom: bool) -> Tuple[str, ...]:
    stem = "lc_stem" if frame == "x" else "cap_stem"
    rnd = "o" if frame == "x" else "O"
    out = [f"{site}_tail_weight_45_over_{stem}"]
    if bottom:
        out.append(f"{site}_tail_weight_bottom_over_{stem}")
    out.append(f"{site}_tail_weight_45_over_{rnd}_45")
    if bottom:
        out.append(f"{site}_tail_weight_bottom_over_{rnd}_bottom")
    return tuple(out)


ROUND_ROWS: Tuple[str, ...] = (
    "o_round_weight_45_over_lc_stem", "o_round_weight_bottom_over_lc_stem",
    "O_round_weight_45_over_cap_stem", "O_round_weight_bottom_over_cap_stem",
)

LANDED: Tuple[str, ...] = tuple(
    m for s in SITES for m in _rows_for(s[0], s[2], s[7])) + ROUND_ROWS


def _domain(subject: str, reference: str, note: str) -> Dict[str, object]:
    return {"axis": "none", "cross_subject": False, "domain": "weight",
            "space": "ink", "reference": reference, "subject": subject,
            "note": note}


def _domains() -> Dict[str, Dict[str, object]]:
    out: Dict[str, Dict[str, object]] = {}
    for site, char, frame, rnd, *_ in SITES:
        for m in _rows_for(site, frame, SITES[[s[0] for s in SITES].index(site)][7]):
            where = ("where its outer edge runs at 45 degrees" if "_45_" in m
                     else "where its outer edge first runs horizontal")
            if m.endswith("stem"):
                ref = "lowercase stem" if frame == "x" else "cap stem"
            else:
                ref = f"the {rnd}'s own reading by the same walk"
            out[m] = _domain(site, ref,
                             f"the thickness of the {site}'s tail along its "
                             f"outer edge's inward normal, {where}")
    for m in ROUND_ROWS:
        rnd = m[0]
        where = ("where its outer edge runs at 45 degrees" if "_45_" in m
                 else "at its bottom")
        out[m] = _domain(rnd, "lowercase stem" if rnd == "o" else "cap stem",
                         f"the {rnd}'s thickness along its outer edge's "
                         f"inward normal in its lower right quadrant, {where}")
    return out


DOMAINS = _domains()

#: AGGREGATES -- population mean, then the class means, to four decimals.
#: No face is named and no per-face reading appears in this file.
EXPECTED: Dict[str, Dict[str, float]] = {
    "g_tail_weight_45_over_lc_stem": {"mean": 0.9577, "sans/grotesque": 0.953, "sans/humanist": 0.9685, "sans/geometric": 0.9653, "serif": 0.9364},
    "g_tail_weight_bottom_over_lc_stem": {"mean": 0.8516, "sans/grotesque": 0.8454, "sans/humanist": 0.8295, "sans/geometric": 0.8947, "serif": 0.795},
    "g_tail_weight_45_over_o_45": {"mean": 1.0018, "sans/grotesque": 0.9931, "sans/humanist": 1.0166, "sans/geometric": 0.9971, "serif": 1.0111},
    "g_tail_weight_bottom_over_o_bottom": {"mean": 0.9983, "sans/grotesque": 0.9934, "sans/humanist": 0.9933, "sans/geometric": 0.9848, "serif": 1.0449},
    "j_tail_weight_45_over_lc_stem": {"mean": 0.8454, "sans/grotesque": 1.0117, "sans/humanist": 0.9413, "sans/geometric": 0.9888, "serif": 0.6974},
    "j_tail_weight_bottom_over_lc_stem": {"mean": 0.8006, "sans/grotesque": 0.8807, "sans/humanist": 0.8887, "sans/geometric": 0.8913, "serif": 0.6986},
    "j_tail_weight_45_over_o_45": {"mean": 0.9566, "sans/grotesque": 1.0702, "sans/humanist": 1.0114, "sans/geometric": 1.0229, "serif": 0.8679},
    "j_tail_weight_bottom_over_o_bottom": {"mean": 1.1799, "sans/grotesque": 1.0457, "sans/humanist": 1.1306, "sans/geometric": 0.9871, "serif": 1.3216},
    "y_tail_weight_45_over_lc_stem": {"mean": 0.8449, "sans/grotesque": 0.92, "sans/humanist": 0.9246, "sans/geometric": 1.0046, "serif": 0.7623},
    "y_tail_weight_bottom_over_lc_stem": {"mean": 0.9299, "sans/grotesque": 0.8993, "sans/humanist": 1.0064, "sans/geometric": 0.8861, "serif": 0.9208},
    "y_tail_weight_45_over_o_45": {"mean": 0.9822, "sans/grotesque": 0.9721, "sans/humanist": 0.9883, "sans/geometric": 1.0357, "serif": 0.9782},
    "y_tail_weight_bottom_over_o_bottom": {"mean": 1.4813, "sans/grotesque": 1.0663, "sans/humanist": 1.2285, "sans/geometric": 1.0017, "serif": 1.7927},
    "t_tail_weight_45_over_lc_stem": {"mean": 1.0405, "sans/grotesque": 1.0471, "sans/humanist": 1.0222, "sans/geometric": 1.0334, "serif": 1.0455},
    "t_tail_weight_bottom_over_lc_stem": {"mean": 1.0259, "sans/grotesque": 0.8812, "sans/humanist": 0.8745, "sans/geometric": 0.8797, "serif": 1.1692},
    "t_tail_weight_45_over_o_45": {"mean": 1.213, "sans/grotesque": 1.108, "sans/humanist": 1.1017, "sans/geometric": 1.0857, "serif": 1.3206},
    "t_tail_weight_bottom_over_o_bottom": {"mean": 1.668, "sans/grotesque": 1.0463, "sans/humanist": 1.1132, "sans/geometric": 1.0218, "serif": 2.2494},
    "J_tail_weight_45_over_cap_stem": {"mean": 0.8462, "sans/grotesque": 0.9812, "sans/humanist": 0.9501, "sans/geometric": 0.987, "serif": 0.7054},
    "J_tail_weight_bottom_over_cap_stem": {"mean": 0.8036, "sans/grotesque": 0.8769, "sans/humanist": 0.8984, "sans/geometric": 0.9243, "serif": 0.693},
    "J_tail_weight_45_over_O_45": {"mean": 0.9582, "sans/grotesque": 1.0362, "sans/humanist": 0.9944, "sans/geometric": 1.015, "serif": 0.8933},
    "J_tail_weight_bottom_over_O_bottom": {"mean": 1.1476, "sans/grotesque": 1.0134, "sans/humanist": 1.0932, "sans/geometric": 0.9907, "serif": 1.2815},
    "question_tail_weight_45_over_cap_stem": {"mean": 0.8702, "sans/grotesque": 0.9026, "sans/humanist": 0.8819, "sans/geometric": 0.9057, "serif": 0.8419},
    "question_tail_weight_45_over_O_45": {"mean": 1.0061, "sans/grotesque": 0.9538, "sans/humanist": 0.9385, "sans/geometric": 0.9302, "serif": 1.0715},
    "comma_tail_weight_45_over_lc_stem": {"mean": 0.5605, "sans/grotesque": 0.6296, "sans/humanist": 0.669, "sans/geometric": 0.7103, "serif": 0.4843},
    "comma_tail_weight_45_over_o_45": {"mean": 0.6489, "sans/grotesque": 0.6702, "sans/humanist": 0.7218, "sans/geometric": 0.7338, "serif": 0.6087},
    "o_round_weight_45_over_lc_stem": {"mean": 0.8776, "sans/grotesque": 0.9461, "sans/humanist": 0.9291, "sans/geometric": 0.9666, "serif": 0.8014},
    "o_round_weight_bottom_over_lc_stem": {"mean": 0.7074, "sans/grotesque": 0.8444, "sans/humanist": 0.8034, "sans/geometric": 0.9031, "serif": 0.5528},
    "O_round_weight_45_over_cap_stem": {"mean": 0.8743, "sans/grotesque": 0.9481, "sans/humanist": 0.952, "sans/geometric": 0.9729, "serif": 0.783},
    "O_round_weight_bottom_over_cap_stem": {"mean": 0.7302, "sans/grotesque": 0.8665, "sans/humanist": 0.8424, "sans/geometric": 0.9333, "serif": 0.5674},
}

#: the walk
STEPS_PER_STEM = 40.0
CHORD = 3
STOP_PHI = 95.0
CORNER = 20.0
MAX_WALK = 3.0
ANGLES = {"45": 45.0, "bottom": 90.0}
MIN_FROM, MIN_TO = 10.0, 90.0


class _Mirrored:
    """A geometry mirrored left for right (x -> -x)."""

    def __init__(self, g):
        self._g = g
        self.contours = [[(-x, y) for x, y in reversed(c)] for c in g.contours]
        x0, y0, x1, y1 = g.bounds
        self.bounds = (-x1, y0, -x0, y1)

    def h_runs(self, y):
        return sorted((-b, -a) for a, b in self._g.h_runs(y))

    def contains(self, p):
        return self._g.contains((-p[0], p[1]))


def _ray(contours, p, d) -> Optional[float]:
    best = None
    px, py = p
    dx, dy = d
    for c in contours:
        n = len(c)
        for i in range(n):
            ax, ay = c[i]
            bx, by = c[(i + 1) % n]
            ex, ey = bx - ax, by - ay
            den = dx * ey - dy * ex
            if abs(den) < 1e-12:
                continue
            s = ((ax - px) * ey - (ay - py) * ex) / den
            u = ((ax - px) * dy - (ay - py) * dx) / den
            if 0 <= u < 1 and s > 1e-6 and (best is None or s < best):
                best = s
    return best


def _resample(contour, step: float) -> List[Tuple[float, float]]:
    out: List[Tuple[float, float]] = []
    n = len(contour)
    for i in range(n):
        a, b = contour[i], contour[(i + 1) % n]
        length = math.dist(a, b)
        m = max(1, int(math.ceil(length / step)))
        for j in range(m):
            out.append((a[0] + (b[0] - a[0]) * j / m,
                        a[1] + (b[1] - a[1]) * j / m))
    return out


def walk(g, start: Tuple[float, float], stem: float, frame: float
         ) -> List[Tuple[float, float, float]]:
    """``[(phi, thickness or nan, y)]`` along the outer edge from *start*."""
    step = stem / STEPS_PER_STEM
    dense = [_resample(c, step) for c in g.contours]
    best = None
    for ci, c in enumerate(dense):
        for vi, p in enumerate(c):
            d = math.dist(p, start)
            if best is None or d < best[0]:
                best = (d, ci, vi)
    if best is None:
        return []
    _, ci, vi = best
    c = dense[ci]
    n = len(c)
    sense = 1 if c[(vi + CHORD) % n][1] < c[(vi - CHORD) % n][1] else -1
    limit = int(MAX_WALK * frame / step)
    out: List[Tuple[float, float, float]] = []
    prev = None
    for k in range(min(limit, n)):
        i = vi + sense * k
        a, b = c[(i - sense * CHORD) % n], c[(i + sense * CHORD) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        if length == 0:
            continue
        dx, dy = dx / length, dy / length
        phi = math.degrees(math.atan2(-dx, -dy))
        p = c[i % n]
        q = c[(i + sense) % n]
        if math.dist(p, q) > 1e-9:
            raw = math.degrees(math.atan2(-(q[0] - p[0]), -(q[1] - p[1])))
            if (prev is not None
                    and abs((raw - prev + 180.0) % 360.0 - 180.0) > CORNER):
                break
            prev = raw
        nx, ny = dy, -dx
        s = _ray(g.contours, (p[0] + 0.01 * nx, p[1] + 0.01 * ny), (nx, ny))
        t = float("nan")
        if s is not None and s > 0.1 * stem:
            mid = (p[0] + 0.5 * s * nx, p[1] + 0.5 * s * ny)
            if g.contains(mid):
                t = s
        out.append((phi, t, p[1]))
        if phi >= STOP_PHI:
            break
    return out


def at_angle(rows: Sequence[Tuple[float, float, float]], target: float
             ) -> Optional[float]:
    """The thickness where the walk first reaches *target* degrees."""
    for k in range(1, len(rows)):
        p0, t0, _ = rows[k - 1]
        p1, t1, _ = rows[k]
        if p1 >= target > p0 or (k == 1 and p0 >= target):
            if not (math.isfinite(t0) and math.isfinite(t1)):
                return None
            if p1 == p0:
                return t1
            f = (target - p0) / (p1 - p0)
            return t0 + f * (t1 - t0)
    return None


def least(rows: Sequence[Tuple[float, float, float]]) -> Optional[float]:
    vals = []
    started = False
    for phi, t, _ in rows:
        if phi >= MIN_FROM:
            started = True
        if started and math.isfinite(t):
            vals.append(t)
        if phi >= MIN_TO:
            break
    return min(vals) if vals else None


def _plateau(g, frame: float, band: Tuple[float, float]) -> Optional[float]:
    edges = []
    for i in range(31):
        runs = g.h_runs(frame * (band[0] + (band[1] - band[0]) * i / 30))
        if runs:
            edges.append(runs[-1][1])
    return float(np.median(edges)) if edges else None


def _start(g, site: str, frame: float, start: Optional[float],
           band: Optional[Tuple[float, float]]) -> Optional[Tuple[float, float]]:
    x0, y0, x1, y1 = g.bounds
    if site in ("o", "O"):
        y = (y0 + y1) / 2.0
        runs = g.h_runs(y)
        return (runs[-1][1], y) if runs else None
    if site == "question":
        # the rightmost ink above the dot: the dot is the lowest contour
        lowest = min(g.contours, key=lambda c: max(p[1] for p in c))
        dot_top = max(p[1] for p in lowest)
        best = None
        for c in g.contours:
            for p in c:
                if p[1] > dot_top and (best is None or p[0] > best[0]):
                    best = p
        return tuple(best) if best is not None else None
    if site == "comma":
        if y1 <= 0:
            return None
        y = y1 / 2.0
        runs = g.h_runs(y)
        return (runs[-1][1], y) if runs else None
    edge = _plateau(g, frame, band)
    return None if edge is None else (edge, start * frame)


def read_site(g, site: str, frame: float, stem: float, start, band
              ) -> Dict[str, float]:
    """``{"45": t, "bottom": t, "least": t}`` in font units, where read."""
    out: Dict[str, float] = {}
    if g is None or g.bounds is None or not g.contours or stem <= 0:
        return out
    p = _start(g, site, frame, start, band)
    if p is None:
        return out
    rows = walk(g, p, stem, frame)
    for key, target in ANGLES.items():
        v = at_angle(rows, target)
        if v is not None:
            out[key] = v
    v = least(rows)
    if v is not None:
        out["least"] = v
    return out


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    stems = {"x": profile.lc_stem, "cap": profile.cap_stem}
    frames = {"x": float(profile.xh), "cap": float(profile.cap)}
    rounds: Dict[str, Dict[str, float]] = {}
    for rnd, frame in (("o", "x"), ("O", "cap")):
        stem = stems[frame]
        if not stem:
            continue
        got = read_site(profile.cg(rnd), rnd, frames[frame], stem, None, None)
        rounds[rnd] = got
        name = "lc_stem" if frame == "x" else "cap_stem"
        for key in ("45", "bottom"):
            if key in got:
                out[f"{rnd}_round_weight_{key}_over_{name}"] = round(
                    got[key] / stem, 4)
    for site, char, frame, rnd, start, band, mirrored, bottom in SITES:
        stem = stems[frame]
        if not stem:
            continue
        if site == "g" and _single_storey_g(profile) is not True:
            continue
        g = profile.cg(char)
        if g is None or g.bounds is None:
            continue
        if mirrored:
            g = _Mirrored(g)
        got = read_site(g, site, frames[frame], stem, start, band)
        name = "lc_stem" if frame == "x" else "cap_stem"
        keys = ("45", "bottom") if bottom else ("45",)
        for key in keys:
            if key not in got:
                continue
            out[f"{site}_tail_weight_{key}_over_{name}"] = round(got[key] / stem, 4)
            ref = rounds.get(rnd, {}).get(key)
            if ref:
                out[f"{site}_tail_weight_{key}_over_{rnd}_{key}"] = round(
                    got[key] / ref, 4)
        if "least" in got:
            out[f"{site}_tail_least_over_{name}"] = round(got["least"] / stem, 4)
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


def _diagnostics(measures: Dict[str, Dict[str, float]],
                 classes: Dict[str, str]) -> Dict[str, object]:
    """Aggregates of the readings that never become rows."""
    out: Dict[str, object] = {}
    names = sorted({k for row in measures.values() for k in row
                    if k not in LANDED})
    for name in names:
        by: Dict[str, List[float]] = {}
        for label, row in measures.items():
            if name in row:
                by.setdefault(classes[label], []).append(row[name])
        vals = [v for vs in by.values() for v in vs]
        out[name] = {
            "n": len(vals), "mean": round(float(np.mean(vals)), 4),
            "sd": round(float(np.std(vals)), 4),
            "classes": {k: {"n": len(v), "mean": round(float(np.mean(v)), 4)}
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


class TailWeight(probe.Probe):
    """How heavy a tail is through its turn."""

    module = "measure_tail_weight"
    batch = "tail-weight"
    out = "tail_weight.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    subset = {m: "faces that draw the site" for m in LANDED}
    round_note = ("how heavy a tail is through its turn -- the g's, j's and "
                  "y's tails, the t's foot, the J's hook, the comma's and "
                  "the question mark's tails -- where its outer edge runs at "
                  "45 degrees and where it runs horizontal, over the stem "
                  "and over the round's own reading")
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


PROBE = TailWeight()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
