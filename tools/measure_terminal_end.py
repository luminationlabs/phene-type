#!/usr/bin/env python3
"""Official probe: where an open digit's free stroke ends -- the centre of its cut.

What this probe is for
----------------------
The six's head, the nine's tail, the five's tail and the three's two arcs
end free, and the corpus places each free end with a node.  The node is a CENTRELINE
point: the stroke's end, which is the middle of the face that cuts it.  Its
rows did not read that.  The six's h read the middle of the horizontal ink
run at the cut's height (``six_aperture_centre_over_ink_width``), which on a
head that runs out on a diagonal -- what the humanist class draws -- crosses
the stroke obliquely and stands far left of the end (class mean 0.716 against
a tip at 0.884); the nine's h read the same kind of run
(``nine_lower_terminal_shear_h_over_ink_width``); and both heights are SEEDS,
because their own locators read bimodally.  Placed at those numbers the
humanist's six folded its head into a claw and the dial was held at a
hand-solved value.  This probe reads the end itself: the face that ends the
stroke, found from the ink's own extreme, and its middle.

Pre-registration
----------------
``METHOD`` is the pre-registration document, fixed before the first official
run.  ``EXPECTED`` is the reproduction guard's table over the replication set
(one medoid per style class, addressed by ROLE), filled from the first run.

    python tools/measure_terminal_end.py --check   # reproduction guard
    python tools/measure_terminal_end.py           # -> terminal_end.json
"""
from __future__ import annotations

import math
import os
import sys
from typing import Dict, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import probe                                          # noqa: E402
from measure_hook_reach import _inside, stroke_direction   # noqa: E402
from measure_settling import SettlingProfile          # noqa: E402

METHOD: Dict[str, str] = {
    "conventions": (
        "Geometry is measure_settling.SettlingProfile's always-simplified "
        "outline (`cg`), read as exact scanlines of the flattened outline.  "
        "h is over the glyph's ink width from its ink left; v is over the cap "
        "height from the baseline (the digits' frame); lengths are in the "
        "face's lowercase stems, as in the hook-reach probe whose two "
        "instruments this one imports."),
    "the tip": (
        "The ink extreme of the free stroke, inside a band that holds only "
        "that stroke: the six's head is the rightmost ink over the top 35 % "
        "of the ink box, the nine's tail the leftmost over the bottom 35 % "
        "(the loops stand inside 0.39-0.62 of the cap height on the "
        "population).  Where the extreme holds over several heights the "
        "first one found scanning from the band's inner edge is taken, which "
        "on a vertical end is its cut's corner."),
    "the three's ends": (
        "Added 2026-12-02, before the first run over the three, by the same "
        "rule: the three's upper arc ends free at the leftmost ink over the "
        "top 35 % of the ink box, and its lower arc at the leftmost ink over "
        "the bottom 35 % (the waist, where the two bowls meet, stands inside "
        "0.50-0.64 of the ink height on the population).  The upper band is "
        "scanned upward from its lower edge and the lower band downward from "
        "its upper edge, the band's inner edge as above.  The face, the end "
        "and the lining-figure guard are unchanged."),
    "the face": (
        "The stroke's direction arriving at the tip is the hook-reach "
        "probe's: between the middles of the chords where circles of 1.5 and "
        "0.75 stems round the tip cross the stroke.  The face is every "
        "outline segment whose middle lies within one stem of the tip, "
        "weighted by its length times the positive part of its outward "
        "normal's component along that direction.  The END is the weighted "
        "centroid of those segments' middles -- the middle of the cut, where "
        "the centreline stops.  A face whose weighted length is under a "
        "third of a stem is no reading (the band caught the side of a stroke "
        "running on past it, not its end)."),
    "the rows": (
        "`six_head_end_h_over_ink_width`, `six_head_end_v_over_cap_height`, "
        "`nine_tail_end_h_over_ink_width`, `nine_tail_end_v_over_cap_height`, "
        "`five_tail_end_h_over_ink_width`, `five_tail_end_v_over_cap_height`, "
        "`three_upper_end_h_over_ink_width`, `three_upper_end_v_over_cap_height`, "
        "`three_lower_end_h_over_ink_width`, `three_lower_end_v_over_cap_height`: "
        "the end's two coordinates in the frame the corpus places the node "
        "in, the centreline domain."),
    "the decision rule": (
        "Fixed before the first run.  These are placement rows: a build "
        "honours one when its own reading, by this instrument, lies within "
        "its class's standard deviation of the class mean."),
}

