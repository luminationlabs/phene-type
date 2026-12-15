#!/usr/bin/env python3
"""Official probe: the cut plane at a diagonal terminal that reaches a corner.

The cut plane is chosen by ARCHITECTURE §5.2's ``auto`` rule in
``resolver/resolve.py:_shear_reference``, and a node on **two** frame limits
-- a corner of the frame -- falls through its frame-limit rule to the
perpendicular tie-break, which puts the plane VERTICAL where every serif face
draws a horizontal head or foot: K's arm, k's leg and x's four terminals
(``docs/research/EVALUATION-POPULATION.md`` §4.1).  The serif device is
innocent -- it places a slab on the terminal's own resolved cut plane and
never chooses orientation.  This probe makes cut-plane orientation a measured
quantity, so the tie-break rule is checked by measurement rather than by eye.

What is measured
----------------
For every diagonal stroke the corpus ends on a corner of its frame -- a node
on two limits at once -- the **orientation of the terminal's face**: the
outline beyond the point where the stroke's edges stop being straight,
weighted by how squarely each piece faces the stroke's end, so a slab's top,
a cut face or a slab's far end counts and the stroke's own edges and a
bracket do not.  That is the ink's reading of the plane the resolver chooses
(``_ink_extent``: *"the cap is the chord where the plane crosses the two
rails"*) and the plane the serif device lays its slab along.  0 is a
horizontal face -- a head, a foot, a flat cut on the metric line; 90 is a
vertical face on the body edge; ``90 - stroke angle`` is a cut square to the
stroke.  The chord between the two departure points is reported beside it as
a diagnostic: it reads the same plane on a cut and tilts with the brackets'
asymmetry on a serif, which is why it is not the row.  Twenty-four terminals: K's and k's arm and leg, x's and
X's four, v's and V's two, w's and W's outer two, y's and Y's two arms.

Each terminal is one row, ``<glyph>_<terminal>_cut_plane_deg``, over the
bound 72-face population with the class split the verdicts artifact always
carries -- a row over the 34 serif faces alone would fall under the minimum-n
bar (``analyze_wide.MIN_N_FRAC``), and the same tie-break shapes the grotesque
cut faces, so the sans half of the population is evidence too.

``--check`` asserts this code reproduces the published numbers on its
replication set -- the roles ``tools/replication.py`` resolves from the population's own
selection rule, one representative per style class, the serif role among them
-- and on our own builds.

    python tools/measure_corner_orientation.py --check   # reproduction guard
    python tools/measure_corner_orientation.py           # -> corner-orientation.json

The rows this probe produces reach ``verdicts.json`` through
``tools/regenerate_evidence.py``, which regenerates that artifact whole from
every probe's ``official_run()``.
"""
from __future__ import annotations

import math
import os
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

import probe                                                   # noqa: E402
from measure_settling import SettlingProfile                   # noqa: E402
from measure_shape_quality import (                            # noqa: E402
    OURS_CORPUS, OURS_SEED, _flatten, _runs)

ROOT, WIDE = probe.ROOT, probe.WIDE
BATCH = "corner-orientation"

#: our own builds, the replication half of the guard: the shipped grotesque
#: and the draft serif.  Both read the SAME resolved cut plane; the serif
#: build shows it as a slab, the grotesque as a face.
OURS_BUILDS: Tuple[Tuple[str, str, str], ...] = (
    ("grotesque", "grotesque",
     os.path.join(ROOT, "genomes", "shipped", "neutral-grotesque.yaml")),
    ("serif", "serif",
     os.path.join(ROOT, "genomes", "draft", "serif-transitional.yaml")),
)

Run = Tuple[float, float]

