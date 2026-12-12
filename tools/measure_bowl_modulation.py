#!/usr/bin/env python3
"""Official probe: how a round stroke's thickness moves around its turn.

What this probe is for
----------------------
The weight law (``model/weight.py``; ARCHITECTURE §7.1) sets a stroke's
width from its tangent's angle alone, thickest where the stroke runs plumb
and ``contrast`` of that where it runs level: the stress axis is vertical
(on a round, tilted by ``weights.stress`` since 2026-12-11, the angle
question 1 fits) and the thickness is a function of the turn, whatever the
arc length the turn is spread over.  Three questions follow, and this probe
reads each on the population's ink:

1. **Is the axis vertical?**  Fitted with the construction's own law, tilted
   by an angle -- ``w = A (c + (1 - c) |sin(theta - phi)| ** 1.5)``, ``theta``
   the outer edge's direction -- around the o and the bowls of a b d p q, the
   c and the e: ``phi`` is the stress angle, positive where the thick strokes
   lean back (thick at the lower left and upper right).
2. **Does a short turn thin as a long one does?**  The double-storey a's
   bowl turns from its left extreme to its bottom in two thirds of the arc
   the o takes.  Its thickness where its outer edge runs at 45 and at 22.5
   degrees is read over the o's at the same angles on the same quadrant.
3. **How tight does a counter turn?**  The a's bowl counter -- the round
   counter whose stroke turns tightest -- is read for the least radius of
   curvature of its outline, clear of the stem's join.

The instrument
--------------
``measure_settling.SettlingProfile``'s always-simplified outline (``cg``),
resampled every fortieth of the lowercase stem.  A **walk** starts at the
outer edge's extreme on the site's free side (left for o a d q c e, right
for o b p) within a band of heights, and runs both ways until the edge runs
level (or turns more than 25 degrees between samples: a cut end or a join);
at every sample the stroke's thickness is the distance along the edge's
inward normal to the next crossing of the outline, kept where the crossing's
midpoint is ink and the distance lies between 0.1 and 2.2 stems.  The edge's
direction is the chord three samples either side.  The **fit** is a grid
over ``phi`` (-45 to 45 degrees, steps of 0.5) and ``c`` (0.10 to 1.00,
steps of 0.01), with ``A`` solved by least squares at each node; the
reading is the node of least rms.  The **counter** is the a's largest
closed counter below 0.6 x-height, resampled every fortieth of a stem of
ARC LENGTH; its radius at a point is the circle through the points 0.15
stems of arc either side, and the reading is the least such radius over the
counter's left 0.7 of its width, in stems.

Pre-registration
----------------
``METHOD`` is fixed before the first official run (2026-12-10); ``EXPECTED``
is the reproduction guard's table, filled from that run.

    python tools/measure_bowl_modulation.py --check     # reproduction guard
    python tools/measure_bowl_modulation.py             # -> bowl_modulation.json
    python tools/measure_bowl_modulation.py --subclass  # serif subclasses
    python tools/measure_bowl_modulation.py --ours      # our builds, the control
"""
from __future__ import annotations

import math
import os
import statistics
import sys
import tempfile
from typing import Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np                                    # noqa: E402

import probe                                          # noqa: E402
import analyze_wide                                   # noqa: E402
from measure_settling import SettlingProfile          # noqa: E402
from measure_tail_weight import _ray, _resample       # noqa: E402