LANDED: Tuple[str, ...] = (
    "six_head_end_h_over_ink_width",
    "six_head_end_v_over_cap_height",
    "nine_tail_end_h_over_ink_width",
    "nine_tail_end_v_over_cap_height",
    "five_tail_end_h_over_ink_width",
    "five_tail_end_v_over_cap_height",
    "three_upper_end_h_over_ink_width",
    "three_upper_end_v_over_cap_height",
    "three_lower_end_h_over_ink_width",
    "three_lower_end_v_over_cap_height",
)

_NOTES = {
    "six_head_end_h_over_ink_width": (
        "six", "h", "ink width", "the middle of the six's head's cut"),
    "six_head_end_v_over_cap_height": (
        "six", "v", "cap height", "the middle of the six's head's cut"),
    "nine_tail_end_h_over_ink_width": (
        "nine", "h", "ink width", "the middle of the nine's tail's cut"),
    "nine_tail_end_v_over_cap_height": (
        "nine", "v", "cap height", "the middle of the nine's tail's cut"),
    "five_tail_end_h_over_ink_width": (
        "five", "h", "ink width", "the middle of the five's tail's cut"),
    "five_tail_end_v_over_cap_height": (
        "five", "v", "cap height", "the middle of the five's tail's cut"),
    "three_upper_end_h_over_ink_width": (
        "three", "h", "ink width", "the middle of the three's upper arc's cut"),
    "three_upper_end_v_over_cap_height": (
        "three", "v", "cap height", "the middle of the three's upper arc's cut"),
    "three_lower_end_h_over_ink_width": (
        "three", "h", "ink width", "the middle of the three's lower arc's cut"),
    "three_lower_end_v_over_cap_height": (
        "three", "v", "cap height", "the middle of the three's lower arc's cut"),
}

DOMAINS: Dict[str, Dict[str, object]] = {
    measure: {"axis": axis, "cross_subject": False, "domain": "length",
              "space": "centreline", "reference": ref, "subject": subject,
              "note": note}
    for measure, (subject, axis, ref, note) in _NOTES.items()
}

#: the reproduction guard's table, filled from the first run over the
#: replication set (see the module docstring).
EXPECTED: Dict[str, Dict[str, float]] = {'five_tail_end_h_over_ink_width': {'geometric-representative': 0.0663,
                                        'grotesque-representative': 0.0699,
                                        'humanist-representative': 0.0498,
                                        'serif-representative': 0.0602},
     'five_tail_end_v_over_cap_height': {'geometric-representative': 0.2382,
                                         'grotesque-representative': 0.2374,
                                         'humanist-representative': 0.121,
                                         'serif-representative': 0.2066},
     'nine_tail_end_h_over_ink_width': {'geometric-representative': 0.1096,
                                        'grotesque-representative': 0.0824,
                                        'humanist-representative': 0.2652,
                                        'serif-representative': 0.1275},
     'nine_tail_end_v_over_cap_height': {'geometric-representative': 0.219,
                                         'grotesque-representative': 0.2406,
                                         'humanist-representative': 0.0,
                                         'serif-representative': 0.0064},
     'six_head_end_h_over_ink_width': {'geometric-representative': 0.8916,
                                       'grotesque-representative': 0.9184,
                                       'humanist-representative': 0.7267,
                                       'serif-representative': 0.8957},
     'six_head_end_v_over_cap_height': {'geometric-representative': 0.7815,
                                        'grotesque-representative': 0.7622,
                                        'humanist-representative': 1.0,
                                        'serif-representative': 0.9606},
     'three_lower_end_h_over_ink_width': {'geometric-representative': 0.0621,
                                          'grotesque-representative': 0.0692,
                                          'humanist-representative': 0.0658,
                                          'serif-representative': 0.0619},
     'three_lower_end_v_over_cap_height': {'geometric-representative': 0.2512,
                                           'grotesque-representative': 0.2377,
                                           'humanist-representative': 0.2536,
                                           'serif-representative': 0.208},
     'three_upper_end_h_over_ink_width': {'geometric-representative': 0.0998,
                                          'grotesque-representative': 0.0977,
                                          'humanist-representative': 0.1095,
                                          'serif-representative': 0.1063},
     'three_upper_end_v_over_cap_height': {'geometric-representative': 0.7726,
                                           'grotesque-representative': 0.7624,
                                           'humanist-representative': 0.7346,
                                           'serif-representative': 0.7659}}

