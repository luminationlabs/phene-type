#!/usr/bin/env python3
"""Official probe: the ink where a bowl branches from its stem, on the population.

What this probe is for
----------------------
TEST-PLAN section b gates every junction of our builds on the density of a
square window 1.5 lowercase stems on a side, centred on the node, over the
same window on the through-stroke far from any node; a ``branch`` passes
between 0.95 and 1.25.  The a's bowl leaves its stem at the top at 0.9498
under the measured bowl exponent (2026-09-24), two ten-thousandths under a
floor that was read on the population's n and h, and the question that
number asks is not "is a wrong" but "what does the population draw where a
BOWL branches from a stem".  ``tools/measure_ampersand.py`` answered the
same question for the ampersand's shallow join with the evaluator's own
window read on the reference faces; this probe reads it where a round
bowl springs from a straight stem -- b d p q at both ends of the bowl, a at
its top -- so the branch band's floor at those sites can be a measured
number and not a rule borrowed from the arches.

Where the node is
-----------------
The branch is located on the SKELETON, exactly as ``tools/measure_branch.py``
locates b's attachment band: the glyph thinned to a one-pixel ridge and its
meetings read by crossing number, the meetings between the baseline and the
x-height being the bowl's.  Nothing here reads a boundary for a node.

Pre-registration
----------------
``METHOD`` is the pre-registration document, written before the official
run; ``LANDED`` names every row, ``DOMAINS`` types them and ``EXPECTED`` is
the reproduction guard's table over the replication set (one medoid per
style class, addressed by ROLE and never by face name), filled from the
first run of this code over that set.

    python tools/measure_bowl_density.py --check   # reproduction guard
    python tools/measure_bowl_density.py           # -> bowl_density.json

The rows reach ``verdicts.json`` through ``tools/regenerate_evidence.py``.
"""
from __future__ import annotations

import os
import sys
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import probe                                          # noqa: E402
import measure_wide as mw                             # noqa: E402
import skeleton                                       # noqa: E402
from measure_asterisk import _coverage, WINDOW_STEMS  # noqa: E402  section b's own window

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry is measure_wide.WideProfile's: the ink bounding "
        "box comes from the ORIGINAL outline and the filled shape is the "
        "nonzero-winding one every other instrument reads.  A face that "
        "does not draw the letter, draws it with an empty outline, or "
        "states no lowercase stem, is absent from that letter's rows."),
    "the node": (
        "tools/skeleton.py, as tools/measure_branch.py reads it: the glyph "
        "thinned to a one-pixel ridge, its meetings read by crossing "
        "number, converted to font units against the ink box.  A meeting at "
        "or above the x-height is a terminal's own (a serif, an ascender's "
        "cut), one at or below the baseline is the foot's; what remains "
        "between the two metric lines is the bowl's.  b, d, p and q "
        "contribute when exactly TWO remain -- the bowl branching from the "
        "stem at its top and at its foot -- and a when exactly two remain "
        "as well, its bowl's top being the upper one; a face reading one "
        "or three cannot say which meeting is which and is absent."),
    "the window": (
        "TEST-PLAN section b's: a square 1.5 lowercase stems on a side, "
        "centred on the meeting, its mean ink coverage read over 64 "
        "scanlines by measure_asterisk's reader.  The denominator is the "
        "same window on the STEM, centred on the stem's own ink run at the "
        "height farthest from every node the stem carries -- its two ends "
        "(the ink box's top and bottom on the stem's side) and the bowl's "
        "meetings -- which is the evaluator's own rule for the "
        "through-stroke's reference point.  A face whose stem run at that "
        "height does not contain the meeting's x, or whose reference window "
        "reaches past the ink box, is absent from the row: the denominator "
        "would not be the stem."),
    "the rows": (
        "`<letter>_bowl_top_density_ratio` and `_foot_` for b d p q, "
        "`a_bowl_top_density_ratio` for a: the window at the meeting over "
        "the window on the stem.  Evidence rows: a band is moved by a "
        "rule, and the rule that would read these into the branch band's "
        "floor is the same question the ampersand's join put to the owner."),
}

LETTERS: Tuple[str, ...] = ("a", "b", "d", "p", "q")

LANDED: Tuple[str, ...] = tuple(
    f"{letter}_bowl_{end}_density_ratio"
    for letter in LETTERS for end in (("top",) if letter == "a" else ("top", "foot")))

DOMAINS: Dict[str, Dict[str, object]] = {
    name: {"axis": "none", "cross_subject": False, "domain": "ratio",
           "note": (f"TEST-PLAN section b's junction density where {name[0]}'s "
                    f"bowl branches from its stem at its {name.split('_')[2]}, "
                    "read on the reference face with the evaluator's own "
                    "1.5-stem window centred on the skeleton's meeting, over "
                    "the same window on the stem at its point farthest from "
                    "any node"),
           "reference": "the same window on the stem, farthest from any node",
           "space": "ink", "subject": name[0]}
    for name in LANDED
}