#: (key, glyph, metric line, which end, which run in the band, band lo/hi as
#: fractions of the metric line).  The BAND is where the stroke is its own
#: straight self: clear of the knee, the cross, the vertex and the crotch on
#: the inner side, clear of the serif's bracket on the outer side.  The band
#: limits for K's arm and leg are measure_wide's own (``_knee``: 0.62-0.92 and
#: 0.10-0.40), trimmed at the terminal end to clear a cap-height serif.
TERMINALS: Tuple[Tuple[str, str, str, str, str, Tuple[float, float]], ...] = (
    ("K_arm", "K", "cap", "top", "right", (0.62, 0.85)),
    ("K_leg", "K", "cap", "bottom", "right", (0.15, 0.38)),
    ("k_arm", "k", "xh", "top", "right", (0.62, 0.85)),
    ("k_leg", "k", "xh", "bottom", "right", (0.15, 0.38)),
    ("x_nw", "x", "xh", "top", "left", (0.64, 0.82)),
    ("x_ne", "x", "xh", "top", "right", (0.64, 0.82)),
    ("x_sw", "x", "xh", "bottom", "left", (0.18, 0.36)),
    ("x_se", "x", "xh", "bottom", "right", (0.18, 0.36)),
    ("X_nw", "X", "cap", "top", "left", (0.64, 0.82)),
    ("X_ne", "X", "cap", "top", "right", (0.64, 0.82)),
    ("X_sw", "X", "cap", "bottom", "left", (0.18, 0.36)),
    ("X_se", "X", "cap", "bottom", "right", (0.18, 0.36)),
    ("v_nw", "v", "xh", "top", "left", (0.62, 0.82)),
    ("v_ne", "v", "xh", "top", "right", (0.62, 0.82)),
    ("V_nw", "V", "cap", "top", "left", (0.62, 0.82)),
    ("V_ne", "V", "cap", "top", "right", (0.62, 0.82)),
    ("w_nw", "w", "xh", "top", "left", (0.62, 0.82)),
    ("w_ne", "w", "xh", "top", "right", (0.62, 0.82)),
    ("W_nw", "W", "cap", "top", "left", (0.62, 0.82)),
    ("W_ne", "W", "cap", "top", "right", (0.62, 0.82)),
    ("y_nw", "y", "xh", "top", "left", (0.62, 0.82)),
    ("y_ne", "y", "xh", "top", "right", (0.62, 0.82)),
    ("Y_nw", "Y", "cap", "top", "left", (0.62, 0.82)),
    ("Y_ne", "Y", "cap", "top", "right", (0.62, 0.82)),
)

BAND_N = 21
#: an edge is off its fitted line -- has entered a serif, a bracket or a cut
#: face -- once it departs by this fraction of the stroke's own scanline run.
DEPART_TOL = 0.10
SCAN_STEP = 0.002              # of the metric line
BISECT = 20
#: guards: the band must be the stroke and nothing else
MIN_BAND_LINES = 15
MAX_FIT_RESIDUAL = 0.015       # of the metric line
STROKE_ANGLE_RANGE = (20.0, 80.0)
#: the terminal region: from just below the first edge departure to the ink's
#: end, within this many run widths of the stroke's centreline
REGION_MARGIN = 0.01           # of the metric line
LATERAL = 1.6
#: a face whose weighted length is under this many perpendicular stroke widths
#: is a point, not a face: the terminal is pointed (or, on our own K, a
#: sliver) and states no plane.  Reported and counted, never landed.
MIN_FACE_OVER_STROKE = 0.25

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry comes from SettlingProfile.cg() (always "
        "overlap-simplified, measure_settling.py's module docstring explains "
        "why); our own geometry is the built font's outlines flattened at 64 "
        "steps per cubic.  Heights are fractions of the METRIC LINE the "
        "terminal reaches -- the cap height for uppercase, the x-height for "
        "lowercase, each read from the face's own H and x as measure_wide "
        "reads them -- because that line, and not the glyph's ink box, is "
        "what the corpus authors the terminal against.  Font units otherwise."),
    "the stroke": (
        "Over the terminal's BAND (21 scanlines) the stroke is one ink run: "
        "the leftmost or rightmost run on the scanline, on scanlines with at "
        "least two runs.  Its two ends are the stroke's edges; each is fitted "
        "x = a*y + b by least squares.  The stroke's direction is the mean of "
        "the two edge slopes, its angle from the horizontal is "
        "atan(1/|dx/dy|), and its perpendicular width is the median run width "
        "times the sine of that angle."),
    "the departure": (
        "From the band's terminal end the scan walks toward the terminal in "
        "steps of 0.002 of the metric line, following the run that contains "
        "the fitted centreline.  An edge has DEPARTED at the first height "
        "where its actual position differs from its fitted line by more than "
        "0.10 of the stroke's run width; the bracketing pair is bisected 20 "
        "times and the departure point is the fitted edge at the last "
        "on-track height.  An edge that runs straight until the ink ends "
        "departs where the ink ends: a flat cut on the metric line departs "
        "both edges there at once, which is the horizontal chord."),
    "the face": (
        "The terminal REGION is the outline from 0.01 of the metric line "
        "below the first departure to the ink's end, within 1.6 run widths "
        "of the stroke's fitted centreline.  Each outline segment in it is "
        "weighted by its length times the positive part of its OUTWARD "
        "normal's component along the stroke direction (outward decided by "
        "probing the ink half a percent of a run width to one side): a "
        "slab's top, a cut face and a slab's far end face the terminal and "
        "count; the stroke's own edges are parallel to the direction and "
        "weigh nothing; a bracket faces back down the stroke and weighs "
        "nothing.  The orientation tensor of what remains gives the face's "
        "direction; its weighted length, over the perpendicular stroke "
        "width, is the face's size."),
    "<key>_shear_plane_deg": (
        "The face's direction from the horizontal, folded into 0..90: 0 is a "
        "horizontal face (a head, a foot, a flat cut on the metric line), 90 "
        "is a vertical face on the body edge, 90 minus the stroke angle is a "
        "face square to the stroke.  This is the ink's own reading of the "
        "quantity resolver/resolve.py:_shear_reference chooses -- the cap is "
        "the chord where the plane crosses the two rails -- and it is what "
        "the serif device then lays its slab along.  The chord between the "
        "two departure points is reported beside it (`chord_deg`, "
        "diagnostic): it reads the same plane on a cut and tilts with the "
        "brackets' asymmetry on a serif, which is why it is not the row."),
    "guards": (
        "A terminal is SKIPPED, not guessed at, unless at least 15 of the 21 "
        "band scanlines show the stroke as a separate run, both edge fits "
        "have max residual under 0.015 of the metric line (the stroke really "
        "is straight there), and the stroke angle is between 20 and 80 "
        "degrees (it really is a diagonal).  A face whose weighted length "
        "is under 0.25 perpendicular stroke widths is a POINT, not a face -- "
        "a pointed terminal, or the sliver a vertical plane makes of a "
        "shallow arm -- "
        "and states no plane: it is counted under `pointed`, never landed.  "
        "n is reported per row; the minimum-n bar (analyze_wide.MIN_N_ABS / "
        "MIN_N_FRAC) decides whether a row lands at all."),
    "diagnostic kind": (
        "Per face and terminal, NOT landed: `horizontal` within 22.5 degrees "
        "of 0, `vertical` within 22.5 of 90, `perpendicular` within 8 of "
        "(90 - stroke angle) when that is itself more than 22.5 from 0, "
        "`oblique` otherwise, `pointed` under the chord guard.  Counted per "
        "class so the reader can see the population's choice as a census "
        "beside the row's mean."),
}