#: the band that holds only the free stroke, as a share of the ink height
BAND = 0.35
#: the face's radius and its least weighted length, in stems
FACE_R, FACE_MIN = 1.0, 1.0 / 3.0
#: how far below the baseline, over the cap height, a digit's ink reaches
#: before it is a descending (old-style) figure (METHOD, "lining figures")
DESCENT = 0.10


def tip(g, side: str, band: Optional[str] = None
        ) -> Optional[Tuple[float, float]]:
    """The free stroke's ink extreme (METHOD, "the tip").

    ``band`` is ``"top"`` or ``"bottom"``; by default the right side reads
    the top band and the left side the bottom one (the six and the nine).
    """
    x0, y0, x1, y1 = g.bounds
    h = y1 - y0
    if band is None:
        band = "top" if side == "right" else "bottom"
    if band == "top":
        lo, hi = y1 - BAND * h, y1
    else:
        lo, hi = y0, y0 + BAND * h
    steps = 120
    best = None
    for k in range(steps + 1):
        # scanned from the band's inner edge outward
        y = (lo + (hi - lo) * k / steps if band == "top"
             else hi - (hi - lo) * k / steps)
        runs = g.h_runs(y)
        if not runs:
            continue
        x = runs[-1][1] if side == "right" else runs[0][0]
        if best is None or (x > best[0] + 1e-9 if side == "right"
                            else x < best[0] - 1e-9):
            best = (x, y)
    return best


def end_of(g, at: Tuple[float, float], stem: float
           ) -> Optional[Tuple[float, float]]:
    """The middle of the cut face at the tip ``at`` (METHOD, "the face")."""
    u = stroke_direction(g, at, stem)
    if u is None:
        return None
    tx, ty = at
    eps = 0.01 * stem
    sx = sy = total = 0.0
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
            nx, ny = dy / length, -dx / length
            if _inside(g, xm + eps * nx, ym + eps * ny):
                nx, ny = -nx, -ny
            wgt = length * max(0.0, nx * u[0] + ny * u[1])
            if wgt <= 0.0:
                continue
            sx += wgt * xm
            sy += wgt * ym
            total += wgt
    if total < FACE_MIN * stem:
        return None
    return sx / total, sy / total


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    stem, cap = profile.lc_stem, profile.cap
    if not (stem and cap):
        return out

    def put(key, value):
        if value is not None and math.isfinite(value):
            out[key] = round(float(value), 6)

    for ch, key, side, band in (("6", "six_head", "right", "top"),
                                ("9", "nine_tail", "left", "bottom"),
                                ("5", "five_tail", "left", "bottom"),
                                ("3", "three_upper", "left", "top"),
                                ("3", "three_lower", "left", "bottom")):
        g = profile.cg(ch)
        if g is None or g.bounds is None:
            continue
        if g.bounds[1] < -DESCENT * cap:
            continue                    # an old-style figure: no reading
        at = tip(g, side, band)
        if at is None:
            continue
        end = end_of(g, at, stem)
        if end is None:
            continue
        x0, _, x1, _ = g.bounds
        put(f"{key}_end_h_over_ink_width", (end[0] - x0) / (x1 - x0))
        put(f"{key}_end_v_over_cap_height", end[1] / cap)
    return out


class TerminalEnd(probe.Probe):
    """Where an open digit's free stroke ends: the middle of its cut."""

    module = "measure_terminal_end"
    batch = "terminal-end"
    out = "terminal_end.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("where the six's head, the nine's and five's tails and the three's "
                  "two arcs end -- the middle "
                  "of the face that cuts each, found from the stroke's ink "
                  "extreme -- in the frame the corpus places the end in")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return SettlingProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {klass:15s} {len(row)} reading(s)", flush=True)


PROBE = TerminalEnd()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
