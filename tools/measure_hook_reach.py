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
    "the decision rule": (
        "Fixed before the first run.  The reach is a placement row: a build "
        "honours it when its own reading, by this instrument, lies within "
        "its class's standard deviation of the class mean.  The cut rows are "
        "evidence: a genome's cut moves on them only where the class's "
        "spread is narrower than the difference from ours."),
}

LANDED: Tuple[str, ...] = (
    "a_hook_tip_inset_over_ink_width",
    "a_hook_cut_face_deg",
    "a_hook_cut_tilt_deg",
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
}

DOMAINS: Dict[str, Dict[str, object]] = {
    measure: {"axis": "h" if kind == "width" else "none",
              "cross_subject": False,
              "domain": "length" if kind == "width" else "angle",
              "space": "ink", "reference": ref, "subject": "a", "note": note}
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
                                        'serif-representative': 0.0249}}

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


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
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