# --------------------------------------------------------------------------
# geometry
# --------------------------------------------------------------------------

def _fit(ys: Sequence[float], xs: Sequence[float]) -> Tuple[float, float, float]:
    """x = a*y + b by least squares; returns (a, b, max |residual|)."""
    y = np.asarray(ys, float)
    x = np.asarray(xs, float)
    design = np.vstack([y, np.ones_like(y)]).T
    a, b = np.linalg.lstsq(design, x, rcond=None)[0]
    residual = float(np.max(np.abs(x - (a * y + b))))
    return float(a), float(b), residual


def _inside(h_runs: Callable[[float], List[Run]], x: float, y: float) -> bool:
    return any(r[0] <= x <= r[1] for r in h_runs(y))


def face_orientation(contours, h_runs: Callable[[float], List[Run]],
                     u: Tuple[float, float], centre: Callable[[float], float],
                     y_start: float, end: str, lateral: float,
                     signed: bool = False
                     ) -> Tuple[float, float, float]:
    """(angle of the terminal's outward face from the horizontal in 0..90,
    its weighted length, its anisotropy).

    ``signed=True`` (the terminal-cut probe,
    ``tools/measure_terminal_cut.py``) returns the orientation SIGNED in
    (-90, 90] -- positive counter-clockwise, the face rising to the right --
    instead of folded into 0..90.  The fold is right for a diagonal terminal,
    where the plane can be anywhere between the two cardinals and only its
    distance from them means anything; it is wrong at a CARDINAL stroke, where
    a foot cut at +14 and a foot cut at -14 are different faces and folding
    destroys the difference.  The folded default is the absolute value of the
    signed one, because the tensor's own angle already lies in (-90, 90].

    Every outline segment inside the terminal region -- beyond ``y_start``
    toward the terminal, within ``lateral`` of the stroke's centreline -- is
    weighted by its length times the positive part of its OUTWARD normal's
    component along the stroke direction ``u``: the slab's top, a cut face and
    a slab's far end face the terminal and count; the stroke's own edges are
    parallel to ``u`` and weigh nothing; a bracket faces back down the stroke
    and weighs nothing.  The orientation tensor of what remains gives the
    face's direction.
    """
    ux, uy = u
    txx = txy = tyy = 0.0
    total = 0.0
    for contour in contours:
        n = len(contour)
        for i in range(n):
            (x0, y0), (x1, y1) = contour[i], contour[(i + 1) % n]
            ym = 0.5 * (y0 + y1)
            if (end == "top" and min(y0, y1) < y_start) or \
                    (end == "bottom" and max(y0, y1) > y_start):
                continue
            xm = 0.5 * (x0 + x1)
            if abs(xm - centre(ym)) > lateral:
                continue
            dx, dy = x1 - x0, y1 - y0
            length = math.hypot(dx, dy)
            if length <= 1e-9:
                continue
            dx, dy = dx / length, dy / length
            nx, ny = -dy, dx                    # one of the two normals
            probe = max(0.5, 0.02 * lateral)
            if _inside(h_runs, xm + probe * nx, ym + probe * ny):
                nx, ny = -nx, -ny               # the other one points out
            facing = nx * ux + ny * uy
            if facing <= 0:
                continue
            weight = length * facing
            txx += weight * dx * dx
            txy += weight * dx * dy
            tyy += weight * dy * dy
            total += weight
    if total <= 0:
        return 90.0, 0.0, 0.0
    angle = 0.5 * math.degrees(math.atan2(2.0 * txy, txx - tyy))
    folded = abs(angle) % 180.0
    plane = min(folded, 180.0 - folded)
    trace = txx + tyy
    disc = math.sqrt(max(0.0, (txx - tyy) ** 2 + 4 * txy * txy))
    anisotropy = disc / trace if trace > 0 else 0.0
    return (angle if signed else plane), total, anisotropy


