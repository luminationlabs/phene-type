#!/usr/bin/env python3
"""Official probe: section b's junction density on the population at the sites
our builds are pinned out of band -- a crossing and a vertex each way.

What this probe is for
----------------------
TEST-PLAN section b gates every junction of our builds on the density of a
square window 1.5 lowercase stems on a side, centred on the node, over the
same window on the through-stroke far from any node, with a band per
junction KIND: a ``cross`` passes between 0.95 and 1.385, a ``vertex``
between 0.80 and 1.40.  Five sites have been pinned OUT of those bands
since their characters landed (tests/test_grotesque.py's
``B_OUT_OF_BAND_PENDING_OWNER``): the plus's crossing at 1.44, the angle
brackets' vertices at 0.78 and the braces' cusps at 0.77.  The bands were
read on three faces at the x's crossing and the e's corner, and the
question each pin asks is what the population draws at ITS site.  This
probe reads the window on the 72 faces at those sites, located as the
population is always located here -- on the skeleton where strokes meet,
on the ink's own extreme where they end together -- so each pin can be
weighed against the population's reading at the same place, the way the
bowls' branches were (``tools/measure_bowl_density.py``).

Where each site is
------------------
* ``x`` and ``plus``: the ONE meeting of the glyph's skeleton (crossing
  number 3 or more; the strokes cross once).  A face whose skeleton
  carries any other count is absent from that row.
* ``less`` and ``greater``: the glyph's ridge at its own leftmost and
  rightmost ink extreme -- the vertex is where the two arms end together,
  and it is the ink's extreme by construction.  ``braceleft`` and
  ``braceright``: the same, their cusp being their extreme.
* the reference: the ridge point farthest from every node the glyph
  carries -- its free ends, its meetings and the site -- which is the
  evaluator's rule for the through-stroke's reference point, read on the
  skeleton instead of a declared edge.

Pre-registration
----------------
``METHOD`` is the pre-registration document, written before the official
run; ``LANDED`` names every row, ``DOMAINS`` types them and ``EXPECTED`` is
the reproduction guard's table over the replication set (one medoid per
style class, addressed by ROLE and never by face name), filled from the
first run of this code over that set.

    python tools/measure_junction_sites.py --check   # reproduction guard
    python tools/measure_junction_sites.py           # -> junction_sites.json

The rows reach ``verdicts.json`` through ``tools/regenerate_evidence.py``.
"""
from __future__ import annotations

import math
import os
import sys
from typing import Dict, List, Optional, Tuple

import numpy as np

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
        "does not draw the character, draws it with an empty outline, or "
        "states no lowercase stem, is absent from that character's row."),
    "the crossing": (
        "tools/skeleton.py: the glyph thinned to a one-pixel ridge, its "
        "meetings read by crossing number and clustered within 15 pixels.  "
        "x and plus contribute when the ridge carries exactly ONE meeting "
        "-- the two strokes crossing once -- and the window is centred on "
        "it, converted to font units against the ink box.  A face reading "
        "none (strokes that do not touch) or more than one (a crossing "
        "drawn as two offset meetings, an x with a serif's own branch) is "
        "absent from the row."),
    "the vertex": (
        "the angle brackets and the braces contribute wherever they draw: "
        "the site is the ridge pixel nearest the ink's own extreme on the "
        "side the vertex faces -- leftmost for less and braceleft, "
        "rightmost for greater and braceright -- since two arms that end "
        "together end at the ink's extreme by construction.  The window is "
        "centred on that ridge point."),
    "the window": (
        "TEST-PLAN section b's: a square 1.5 lowercase stems on a side, its "
        "mean ink coverage read over 64 scanlines by measure_asterisk's "
        "reader.  The denominator is the same window centred on the ridge "
        "point farthest from every node the glyph carries -- its free "
        "ends, its meetings and the site itself -- the evaluator's rule for "
        "the through-stroke's reference point read on the skeleton; a face "
        "whose reference window reaches past the ink box is absent from "
        "the row."),
    "the rows": (
        "`x_cross_density_ratio`, `plus_cross_density_ratio`, "
        "`less_vertex_density_ratio`, `greater_vertex_density_ratio`, "
        "`braceleft_cusp_density_ratio`, `braceright_cusp_density_ratio`: "
        "the window at the site over the window on the stroke.  Evidence "
        "rows: a band is moved by a rule, and the rule that would read "
        "these into the evaluator's bands per site is the owner's; what "
        "they settle is whether each pinned reading is the population's "
        "own at that site, read on the same instrument over our build."),
}

SITES: Tuple[Tuple[str, str, str], ...] = (
    # row prefix, character, how the site is found
    ("x_cross", "x", "meeting"),
    ("plus_cross", "+", "meeting"),
    ("less_vertex", "<", "leftmost"),
    ("greater_vertex", ">", "rightmost"),
    ("braceleft_cusp", "{", "leftmost"),
    ("braceright_cusp", "}", "rightmost"),
)

LANDED: Tuple[str, ...] = tuple(f"{prefix}_density_ratio" for prefix, _, _ in SITES)

