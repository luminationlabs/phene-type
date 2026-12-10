#!/usr/bin/env python3
"""Official probe: the cut plane at the free end of a CURVE.

Why this probe exists
---------------------
The ``humanist`` genome scopes its terminal dial by stroke role
(``terminal_roles:``).  Seven roles are on ``auto`` / 0 because the population
measures them square; six -- ``bowl``, ``spine``, ``tail``, ``ear``, ``link``,
``loop`` -- carry the face-level ``perpendicular`` / 14.  In this build that is
**43 terminals**, every one of them the free end of a curve.

Neither of the two older probes can read them.  The corner-orientation probe
(``tools/measure_corner_orientation.py``) reads a terminal by fitting the stroke's two rails to STRAIGHT lines over a band and
watching for the height at which each rail departs from its fit; that is what a
diagonal on a frame corner gives it.  The terminal-cut probe
(``tools/measure_terminal_cut.py``) carried the same departure test to the
cardinal terminals and, at c's aperture, **failed its own control**: our
grotesque build resolves c's terminal horizontal by construction and the probe
read its face at 37.46 degrees, because on a curve the rails leave their fitted
lines long before the cut begins and the region takes in the bowl as well as
the cut.  A departure test assumes the stroke's edges are straight up to the
cut, and at the end of a curve they are not.

What this probe does differently
--------------------------------
**It has no departure test.**  It never fits a rail, so it never assumes one is
straight.  The measured fact about this family, and why the older method
could not work, is that **there is almost no straight rail to fit**: over the replication set
the free stretch of an aperture terminal -- the run of the frame over which the
terminal is a separate ink run at all -- is **0.34 to 1.9 stroke widths**, and
under 0.75 widths on the humanist representative.  Half a stroke width of rail
is not a stroke; it is the face's own neighbourhood.

Instead the cap is read **as the outline arc it is**.  The resolver's own words
for the quantity are *"the cap is the chord where the plane crosses the two
rails"* (``resolver/resolve.py:_ink_extent``, quoted by the corner probe).  On
the ink those two crossings are the only two high-curvature points anywhere
near a cut terminal: between them the face is straight, beyond them the rails
run away down the stroke.  So the probe finds **the corner pair** by turning
angle and fits the arc between them.  A terminal whose corners are not corners
-- a tail curled into a ball, a teardrop, a terminal rounded off -- has no
corner pair, and that is a READING (``round``), not a skip.

The control rule
----------------
A row LANDS only if the probe recovers, at that terminal, **the plane both
control builds' own genomes resolve there**, to within 1 degree.  The
expectation is not a number typed here: it is read off ``api.resolve`` per
terminal --
``shear_reference`` gives the reference plane (``horizontal`` 0, ``vertical``
90, ``perpendicular`` the terminal's own ``direction_deg`` turned 90) and
``shear_angle_deg`` is added to it.  The two controls disagree by design at
every one of these terminals: ``neutral-grotesque`` resolves ``auto`` / 0 and
``humanist`` resolves ``perpendicular`` / 14, so a probe that reproduces both
is reading the plane and not the letter.

    python tools/measure_aperture_terminal.py --check    # reproduction guard
    python tools/measure_aperture_terminal.py --controls # the control table
    python tools/measure_aperture_terminal.py            # -> aperture-terminal.json

The rows this probe produces reach ``verdicts.json`` through
``tools/regenerate_evidence.py``.
"""
from __future__ import annotations

import math
import os
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

import probe                                                   # noqa: E402
from measure_settling import SettlingProfile                   # noqa: E402
from measure_shape_quality import OURS_CORPUS, OURS_SEED, _flatten  # noqa: E402
from measure_terminal_cut import _Polys, transpose             # noqa: E402

ROOT, WIDE = probe.ROOT, probe.WIDE
BATCH = "aperture-terminal"

Run = Tuple[float, float]

#: the two control builds.  They resolve these terminals DIFFERENTLY by design
#: -- the grotesque `auto` / 0, the humanist `perpendicular` / 14 -- so a probe
#: that recovers both is reading the cut plane and not the letter.
OURS_BUILDS: Tuple[Tuple[str, str, str], ...] = (
    ("grotesque", "grotesque",
     os.path.join(ROOT, "genomes", "shipped", "neutral-grotesque.yaml")),
    ("humanist", "grotesque",
     os.path.join(ROOT, "genomes", "shipped", "humanist.yaml")),
)