def probe_terminal(contours, h_runs: Callable[[float], List[Run]], ref: float,
                   end: str, pick: str, band: Tuple[float, float]
                   ) -> Dict[str, object]:
    """One terminal of one glyph.  Empty dict when a guard skips it."""
    if ref <= 0:
        return {}
    lo, hi = band[0] * ref, band[1] * ref
    ys, lefts, rights = [], [], []
    for i in range(BAND_N):
        y = lo + (hi - lo) * i / (BAND_N - 1)
        runs = h_runs(y)
        if len(runs) < 2:
            continue
        run = runs[0] if pick == "left" else runs[-1]
        ys.append(y)
        lefts.append(run[0])
        rights.append(run[1])
    if len(ys) < MIN_BAND_LINES:
        return {}
    a_l, b_l, res_l = _fit(ys, lefts)
    a_r, b_r, res_r = _fit(ys, rights)
    if max(res_l, res_r) > MAX_FIT_RESIDUAL * ref:
        return {}
    run_width = float(np.median(np.asarray(rights) - np.asarray(lefts)))
    if run_width <= 0:
        return {}
    a_c, b_c = 0.5 * (a_l + a_r), 0.5 * (b_l + b_r)
    stroke_deg = math.degrees(math.atan2(1.0, abs(a_c)))
    if not (STROKE_ANGLE_RANGE[0] <= stroke_deg <= STROKE_ANGLE_RANGE[1]):
        return {}
    perp_width = run_width * math.sin(math.radians(stroke_deg))

    direction = 1.0 if end == "top" else -1.0
    start = hi if end == "top" else lo
    tol = DEPART_TOL * run_width

    def centre(y: float) -> float:
        return a_c * y + b_c

    def stroke_run(y: float) -> Optional[Run]:
        c = centre(y)
        best, best_gap = None, None
        for run in h_runs(y):
            if run[0] - 1e-9 <= c <= run[1] + 1e-9:
                return run
            gap = min(abs(run[0] - c), abs(run[1] - c))
            if gap <= 0.5 * run_width and (best_gap is None or gap < best_gap):
                best, best_gap = run, gap
        return best

    def on_track(y: float) -> Tuple[Optional[bool], Optional[bool]]:
        run = stroke_run(y)
        if run is None:
            return None, None
        return (abs(run[0] - (a_l * y + b_l)) <= tol,
                abs(run[1] - (a_r * y + b_r)) <= tol)

    # walk: the last height each edge was on track, and the first it was not
    last = {"left": start, "right": start}
    off: Dict[str, Optional[float]] = {"left": None, "right": None}
    y = start
    limit = start + direction * 0.60 * ref
    while (y - limit) * direction < 0:
        y += direction * SCAN_STEP * ref
        tl, tr = on_track(y)
        if tl is None:                      # the ink ended: both edges end here
            for side in ("left", "right"):
                if off[side] is None:
                    off[side] = y
            break
        for side, ok in (("left", tl), ("right", tr)):
            if off[side] is not None:
                continue
            if ok:
                last[side] = y
            else:
                off[side] = y
        if off["left"] is not None and off["right"] is not None:
            break
    if off["left"] is None or off["right"] is None:
        return {}                           # never left the stroke: not a terminal

    def refine(side: str, index: int) -> float:
        good, bad = last[side], off[side]  # type: ignore[assignment]
        for _ in range(BISECT):
            mid = 0.5 * (good + bad)
            ok = on_track(mid)[index]
            if ok:
                good = mid
            else:
                bad = mid
        return good

    y_l = refine("left", 0)
    y_r = refine("right", 1)
    p_l = (a_l * y_l + b_l, y_l)
    p_r = (a_r * y_r + b_r, y_r)
    dx, dy = p_r[0] - p_l[0], p_r[1] - p_l[1]
    chord = math.hypot(dx, dy)
    chord_deg = None
    if chord > 1e-9:
        folded = abs(math.degrees(math.atan2(dy, dx))) % 180.0
        chord_deg = min(folded, 180.0 - folded)

    # the stroke direction, pointing at the terminal
    norm = math.hypot(a_c, 1.0)
    u = (direction * a_c / norm, direction / norm)
    y_start = (min(y_l, y_r) - REGION_MARGIN * ref if end == "top"
               else max(y_l, y_r) + REGION_MARGIN * ref)
    plane, face, anisotropy = face_orientation(
        contours, h_runs, u, centre, y_start, end, LATERAL * run_width)

    out: Dict[str, object] = {
        "stroke_angle_deg": stroke_deg,
        "run_width": run_width,
        "perp_width": perp_width,
        "chord_deg": chord_deg,
        "chord_over_stroke": chord / perp_width,
        "face_over_stroke": face / perp_width,
        "face_anisotropy": anisotropy,
        "depart_left_over_ref": y_l / ref,
        "depart_right_over_ref": y_r / ref,
    }
    if face < MIN_FACE_OVER_STROKE * perp_width:
        out["kind"] = "pointed"
        return out
    out["cut_plane_deg"] = plane
    perpendicular = 90.0 - stroke_deg
    if perpendicular > 22.5 and abs(plane - perpendicular) <= 8.0:
        kind = "perpendicular"
    elif plane <= 22.5:
        kind = "horizontal"
    elif plane >= 67.5:
        kind = "vertical"
    else:
        kind = "oblique"
    out["kind"] = kind
    return out


