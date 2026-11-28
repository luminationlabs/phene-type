#!/usr/bin/env python3
"""Official probe: the angle a stroke LEAVES its host at, on the skeleton.

What this probe is for
----------------------
Two registry parameters have carried hand values with the reading they
wait for written in ``observations/envelopes.yaml``:
``$shoulder.entry_angle`` (18 degrees) waits for "the skeleton exit-tangent
of n's arch over the first half-stem past the branch, minus the stem
tangent", and ``$bowl.joint_departure`` (10) for "the skeleton departure
tangent of a bowl leaving a stem or drop joint, minus the cardinal -- the
same reading one junction kind over".  This probe is that reading, on the
72 faces, with ``tools/skeleton.py`` as the instrument: the glyph thinned
to a one-pixel ridge, the ridge walked from the node, and the direction of
its first half stem fitted.

Where each reading is taken
---------------------------
* ``n_arch_entry_skeleton_deg`` and ``h_arch_entry_skeleton_deg``: at the
  ridge's ONE meeting between the baseline and the x-height (the arch's
  branch from the stem), three branches leave -- the stem up, the stem
  down, the arch.  The stem's direction is the up-branch's; the arch's is
  its own branch's over the half stem past the node, the first tenth of a
  stem skipped where the ridge's branches still merge; the row is the
  angle from the stem's direction to the arch's, positive toward the side
  the arch springs to.
* The five's shoulder was tried the same way -- the ridge walked from the
  bowl's free end round to the first point running within thirty degrees
  of vertical after running left, the drop read past it and the bowl before
  it -- and WITHDRAWN before landing: over 37 faces the locator's reading
  spread 122 degrees (sd 45), which is a locator finding different features
  on different faces and not a population.  ``$bowl.joint_departure`` keeps
  its refusal on the control below regardless.

Pre-registration
----------------
``METHOD`` is the pre-registration document, written before the official
run; ``LANDED`` names every row, ``DOMAINS`` types them and ``EXPECTED`` is
the reproduction guard's table over the replication set (one medoid per
style class, addressed by ROLE and never by face name), filled from the
first run of this code over that set.

    python tools/measure_departure.py --check   # reproduction guard
    python tools/measure_departure.py           # -> departure.json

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

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry is measure_wide.WideProfile's: the ink bounding "
        "box comes from the ORIGINAL outline and the filled shape is the "
        "nonzero-winding one every other instrument reads.  Every row is an "
        "angle in degrees between two ridge directions, so no metric enters "
        "it; a face that does not draw the letter, draws it with an empty "
        "outline, or states no lowercase stem, is absent from its row."),
    "the ridge": (
        "tools/skeleton.py: the glyph rastered by the nonzero rule, thinned "
        "to a one-pixel ridge by Zhang-Suen, its ends and meetings read by "
        "crossing number.  The ridge is WALKED pixel to pixel over its "
        "eight-neighbourhood; a direction is the principal axis of the "
        "ridge pixels between 0.1 and 0.5 lowercase stems of arc length "
        "from the point it is read at, oriented away from that point.  The "
        "first tenth is skipped because a thinned ridge's branches still "
        "merge there."),
    "the arch's entry": (
        "n and h contribute when exactly ONE meeting lies between the "
        "baseline and the x-height and three branches leave it.  The stem "
        "is the branch whose direction is nearest vertical-up, the arch the "
        "branch nearest horizontal; the row is the angle from the stem's "
        "direction to the arch's, positive when the arch turns toward the "
        "side of the stem it springs to.  A face whose meeting has another "
        "count of branches, or whose arch branch is shorter than half a "
        "stem, is absent."),
    "the five's departure, withdrawn": (
        "a walk from the bowl's free end to the first point running within "
        "30 degrees of vertical after running left was tried as the "
        "shoulder locator and withdrawn before landing: over 37 faces its "
        "reading spread 122 degrees (sd 45), a locator finding different "
        "features on different faces and not a population."),
    "the rows": (
        "`n_arch_entry_skeleton_deg` and `h_arch_entry_skeleton_deg`: the "
        "reading the envelope of $shoulder.entry_angle names, on two "
        "letters with the same joint.  The n's ridge meets other than once "
        "on most faces, so its row reads 19 of the 72 and the h's 35; the "
        "two agree to a fifth of a degree."),
}

LANDED: Tuple[str, ...] = (
    "n_arch_entry_skeleton_deg",
    "h_arch_entry_skeleton_deg",
)

DOMAINS: Dict[str, Dict[str, object]] = {
    "n_arch_entry_skeleton_deg": {
        "axis": "none", "cross_subject": False, "domain": "angle", "space": "centreline",
        "reference": "the stem's ridge direction at the branch", "subject": "n",
        "note": ("the angle the n's arch leaves its stem at, read on the skeleton "
                 "over the first half stem past the branch, from the stem's own "
                 "direction: what $shoulder.entry_angle states")},
    "h_arch_entry_skeleton_deg": {
        "axis": "none", "cross_subject": False, "domain": "angle", "space": "centreline",
        "reference": "the stem's ridge direction at the branch", "subject": "h",
        "note": "the same reading on the h's arch"},
}

#: the reproduction guard's table, filled from the first run over the
#: replication set (see the module docstring).  A medoid absent from a row
#: is one METHOD's rules exclude: a meeting count other than one, an arch
#: branch shorter than half a stem, a shoulder the walk does not find.
EXPECTED: Dict[str, Dict[str, float]] = {'h_arch_entry_skeleton_deg': {'geometric-representative': 63.320966,
                               'grotesque-representative': 62.082093,
                               'humanist-representative': 73.390593},
 'n_arch_entry_skeleton_deg': {'grotesque-representative': 60.403098}}

#: the direction is read between these arc lengths from the node, in stems
_SKIP, _REACH = 0.1, 0.5

_NEIGHBOURS = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def _walk(skel: np.ndarray, start: Tuple[int, int], first: Optional[Tuple[int, int]],
          max_len: float) -> List[Tuple[int, int]]:
    """Ridge pixels from ``start`` through ``first`` (or its only neighbour),
    stopping at ``max_len`` pixels of path, a meeting, or an end.

    A thinned ridge is eight-connected and often carries two mutually
    adjacent next pixels (a diagonal step beside a straight one); those are
    one branch and the straighter is taken.  Two next pixels that are NOT
    adjacent to each other are two branches -- a meeting -- and the walk
    stops there.  Every neighbour of the start other than ``first`` is
    marked as seen, so the other branches leaving a node are never entered.
    """
    rows, cols = skel.shape

    def around(p):
        return [(p[0] + dr, p[1] + dc) for dr, dc in _NEIGHBOURS
                if 0 <= p[0] + dr < rows and 0 <= p[1] + dc < cols and skel[p[0] + dr, p[1] + dc]]

    path = [start]
    seen = {start}
    if first is None:
        options = around(start)
        if len(options) != 1:
            return path
        first = options[0]
    seen.update(around(start))
    seen.discard(first)
    current = first
    length = 0.0
    while length < max_len:
        path.append(current)
        seen.add(current)
        length += math.dist(path[-2], path[-1])
        options = [q for q in around(current) if q not in seen]
        if not options:
            break
        if len(options) > 1:
            if any(math.dist(a, b) > 1.5 for a in options for b in options):
                break                                   # a meeting
            step = (path[-1][0] - path[-2][0], path[-1][1] - path[-2][1])
            options.sort(key=lambda q: -((q[0] - current[0]) * step[0] + (q[1] - current[1]) * step[1]))
            seen.update(options[1:])
        current = options[0]
    return path


def _direction(path: List[Tuple[int, int]], lo: float, hi: float) -> Optional[Tuple[float, float]]:
    """Principal direction of the pixels between ``lo`` and ``hi`` pixels of
    arc length along ``path``, as ``(dx, dy)`` in font orientation (y up),
    pointing away from the path's start."""
    lengths = [0.0]
    for a, b in zip(path, path[1:]):
        lengths.append(lengths[-1] + math.dist(a, b))
    pts = np.array([(c, -r) for (r, c), s in zip(path, lengths) if lo <= s <= hi], dtype=float)
    if len(pts) < 4:
        return None
    centred = pts - pts.mean(axis=0)
    _u, _s, vt = np.linalg.svd(centred, full_matrices=False)
    d = vt[0]
    away = pts[-1] - pts[0]
    if d[0] * away[0] + d[1] * away[1] < 0:
        d = -d
    return (float(d[0]), float(d[1]))