#: (key, character, glyph name, frame, scan, end, pick, min_runs, window,
#:  role, node).
#:
#: ``character`` is what a reference face is asked for; ``glyph name`` is the
#: corpus glyph and, with ``node``, ties the row to the resolved terminal whose
#: plane the control rule reads off ``api.resolve``.  ``window`` is the stretch
#: of the frame the locator hunts the terminal's separate-run stretch in, which
#: is how two terminals of one letter are told apart.
TERMINALS: Tuple[Tuple[str, str, str, str, str, str, str, int,
                       Tuple[float, float], str, str], ...] = (
    # -- bowl: an aperture stroke's free end -------------------------------
    ("c_upper", "c", "c", "xh", "upright", "bottom", "right", 2,
     (0.02, 0.98), "bowl", "start"),
    ("c_lower", "c", "c", "xh", "upright", "top", "right", 2,
     (0.02, 0.98), "bowl", "end"),
    ("C_upper", "C", "C", "cap", "upright", "bottom", "right", 2,
     (0.02, 0.98), "bowl", "start"),
    ("C_lower", "C", "C", "cap", "upright", "top", "right", 2,
     (0.02, 0.98), "bowl", "end"),
    ("six_upper", "6", "six", "cap", "upright", "bottom", "right", 2,
     (0.55, 0.98), "bowl", "start"),
    ("question_hook", "?", "question", "cap", "upright", "bottom", "left", 2,
     (0.55, 0.98), "bowl", "hook.end"),
    ("parenleft_top", "(", "parenleft", "cap", "upright", "top", "left", 1,
     (0.55, 1.30), "bowl", "top"),
    ("parenleft_foot", "(", "parenleft", "cap", "upright", "bottom", "left",
     1, (-0.40, 0.45), "bowl", "foot"),
    ("parenright_top", ")", "parenright", "cap", "upright", "top", "right", 1,
     (0.55, 1.30), "bowl", "top"),
    ("parenright_foot", ")", "parenright", "cap", "upright", "bottom",
     "right", 1, (-0.40, 0.45), "bowl", "foot"),
    # -- spine: S's two ends ----------------------------------------------
    ("S_upper", "S", "S", "cap", "upright", "bottom", "right", 2,
     (0.45, 0.98), "spine", "start"),
    ("S_lower", "S", "S", "cap", "upright", "top", "left", 2,
     (0.02, 0.55), "spine", "end"),
    # -- tail: a tail's free end -------------------------------------------
    ("J_tail", "J", "J", "cap", "upright", "top", "left", 2,
     (-0.25, 0.35), "tail", "tail.end"),
    ("question_tail", "?", "question", "cap", "upright", "bottom", "left", 1,
     (0.02, 0.45), "tail", "tail.foot"),
    ("quoteleft_tip", "\u2018", "quoteleft", "cap", "upright", "top", "left",
     1, (0.55, 1.10), "tail", "mark.tip"),
    ("quoteright_tip", "\u2019", "quoteright", "cap", "upright", "bottom",
     "left", 1, (0.55, 1.10), "tail", "mark.tip"),
)

#: The other 27 of the 43, NOT READ, and why.  Each was locator-tuned against
#: the two control builds and failed the control rule there; the reason is the
#: ink's and not the table's, and it is kept because a family this probe cannot
#: reach is a finding about the family.
NOT_READ: Dict[str, str] = {
    "e/end (bowl)": (
        "the two rails of the cut are on DIFFERENT contours -- e's counter "
        "reaches the terminal -- so the cap has no single contour arc.  The "
        "locator is structural and no window moves it."),
    "three/start, three/end, two/start, five/end, nine/end, six/end, "
    "G/start (bowl)": (
        "`round` on BOTH control builds: these terminals meet their frame "
        "limit on a curve that keeps turning through the cut, so the weaker "
        "corner turns under 30 degrees and there is no corner pair to chord.  "
        "Measured and censused, never landed."),
    "s/start, s/end (spine)": (
        "`pointed` / `round` on both controls: the lowercase s of this corpus "
        "tapers into its terminals and the face is under a quarter of the "
        "stroke's width.  S's two ends carry the same role and DO read, which "
        "is why `spine` is decided at all."),
    "j/tail.end, l/tail.end, t/tail.end, y/tail.end, Q/tail.end, comma/tip, "
    "semicolon/lower.tip (tail)": (
        "`round` on at least one control: these tails curl, and a curl has no "
        "corner pair -- the outline turns continuously from rail to face to "
        "rail.  That is the census reading `round` doing its job.  J's tail, "
        "the question mark's tail foot and the two single quotes' tips do "
        "read, which is why `tail` is decided at all."),
    "quotedblleft/*, quotedblright/* (tail)": (
        "the doubled marks are the single marks drawn twice; a frame window "
        "cannot tell their two contours apart, and the single marks measure "
        "the same terminal."),
    "g/ear.end (ear)": (
        "the control rule cannot be two-sided here: `neutral-grotesque` draws "
        "no ear at all (its g is single-storey), so only one of the two "
        "control builds has the terminal.  `ear` is one terminal on one "
        "letter and stays authored."),
    "link, loop": (
        "no free end in this corpus -- 0 terminals."),
}

