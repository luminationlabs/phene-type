#!/usr/bin/env python3
"""Official probe: where the comma's head stands, and how its tail ends.

What this probe is for
----------------------
The comma is the period's dot plus a tail (``corpus/lowercase/comma.yaml``).
The landed comma rows say how tall and wide the mark is and where its tip
stands (``comma_ink_top_over_x_height``, ``comma_width_over_lc_stem``,
``comma_tip_h_over_ink_width``, ``comma_tip_v_over_x_height``); none says
where the head stands across the mark, which way the tail is travelling when
it ends, how much thinner it is there than where it leaves the head, or the
face that cuts it.  This probe reads those four things, and lands three of
them.

What is measured, per face, on the comma
----------------------------------------
* ``comma_head_right_over_ink_width`` and ``comma_head_left_over_ink_width``
  -- the HEAD is the widest horizontal ink extent on 60 scanlines from the
  baseline to the ink top; its right and left ends, from the ink box's left
  over the ink width.
* ``comma_tail_end_direction_deg`` -- the direction the tail is travelling
  at its tip, in degrees counter-clockwise from rightward (a tail ending down
  and to the left reads between -90 and -180), read on its CENTRELINE: the
  ridge of the ink's distance field (the pixels whose distance to the
  nearest uninked pixel is no less than both neighbours' along one of the
  four axes) below the baseline, where its inscribed radius is at least
  0.25 lowercase stems, between 0.35 and 1.20 stems from the tip; a quadratic in the distance from
  the tip fitted to those pixels' x and to their y; its tangent at the tip.
  The tip is the lowest point of the outline resampled every 0.02 stems;
  where the bottom is a run within 0.005 of the ink height of the lowest,
  its rightmost point.  This reader replaces the outer-edge reader, which
  missed its control on the humanist (second amendment, METHOD).
* ``comma_tail_cut_plane_deg`` -- the face that cuts the tail, from the
  horizontal, folded into 0..90: the orientation tensor of every outline
  segment within half a stem of the tip whose OUTWARD normal faces along the
  end direction by more than cos 30 degrees, weighted by its length times
  that facing (``measure_open_tail.py``'s reading of the e's cut, narrowed).
* ``comma_tail_end_over_root_width_ratio`` -- how much the tail thins: its
  thickness 0.25 lowercase stems above the ink bottom over its thickness at
  0.15 of the mark's depth below the baseline, where it has left the head.
  A row's thickness is twice the largest inscribed radius whose centre lies
  on that row of a raster at 2 units per pixel (1000 upm), the distance
  being to the nearest uninked pixel -- the stroke's width square to its
  course, whatever its lean.
* ``comma_tail_end_square_over_root_width_ratio`` -- the end's width read
  square to the stroke: the ink chord at right angles to the end direction
  (the outer edge's tangent at the tip), 0.30 lowercase stems behind the tip,
  over the root thickness above (fourth amendment, METHOD).
* ``comma_tail_right_over_ink_width`` -- where the tail's right edge stands
  where it leaves the head: the right end of the ink on the root row, from
  the ink box's left over the ink width (fifth amendment, METHOD).

Pre-registration
----------------
``METHOD`` was written, and the control rule fixed, before the population
was read; its two amendments -- the cut plane's window, and the end
direction read on the centreline in place of the outer edge -- are stated
there, each with the reading that prompted it.
``EXPECTED`` holds the landed run's aggregates, the reproduction guard's
table.

    python tools/measure_comma_tail.py --controls  # the control rule
    python tools/measure_comma_tail.py --check     # reproduction guard
    python tools/measure_comma_tail.py             # -> comma_tail.json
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
import measure_wide as mw                             # noqa: E402
from measure_open_tail import _resample               # noqa: E402

ROOT, WIDE = probe.ROOT, probe.WIDE

HEAD_LINES = 60          # scanlines from the baseline to the ink top
STEP = 0.02              # lowercase stems, the outline's resampling step
RAIL = (0.10, 1.00)      # lowercase stems of outer edge behind the tip (the plane's direction)
RIDGE_WINDOW = (0.35, 1.20)   # lowercase stems from the tip, along the centreline
RIDGE_FLOOR = 0.25            # lowercase stems: least inscribed radius on the centreline
SENSE = 1.00             # lowercase stems: which way along the outline is out
PLATEAU = 0.005          # of the ink height: a flat bottom's run
FACE_RADIUS = 0.50       # lowercase stems around the tip
FACE_FACING = 0.866      # cos 30
PIXEL = 2.0              # font units per raster pixel at 1000 upm
END_ABOVE = 0.25         # lowercase stems above the ink bottom
ROOT_DEPTH = 0.15        # of the mark's depth below the baseline
#: the root row's control tolerance (ratio)
ROOT_TOL = 0.05
END_BEHIND = 0.30        # lowercase stems behind the tip, along the end direction
#: the square end row's control tolerance (ratio)
END_TOL = 0.05
#: the tail's right edge row's control tolerance (of the ink width)
RIGHT_TOL = 0.02
#: the control rule's tolerances (degrees)
DIRECTION_TOL = 5.0
PLANE_TOL = 2.5

OURS_BUILDS: Tuple[Tuple[str, str, str], ...] = (
    ("grotesque", "grotesque",
     os.path.join(ROOT, "genomes", "shipped", "neutral-grotesque.yaml")),
    ("humanist", "grotesque",
     os.path.join(ROOT, "genomes", "shipped", "humanist.yaml")),
)

METHOD: Dict[str, str] = {
    "conventions": (
        "measure_wide.WideProfile over the bound 72-face text population: "
        "the comma's flattened outline (64 steps per curve, overlaps removed "
        "where the profile removes them), its exact ink box, the face's "
        "x-height and lowercase stem (WideProfile.xh, WideProfile.lc_stem).  "
        "A face whose comma does not reach below its baseline reads nothing.  "
        "Readings are rounded to six decimals."),
    "the head": (
        "On 60 scanlines from the baseline to the ink top, the widest "
        "extent from the first ink to the last; its right and left ends "
        "from the ink box's left over the ink width."),
    "the end direction": (
        "Second amendment, 2026-12-07, fixed and committed before this "
        "reader read any face: the direction is read on the CENTRELINE.  "
        "The first reader fitted a quadratic to the tail's OUTER edge over "
        "0.10-1.00 stems behind the tip; it missed its control on the "
        "humanist (-127.09 read against -132.50 resolved; -141.24 against "
        "-139.48 on the neutral grotesque passed), and this reader "
        "replaces it.  The glyph is filled on the thinning's raster (2 "
        "font units per pixel at 1000 upm) and each inked pixel's distance "
        "to the nearest uninked pixel is taken.  The ridge is the inked "
        "pixels whose distance is no less than both neighbours' along at "
        "least one of the four axes (horizontal, vertical, the two "
        "diagonals), kept where that distance is at least 0.25 stems and "
        "the pixel lies below the baseline (the tail; the head is the "
        "mark above it).  The "
        "tip is the outline's lowest point, resampled every 0.02 stems "
        "(the rightmost point of a bottom run within 0.005 of the ink "
        "height of the lowest).  Over the ridge pixels between 0.35 and "
        "1.20 stems from the tip, a quadratic in their distance from the "
        "tip is fitted to x and to y; the direction is its tangent at "
        "distance 0, pointing toward the tip, in degrees counter-clockwise "
        "from rightward.  The control rule and its 5-degree tolerance are "
        "unchanged."),
    "the cut plane": (
        "Every outline segment whose midpoint lies within 0.5 stem of the "
        "tip is weighted by its length times the component of its OUTWARD "
        "normal along the outer edge's direction at the tip (the first "
        "reader's tangent, which the landed plane row was read with), if "
        "that exceeds cos 30.  The "
        "orientation tensor of what remains gives the face's direction, "
        "folded into 0..90 from the horizontal.  Amended 2026-12-06 after "
        "the first control run and before any row landed: within 1.0 stem "
        "and cos 60 the window took in the inner edge where a short tail "
        "turns, and read 64.6 degrees against a cut drawn at 49.5 on the "
        "neutral grotesque."),
    "the thinning": (
        "The glyph is filled on a raster of 2 font units per pixel (scaled "
        "to the face's em at 1000).  A row's thickness is twice the largest "
        "distance, over the row's inked pixels, to the nearest uninked "
        "pixel.  The ratio is the thickness on the row 0.25 stems above the "
        "ink bottom over the thickness on the row 0.15 of the depth below "
        "the baseline."),
    "the control rule": (
        "Fixed before the population was read.  The direction and plane "
        "rows LAND only if the probe recovers, on both control builds "
        "(neutral-grotesque and humanist, renderer grotesque, seed 7), what "
        "their resolved tip states: the direction within 5 degrees of the "
        "tip terminal's direction_deg, the plane within 2.5 degrees of its "
        "shear reference plus its shear angle, folded the same way.  A "
        "tail that arrives level has no lowest point of its own (the run "
        "rule takes the far end of its level bottom), so the control builds "
        "are ones whose comma states its tip's direction and cut, the "
        "construction these rows are read for (the tip at its class's mean "
        "direction, cut square to the stroke).  The head rows read the ink "
        "box and the thinning reads the ink, and need no control.  Result, "
        "2026-12-06: the plane passes (49.44 read against 49.48 resolved; "
        "28.71 against 28.50); the outer-edge direction passes on the "
        "neutral grotesque (-141.24 against -139.48) and misses on the "
        "humanist (-127.09 against -132.50, 5.4 degrees), so it was held "
        "back and replaced (second amendment).  The centreline direction "
        "lands only if it passes the same rule.  Result, 2026-12-07: it "
        "misses (-23.35 read against -130.87 resolved on the neutral "
        "grotesque, 0.27 against -128.49 on the humanist), so it stays "
        "held back; over the population it reads 52 of 72 faces, mean "
        "-121.0, the slab faces' four readings -133.7, -98.2, -37.9 and "
        "-0.5."),
    "the root": (
        "Third amendment, 2026-12-07, fixed and committed before this row "
        "read any face.  comma_tail_root_over_head_width_ratio is the tail's "
        "thickness where it leaves the head -- the thinning's root row, 0.15 "
        "of the mark's depth below the baseline, twice the largest inscribed "
        "radius on that raster row -- over the head's width, the widest "
        "extent the head rows read.  Control: on both control builds "
        "(neutral-grotesque and humanist, renderer grotesque, seed 7) the "
        "ratio read off the build lies within 0.05 of the drawn ratio, the "
        "tail stroke's own width at the point its centreline crosses that "
        "row (the grotesque renderer's two half-widths there) over the head "
        "width read off the same build.  It lands only if both pass.  "
        "Result, 2026-12-07: it passes (0.9895 read against 0.9804 drawn "
        "on the neutral grotesque, 0.9523 against 0.9707 on the humanist)."),
    "the end width": (
        "Fourth amendment, 2026-12-07, fixed and committed before this row "
        "read any face.  comma_tail_end_over_root_width_ratio reads the end "
        "on the raster row 0.25 stems above the ink bottom; on a tail that "
        "arrives slanted and is cut square, that row crosses the cut's "
        "outer corner and not the stroke, so it reads the cut's length "
        "there and not the end's width.  "
        "comma_tail_end_square_over_root_width_ratio reads the end square "
        "to the stroke.  The tip and the end direction are the cut plane's "
        "(the outline's lowest point; the outer edge's tangent there, from "
        "the quadratic fitted 0.10-1.00 stems behind it).  The line at "
        "right angles to that direction, 0.30 stems behind the tip "
        "measured along it, is crossed with the outline (nonzero winding); "
        "of the ink runs on it, the one nearest the point 0.30 stems "
        "behind the tip is the end's chord, and its length is the end's "
        "width.  The row is that width over the root thickness (the "
        "thinning's root row, 0.15 of the mark's depth below the "
        "baseline).  Control: on both control builds (neutral-grotesque "
        "and humanist, renderer grotesque, seed 7) the ratio read off the "
        "build lies within 0.05 of the drawn ratio -- the tail stroke's "
        "own width (the grotesque renderer's two half-widths) at the point "
        "of its centreline 0.30 stems behind its end's centre, measured "
        "along the end direction the resolver states, over its own width "
        "where its centreline crosses the root row.  It lands only if both "
        "pass.  Result, 2026-12-07: it passes (0.8464 read against 0.8306 "
        "drawn on the neutral grotesque, 0.8747 against 0.8438 on the "
        "humanist)."),
    "the tail's right edge": (
        "Fifth amendment, 2026-12-07, fixed and committed before this row "
        "read any face.  comma_tail_right_over_ink_width is where the tail's "
        "right edge stands where it leaves the head: on the root row (0.15 "
        "of the mark's depth below the baseline, the row the root thickness "
        "is read on), the right end of the last ink run, from the ink box's "
        "left over the ink width.  Beside comma_head_right_over_ink_width it "
        "says whether the tail leaves the head flush with the head's right "
        "side or inboard of it.  Control: on both control builds "
        "(neutral-grotesque and humanist, renderer grotesque, seed 7) the "
        "row read off the build lies within 0.02 of the drawn value -- the "
        "farther right of the tail stroke's two rails (the grotesque "
        "renderer's rail points) where it crosses the root row, from the "
        "ink box's left over the ink width, both read off the same build.  "
        "It lands only if both pass.  Result, 2026-12-07: it misses (0.9867 "
        "read against 0.6304 drawn on the neutral grotesque, 0.9823 against "
        "0.6339 on the humanist), so it stays held back.  The drawn side "
        "took the rails in the resolver's coordinates and the ink box in the "
        "font's, which stand the glyph's left side bearing apart (45 units "
        "on the neutral grotesque); the control as registered does not "
        "measure the reader, and the row is not landed on it."),
    "the rows": (
        "Landed: comma_head_right_over_ink_width, "
        "comma_head_left_over_ink_width, comma_tail_cut_plane_deg, "
        "comma_tail_end_over_root_width_ratio, "
        "comma_tail_root_over_head_width_ratio, "
        "comma_tail_end_square_over_root_width_ratio.  Measured and held back: "
        "comma_tail_end_direction_deg and comma_tail_right_over_ink_width, "
        "which miss their controls.  "
        "Verdicts are tools/analyze_wide.py::analyse run unmodified at "
        "grain='class'."),
}

EVERY_ROW: Tuple[str, ...] = (
    "comma_head_right_over_ink_width",
    "comma_head_left_over_ink_width",
    "comma_tail_end_direction_deg",
    "comma_tail_cut_plane_deg",
    "comma_tail_end_over_root_width_ratio",
    "comma_tail_root_over_head_width_ratio",
    "comma_tail_end_square_over_root_width_ratio",
    "comma_tail_right_over_ink_width",
)

#: measured and not landed: the centreline reader misses its control too
HELD_BACK = ("comma_tail_end_direction_deg",
             # its control as registered misses (the fifth amendment)
             "comma_tail_right_over_ink_width")

LANDED: Tuple[str, ...] = tuple(m for m in EVERY_ROW if m not in HELD_BACK)

_NOTES = {
    "comma_head_right_over_ink_width": (
        "h", "h-position", "own ink width",
        "the right end of the comma's widest ink extent at or above the "
        "baseline, from the ink box's left over its width"),
    "comma_head_left_over_ink_width": (
        "h", "h-position", "own ink width",
        "the left end of the comma's widest ink extent at or above the "
        "baseline, from the ink box's left over its width"),
    "comma_tail_end_direction_deg": (
        "none", "angle", "degrees (no denominator)",
        "the direction the comma's tail travels at its tip, counter-"
        "clockwise from rightward, from its outer edge's tangent there"),
    "comma_tail_cut_plane_deg": (
        "none", "angle", "degrees (no denominator)",
        "the face cutting the comma's tail, from the horizontal, folded "
        "into 0..90"),
    "comma_tail_end_over_root_width_ratio": (
        "none", "ratio", "the tail's own thickness where it leaves the head",
        "the tail's thickness 0.25 lowercase stems above the ink bottom over "
        "its thickness 0.15 of the depth below the baseline"),
    "comma_tail_root_over_head_width_ratio": (
        "none", "ratio", "the head's own width",
        "the tail's thickness 0.15 of the depth below the baseline, where it "
        "leaves the head, over the head's width"),
    "comma_tail_end_square_over_root_width_ratio": (
        "none", "ratio", "the tail's own thickness where it leaves the head",
        "the tail's width square to its course 0.30 lowercase stems behind "
        "its tip over its thickness 0.15 of the depth below the baseline"),
    "comma_tail_right_over_ink_width": (
        "h", "h-position", "own ink width",
        "the right end of the comma's ink 0.15 of its depth below the "
        "baseline, where the tail leaves the head, from the ink box's left "
        "over its width"),
}

DOMAINS: Dict[str, Dict[str, object]] = {
    m: {"axis": a, "cross_subject": False, "domain": d, "reference": r,
        "note": n, "space": "ink", "subject": "comma"}
    for m, (a, d, r, n) in _NOTES.items() if m in LANDED}

#: AGGREGATES -- population mean, then the four class means, to six decimals,
#: from the first run.  No face is named and no per-face reading appears in
#: this file.
EXPECTED: Dict[str, Dict[str, float]] = {
    "comma_head_right_over_ink_width": {"mean": 0.991768, "sans/grotesque": 0.998474, "sans/humanist": 0.988751, "sans/geometric": 0.995753, "serif": 0.988791},
    "comma_head_left_over_ink_width": {"mean": 0.154525, "sans/grotesque": 0.147837, "sans/humanist": 0.12475, "sans/geometric": 0.214389, "serif": 0.151254},
    "comma_tail_end_direction_deg": {"mean": -121.003717, "sans/grotesque": -130.87458, "sans/humanist": -128.49166, "sans/geometric": -105.698183, "serif": -116.167782},
    "comma_tail_cut_plane_deg": {"mean": 40.660029, "sans/grotesque": 44.664199, "sans/humanist": 28.424272, "sans/geometric": 13.599419, "serif": 52.328444},
    "comma_tail_end_over_root_width_ratio": {"mean": 0.612697, "sans/grotesque": 0.690892, "sans/humanist": 0.60052, "sans/geometric": 0.626209, "serif": 0.57888},
    "comma_tail_root_over_head_width_ratio": {"mean": 0.554001, "sans/grotesque": 0.583945, "sans/humanist": 0.583922, "sans/geometric": 0.654168, "serif": 0.49989},
    "comma_tail_end_square_over_root_width_ratio": {"mean": 0.796885, "sans/grotesque": 0.901527, "sans/humanist": 0.871566, "sans/geometric": 0.898855, "serif": 0.692173},
    "comma_tail_right_over_ink_width": {"mean": 0.886677, "sans/grotesque": 0.897827, "sans/humanist": 0.875312, "sans/geometric": 0.787149, "serif": 0.915376},
}


# --------------------------------------------------------------------------
# geometry
# --------------------------------------------------------------------------

def _field(gg, unit: float):
    """``(xs, ys, D)``: the glyph on a raster of ``unit`` font units per
    pixel, and each inked pixel's distance (font units) to the nearest
    uninked pixel."""
    x0, y0, x1, y1 = gg.bounds
    xs = np.arange(x0 - 2 * unit, x1 + 2 * unit, unit)
    ys = np.arange(y0 - 2 * unit, y1 + 2 * unit, unit)
    img = np.zeros((len(ys), len(xs)), bool)
    for i, y in enumerate(ys):
        for a, b in gg.h_runs(float(y)):
            img[i, (xs >= a) & (xs <= b)] = True
    pad = np.pad(img, 1)
    edge = np.argwhere(~img & (pad[:-2, 1:-1] | pad[2:, 1:-1]
                               | pad[1:-1, :-2] | pad[1:-1, 2:]))
    D = np.zeros(img.shape)
    ink = np.argwhere(img)
    if not len(ink) or not len(edge):
        return xs, ys, D
    for k in range(0, len(ink), 4000):
        p = ink[k:k + 4000]
        d = np.sqrt(((p[:, None, :] - edge[None, :, :]) ** 2).sum(-1)).min(1)
        D[p[:, 0], p[:, 1]] = d
    return xs, ys, D * unit


def _ridge(D) -> np.ndarray:
    """Inked pixels whose distance is no less than both neighbours along at
    least one of the four axes (horizontal, vertical, the two diagonals)."""
    pad = np.pad(D, 1)
    core = pad[1:-1, 1:-1]
    h, w = D.shape

    def at(dy, dx):
        return pad[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]

    ridge = np.zeros(D.shape, bool)
    for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
        ridge |= (core >= at(dy, dx)) & (core >= at(-dy, -dx))
    return ridge & (core > 0)


def centreline_direction(xs, ys, D, tip, stem) -> Optional[float]:
    """The direction the ridge runs out through ``tip``, in degrees
    counter-clockwise from rightward: ridge pixels below the baseline (the
    tail, not the head) with an inscribed radius of at least RIDGE_FLOOR
    stems whose distance from the tip lies in RIDGE_WINDOW stems, a quadratic in that distance fitted to their x and
    to their y, its tangent at distance 0 pointing toward the tip."""
    iy, ix = np.nonzero(_ridge(D) & (D >= RIDGE_FLOOR * stem))
    px, py = xs[ix], ys[iy]
    s = np.hypot(px - tip[0], py - tip[1])
    keep = ((s >= RIDGE_WINDOW[0] * stem) & (s <= RIDGE_WINDOW[1] * stem)
            & (py < 0.0))
    if keep.sum() < 6:
        return None
    s, px, py = s[keep], px[keep], py[keep]
    qx = np.polyfit(s, px, 2)
    qy = np.polyfit(s, py, 2)
    return math.degrees(math.atan2(-qy[1], -qx[1]))


def read_comma(gg, xh: float, stem: float, upem: float) -> Dict[str, float]:
    """The five readings of one comma (METHOD)."""
    if gg is None or gg.bounds is None or not stem or not xh:
        return {}
    x0, y0, x1, y1 = gg.bounds
    w = x1 - x0
    if w <= 0 or not (y0 < 0.0 < y1):
        return {}
    out: Dict[str, float] = {}
    square_end = None
    head = None
    for k in range(HEAD_LINES):
        y = y1 * (k + 0.5) / HEAD_LINES
        runs = gg.h_runs(y)
        if runs and (head is None or runs[-1][1] - runs[0][0] > head[1] - head[0]):
            head = (runs[0][0], runs[-1][1], y)
    if head is not None:
        out["comma_head_right_over_ink_width"] = (head[1] - x0) / w
        out["comma_head_left_over_ink_width"] = (head[0] - x0) / w
    # the tip and its outer edge
    step = STEP * stem
    near = None
    for contour in gg.contours:
        R = _resample(contour, step)
        if len(R) < 8:
            continue
        i = int(np.argmin(R[:, 1]))
        if near is None or R[i, 1] < near[1][near[2], 1]:
            near = (None, R, i)
    if near is not None:
        _n, R, i = near
        n = len(R)
        low = R[i, 1]
        flat = [j for j in range(n) if R[j, 1] <= low + PLATEAU * (y1 - y0)]
        i = max(flat, key=lambda j: R[j, 0])
        tx, ty = float(R[i, 0]), float(R[i, 1])
        k = int(round(SENSE * stem / step))
        sense = 1 if R[(i + k) % n][0] > R[(i - k) % n][0] else -1
        js = range(int(round(RAIL[0] * stem / step)),
                   int(round(RAIL[1] * stem / step)) + 1)
        arc = np.array([j * step for j in js])
        def edge(start: int, way: int) -> Optional[Tuple[float, float]]:
            pts = np.array([R[(start + way * j) % n] for j in js])
            if len(pts) < 6:
                return None
            qx = np.polyfit(arc, pts[:, 0], 2)
            qy = np.polyfit(arc, pts[:, 1], 2)
            norm = math.hypot(qx[1], qy[1]) or 1.0
            return (-qx[1] / norm, -qy[1] / norm)

        outer = edge(i, sense)
        if outer is not None:
            direction = math.degrees(math.atan2(outer[1], outer[0]))
            square_end = end_chord(gg, (tx, ty), outer, END_BEHIND * stem)
            xs, ys, D = _field(gg, PIXEL * upem / 1000.0)
            along = centreline_direction(xs, ys, D, (tx, ty), stem)
            if along is not None:
                out["comma_tail_end_direction_deg"] = along
            ux, uy = math.cos(math.radians(direction)), math.sin(math.radians(direction))
            txx = txy = tyy = total = 0.0
            for contour in gg.contours:
                m = len(contour)
                for a in range(m):
                    (ax, ay), (bx, by) = contour[a], contour[(a + 1) % m]
                    xm, ym = 0.5 * (ax + bx), 0.5 * (ay + by)
                    if math.hypot(xm - tx, ym - ty) > FACE_RADIUS * stem:
                        continue
                    dx, dy = bx - ax, by - ay
                    length = math.hypot(dx, dy)
                    if length <= 1e-9:
                        continue
                    dx, dy = dx / length, dy / length
                    nx, ny = -dy, dx
                    if gg.contains((xm + 0.5 * nx, ym + 0.5 * ny)):
                        nx, ny = -nx, -ny
                    facing = nx * ux + ny * uy
                    if facing <= FACE_FACING:
                        continue
                    weight = length * facing
                    txx += weight * dx * dx
                    txy += weight * dx * dy
                    tyy += weight * dy * dy
                    total += weight
            if total > 0:
                out["comma_tail_cut_plane_deg"] = abs(
                    0.5 * math.degrees(math.atan2(2 * txy, txx - tyy)))
    # the thinning
    xs, ys, D = _field(gg, PIXEL * upem / 1000.0)
    thick = 2.0 * D.max(axis=1)
    at = lambda yv: float(thick[int(np.argmin(np.abs(ys - yv)))])
    root = at(ROOT_DEPTH * y0)
    end = at(y0 + END_ABOVE * stem)
    if root > 0:
        out["comma_tail_end_over_root_width_ratio"] = end / root
        if head is not None and head[1] > head[0]:
            out["comma_tail_root_over_head_width_ratio"] = root / (head[1] - head[0])
        if square_end:
            out["comma_tail_end_square_over_root_width_ratio"] = square_end / root
    runs = gg.h_runs(ROOT_DEPTH * y0)
    if runs:
        out["comma_tail_right_over_ink_width"] = (runs[-1][1] - x0) / w
    return out


def end_chord(gg, tip, way, behind: float) -> Optional[float]:
    """The end's width square to the stroke (the fourth amendment): the
    outline crossed by the line at right angles to the unit direction
    ``way`` (pointing toward the tip), ``behind`` font units behind ``tip``
    along it; the length of the ink run on that line nearest the point
    ``behind`` behind the tip."""
    ux, uy = way
    nx, ny = -uy, ux
    # coordinates (across, along): the line is a level scanline there
    turned = [[(px * nx + py * ny, px * ux + py * uy) for px, py in c]
              for c in gg.contours]
    level = tip[0] * ux + tip[1] * uy - behind
    runs = gg._runs(turned, level, axis=0)
    if not runs:
        return None
    at = tip[0] * nx + tip[1] * ny
    near = min(runs, key=lambda r: 0.0 if r[0] <= at <= r[1]
               else min(abs(r[0] - at), abs(r[1] - at)))
    return float(near[1] - near[0])


def measure_face(profile: "mw.WideProfile") -> Dict[str, float]:
    """``{measure: value}`` for the comma."""
    got = read_comma(profile.g(","), profile.xh, profile.lc_stem, profile.upem)
    return {k: round(float(v), 6) for k, v in got.items()}


# --------------------------------------------------------------------------
# the control rule
# --------------------------------------------------------------------------

def _fold(angle: float) -> float:
    return abs(((angle + 90.0) % 180.0) - 90.0)


def resolved_tip(result) -> Dict[str, float]:
    """What a control build's resolver states at the comma's tip."""
    glyph = result.resolved["comma"]
    term = [t for t in glyph.terminals if t.id == "tip"][0]
    ref = {"horizontal": 0.0, "vertical": 90.0,
           "perpendicular": term.direction_deg + 90.0}[term.shear_reference]
    return {"comma_tail_end_direction_deg": term.direction_deg,
            "comma_tail_cut_plane_deg": _fold(ref + term.shear_angle_deg)}


def controls(builds=OURS_BUILDS) -> Dict[str, Dict[str, Tuple]]:
    """``{build: {measure: (read, resolved)}}``."""
    from pathlib import Path

    from phene_type import api
    from phene_type.schema.loader import load_corpus, load_genome

    corpus = load_corpus(Path(ROOT) / "corpus")
    table: Dict[str, Dict[str, Tuple]] = {}
    for name, renderer, genome in builds:
        result = api.build(corpus, load_genome(Path(genome)),
                           renderer=renderer, seed=7, epoch=0)
        want = resolved_tip(result)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, f"{name}.otf")
            api.save_font(result.font, path)
            got = measure_face(mw.WideProfile(path, name, "control"))
        table[name] = {q: (got.get(q), want[q]) for q in want}
    return table


def drawn_root(result, otf_path: str) -> Optional[float]:
    """The control's drawn ratio: the tail stroke's width where its
    centreline crosses the root row, over the head width read off the
    build (the third amendment)."""
    from phene_type.render import grotesque

    glyph = result.resolved["comma"]
    strokes = grotesque._build_strokes(glyph)
    tail = [st for sid, st in strokes.items() if st.segment.role == "tail"]
    if not tail:
        return None
    tail = tail[0]
    pts = [p for c in result.outlines["comma"] for seg in c for p in seg]
    y_row = ROOT_DEPTH * min(p[1] for p in pts)
    best = None
    for k in range(401):
        u = k / 400
        y = tail.centre(u)[1]
        if best is None or abs(y - y_row) < best[0]:
            best = (abs(y - y_row), u)
    u = best[1]
    width = tail.half(u, "left") + tail.half(u, "right")
    wp = mw.WideProfile(otf_path, "control", "control")
    gg = wp.g(",")
    x0, y0, x1, y1 = gg.bounds
    head = 0.0
    for k in range(HEAD_LINES):
        runs = gg.h_runs(y1 * (k + 0.5) / HEAD_LINES)
        if runs:
            head = max(head, runs[-1][1] - runs[0][0])
    scale = wp.upem / float(glyph.frame.upm)
    return width * scale / head if head else None


def root_controls(builds=OURS_BUILDS) -> Dict[str, Tuple]:
    """``{build: (read, drawn)}`` for the root row."""
    from pathlib import Path

    from phene_type import api
    from phene_type.schema.loader import load_corpus, load_genome

    corpus = load_corpus(Path(ROOT) / "corpus")
    out: Dict[str, Tuple] = {}
    for name, renderer, genome in builds:
        result = api.build(corpus, load_genome(Path(genome)),
                           renderer=renderer, seed=7, epoch=0)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, f"{name}.otf")
            api.save_font(result.font, path)
            got = measure_face(mw.WideProfile(path, name, "control"))
            out[name] = (got.get("comma_tail_root_over_head_width_ratio"),
                         drawn_root(result, path))
    return out


def drawn_end(result, otf_path: str) -> Optional[float]:
    """The control's drawn ratio for the square end row: the tail stroke's
    width at the point of its centreline END_BEHIND stems behind its end's
    centre, measured along the resolved end direction, over its width where
    its centreline crosses the root row (the fourth amendment)."""
    from phene_type.render import grotesque

    glyph = result.resolved["comma"]
    strokes = grotesque._build_strokes(glyph)
    term = [t for t in glyph.terminals if t.id == "tip"]
    if not term or term[0].segment not in strokes:
        return None
    tail = strokes[term[0].segment]
    wp = mw.WideProfile(otf_path, "control", "control")
    scale = wp.upem / float(glyph.frame.upm)
    behind = END_BEHIND * wp.lc_stem / scale
    a = math.radians(term[0].direction_deg)
    ux, uy = math.cos(a), math.sin(a)
    ex, ey = tail.centre(1.0 if term[0].which_end == "end" else 0.0)
    pts = [p for c in result.outlines["comma"] for seg in c for p in seg]
    y_row = ROOT_DEPTH * min(p[1] for p in pts)
    best_end = best_root = None
    for k in range(2001):
        u = k / 2000
        cx, cy = tail.centre(u)
        gap = abs((cx - ex) * ux + (cy - ey) * uy + behind)
        if best_end is None or gap < best_end[0]:
            best_end = (gap, u)
        if best_root is None or abs(cy - y_row) < best_root[0]:
            best_root = (abs(cy - y_row), u)
    width = lambda u: tail.half(u, "left") + tail.half(u, "right")
    root = width(best_root[1])
    return width(best_end[1]) / root if root else None


def end_controls(builds=OURS_BUILDS) -> Dict[str, Tuple]:
    """``{build: (read, drawn)}`` for the square end row."""
    from pathlib import Path

    from phene_type import api
    from phene_type.schema.loader import load_corpus, load_genome

    corpus = load_corpus(Path(ROOT) / "corpus")
    out: Dict[str, Tuple] = {}
    for name, renderer, genome in builds:
        result = api.build(corpus, load_genome(Path(genome)),
                           renderer=renderer, seed=7, epoch=0)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, f"{name}.otf")
            api.save_font(result.font, path)
            got = measure_face(mw.WideProfile(path, name, "control"))
            out[name] = (got.get("comma_tail_end_square_over_root_width_ratio"),
                         drawn_end(result, path))
    return out


def drawn_right(result, otf_path: str) -> Optional[float]:
    """The control's drawn value for the tail's right edge row: the
    farther right of the tail stroke's two rails where each crosses the
    root row, from the ink box's left over the ink width, both read off the
    build (the fifth amendment)."""
    from phene_type.render import grotesque

    glyph = result.resolved["comma"]
    strokes = grotesque._build_strokes(glyph)
    tail = [st for sid, st in strokes.items() if st.segment.role == "tail"]
    if not tail:
        return None
    tail = tail[0]
    wp = mw.WideProfile(otf_path, "control", "control")
    gg = wp.g(",")
    x0, y0, x1, y1 = gg.bounds
    scale = wp.upem / float(glyph.frame.upm)
    y_row = ROOT_DEPTH * y0 / scale
    right = None
    for side in ("left", "right"):
        pts = [tail.rail_point(k / 2000, side) for k in range(2001)]
        for a, b in zip(pts, pts[1:]):
            if (a[1] - y_row) * (b[1] - y_row) <= 0.0 and a[1] != b[1]:
                t = (y_row - a[1]) / (b[1] - a[1])
                x = a[0] + t * (b[0] - a[0])
                right = x if right is None else max(right, x)
    if right is None:
        return None
    return (right * scale - x0) / (x1 - x0)


def right_controls(builds=OURS_BUILDS) -> Dict[str, Tuple]:
    """``{build: (read, drawn)}`` for the tail's right edge row."""
    from pathlib import Path

    from phene_type import api
    from phene_type.schema.loader import load_corpus, load_genome

    corpus = load_corpus(Path(ROOT) / "corpus")
    out: Dict[str, Tuple] = {}
    for name, renderer, genome in builds:
        result = api.build(corpus, load_genome(Path(genome)),
                           renderer=renderer, seed=7, epoch=0)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, f"{name}.otf")
            api.save_font(result.font, path)
            got = measure_face(mw.WideProfile(path, name, "control"))
            out[name] = (got.get("comma_tail_right_over_ink_width"),
                         drawn_right(result, path))
    return out