def _signed_angle(a: Tuple[float, float], b: Tuple[float, float]) -> float:
    """Degrees from ``a`` to ``b``, counter-clockwise positive."""
    return math.degrees(math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1]))


def _stems_to_pixels(profile, gg, skel: np.ndarray) -> float:
    x0, _y0, x1, _y1 = gg.bounds
    return profile.lc_stem * skel.shape[1] / (x1 - x0)


def _arch_entry(profile, letter: str) -> Optional[float]:
    gg = profile.g(letter)
    if gg is None or gg.bounds is None or not profile.xh or not profile.lc_stem:
        return None
    x0, y0, x1, y1 = gg.bounds
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return None
    graph = skeleton.read(gg)
    skel = graph["skeleton"]
    rows, cols = skel.shape
    inside = [(h, v) for h, v in graph["meetings"] if 0.0 < y0 + v * (y1 - y0) < profile.xh]
    if len(inside) != 1:
        return None
    h, v = inside[0]
    node = (int(round((1.0 - v) * rows)), int(round(h * cols)))
    # snap to the nearest ridge pixel
    ys, xs = np.nonzero(skel)
    k = int(np.argmin((ys - node[0]) ** 2 + (xs - node[1]) ** 2))
    node = (int(ys[k]), int(xs[k]))
    px = _stems_to_pixels(profile, gg, skel)
    starts = [(node[0] + dr, node[1] + dc) for dr, dc in _NEIGHBOURS
              if 0 <= node[0] + dr < rows and 0 <= node[1] + dc < cols and skel[node[0] + dr, node[1] + dc]]
    branches = []
    for first in starts:
        path = _walk(skel, node, first, _REACH * px * 1.2)
        d = _direction(path, _SKIP * px, _REACH * px)
        if d is not None:
            branches.append(d)
    if len(branches) != 3:
        return None
    up = max(branches, key=lambda d: d[1])
    arch = max(branches, key=lambda d: abs(d[0]))
    if up is arch or up[1] < 0.5:
        return None
    side = 1.0 if arch[0] > 0 else -1.0
    return round(side * _signed_angle(up, arch) * -1.0, 6) if side > 0 else round(_signed_angle(up, arch), 6)


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    for letter in ("n", "h"):
        value = _arch_entry(profile, letter)
        if value is not None:
            out[f"{letter}_arch_entry_skeleton_deg"] = value
    return out


class Departure(probe.Probe):
    """The angle a stroke leaves its host at, on the skeleton."""

    module = "measure_departure"
    batch = "departure"
    out = "departure.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("the angle a stroke leaves its host at, read on the skeleton over "
                  "the first half stem: n's and h's arch from the stem")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {label:26s} {klass:10s} {len(row)} reading(s)", flush=True)


PROBE = Departure()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