# -- the locator ------------------------------------------------------------
STRETCH_STEP = 0.004     # of the frame, the separate-run hunt
MIN_SPAN = 0.02          # of the frame
DENSE = 0.003            # of the frame, the contour's resampling step
MIN_SEED_WIDTH = 0.55    # of the stretch's median run width
REACH = 2.20             # run widths of arc taken each side of the cap anchor
RESAMPLE = 0.05          # of the run width, the arc's own step
SMOOTH = 0.30            # of the run width, the turning window
GUARD = 0.35             # run widths: a corner this close to the arc's end is out
#: a corner turns at least this much across the smoothing window.  Below it the
#: terminal has no corner pair and states no plane: the census kind is `round`.
CORNER_MIN = 30.0
#: a face shorter than this many run widths is a point, not a face: `pointed`.
MIN_FACE = 0.25
#: the fitted face's own max residual, over the run width.  Above it the arc
#: between the two corners is not straight and is not a plane: `round`.
MAX_FACE_RESIDUAL = 0.08
#: the control rule's tolerance, in degrees.
CONTROL_TOL = 1.0

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry comes from SettlingProfile.cg() (always "
        "overlap-simplified, measure_settling.py's module docstring explains "
        "why); our own geometry is the built font's outlines flattened at 64 "
        "steps per cubic.  The FRAME LENGTH every fraction is stated against "
        "is the cap height for an uppercase or digit terminal and the "
        "x-height for a lowercase one, each read from the face's own H and x "
        "as measure_wide reads them.  Font units otherwise."),
    "why not a departure test": (
        "The corner-orientation and terminal-cut probes locate a cut face by "
        "fitting each rail of the stroke to a STRAIGHT line over a band and "
        "finding the height at which the rail departs from its fit.  At the "
        "free end of a curve there is no such band.  Measured over the "
        "replication set before this method was chosen: the free stretch of "
        "an aperture terminal -- the run of the frame over which the terminal "
        "is a separate ink run at all -- is 0.34 to 1.9 stroke widths, and "
        "under 0.75 widths on the humanist representative.  That is why "
        "terminal-cut's c_upper/c_lower rows failed their own control (37.46 "
        "and -31.67 degrees against a plane the resolver puts at horizontal) "
        "and why this probe fits no rail at all."),
    "the locator": (
        "Per terminal the table fixes a WINDOW of the frame and a scan.  "
        "Inside the window the scan walks in steps of 0.004 of the frame to "
        "the contiguous STRETCH over which the terminal is a separate ink run "
        "(at least `min_runs` runs, the leftmost or rightmost taken).  The "
        "stretch's median run width is the terminal's own width `w`, the "
        "length every tolerance below is stated in.  A scan may be "
        "`transposed` -- the glyph turned a quarter turn counter-clockwise and "
        "translated to ink-left, (x, y) -> (-y, x - ink_left) -- which reads a "
        "terminal whose stroke runs horizontally with the identical code; the "
        "turn adds 90 degrees to the face and to the stroke alike."),
    "the cap anchor": (
        "From the stretch's terminal end the scan walks back to the first "
        "scanline whose run is at least 0.55 w wide -- the sliver a sheared "
        "cut leaves at the very tip is not a cross-section -- and takes that "
        "run's two ends.  Both lie on one contour; the SHORTER of the two "
        "index arcs between them is the cap, and its midpoint is the anchor.  "
        "A terminal whose two rails are not on one contour (a counter reaches "
        "the cut) has no cap arc and is skipped, which is stated per row."),
    "the corner pair": (
        "The contour is resampled at 0.003 of the frame and the arc taken "
        "2.20 w each way from the anchor, then resampled at 0.05 w.  At every "
        "point the TURN is the angle between the chord back 0.15 w and the "
        "chord forward 0.15 w.  The two corners are the strongest turn on "
        "each side of the anchor, at least 0.35 w clear of the arc's ends.  "
        "These two points are the resolver's own definition of the cap read "
        "back out of the ink: `the chord where the plane crosses the two "
        "rails`.  A terminal whose weaker corner turns less than 30 degrees "
        "has NO corner pair -- a tail curled into a ball, a teardrop, a "
        "rounded-off end -- and states no plane: the census kind is `round`, "
        "which is a reading and not a skip."),
    "<key>_cut_plane_deg": (
        "The FACE's direction from the horizontal, folded into 0..90, read "
        "the corner-orientation probe's way: 0 is a horizontal face, 90 a "
        "vertical one, `90 - stroke angle` a face square to the stroke.  The "
        "face is the arc strictly BETWEEN the two corners (one smoothing "
        "window trimmed off each end), fitted by total least squares -- far "
        "less sensitive than the corner-to-corner chord to exactly where a "
        "rounded corner is said to begin.  Its max residual over w is "
        "reported beside it (`face_residual`): above 0.08 the arc between the "
        "corners is not a straight face and the kind is `round`.  The signed "
        "deviation from the plane square to the stroke is kept beside it as "
        "`cut_tilt_deg` -- the genome's $terminal.angle read back out of the "
        "ink, for the roles whose census kind is oblique."),
    "the stroke": (
        "The mean of the two RAIL tangents just beyond the two corners, each "
        "taken over 0.30 w of arc, reversed to point out of the glyph.  It is "
        "local by construction: 0.3 w of rail either side is all the ink "
        "these terminals have, and it is read from the same arc the face is."),
    "the control rule": (
        "A row LANDS only if the probe recovers, at that terminal, the plane "
        "each of the two control builds' own genomes resolves there, to "
        "within 1 degree.  The expectation is computed from api.resolve and "
        "not typed: `shear_reference` gives the reference plane (horizontal "
        "0, vertical 90, perpendicular the terminal's own direction_deg "
        "turned 90) and `shear_angle_deg` is added to it.  The two controls "
        "DISAGREE by design at every terminal in the table -- the grotesque "
        "resolves auto/0, the humanist perpendicular/14 -- so a probe that "
        "reproduces both is reading the plane and not the letter.  A row that "
        "fails the rule is measured, censused, reported and NOT landed."),
    "guards": (
        "A terminal is SKIPPED, not guessed at, unless the window carries a "
        "separate-run stretch of at least 0.02 of the frame, the stretch's "
        "two ends lie on one contour within 0.3 w of the resampled outline, "
        "the cap arc carries at least 15 resampled points and the anchor is "
        "at least 0.35 w clear of both ends of the arc.  A face under 0.25 w "
        "is `pointed`; a weaker corner under 30 degrees, or a fitted face "
        "whose residual exceeds 0.08 w, is `round`.  Both are READINGS and "
        "are censused; neither is landed.  n is reported per row and the "
        "population bar (analyze_wide.MIN_N_ABS / MIN_N_FRAC) decides whether "
        "a row lands at all."),
    "diagnostic kind": (
        "Per face and terminal, NOT landed: `horizontal` within 22.5 degrees "
        "of 0, `vertical` within 22.5 of 90, `perpendicular` within 8 of "
        "(90 - stroke angle) when that is itself more than 22.5 from 0, "
        "`oblique` otherwise, `round` where there is no corner pair or the "
        "face is not straight, `pointed` where the face is under a quarter "
        "width.  Counted per class so the reader can see the population's "
        "choice as a census beside the row's mean."),
}