def measure_glyphs(geometry: Callable[[str], Optional[object]],
                   cap: float, xh: float) -> Dict[str, Dict[str, object]]:
    """Every terminal of the table; ``geometry(ch)`` gives an h_runs-bearing
    object or None."""
    out: Dict[str, Dict[str, object]] = {}
    for key, ch, line, end, pick, band in TERMINALS:
        g = geometry(ch)
        if g is None:
            continue
        ref = cap if line == "cap" else xh
        try:
            got = probe_terminal(g.contours, g.h_runs, ref, end, pick, band)
        except Exception:
            got = {}
        if got:
            out[key] = got
    return out


def measure_face(profile: SettlingProfile) -> Dict[str, Dict[str, object]]:
    return measure_glyphs(profile.cg, profile.cap, profile.xh)


class _Polys:
    def __init__(self, polys):
        self.polys = polys
        self.contours = polys

    def h_runs(self, y: float) -> List[Run]:
        return _runs(self.polys, y, 0)


def _ink_top(polys) -> float:
    return max(p[1] for c in polys for p in c)


def build_ours(renderer: str, genome_path: str):
    from pathlib import Path

    from phene_type.build.driver import build
    from phene_type.schema.loader import load_corpus, load_genome

    corpus = load_corpus(Path(OURS_CORPUS))
    genome = load_genome(Path(genome_path))
    return build(corpus, genome, renderer=renderer, seed=OURS_SEED)


def measure_ours(result) -> Dict[str, Dict[str, object]]:
    polys = {name: _flatten(result.outlines[name], steps=64)
             for name in result.outlines}
    cap = _ink_top(polys["H"])
    xh = _ink_top(polys["x"])
    return measure_glyphs(
        lambda ch: _Polys(polys[ch]) if ch in polys else None, cap, xh)


def flat_rows(faces: Dict[str, Dict[str, Dict[str, object]]]
              ) -> Dict[str, Dict[str, float]]:
    """``{label: {"<key>_shear_plane_deg": value}}`` for analyze_wide."""
    out: Dict[str, Dict[str, float]] = {}
    for label, terminals in faces.items():
        row = {}
        for key, got in terminals.items():
            if "cut_plane_deg" in got:
                row[f"{key}_shear_plane_deg"] = float(got["cut_plane_deg"])
        if row:
            out[label] = row
    return out


NEW_ROWS: Tuple[str, ...] = tuple(f"{key}_shear_plane_deg"
                                  for key, *_ in TERMINALS)

_TERMINAL_WORDS = {
    "arm": "the arm's free end", "leg": "the leg's free end",
    "nw": "the top-left terminal", "ne": "the top-right terminal",
    "sw": "the bottom-left terminal", "se": "the bottom-right terminal",
}
_GLYPH_WORDS = {
    "K": "K", "k": "k", "x": "x", "X": "X", "v": "v", "V": "V",
    "w": "w", "W": "W", "y": "y", "Y": "Y",
}