def _print_controls() -> int:
    rights = right_controls()
    ok_right = all(r is not None and d is not None and abs(r - d) <= RIGHT_TOL
                   for r, d in rights.values())
    print("  comma_tail_right_over_ink_width  " + "  ".join(
        f"{n}: read {r!s:>8.6} drawn {d!s:>8.6}" for n, (r, d) in rights.items())
          + f"  {'passes' if ok_right else 'FAILS'}")
    ends = end_controls()
    ok_end = all(r is not None and d is not None and abs(r - d) <= END_TOL
                 for r, d in ends.values())
    print("  comma_tail_end_square_over_root_width_ratio  " + "  ".join(
        f"{n}: read {r!s:>8.6} drawn {d!s:>8.6}" for n, (r, d) in ends.items())
          + f"  {'passes' if ok_end else 'FAILS'}")
    roots = root_controls()
    ok_root = all(r is not None and d is not None and abs(r - d) <= ROOT_TOL
                  for r, d in roots.values())
    print("  comma_tail_root_over_head_width_ratio  " + "  ".join(
        f"{n}: read {r!s:>8.6} drawn {d!s:>8.6}" for n, (r, d) in roots.items())
          + f"  {'passes' if ok_root else 'FAILS'}")
    table = controls()
    ok_all = True
    for q, tol in (("comma_tail_end_direction_deg", DIRECTION_TOL),
                   ("comma_tail_cut_plane_deg", PLANE_TOL)):
        ok = all(table[n][q][0] is not None
                 and abs(table[n][q][0] - table[n][q][1]) <= tol
                 for n, *_ in OURS_BUILDS)
        ok_all &= ok
        cells = "  ".join(f"{n}: read {table[n][q][0]!s:>9.9} resolved "
                          f"{table[n][q][1]:8.2f}" for n, *_ in OURS_BUILDS)
        print(f"  {q:30s} {cells}  {'passes' if ok else 'FAILS'}")
    return 0 if ok_all else 1