# --------------------------------------------------------------------------
# geometry
# --------------------------------------------------------------------------

def resample(points: Sequence[Tuple[float, float]], step: float,
             closed: bool = True) -> List[Tuple[float, float]]:
    """``points`` walked at a fixed arc-length step."""
    pts = list(points) + ([points[0]] if closed else [])
    out = [pts[0]]
    for i in range(1, len(pts)):
        x0, y0 = out[-1]
        x1, y1 = pts[i]
        d = math.hypot(x1 - x0, y1 - y0)
        while d >= step:
            f = step / d
            nx, ny = x0 + f * (x1 - x0), y0 + f * (y1 - y0)
            out.append((nx, ny))
            x0, y0 = nx, ny
            d = math.hypot(x1 - x0, y1 - y0)
    if closed and len(out) > 1:
        out.pop()
    return out


def stretch_of(h_runs: Callable[[float], List[Run]], ref: float, end: str,
               min_runs: int, window: Tuple[float, float]
               ) -> Optional[Tuple[float, float]]:
    """The contiguous stretch of the window over which the terminal is its own
    ink run, walked in from the end the terminal's free end points away from."""
    lo_f, hi_f = window
    fracs = [lo_f + i * STRETCH_STEP
             for i in range(int((hi_f - lo_f) / STRETCH_STEP) + 1)]
    if end == "bottom":
        fracs.reverse()
    seen: List[float] = []
    for frac in fracs:
        if len(h_runs(frac * ref)) >= min_runs:
            seen.append(frac)
        elif seen:
            break
    if len(seen) < 2:
        return None
    lo, hi = min(seen), max(seen)
    if hi - lo < MIN_SPAN:
        return None
    return lo, hi


