#!/usr/bin/env python3
"""Official probe: how far the S's and s's upper half stands over its lower.

What this probe is for
----------------------
An s or an S stands upright when its two halves are stacked: the upper
bowl's ink, from its side on the left to its terminal on the right, is
centred over the lower bowl's, from its terminal on the left to its side on
the right.  Shifted right, the letter leans forward; shifted left, it leans
back.  Nothing measured that.  The ledger reads where the upper side's ink
stops (``s_upper_bowl_inboard_over_ink_width``), the spine's direction at its
middle (``s_spine_centreline_angle_deg``) and the bowls' fullness, each of
which a lean moves only in part, and a construction can honour all of them at
one weight and lean at another.

The reading is the offset between the two halves' ink extents, over the ink
width.  Of the candidate readings it is the one that sees the letter as two
stacked bowls and nothing else: the tilt of the line through the halves' ink
centroids also carries the spine's own mass and the inflection's height (it
reads -10 to -13.6 degrees on every class, the spine's back-lean, and moves
by a whole class spread with the inflection alone), and the spine's slope is
already its own row.  Where the lower bowl's side is the glyph's ink right,
as it is on every face of the population's sans classes, the offset is minus
the mean of how far each terminal stands inside the opposite bowl's extreme.

Those two insets are rows of their own, read off the same halves: how far
the upper terminal's ink stands inside the lower bowl's right extreme, and
the lower terminal's inside the upper bowl's left.  They are the quantities a
construction places its terminals by; the offset is what they leave.

Pre-registration
----------------
``METHOD`` is the pre-registration document, fixed before the first official
run.  ``EXPECTED`` is the reproduction guard's table over the replication set
(one medoid per style class, addressed by ROLE), filled from the first run.

    python tools/measure_spine_lean.py --check   # reproduction guard
    python tools/measure_spine_lean.py           # -> spine_lean.json
"""
from __future__ import annotations

import math
import os
import sys
from typing import Dict, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import probe                                          # noqa: E402
from measure_settling import SettlingProfile          # noqa: E402

METHOD: Dict[str, str] = {
    "conventions": (
        "Geometry is measure_settling.SettlingProfile's always-simplified "
        "outline (`cg`), read by nonzero-winding horizontal scanlines.  The "
        "box is the outline's ink box; the width is its ink width."),
    "the halves": (
        "400 scanlines spaced evenly over the ink height, each at the middle "
        "of its band.  A scanline above the ink box's mid-height belongs to "
        "the upper half, one below to the lower.  A half's extent is the "
        "leftmost and the rightmost ink of its scanlines."),
    "the rows": (
        "`s_halves_offset_over_ink_width` and "
        "`S_halves_offset_over_ink_width`: the middle of the upper half's "
        "extent less the middle of the lower half's, over the ink width.  "
        "Positive when the upper half stands to the right (the letter leans "
        "forward), negative when it stands to the left (it leans back)."),
    "the terminal insets": (
        "Added after the first run, on the same halves.  "
        "`s_upper_terminal_inset_over_ink_width` and "
        "`S_upper_terminal_inset_over_ink_width`: the lower half's rightmost "
        "ink less the upper half's, over the ink width -- how far the upper "
        "terminal stands inside the lower bowl's right extreme.  "
        "`s_lower_terminal_inset_over_ink_width` and "
        "`S_lower_terminal_inset_over_ink_width`: the lower half's leftmost "
        "ink less the upper half's -- how far the lower terminal stands "
        "inside the upper bowl's left extreme, negative where it stands "
        "outside it.  The offset is minus their mean where the lower bowl's "
        "side is the ink right."),
    "the decision rule": (
        "Fixed before the first run.  A build holds its lean when its own "
        "reading, by this instrument, lies within its class's standard "
        "deviation of the class mean, at the style's own values and as its "
        "dials turn."),
}

LANDED: Tuple[str, ...] = (
    "S_halves_offset_over_ink_width",
    "S_lower_terminal_inset_over_ink_width",
    "S_upper_terminal_inset_over_ink_width",
    "s_halves_offset_over_ink_width",
    "s_lower_terminal_inset_over_ink_width",
    "s_upper_terminal_inset_over_ink_width",
)

#: each row's note, by the part of its name after the letter
NOTES: Dict[str, str] = {
    "halves_offset_over_ink_width": (
        "the middle of the upper half's ink extent less the lower half's, "
        "over the ink width; positive leans forward"),
    "upper_terminal_inset_over_ink_width": (
        "the lower half's rightmost ink less the upper half's, over the ink "
        "width: how far the upper terminal stands inside the lower bowl's "
        "right extreme"),
    "lower_terminal_inset_over_ink_width": (
        "the lower half's leftmost ink less the upper half's, over the ink "
        "width: how far the lower terminal stands inside the upper bowl's "
        "left extreme, negative outside it"),
}

