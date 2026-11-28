#!/usr/bin/env python3
"""Official probe: how much a curved stroke swells -- or thins -- at its free
end, on the population.

What this probe is for
----------------------
A serif face finishes the top of ``c``, the hook of ``a`` and ``f``, the arm
of ``r``, the tails of ``y`` and ``j`` and the matching ends of ``2``, ``3``
and ``5`` in a rounded swelling about a stem across -- a ball or a teardrop --
where the stroke behind it is half a stem; it lets the lower ends of ``c``
and ``e`` and the ends of ``6`` and ``9`` thin out instead.  A sans face does
neither: its ends are as wide as the stroke behind them.  The engine drew
every one of these as a flat cut (the serif renderer's own docstring names it
the largest gap between it and a serif face), and the teardrop was queued
on 2026-10-19.  These rows are the size a terminal swells
to, per site, so a genome can draw its class's.

What is read
------------
The glyph is filled and thinned to its skeleton (``tools/skeleton.py``).  The
site's free end is a skeleton end chosen by position alone -- the highest,
the lowest or the rightmost end of the glyph, per site -- and the skeleton is
walked from it for four lowercase stems.  At each ridge pixel the ink's
inscribed radius is the distance to the nearest background pixel.  The
**swell** is twice the largest radius within one stem of the end: the
diameter of the largest disc the terminal holds.  At a flat cut that is the
stroke's own width; at a ball it is the ball's.

The rows
--------
``<glyph>_<site>_terminal_swell_over_lc_stem``: the swell over the face's
lowercase stem.

Pre-registration
----------------
``METHOD`` is the pre-registration document; ``LANDED`` names every row,
``DOMAINS`` types them and ``EXPECTED`` is the reproduction guard's table over
the replication set (one medoid per style class, addressed by ROLE and never
by face name), filled from the first run of this code over that set.

    python tools/measure_terminal_swell.py --check   # reproduction guard
    python tools/measure_terminal_swell.py           # -> terminal_swell.json
"""
from __future__ import annotations

import math
import os
import sys
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import probe                                          # noqa: E402
import measure_wide as mw                             # noqa: E402
import skeleton                                       # noqa: E402

#: the raster's long side for this probe: a thin terminal stroke is about
#: two pixels across at the skeleton module's 300
SIZE = 400

_Pick = Callable[[List[Tuple[float, float]]], Tuple[float, float]]
_HIGHEST: _Pick = lambda ends: max(ends, key=lambda p: p[1])
_LOWEST: _Pick = lambda ends: min(ends, key=lambda p: p[1])
_RIGHTMOST: _Pick = lambda ends: max(ends, key=lambda p: p[0])

#: ``(character, glyph name, site, which end)``
SITES: Tuple[Tuple[str, str, str, _Pick], ...] = (
    ("c", "c", "upper", _HIGHEST), ("c", "c", "lower", _LOWEST),
    ("e", "e", "lower", _LOWEST),
    ("a", "a", "hook", _HIGHEST),
    ("r", "r", "arm", _RIGHTMOST),
    ("f", "f", "hook", _HIGHEST),
    ("y", "y", "tail", _LOWEST),
    ("j", "j", "tail", _LOWEST),
    ("2", "two", "upper", _HIGHEST),
    ("3", "three", "upper", _HIGHEST), ("3", "three", "lower", _LOWEST),
    ("5", "five", "lower", _LOWEST),
    ("6", "six", "upper", _HIGHEST),
    ("9", "nine", "lower", _LOWEST),
)

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry is measure_wide.WideProfile's; a face that does "
        "not draw the character, or states no lowercase stem, is absent from "
        "that character's rows."),
    "the end": (
        "the glyph rasterised at 400 pixels on its longer side (nonzero "
        "winding) and thinned to its skeleton (tools/skeleton.py); the site's "
        "end is the skeleton end that is highest, lowest or rightmost in the "
        "glyph, per site, chosen by position alone."),
    "the swell": (
        "the skeleton walked from that end for four lowercase stems, the "
        "ink's inscribed radius read at every ridge pixel as the distance to "
        "the nearest background pixel, and the swell twice the largest radius "
        "within one stem of the end -- the diameter of the largest disc the "
        "terminal holds.  A walk shorter than two and a half stems (the end "
        "meets a junction first) is no reading."),
    "the rows": (
        "`<glyph>_<site>_terminal_swell_over_lc_stem`: the swell over the "
        "face's lowercase stem."),
}

LANDED: Tuple[str, ...] = tuple(f"{glyph}_{site}_terminal_swell_over_lc_stem"
                                for _, glyph, site, _ in SITES)

DOMAINS: Dict[str, Dict[str, object]] = {
    f"{glyph}_{site}_terminal_swell_over_lc_stem": {
        "axis": "none", "cross_subject": False, "domain": "length", "space": "ink",
        "reference": "lowercase stem", "subject": glyph,
        "note": (f"the diameter of the largest disc the {glyph}'s {site} terminal "
                 f"holds within one stem of its free end, over the lowercase "
                 f"stem: a ball reads about a stem, a cut reads the stroke")}
    for _, glyph, site, _ in SITES
}