#: the reproduction guard's table, filled from the first run over the
#: replication set (see the module docstring).  The SERIF medoid carries no
#: cell for b, d and p: its bowl foot runs into the stem's own foot, so it
#: reads one meeting and METHOD's subset rule excludes it, as it does in
#: tools/measure_branch.py.
EXPECTED: Dict[str, Dict[str, float]] = {'a_bowl_top_density_ratio': {'geometric-representative': 1.351347,
                              'grotesque-representative': 1.142941,
                              'humanist-representative': 1.106552,
                              'serif-representative': 1.077786},
 'b_bowl_foot_density_ratio': {'geometric-representative': 1.313501,
                               'grotesque-representative': 1.252362,
                               'humanist-representative': 1.129791},
 'b_bowl_top_density_ratio': {'geometric-representative': 1.317176,
                              'grotesque-representative': 1.257546,
                              'humanist-representative': 1.154588},
 'd_bowl_foot_density_ratio': {'geometric-representative': 1.35052,
                               'grotesque-representative': 1.276838,
                               'humanist-representative': 1.147524},
 'd_bowl_top_density_ratio': {'geometric-representative': 1.338087,
                              'grotesque-representative': 1.284214,
                              'humanist-representative': 1.177298},
 'p_bowl_foot_density_ratio': {'geometric-representative': 1.32111,
                               'grotesque-representative': 1.267428,
                               'humanist-representative': 1.152507},
 'p_bowl_top_density_ratio': {'geometric-representative': 1.315848,
                              'grotesque-representative': 1.25748,
                              'humanist-representative': 1.13061},
 'q_bowl_foot_density_ratio': {'geometric-representative': 1.352028,
                               'grotesque-representative': 1.281076,
                               'humanist-representative': 1.173753,
                               'serif-representative': 1.099175},
 'q_bowl_top_density_ratio': {'geometric-representative': 1.336268,
                              'grotesque-representative': 1.269835,
                              'humanist-representative': 1.155914,
                              'serif-representative': 1.106293}}


def _meetings(profile, letter: str) -> Optional[Tuple[object, List[Tuple[float, float]]]]:
    """The bowl's meetings on the stem, in font units, sorted by height."""
    gg = profile.g(letter)
    if gg is None or gg.bounds is None or not profile.xh or not profile.lc_stem:
        return None
    x0, y0, x1, y1 = gg.bounds
    width, height = x1 - x0, y1 - y0
    if width <= 0 or height <= 0:
        return None
    points = sorted(((x0 + h * width, y0 + v * height)
                     for h, v in skeleton.read(gg)["meetings"]), key=lambda p: p[1])
    return gg, [(x, y) for x, y in points if 0.0 < y < profile.xh]


def _stem_reference(gg, meetings: List[Tuple[float, float]], mx: float,
                    side: float) -> Optional[Tuple[float, float]]:
    """The stem's own window centre farthest from every node (METHOD, "the window")."""
    x0, y0, x1, y1 = gg.bounds
    nodes = sorted([y0, y1] + [y for _, y in meetings])
    best: Optional[Tuple[float, float]] = None
    for a, b in zip(nodes, nodes[1:]):
        mid = 0.5 * (a + b)
        clear = 0.5 * (b - a)
        if best is None or clear > best[0]:
            best = (clear, mid)
    if best is None:
        return None
    cy = best[1]
    if cy - side / 2.0 < y0 or cy + side / 2.0 > y1:
        return None
    runs = [r for r in gg.h_runs(cy) if r[0] <= mx <= r[1]]
    if len(runs) != 1:
        return None
    return (0.5 * (runs[0][0] + runs[0][1]), cy)


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    for letter in LETTERS:
        found = _meetings(profile, letter)
        if found is None:
            continue
        gg, meetings = found
        if len(meetings) != 2:
            continue
        side = WINDOW_STEMS * profile.lc_stem
        ends = {"top": meetings[1]} if letter == "a" else {"foot": meetings[0], "top": meetings[1]}
        for end, (mx, my) in ends.items():
            reference = _stem_reference(gg, meetings, mx, side)
            if reference is None:
                continue
            denominator = _coverage(gg, reference[0], reference[1], side)
            if denominator <= 0.0:
                continue
            out[f"{letter}_bowl_{end}_density_ratio"] = round(
                _coverage(gg, mx, my, side) / denominator, 6)
    return out


class BowlDensity(probe.Probe):
    """Section b's junction density where a bowl branches from its stem."""

    module = "measure_bowl_density"
    batch = "bowl-density"
    out = "bowl_density.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("TEST-PLAN section b's junction density read on the population "
                  "where a bowl branches from its stem, the node located on "
                  "the skeleton: a b d p q")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {label:26s} {klass:10s} {len(row)} reading(s)", flush=True)


PROBE = BowlDensity()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