METHOD: Dict[str, str] = {
    "conventions": (
        "Geometry is measure_settling.SettlingProfile's always-simplified "
        "outline (`cg`), resampled every fortieth of the lowercase stem; "
        "every length is over the lowercase stem (WideProfile's lc_stem), "
        "every height over the x-height."),
    "the walk": (
        "From the outer edge's extreme on the site's side (the leftmost or "
        "rightmost outline point within the site's band of heights), along "
        "the outline both ways until the edge runs within 0.5 degrees of "
        "level, or its direction turns more than 25 degrees between "
        "neighbouring samples.  The edge's direction is the chord from three "
        "samples behind to three ahead, as a line angle in [0, 180).  The "
        "thickness is the distance along the inward normal to the first "
        "crossing of the outline, kept where the crossing's midpoint is ink "
        "and the distance lies in (0.1, 2.2) stems.  Sites: o (left side and "
        "right side, 0.30-0.70 x-height, pooled), a (left, 0.05-0.45: the "
        "double-storey a's bowl; a single-storey a is skipped by the bowl "
        "band, which then finds its whole left side and is read as such), "
        "b and p (right, 0.30-0.70), d and q (left, 0.30-0.70), c and e "
        "(left, 0.30-0.70)."),
    "the fit": (
        "w = A (c + (1 - c) |sin(theta - phi)| ** 1.5), the weight law's own "
        "form (model/weight.py, DIAGONAL_EXPONENT) tilted by phi, on a grid "
        "phi -45..45 step 0.5, c 0.10..1.00 step 0.01, A by least squares at "
        "each node; the node of least rms is the reading.  A walk of fewer "
        "than 40 thickness samples reads nothing."),
    "the short turn": (
        "The a's walk DOWN from its left extreme (the bowl's lower left) and "
        "the o's down from its left extreme: the thickness where the edge "
        "first runs at 45 and at 22.5 degrees from level, interpolated "
        "between neighbouring samples; the a's over the o's.  The arc each "
        "walk takes to level rides in the sidecar."),
    "the counter": (
        "The a's largest closed counter lying between -0.1 and 0.6 "
        "x-height, resampled every fortieth of a stem of arc length round "
        "the closed outline; the radius of the circle through the points "
        "0.15 stems of arc behind and ahead of each point; the least over "
        "the points within the counter's left 0.7 of its width (clear of "
        "the stem's join), over the stem."),
    "the rows": (
        "o_stress_deg, a_bowl_stress_deg, b_bowl_stress_deg, "
        "d_bowl_stress_deg, p_bowl_stress_deg, q_bowl_stress_deg, "
        "c_stress_deg, e_stress_deg: the fitted phi, degrees.  "
        "a_bowl_weight_45_over_o_45 and a_bowl_weight_22_over_o_22: the "
        "short turn.  a_counter_least_radius_over_lc_stem: the counter.  "
        "Readings rounded to four decimals; the fitted c, A and rms, and "
        "the rms at phi = 0, ride in the sidecar, never landed.  Verdicts "
        "are tools/analyze_wide.py::analyse run unmodified."),
    "the decision rule": (
        "Fixed before the first run.  The present law (a vertical axis) "
        "stands for a class where its o's and bowls' stress means lie "
        "within one class sd of 0; a tilted axis is drawn only for a class "
        "outside that.  A short turn thins as a long one does where the a's "
        "rows over the o's read 1 within the class sd; otherwise the law is "
        "not a function of the turn alone on a short span, and the rows say "
        "which way.  The counter row is the floor a counter's turn is held "
        "to: its population p05."),
}

#: site -> (glyph, side, band low, band high), heights over the x-height
SITES: Dict[str, Tuple[str, str, float, float]] = {
    "o": ("o", "left", 0.30, 0.70),
    "o_right": ("o", "right", 0.30, 0.70),
    "a_bowl": ("a", "left", 0.05, 0.45),
    "b_bowl": ("b", "right", 0.30, 0.70),
    "d_bowl": ("d", "left", 0.30, 0.70),
    "p_bowl": ("p", "right", 0.30, 0.70),
    "q_bowl": ("q", "left", 0.30, 0.70),
    "c": ("c", "left", 0.30, 0.70),
    "e": ("e", "left", 0.30, 0.70),
}
#: the o's two sides are pooled into one fit
STRESS_ROWS: Tuple[str, ...] = (
    "o_stress_deg", "a_bowl_stress_deg", "b_bowl_stress_deg",
    "d_bowl_stress_deg", "p_bowl_stress_deg", "q_bowl_stress_deg",
    "c_stress_deg", "e_stress_deg")
TURN_ROWS: Tuple[str, ...] = ("a_bowl_weight_45_over_o_45",
                              "a_bowl_weight_22_over_o_22")
COUNTER_ROW = "a_counter_least_radius_over_lc_stem"
LANDED: Tuple[str, ...] = STRESS_ROWS + TURN_ROWS + (COUNTER_ROW,)

