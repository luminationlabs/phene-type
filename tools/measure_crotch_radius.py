#!/usr/bin/env python3
"""Official probe: how round the population draws a concave inside corner.

What this probe is for
----------------------
The grotesque renderer rounds every concave corner the union leaves near a
``branch`` or ``tee`` with a circular fillet of ``FILLET_STEMS`` of the stem
(``render/grotesque.py``), and the serif renderer draws the same body.  It
was 0.30, never measured, until this probe's rows set it to 0 (2026-12-13);
a genome may state another radius.  This probe reads, on the reference
population's own outlines, how round the inside corner is where a straight
stroke ends square on a straight stroke -- the H's crossbar, the E's and F's
middle arm, the T's crotch, the t's and f's bar -- and, as their own sites,
the branch crotches the same constant rounds: the notch where an arch's
outer edge leaves its stem (n h m r), the R's leg crotch, and the V between
the K's and k's arm and leg.

The instrument
--------------
The glyph's own outline at its native units, its overlaps removed by
skia-pathops' ``simplify`` (curves kept as the font draws them: quadratic
or cubic), walked at about a two-hundredth of a stem with each segment's
tangent and curvature taken analytically.  A **corner** is a run of the
outline that turns INTO the ink (a vertex turning that way, or a stretch
whose concave radius of curvature is under 1.5 stems), merged across gaps
under a fiftieth of a stem, turning in all at least 8 degrees.  Its two
edges are the outline's tangents entering and leaving the run; they meet at
the corner's **sharp point** P, the corner a square cut would draw.

* The **cut** is the distance from P to the outline.  A truly sharp corner
  passes through P and reads exactly 0; a circular fillet of radius r in a
  corner whose white wedge opens at angle a cuts r (csc(a/2) - 1), which is
  r (sqrt(2) - 1) at a right angle.
* The **radius** reported is the cut's circular equivalent,
  cut / (csc(a/2) - 1): the radius of the circular fillet that fills the
  corner as far.  It is read off the cut rather than the curvature because a
  drawn fillet is rarely a circular arc -- the tightest curvature of a
  designer's Bezier understates how far it fills -- and because the cut is
  0 by construction where the outline keeps its corner.  The tightest
  radius of curvature in the run rides beside it in the sidecar (0 when the
  run holds a vertex turning 10 degrees or more).
* An **ink trap** is a corner whose outline crosses either edge line INTO
  the ink -- a notch cut into the corner, the opposite of a fillet.  It is
  counted and its depth recorded, never folded into the radius.

Pre-registration
----------------
``METHOD`` is fixed before the first official run (2026-12-11); ``EXPECTED``
is the reproduction guard's table, filled from that run.

    python tools/measure_crotch_radius.py --check     # reproduction guard
    python tools/measure_crotch_radius.py             # -> crotch_radius.json
    python tools/measure_crotch_radius.py --ours      # our builds: the control
    python tools/measure_crotch_radius.py --table     # per class and site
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

try:                                                  # noqa: E402
    import pathops
except ImportError:                                   # pragma: no cover
    pathops = None

METHOD: Dict[str, str] = {
    "conventions": (
        "Geometry is the glyph's own outline at the font's native units, "
        "its overlaps removed by skia-pathops' simplify (fix_winding), each "
        "segment kept as drawn -- line, quadratic or cubic -- and walked at "
        "about 1/200 of the frame's stem with the tangent and curvature "
        "taken analytically.  Capitals are read over the cap stem, "
        "lowercase over the lowercase stem (measure_wide.WideProfile's "
        "cap_stem and lc_stem); heights over the cap height or x-height."),
    "the corner": (
        "A run of the outline turning into the ink -- a vertex turning that "
        "way by 0.5 degrees or more, or a stretch whose concave radius of "
        "curvature is under 1.5 stems -- merged across gaps under 1/50 "
        "stem, turning 8 degrees or more in all.  Its edges are the "
        "outline's tangents entering and leaving the run; they meet at the "
        "sharp point P.  The white wedge's opening a is 180 degrees less "
        "the run's turn."),
    "the radius": (
        "The cut is the least distance from P to the outline over the run "
        "and 1.5 stems of arc either side of it; the radius is "
        "cut / (csc(a/2) - 1), the circular fillet of the same cut.  A run that is a single vertex reads 0 "
        "exactly.  The tightest radius of curvature in the run, 0 where it "
        "holds a vertex turning 10 degrees or more, rides in the sidecar."),
    "the ink trap": (
        "A run widened over every turn, either way, within 0.35 stem of arc "
        "on each side (a vertex, or a step tighter than a quarter stem), "
        "that holds 20 degrees or more of convex turn, turns concave by 30 "
        "degrees or more in all, and whose outline lies on the ink side of "
        "either of its edge lines by more than 1/50 stem, is an ink trap: "
        "its depth (the greatest such distance, over the stem) is recorded "
        "and it reads no radius."),
    "the sites": (
        "Square tees, each corner's white wedge within 20 degrees of a right "
        "angle: H's crossbar (the corners between 0.15 and 0.85 cap height "
        "clear of the outer half stems, 4), E's and F's middle arm (the "
        "corners between 0.2 and 0.8 cap height within half a stem of the "
        "stem's right flank, 2), T's crotch (the corners above 0.5 cap "
        "height within half a stem of the stem, 2), t's and f's bar (the "
        "corners between 0.45 and 1.2 x-height within 0.4 stem of the "
        "stem, up to 4).  Branches: the n's, h's, m's and r's springing "
        "notch (the highest corner within 0.35 stem left and 0.6 stem right "
        "of the first stem's right flank between 0.45 and 1.1 x-height, "
        "turning 15 degrees or more, whose white wedge opens upward); the R's leg crotch and the K's "
        "and k's crotch (the corner of greatest turn right of the stem, "
        "between 0.1 and 0.75 (R) or 0.15 and 0.85 (K k) of the frame "
        "height, on the outer contour, whose white wedge opens to the "
        "right).  The stem is the leftmost ink run at 0.25 of the frame "
        "height (0.4 for the T)."),
    "the rows": (
        "<site>_corner_radius_over_<stem>: the median over the site's "
        "corners of the face's radius, in stems, rounded to four decimals; "
        "a face whose site reads an ink trap at any corner is absent from "
        "the radius row and counted in the trap diagnostic.  "
        "T_crotch_corner_radius_over_bar_depth: the T's over its bar's "
        "depth (the vertical ink run a quarter of the way from the bar's "
        "left end to the stem).  Units, per-mille of the em, the tightest "
        "curvature and the corner count ride in the sidecar.  Verdicts are "
        "tools/analyze_wide.py::analyse run unmodified."),
    "the decision rule": (
        "Fixed before the first run.  A corner is sharp when its radius is "
        "under 2 per-mille of the em.  For each class, a site is drawn "
        "sharp when at least half its faces read sharp; otherwise its "
        "radius is the class median, in stems.  The renderer's single "
        "constant answers a class only where the square-tee sites agree "
        "within one class sd of each other; the branch sites are judged "
        "apart.  The control: our own builds drawn with the fillet at 0 "
        "read 0 at every square-tee corner, drawn at 0.30 read 0.30 within "
        "0.01 stems, under both the cubic and a quadratic (cu2qu) outline; "
        "a polygon read reads 0."),
    "amendments": (
        "2026-12-11, before the official run, after a development read of "
        "the population (its per-class table, and overlays): the K's and k's "
        "stem is read at 0.25 of the frame height, not 0.5, where the arm "
        "and leg join the stem's run; the springing notch must turn 15 "
        "degrees or more, where an old-style stem top's small wiggle stood "
        "above the notch; and an ink trap is read on the widened run, "
        "where reading every outline point within 0.35 stem of P took a "
        "curved edge leaving the corner (an arch) for a notch.  The "
        "decision rule is unchanged."),
}

#: frame per site: ``"cap"`` or ``"lc"``
SQUARE_SITES: Tuple[Tuple[str, str, str], ...] = (
    ("H_bar", "H", "cap"),
    ("E_arm", "E", "cap"),
    ("F_arm", "F", "cap"),
    ("T_crotch", "T", "cap"),
    ("t_bar", "t", "lc"),
    ("f_bar", "f", "lc"),
)
BRANCH_SITES: Tuple[Tuple[str, str, str], ...] = (
    ("n_spring", "n", "lc"),
    ("h_spring", "h", "lc"),
    ("m_spring", "m", "lc"),
    ("r_spring", "r", "lc"),
    ("R_leg_crotch", "R", "cap"),
    ("K_crotch", "K", "cap"),
    ("k_crotch", "k", "lc"),
)
SITES = SQUARE_SITES + BRANCH_SITES


def row_name(site: str, frame: str) -> str:
    return f"{site}_corner_radius_over_{'cap' if frame == 'cap' else 'lc'}_stem"


T_BAR_ROW = "T_crotch_corner_radius_over_bar_depth"
LANDED: Tuple[str, ...] = tuple(row_name(s, f) for s, _c, f in SITES) + (T_BAR_ROW,)

#: the sharp threshold, in per-mille of the em
SHARP_PM = 2.0
#: the instrument's constants, in stems (see METHOD)
STEP = 1.0 / 200.0
R_MAX = 1.5
GAP = 1.0 / 50.0
MIN_TURN = 8.0
VERTEX_DEG = 0.5
SHARP_VERTEX_DEG = 10.0
TRAP_TOL = 1.0 / 50.0
TRAP_REACH = 0.35
TRAP_CONVEX_DEG = 20.0
TRAP_TIGHT = 0.25
TRAP_MIN_TURN = 30.0
SPRING_MIN_TURN = 15.0
SQUARE_TOL = 20.0


def _domain(site: str, ch: str, frame: str) -> Dict[str, object]:
    return {"axis": "none", "cross_subject": False, "domain": "length",
            "space": "ink", "subject": ch,
            "reference": "cap stem" if frame == "cap" else "lowercase stem",
            "note": (f"the {site.replace('_', ' ')}'s concave inside corner: "
                     "the radius of the circular fillet that cuts the corner "
                     "as far as the outline does, from the corner's sharp "
                     "point, over the stem; 0 where the outline keeps its "
                     "corner")}


DOMAINS: Dict[str, Dict[str, object]] = {
    row_name(s, f): _domain(s, c, f) for s, c, f in SITES}
DOMAINS[T_BAR_ROW] = {
    "axis": "none", "cross_subject": False, "domain": "length",
    "space": "ink", "subject": "T", "reference": "T bar depth",
    "note": ("the T's crotch radius (as its cap-stem row) over the depth of "
             "its bar")}

#: the reproduction guard's table: class means over the population, filled
#: from the first official run (2026-12-11)
EXPECTED: Dict[str, Dict[str, float]] = {
    "H_bar_corner_radius_over_cap_stem": {"mean": 0.0127, "sans/grotesque": 0.0091, "sans/humanist": 0.0, "sans/geometric": 0.0, "serif": 0.0228},
    "E_arm_corner_radius_over_cap_stem": {"mean": 0.0151, "sans/grotesque": 0.0097, "sans/humanist": 0.0, "sans/geometric": 0.0, "serif": 0.0277},
    "F_arm_corner_radius_over_cap_stem": {"mean": 0.0155, "sans/grotesque": 0.0097, "sans/humanist": 0.0, "sans/geometric": 0.0, "serif": 0.0286},
    "T_crotch_corner_radius_over_cap_stem": {"mean": 0.0346, "sans/grotesque": 0.0094, "sans/humanist": 0.0011, "sans/geometric": 0.0, "serif": 0.0698},
    "t_bar_corner_radius_over_lc_stem": {"mean": 0.0129, "sans/grotesque": 0.0086, "sans/humanist": 0.0, "sans/geometric": 0.0, "serif": 0.0234},
    "f_bar_corner_radius_over_lc_stem": {"mean": 0.0117, "sans/grotesque": 0.009, "sans/humanist": 0.0, "sans/geometric": 0.0, "serif": 0.0209},
    "n_spring_corner_radius_over_lc_stem": {"mean": 0.0065, "sans/grotesque": 0.0055, "sans/humanist": 0.0, "sans/geometric": 0.0, "serif": 0.0113},
    "h_spring_corner_radius_over_lc_stem": {"mean": 0.0069, "sans/grotesque": 0.0054, "sans/humanist": 0.0, "sans/geometric": 0.0, "serif": 0.0122},
    "m_spring_corner_radius_over_lc_stem": {"mean": 0.006, "sans/grotesque": 0.0064, "sans/humanist": 0.0, "sans/geometric": 0.0, "serif": 0.0099},
    "r_spring_corner_radius_over_lc_stem": {"mean": 0.0044, "sans/grotesque": 0.0058, "sans/humanist": 0.0, "sans/geometric": 0.0, "serif": 0.0069},
    "R_leg_crotch_corner_radius_over_cap_stem": {"mean": 0.0076, "sans/grotesque": 0.0067, "sans/humanist": 0.0, "sans/geometric": 0.0, "serif": 0.0132},
    "K_crotch_corner_radius_over_cap_stem": {"mean": 0.0091, "sans/grotesque": 0.0123, "sans/humanist": 0.0, "sans/geometric": 0.0, "serif": 0.0139},
    "k_crotch_corner_radius_over_lc_stem": {"mean": 0.0159, "sans/grotesque": 0.0145, "sans/humanist": 0.0008, "sans/geometric": 0.0, "serif": 0.027},
    "T_crotch_corner_radius_over_bar_depth": {"mean": 0.037, "sans/grotesque": 0.0118, "sans/humanist": 0.0014, "sans/geometric": 0.0, "serif": 0.0737},
}

# ---------------------------------------------------------------------------
# the outline, at its native units
# ---------------------------------------------------------------------------

Seg = Tuple[Tuple[float, float], ...]


def _recording_to_contours(value) -> List[List[Seg]]:
    """A RecordingPen's value as closed contours of native segments."""
    from fontTools.pens.basePen import decomposeQuadraticSegment

    contours: List[List[Seg]] = []
    current: List[Seg] = []
    start = last = None
    for op, args in value:
        if op == "moveTo":
            current, start, last = [], args[0], args[0]
        elif op == "lineTo":
            current.append((last, args[0]))
            last = args[0]
        elif op == "curveTo":
            pts = list(args)
            if len(pts) == 3:
                current.append((last, pts[0], pts[1], pts[2]))
                last = pts[2]
            else:                                    # pragma: no cover
                raise ValueError("a curveTo of more than two off-curves")
        elif op == "qCurveTo":
            pts = list(args)
            if pts[-1] is None:                      # pragma: no cover
                raise ValueError("an all-off-curve contour")
            for off, on in decomposeQuadraticSegment(pts) if len(pts) > 2 \
                    else [(pts[0], pts[1])]:
                current.append((last, off, on))
                last = on
        elif op in ("closePath", "endPath"):
            if last is not None and start is not None and \
                    math.dist(last, start) > 1e-9:
                current.append((last, start))
            current = [s for s in current if not all(
                math.dist(s[0], p) < 1e-9 for p in s[1:])]
            if current:
                contours.append(current)
            current, start, last = [], None, None
    return contours