# --------------------------------------------------------------------------
# the run
# --------------------------------------------------------------------------

def analyse(measures: Dict[str, Dict[str, float]]) -> List[Dict]:
    rows, _pop = PROBE.analyse(measures, keep=EVERY_ROW, mode="finite")
    rank = {m: i for i, m in enumerate(EVERY_ROW)}
    rows = [r for r in rows if r["measure"] in rank]
    rows.sort(key=lambda r: rank[r["measure"]])
    return rows


def _aggregates(rows: Sequence[Dict]) -> Dict[str, Dict[str, float]]:
    out: Dict[str, Dict[str, float]] = {}
    for r in rows:
        cell = {"mean": round(float(r["mean"]), 6)}
        for klass in analyze_wide.CLASSES:
            entry = r["classes"].get(klass)
            if entry and entry.get("n"):
                cell[klass] = round(float(entry["mean"]), 6)
        out[r["measure"]] = cell
    return out


def _check() -> int:
    sweep = PROBE.sweep()
    got = _aggregates(analyse(sweep.measures))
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
    sweep = PROBE.sweep()
    print("EXPECTED: Dict[str, Dict[str, float]] = {")
    for measure, cell in _aggregates(analyse(sweep.measures)).items():
        body = ", ".join(f'"{k}": {v!r}' for k, v in cell.items())
        print(f'    "{measure}": {{{body}}},')
    print("}")
    return 0


