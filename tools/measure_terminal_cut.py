#!/usr/bin/env python3
"""Official probe: the cut plane at a CARDINAL terminal, and at c's aperture.

Why this probe exists
---------------------
A genome that sets one terminal dial for the whole face --
``terminal: {style: sheared, shear_reference: perpendicular, angle: 14}`` --
reaches **every** terminal in the build: 180 of 180, against the
grotesque genome's ``auto``, which resolves 146 of its 181 horizontal and 35
vertical.  The corner-orientation probe
(``docs/research/EVALUATION-POPULATION.md`` §4.4) measures what the
population does at the *diagonal* terminals such a dial governs -- K's and k's
arm and leg, x/X's four, v/V/w/W/y/Y's tops -- and reads every one of 1 716
readings HORIZONTAL, on all 13 humanist-class faces as on the other 59.

The OTHER terminals the same dial governs are where almost all of its ink is:
a vertical stem's foot on the baseline and head on the x-line or cap (96 of
the humanist build's 180 terminals resolve at a stroke direction of exactly
+-90 degrees), a horizontal bar's free end (31 more, at 0 or 180), and the free
end of an aperture stroke.  This probe measures those, over the same 72-face
bound population and with the same class split, so a genome's dial is decided
against the population rather than against a reading of the render.

What is measured
----------------
The **signed tilt of the terminal's face away from the plane square to its own
stroke**, positive counter-clockwise, in the glyph's own coordinates.  That is
the genome's ``$terminal.angle`` read back out of the ink: the language
defines the angle as *"the additional deviation from the resolved reference
plane"* (ARCHITECTURE §5.2) and ``shear_reference: perpendicular`` makes the
reference plane the square one, so ``angle: 14`` predicts **+14 at every
terminal in the face**, and ``auto`` with ``angle: 0`` predicts 0 wherever the
stroke is cardinal -- a flat foot, a flat head, a bar end cut square to the
baseline.  A pen held at 14 degrees tilts a foot and a head the SAME way,
which is why the sign is the row and a folded magnitude would not be.

The face itself is read by the corner-orientation probe's own machinery,
imported rather than restated (:func:`measure_corner_orientation.face_orientation`,
called with ``signed=True``): every outline segment in the terminal region
weighted by its length times how squarely its outward normal faces the
stroke's end, so a slab's top, a cut face and a slab's far end count while the
stroke's own edges and a bracket weigh nothing.  What this module adds is the
part of the corner probe that was diagonal-only: a band and a run rule for a
*cardinal* stroke (a single-run scanline is legal -- i, l, I have one stem),
the transposed scan that reads a horizontal bar's end with the same code, the
aperture terminal's self-locating band, and the sign.

Pre-registration
----------------
``METHOD`` below was written before the official run.  The band limits in
``TERMINALS`` were chosen against four faces of the fit set -- three
grotesques and one humanist -- before it, and are fixed in this table.
``--check`` asserts this code reproduces every published number on
the replication set -- the roles ``tools/replication.py`` resolves from the
population's own selection rule, one representative per style class, the
humanist role (the class under study) among them -- and on our own two builds.

    python tools/measure_terminal_cut.py --check   # reproduction guard
    python tools/measure_terminal_cut.py           # -> terminal-cut.json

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
from measure_corner_orientation import _fit, face_orientation  # noqa: E402
from measure_settling import SettlingProfile                   # noqa: E402
from measure_shape_quality import (                            # noqa: E402
    OURS_CORPUS, OURS_SEED, _flatten, _runs)

ROOT, WIDE = probe.ROOT, probe.WIDE
BATCH = "terminal-cut"

Run = Tuple[float, float]

#: our own builds: the genome whose dial this module is about, and the
#: grotesque beside it as the ``auto`` control.  Both render through the same
#: plugin, so any difference between them is the dial and nothing else.
OURS_BUILDS: Tuple[Tuple[str, str, str], ...] = (
    ("humanist", "grotesque",
     os.path.join(ROOT, "genomes", "shipped", "humanist.yaml")),
    ("grotesque", "grotesque",
     os.path.join(ROOT, "genomes", "shipped", "neutral-grotesque.yaml")),
)

#: (key, glyph, frame, scan, end, pick, band, min_runs, angle_range, family).
#:
#: ``frame`` names the length every fraction and tolerance is stated against:
#: the cap height, the x-height, or -- for a transposed scan -- the glyph's own
#: ink width.  ``scan`` is ``upright`` (horizontal scanlines, for a vertical
#: stroke) or ``transposed`` (the glyph turned a quarter turn counter-clockwise
#: and translated to ink-left, so a horizontal bar is read by the identical
#: code).  ``band`` is ``None`` where the terminal locates its own band (the
#: aperture terminals of c, whose ink range moves with how open the face is).
TERMINALS: Tuple[Tuple[str, str, str, str, str, str,
                       Optional[Tuple[float, float]], int,
                       Tuple[float, float], str], ...] = (
    # -- a vertical stem's foot on the baseline ----------------------------
    ("n_foot", "n", "xh", "upright", "bottom", "left",
     (0.15, 0.40), 2, (75.0, 90.1), "stem foot"),
    ("m_foot", "m", "xh", "upright", "bottom", "left",
     (0.15, 0.40), 2, (75.0, 90.1), "stem foot"),
    ("h_foot", "h", "xh", "upright", "bottom", "left",
     (0.15, 0.40), 2, (75.0, 90.1), "stem foot"),
    ("i_foot", "i", "xh", "upright", "bottom", "left",
     (0.15, 0.40), 1, (75.0, 90.1), "stem foot"),
    ("l_foot", "l", "xh", "upright", "bottom", "left",
     (0.15, 0.40), 1, (75.0, 90.1), "stem foot"),
    ("H_foot", "H", "cap", "upright", "bottom", "left",
     (0.15, 0.40), 2, (75.0, 90.1), "stem foot"),
    ("I_foot", "I", "cap", "upright", "bottom", "left",
     (0.15, 0.40), 1, (75.0, 90.1), "stem foot"),
    # -- a vertical stem's head on the x-line and on the cap ---------------
    ("i_head", "i", "xh", "upright", "top", "left",
     (0.58, 0.85), 1, (75.0, 90.1), "stem head"),
    ("n_head", "n", "xh", "upright", "top", "left",
     (0.90, 0.96), 2, (75.0, 90.1), "stem head"),
    ("u_head", "u", "xh", "upright", "top", "left",
     (0.55, 0.85), 2, (75.0, 90.1), "stem head"),
    ("r_head", "r", "xh", "upright", "top", "left",
     (0.87, 0.96), 2, (75.0, 90.1), "stem head"),
    ("H_head", "H", "cap", "upright", "top", "left",
     (0.58, 0.85), 2, (75.0, 90.1), "stem head"),
    ("I_head", "I", "cap", "upright", "top", "left",
     (0.58, 0.85), 1, (75.0, 90.1), "stem head"),
    # -- a horizontal bar's free end (the transposed scan) -----------------
    ("T_bar_left", "T", "width", "transposed", "bottom", "left",
     (0.14, 0.36), 1, (75.0, 90.1), "bar end"),
    ("T_bar_right", "T", "width", "transposed", "top", "left",
     (0.64, 0.86), 1, (75.0, 90.1), "bar end"),
    # -- an aperture stroke's free end -------------------------------------
    ("c_upper", "c", "xh", "upright", "bottom", "right",
     None, 2, (20.0, 90.1), "aperture terminal"),
    ("c_lower", "c", "xh", "upright", "top", "right",
     None, 2, (20.0, 90.1), "aperture terminal"),
)

BAND_N = 21
#: an edge is off its fitted line -- has entered a serif, a bracket or a cut
#: face -- once it departs by this fraction of the stroke's own scanline run.
DEPART_TOL = 0.10
SCAN_STEP = 0.002              # of the frame length
BISECT = 20
#: guards: the band must be the stroke and nothing else
MIN_BAND_LINES = 15
MAX_FIT_RESIDUAL = 0.015       # of the frame length
#: the terminal region: from just short of the first edge departure to the
#: ink's end, within this many run widths of the stroke's centreline
REGION_MARGIN = 0.01           # of the frame length
LATERAL = 1.6
#: a face whose weighted length is under this many perpendicular stroke widths
#: is a point, not a face.  Reported and counted, never landed.
MIN_FACE_OVER_STROKE = 0.25
#: the aperture terminal's self-locating band: the scan step that finds the
#: contiguous stretch of the frame over which the terminal is a separate ink
#: run, and the fractions of that stretch the band is taken from (the half
#: away from the free end, clear of the face itself and of the merge).
APERTURE_STEP = 0.005
APERTURE_BAND = (0.30, 0.70)
APERTURE_MIN_SPAN = 0.03       # of the frame length

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry comes from SettlingProfile.cg() (always "
        "overlap-simplified, measure_settling.py's module docstring explains "
        "why); our own geometry is the built font's outlines flattened at 64 "
        "steps per cubic.  Every fraction and every tolerance is stated "
        "against the terminal's own FRAME LENGTH: the cap height for an "
        "uppercase terminal, the x-height for a lowercase one, each read from "
        "the face's own H and x as measure_wide reads them, and for a "
        "transposed scan the glyph's own ink width.  Font units otherwise."),
    "the two scans": (
        "A terminal whose stroke runs VERTICALLY is read on horizontal "
        "scanlines, exactly as the corner-orientation probe reads a diagonal. "
        "A terminal whose stroke runs HORIZONTALLY -- a bar end -- is read by "
        "the same code on the glyph turned a quarter turn counter-clockwise "
        "and translated so ink-left is the origin: (x, y) -> (-y, x - "
        "ink_left).  The turn adds 90 degrees to the face AND to the stroke, "
        "so the angle between them -- which is what this module reports -- is "
        "the same number read in the untransposed glyph."),
    "the stroke": (
        "Over the terminal's BAND (21 scanlines) the stroke is one ink run: "
        "the leftmost or rightmost run on the scanline, on scanlines carrying "
        "at least `min_runs` runs -- 1 where the stem is alone in its glyph "
        "(i, l, I, and a bar in the transposed scan), 2 where it is not.  Its "
        "two ends are the stroke's edges; each is fitted x = a*y + b by least "
        "squares.  The stroke's direction is the mean of the two edge slopes, "
        "its angle from the horizontal is atan(1/|dx/dy|), and its "
        "perpendicular width is the median run width times the sine of that "
        "angle.  Contours with no point inside the band's own box are "
        "DROPPED before the face is read, so a separate mark beyond the "
        "stroke's end -- i's tittle over its stem head -- cannot be mistaken "
        "for the head's face."),
    "the departure": (
        "From the band's terminal end the scan walks toward the terminal in "
        "steps of 0.002 of the frame length, following the run that contains "
        "the fitted centreline.  An edge has DEPARTED at the first height "
        "where its actual position differs from its fitted line by more than "
        "0.10 of the stroke's run width; the bracketing pair is bisected 20 "
        "times and the departure point is the fitted edge at the last "
        "on-track height.  An edge that runs straight until the ink ends "
        "departs where the ink ends: a flat cut on the metric line departs "
        "both edges there at once."),
    "the face": (
        "measure_corner_orientation.face_orientation, imported and called "
        "with signed=True.  The terminal REGION is the outline from 0.01 of "
        "the frame length short of the first departure to the ink's end, "
        "within 1.6 run widths of the stroke's fitted centreline.  Each "
        "outline segment in it is weighted by its length times the positive "
        "part of its OUTWARD normal's component along the stroke direction: "
        "a slab's top, a cut face and a slab's far end face the terminal and "
        "count; the stroke's own edges are parallel to the direction and "
        "weigh nothing; a bracket faces back down the stroke and weighs "
        "nothing.  The orientation tensor of what remains gives the face's "
        "direction; its weighted length, over the perpendicular stroke "
        "width, is the face's size."),
    "the aperture band": (
        "c's two terminals do not sit at a fixed height: the more open the "
        "face, the shorter the stretch of x-height over which the terminal's "
        "stroke is a separate ink run (a closed grotesque of the fit set "
        "0.66-0.88, an open humanist 0.82-0.88).  So the band LOCATES "
        "ITSELF: the scan walks in from the "
        "metric line in steps of 0.005 of the x-height to the first height "
        "carrying two runs and follows that stretch to its other end; the "
        "band is the middle 30-70 % of it, which is the half away from the "
        "free end, clear of the cut face itself and of the height where the "
        "terminal merges into the bowl.  A stretch shorter than 0.03 of the "
        "x-height states no stroke and is skipped."),
    "<key>_shear_tilt_deg": (
        "The SIGNED angle from the plane SQUARE TO THE STROKE to the "
        "terminal's face, positive counter-clockwise in the glyph's own "
        "coordinates, in (-90, 90].  The stroke's direction is the fitted "
        "band's, and the square plane is that direction turned 90 degrees, so "
        "both sides of the angle are read from the same ink.  At a cardinal "
        "stroke this is the face's tilt off the frame: 0 is a flat foot, a "
        "flat head, a bar end cut square to the baseline.  It is the "
        "genome's `$terminal.angle` read back out of the ink -- ARCHITECTURE "
        "§5.2 defines that dial as the deviation from the resolved reference "
        "plane, and `shear_reference: perpendicular` makes the reference plane "
        "the square one -- so `perpendicular` + `angle: 14` predicts +14 "
        "here at EVERY terminal in a face, and `auto` + `angle: 0` predicts 0 "
        "wherever the stroke is cardinal.  The sign is the row: folded into "
        "0..90, as the corner-orientation probe folds a diagonal's plane, a "
        "pen held one way and a pen held the other are the same number.  "
        "CAVEAT, stated before the run and true of the two aperture rows "
        "only: where the stroke is a CURVE the direction depends on where "
        "along it the band sits, so a c row compares two faces' apertures as "
        "well as their cut planes; the twelve cardinal rows have no such "
        "freedom, their stroke being straight and vertical (or, transposed, "
        "horizontal) by the guards."),
    "the control rule": (
        "A row LANDS only if the probe recovers, at that terminal, the plane "
        "the two control builds' own genomes resolve there -- 0 for the "
        "grotesque (`auto` with `angle: 0`, which at a cardinal stroke is the "
        "cardinal itself) and +14 for the humanist (`perpendicular` with "
        "`angle: 14`) -- to within 1 degree.  Written before the run and "
        "kept: the control builds' planes are known exactly, from the "
        "resolver rather than from an eye, so a row that cannot reproduce "
        "them is measuring something other than the cut plane, however tight "
        "its population statistics look.  A row that fails the rule is "
        "measured, censused and reported in this file, and NOT landed; "
        "`not_landed` says which and why."),
    "guards": (
        "A terminal is SKIPPED, not guessed at, unless at least 15 of the 21 "
        "band scanlines show the stroke as a separate run, both edge fits "
        "have max residual under 0.015 of the frame length (the stroke really "
        "is straight there), and the stroke angle lies in the family's own "
        "range -- 75 to 90 degrees for a stem or a bar, 20 to 90 for an "
        "aperture terminal, whose stroke is a curve and may meet its end at "
        "any slope.  A face whose weighted length is under 0.25 perpendicular "
        "stroke widths is a POINT, not a face, and states no plane: it is "
        "counted under `pointed` and never landed.  n is reported per row; "
        "the minimum-n bar (analyze_wide.MIN_N_ABS / MIN_N_FRAC) decides "
        "whether a row lands at all."),
    "diagnostic kind": (
        "Per face and terminal, NOT landed: `square` within 5 degrees of the "
        "plane square to the stroke, `oblique` between 5 and 45, `turned` "
        "beyond 45 (the face has swung past the halfway point toward the "
        "stroke's own direction), `pointed` under the face guard.  Counted "
        "per class so the reader can see the population's choice as a census "
        "beside the row's mean.  The face's angle from the HORIZONTAL is "
        "kept beside it per face (`face_from_horizontal_deg`, diagnostic) so "
        "a reader can separate a moved cut plane from a moved stroke."),
}


# --------------------------------------------------------------------------
# geometry
# --------------------------------------------------------------------------

class _Polys:
    """An h_runs-bearing wrapper around a list of point contours."""

    def __init__(self, polys):
        self.polys = polys
        self.contours = polys

    def h_runs(self, y: float) -> List[Run]:
        return _runs(self.polys, y, 0)


def transpose(contours) -> Tuple[object, float]:
    """The glyph turned a quarter turn counter-clockwise, and its ink width.

    ``(x, y) -> (-y, x - ink_left)``: a horizontal bar becomes a vertical
    stroke, its free right end becomes a top end, and the new vertical
    coordinate runs from 0 at ink-left to the ink width at ink-right, so a
    band stated as a fraction of that width means what it says.
    """
    xs = [p[0] for c in contours for p in c]
    left, right = min(xs), max(xs)
    turned = [[(-y, x - left) for (x, y) in c] for c in contours]
    return _Polys(turned), right - left


def band_contours(contours, band: Tuple[float, float],
                  x_lo: float, x_hi: float):
    """Contours whose bounding box meets the band's own box.

    A separate mark beyond the stroke's end -- i's and j's tittle over the
    stem head -- is a contour of its own whose box never reaches the band, and
    dropping it is what keeps it out of the head's face.  A serif is part of
    the stem's contour and is never dropped.  The test is on the BOX, not on
    the points: a straight stem edge carries no point between its two ends,
    and testing points would drop the stroke itself.
    """
    lo, hi = band
    kept = []
    for contour in contours:
        ys = [p[1] for p in contour]
        xs = [p[0] for p in contour]
        if min(ys) <= hi and max(ys) >= lo and min(xs) <= x_hi \
                and max(xs) >= x_lo:
            kept.append(contour)
    return kept


def aperture_band(h_runs: Callable[[float], List[Run]], ref: float,
                  end: str, min_runs: int) -> Optional[Tuple[float, float]]:
    """The self-locating band of an aperture terminal (METHOD, above).

    ``end`` is the direction the terminal's free end points: ``bottom`` for
    c's upper terminal (whose stroke hangs down into the aperture), ``top``
    for c's lower one.  The stretch is walked in from the metric line the
    stroke's other end reaches.
    """
    steps = [i * APERTURE_STEP for i in
             range(int(0.05 / APERTURE_STEP), int(0.95 / APERTURE_STEP) + 1)]
    if end == "bottom":
        steps.reverse()                 # c's upper terminal: in from the top
    stretch: List[float] = []
    for frac in steps:
        if len(h_runs(frac * ref)) >= min_runs:
            stretch.append(frac)
        elif stretch:
            break
    if len(stretch) < 2:
        return None
    lo, hi = min(stretch), max(stretch)
    if hi - lo < APERTURE_MIN_SPAN:
        return None
    span = hi - lo
    return (lo + APERTURE_BAND[0] * span, lo + APERTURE_BAND[1] * span)


def probe_terminal(contours, h_runs: Callable[[float], List[Run]], ref: float,
                   end: str, pick: str, band: Optional[Tuple[float, float]],
                   min_runs: int, angle_range: Tuple[float, float]
                   ) -> Dict[str, object]:
    """One terminal of one glyph.  Empty dict when a guard skips it."""
    if ref <= 0:
        return {}
    if band is None:
        band = aperture_band(h_runs, ref, end, min_runs)
        if band is None:
            return {}
    lo, hi = band[0] * ref, band[1] * ref
    ys, lefts, rights = [], [], []
    for i in range(BAND_N):
        y = lo + (hi - lo) * i / (BAND_N - 1)
        runs = h_runs(y)
        if len(runs) < min_runs:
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
    if not (angle_range[0] <= stroke_deg <= angle_range[1]):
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
        return {}                           # never left the stroke

    def refine(side: str, index: int) -> float:
        good, bad = last[side], off[side]  # type: ignore[assignment]
        for _ in range(BISECT):
            mid = 0.5 * (good + bad)
            if on_track(mid)[index]:
                good = mid
            else:
                bad = mid
        return good

    y_l = refine("left", 0)
    y_r = refine("right", 1)
    norm = math.hypot(a_c, 1.0)
    u = (direction * a_c / norm, direction / norm)
    y_start = (min(y_l, y_r) - REGION_MARGIN * ref if end == "top"
               else max(y_l, y_r) + REGION_MARGIN * ref)
    kept = band_contours(contours, (lo, hi),
                         min(lefts) - 2.0 * run_width,
                         max(rights) + 2.0 * run_width)
    face_deg, face, anisotropy = face_orientation(
        kept, h_runs, u, centre, y_start, end, LATERAL * run_width,
        signed=True)
    # the plane SQUARE to the stroke, and the face's signed deviation from it
    perp_deg = math.degrees(math.atan2(1.0, a_c)) + 90.0
    tilt = ((face_deg - perp_deg + 90.0) % 180.0) - 90.0

    out: Dict[str, object] = {
        "stroke_angle_deg": stroke_deg,
        "band": [band[0], band[1]],
        "run_width": run_width,
        "perp_width": perp_width,
        "face_from_horizontal_deg": face_deg,
        "face_over_stroke": face / perp_width,
        "face_anisotropy": anisotropy,
        "depart_left_over_ref": y_l / ref,
        "depart_right_over_ref": y_r / ref,
    }
    if face < MIN_FACE_OVER_STROKE * perp_width:
        out["kind"] = "pointed"
        return out
    out["cut_tilt_deg"] = tilt
    if abs(tilt) < 5.0:
        out["kind"] = "square"
    elif abs(tilt) <= 45.0:
        out["kind"] = "oblique"
    else:
        out["kind"] = "turned"
    return out


def measure_glyphs(geometry: Callable[[str], Optional[object]],
                   cap: float, xh: float) -> Dict[str, Dict[str, object]]:
    """Every terminal of the table; ``geometry(ch)`` gives an h_runs-bearing
    object or None."""
    out: Dict[str, Dict[str, object]] = {}
    for key, ch, frame, scan, end, pick, band, min_runs, ar, _fam in TERMINALS:
        g = geometry(ch)
        if g is None:
            continue
        if scan == "transposed":
            g, ref = transpose(g.contours)
        else:
            ref = cap if frame == "cap" else xh
        try:
            got = probe_terminal(g.contours, g.h_runs, ref, end, pick, band,
                                 min_runs, ar)
        except Exception:
            got = {}
        if got:
            out[key] = got
    return out


def measure_face(profile: SettlingProfile) -> Dict[str, Dict[str, object]]:
    return measure_glyphs(profile.cg, profile.cap, profile.xh)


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
    """``{label: {"<key>_shear_tilt_deg": value}}`` for analyze_wide."""
    out: Dict[str, Dict[str, float]] = {}
    for label, terminals in faces.items():
        row = {}
        for key, got in terminals.items():
            if "cut_tilt_deg" in got:
                row[f"{key}_shear_tilt_deg"] = float(got["cut_tilt_deg"])
        if row:
            out[label] = row
    return out


#: Measured, censused, reported -- and NOT landed, each because the control
#: rule above turned it down.  Deleting the code that measures them would
#: destroy the evidence for the exclusion, so they stay in ``TERMINALS`` and
#: their readings stay in the JSON; only ``NEW_ROWS`` is short.
NOT_LANDED: Dict[str, str] = {
    "l_foot": (
        "alternate-mixed, and no control.  Seven of the 66 faces that state a "
        "plane here draw l with a TAIL, so the row censuses a alternate rather "
        "than a cut plane (the humanist class means -4.86 against 0.01 on "
        "every other foot, and its own sd is 7.9 against 0.1); and our "
        "humanist build's l is tailed too, by the genome's `alternates: "
        "[tailed]`, so it has no foot for the control to check."),
    "n_head": (
        "the stroke is not parallel-sided there.  The band that clears n's "
        "branch still sits inside the branch's taper relief, which tilts the "
        "fitted stroke and with it the plane square to it: our humanist "
        "control reads 20.93 where its genome resolves 14.  i_head, u_head, "
        "H_head and I_head measure the same terminal on a parallel-sided "
        "stem and pass the control exactly."),
    "r_head": (
        "no control at all: r's arm springs so close to the head that the "
        "guards skip the terminal on BOTH our builds, so nothing checks what "
        "the row measures; and the same taper as n_head is in it."),
    "c_upper": (
        "the method fails its own control.  Our grotesque build resolves c's "
        "terminal HORIZONTAL by construction (`auto`, a stroke authored "
        "vertical, no frame limit: the perpendicular rule picks the "
        "horizontal cardinal) and the probe reads its face at 37.46 degrees "
        "from the horizontal.  On a curve the edges leave their fitted lines "
        "before the cut face begins, so the region takes in the bowl as well "
        "as the terminal.  The aperture terminal is therefore NOT measured by "
        "this batch and stays an open item."),
    "c_lower": (
        "the same failure as c_upper, on the same control: -31.67 degrees "
        "against a plane the resolver puts at horizontal."),
}

NEW_ROWS: Tuple[str, ...] = tuple(f"{key}_shear_tilt_deg"
                                  for key, *_ in TERMINALS
                                  if key not in NOT_LANDED)

_WHERE = {
    "n_foot": ("n", "the left stem's foot on the baseline"),
    "m_foot": ("m", "the left stem's foot on the baseline"),
    "h_foot": ("h", "the stem's foot on the baseline"),
    "i_foot": ("i", "the stem's foot on the baseline"),
    "l_foot": ("l", "the stem's foot on the baseline"),
    "H_foot": ("H", "the left stem's foot on the baseline"),
    "I_foot": ("I", "the stem's foot on the baseline"),
    "i_head": ("i", "the stem's head at the x-line"),
    "n_head": ("n", "the left stem's head at the x-line"),
    "u_head": ("u", "the left stem's head at the x-line"),
    "r_head": ("r", "the stem's head at the x-line"),
    "H_head": ("H", "the left stem's head at the cap line"),
    "I_head": ("I", "the stem's head at the cap line"),
    "T_bar_left": ("T", "the bar's free left end"),
    "T_bar_right": ("T", "the bar's free right end"),
    "c_upper": ("c", "the upper aperture terminal's free end"),
    "c_lower": ("c", "the lower aperture terminal's free end"),
}


def _domain_entry(key: str) -> Dict[str, object]:
    glyph, where = _WHERE[key]
    curve = key.startswith("c_")
    cardinal = ("vertical" if key.startswith("T_bar") else "horizontal")
    frame = ("" if curve else
             f"  The stroke here is cardinal, so the square plane is the "
             f"{cardinal} one and 0 is a face square to the frame.")
    caveat = ("  The stroke here is a CURVE, so its direction depends on "
              "where along it the band sits and this row compares apertures "
              "as well as cut planes." if curve else "")
    return {
        "axis": "none", "cross_subject": False, "domain": "angle",
        "reference": "degrees (no denominator), SIGNED", "space": "ink",
        "subject": glyph,
        "note": (f"{glyph}: the cut tilt at {where}.  The SIGNED angle from "
                 f"the plane SQUARE TO THE STROKE to the terminal's face, "
                 f"positive counter-clockwise in the glyph's own coordinates, "
                 f"in (-90, 90] -- the genome's $terminal.angle read back out "
                 f"of the ink.{frame}  A pen held at an angle tilts a foot "
                 f"and a head the SAME way, so the sign carries the pen and a "
                 f"folded magnitude would not.  Read from the terminal's "
                 f"outward-facing outline (slab top, cut face), brackets and "
                 f"the stroke's own edges weighing nothing.{caveat}  Pointed "
                 f"terminals (face under 0.25 stroke widths) state no plane "
                 f"and are not in n"),
    }


DOMAINS: Dict[str, Dict[str, object]] = {
    f"{key}_shear_tilt_deg": _domain_entry(key) for key, *_ in TERMINALS}

#: Pre-registered readings, two decimal places in degrees.  The reference
#: columns are the REPLICATION SET's roles and are FIXED -- they are what the
#: faces those roles resolve to measure, and they can only change if this code
#: or the selection rule's answer changes.  The ``ours`` columns are live
#: reproduction guards on our own builds, and they are the control rule made
#: arithmetic: **0 wherever the genome resolves the cardinal, +14 wherever
#: `perpendicular` + `angle: 14` sets the plane**, so a genome change moves
#: them and the value each had before must be kept beside it.  ``None`` is a
#: terminal the guards skip, or read as pointed, on that face.
#:
#: ``genomes/shipped/humanist.yaml`` scopes its terminal dial by STROKE ROLE
#: (``terminal_roles:``) and cuts square at every role the population measures
#: square, so the humanist column reads **0 at all twelve LANDED rows**; the
#: value each cell had under a face-wide dial is kept beside it.  The two ``c``
#: rows are oblique: their terminals are on ``bowl``, one of the roles the
#: genome keeps oblique.  ``l_foot`` differs for another reason entirely and
#: says so at its own cell.  **No reference column moves with the genome**,
#: because no measuring line of this module changes -- only the genome it
#: reads.
#:
#: The reference columns are the REPLICATION SET's roles -- one representative
#: per style class -- and which face each role resolves to is the selection
#: rule's answer, recomputed from the population at run time
#: (``tools/replication.py``).  The columns published against named faces are
#: archived in ``refdata/replication-history/measure_terminal_cut.json``.
EXPECTED: Dict[str, Dict[str, Optional[float]]] = {
    #: The six parallel-sided stem feet: every role of the replication set
    #: reads a FLAT foot, and both our grotesque and our humanist read the
    #: cardinal they resolve.
    "n_foot": {"grotesque-representative": -0.0,
               "humanist-representative": -0.0,
               "geometric-representative": 0.0,
               "serif-representative": -0.0,
               "ours/humanist": 0.0,  # was +14.04, the face-wide dial
               "ours/grotesque": 0.0},
    "m_foot": {"grotesque-representative": -0.0,
               "humanist-representative": -0.0,
               "geometric-representative": 0.0,
               "serif-representative": -0.0,
               "ours/humanist": 0.0,  # was +14.04
               "ours/grotesque": 0.0},
    "h_foot": {"grotesque-representative": -0.0,
               "humanist-representative": -0.0,
               "geometric-representative": 0.0,
               "serif-representative": 0.17,
               "ours/humanist": 0.0,  # was +14.04
               "ours/grotesque": 0.0},
    "i_foot": {"grotesque-representative": -0.0,
               "humanist-representative": -0.0,
               "geometric-representative": 0.0,
               "serif-representative": -0.0,
               "ours/humanist": 0.0,  # was +14.04
               "ours/grotesque": 0.0},
    #: NOT LANDED (NOT_LANDED['l_foot']): the row censuses a ALTERNATE.  Seven
    #: of the 66 population faces that state a plane here draw l with a tail
    #: and read about -12 (the humanist class mean -4.86 against 0.01 on every
    #: other foot), and ours is tailed too under `alternates: [tailed]`.  None
    #: of the four roles the replication set resolves to draws the tail, so
    #: all four columns read flat: the role columns cannot show this row's
    #: defect, and NOT_LANDED, which is over the population, is what states
    #: it.
    #: Our humanist cell reads ``None`` for a reason that is a BOX and not a
    #: plane: the `xxnarrow` body this genome's TAILED l sits in is wide enough
    #: that the tail leaves the band the guards scan, so the terminal is
    #: skipped.  The row is not landed either way.
    "l_foot": {"grotesque-representative": -0.0,
               "humanist-representative": 0.0,
               "geometric-representative": 0.0,
               "serif-representative": 0.17,
               "ours/humanist": None,  # was -17.37
               "ours/grotesque": 0.0},
    "H_foot": {"grotesque-representative": 0.0,
               "humanist-representative": 0.0,
               "geometric-representative": 0.0,
               "serif-representative": -0.09,
               "ours/humanist": 0.0,  # was +14.17
               "ours/grotesque": 0.0},
    "I_foot": {"grotesque-representative": 0.0,
               "humanist-representative": 0.0,
               "geometric-representative": 0.0,
               "serif-representative": -0.08,
               "ours/humanist": 0.0,  # was +14.17
               "ours/grotesque": 0.0},
    #: The four heads.  The SERIF role's i head is skipped (its serif enters
    #: the band); its u head reads 4.32, the bracket's own asymmetry, and is
    #: the reason a serif face is in this guard at all.  Three of the four
    #: are a STEM's head and ``u_head`` is NOT -- the probe picks the left
    #: stroke at u's top and u's left limb is the ARCH (u.yaml: `arch` from
    #: the branch to `arch.top`, role $shoulder).  It matters to a role-scoped
    #: genome and to nothing else, and it is why
    #: ``terminal_roles.shoulder`` reads square in the humanist genome.
    "i_head": {"grotesque-representative": 0.0,
               "humanist-representative": 0.0,
               "geometric-representative": 0.0,
               "serif-representative": None,
               "ours/humanist": 0.0,  # was +14.04
               "ours/grotesque": 0.0},
    #: NOT LANDED (NOT_LANDED['n_head']): the branch's taper tilts the fitted
    #: stroke.  Our humanist control reads 4.52 where the plane is 0, which
    #: is a defect and not a measurement.  The
    #: humanist role reads -8.28 here, the largest reference reading of the
    #: whole table outside the two c rows, and it is the same defect seen on
    #: a face: a branch, not a cut plane.
    "n_head": {"grotesque-representative": -0.11,
               "humanist-representative": -8.28,
               "geometric-representative": 0.0,
               "serif-representative": None,
               "ours/humanist": 4.52,  # was +20.93
               "ours/grotesque": None},
    "u_head": {"grotesque-representative": 0.0,
               "humanist-representative": 0.0,
               "geometric-representative": 0.0,
               "serif-representative": 4.32,
               "ours/humanist": 0.0,  # was +14.04; $shoulder, not $stem
               "ours/grotesque": 0.0},
    #: NOT LANDED (NOT_LANDED['r_head']): neither control build states a
    #: plane.
    "r_head": {"grotesque-representative": 2.2,
               "humanist-representative": -4.63,
               "geometric-representative": 0.0,
               "serif-representative": None,
               "ours/humanist": None, "ours/grotesque": None},
    "H_head": {"grotesque-representative": 0.0,
               "humanist-representative": 0.0,
               "geometric-representative": 0.0,
               "serif-representative": 0.07,
               # The shipped genomes are generated and every frame is the
               # population's, so H's cap height and stems move with it and
               # the head cut's tiny residual tilt moves with them.  Still
               # `square` (< 5 deg).  -0.14 / -0.23 until 2026-12-05, when
               # the H's bar came to keep its plain width up to the stems:
               # the head's cut is unchanged and the stem line the tilt is
               # read against moves with the ink under it.  -0.37 / -0.43
               # until 2026-12-13, when the inside corners came to be drawn
               # sharp: the H's bar no longer rounds into the stem the tilt
               # is read against, and the head reads the population's 0.
               "ours/humanist": 0.0,  # was +14.06
               "ours/grotesque": 0.0},
    "I_head": {"grotesque-representative": 0.0,
               "humanist-representative": 0.0,
               "geometric-representative": 0.0,
               "serif-representative": 0.07,
               "ours/humanist": 0.0,  # was +14.17
               "ours/grotesque": 0.0},
    #: The two bar ends, read through the transposed scan.  The SERIF role's T
    #: carries serifs on both bar ends and the guards skip them.
    "T_bar_left": {"grotesque-representative": 0.0,
                   "humanist-representative": 0.0,
                   "geometric-representative": 0.0,
                   "serif-representative": None,
                   "ours/humanist": -0.0,  # was +13.86
                   "ours/grotesque": -0.0},
    "T_bar_right": {"grotesque-representative": 0.0,
                    "humanist-representative": -0.0,
                    "geometric-representative": 0.0,
                    "serif-representative": None,
                    "ours/humanist": -0.0,  # was +13.86
                    "ours/grotesque": -0.0},
    #: NOT LANDED (NOT_LANDED['c_upper'] / ['c_lower']): the two rows whose
    #: control failed.  Our grotesque build resolves c's terminal HORIZONTAL
    #: and the probe reads 15.49 / -12.66 off square (37.46 / -31.67 from the
    #: horizontal), so the region is taking in the bowl as well as the cut.
    #: Kept in the guard because the exclusion is a published claim too.  The
    #: humanist cells are NOT square: c's two terminals are on the
    #: $bowl role, and $bowl is one of the four roles the genome keeps oblique
    #: precisely because these two rows could not measure it.  The reference
    #: columns spread from -26.43 to +15.81, which is the caveat in METHOD's
    #: `<key>_shear_tilt_deg` entry made visible: on a CURVE these rows compare
    #: apertures as well as cut planes.
    "c_upper": {"grotesque-representative": -5.7,
                "humanist-representative": -23.65,
                "geometric-representative": -26.43,
                "serif-representative": 15.81,
                "ours/humanist": 13.23, "ours/grotesque": 15.49},
    "c_lower": {"grotesque-representative": 5.0,
                "humanist-representative": -0.15,
                "geometric-representative": 26.43,
                "serif-representative": None,
                "ours/humanist": -10.33, "ours/grotesque": -12.66},
}


# --------------------------------------------------------------------------
# the official run
# --------------------------------------------------------------------------

KINDS = ("square", "oblique", "turned", "pointed")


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
        hum = r["classes"].get("humanist", {})
        print(f"  {r['verdict']:9s} {r['measure']:26s} n {r['n']:2d}  "
              f"mean {r['mean']:6.2f}  sd {r['sd']:5.2f}  "
              f"[{r['min']:6.2f}, {r['max']:6.2f}]  "
              f"humanist {hum.get('mean', float('nan')):6.2f} "
              f"(n {hum.get('n', 0)})")
    for measure in missing:
        print(f"  DROPPED   {measure}: too sparse for the minimum-n bar")


# --------------------------------------------------------------------------
# the reproduction guard
# --------------------------------------------------------------------------

def _readings(terminals: Dict[str, Dict[str, object]]
              ) -> Dict[str, Optional[float]]:
    return {key: (round(float(got["cut_tilt_deg"]), 2)
                  if "cut_tilt_deg" in got else None)
            for key, got in terminals.items()}


class TerminalCut(probe.Probe):
    """The humanist cut: the plane at a CARDINAL terminal, signed."""

    module = "measure_terminal_cut"
    batch = BATCH
    out = "terminal-cut.json"
    landed = NEW_ROWS
    keep = "all"
    order = "landed"
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    places = 2
    round_note = ("the terminal-cut probe "
                  "(what the humanist class does at the terminals the "
                  "humanist genome's single `perpendicular` dial governs and "
                  "the corner-orientation probe does not reach)")
    population_note = (probe.REPLICATION_NOTE
                       + probe.ours_note(OURS_SEED, OURS_BUILDS, ROOT))

    measure_face = staticmethod(measure_face)
    report = staticmethod(_print_rows)

    def replication_profiles(self):
        """The replication set, by role (``tools/replication.py``).

        One representative per style class, so a guard made only of
        grotesques -- which would assert that every row reads zero and would
        pass with the whole humanist region deleted -- is not what this is.
        The HUMANIST role is here because the humanist class is the subject;
        the geometric and the serif roles are here because their terminals
        differ from a grotesque's in the two other ways a face can differ (a
        circular aperture, a bracketed foot), so a guard that survives them
        is reading the ink.  Which face each role resolves to is the
        selection rule's answer, recomputed from the population at run time
        and never spelled here.
        """
        return super().replication_profiles()

    def official_run(self, **kw):
        sweep = self.sweep()
        every = tuple(f"{key}_shear_tilt_deg" for key, *_ in TERMINALS)
        all_rows, _pop = self.analyse(flat_rows(sweep.measures))
        all_rows = self.stamp(all_rows, keep=every)
        landed = [r for r in all_rows if r["measure"] in NEW_ROWS]
        held = [r for r in all_rows if r["measure"] not in NEW_ROWS]
        for r in held:      # a held row carries neither stamp: it is not landed
            r.pop("batch", None)
            r.pop("corpus", None)
        dropped = self.dropped(landed)
        _print_rows(landed, dropped)
        print("  -- held back by the control rule, measured and not landed:")
        _print_rows(held, [])

        counts = census(sweep.measures, sweep.classes)
        ours = self.ours(measure_ours, OURS_BUILDS,
                         lambda r, g: build_ours(r, g))
        refs = {label: measure_face(p)
                for label, p in self.replication_profiles()}

        print("\ncensus (all faces / humanist faces), and where our builds sit:")
        for key, *_ in TERMINALS:
            per = counts[key]
            alls = " ".join(f"{k[:4]} {per['all'][k]:2d}" for k in KINDS)
            hum = per.get("humanist", {k: 0 for k in KINDS})
            hums = " ".join(f"{hum[k]:2d}" for k in KINDS)
            mine = " ".join(
                f"{name} {ours[name].get(key, {}).get('kind', '--')[:4]}"
                + ("" if "cut_tilt_deg" not in ours[name].get(key, {})
                   else " %6.2f" % ours[name][key]["cut_tilt_deg"])
                for name in ours)
            print(f"  {key:12s} all[{alls}] hum[{hums}]  ours: {mine}")

        return self.header(ours=ours, replication_set=refs,
                           fonts=sweep.measures, census=counts, rows=landed,
                           held_rows=held, not_landed=NOT_LANDED,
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
        """Assert this code reproduces every published number."""
        return self.verdict(self.compare(EXPECTED, self.readings()),
                            sum(len(v) for v in EXPECTED.values()))

    def arguments(self, ap):
        ap.add_argument("--print-expected", action="store_true",
                        help="print the replication table this code measures")

    def dispatch(self, args):
        if not args.print_expected:
            return None
        faces = self.readings()
        order = [label for label, _ in self.replication_profiles()] + \
            [f"ours/{n}" for n, *_ in OURS_BUILDS]
        print("EXPECTED = {")
        for key, *_ in TERMINALS:
            cells = ", ".join(
                f'"{face}": {faces.get(face, {}).get(key)!r}' for face in order)
            print(f'    "{key}": {{{cells}}},')
        print("}")
        return 0


PROBE = TerminalCut()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
