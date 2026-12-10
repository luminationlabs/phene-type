#!/usr/bin/env python3
"""Official probe: the shape of a capital's bowl -- how far it runs straight
from its stem before it turns, and how square its quarter is.

What this probe is for
----------------------
The capitals' bowls (B's two, D's, P's, R's) are drawn as arcs whose top
and waist waypoints stand one lattice step past the glyph's centre
(``beside(centre, away: stem)``), so the stroke runs level from the stem to
there and turns through a superellipse quadrant of exponent
``2 + 4 * $bowl.squareness`` to the bowl's side.  The share of the bowl's
reach that runs level is therefore set by the construction, not by a row,
and the quadrant's exponent is the o's (``o_ring_exponent``).  No row says
how far the population's capital bowls run level or how square their
quarters are.  This probe reads both on the ink.

The instrument
--------------
One reader for every bowl.  The glyph is rastered by the nonzero winding
rule at ``STEPS`` pixels to the cap height.  The bowl's counter is the
enclosed white region (R, P, D: the largest; B: the two largest, the upper
and the lower by height).  The stem's flank is the counter's left edge,
the median over the middle half of the counter's rows.  Four contours are
read as functions of the column, from the flank outward to the contour's
own right extreme:

* the counter's top and bottom (the counter's own boundary);
* the outer top: from the row of the outer contour's right extreme, up
  through the counter's white (where there is any) and through the ink to
  the first white above;
* the outer bottom, the same downward, where the bowl's lower edge is free
  (B's lower bowl, D, P; not R, whose leg leaves the bowl there).

On each contour, with ``u`` the column's distance from the flank over the
contour's reach (flank to its right extreme) and ``v`` the height from the
right extreme's row over the contour's top (or bottom) extreme's:

* ``straight`` -- the contour's direction is read over a window of
  ``WINDOW`` of the cap height; scanning inward from the right extreme,
  the first ``u`` at which it runs within 5 degrees of the horizontal.
  Everything inside it runs level: the straight share of the reach.
* ``turn45`` -- likewise the first ``u`` within 45 degrees (diagnostic).
* ``exponent`` -- the superellipse exponent of the quarter whose box is the
  flank, the contour's horizontal extreme and its right extreme: the
  contour crosses ``u == v`` at ``t``, and ``n = -ln 2 / ln t``.  The box
  starts at the flank, so a level run is part of the quarter: a longer
  straight and a tighter corner both read squarer.

Pre-registration (2026-12-06)
-----------------------------
``METHOD`` below is the pre-registration document, written and committed
before any population face was read.  The decision rule it states is the
one the rows are judged by.

    python tools/measure_cap_bowl.py --check   # reproduction guard
    python tools/measure_cap_bowl.py           # -> cap_bowl.json
"""
from __future__ import annotations

import math
from collections import deque
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

import probe                                          # noqa: E402
import analyze_wide                                   # noqa: E402
from measure_settling import SettlingProfile          # noqa: E402

#: pixels to the cap height.
STEPS = 400
#: the window the contour's direction is read over, in cap heights.
WINDOW = 0.0125
#: a counter smaller than this share of the cap height squared is no counter.
MIN_COUNTER = 0.004

#: (site, character, which counter, the contours read)
SITES: Tuple[Tuple[str, str, str, Tuple[str, ...]], ...] = (
    ("R", "R", "largest", ("outer_top", "counter_top", "counter_bottom")),
    ("P", "P", "largest", ("outer_top", "counter_top", "counter_bottom",
                           "outer_bottom")),
    ("B_upper", "B", "upper", ("outer_top", "counter_top", "counter_bottom")),
    ("B_lower", "B", "lower", ("counter_top", "counter_bottom",
                               "outer_bottom")),
    ("D", "D", "largest", ("outer_top", "counter_top", "counter_bottom",
                           "outer_bottom")),
)

READINGS = ("straight", "exponent")