STEPS_PER_STEM = 40.0
CHORD = 3
CORNER = 25.0
MIN_SAMPLES = 40
EXPONENT = 1.5
PHIS = np.arange(-45.0, 45.25, 0.5)
CONTRASTS = np.arange(0.10, 1.0001, 0.01)
SPAN_STEMS = 0.15
COUNTER_SHARE = 0.7


def _domain(subject: str, domain: str, reference: str, note: str
            ) -> Dict[str, object]:
    return {"axis": "none", "cross_subject": False, "domain": domain,
            "space": "ink", "reference": reference, "subject": subject,
            "note": note}


DOMAINS: Dict[str, Dict[str, object]] = {
    **{m: _domain(m.split("_")[0], "angle", "vertical",
                  "the stress angle the weight law, tilted, fits best "
                  "around the round stroke's free side: positive where the "
                  "thick strokes lean back") for m in STRESS_ROWS},
    "a_bowl_weight_45_over_o_45": _domain(
        "a", "weight", "the o's own reading by the same walk",
        "the double-storey a's bowl's thickness where its outer edge first "
        "runs at 45 degrees below its left extreme, over the o's"),
    "a_bowl_weight_22_over_o_22": _domain(
        "a", "weight", "the o's own reading by the same walk",
        "the double-storey a's bowl's thickness where its outer edge first "
        "runs at 22.5 degrees below its left extreme, over the o's"),
    COUNTER_ROW: _domain(
        "a", "curvature", "lowercase stem",
        "the least radius of curvature of the a's bowl counter clear of "
        "the stem's join, read over 0.15 stems of arc either side"),
}

#: AGGREGATES -- population mean, then the class means, to four decimals.
#: No face is named and no per-face reading appears in this file.
EXPECTED: Dict[str, Dict[str, float]] = {
    "o_stress_deg": {"mean": 3.4792, "sans/grotesque": -0.0333, "sans/humanist": 1.8462, "sans/geometric": 2.5, "serif": 5.9412},
    "a_bowl_stress_deg": {"mean": 7.1806, "sans/grotesque": 4.6333, "sans/humanist": 9.7308, "sans/geometric": 3.1, "serif": 8.5294},
    "b_bowl_stress_deg": {"mean": 8.5764, "sans/grotesque": 4.1, "sans/humanist": 6.3846, "sans/geometric": -0.7, "serif": 14.1176},
    "d_bowl_stress_deg": {"mean": 6.8611, "sans/grotesque": 0.8667, "sans/humanist": 3.8462, "sans/geometric": -0.45, "serif": 12.8088},
    "p_bowl_stress_deg": {"mean": 7.2083, "sans/grotesque": 1.8, "sans/humanist": 3.3077, "sans/geometric": -3.15, "serif": 14.1324},
    "q_bowl_stress_deg": {"mean": 7.7222, "sans/grotesque": 3.4667, "sans/humanist": 5.1923, "sans/geometric": 1.05, "serif": 12.5294},
    "c_stress_deg": {"mean": 8.9792, "sans/grotesque": 1.2333, "sans/humanist": 3.9615, "sans/geometric": 4.95, "serif": 15.5},
    "e_stress_deg": {"mean": 12.0625, "sans/grotesque": 5.1333, "sans/humanist": 10.7308, "sans/geometric": 13.1, "serif": 15.3235},
    "a_bowl_weight_45_over_o_45": {"mean": 1.0997, "sans/grotesque": 1.0725, "sans/humanist": 1.0478, "sans/geometric": 1.0213, "serif": 1.1547},
    "a_bowl_weight_22_over_o_22": {"mean": 1.2162, "sans/grotesque": 1.0676, "sans/humanist": 1.0835, "sans/geometric": 1.0103, "serif": 1.3932},
    "a_counter_least_radius_over_lc_stem": {"mean": 0.7181, "sans/grotesque": 0.7794, "sans/humanist": 0.6961, "sans/geometric": 0.8994, "serif": 0.6722},
}


# ---------------------------------------------------------------------------
# the instrument
# ---------------------------------------------------------------------------