def simplified(draw) -> List[List[Seg]]:
    """Overlap-removed native contours of whatever ``draw(pen)`` draws."""
    from fontTools.pens.recordingPen import RecordingPen

    path = pathops.Path()
    draw(path.getPen())
    path.simplify(fix_winding=True, keep_starting_points=False)
    rec = RecordingPen()
    path.draw(rec)
    return _recording_to_contours(rec.value)


def font_contours(glyph_set, name: str) -> List[List[Seg]]:
    """A font glyph's overlap-removed native contours (components drawn)."""
    from fontTools.pens.recordingPen import RecordingPen

    path = pathops.Path()
    glyph_set[name].draw(path.getPen(glyphSet=glyph_set))
    path.simplify(fix_winding=True, keep_starting_points=False)
    rec = RecordingPen()
    path.draw(rec)
    return _recording_to_contours(rec.value)


def cubic_contours(contours) -> List[List[Seg]]:
    """Our renderer's contours (tuples of cubics), overlap-removed."""
    def draw(pen):
        for contour in contours:
            if not contour:
                continue
            pen.moveTo(tuple(contour[0][0]))
            for _p0, p1, p2, p3 in contour:
                pen.curveTo(tuple(p1), tuple(p2), tuple(p3))
            pen.closePath()
    return simplified(draw)