def _rows() -> Tuple[str, ...]:
    out: List[str] = []
    for site, _ch, _pick, contours in SITES:
        for contour in contours:
            out.append(f"{site}_bowl_{contour}_straight_over_reach")
            out.append(f"{site}_bowl_{contour}_exponent")
    return tuple(out)


LANDED = _rows()

METHOD: Dict[str, str] = {
    "date": "2026-12-06, written before the population was read",
    "conventions": (
        "Reference geometry is SettlingProfile.cg's (the simplified "
        "outline).  The glyph is rastered by the nonzero winding rule, "
        f"{STEPS} pixels to the face's cap height, pixel centres sampled "
        "with the geometry's own h_runs.  A face that does not draw the "
        "glyph, or whose glyph has no counter of the site's kind, is "
        "absent from that site's rows."),
    "the counter": (
        "white 4-connected regions that touch no edge of the raster; "
        f"regions under {MIN_COUNTER} cap height squared are dropped.  R, "
        "P, D: the largest.  B: of the two largest, the upper is the one "
        "whose mean row is higher.  A B with fewer than two is absent."),
    "the flank": (
        "the counter's left edge: per row over the middle half of the "
        "counter's rows, the left edge of its leftmost white pixel; the "
        "median."),
    "the contours": (
        "counter_top / counter_bottom: per column of the counter from the "
        "flank to its rightmost, the edge of its top (bottom) white pixel.  "
        "The outer contour's right extreme: over the counter's rows, the "
        "right end of the ink run that starts at the counter's right "
        "boundary; the largest, at the median of the rows within one "
        "pixel of it.  outer_top (outer_bottom): per column from the flank "
        "to that extreme, from the extreme's row upward (downward) past "
        "any white and then through the first ink met, to the edge of the "
        "first white beyond it."),
    "the readings": (
        "u = (x - flank) / (contour's right extreme - flank); v = the "
        "height from the right extreme's row over the contour's top "
        "(bottom) extreme's, so v = 1 on the level run.  The direction at "
        f"a column is the profile's slope over +/- {WINDOW} cap heights.  "
        "straight: scanning inward from the right extreme, the first u at "
        "which the direction is within 5 degrees of the horizontal.  "
        "turn45: the same at 45 degrees, diagnostic only.  exponent: the "
        "u at which u - v changes sign from the flank outward, linearly "
        "interpolated, as t; n = -ln 2 / ln t; a t outside (0.3, 0.99) is "
        "no reading."),
    "controls": (
        "On our own builds (neutral-grotesque and humanist under "
        "grotesque, serif-slab under serif, seed 7) the outer top's level "
        "run ends where the resolved bowl's does (the neutral grotesque's "
        "P: outline flat to x 275, centreline to 274.9, beside(centre)), "
        "and the reader is checked against the same contour read exactly "
        "off the outline's cubics (the 5-degree point and the diagonal "
        "crossing on the flattened curve, no raster, no window).  Outer "
        "top, exact against the reader: straight 0.531 / 0.508, 0.553 / "
        "0.540, 0.513 / 0.515 (P, R, D, neutral grotesque); 0.518 / 0.502, "
        "0.582 / 0.572, 0.513 / 0.474 (humanist); 0.676 / 0.664, 0.760 / "
        "0.739, 0.661 / 0.645 (serif-slab); exponent within 0.06 on all "
        "nine (3.230 / 3.226 to 4.701 / 4.760).  The window reads the "
        "5-degree point 0.00 to 0.04 of the reach early; the bias is the "
        "reader's and is shared by every reading, ours and the "
        "population's."),
    "decision rule": (
        "The hypothesis under test: the serif-slab draft (renderer serif, "
        "seed 7) draws its capital bowls with a longer level run and a "
        "squarer quarter than the slab faces.  It is SUPPORTED for a "
        "contour when the draft's straight share stands above the median "
        "of the slab subclass's faces by more than 0.05 of the reach and "
        "above at least five of six of them, or its exponent above that "
        "median by more than 0.10 and above at least five of six.  It is "
        "supported for the glyph when it is supported for the outer top "
        "and for one of the counter's two contours.  It is CONTRADICTED "
        "for a contour when the draft stands below the median by the same "
        "margins.  A sans build (neutral-grotesque, humanist; renderer "
        "grotesque, seed 7) disagrees with its class where a reading "
        "stands more than 1.5 class sd from the class mean; such a "
        "disagreement is reported and queued, never acted on here.  A "
        "change made from these rows takes the slab subclass's median, "
        "never the serif measure's three medoids."),
}