def _dense_ccw(contour, step: float) -> List[Tuple[float, float]]:
    c = _resample(contour, step)
    n = len(c)
    area = sum(c[i][0] * c[(i + 1) % n][1] - c[(i + 1) % n][0] * c[i][1]
               for i in range(n))
    return c if area > 0 else c[::-1]


def walk(g, stem: float, xh: float, side: str, lo: float, hi: float
         ) -> Dict[str, List[Tuple[float, float, float]]]:
    """``{"down": [...], "up": [...]}``: ``(arc, line angle, thickness)``
    from the outer edge's extreme on ``side`` within the band, each way
    until the edge runs level."""
    step = stem / STEPS_PER_STEM
    best = None
    sign = -1.0 if side == "left" else 1.0
    for contour in g.contours:
        c = _dense_ccw(contour, step)
        for i, p in enumerate(c):
            if lo * xh <= p[1] <= hi * xh and (
                    best is None or sign * p[0] > sign * best[0][0]):
                best = (p, i, c)
    if best is None:
        return {}
    _, i0, c = best
    n = len(c)
    out: Dict[str, List[Tuple[float, float, float]]] = {}
    # counter-clockwise, ink on the left: from a left extreme the outline
    # runs down, from a right extreme up
    for sense in (1, -1):
        name = ("down" if sense == 1 else "up") if side == "left" else \
            ("up" if sense == 1 else "down")
        rows: List[Tuple[float, float, float]] = []
        prev = None
        for k in range(n // 2):
            i = i0 + sense * k
            a, b = c[(i - CHORD) % n], c[(i + CHORD) % n]
            dx, dy = b[0] - a[0], b[1] - a[1]
            length = math.hypot(dx, dy)
            if length == 0.0:
                continue
            dx, dy = dx / length, dy / length
            line = math.degrees(math.atan2(dy, dx)) % 180.0
            off = min(line, 180.0 - line)
            if prev is not None and abs((line - prev + 90.0) % 180.0 - 90.0) > CORNER:
                break
            prev = line
            p = c[i % n]
            nx, ny = -dy, dx
            r = _ray(g.contours, (p[0] + 0.01 * nx, p[1] + 0.01 * ny), (nx, ny))
            t = float("nan")
            if r is not None and 0.1 * stem < r < 2.2 * stem:
                mid = (p[0] + 0.5 * r * nx, p[1] + 0.5 * r * ny)
                if g.contains(mid):
                    t = r / stem
            rows.append((k / STEPS_PER_STEM, line, t, off))
            if k > 5 and off < 0.5:
                break
        out[name] = rows
    return out


def fit(rows: Sequence[Tuple]) -> Optional[Dict[str, float]]:
    """The tilted law's best node over the walk's samples."""
    pts = [(r[1], r[2]) for r in rows if math.isfinite(r[2])]
    if len(pts) < MIN_SAMPLES:
        return None
    th = np.radians(np.array([p[0] for p in pts]))
    ts = np.array([p[1] for p in pts])
    best = None
    for phi in PHIS:
        s = np.abs(np.sin(th - math.radians(phi))) ** EXPONENT
        for c in CONTRASTS:
            f = c + (1.0 - c) * s
            A = float(np.dot(f, ts) / np.dot(f, f))
            rms = float(np.sqrt(np.mean((A * f - ts) ** 2)))
            if best is None or rms < best[0]:
                best = (rms, float(phi), float(c), A)
    s0 = np.abs(np.sin(th)) ** EXPONENT
    rms0 = min(float(np.sqrt(np.mean(((float(np.dot(c + (1 - c) * s0, ts)
                                              / np.dot(c + (1 - c) * s0, c + (1 - c) * s0)))
                                       * (c + (1 - c) * s0) - ts) ** 2)))
               for c in CONTRASTS)
    return {"phi": best[1], "c": best[2], "A": best[3], "rms": best[0],
            "rms0": rms0}


def at_angle(rows: Sequence[Tuple], target: float) -> Optional[float]:
    """The thickness where the walk first runs ``target`` degrees off level."""
    for k in range(1, len(rows)):
        a0, t0 = rows[k - 1][3], rows[k - 1][2]
        a1, t1 = rows[k][3], rows[k][2]
        if a0 >= target >= a1:
            if not (math.isfinite(t0) and math.isfinite(t1)):
                return None
            f = 0.0 if a0 == a1 else (a0 - target) / (a0 - a1)
            return t0 + f * (t1 - t0)
    return None


def _by_arc(polygon: Sequence[Tuple[float, float]], step: float
            ) -> List[Tuple[float, float]]:
    """Points every ``step`` of arc length round a closed polygon."""
    pts = list(polygon) + [polygon[0]]
    cum = [0.0]
    for a, b in zip(pts, pts[1:]):
        cum.append(cum[-1] + math.dist(a, b))
    total = cum[-1]
    n = max(8, int(total / step))
    out: List[Tuple[float, float]] = []
    j = 0
    for k in range(n):
        s = total * k / n
        while cum[j + 1] < s:
            j += 1
        seg = cum[j + 1] - cum[j]
        f = 0.0 if seg <= 0.0 else (s - cum[j]) / seg
        a, b = pts[j], pts[j + 1]
        out.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f))
    return out