def _domain_entry(key: str) -> Dict[str, object]:
    glyph, terminal = key.split("_", 1)
    line = "cap" if glyph.isupper() else "x-height"
    where = _TERMINAL_WORDS[terminal]
    if terminal in ("arm", "nw", "ne"):
        limit = f"the {line} line and a body-box edge"
    else:
        limit = "the baseline and a body-box edge"
    return {
        "axis": "none", "cross_subject": False, "domain": "angle",
        "reference": "degrees (no denominator)", "space": "ink",
        "subject": _GLYPH_WORDS[glyph],
        "note": (f"{_GLYPH_WORDS[glyph]}: the cut plane at {where}, a "
                 f"diagonal terminal the corpus authors on {limit} at once.  "
                 f"The direction of the terminal's face from the horizontal, "
                 f"folded into 0..90: 0 a horizontal face (head, foot, flat "
                 f"cut on the metric line), 90 a vertical face on the body "
                 f"edge, 90 minus the stroke angle a face square to the "
                 f"stroke.  Read from the terminal's outward-facing outline "
                 f"(slab top, cut face), brackets and the stroke's own edges "
                 f"weighing nothing.  Pointed terminals (face under 0.25 "
                 f"stroke widths) state no plane and are not in n"),
    }


DOMAINS: Dict[str, Dict[str, object]] = {
    f"{key}_shear_plane_deg": _domain_entry(key) for key, *_ in TERMINALS}

