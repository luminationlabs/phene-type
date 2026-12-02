#!/usr/bin/env python3
"""Official probe: how far the double-storey a's hook reaches, and how it is cut.

What this probe is for
----------------------
The corpus places the a's hook end with ``a_hook_terminal_centre_over_ink_width``
(tools/measure_samples.py): the MIDDLE of the horizontal ink run at the height
of the terminal's cut.  On a terminal that runs out nearly level and is cut
near vertically -- what the population draws -- that run is long and its
middle stands well right of where the stroke ends; on a steep thin terminal
the run is short and its middle is nearly the tip.  So a build can sit on
that row while its hook stops a third of the width short of where the
population's ends, as the humanist's did.  This probe
reads the END itself: the hook's leftmost ink, an ink extreme, with no
skeleton end to locate on a sheared cut.  Beside it, the cut: the direction
of the face that ends the stroke.

Pre-registration
----------------
``METHOD`` is the pre-registration document, fixed before the first official
run.  ``EXPECTED`` is the reproduction guard's table over the replication set
(one medoid per style class, addressed by ROLE), filled from the first run.

    python tools/measure_hook_reach.py --check   # reproduction guard
    python tools/measure_hook_reach.py           # -> hook_reach.json
"""
from __future__ import annotations

import math
import os
import sys
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import probe                                          # noqa: E402
import measure_samples as ms                          # noqa: E402
from measure_settling import SettlingProfile          # noqa: E402

METHOD: Dict[str, str] = {
    "conventions": (
        "Geometry is measure_settling.SettlingProfile's always-simplified "
        "outline (`cg`), read as exact scanlines of the flattened outline.  "
        "Widths are over the glyph's own ink width; the stem is the face's "
        "lowercase stem.  A face whose a is single-storey, or whose hook is "
        "not found as described, is absent from every row."),
    "the hook": (
        "Found by the instrument the ledger's aperture-floor and terminal-"
        "centre rows already use (measure_samples._a_hook_terminal): the "
        "leftmost ink over 0.60-0.98 of the x-height, its own column's run "
        "followed inward over 0.16 of the ink width; a terminal whose ink "
        "bottom lies under 0.35 x-heights is a bowl's edge (a single-storey "
        "a) and no reading.  The TIP is that leftmost ink: its x, and the "
        "height it is first reached at."),
    "the reach": (
        "`a_hook_tip_inset_over_ink_width` is the tip's x minus the glyph's "
        "ink left, over the ink width: 0 when the hook reaches as far left "
        "as anything in the glyph.  `a_hook_tip_inset_from_bowl_over_ink_"
        "width` is the tip's x minus the bowl's leftmost ink over 0.05-0.55 "
        "x-heights, over the ink width: negative when the hook overhangs the "
        "bowl.  AFTER THE FIRST RUN: the second read exactly the first on "
        "all 66 faces (no face's hook overhangs its bowl, and the bowl is "
        "every face's ink left), so it is not landed; it stays in the "
        "guard's table as a reading of the instrument."),
    "the cut": (
        "The stroke's direction at its end is the line between two points of "
        "its centreline: the middle of the chord across the ink where a "
        "circle of 1.5 stems round the tip crosses the stroke, toward the "
        "middle of the chord where a circle of 0.75 stems does (the circle "
        "sampled at a degree's step; at 0.75 stems the longest ink arc, at "
        "1.5 the arc nearest its direction, so the bowl is never taken).  The face is every outline segment whose middle "
        "lies within one stem of the tip, weighted by its length times the "
        "positive part of its outward normal's component along that "
        "direction (the corner-orientation probe's weighting: the stroke's "
        "own edges are parallel to it and weigh nothing), and its direction "
        "is the orientation tensor's.  `a_hook_cut_face_deg` is that face's "
        "angle from the horizontal, folded into 0-90 (90: a vertical cut).  "
        "`a_hook_cut_tilt_deg` is its signed angle from the plane square to "
        "the stroke, in (-90, 90], positive counter-clockwise -- the "
        "genome's `$terminal.angle` under `shear_reference: perpendicular` "
        "read back out of the ink.  A face whose weighted length is under a "
        "third of a stem (a ball, a round end) is no reading of the cut."),
    "the r's arm": (
        "Added 2026-12-02, before its first run.  Everything is read off "
        "the arm's OUTER edge and its outline, by exact scanlines.  The "
        "arm's span runs from the stem's right flank (the right end of the "
        "leftmost run at 0.25 x-heights) to the arm's rightmost ink over "
        "0.30-1.05 x-heights; its outer edge is the top of the topmost ink "
        "run in each of forty columns evenly over that span, the last a "
        "thousandth of the ink width inside it, and the polyline through "
        "those heights.  `r_arm_end_deg` is the heading of that edge's "
        "chord over the last eighth of the span (its last six columns), "
        "signed from the horizontal: 0 runs level into the end, -90 drops "
        "straight down into it.  `r_arm_late_turn_fraction` is the share of "
        "the polyline's whole turn (the sum of the absolute changes of "
        "heading at its interior points) that falls at points in the last "
        "quarter of the span: an arm that turns evenly from the stem reads "
        "about a quarter, one that runs straight and hooks over at its end "
        "most of one.  `r_arm_cut_face_deg` is the face that ends the "
        "stroke, by the a's face reader round the TIP -- the middle of the "
        "heights at which the rightmost ink is held within measure_samples' "
        "plateau (`_extreme_at`) -- weighted along the end heading, folded "
        "into 0-90 (90: a vertical cut); a face under a third of a stem is "
        "no reading.  `r_arm_drop_over_x_height` is the glyph's ink top less "
        "the lowest ink of the topmost run over the columns within half a "
        "stem of the rightmost ink, over the x-height: how far the "
        "terminal's lower corner hangs below the crown."),
    "the decision rule": (
        "Fixed before the first run.  The reach is a placement row: a build "
        "honours it when its own reading, by this instrument, lies within "
        "its class's standard deviation of the class mean.  The cut rows are "
        "evidence: a genome's cut moves on them only where the class's "
        "spread is narrower than the difference from ours.  The r's four "
        "rows are shape rows: a build honours one when its own reading, "
        "by this instrument, lies within its class's standard deviation "
        "of the class mean."),
}