# --------------------------------------------------------------------------
# the raster
# --------------------------------------------------------------------------
def raster(g, cap: float) -> Optional[Tuple[np.ndarray, float, float, float]]:
    """``(ink[row, col], x0, y0, step)``; row 0 at the bottom."""
    if g is None or g.bounds is None:
        return None
    x0, y0, x1, y1 = g.bounds
    step = cap / STEPS
    pad = 2
    nx = int(math.ceil((x1 - x0) / step)) + 2 * pad
    ny = int(math.ceil((y1 - y0) / step)) + 2 * pad
    ox, oy = x0 - pad * step, y0 - pad * step
    ink = np.zeros((ny, nx), dtype=bool)
    xs = ox + (np.arange(nx) + 0.5) * step
    for r in range(ny):
        y = oy + (r + 0.5) * step
        for a, b in g.h_runs(y):
            ink[r, (xs >= a) & (xs < b)] = True
    return ink, ox, oy, step


def _components(white: np.ndarray) -> List[np.ndarray]:
    """White 4-connected regions touching no edge, as boolean masks."""
    ny, nx = white.shape
    seen = np.zeros_like(white)
    out: List[np.ndarray] = []
    for r0 in range(ny):
        for c0 in range(nx):
            if not white[r0, c0] or seen[r0, c0]:
                continue
            q = deque([(r0, c0)])
            seen[r0, c0] = True
            cells = []
            edge = False
            while q:
                r, c = q.popleft()
                cells.append((r, c))
                if r in (0, ny - 1) or c in (0, nx - 1):
                    edge = True
                for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    rr, cc = r + dr, c + dc
                    if 0 <= rr < ny and 0 <= cc < nx and white[rr, cc] \
                            and not seen[rr, cc]:
                        seen[rr, cc] = True
                        q.append((rr, cc))
            if not edge:
                m = np.zeros_like(white)
                rs, cs = zip(*cells)
                m[list(rs), list(cs)] = True
                out.append(m)
    return out


def counter(ink: np.ndarray, pick: str) -> Optional[np.ndarray]:
    floor = MIN_COUNTER * STEPS * STEPS
    regions = [m for m in _components(~ink) if m.sum() >= floor]
    regions.sort(key=lambda m: -int(m.sum()))
    if pick == "largest":
        return regions[0] if regions else None
    if len(regions) < 2:
        return None
    a, b = regions[:2]
    ra, rb = np.nonzero(a)[0].mean(), np.nonzero(b)[0].mean()
    upper, lower = (a, b) if ra > rb else (b, a)
    return upper if pick == "upper" else lower


# --------------------------------------------------------------------------
# the contours
# --------------------------------------------------------------------------
def _flank(c: np.ndarray) -> float:
    rows = np.nonzero(c.any(axis=1))[0]
    lo, hi = rows.min(), rows.max()
    q = (hi - lo) / 4.0
    lefts = [np.nonzero(c[r])[0].min() for r in rows
             if lo + q <= r <= hi - q]
    return float(np.median(lefts))