#: Expected readings, two decimal places in degrees.  The reference columns are
#: the REPLICATION SET's roles -- one representative per style class, and which
#: face each role resolves to is the selection rule's answer, recomputed from
#: the population at run time (``tools/replication.py``).  They are FIXED: they
#: move only if this code or the selection rule's answer moves.  The ``ours``
#: columns are LIVE reproduction guards on our own builds, and where a cell
#: carries a trailing ``diagnosis``, that is what the same guard read before
#: the corner rule was fixed, kept because deleting the number a guard was
#: written against destroys what the guard guards.  ``None`` is a terminal the
#: guards skip or read as pointed on that face.
#:
#: No cell here is a threshold: every corner resolves HORIZONTAL and reads
#: flat, the largest cell being 0.13 degrees against the kind's own
#: 22.5-degree band.
EXPECTED: Dict[str, Dict[str, Optional[float]]] = {
    #: K's arm is THE row: the corpus authored it at {h: inboard(right), v: top}
    #: until 2026-12-14,
    #: where the frame-limit rule's fit condition can decline the cap plane and
    #: resolve the node VERTICAL (the diagnosis value, a sliver tall enough to
    #: count as a face).  The lateral overflow inset brings the node inboard
    #: and the arm cuts flat on the cap line.  Until 2026-12-13 the serif
    #: build's arm was None and the grotesque's read 0.02: the knee stood at
    #: 0.65 of the cap height, inside the band, so the band's lowest lines
    #: took the arm and the leg as one run (the serif's right edge fitted to
    #: 0.044 of the cap against the 0.015 guard).  The knee stands on its
    #: class's row now (`placed: root`), under the band, and both read flat.
    "K_arm": {"grotesque-representative": 0.0,
              "humanist-representative": 2.73,
              "geometric-representative": 0.0,
              "serif-representative": 0.0,
              # 0.0 on the grotesque build until 2026-12-14, when the arm's
              # end came in from the right limit to its row's column
              "ours/grotesque": 0.01, "ours/serif": 0.0},  # diagnosis: 89.87
    "K_leg": {"grotesque-representative": 0.0,
              "humanist-representative": 2.4,
              "geometric-representative": 0.0,
              "serif-representative": 0.0,
              # was 0.13 on the serif build until 2026-12-13
              "ours/grotesque": 0.01, "ours/serif": 0.0},
    "k_arm": {"grotesque-representative": 0.0,
              "humanist-representative": 1.87,
              "geometric-representative": 0.0,
              "serif-representative": None,
              # was 0.01 / 0.17 until 2026-11-30, when the arm came to end
              # one step inboard of the right limit as K's does; the serif
              # build's k now reads as its K does.  0.02 / None until
              # 2026-12-13: inside corners drawn sharp, and the knee on its
              # class's row.  0.0 on the grotesque build until 2026-12-14,
              # when the arm's end came in to its row's column
              "ours/grotesque": 0.01, "ours/serif": 0.03},    # diagnosis: None
    "k_leg": {"grotesque-representative": 0.0,
              "humanist-representative": 2.13,
              "geometric-representative": 0.0,
              "serif-representative": 0.0,
              # was 0.0 / 0.03 until 2026-11-30: the leg roots along the
              # arm, and the arm came to end inboard of the right limit.
              # 0.01 on the grotesque build until 2026-12-14, when the arm's
              # end came in to its row's column
              "ours/grotesque": 0.0, "ours/serif": 0.0},     # diagnosis: 0.03
    "x_nw": {"grotesque-representative": 0.0,
             "humanist-representative": 1.68,
             "geometric-representative": 0.0,
             "serif-representative": 0.0,
             "ours/grotesque": 0.04, "ours/serif": 0.1},      # diagnosis: None
    "x_ne": {"grotesque-representative": 0.0,
             "humanist-representative": 1.62,
             "geometric-representative": 0.0,
             "serif-representative": 0.0,
             "ours/grotesque": 0.04, "ours/serif": 0.07},      # diagnosis: None
    "x_sw": {"grotesque-representative": 0.0,
             "humanist-representative": 1.75,
             "geometric-representative": 0.0,
             "serif-representative": 0.0,
             "ours/grotesque": 0.03, "ours/serif": 0.09},      # diagnosis: None
    "x_se": {"grotesque-representative": 0.0,
             "humanist-representative": 1.79,
             "geometric-representative": 0.0,
             "serif-representative": 0.0,
             "ours/grotesque": 0.04, "ours/serif": 0.11},      # diagnosis: None
    "X_nw": {"grotesque-representative": 0.0,
             "humanist-representative": 1.69,
             "geometric-representative": 0.0,
             "serif-representative": 0.0,
             "ours/grotesque": 0.01, "ours/serif": 0.09},
    "X_ne": {"grotesque-representative": 0.0,
             "humanist-representative": 1.72,
             "geometric-representative": 0.0,
             "serif-representative": 0.0,
             "ours/grotesque": 0.0, "ours/serif": 0.09},
    "X_sw": {"grotesque-representative": 0.0,
             "humanist-representative": 1.77,
             "geometric-representative": 0.0,
             "serif-representative": 0.0,
             "ours/grotesque": 0.01, "ours/serif": 0.1},
    "X_se": {"grotesque-representative": 0.0,
             "humanist-representative": 1.82,
             "geometric-representative": 0.0,
             "serif-representative": 0.0,
             "ours/grotesque": 0.0, "ours/serif": 0.13},
    "v_nw": {"grotesque-representative": 0.0,
             "humanist-representative": 2.88,
             "geometric-representative": 0.0,
             "serif-representative": 0.0,
             "ours/grotesque": 0.0, "ours/serif": 0.01},
    "v_ne": {"grotesque-representative": 0.0,
             "humanist-representative": 3.01,
             "geometric-representative": 0.0,
             "serif-representative": 0.0,
             "ours/grotesque": 0.0, "ours/serif": 0.01},
    "V_nw": {"grotesque-representative": 0.0,
             "humanist-representative": 3.38,
             "geometric-representative": 0.0,
             "serif-representative": 0.0,
             "ours/grotesque": 0.0, "ours/serif": 0.01},
    "V_ne": {"grotesque-representative": 0.0,
             "humanist-representative": 3.58,
             "geometric-representative": 0.0,
             "serif-representative": 0.0,
             "ours/grotesque": 0.0, "ours/serif": 0.01},
    "w_nw": {"grotesque-representative": 0.0,
             "humanist-representative": 3.45,
             "geometric-representative": 0.0,
             "serif-representative": 0.0,
             "ours/grotesque": 0.0, "ours/serif": 0.01},
    "w_ne": {"grotesque-representative": 0.0,
             "humanist-representative": 3.45,
             "geometric-representative": 0.0,
             "serif-representative": 0.0,
             "ours/grotesque": 0.0, "ours/serif": 0.01},
    "W_nw": {"grotesque-representative": 0.0,
             "humanist-representative": 3.73,
             "geometric-representative": 0.0,
             "serif-representative": 0.0,
             "ours/grotesque": 0.0, "ours/serif": 0.01},
    "W_ne": {"grotesque-representative": 0.0,
             "humanist-representative": 4.02,
             "geometric-representative": 0.0,
             "serif-representative": 0.0,
             "ours/grotesque": 0.0, "ours/serif": 0.01},
    "y_nw": {"grotesque-representative": 0.0,
             "humanist-representative": 2.55,
             "geometric-representative": 0.0,
             "serif-representative": 0.0,
             "ours/grotesque": 0.0, "ours/serif": 0.01},
    "y_ne": {"grotesque-representative": 0.0,
             "humanist-representative": 3.02,
             "geometric-representative": 0.0,
             "serif-representative": 0.0,
             "ours/grotesque": 0.0, "ours/serif": 0.01},
    "Y_nw": {"grotesque-representative": 0.0,
             "humanist-representative": 2.47,
             "geometric-representative": 0.0,
             "serif-representative": 0.0,
             "ours/grotesque": 0.01, "ours/serif": 0.05},
    "Y_ne": {"grotesque-representative": 0.0,
             "humanist-representative": 2.49,
             "geometric-representative": 0.0,
             "serif-representative": 0.0,
             "ours/grotesque": 0.0, "ours/serif": 0.05},
}


# --------------------------------------------------------------------------
# the official run
# --------------------------------------------------------------------------

KINDS = ("horizontal", "perpendicular", "vertical", "oblique", "pointed")