def _point(seg: Seg, t: float) -> np.ndarray:
    p = np.asarray(seg, dtype=float)
    n = len(p) - 1
    if n == 1:
        return p[0] + (p[1] - p[0]) * t
    if n == 2:
        return (1 - t) ** 2 * p[0] + 2 * (1 - t) * t * p[1] + t * t * p[2]
    return ((1 - t) ** 3 * p[0] + 3 * (1 - t) ** 2 * t * p[1]
            + 3 * (1 - t) * t * t * p[2] + t ** 3 * p[3])


def _d1(seg: Seg, t: float) -> np.ndarray:
    p = np.asarray(seg, dtype=float)
    n = len(p) - 1
    if n == 1:
        return p[1] - p[0]
    if n == 2:
        return 2 * ((1 - t) * (p[1] - p[0]) + t * (p[2] - p[1]))
    return 3 * ((1 - t) ** 2 * (p[1] - p[0]) + 2 * (1 - t) * t * (p[2] - p[1])
                + t * t * (p[3] - p[2]))


def _d2(seg: Seg, t: float) -> np.ndarray:
    p = np.asarray(seg, dtype=float)
    n = len(p) - 1
    if n == 1:
        return np.zeros(2)
    if n == 2:
        return 2 * (p[2] - 2 * p[1] + p[0])
    return 6 * ((1 - t) * (p[2] - 2 * p[1] + p[0]) + t * (p[3] - 2 * p[2] + p[1]))