def _outer_extreme(ink: np.ndarray, c: np.ndarray) -> Optional[Tuple[float, int]]:
    best: List[Tuple[int, int]] = []
    for r in np.nonzero(c.any(axis=1))[0]:
        right = np.nonzero(c[r])[0].max() + 1
        k = right
        while k < ink.shape[1] and ink[r, k]:
            k += 1
        if k > right:
            best.append((k, int(r)))
    if not best:
        return None
    top = max(k for k, _ in best)
    rows = [r for k, r in best if k >= top - 1]
    return float(top), int(np.median(rows))


def profiles(ink: np.ndarray, c: np.ndarray, contours: Sequence[str]
             ) -> Dict[str, Tuple[float, float, float, np.ndarray, np.ndarray]]:
    """``{contour: (flank, right extreme, its row, x[], y[])}`` in pixels."""
    out: Dict[str, Tuple[float, float, float, np.ndarray, np.ndarray]] = {}
    flank = _flank(c)
    cols = np.nonzero(c.any(axis=0))[0]
    cright = float(cols.max() + 1)
    crow = float(np.median(np.nonzero(c[:, cols.max()])[0])) + 0.5
    for name in contours:
        xs: List[float] = []
        ys: List[float] = []
        if name.startswith("counter"):
            top = name == "counter_top"
            for col in cols:
                if col + 0.5 < flank:
                    continue
                rows = np.nonzero(c[:, col])[0]
                xs.append(col + 0.5)
                ys.append(rows.max() + 1.0 if top else float(rows.min()))
            if xs:
                out[name] = (flank, cright, crow, np.array(xs), np.array(ys))
            continue
        ext = _outer_extreme(ink, c)
        if ext is None:
            continue
        xright, r0 = ext
        up = name == "outer_top"
        d = 1 if up else -1
        ny = ink.shape[0]
        for col in range(int(math.floor(flank)), int(xright)):
            if col + 0.5 < flank:
                continue
            r = r0
            while 0 <= r < ny and not ink[r, col]:
                r += d
            while 0 <= r < ny and ink[r, col]:
                r += d
            if not 0 <= r < ny:
                continue
            xs.append(col + 0.5)
            ys.append(float(r) if up else float(r + 1))
        if xs:
            out[name] = (flank, xright, r0 + 0.5, np.array(xs), np.array(ys))
    return out


def read(flank: float, right: float, near: float, xs: np.ndarray,
         ys: np.ndarray, top: bool) -> Dict[str, float]:
    """``straight``, ``turn45`` and ``exponent`` off one contour."""
    out: Dict[str, float] = {}
    reach = right - flank
    if reach <= 4 or len(xs) < 8:
        return out
    order = np.argsort(xs)
    xs, ys = xs[order], ys[order]
    sense = 1.0 if top else -1.0
    w = max(1, int(round(WINDOW * STEPS)))
    angle = np.full(len(xs), np.nan)
    for i in range(len(xs)):
        a, b = max(0, i - w), min(len(xs) - 1, i + w)
        if b == a:
            continue
        slope = (ys[b] - ys[a]) / (xs[b] - xs[a])
        angle[i] = math.degrees(math.atan(-sense * slope))
    u = (xs - flank) / reach
    for key, limit in (("straight", 5.0), ("turn45", 45.0)):
        for i in range(len(xs) - 1, -1, -1):
            if not np.isnan(angle[i]) and angle[i] < limit:
                out[key] = float(u[i])
                break
    far = ys.max() if top else ys.min()
    span = far - near
    if abs(span) < 2:
        return out
    v = (ys - near) / span
    diff = u - v
    for i in range(1, len(xs)):
        if diff[i - 1] < 0 <= diff[i]:
            f = -diff[i - 1] / (diff[i] - diff[i - 1])
            t = float(u[i - 1] + f * (u[i] - u[i - 1]))
            if 0.3 < t < 0.99:
                out["exponent"] = -math.log(2.0) / math.log(t)
            break
    return out