def _print_subclass() -> int:
    """The median of each row over the slab faces, the faces' serif subclass
    (``refdata/wide/faces.json``'s ``style``)."""
    import json

    faces = json.loads(open(os.path.join(WIDE, "faces.json")).read())
    sweep = PROBE.sweep()
    groups: Dict[str, List[Dict[str, float]]] = {}
    for label, row in sweep.measures.items():
        entry = faces.get(label, {})
        if entry.get("serif"):
            groups.setdefault(str(entry.get("style")), []).append(row)
    for measure in EVERY_ROW:
        cells = []
        for style, rows in sorted(groups.items()):
            vals = sorted(r[measure] for r in rows if measure in r)
            if vals:
                cells.append(f"{style} {statistics.median(vals):.4f} "
                             f"(n {len(vals)}: "
                             + ", ".join(f"{v:.3f}" for v in vals) + ")")
        print(f"  {measure}\n    " + "\n    ".join(cells))
    return 0


class CommaTail(probe.Probe):
    """Where the comma's head stands, and how its tail ends."""

    module = "measure_comma_tail"
    batch = "comma-tail"
    out = "comma_tail.json"
    landed = LANDED
    keep = "finite"
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("the comma: where its head stands across the mark, and "
                  "the direction, cut and thinning of its tail's end")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        """The plainer wide profile: the ink box and the outline."""
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {klass:15s} {len(row):2d} readings", flush=True)

    def official_run(self, **kw):
        sweep = self.sweep()
        rows = analyse(sweep.measures)
        landed = self.stamp([dict(r) for r in rows])
        dropped = self.dropped(landed)
        self.report(landed, dropped)
        for r in rows:
            if r["measure"] in HELD_BACK:
                print(f"  held back: {r['measure']} (misses its control)  "
                      f"mean {r['mean']:.4f}")
        return self.header(fonts=sweep.measures, classes=sweep.classes,
                           rows=landed, dropped_rows=dropped,
                           domains=self.domains_for(landed))

    check = staticmethod(_check)

    def arguments(self, ap):
        ap.add_argument("--print-expected", action="store_true",
                        help="print the aggregate table this code measures")
        ap.add_argument("--controls", action="store_true",
                        help="run the control rule on our two builds")
        ap.add_argument("--subclass", action="store_true",
                        help="print each row's median by serif subclass")

    def dispatch(self, args):
        if args.print_expected:
            return _print_expected()
        if args.controls:
            return _print_controls()
        if args.subclass:
            return _print_subclass()
        return None


PROBE = CommaTail()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