DOMAINS: Dict[str, Dict[str, object]] = {
    measure: {"axis": "h", "cross_subject": False, "domain": "h-offset",
              "space": "ink", "reference": "own ink width",
              "subject": measure[0], "note": NOTES[measure[2:]]}
    for measure in LANDED
}

#: the reproduction guard's table, filled from the first run over the
#: replication set (see the module docstring); the terminal insets' from
#: the run that added them.
EXPECTED: Dict[str, Dict[str, float]] = {
    'S_halves_offset_over_ink_width': {'geometric-representative': 0.0027,
                                       'grotesque-representative': 0.01,
                                       'humanist-representative': 0.015,
                                       'serif-representative': -0.0242},
    'S_lower_terminal_inset_over_ink_width': {
        'geometric-representative': -0.0365,
        'grotesque-representative': -0.0386,
        'humanist-representative': -0.0646,
        'serif-representative': -0.0284},
    'S_upper_terminal_inset_over_ink_width': {
        'geometric-representative': 0.031,
        'grotesque-representative': 0.0186,
        'humanist-representative': 0.0346,
        'serif-representative': 0.0768},
    's_halves_offset_over_ink_width': {'geometric-representative': -0.0037,
                                       'grotesque-representative': 0.007,
                                       'humanist-representative': 0.0061,
                                       'serif-representative': -0.031},
    's_lower_terminal_inset_over_ink_width': {
        'geometric-representative': -0.0308,
        'grotesque-representative': -0.0386,
        'humanist-representative': -0.0365,
        'serif-representative': -0.0134},
    's_upper_terminal_inset_over_ink_width': {
        'geometric-representative': 0.0382,
        'grotesque-representative': 0.0247,
        'humanist-representative': 0.0243,
        'serif-representative': 0.0753}}

#: scanlines over the ink height
ROWS = 400


def halves(g) -> Optional[Tuple[float, Tuple[float, float],
                                Tuple[float, float]]]:
    """``(ink width, upper extent, lower extent)`` (METHOD), or ``None``."""
    x0, y0, x1, y1 = g.bounds
    width, height = x1 - x0, y1 - y0
    if width <= 0 or height <= 0:
        return None
    mid = 0.5 * (y0 + y1)
    upper = [math.inf, -math.inf]
    lower = [math.inf, -math.inf]
    for i in range(ROWS):
        y = y0 + (i + 0.5) * height / ROWS
        runs = g.h_runs(y)
        if not runs:
            continue
        half = upper if y > mid else lower
        half[0] = min(half[0], min(a for a, _ in runs))
        half[1] = max(half[1], max(b for _, b in runs))
    if not all(map(math.isfinite, upper + lower)):
        return None
    return width, (upper[0], upper[1]), (lower[0], lower[1])


def halves_offset(g) -> Optional[float]:
    """The halves' offset over the ink width (METHOD), or ``None``."""
    read = halves(g)
    if read is None:
        return None
    width, upper, lower = read
    return (0.5 * (upper[0] + upper[1]) - 0.5 * (lower[0] + lower[1])) / width


def readings(g) -> Dict[str, float]:
    """The three readings of one letter, keyed by the part of the row's name
    after the letter (METHOD)."""
    read = halves(g)
    if read is None:
        return {}
    width, upper, lower = read
    return {
        "halves_offset_over_ink_width":
            (0.5 * (upper[0] + upper[1]) - 0.5 * (lower[0] + lower[1]))
            / width,
        "upper_terminal_inset_over_ink_width": (lower[1] - upper[1]) / width,
        "lower_terminal_inset_over_ink_width": (lower[0] - upper[0]) / width,
    }


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    for ch in ("S", "s"):
        g = profile.cg(ch)
        if g is None or g.bounds is None:
            continue
        for name, value in readings(g).items():
            if math.isfinite(value):
                out[f"{ch}_{name}"] = round(float(value), 4)
    return out


class SpineLean(probe.Probe):
    """How far the S's and s's upper half stands over its lower."""

    module = "measure_spine_lean"
    batch = "spine-lean"
    out = "spine_lean.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("the offset between the S's and s's upper and lower "
                  "halves' ink extents, over the ink width: the letter's "
                  "lean")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return SettlingProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {klass:15s} {len(row)} reading(s)", flush=True)


PROBE = SpineLean()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