DOMAINS: Dict[str, Dict[str, object]] = {
    f"{prefix}_density_ratio": {
        "axis": "none", "cross_subject": False, "domain": "ratio",
        "note": (f"TEST-PLAN section b's junction density at the {prefix.split('_')[1]} "
                 f"of {name}, read on the reference face with the evaluator's own "
                 "1.5-stem window centred on the site the skeleton locates, over the "
                 "same window on the ridge at its point farthest from any node"),
        "reference": "the same window on the stroke, farthest from any node",
        "space": "ink", "subject": name}
    for prefix, name, _ in SITES
}

#: the reproduction guard's table, filled from the first run over the
#: replication set (see the module docstring).  The HUMANIST and SERIF
#: medoids carry no cell for the x: their x's skeleton carries more than
#: one meeting (the serif's own branches, a crossing drawn as two offset
#: meetings), so METHOD's rule excludes them.
EXPECTED: Dict[str, Dict[str, float]] = {'braceleft_cusp_density_ratio': {'geometric-representative': 0.940287,
                                  'grotesque-representative': 1.136179,
                                  'humanist-representative': 0.899261,
                                  'serif-representative': 0.60338},
 'braceright_cusp_density_ratio': {'geometric-representative': 1.008922,
                                   'grotesque-representative': 1.223596,
                                   'humanist-representative': 0.953512,
                                   'serif-representative': 0.630638},
 'greater_vertex_density_ratio': {'geometric-representative': 1.201038,
                                  'grotesque-representative': 1.050961,
                                  'humanist-representative': 0.838194,
                                  'serif-representative': 1.110714},
 'less_vertex_density_ratio': {'geometric-representative': 1.182859,
                               'grotesque-representative': 1.012786,
                               'humanist-representative': 0.80223,
                               'serif-representative': 1.094193},
 'plus_cross_density_ratio': {'geometric-representative': 1.411058,
                              'grotesque-representative': 1.367185,
                              'humanist-representative': 1.436503,
                              'serif-representative': 1.487981},
 'x_cross_density_ratio': {'geometric-representative': 1.384714,
                           'grotesque-representative': 1.410113}}


def _ridge_points(skel: np.ndarray, bounds) -> np.ndarray:
    """Every ridge pixel as ``(x, y)`` in font units."""
    x0, y0, x1, y1 = bounds
    rows, cols = skel.shape
    ys, xs = np.nonzero(skel)
    return np.column_stack((x0 + xs / cols * (x1 - x0), y0 + (1.0 - ys / rows) * (y1 - y0)))


def _site(profile, name: str, how: str) -> Optional[Tuple[object, Tuple[float, float], List[Tuple[float, float]]]]:
    """``(geometry, site, nodes)`` for one character, or ``None``."""
    gg = profile.g(name)
    if gg is None or gg.bounds is None or not profile.lc_stem:
        return None
    x0, y0, x1, y1 = gg.bounds
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return None
    graph = skeleton.read(gg)
    to_font = lambda h, v: (x0 + h * (x1 - x0), y0 + v * (y1 - y0))
    ends = [to_font(h, v) for h, v in graph["ends"]]
    meetings = [to_font(h, v) for h, v in graph["meetings"]]
    if how == "meeting":
        if len(meetings) != 1:
            return None
        site = meetings[0]
    else:
        ridge = _ridge_points(graph["skeleton"], gg.bounds)
        if not len(ridge):
            return None
        extreme = x0 if how == "leftmost" else x1
        index = int(np.argmin(np.abs(ridge[:, 0] - extreme)))
        site = (float(ridge[index, 0]), float(ridge[index, 1]))
    return gg, site, ends + meetings + [site]


def _reference(gg, skel: np.ndarray, nodes: List[Tuple[float, float]], side: float
               ) -> Optional[Tuple[float, float]]:
    """The ridge point farthest from every node, if its window fits the box."""
    x0, y0, x1, y1 = gg.bounds
    ridge = _ridge_points(skel, gg.bounds)
    if not len(ridge):
        return None
    clearance = np.full(len(ridge), np.inf)
    for nx, ny in nodes:
        clearance = np.minimum(clearance, np.hypot(ridge[:, 0] - nx, ridge[:, 1] - ny))
    order = np.argsort(-clearance)
    for index in order[:64]:
        cx, cy = float(ridge[index, 0]), float(ridge[index, 1])
        if cx - side / 2.0 >= x0 and cx + side / 2.0 <= x1 \
                and cy - side / 2.0 >= y0 and cy + side / 2.0 <= y1:
            return (cx, cy)
    return None


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    for prefix, name, how in SITES:
        found = _site(profile, name, how)
        if found is None:
            continue
        gg, site, nodes = found
        side = WINDOW_STEMS * profile.lc_stem
        reference = _reference(gg, skeleton.read(gg)["skeleton"], nodes, side)
        if reference is None:
            continue
        denominator = _coverage(gg, reference[0], reference[1], side)
        if denominator <= 0.0:
            continue
        out[f"{prefix}_density_ratio"] = round(
            _coverage(gg, site[0], site[1], side) / denominator, 6)
    return out


class JunctionSites(probe.Probe):
    """Section b's junction density at the sites our builds are pinned at."""

    module = "measure_junction_sites"
    batch = "junction-sites"
    out = "junction_sites.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("TEST-PLAN section b's junction density read on the population "
                  "at the x's and plus's crossing and the angle brackets' and "
                  "braces' vertices, the sites located on the skeleton and the ink")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {label:26s} {klass:10s} {len(row)} reading(s)", flush=True)


PROBE = JunctionSites()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