def probe_terminal(contours, h_runs: Callable[[float], List[Run]], ref: float,
                   end: str, pick: str, min_runs: int,
                   window: Tuple[float, float]) -> Dict[str, object]:
    """One terminal of one glyph.  ``{}`` when a guard skips it."""
    if ref <= 0:
        return {}
    stretch = stretch_of(h_runs, ref, end, min_runs, window)
    if stretch is None:
        return {}
    lo, hi = stretch
    widths = []
    for frac in np.linspace(lo, hi, 21):
        runs = h_runs(frac * ref)
        if len(runs) < min_runs:
            continue
        run = runs[0] if pick == "left" else runs[-1]
        widths.append(run[1] - run[0])
    if not widths:
        return {}
    width = float(np.median(widths))
    if width <= 0:
        return {}

    seed = None
    walk = (np.linspace(hi, lo, 60) if end == "top"
            else np.linspace(lo, hi, 60))
    for frac in walk:
        runs = h_runs(frac * ref)
        if len(runs) < min_runs:
            continue
        run = runs[0] if pick == "left" else runs[-1]
        if run[1] - run[0] >= MIN_SEED_WIDTH * width:
            seed = (run, float(frac) * ref)
            break
    if seed is None:
        return {}
    run, y_seed = seed
    left_pt, right_pt = (run[0], y_seed), (run[1], y_seed)

    dense = [resample(c, DENSE * ref) for c in contours if len(c) >= 3]
    if not dense:
        return {}
    best, best_gap = None, None
    for contour in dense:
        gap = (min(math.hypot(p[0] - left_pt[0], p[1] - left_pt[1])
                   for p in contour)
               + min(math.hypot(p[0] - right_pt[0], p[1] - right_pt[1])
                     for p in contour))
        if best_gap is None or gap < best_gap:
            best, best_gap = contour, gap
    if best is None or best_gap > 0.3 * width:
        return {}
    n = len(best)
    i_left = min(range(n), key=lambda i: math.hypot(best[i][0] - left_pt[0],
                                                    best[i][1] - left_pt[1]))
    i_right = min(range(n), key=lambda i: math.hypot(best[i][0] - right_pt[0],
                                                     best[i][1] - right_pt[1]))
    forward, backward = (i_right - i_left) % n, (i_left - i_right) % n
    if forward <= backward:
        anchor, span = (i_left + forward // 2) % n, forward
    else:
        anchor, span = (i_right + backward // 2) % n, backward
    if span < 3:
        return {}

    def walk_arc(step: int) -> List[int]:
        idx, acc, i = [anchor], 0.0, anchor
        while acc < REACH * width:
            j = (i + step) % n
            acc += math.hypot(best[j][0] - best[i][0], best[j][1] - best[i][1])
            idx.append(j)
            i = j
            if len(idx) > n:
                break
        return idx

    arc = [best[i] for i in walk_arc(-1)[::-1] + walk_arc(1)[1:]]
    pts = resample(arc, RESAMPLE * width, closed=False)
    if len(pts) < 15:
        return {}
    k = max(2, int(round(SMOOTH / RESAMPLE / 2)))
    turn = [0.0] * len(pts)
    for i in range(k, len(pts) - k):
        ax, ay = pts[i][0] - pts[i - k][0], pts[i][1] - pts[i - k][1]
        bx, by = pts[i + k][0] - pts[i][0], pts[i + k][1] - pts[i][1]
        if math.hypot(ax, ay) < 1e-9 or math.hypot(bx, by) < 1e-9:
            continue
        turn[i] = abs(math.degrees(
            math.atan2(ax * by - ay * bx, ax * bx + ay * by)))
    anchor_pt = best[anchor]
    i_tip = min(range(len(pts)),
                key=lambda i: math.hypot(pts[i][0] - anchor_pt[0],
                                         pts[i][1] - anchor_pt[1]))
    guard = max(k + 1, int(round(GUARD / RESAMPLE)))
    if i_tip <= guard or i_tip >= len(pts) - guard:
        return {}
    i_a = max(range(guard, i_tip), key=lambda i: turn[i])
    i_b = max(range(i_tip + 1, len(pts) - guard), key=lambda i: turn[i])
    corner_a, corner_b = pts[i_a], pts[i_b]
    face = math.hypot(corner_b[0] - corner_a[0], corner_b[1] - corner_a[1])

    inner = pts[i_a + k: i_b - k + 1]
    if len(inner) >= 3:
        xs = np.asarray([p[0] for p in inner], float)
        ys = np.asarray([p[1] for p in inner], float)
        xs = xs - xs.mean()
        ys = ys - ys.mean()
        cov = np.array([[float((xs * xs).sum()), float((xs * ys).sum())],
                        [float((xs * ys).sum()), float((ys * ys).sum())]])
        vals, vecs = np.linalg.eigh(cov)
        vx, vy = vecs[:, int(np.argmax(vals))]
        residual = float(np.max(np.abs(-vy * xs + vx * ys))) / width
        raw = math.degrees(math.atan2(vy, vx))
    else:
        residual = float("inf")
        raw = math.degrees(math.atan2(corner_b[1] - corner_a[1],
                                      corner_b[0] - corner_a[0]))
    folded = abs(raw) % 180.0
    plane = min(folded, 180.0 - folded)

    def tangent(i: int, step: int) -> Optional[Tuple[float, float]]:
        j = max(0, min(len(pts) - 1, i + step))
        dx, dy = pts[j][0] - pts[i][0], pts[j][1] - pts[i][1]
        h = math.hypot(dx, dy)
        return (dx / h, dy / h) if h > 1e-9 else None

    t_a, t_b = tangent(i_a, -2 * k), tangent(i_b, 2 * k)
    if t_a is None or t_b is None:
        return {}
    ux, uy = -(t_a[0] + t_b[0]) / 2.0, -(t_a[1] + t_b[1]) / 2.0
    h = math.hypot(ux, uy)
    if h < 1e-6:
        return {}
    ux, uy = ux / h, uy / h
    stroke_deg = math.degrees(math.atan2(abs(uy), abs(ux)))
    perpendicular = 90.0 - stroke_deg
    stroke_signed = math.degrees(math.atan2(uy, ux))
    tilt = ((raw - (stroke_signed + 90.0) + 90.0) % 180.0) - 90.0

    out: Dict[str, object] = {
        "stroke_angle_deg": stroke_deg,
        "run_width": width,
        "stretch": [lo, hi],
        "stretch_over_width": (hi - lo) * ref / width,
        "corner_turn_deg": [turn[i_a], turn[i_b]],
        "face_over_width": face / width,
        "face_residual": residual,
        "cut_tilt_deg": tilt,
    }
    if face < MIN_FACE * width:
        out["kind"] = "pointed"
        return out
    if min(turn[i_a], turn[i_b]) < CORNER_MIN or residual > MAX_FACE_RESIDUAL:
        out["kind"] = "round"
        return out
    out["cut_plane_deg"] = plane
    if perpendicular > 22.5 and abs(plane - perpendicular) <= 8.0:
        out["kind"] = "perpendicular"
    elif plane <= 22.5:
        out["kind"] = "horizontal"
    elif plane >= 67.5:
        out["kind"] = "vertical"
    else:
        out["kind"] = "oblique"
    return out


def measure_glyphs(geometry: Callable[[str], Optional[object]],
                   cap: float, xh: float) -> Dict[str, Dict[str, object]]:
    out: Dict[str, Dict[str, object]] = {}
    for (key, char, _name, frame, scan, end, pick, min_runs,
         window, _role, _node) in TERMINALS:
        g = geometry(char)
        if g is None:
            continue
        if scan == "transposed":
            g, ref = transpose(g.contours)
        else:
            ref = cap if frame == "cap" else xh
        try:
            got = probe_terminal(g.contours, g.h_runs, ref, end, pick,
                                 min_runs, window)
        except Exception:
            got = {}
        if got:
            out[key] = got
    return out


def measure_face(profile: SettlingProfile) -> Dict[str, Dict[str, object]]:
    return measure_glyphs(profile.cg, profile.cap, profile.xh)


# --------------------------------------------------------------------------
# our own builds, and the control rule
# --------------------------------------------------------------------------

def build_ours(renderer: str, genome_path: str):
    from pathlib import Path

    from phene_type.build.driver import build
    from phene_type.schema.loader import load_corpus, load_genome

    corpus = load_corpus(Path(OURS_CORPUS))
    genome = load_genome(Path(genome_path))
    return build(corpus, genome, renderer=renderer, seed=OURS_SEED)


def _ink_top(polys) -> float:
    return max(p[1] for c in polys for p in c)


def measure_ours(result) -> Dict[str, Dict[str, object]]:
    polys = {name: _flatten(result.outlines[name], steps=64)
             for name in result.outlines}
    names = {char: name for (_k, char, name, *_r) in TERMINALS}
    cap = _ink_top(polys["H"])
    xh = _ink_top(polys["x"])
    return measure_glyphs(
        lambda ch: (_Polys(polys[names[ch]])
                    if names.get(ch) in polys else None), cap, xh)


def resolved_planes(result) -> Dict[str, Optional[float]]:
    """The plane each control build's own genome RESOLVES at every terminal.

    ``shear_reference`` gives the reference plane -- ``horizontal`` 0,
    ``vertical`` 90, ``perpendicular`` the terminal's own ``direction_deg``
    turned 90 -- and ``shear_angle_deg`` is the deviation from it
    (ARCHITECTURE §5.2).  Folded into 0..90, which is what the probe reports.
    """
    out: Dict[str, Optional[float]] = {}
    for (key, _char, name, *_rest, _role, node) in TERMINALS:
        glyph = result.resolved.get(name)
        found = None
        if glyph is not None:
            for terminal in glyph.terminals:
                if terminal.id == node:
                    found = terminal
                    break
        if found is None:
            out[key] = None
            continue
        if found.shear_reference == "horizontal":
            reference = 0.0
        elif found.shear_reference == "vertical":
            reference = 90.0
        else:
            reference = found.direction_deg + 90.0
        folded = abs(reference + found.shear_angle_deg) % 180.0
        out[key] = round(min(folded, 180.0 - folded), 4)
    return out


def controls() -> Tuple[Dict[str, Dict[str, Optional[float]]],
                        Dict[str, Dict[str, Optional[float]]]]:
    """``(read, resolved)`` per build, per terminal."""
    read: Dict[str, Dict[str, Optional[float]]] = {}
    want: Dict[str, Dict[str, Optional[float]]] = {}
    for name, renderer, genome in OURS_BUILDS:
        result = build_ours(renderer, genome)
        got = measure_ours(result)
        read[name] = {key: (round(float(v["cut_plane_deg"]), 2)
                            if "cut_plane_deg" in v else None)
                      for key, v in got.items()}
        want[name] = resolved_planes(result)
    return read, want


def control_verdict(read, want) -> Dict[str, Dict[str, object]]:
    out: Dict[str, Dict[str, object]] = {}
    for (key, *_rest) in TERMINALS:
        per: Dict[str, object] = {"passes": True}
        for name, _r, _g in OURS_BUILDS:
            got = read.get(name, {}).get(key)
            expect = want.get(name, {}).get(key)
            per[name] = {"read": got, "resolved": expect}
            if got is None or expect is None or \
                    abs(got - expect) > CONTROL_TOL:
                per["passes"] = False
        out[key] = per
    return out


# --------------------------------------------------------------------------
# rows
# --------------------------------------------------------------------------

def flat_rows(faces: Dict[str, Dict[str, Dict[str, object]]]
              ) -> Dict[str, Dict[str, float]]:
    out: Dict[str, Dict[str, float]] = {}
    for label, terminals in faces.items():
        row = {}
        for key, got in terminals.items():
            if "cut_plane_deg" in got:
                row[f"{key}_cut_plane_deg"] = float(got["cut_plane_deg"])
        if row:
            out[label] = row
    return out


ALL_ROWS: Tuple[str, ...] = tuple(f"{key}_cut_plane_deg"
                                  for key, *_ in TERMINALS)

_WHERE = {
    "c_upper": ("c", "the upper aperture terminal's free end"),
    "c_lower": ("c", "the lower aperture terminal's free end"),
    "C_upper": ("C", "the upper aperture terminal's free end"),
    "C_lower": ("C", "the lower aperture terminal's free end"),
    "six_upper": ("six", "the upper terminal of 6's arc"),
    "question_hook": ("question", "the hook's free end"),
    "parenleft_top": ("parenleft", "the top of the bow"),
    "parenleft_foot": ("parenleft", "the foot of the bow"),
    "parenright_top": ("parenright", "the top of the bow"),
    "parenright_foot": ("parenright", "the foot of the bow"),
    "S_upper": ("S", "the spine's upper free end"),
    "S_lower": ("S", "the spine's lower free end"),
    "J_tail": ("J", "the tail's free end"),
    "question_tail": ("question", "the tail's foot"),
    "quoteleft_tip": ("quoteleft", "the mark's tip"),
    "quoteright_tip": ("quoteright", "the mark's tip"),
}


def _domain_entry(key: str) -> Dict[str, object]:
    glyph, where = _WHERE[key]
    role = {t[0]: t[9] for t in TERMINALS}[key]
    return {
        "axis": "none", "cross_subject": False, "domain": "angle",
        "reference": "degrees (no denominator)", "space": "ink",
        "subject": glyph,
        "note": (f"{glyph}: the cut plane at {where}, a terminal on the "
                 f"anatomy role `{role}` -- one of the six roles no probe "
                 f"reached before this one.  The direction of the terminal's "
                 f"face from the horizontal, folded into 0..90: 0 a "
                 f"horizontal face, 90 a vertical one, 90 minus the stroke "
                 f"angle a face square to the stroke.  The face is the "
                 f"outline arc between the two corners where the cut crosses "
                 f"the stroke's two rails, fitted by total least squares; no "
                 f"rail is fitted and no departure test is used, because at "
                 f"the free end of a curve there is under two stroke widths "
                 f"of rail to fit.  A terminal with no corner pair (a rounded "
                 f"or curled end) states no plane and is not in n"),
    }


DOMAINS: Dict[str, Dict[str, object]] = {
    f"{key}_cut_plane_deg": _domain_entry(key) for key, *_ in TERMINALS}

#: Expected readings, two decimal places in degrees.  The reference
#: columns are the REPLICATION SET's roles -- one representative per style
#: class, resolved from the population's own selection rule at run time.  The
#: ``ours`` columns are live reproduction guards on our own two builds.
#: ``None`` is a terminal whose kind states no plane (`round`, `pointed`) or
#: which the guards skip on that face.
EXPECTED: Dict[str, Dict[str, Optional[float]]] = {
    "c_upper": {
        "grotesque-representative": 15.11, "humanist-representative": None,
        "geometric-representative": 0.24, "serif-representative": None,
        "ours/grotesque": 0.01, "ours/humanist": 14.14},
    "c_lower": {
        "grotesque-representative": 16.95, "humanist-representative": None,
        "geometric-representative": 0.36, "serif-representative": 43.56,
        "ours/grotesque": 0.01, "ours/humanist": 14.27},
    "C_upper": {
        "grotesque-representative": 0.6, "humanist-representative": None,
        "geometric-representative": 1.31, "serif-representative": 1.46,
        "ours/grotesque": 0.0, "ours/humanist": 14.35},
    "C_lower": {
        "grotesque-representative": 0.61, "humanist-representative": 47.05,
        "geometric-representative": 0.62, "serif-representative": 1.63,
        "ours/grotesque": 0.01, "ours/humanist": 13.58},
    "six_upper": {
        "grotesque-representative": 0.08, "humanist-representative": None,
        "geometric-representative": 0.63, "serif-representative": None,
        "ours/grotesque": 0.0, "ours/humanist": 13.68},
    "question_hook": {
        "grotesque-representative": 0.51, "humanist-representative": 55.88,
        "geometric-representative": 0.39, "serif-representative": None,
        "ours/grotesque": 0.0, "ours/humanist": 14.23},
    "parenleft_top": {
        "grotesque-representative": 0.49, "humanist-representative": 33.17,
        "geometric-representative": 0.88, "serif-representative": 41.33,
        "ours/grotesque": 0.0, "ours/humanist": 18.69},
    "parenleft_foot": {
        "grotesque-representative": 0.93, "humanist-representative": 31.04,
        "geometric-representative": 0.12, "serif-representative": 39.2,
        "ours/grotesque": 0.0, "ours/humanist": 46.81},
    "parenright_top": {
        "grotesque-representative": 0.28, "humanist-representative": 31.06,
        "geometric-representative": 0.74, "serif-representative": 39.2,
        "ours/grotesque": 0.0, "ours/humanist": 45.83},
    "parenright_foot": {
        "grotesque-representative": 0.96, "humanist-representative": 32.05,
        "geometric-representative": 0.49, "serif-representative": 41.28,
        "ours/grotesque": 0.0, "ours/humanist": 18.89},
    "S_upper": {
        "grotesque-representative": 0.32, "humanist-representative": None,
        "geometric-representative": 1.33, "serif-representative": 1.33,
        "ours/grotesque": 0.0, "ours/humanist": 39.01},
    "S_lower": {
        "grotesque-representative": 0.84, "humanist-representative": None,
        "geometric-representative": 1.06, "serif-representative": 1.28,
        "ours/grotesque": 0.0, "ours/humanist": 39.24},
    "J_tail": {
        "grotesque-representative": 0.68, "humanist-representative": None,
        "geometric-representative": 1.4, "serif-representative": None,
        "ours/grotesque": 0.0, "ours/humanist": 13.65},
    "question_tail": {
        "grotesque-representative": 0.65, "humanist-representative": 1.61,
        "geometric-representative": 0.44, "serif-representative": 1.51,
        "ours/grotesque": 0.01, "ours/humanist": 13.88},
    "quoteleft_tip": {
        "grotesque-representative": 0.67, "humanist-representative": 32.37,
        "geometric-representative": 0.26, "serif-representative": None,
        "ours/grotesque": 0.0, "ours/humanist": 22.42},
    "quoteright_tip": {
        "grotesque-representative": 0.92, "humanist-representative": 32.98,
        "geometric-representative": 0.25, "serif-representative": None,
        "ours/grotesque": 0.01, "ours/humanist": 22.16},
}


# --------------------------------------------------------------------------
# the official run
# --------------------------------------------------------------------------

KINDS = ("horizontal", "perpendicular", "vertical", "oblique", "round",
         "pointed")


def census(faces: Dict[str, Dict[str, Dict[str, object]]],
           classes: Dict[str, str]) -> Dict[str, Dict[str, Dict[str, int]]]:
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


def _readings(terminals: Dict[str, Dict[str, object]]
              ) -> Dict[str, Optional[float]]:
    return {key: (round(float(got["cut_plane_deg"]), 2)
                  if "cut_plane_deg" in got else None)
            for key, got in terminals.items()}


class ApertureTerminal(probe.Probe):
    """The cut plane at the free end of a CURVE."""

    module = "measure_aperture_terminal"
    batch = BATCH
    out = "aperture-terminal.json"
    landed = tuple(f"{key}_cut_plane_deg" for key, *_ in TERMINALS)
    keep = "all"
    order = "landed"
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    places = 2
    round_note = ("the aperture-terminal probe: the cut plane at the free "
                  "end of a curve, which two earlier probes could not read")
    population_note = (probe.REPLICATION_NOTE
                       + probe.ours_note(OURS_SEED, OURS_BUILDS, ROOT))

    measure_face = staticmethod(measure_face)

    def replication_profiles(self):
        """The replication set, by role (``tools/replication.py``).

        One representative per style class -- the HUMANIST role among them,
        because the humanist class is this probe's subject, and the geometric
        and serif roles because a circular aperture and a bracketed terminal
        are the two other ways a curve terminal can differ from a
        grotesque's.
        """
        return super().replication_profiles()

    def report(self, rows, dropped=()):
        for r in rows:
            print(f"  {r['verdict']:9s} {r['measure']:28s} n {r['n']:2d}  "
                  f"mean {r['mean']:6.2f}  sd {r['sd']:5.2f}  "
                  f"[{r['min']:5.1f}, {r['max']:5.1f}]")
        for measure in dropped:
            print(f"  DROPPED   {measure}: too sparse for the population bar")

    def official_run(self, **kw):
        sweep = self.sweep()

        # The control rule: a terminal lands only where both builds' readings
        # recover what the resolver actually resolved for them.
        read, want = controls()
        verdicts = control_verdict(read, want)
        passes = tuple(f"{key}_cut_plane_deg" for key, *_ in TERMINALS
                       if verdicts[key]["passes"])
        held = {f"{key}_cut_plane_deg": verdicts[key]
                for key, *_ in TERMINALS if not verdicts[key]["passes"]}

        rows, _pop = self.analyse(flat_rows(sweep.measures), keep=passes)
        landed = self.stamp(rows, keep=passes)
        for r in landed:
            # THESE ROWS NAME NO FACE.  `analyze_wide` stamps every row it
            # produces with `argmin` / `argmax`, the labels of the two faces
            # at a row's extremes; no face name may stand in a landed row
            # (`tests/test_face_names.py`).  Nothing reads the two fields --
            # the row's own `min` and `max` are the numbers -- so they are
            # dropped here, exactly as `measure_ledger_offsets` and
            # `measure_seed_queue` drop them.
            r.pop("argmin", None)
            r.pop("argmax", None)
        dropped = self.dropped(landed, passes)
        self.report(landed, dropped)
        for measure in held:
            print(f"  HELD      {measure}: the control rule")

        counts = census(sweep.measures, sweep.classes)
        ours = self.ours(measure_ours, OURS_BUILDS,
                         lambda r, g: build_ours(r, g))
        refs = {label: measure_face(p)
                for label, p in self.replication_profiles()}

        print("\ncensus (all faces), and where our builds sit:")
        for key, *_ in TERMINALS:
            per = counts[key]
            alls = " ".join(f"{k[:4]} {per['all'][k]:2d}" for k in KINDS)
            mine = " ".join(f"{n} {ours[n].get(key, {}).get('kind', '--')[:4]}"
                            for n in ours)
            print(f"  {key:10s} all[{alls}]  ours: {mine}")

        return self.header(
            controls={"read": read, "resolved": want, "verdict": verdicts,
                      "tolerance_deg": CONTROL_TOL},
            not_landed=held, ours=ours, replication_set=refs,
            fonts=sweep.measures, census=counts, rows=landed,
            dropped_rows=dropped,
            domains={m: DOMAINS[m] for m in passes})

    def readings(self):
        faces = {label: _readings(measure_face(p))
                 for label, p in self.replication_profiles()}
        for name, renderer, genome in OURS_BUILDS:
            faces[f"ours/{name}"] = _readings(
                measure_ours(build_ours(renderer, genome)))
        return faces

    def check(self) -> int:
        return self.verdict(self.compare(EXPECTED, self.readings()),
                            sum(len(v) for v in EXPECTED.values()))

    def arguments(self, ap):
        ap.add_argument("--controls", action="store_true",
                        help="the control table, read against the resolver")

    def dispatch(self, args):
        """The control table: what each build resolves, and what is read."""
        if not args.controls:
            return None
        read, want = controls()
        verdicts = control_verdict(read, want)
        print(f"{'terminal':12s} " + " ".join(
            f"{n:>26s}" for n, *_ in OURS_BUILDS) + "  verdict")
        for key, *_ in TERMINALS:
            cells = []
            for name, *_r in OURS_BUILDS:
                got = read.get(name, {}).get(key)
                expect = want.get(name, {}).get(key)
                cells.append("%26s" % (
                    "%s vs %s" % ("--" if got is None else "%.2f" % got,
                                  "--" if expect is None else "%.2f" % expect)))
            print(f"{key:12s} " + " ".join(cells) +
                  ("  PASS" if verdicts[key]["passes"] else "  HELD"))
        return 0


PROBE = ApertureTerminal()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