LANDED: Tuple[str, ...] = (
    "a_hook_tip_inset_over_ink_width",
    "a_hook_cut_face_deg",
    "a_hook_cut_tilt_deg",
    "r_arm_end_deg",
    "r_arm_cut_face_deg",
    "r_arm_drop_over_x_height",
    "r_arm_late_turn_fraction",
)

_NOTES = {
    "a_hook_tip_inset_over_ink_width": (
        "width", "ink width",
        "the hook's leftmost ink from the glyph's ink left"),
    "a_hook_tip_inset_from_bowl_over_ink_width": (
        "width", "ink width",
        "the hook's leftmost ink from the bowl's leftmost ink"),
    "a_hook_cut_face_deg": (
        "angle", "horizontal",
        "the hook's cut face from the horizontal, folded 0-90"),
    "a_hook_cut_tilt_deg": (
        "angle", "square to the stroke",
        "the hook's cut face from the plane square to the stroke, signed"),
    "r_arm_end_deg": (
        "angle", "horizontal",
        "the heading of the r's arm's outer edge over the last eighth of its "
        "span, signed from the horizontal (negative descending)"),
    "r_arm_cut_face_deg": (
        "angle", "horizontal",
        "the r's arm's cut face from the horizontal, folded 0-90"),
    "r_arm_drop_over_x_height": (
        "length", "x-height",
        "how far the r's arm terminal's lowest ink hangs below the glyph's "
        "ink top"),
    "r_arm_late_turn_fraction": (
        "fraction", "the arm's whole turn",
        "the share of the turn of the r's arm's outer edge spent over the "
        "last quarter of its span from the stem's flank to its tip"),
}

_SUBJECT = {m: ("r" if m.startswith("r_") else "a") for m in _NOTES}
_AXIS = {"width": "h", "length": "v"}