def read_glyph(g, cap: float, pick: str, contours: Sequence[str]
               ) -> Dict[str, Dict[str, float]]:
    got = raster(g, cap)
    if got is None:
        return {}
    ink = got[0]
    c = counter(ink, pick)
    if c is None:
        return {}
    out: Dict[str, Dict[str, float]] = {}
    for name, (flank, right, near, xs, ys) in profiles(ink, c, contours).items():
        top = name.endswith("_top")
        out[name] = read(flank, right, near, xs, ys, top)
    return out


def measure_glyphs(get, cap: float) -> Dict[str, float]:
    """``get(ch) -> geometry``; ``{measure: value}`` (diagnostics included)."""
    out: Dict[str, float] = {}
    for site, ch, pick, contours in SITES:
        g = get(ch)
        if g is None:
            continue
        for contour, reading in read_glyph(g, cap, pick, contours).items():
            if "straight" in reading:
                out[f"{site}_bowl_{contour}_straight_over_reach"] = round(
                    reading["straight"], 4)
            if "exponent" in reading:
                out[f"{site}_bowl_{contour}_exponent"] = round(
                    reading["exponent"], 4)
            if "turn45" in reading:
                out[f"{site}_bowl_{contour}_turn45_over_reach"] = round(
                    reading["turn45"], 4)
    return out


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    cap = float(profile.cap)
    if not cap:
        return {}
    return measure_glyphs(profile.cg, cap)


def measure_build(result) -> Dict[str, float]:
    """One of our builds' readings, read on its cleaned outlines."""
    from phene_type.evaluate.ridge import Outline

    def get(ch):
        contours = result.outlines.get(ch)
        if not contours:
            return None
        g = Outline(contours)
        return g if g.bounds is not None else None
    any_glyph = next(iter(result.resolved.values()))
    return measure_glyphs(get, float(any_glyph.frame.cap_height))


def build_ours(genome: str, renderer: str = "grotesque", seed: int = 7):
    from phene_type import api
    corpus = api.load_corpus()
    g = api.load_genome(genome)
    return api.build(corpus, g, renderer=renderer, seed=seed, epoch=0,
                     glyphs=["B", "D", "P", "R"])


# --------------------------------------------------------------------------
# the probe
# --------------------------------------------------------------------------
def _domains() -> Dict[str, Dict[str, object]]:
    out: Dict[str, Dict[str, object]] = {}
    for site, ch, _pick, contours in SITES:
        bowl = {"B_upper": "B's upper bowl", "B_lower": "B's lower bowl"}.get(
            site, f"{ch}'s bowl")
        for contour in contours:
            where = contour.replace("_", " ")
            out[f"{site}_bowl_{contour}_straight_over_reach"] = {
                "axis": "h", "cross_subject": False, "domain": "length-ratio",
                "space": "ink", "subject": ch,
                "reference": "the contour's reach from the stem's flank",
                "note": f"how far {bowl}'s {where} runs within 5 degrees of "
                        "level from the stem's flank (the counter's left "
                        "edge), over the contour's reach from the flank to "
                        "its own right extreme"}
            out[f"{site}_bowl_{contour}_exponent"] = {
                "axis": "none", "cross_subject": False, "domain": "ratio",
                "space": "ink", "subject": ch,
                "reference": "none (a superellipse exponent)",
                "note": f"the superellipse exponent of {bowl}'s {where} "
                        "quarter, boxed by the stem's flank, the contour's "
                        "horizontal extreme and its right extreme: "
                        "-ln 2 / ln t, t where the contour crosses the box's "
                        "diagonal; a level run inside the box reads squarer"}
    return out


DOMAINS = _domains()