def _tangent(seg: Seg, t: float) -> np.ndarray:
    """Unit tangent; a vanishing derivative (a handle on its own point)
    falls back to the next control point that differs."""
    d = _d1(seg, t)
    if np.hypot(*d) < 1e-9:
        p = np.asarray(seg, dtype=float)
        if t < 0.5:
            others = [q for q in p[1:] if np.hypot(*(q - p[0])) > 1e-9]
            d = others[0] - p[0] if others else d
        else:
            others = [q for q in p[-2::-1] if np.hypot(*(p[-1] - q)) > 1e-9]
            d = p[-1] - others[0] if others else d
    norm = np.hypot(*d)
    return d / norm if norm > 0 else np.array([1.0, 0.0])


def _length(seg: Seg) -> float:
    pts = np.array([_point(seg, t) for t in np.linspace(0, 1, 33)])
    return float(np.sum(np.hypot(*np.diff(pts, axis=0).T)))


def _signed_area(contour: Sequence[Seg]) -> float:
    pts = np.array([_point(s, t) for s in contour for t in (0, 0.25, 0.5, 0.75)])
    x, y = pts[:, 0], pts[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


class Walk:
    """One closed contour, walked: samples with position, heading and the
    turn at each sample (a vertex's turn, or the turn of the curve across
    the step after it)."""

    def __init__(self, contour: Sequence[Seg], step: float, sign: float):
        xs: List[np.ndarray] = []
        heading_in: List[float] = []
        heading_out: List[float] = []
        kappa: List[float] = []
        is_vertex: List[bool] = []
        segs = list(contour)
        prev_end = _tangent(segs[-1], 1.0)
        for seg in segs:
            n = max(2, int(math.ceil(_length(seg) / step)))
            ts = np.linspace(0.0, 1.0, n + 1)[:-1]
            for k, t in enumerate(ts):
                tan = _tangent(seg, t)
                d1, d2 = _d1(seg, t), _d2(seg, t)
                speed = np.hypot(*d1)
                cur = (float(d1[0] * d2[1] - d1[1] * d2[0]) / speed ** 3
                       if speed > 1e-9 else 0.0)
                xs.append(_point(seg, t))
                h = math.atan2(tan[1], tan[0])
                if k == 0:
                    heading_in.append(math.atan2(prev_end[1], prev_end[0]))
                    is_vertex.append(True)
                else:
                    heading_in.append(h)
                    is_vertex.append(False)
                heading_out.append(h)
                kappa.append(sign * cur)
            prev_end = _tangent(seg, 1.0)
        self.xy = np.array(xs)
        self.n = len(xs)
        self.h_in = np.array(heading_in)
        self.h_out = np.array(heading_out)
        self.kappa = np.array(kappa)
        self.vertex = np.array(is_vertex)
        self.sign = sign
        step_len = np.hypot(*(np.roll(self.xy, -1, axis=0) - self.xy).T)
        self.ds = step_len
        # the turn AT each sample (vertex) and ACROSS the step after it
        self.v_turn = sign * np.degrees(_wrap(self.h_out - self.h_in))
        nxt_in = np.roll(self.h_in, -1)
        self.e_turn = sign * np.degrees(_wrap(nxt_in - self.h_out))


def _wrap(a):
    return (np.asarray(a) + math.pi) % (2 * math.pi) - math.pi



def _corners(walk: Walk, stem: float, min_turn: float = MIN_TURN) -> List[Dict]:
    """Every concave corner on one walked contour (see METHOD)."""
    n = walk.n
    # with the ink on the left of travel, a concave turn is negative
    concave_v = walk.v_turn <= -VERTEX_DEG
    turn_rad = np.radians(np.abs(walk.e_turn))
    rad = np.where(turn_rad > 1e-12, walk.ds / np.maximum(turn_rad, 1e-12), np.inf)
    concave_e = (walk.e_turn < 0) & (rad < R_MAX * stem)
    event = concave_v | concave_e
    if not event.any():
        return []
    gap = GAP * stem
    runs: List[List[int]] = []
    for i in np.flatnonzero(event):
        i = int(i)
        if runs and _arc(walk, runs[-1][-1] + (1 if concave_e[runs[-1][-1]] else 0),
                         i) <= gap:
            runs[-1].append(i)
        else:
            runs.append([i])
    if len(runs) > 1:
        tail = runs[-1][-1] + (1 if concave_e[runs[-1][-1]] else 0)
        if _arc(walk, tail % n, runs[0][0]) <= gap:
            runs[0] = runs[-1] + runs[0]
            runs.pop()
    # any turn, either way: a vertex, or a step tighter than TRAP_TIGHT stems
    any_v = np.abs(walk.v_turn) >= VERTEX_DEG
    any_e = rad < TRAP_TIGHT * stem
    out: List[Dict] = []
    absorbed: set = set()
    for k, run in enumerate(runs):
        if k in absorbed:
            continue
        plain = _run_corner(walk, run[0], run[-1], bool(concave_v[run[0]]),
                            bool(concave_e[run[-1]]), stem)
        trap = _trap_corner(walk, run, any_v, any_e, stem, min_turn)
        if trap is not None:
            corner, lo, hi = trap
            inside = [j for j, other in enumerate(runs)
                      if j != k and _within(other[0], lo, hi, n)]
            absorbed.update(inside)
            out = [c for c in out if not _within(c["first"], lo, hi, n)]
            out.append(corner)
            continue
        if plain["turn"] <= -min_turn:
            out.append(plain)
    return out


def _within(i: int, lo: int, hi: int, n: int) -> bool:
    return (lo <= i <= hi) if lo <= hi else (i >= lo or i <= hi)


def _trap_corner(walk: Walk, run: List[int], any_v, any_e, stem: float,
                 min_turn: float):
    """The run widened over every turn within TRAP_REACH stems of arc on
    either side; an ink trap when that window holds TRAP_CONVEX_DEG of
    convex turn, turns concave by min_turn in all, and its outline crosses
    an edge line into the ink.  ``None`` otherwise."""
    n = walk.n
    reach = TRAP_REACH * stem
    lo, lo_vertex = run[0], True
    k, walked = run[0], 0.0
    while walked <= reach:
        k = (k - 1) % n
        walked += float(walk.ds[k])
        if walked > reach or k == run[-1]:
            break
        if any_e[k]:
            lo, lo_vertex = k, bool(any_v[k])
        if any_v[k]:
            lo, lo_vertex = k, True
    hi, hi_edge = run[-1], False
    k, walked = run[-1], 0.0
    while True:
        walked += float(walk.ds[k])
        k = (k + 1) % n
        if walked > reach or k == run[0]:
            break
        if any_v[k]:
            hi, hi_edge = k, False
        if any_e[k]:
            hi, hi_edge = k, True
    if lo == run[0] and hi == run[-1]:
        return None
    convex = sum(max(0.0, float(walk.v_turn[i])) + max(0.0, float(walk.e_turn[i]))
                 for i in _span(lo, hi, n))
    if convex < TRAP_CONVEX_DEG:
        return None
    if not lo_vertex:
        lo_vertex = bool(walk.v_turn[lo] <= -VERTEX_DEG)
    corner = _run_corner(walk, lo, hi, lo_vertex, hi_edge, stem)
    if corner["turn"] > -max(min_turn, TRAP_MIN_TURN) or not corner["trap"]:
        return None
    return corner, lo, hi


def _run_corner(walk: Walk, first: int, last: int, from_vertex: bool,
                to_edge: bool, stem: float) -> Dict:
    n = walk.n
    span = _span(first, last, n)
    turn = 0.0
    for i in span:
        if i != first or from_vertex:
            turn += float(walk.v_turn[i])
        if i != last or to_edge:
            turn += float(walk.e_turn[i])
    h_start = walk.h_in[first] if from_vertex else walk.h_out[first]
    end_i = (last + 1) % n if to_edge else last
    h_end = walk.h_in[end_i] if to_edge else walk.h_out[last]
    corner = _corner_geometry(walk, first, end_i, h_start, h_end, turn, span, stem)
    corner["first"] = first
    return corner


def _arc(walk: Walk, i: int, j: int) -> float:
    """Arc length from sample i forward to sample j (j may exceed n)."""
    n = walk.n
    if j < i:
        j += n
    total = 0.0
    for k in range(i, j):
        total += walk.ds[k % n]
    return total


def _span(first: int, last: int, n: int) -> List[int]:
    if last >= first:
        return list(range(first, last + 1))
    return list(range(first, n)) + list(range(0, last + 1))


def _intersect(a, u, b, v) -> Optional[np.ndarray]:
    cross = u[0] * v[1] - u[1] * v[0]
    if abs(cross) < 1e-9:
        return None
    t = ((b[0] - a[0]) * v[1] - (b[1] - a[1]) * v[0]) / cross
    return a + t * u


def _corner_geometry(walk: Walk, start_i: int, end_i: int, h_start: float,
                     h_end: float, turn: float, span: List[int],
                     stem: float) -> Dict:
    n = walk.n
    A, B = walk.xy[start_i], walk.xy[end_i]
    u1 = np.array([math.cos(h_start), math.sin(h_start)])
    u2 = np.array([math.cos(h_end), math.sin(h_end)])
    if start_i == end_i:
        P = A.copy()
    else:
        P = _intersect(A, u1, B, u2)
        if P is None:
            P = 0.5 * (A + B)
    opening = 180.0 + turn                         # turn is negative
    # the white side is the RIGHT of travel (ink on the left)
    w = -u1 + u2
    wn = np.hypot(*w)
    bis = w / wn if wn > 1e-9 else np.array([-u1[1], u1[0]]) * -1
    # the outline near P: the run and 1.5 stems of arc either side
    reach = int(math.ceil(1.5 * stem / max(STEP * stem, 1e-9))) + 2
    near = [(start_i - k) % n for k in range(reach, 0, -1)] + span + \
        [(end_i + k) % n for k in range(0, reach)]
    pts = walk.xy[near]
    # a dense cut: also the midpoints of each step
    nxt = walk.xy[[(i + 1) % n for i in near]]
    dense = np.vstack([pts, 0.5 * (pts + nxt)])
    dist = np.hypot(*(dense - P).T)
    cut = float(dist.min()) if start_i != end_i else 0.0
    # signed distances to the edge lines, positive on the white (right) side
    def side(Q, origin, u):
        d = Q - origin
        return -(u[0] * d[:, 1] - u[1] * d[:, 0])
    # an ink trap: the run's own outline on the ink side of an edge line
    run_pts = walk.xy[span + [end_i]]
    d1 = side(run_pts, A, u1)
    d2 = side(run_pts, B, u2)
    intrusion = float(max(0.0, -float(np.minimum(d1, d2).min())))
    half = math.radians(opening) / 2.0
    factor = 1.0 / math.sin(half) - 1.0 if 0 < half < math.pi / 2 else float("nan")
    radius = cut / factor if factor and factor > 1e-9 else float("nan")
    # tightest curvature in the run
    sharp = any(walk.v_turn[i] <= -SHARP_VERTEX_DEG for i in span)
    curv = [1.0 / abs(walk.kappa[i]) for i in span
            if walk.kappa[i] < 0 and abs(walk.kappa[i]) > 1e-12]
    r_min = 0.0 if sharp else (min(curv) if curv else float("inf"))
    return {"P": (float(P[0]), float(P[1])), "turn": float(turn),
            "opening": float(opening), "bisector": (float(bis[0]), float(bis[1])),
            "cut": cut, "radius": float(radius), "r_min": float(r_min),
            "trap": intrusion > TRAP_TOL * stem, "trap_depth": intrusion,
            "vertex_only": start_i == end_i}


def glyph_corners(contours: List[List[Seg]], stem: float,
                  min_turn: float = MIN_TURN) -> List[Dict]:
    """Every concave corner of a glyph, each tagged with its contour and
    whether that contour is a hole."""
    if not contours:
        return []
    areas = [_signed_area(c) for c in contours]
    outer = int(np.argmax(np.abs(areas)))
    sign = 1.0 if areas[outer] > 0 else -1.0       # ink on the left of travel
    out = []
    for ci, contour in enumerate(contours):
        walk = Walk(contour, STEP * stem, sign)
        hole = (areas[ci] > 0) != (sign > 0)
        for c in _corners(walk, stem, min_turn):
            c["contour"] = ci
            c["hole"] = hole
            out.append(c)
    return out


# ---------------------------------------------------------------------------
# the sites
# ---------------------------------------------------------------------------

class Glyph:
    """One glyph read for this probe: its native contours and a scanline."""

    def __init__(self, contours: List[List[Seg]]):
        self.contours = contours
        self.poly = [np.array([_point(s, t) for s in c
                               for t in np.linspace(0, 1, 17)[:-1]])
                     for c in contours]
        allp = np.vstack(self.poly) if self.poly else np.zeros((0, 2))
        self.bounds = (tuple(allp.min(axis=0)) + tuple(allp.max(axis=0))
                       if len(allp) else None)

    def h_runs(self, y: float) -> List[Tuple[float, float]]:
        xs: List[Tuple[float, int]] = []
        for poly in self.poly:
            a, b = poly, np.roll(poly, -1, axis=0)
            for (x0, y0), (x1, y1) in zip(a, b):
                if (y0 <= y < y1) or (y1 <= y < y0):
                    x = x0 + (y - y0) * (x1 - x0) / (y1 - y0)
                    xs.append((x, 1 if y1 > y0 else -1))
        xs.sort()
        runs, wind, start = [], 0, None
        for x, d in xs:
            before = wind
            wind += d
            if before == 0 and wind != 0:
                start = x
            elif before != 0 and wind == 0 and start is not None:
                runs.append((start, x))
        return runs

    def v_runs(self, x: float) -> List[Tuple[float, float]]:
        ys: List[Tuple[float, int]] = []
        for poly in self.poly:
            a, b = poly, np.roll(poly, -1, axis=0)
            for (x0, y0), (x1, y1) in zip(a, b):
                if (x0 <= x < x1) or (x1 <= x < x0):
                    y = y0 + (x - x0) * (y1 - y0) / (x1 - x0)
                    ys.append((y, 1 if x1 > x0 else -1))
        ys.sort()
        runs, wind, start = [], 0, None
        for y, d in ys:
            before = wind
            wind += d
            if before == 0 and wind != 0:
                start = y
            elif before != 0 and wind == 0 and start is not None:
                runs.append((start, y))
        return runs


def _stem_run(g: Glyph, y: float) -> Optional[Tuple[float, float]]:
    runs = g.h_runs(y)
    return runs[0] if runs else None


def _square(c: Dict) -> bool:
    return abs(c["opening"] - 90.0) <= SQUARE_TOL


def site_corners(site: str, g: Glyph, corners: List[Dict], stem: float,
                 height: float) -> List[Dict]:
    """The corners that belong to ``site`` (see METHOD's ``the sites``)."""
    if g.bounds is None:
        return []
    x0, y0, x1, y1 = g.bounds
    ch = site[0]
    if site == "H_bar":
        return [c for c in corners if _square(c)
                and 0.15 * height < c["P"][1] < 0.85 * height
                and x0 + 0.5 * stem < c["P"][0] < x1 - 0.5 * stem]
    if site in ("E_arm", "F_arm"):
        run = _stem_run(g, 0.25 * height)
        if run is None:
            return []
        return [c for c in corners if _square(c)
                and 0.2 * height < c["P"][1] < 0.8 * height
                and run[1] - 0.3 * stem < c["P"][0] < run[1] + 0.5 * stem]
    if site == "T_crotch":
        run = _stem_run(g, 0.4 * height)
        if run is None:
            return []
        return [c for c in corners if _square(c)
                and 0.5 * height < c["P"][1] < 1.05 * height
                and run[0] - 0.5 * stem < c["P"][0] < run[1] + 0.5 * stem]
    if site in ("t_bar", "f_bar"):
        run = _stem_run(g, 0.25 * height)
        if run is None:
            return []
        return [c for c in corners if _square(c)
                and 0.45 * height < c["P"][1] < 1.2 * height
                and run[0] - 0.4 * stem < c["P"][0] < run[1] + 0.4 * stem]
    if site.endswith("_spring"):
        run = _stem_run(g, 0.25 * height)
        if run is None:
            return []
        got = [c for c in corners
               if run[1] - 0.35 * stem < c["P"][0] < run[1] + 0.6 * stem
               and 0.45 * height < c["P"][1] < 1.1 * height
               and c["turn"] <= -SPRING_MIN_TURN
               and c["bisector"][1] > 0.0]
        return [max(got, key=lambda c: c["P"][1])] if got else []
    if site in ("R_leg_crotch", "K_crotch", "k_crotch"):
        run = _stem_run(g, 0.25 * height)
        if run is None:
            return []
        lo, hi = (0.1, 0.75) if site == "R_leg_crotch" else (0.15, 0.85)
        got = [c for c in corners if not c["hole"]
               and c["P"][0] > run[1] - 0.2 * stem
               and lo * height < c["P"][1] < hi * height
               and c["bisector"][0] > 0.5]
        return [min(got, key=lambda c: c["turn"])] if got else []
    raise KeyError(site)


def read_site(site: str, contours: List[List[Seg]], stem: float,
              height: float) -> Optional[Dict]:
    """One site's reading on one glyph: its corners and the summary."""
    g = Glyph(contours)
    corners = glyph_corners(contours, stem)
    got = site_corners(site, g, corners, stem, height)
    if not got:
        return None
    traps = [c for c in got if c["trap"]]
    radii = [c["radius"] for c in got if not c["trap"]]
    out = {"corners": got, "n": len(got), "traps": len(traps),
           "trap_depth": max((c["trap_depth"] for c in traps), default=0.0)}
    if not traps and radii:
        out["radius"] = float(statistics.median(radii))
        out["r_min"] = float(statistics.median(c["r_min"] for c in got))
    return out


def t_bar_depth(contours: List[List[Seg]], height: float) -> Optional[float]:
    """The T's bar depth: the vertical ink run a quarter of the way from the
    bar's left end to the stem."""
    g = Glyph(contours)
    run = _stem_run(g, 0.4 * height)
    if g.bounds is None or run is None:
        return None
    x = g.bounds[0] + 0.25 * (run[0] - g.bounds[0])
    runs = [r for r in g.v_runs(x) if r[1] > 0.5 * height]
    return (runs[-1][1] - runs[-1][0]) if runs else None


# ---------------------------------------------------------------------------
# one face
# ---------------------------------------------------------------------------

def measure_glyphs(contours_of, stems: Dict[str, float],
                   heights: Dict[str, float], upem: float) -> Dict[str, float]:
    """Every site's readings, from ``contours_of(ch)``."""
    out: Dict[str, float] = {}
    for site, ch, frame in SITES:
        stem, height = stems[frame], heights[frame]
        if not stem or not height:
            continue
        contours = contours_of(ch)
        if not contours:
            continue
        got = read_site(site, contours, stem, height)
        if got is None:
            continue
        out[f"{site}_corner_count"] = got["n"]
        if got["traps"]:
            out[f"{site}_ink_trap_depth_over_stem"] = round(got["trap_depth"] / stem, 4)
            continue
        if "radius" not in got:
            continue
        r = got["radius"]
        out[row_name(site, frame)] = round(r / stem, 4)
        out[f"{site}_corner_radius_units"] = round(r, 2)
        out[f"{site}_corner_radius_pm"] = round(1000.0 * r / upem, 3)
        out[f"{site}_corner_tightest_curvature_over_stem"] = (
            round(got["r_min"] / stem, 4) if math.isfinite(got["r_min"]) else None)
        if site == "T_crotch":
            depth = t_bar_depth(contours, height)
            if depth:
                out[T_BAR_ROW] = round(r / depth, 4)
    return {k: v for k, v in out.items() if v is not None}


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    fp = profile.fp

    def contours_of(ch):
        name = fp.gname(ch)
        if name is None:
            return None
        try:
            return font_contours(fp.glyph_set, name)
        except Exception:                              # noqa: BLE001
            return None

    return measure_glyphs(
        contours_of, {"cap": profile.cap_stem, "lc": profile.lc_stem},
        {"cap": profile.cap, "lc": profile.xh}, float(profile.upem))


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


def _style_of() -> Dict[str, str]:
    import json

    faces = json.loads(open(os.path.join(probe.WIDE, "faces.json")).read())
    return {k: str(v.get("style")) for k, v in faces.items()}


def _summary(values: Sequence[float], pm: Sequence[float]) -> str:
    vals = sorted(values)
    if not vals:
        return "n 0"
    sharp = sum(1 for v in pm if v < SHARP_PM)
    sd = statistics.pstdev(vals) if len(vals) > 1 else 0.0
    return (f"n {len(vals):2d}  sharp {sharp:2d}/{len(vals):2d}  "
            f"median {statistics.median(vals):.4f}  mean {statistics.mean(vals):.4f}  "
            f"sd {sd:.4f}  range {vals[0]:.4f}-{vals[-1]:.4f}")


def _print_table() -> int:
    """Every site by class and serif subclass, with the sharp share."""
    sweep = PROBE.sweep()
    style = _style_of()
    groups: Dict[str, List[Dict[str, float]]] = {}
    for label, row in sweep.measures.items():
        klass = sweep.classes[label]
        groups.setdefault(klass, []).append(row)
        if klass == "serif":
            groups.setdefault(f"serif/{style.get(label)}", []).append(row)
    for site, _ch, frame in SITES:
        row = row_name(site, frame)
        print(f"  {row}")
        for name, rows in sorted(groups.items()):
            vals = [r[row] for r in rows if row in r]
            pm = [r[f"{site}_corner_radius_pm"] for r in rows if row in r]
            traps = sum(1 for r in rows if f"{site}_ink_trap_depth_over_stem" in r)
            print(f"    {name:20s} {_summary(vals, pm)}  traps {traps}")
    return 0


#: our own builds, the control: (name, renderer, genome)
OURS: Tuple[Tuple[str, str, str], ...] = (
    ("neutral-grotesque", "grotesque", "neutral-grotesque"),
    ("humanist", "grotesque", "humanist"),
    ("demo-contrast", "grotesque", "demo-contrast"),
    ("test-double-storey", "grotesque", "test-double-storey"),
    ("test-single-storey", "grotesque", "test-single-storey"),
    ("serif-slab", "serif", "serif-slab"),
)
OURS_SEED = 7


def build_ours(genome_name: str, renderer: str, *, fillet: Optional[float] = None,
               seed: int = OURS_SEED, glyphs: Optional[Sequence[str]] = None):
    """One of our builds, with the fillet radius overridden when given."""
    from phene_type import api

    corpus = api.load_corpus()
    genome = api.load_genome(genome_name)
    if fillet is not None:
        params = dict(genome.renderer_params)
        block = dict(params.get(renderer) or {})
        block["fillet"] = float(fillet)
        params[renderer] = block
        genome = _with_renderer_params(genome, params)
    # A control states radii past the population's range on purpose (0.30,
    # 0.47), which the rule check refuses for a style; the instrument is what
    # is under test, so the rules are not run.
    return api.build(corpus, genome, renderer=renderer, seed=seed, epoch=0,
                     glyphs=list(glyphs) if glyphs else None,
                     validate="none" if fillet is not None else "full")


def _with_renderer_params(genome, params):
    import dataclasses

    return dataclasses.replace(genome, renderer_params=params)


def measure_font(path: str, label: str = "control",
                 quadratic: bool = False) -> Dict[str, float]:
    """This instrument on a compiled font; ``quadratic`` converts its
    outlines to quadratic first (cu2qu at 1/1000 em)."""
    from measure_wide import WideProfile

    profile = WideProfile(path, label, "control")
    if not quadratic:
        return measure_face(profile)
    from fontTools.pens.cu2quPen import Cu2QuPen
    from fontTools.pens.recordingPen import RecordingPen

    fp = profile.fp

    def contours_of(ch):
        name = fp.gname(ch)
        if name is None:
            return None
        rec = RecordingPen()
        fp.glyph_set[name].draw(Cu2QuPen(rec, max_err=profile.upem / 1000.0,
                                         reverse_direction=False))

        def draw(pen):
            rec.replay(pen)
        return simplified(draw)

    return measure_glyphs(
        contours_of, {"cap": profile.cap_stem, "lc": profile.lc_stem},
        {"cap": profile.cap, "lc": profile.xh}, float(profile.upem))


def read_ours(fillet: Optional[float] = None, quadratic: bool = False,
              builds: Sequence[Tuple[str, str, str]] = OURS
              ) -> Dict[str, Dict[str, float]]:
    from phene_type import api

    out: Dict[str, Dict[str, float]] = {}
    for name, renderer, genome_name in builds:
        result = build_ours(genome_name, renderer, fillet=fillet)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "ours.otf")
            api.save_font(result.font, path)
            out[name] = measure_font(path, name, quadratic=quadratic)
    return out