DOMAINS: Dict[str, Dict[str, object]] = {
    measure: {"axis": _AXIS.get(kind, "none"),
              "cross_subject": False,
              "domain": {"width": "length", "length": "length",
                         "fraction": "ratio"}.get(kind, "angle"),
              "space": "ink", "reference": ref, "subject": _SUBJECT[measure],
              "note": note}
    for measure, (kind, ref, note) in _NOTES.items()
}

#: the reproduction guard's table, filled from the first run over the
#: replication set (see the module docstring).
EXPECTED: Dict[str, Dict[str, float]] = {
    'a_hook_cut_face_deg': {'grotesque-representative': 11.2039,
                            'humanist-representative': 47.7463,
                            'serif-representative': 30.7222},
    'a_hook_cut_tilt_deg': {'grotesque-representative': 41.8677,
                            'humanist-representative': 15.432,
                            'serif-representative': 7.1016},
    'a_hook_tip_inset_from_bowl_over_ink_width': {
        'grotesque-representative': 0.0356,
        'humanist-representative': 0.0631,
        'serif-representative': 0.0249},
    'a_hook_tip_inset_over_ink_width': {'grotesque-representative': 0.0356,
                                        'humanist-representative': 0.0631,
                                        'serif-representative': 0.0249},
    'r_arm_cut_face_deg': {'geometric-representative': 89.0656,
                           'grotesque-representative': 89.8406,
                           'humanist-representative': 79.1604,
                           'serif-representative': 52.4534},
    'r_arm_drop_over_x_height': {'geometric-representative': 0.1543,
                                 'grotesque-representative': 0.1645,
                                 'humanist-representative': 0.1846,
                                 'serif-representative': 0.2412},
    'r_arm_end_deg': {'geometric-representative': 1.6519,
                      'grotesque-representative': -2.5584,
                      'humanist-representative': -23.1265,
                      'serif-representative': -48.7026},
    'r_arm_late_turn_fraction': {'geometric-representative': 0.1778,
                                 'grotesque-representative': 0.0701,
                                 'humanist-representative': 0.3144,
                                 'serif-representative': 0.4069}}

#: the direction's two circles, the face's radius, all in stems, and the
#: face's least weighted length
NEAR_R, FAR_R, FACE_R, FACE_MIN = 0.75, 1.5, 1.0, 1.0 / 3.0


def tip_of(p) -> Optional[Tuple[float, float, object, float, float]]:
    """``(tip_x, tip_y, geometry, ink_left, ink_width)`` of the hook."""
    got = ms._a_hook_terminal(p)
    if got is None:
        return None
    t, g, w, x0 = got
    ext = ms._extreme(g, 0.60 * p.xh, 0.98 * p.xh, "left")
    if ext is None:
        return None
    return t["tip"], ext[1], g, x0, w


def _inside(g, x: float, y: float) -> bool:
    return any(a <= x <= b for a, b in g.h_runs(y))


def _crossing(g, centre: Tuple[float, float], r: float,
              near: Optional[float] = None) -> Optional[Tuple[float, float]]:
    """The middle of the ink's crossing of a circle round ``centre``.

    The circle is sampled at a degree's step and cut into the arcs that lie
    in ink; the arc taken is the longest, or with ``near`` (an angle in
    radians) the one whose middle is nearest that angle.  Its chord's middle
    is returned: on a stroke the circle cuts across, a point on its
    centreline."""
    cx, cy = centre
    steps = 360
    inside = [_inside(g, cx + r * math.cos(2 * math.pi * k / steps),
                      cy + r * math.sin(2 * math.pi * k / steps))
              for k in range(steps)]
    if all(inside) or not any(inside):
        return None
    start = inside.index(False)
    arcs: List[Tuple[int, int]] = []
    k, run = 0, None
    while k < steps:
        i = (start + k) % steps
        if inside[i] and run is None:
            run = start + k
        if not inside[i] and run is not None:
            arcs.append((run, start + k - 1))
            run = None
        k += 1
    if run is not None:
        arcs.append((run, start + steps - 1))
    mids = [(0.5 * (a + b) * 2 * math.pi / steps, b - a) for a, b in arcs]
    if near is None:
        mid = max(mids, key=lambda m: m[1])[0]
    else:
        mid = min(mids, key=lambda m: abs(math.remainder(m[0] - near,
                                                         2 * math.pi)))[0]
    span = max(mids, key=lambda m: m[0] == mid)[1] * math.pi / steps
    d = r * math.cos(span)
    return cx + d * math.cos(mid), cy + d * math.sin(mid)