def census(faces: Dict[str, Dict[str, Dict[str, object]]],
           classes: Dict[str, str]) -> Dict[str, Dict[str, Dict[str, int]]]:
    """Per terminal, per class (and overall), how many faces draw each kind."""
    out: Dict[str, Dict[str, Dict[str, int]]] = {}
    for key, *_ in TERMINALS:
        per: Dict[str, Dict[str, int]] = {"all": {k: 0 for k in KINDS}}
        for label, terminals in faces.items():
            got = terminals.get(key)
            if not got:
                continue
            kind = str(got["kind"])
            klass = classes[label]
            per.setdefault(klass, {k: 0 for k in KINDS})
            per[klass][kind] += 1
            per["all"][kind] += 1
        out[key] = per
    return out


def _print_rows(rows: Sequence[Dict], missing: Sequence[str]) -> None:
    for r in rows:
        serif = r["classes"].get("serif", {})
        print(f"  {r['verdict']:9s} {r['measure']:24s} n {r['n']:2d}  "
              f"mean {r['mean']:6.2f}  sd {r['sd']:5.2f}  "
              f"[{r['min']:5.1f}, {r['max']:5.1f}]  "
              f"serif {serif.get('mean', float('nan')):6.2f} "
              f"(n {serif.get('n', 0)})")
    for measure in missing:
        print(f"  DROPPED   {measure}: too sparse for the minimum-n bar")


# --------------------------------------------------------------------------
# the reproduction guard
# --------------------------------------------------------------------------

def _readings(terminals: Dict[str, Dict[str, object]]
              ) -> Dict[str, Optional[float]]:
    return {key: (round(float(got["cut_plane_deg"]), 2)
                  if "cut_plane_deg" in got else None)
            for key, got in terminals.items()}


class CornerOrientation(probe.Probe):
    """The cut plane at a diagonal terminal that reaches a corner."""

    module = "measure_corner_orientation"
    batch = BATCH
    out = "corner-orientation.json"
    landed = NEW_ROWS
    keep = "all"
    order = "landed"
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    places = 2
    round_note = ("the corner-orientation probe, "
                  "docs/research/EVALUATION-POPULATION.md §4.1")
    population_note = (probe.REPLICATION_NOTE
                       + probe.ours_note(OURS_SEED, OURS_BUILDS, ROOT))

    measure_face = staticmethod(measure_face)

    def report(self, rows, dropped=()):
        for r in rows:
            serif = r["classes"].get("serif", {})
            print(f"  {r['verdict']:9s} {r['measure']:24s} n {r['n']:2d}  "
                  f"mean {r['mean']:6.2f}  sd {r['sd']:5.2f}  "
                  f"[{r['min']:5.1f}, {r['max']:5.1f}]  "
                  f"serif {serif.get('mean', float('nan')):6.2f} "
                  f"(n {serif.get('n', 0)})")
        for measure in dropped:
            print(f"  DROPPED   {measure}: too sparse for the minimum-n bar")

    def official_run(self, **kw):
        sweep = self.sweep(note="  {n} face(s) with at least one terminal")
        rows, _pop = self.analyse(flat_rows(sweep.measures))
        landed = self.stamp(rows)
        dropped = self.dropped(landed)
        self.report(landed, dropped)

        counts = census(sweep.measures, sweep.classes)
        ours = self.ours(measure_ours, OURS_BUILDS,
                         lambda r, g: build_ours(r, g))
        refs = {label: measure_face(p)
                for label, p in self.replication_profiles()}

        print("\ncensus (all faces / serif faces), and where our builds sit:")
        for key, *_ in TERMINALS:
            per = counts[key]
            alls = " ".join(f"{k[:4]} {per['all'][k]:2d}" for k in KINDS)
            ser = per.get("serif", {k: 0 for k in KINDS})
            sers = " ".join(f"{ser[k]:2d}" for k in KINDS)
            mine = " ".join(
                f"{name} {ours[name].get(key, {}).get('kind', '--')[:4]}"
                + ("" if "cut_plane_deg" not in ours[name].get(key, {})
                   else " %5.1f" % ours[name][key]["cut_plane_deg"])
                for name in ours)
            print(f"  {key:6s} all[{alls}] serif[{sers}]  ours: {mine}")

        return self.header(ours=ours, replication_set=refs,
                           fonts=sweep.measures, census=counts, rows=landed,
                           dropped_rows=dropped,
                           domains=self.domains_for(landed))

    def readings(self):
        faces = {label: _readings(measure_face(p))
                 for label, p in self.replication_profiles()}
        for name, renderer, genome in OURS_BUILDS:
            faces[f"ours/{name}"] = _readings(
                measure_ours(build_ours(renderer, genome)))
        return faces

    def check(self) -> int:
        """Assert this code reproduces every number in ``EXPECTED``."""
        return self.verdict(self.compare(EXPECTED, self.readings()),
                            sum(len(v) for v in EXPECTED.values()))


PROBE = CornerOrientation()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