def least_radius(polygon: Sequence[Tuple[float, float]], stem: float,
                 share: float = COUNTER_SHARE, span: float = SPAN_STEMS
                 ) -> Optional[float]:
    """The least radius of curvature, over ``stem``, of a closed counter's
    outline within its left ``share`` of its width."""
    d = _by_arc(polygon, stem / STEPS_PER_STEM)
    xs = [p[0] for p in d]
    x0, x1 = min(xs), max(xs)
    h = max(2, int(round(span * STEPS_PER_STEM)))
    n = len(d)
    best = math.inf
    for i in range(n):
        p = d[i]
        if p[0] > x0 + share * (x1 - x0):
            continue
        a, c = d[(i - h) % n], d[(i + h) % n]
        ab, bc, ca = math.dist(a, p), math.dist(p, c), math.dist(c, a)
        cross = abs((p[0] - a[0]) * (c[1] - a[1]) - (p[1] - a[1]) * (c[0] - a[0]))
        if cross > 1e-9:
            best = min(best, ab * bc * ca / (2.0 * cross))
    return None if not math.isfinite(best) else best / stem


def a_counter(g, xh: float):
    """The a's largest closed counter between -0.1 and 0.6 x-height."""
    holes = []
    for c in g.contours:
        ys = [p[1] for p in c]
        if max(ys) < 0.6 * xh and min(ys) > -0.1 * xh:
            n = len(c)
            area = abs(sum(c[i][0] * c[(i + 1) % n][1] - c[(i + 1) % n][0] * c[i][1]
                           for i in range(n)))
            holes.append((area, c))
    return max(holes, key=lambda h: h[0])[1] if holes else None


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    stem = profile.lc_stem
    xh = float(profile.xh)
    if not stem or not xh:
        return out
    walks: Dict[str, Dict[str, list]] = {}
    for site, (ch, side, lo, hi) in SITES.items():
        g = profile.cg(ch)
        if g is None or not g.contours:
            continue
        walks[site] = walk(g, stem, xh, side, lo, hi)
    for row in STRESS_ROWS:
        site = row[:-len("_stress_deg")]
        parts = [walks.get(site, {})]
        if site == "o":
            parts.append(walks.get("o_right", {}))
        rows = [r for w in parts for rs in w.values() for r in rs]
        got = fit(rows)
        if got is None:
            continue
        out[row] = round(got["phi"], 4)
        for key in ("c", "A", "rms", "rms0"):
            out[f"{site}_stress_fit_{key}"] = round(got[key], 4)
    a_down = walks.get("a_bowl", {}).get("down", [])
    o_down = walks.get("o", {}).get("down", [])
    for target, row in ((45.0, "a_bowl_weight_45_over_o_45"),
                        (22.5, "a_bowl_weight_22_over_o_22")):
        a, o = at_angle(a_down, target), at_angle(o_down, target)
        if a is not None and o:
            out[row] = round(a / o, 4)
    for name, rows in (("a_bowl", a_down), ("o", o_down)):
        if rows and rows[-1][3] < 0.5:
            out[f"{name}_lower_quadrant_arc_over_lc_stem"] = round(rows[-1][0], 4)
    g = profile.cg("a")
    hole = a_counter(g, xh) if g is not None and g.contours else None
    if hole is not None:
        got = least_radius(hole, stem)
        if got is not None:
            out[COUNTER_ROW] = round(got, 4)
    return out