def stroke_direction(g, tip: Tuple[float, float], stem: float
                     ) -> Optional[Tuple[float, float]]:
    """Unit vector along the stroke's centreline, arriving at the tip."""
    near = _crossing(g, tip, NEAR_R * stem)
    if near is None:
        return None
    far = _crossing(g, tip, FAR_R * stem,
                    math.atan2(near[1] - tip[1], near[0] - tip[0]))
    if far is None:
        return None
    dx, dy = near[0] - far[0], near[1] - far[1]
    norm = math.hypot(dx, dy)
    if norm < 1e-6:
        return None
    return dx / norm, dy / norm


def face(g, tip: Tuple[float, float], u: Tuple[float, float], stem: float
         ) -> Optional[Tuple[float, float]]:
    """``(face angle in (-90, 90] from the horizontal, weighted length)``."""
    tx, ty = tip
    ux, uy = u
    eps = 0.01 * stem
    txx = txy = tyy = total = 0.0
    for contour in g.contours:
        m = len(contour)
        for i in range(m):
            (x0, y0), (x1, y1) = contour[i], contour[(i + 1) % m]
            xm, ym = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
            if math.hypot(xm - tx, ym - ty) > FACE_R * stem:
                continue
            dx, dy = x1 - x0, y1 - y0
            length = math.hypot(dx, dy)
            if length <= 1e-9:
                continue
            dx, dy = dx / length, dy / length
            nx, ny = dy, -dx
            if _inside(g, xm + eps * nx, ym + eps * ny):
                nx, ny = -nx, -ny                       # outward, either winding
            wgt = length * max(0.0, nx * ux + ny * uy)
            if wgt <= 0.0:
                continue
            txx += wgt * dx * dx
            txy += wgt * dx * dy
            tyy += wgt * dy * dy
            total += wgt
    if total <= 0.0:
        return None
    angle = 0.5 * math.degrees(math.atan2(2.0 * txy, txx - tyy))
    return angle, total


def _fold(deg: float) -> float:
    """An orientation into (-90, 90]."""
    while deg <= -90.0:
        deg += 180.0
    while deg > 90.0:
        deg -= 180.0
    return deg


#: the r's arm: its band in x-heights, the columns along its outer edge,
#: how many of them the end heading spans, the late stretch's share of the
#: span, and the terminal's columns in stems
ARM_BAND, ARM_COLUMNS, ARM_END, ARM_LATE, ARM_FOOT = (0.30, 1.05), 40, 5, 0.75, 0.5


def _top(g, x: float, floor: float) -> Optional[Tuple[float, float]]:
    """The topmost ink run at column ``x`` above ``floor``, ``(lo, hi)``."""
    runs = [r for r in g.v_runs(x) if r[1] > floor]
    return max(runs, key=lambda r: r[1]) if runs else None


def arm_edge(profile) -> Optional[Tuple[object, List[Tuple[float, float]], float, float]]:
    """``(geometry, outer-edge polyline, flank, span)`` of the r's arm."""
    g = profile.cg("r")
    if g is None or g.bounds is None or not profile.xh:
        return None
    xh = profile.xh
    floor = ARM_BAND[0] * xh
    right = ms._extreme(g, floor, ARM_BAND[1] * xh, "right")
    stem_runs = g.h_runs(0.25 * xh)
    if right is None or not stem_runs:
        return None
    flank = stem_runs[0][1]
    span = right[0] - flank
    if span <= 0.0:
        return None
    w = g.bounds[2] - g.bounds[0]
    pts = []
    for i in range(1, ARM_COLUMNS + 1):
        x = flank + span * i / ARM_COLUMNS - (1e-3 * w if i == ARM_COLUMNS else 0.0)
        run = _top(g, x, floor)
        if run is None:
            return None
        pts.append((x, run[1]))
    return g, pts, flank, span