#: the reproduction guard's table, filled from the first run over the
#: replication set (see the module docstring).
EXPECTED: Dict[str, Dict[str, float]] = {'a_hook_terminal_swell_over_lc_stem': {'geometric-representative': 1.018,
                                        'grotesque-representative': 1.0047,
                                        'humanist-representative': 0.8141,
                                        'serif-representative': 1.1034},
 'c_lower_terminal_swell_over_lc_stem': {'geometric-representative': 0.9891,
                                         'grotesque-representative': 0.9726,
                                         'humanist-representative': 0.7636,
                                         'serif-representative': 0.6953},
 'c_upper_terminal_swell_over_lc_stem': {'geometric-representative': 0.9935,
                                         'grotesque-representative': 0.983,
                                         'humanist-representative': 0.7825,
                                         'serif-representative': 1.1119},
 'e_lower_terminal_swell_over_lc_stem': {'geometric-representative': 0.9829,
                                         'grotesque-representative': 0.9906,
                                         'humanist-representative': 0.7999,
                                         'serif-representative': 0.6198},
 'f_hook_terminal_swell_over_lc_stem': {'geometric-representative': 0.9693,
                                        'grotesque-representative': 0.9286,
                                        'humanist-representative': 0.8558,
                                        'serif-representative': 1.0707},
 'five_lower_terminal_swell_over_lc_stem': {'geometric-representative': 1.0038,
                                            'grotesque-representative': 1.021,
                                            'humanist-representative': 0.9083,
                                            'serif-representative': 1.1398},
 'j_tail_terminal_swell_over_lc_stem': {'geometric-representative': 1.0177,
                                        'grotesque-representative': 0.9923,
                                        'humanist-representative': 0.8843,
                                        'serif-representative': 1.1383},
 'nine_lower_terminal_swell_over_lc_stem': {'geometric-representative': 1.0728,
                                            'grotesque-representative': 1.0282,
                                            'humanist-representative': 0.7967,
                                            'serif-representative': 0.5672},
 'r_arm_terminal_swell_over_lc_stem': {'geometric-representative': 0.9489,
                                       'grotesque-representative': 0.9643,
                                       'humanist-representative': 0.9435,
                                       'serif-representative': 1.3339},
 'six_upper_terminal_swell_over_lc_stem': {'geometric-representative': 1.0728,
                                           'grotesque-representative': 1.0281,
                                           'humanist-representative': 0.8697,
                                           'serif-representative': 0.5663},
 'three_lower_terminal_swell_over_lc_stem': {'geometric-representative': 1.0115,
                                             'grotesque-representative': 1.0489,
                                             'humanist-representative': 0.9776,
                                             'serif-representative': 1.1249},
 'three_upper_terminal_swell_over_lc_stem': {'geometric-representative': 0.9508,
                                             'grotesque-representative': 0.9984,
                                             'humanist-representative': 0.9549,
                                             'serif-representative': 1.0734},
 'two_upper_terminal_swell_over_lc_stem': {'geometric-representative': 0.9818,
                                           'grotesque-representative': 1.0019,
                                           'humanist-representative': 0.9562,
                                           'serif-representative': 1.1713},
 'y_tail_terminal_swell_over_lc_stem': {'geometric-representative': 0.9915,
                                        'grotesque-representative': 0.919,
                                        'humanist-representative': 0.9015,
                                        'serif-representative': 1.1524}}


def swell(geom, stem: float, pick: _Pick) -> Optional[float]:
    """One site's swell over the stem, or ``None`` (METHOD)."""
    img = skeleton.raster(geom, SIZE)
    x0, y0, x1, y1 = geom.bounds
    scale = (SIZE - 8) / max(x1 - x0, y1 - y0)
    skel = skeleton.thin(img)
    ends, _ = skeleton.topology(skel)
    if len(ends) == 0:
        return None
    rows, cols = img.shape
    end_x, end_y = pick([(float(c), float(rows - r)) for r, c in ends])
    start = (int(round(rows - end_y)), int(round(end_x)))
    background = ~img
    edge = background & (np.roll(img, 1, 0) | np.roll(img, -1, 0)
                         | np.roll(img, 1, 1) | np.roll(img, -1, 1))
    boundary = np.argwhere(edge)
    stem_px = stem * scale
    path = [start]
    seen = {start}
    here = start
    while len(path) < 4.0 * stem_px:
        steps = [(here[0] + dr, here[1] + dc)
                 for dr in (-1, 0, 1) for dc in (-1, 0, 1) if dr or dc]
        steps = [p for p in steps if 0 <= p[0] < rows and 0 <= p[1] < cols
                 and skel[p] and p not in seen]
        if not steps:
            break
        steps.sort(key=lambda p: abs(p[0] - here[0]) + abs(p[1] - here[1]))
        here = steps[0]
        seen.add(here)
        path.append(here)
    if len(path) < 2.5 * stem_px:
        return None
    best = 0.0
    for index, (r, c) in enumerate(path):
        if index / stem_px > 1.0:
            break
        radius = math.sqrt(float(((boundary[:, 0] - r) ** 2
                                  + (boundary[:, 1] - c) ** 2).min()))
        best = max(best, radius)
    return 2.0 * best / scale / stem


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    stem = profile.lc_stem
    if not stem:
        return out
    for char, glyph, site, pick in SITES:
        geom = profile.g(char)
        if geom is None or geom.bounds is None:
            continue
        try:
            value = swell(geom, stem, pick)
        except ValueError:
            value = None
        if value is not None and math.isfinite(value):
            out[f"{glyph}_{site}_terminal_swell_over_lc_stem"] = round(value, 6)
    return out


class TerminalSwell(probe.Probe):
    """How much a curved stroke swells or thins at its free end."""

    module = "measure_terminal_swell"
    batch = "terminal-swell"
    out = "terminal_swell.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("how wide a curved stroke is at its free end -- a ball, a cut "
                  "or a thinning -- at fourteen terminal sites of c e a r f y j "
                  "2 3 5 6 9, in lowercase stems")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {label:26s} {klass:15s} {len(row)} reading(s)", flush=True)


PROBE = TerminalSwell()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