# ---------------------------------------------------------------------------
# the run
# ---------------------------------------------------------------------------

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
    print("EXPECTED: Dict[str, Dict[str, float]] = {")
    for measure, cell in _aggregates(rows).items():
        body = ", ".join(f'"{k}": {v!r}' for k, v in cell.items())
        print(f'    "{measure}": {{{body}}},')
    print("}")
    return 0


def _print_subclass() -> int:
    """Each row's mean, sd and range over the serif faces by subclass
    (``refdata/wide/faces.json``'s ``style``), and over the sans classes."""
    import json

    faces = json.loads(open(os.path.join(probe.WIDE, "faces.json")).read())
    sweep = PROBE.sweep()
    groups: Dict[str, List[Dict[str, float]]] = {}
    for label, row in sweep.measures.items():
        groups.setdefault(str(faces.get(label, {}).get("style")), []).append(row)
    every = list(LANDED) + sorted({k for r in sweep.measures.values() for k in r
                                   if k not in LANDED})
    for measure in every:
        cells = []
        for style, rows in sorted(groups.items()):
            vals = sorted(r[measure] for r in rows if measure in r)
            if vals:
                sd = statistics.pstdev(vals) if len(vals) > 1 else 0.0
                cells.append(f"{style} {statistics.mean(vals):.4f} sd {sd:.4f} "
                             f"(n {len(vals)}, {vals[0]:.3f} to {vals[-1]:.3f})")
        print(f"  {measure}\n    " + "\n    ".join(cells))
    allv = sorted(r[COUNTER_ROW] for r in sweep.measures.values() if COUNTER_ROW in r)
    if allv:
        p05 = float(np.percentile(allv, 5))
        print(f"  {COUNTER_ROW} population p05 {p05:.4f} (n {len(allv)})")
    return 0


#: our own builds, the control: (name, renderer, genome, weight multiplier)
OURS: Tuple[Tuple[str, str, str, float], ...] = (
    ("serif-slab@0.7", "serif", "serif-slab", 0.7),
    ("serif-slab@1.0", "serif", "serif-slab", 1.0),
    ("serif-slab@1.4", "serif", "serif-slab", 1.4),
    ("neutral-grotesque@1.0", "grotesque", "neutral-grotesque", 1.0),
)


def _ours() -> int:
    from phene_type import api

    corpus = api.load_corpus()
    for name, renderer, genome_name, weight in OURS:
        genome = api.load_genome(genome_name)
        if weight != 1.0:
            genome = genome.with_params(
                {path: float(genome.weights[path.split(".")[1]]) * weight
                 for path in ("weights.stem", "weights.cap_stem")})
        result = api.build(corpus, genome, renderer=renderer, seed=0, epoch=0)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "ours.otf")
            api.save_font(result.font, path)
            got = measure_face(SettlingProfile(path, name, "control"))
        print(f"  {name}")
        for measure in list(LANDED) + sorted(k for k in got if k not in LANDED):
            if measure in got:
                print(f"    {measure:42s} {got[measure]:.4f}")
    return 0


class BowlModulation(probe.Probe):
    """How a round stroke's thickness moves around its turn."""

    module = "measure_bowl_modulation"
    batch = "bowl-modulation"
    out = "bowl_modulation.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    subset = {m: "faces that draw the site" for m in LANDED}
    round_note = ("how a round stroke's thickness moves around its turn: the "
                  "stress angle the weight law, tilted, fits around the o and "
                  "the bowls of a b d p q, the c and the e; the a's bowl's "
                  "thickness through its short lower quadrant over the o's; "
                  "and the least radius the a's bowl counter turns at")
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
        ap.add_argument("--subclass", action="store_true",
                        help="print every reading by style and serif subclass")
        ap.add_argument("--ours", action="store_true",
                        help="read our own builds with the same instrument")

    def dispatch(self, args):
        if args.print_expected:
            return _print_expected()
        if args.subclass:
            return _print_subclass()
        if args.ours:
            return _ours()
        return None


PROBE = BowlModulation()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
