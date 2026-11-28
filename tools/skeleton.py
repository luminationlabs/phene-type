#!/usr/bin/env python3
"""The stroke instrument: a glyph's centrelines, its free ends, its meetings.

What this is for
----------------
Every other instrument in `tools/` reads a glyph's INK -- where it starts on
a scanline, how wide a run is, which contour encloses which.  None of them
can answer the question a description actually asks: how many STROKES does
this letter have, where do they end, and where do they meet?  That question
is answered here, by thinning the rendered shape to a one-pixel skeleton and
reading its topology.

It exists because the at sign shipped with its ring wound the wrong way and
no gate caught it.  `corpus/identity.yaml` asserts each character's closed
counters, terminals and crossings BY HAND; nothing measures them.  This
module is what a probe needs to measure them instead.

The reading, and why each step is there
---------------------------------------
* **raster** -- the glyph filled by the same nonzero winding rule
  `measure_refs.GlyphGeometry` uses, so the shape thinned here is the shape
  every other instrument reads and the shape a rasteriser draws.
* **thin** -- Zhang-Suen, which erodes the shape to a one-pixel ridge
  without breaking it in two.
* **topology** -- by CROSSING NUMBER, the count of empty-to-inked steps
  walking the eight neighbours of a pixel: 1 at a free end, 2 along a
  stroke, 3 or more where strokes meet.  A raw neighbour COUNT cannot tell
  a junction from a diagonal staircase and reports hundreds of false
  meetings on a letter that has two; the crossing number reports two.

What it is not
--------------
It is not a stroke ORDER: an outline records no direction and this module
invents none.  It reports a graph -- ends, meetings, and where they sit
over the glyph's own box -- and a probe turns that into rows.

    python tools/skeleton.py '@' <face>,<face>       # one character, named faces
    python tools/skeleton.py '&'                      # the replication set
"""
from __future__ import annotations

from typing import Dict, List, Sequence, Tuple

import numpy as np

import probe                                          # noqa: E402
import measure_wide as mw                             # noqa: E402

#: the raster's long side, in pixels.  300 puts about four pixels across a
#: text face's stem, which thins to a clean ridge; 150 breaks thin joins and
#: 600 costs four times the time for readings that move in the third decimal.
STEPS = 300


def raster(geom, size: int = STEPS) -> np.ndarray:
    """The glyph as a boolean array, nonzero winding, row 0 at the top."""
    x0, y0, x1, y1 = geom.bounds
    w, h = x1 - x0, y1 - y0
    if w <= 0 or h <= 0:
        raise ValueError("empty glyph box")
    s = (size - 8) / max(w, h)
    W, H = int(w * s) + 8, int(h * s) + 8
    img = np.zeros((H, W), bool)
    for row in range(H):
        y = y0 + (H - 4 - row) / s
        for a, b in geom.h_runs(y):
            ia, ib = int((a - x0) * s) + 4, int((b - x0) * s) + 4
            if ib > ia:
                img[row, max(0, ia):min(W, ib)] = True
    return img


def _neighbours(p: np.ndarray) -> List[np.ndarray]:
    """The eight neighbours of every interior pixel, clockwise from north."""
    return [p[0:-2, 1:-1], p[0:-2, 2:], p[1:-1, 2:], p[2:, 2:],
            p[2:, 1:-1], p[2:, 0:-2], p[1:-1, 0:-2], p[0:-2, 0:-2]]


def _crossing(p: np.ndarray) -> np.ndarray:
    """How many times the neighbourhood goes empty -> inked, per pixel."""
    P = _neighbours(p)
    seq = P + [P[0]]
    return sum(((seq[i] == 0) & (seq[i + 1] == 1)).astype(np.uint8)
               for i in range(8))


def thin(img: np.ndarray) -> np.ndarray:
    """Zhang-Suen thinning to a one-pixel skeleton."""
    img = img.copy()
    changed = True
    while changed:
        changed = False
        for step in (0, 1):
            p = img.astype(np.uint8)
            P = _neighbours(p)
            count = sum(P)
            cross = _crossing(p)
            if step == 0:
                cond = (P[0] * P[2] * P[4] == 0) & (P[2] * P[4] * P[6] == 0)
            else:
                cond = (P[0] * P[2] * P[6] == 0) & (P[0] * P[4] * P[6] == 0)
            kill = ((p[1:-1, 1:-1] == 1) & (count >= 2) & (count <= 6)
                    & (cross == 1) & cond)
            if kill.any():
                img[1:-1, 1:-1] &= ~kill.astype(bool)
                changed = True
    return img


def topology(skel: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """``(ends, meetings)`` as pixel coordinates, by crossing number."""
    p = skel.astype(np.uint8)
    cross = _crossing(p)
    core = p[1:-1, 1:-1] == 1
    return (np.argwhere(core & (cross == 1)) + 1,
            np.argwhere(core & (cross >= 3)) + 1)


def cluster(points: Sequence[Sequence[int]], radius: int = 15
            ) -> List[Tuple[float, float, int]]:
    """Collapse points within ``radius`` of one another into one reading."""
    groups: List[List] = []
    for y, x in points:
        for g in groups:
            if (g[0] - y) ** 2 + (g[1] - x) ** 2 <= radius * radius:
                g[2].append((y, x))
                break
        else:
            groups.append([y, x, [(y, x)]])
    return [(sum(q[0] for q in g[2]) / len(g[2]),
             sum(q[1] for q in g[2]) / len(g[2]), len(g[2])) for g in groups]


def read(geom, size: int = STEPS, radius: int = 15) -> Dict[str, object]:
    """One glyph's stroke graph, in fractions of its own ink box.

    ``ends`` and ``meetings`` are ``(h, v)`` pairs with h from the box's
    left and v from its bottom, both over the box's own width and height,
    so a reading is comparable across faces without any metric.
    """
    skel = thin(raster(geom, size))
    ends, meets = topology(skel)
    H, W = skel.shape
    conv = lambda g: [(x / W, 1.0 - y / H) for y, x, _ in g]
    return {"ends": conv(cluster(ends, radius)),
            "meetings": conv(cluster(meets, radius)),
            "skeleton": skel}


def main(argv: Sequence[str]) -> int:
    ch = argv[1] if len(argv) > 1 else "@"
    faces = {l: (l, k, p, f) for l, k, p, f in probe.bound_population()}
    labels = argv[2].split(",") if len(argv) > 2 else sorted(faces)[:4]
    for label in labels:
        if label not in faces:
            print(f"  {label}: not in the bound population")
            continue
        geom = mw.FontProfile(faces[label][2], label).geom(ch)
        if geom is None or not geom.bounds:
            print(f"  {label}: draws no {ch!r}")
            continue
        r = read(geom)
        print(f"  {label}: {len(r['ends'])} free end(s), "
              f"{len(r['meetings'])} meeting(s)")
        for h, v in sorted(r["ends"], key=lambda t: t[1]):
            print(f"       end     at {h:5.2f} of width, {v:5.2f} of height")
        for h, v in sorted(r["meetings"], key=lambda t: t[1]):
            print(f"       meeting at {h:5.2f} of width, {v:5.2f} of height")
    return 0


if __name__ == "__main__":
    import sys
    raise SystemExit(main(sys.argv))