def _ours() -> int:
    for fillet in (0.30, None):
        for quadratic in (False, True):
            got = read_ours(fillet, quadratic)
            label = "shipped" if fillet is None else f"stated fillet {fillet}"
            print(f"  {label}{' (quadratic)' if quadratic else ''}")
            for name, row in got.items():
                cells = "  ".join(f"{site}={row.get(row_name(site, frame), '-')}"
                                  for site, _c, frame in SITES)
                print(f"    {name:20s} {cells}")
    return 0


class CrotchRadius(probe.Probe):
    """How round the population draws a concave inside corner."""

    module = "measure_crotch_radius"
    batch = "crotch-radius"
    out = "crotch_radius.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    subset = {m: "faces that draw the site" for m in LANDED}
    round_note = ("how round the population draws a concave inside corner: "
                  "where a straight stroke ends square on a straight stroke "
                  "(H E F T t f) and at the branch crotches (the n h m r "
                  "springing notch, the R's leg, the K's and k's V), as the "
                  "radius of the circular fillet that cuts the corner as far")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        from measure_wide import WideProfile

        return WideProfile(path, label, klass, family)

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
        ap.add_argument("--table", action="store_true",
                        help="print every site by class and serif subclass")
        ap.add_argument("--ours", action="store_true",
                        help="read our own builds with the same instrument")

    def dispatch(self, args):
        if args.print_expected:
            return _print_expected()
        if args.table:
            return _print_table()
        if args.ours:
            return _ours()
        return None


PROBE = CrotchRadius()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