#: AGGREGATES -- population mean, then the class means, to four decimals,
#: from the first official run.
EXPECTED: Dict[str, Dict[str, float]] = {
    "R_bowl_outer_top_straight_over_reach": {"mean": 0.4615, "sans/grotesque": 0.5286, "sans/humanist": 0.4468, "sans/geometric": 0.4865, "serif": 0.4292},
    "R_bowl_outer_top_exponent": {"mean": 3.0547, "sans/grotesque": 3.3705, "sans/humanist": 3.0335, "sans/geometric": 3.0582, "serif": 2.9184},
    "R_bowl_counter_top_straight_over_reach": {"mean": 0.5127, "sans/grotesque": 0.6212, "sans/humanist": 0.5065, "sans/geometric": 0.5674, "serif": 0.4493},
    "R_bowl_counter_top_exponent": {"mean": 3.4804, "sans/grotesque": 4.0392, "sans/humanist": 3.422, "sans/geometric": 3.5567, "serif": 3.2263},
    "R_bowl_counter_bottom_straight_over_reach": {"mean": 0.5016, "sans/grotesque": 0.6044, "sans/humanist": 0.4943, "sans/geometric": 0.5773, "serif": 0.4349},
    "R_bowl_counter_bottom_exponent": {"mean": 3.3953, "sans/grotesque": 3.9922, "sans/humanist": 3.3018, "sans/geometric": 3.6061, "serif": 3.0969},
    "P_bowl_outer_top_straight_over_reach": {"mean": 0.4498, "sans/grotesque": 0.5032, "sans/humanist": 0.4253, "sans/geometric": 0.4788, "serif": 0.4213},
    "P_bowl_outer_top_exponent": {"mean": 2.9902, "sans/grotesque": 3.2414, "sans/humanist": 2.9783, "sans/geometric": 3.0393, "serif": 2.8381},
    "P_bowl_counter_top_straight_over_reach": {"mean": 0.5063, "sans/grotesque": 0.6005, "sans/humanist": 0.4873, "sans/geometric": 0.5629, "serif": 0.4421},
    "P_bowl_counter_top_exponent": {"mean": 3.4389, "sans/grotesque": 3.882, "sans/humanist": 3.3572, "sans/geometric": 3.5752, "serif": 3.1817},
    "P_bowl_counter_bottom_straight_over_reach": {"mean": 0.4973, "sans/grotesque": 0.5912, "sans/humanist": 0.4801, "sans/geometric": 0.5716, "serif": 0.426},
    "P_bowl_counter_bottom_exponent": {"mean": 3.3832, "sans/grotesque": 3.8577, "sans/humanist": 3.3029, "sans/geometric": 3.5897, "serif": 3.0818},
    "P_bowl_outer_bottom_straight_over_reach": {"mean": 0.4368, "sans/grotesque": 0.51, "sans/humanist": 0.3975, "sans/geometric": 0.4789, "serif": 0.3995},
    "P_bowl_outer_bottom_exponent": {"mean": 2.8462, "sans/grotesque": 3.0871, "sans/humanist": 2.8748, "sans/geometric": 3.0411, "serif": 2.6265},
    "B_upper_bowl_outer_top_straight_over_reach": {"mean": 0.4752, "sans/grotesque": 0.5123, "sans/humanist": 0.46, "sans/geometric": 0.5282, "serif": 0.449},
    "B_upper_bowl_outer_top_exponent": {"mean": 3.0921, "sans/grotesque": 3.2394, "sans/humanist": 3.0711, "sans/geometric": 3.3058, "serif": 2.9723},
    "B_upper_bowl_counter_top_straight_over_reach": {"mean": 0.5261, "sans/grotesque": 0.6069, "sans/humanist": 0.5363, "sans/geometric": 0.6074, "serif": 0.4627},
    "B_upper_bowl_counter_top_exponent": {"mean": 3.5052, "sans/grotesque": 3.9066, "sans/humanist": 3.5701, "sans/geometric": 3.8377, "serif": 3.2055},
    "B_upper_bowl_counter_bottom_straight_over_reach": {"mean": 0.5234, "sans/grotesque": 0.6044, "sans/humanist": 0.5316, "sans/geometric": 0.6058, "serif": 0.4603},
    "B_upper_bowl_counter_bottom_exponent": {"mean": 3.4538, "sans/grotesque": 3.814, "sans/humanist": 3.4476, "sans/geometric": 3.7876, "serif": 3.1992},
    "B_lower_bowl_counter_top_straight_over_reach": {"mean": 0.5279, "sans/grotesque": 0.6088, "sans/humanist": 0.5342, "sans/geometric": 0.6005, "serif": 0.4684},
    "B_lower_bowl_counter_top_exponent": {"mean": 3.4671, "sans/grotesque": 3.8667, "sans/humanist": 3.4434, "sans/geometric": 3.7616, "serif": 3.2133},
    "B_lower_bowl_counter_bottom_straight_over_reach": {"mean": 0.5314, "sans/grotesque": 0.6151, "sans/humanist": 0.5249, "sans/geometric": 0.6107, "serif": 0.4737},
    "B_lower_bowl_counter_bottom_exponent": {"mean": 3.4893, "sans/grotesque": 3.9082, "sans/humanist": 3.4949, "sans/geometric": 3.7834, "serif": 3.2158},
    "B_lower_bowl_outer_bottom_straight_over_reach": {"mean": 0.4915, "sans/grotesque": 0.5148, "sans/humanist": 0.4834, "sans/geometric": 0.5271, "serif": 0.4739},
    "B_lower_bowl_outer_bottom_exponent": {"mean": 2.9819, "sans/grotesque": 3.2144, "sans/humanist": 2.9553, "sans/geometric": 3.2507, "serif": 2.8103},
    "D_bowl_outer_top_straight_over_reach": {"mean": 0.3625, "sans/grotesque": 0.3762, "sans/humanist": 0.3629, "sans/geometric": 0.3902, "serif": 0.3481},
    "D_bowl_outer_top_exponent": {"mean": 2.7654, "sans/grotesque": 2.9376, "sans/humanist": 2.8345, "sans/geometric": 2.7284, "serif": 2.6739},
    "D_bowl_counter_top_straight_over_reach": {"mean": 0.3935, "sans/grotesque": 0.4361, "sans/humanist": 0.4068, "sans/geometric": 0.4306, "serif": 0.3587},
    "D_bowl_counter_top_exponent": {"mean": 2.9815, "sans/grotesque": 3.262, "sans/humanist": 3.093, "sans/geometric": 2.9564, "serif": 2.8226},
    "D_bowl_counter_bottom_straight_over_reach": {"mean": 0.4052, "sans/grotesque": 0.4393, "sans/humanist": 0.4138, "sans/geometric": 0.4324, "serif": 0.3789},
    "D_bowl_counter_bottom_exponent": {"mean": 3.0211, "sans/grotesque": 3.2428, "sans/humanist": 3.1058, "sans/geometric": 2.9593, "serif": 2.9091},
    "D_bowl_outer_bottom_straight_over_reach": {"mean": 0.3849, "sans/grotesque": 0.3757, "sans/humanist": 0.3943, "sans/geometric": 0.3902, "serif": 0.3838},
    "D_bowl_outer_bottom_exponent": {"mean": 2.7348, "sans/grotesque": 2.922, "sans/humanist": 2.8199, "sans/geometric": 2.7308, "serif": 2.6208},
}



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


class CapBowl(probe.Probe):
    """The level run and the quarter's squareness of the capital bowls."""

    module = "measure_cap_bowl"
    batch = "cap-bowl"
    out = "cap_bowl.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    subset = {m: "faces that draw the bowl" for m in LANDED}
    round_note = ("the shape of the capital bowls -- B's two, D's, P's, "
                  "R's -- how far each contour runs level from the stem's "
                  "flank, and the superellipse exponent of its quarter")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return SettlingProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {klass:15s} {len(row)} reading(s)", flush=True)

    check = staticmethod(_check)

    def arguments(self, ap):
        ap.add_argument("--print-expected", action="store_true",
                        help="print the aggregate table this code measures")

    def dispatch(self, args):
        return _print_expected() if args.print_expected else None


PROBE = CapBowl()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