def arm_readings(profile) -> Dict[str, float]:
    """The r's arm's four readings (METHOD, "the r's arm")."""
    out: Dict[str, float] = {}
    got = arm_edge(profile)
    if got is None or not profile.lc_stem:
        return out
    g, pts, flank, span = got
    xh, stem = profile.xh, profile.lc_stem
    x0, y0, x1, y1, w, _ = ms._bounds(g)
    floor = ARM_BAND[0] * xh

    def put(key, value):
        if value is not None and math.isfinite(value):
            out[key] = round(float(value), 6)

    heads = [math.atan2(b[1] - a[1], b[0] - a[0]) for a, b in zip(pts, pts[1:])]
    turns = [(pts[j + 1][0], abs(math.degrees(math.remainder(heads[j + 1] - heads[j],
                                                              2 * math.pi))))
             for j in range(len(heads) - 1)]
    total = sum(t for _, t in turns)
    if total > 0.0:
        late = sum(t for x, t in turns if x >= flank + ARM_LATE * span)
        put("r_arm_late_turn_fraction", late / total)
    (ax, ay), (bx, by) = pts[-1 - ARM_END], pts[-1]
    end = math.atan2(by - ay, bx - ax)
    put("r_arm_end_deg", math.degrees(end))
    tip = ms._extreme_at(g, floor, ARM_BAND[1] * xh, "right", w)
    if tip is not None:
        f = face(g, tip, (math.cos(end), math.sin(end)), stem)
        if f is not None and f[1] >= FACE_MIN * stem:
            put("r_arm_cut_face_deg", abs(_fold(f[0])))
    right = pts[-1][0]
    lows = [run[0] for k in range(13)
            for run in [_top(g, right - ARM_FOOT * stem * k / 12.0, floor)]
            if run is not None]
    if lows:
        put("r_arm_drop_over_x_height", (y1 - min(lows)) / xh)
    return out


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out = arm_readings(profile)
    out.update(_hook_readings(profile))
    return out


def _hook_readings(profile) -> Dict[str, float]:
    """The double-storey a's hook's readings."""
    out: Dict[str, float] = {}
    if not (profile.xh and profile.lc_stem):
        return out
    stem = profile.lc_stem

    def put(key, value):
        if value is not None and math.isfinite(value):
            out[key] = round(float(value), 6)

    got = tip_of(profile)
    if got is None:
        return out
    tx, ty, g, x0, w = got
    put("a_hook_tip_inset_over_ink_width", (tx - x0) / w)
    bowl = ms._extreme(g, 0.05 * profile.xh, 0.55 * profile.xh, "left")
    if bowl is not None:
        put("a_hook_tip_inset_from_bowl_over_ink_width", (tx - bowl[0]) / w)
    u = stroke_direction(g, (tx, ty), stem)
    if u is None:
        return out
    f = face(g, (tx, ty), u, stem)
    if f is None or f[1] < FACE_MIN * stem:
        return out
    angle = _fold(f[0])
    put("a_hook_cut_face_deg", abs(angle))
    square = _fold(math.degrees(math.atan2(u[1], u[0])) + 90.0)
    put("a_hook_cut_tilt_deg", _fold(angle - square))
    return out


class HookReach(probe.Probe):
    """How far the double-storey a's hook reaches, and how it is cut."""

    module = "measure_hook_reach"
    batch = "hook-reach"
    out = "hook_reach.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("where the double-storey a's hook ends -- its leftmost ink, "
                  "from the glyph's ink left and from the bowl's -- and the "
                  "direction of the face that cuts it")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return SettlingProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {label:26s} {klass:15s} {len(row)} reading(s)", flush=True)


PROBE = HookReach()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
