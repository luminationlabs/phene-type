#!/usr/bin/env python3
"""Official probe: a bowl's SUPERELLIPSE EXPONENT, read off its skeleton.

What this probe is for
----------------------
``$bowl.squareness`` reaches the geometry as the superellipse exponent
``2 + 4 * squareness`` (ARCHITECTURE decision 24), and its envelope in
``observations/envelopes.yaml`` is a PROXY: ``o_counter_aspect_ratio``,
"the observable correlate of superellipse exponent; not the same quantity".
This probe reads the quantity.  A superellipse ``|x/a|^n + |y/b|^n = 1``
crosses its quadrant's diagonal at ``t = 2^(-1/n)`` of the way out from
the box's corner, so ``n = -ln 2 / ln t``; the ring's centreline is the
thinned skeleton (``tools/skeleton.py``), its four extremes bound four
quadrants, and each quadrant's diagonal crossing gives one reading of n.

What is measured, and why each row exists
-----------------------------------------
* ``o_ring_exponent`` -- the median of the o's four quadrant readings.  The
  o is the bowl the envelope's proxy already looked at, and the one bowl
  with no stem to confuse an extreme.  This is the row `bowl.squareness`
  is judged against, through the stated conversion ``(n - 2) / 4``.
* ``b_bowl_exponent`` -- the median of b's two right-hand quadrants
  (crown to right extreme, floor to right extreme), the attached bowl.
  Evidence: whether a bowl that springs from a stem is rounder than the
  free ring, which the family parameter cannot say.

The method's own bias, stated
-----------------------------
Run on our own neutral grotesque, whose ring IS a 2.4 superellipse by
construction, the four quadrants read 2.49, 2.18, 2.36 and 2.58 -- median
2.42, mean 2.40 -- so a single quadrant is worth about +/-0.2 and the
median of four about +/-0.05 on one face.  The population's per-face
spread (sd 0.13 on the o) is therefore partly the reader's; the class
means, over 10 to 34 faces, are not.

Pre-registration
----------------
``METHOD`` is the pre-registration document, written before the official
run; ``DOMAINS`` types every landed row and ``EXPECTED`` is the
reproduction guard's table over the replication set.

    python tools/measure_exponent.py --check   # reproduction guard
    python tools/measure_exponent.py           # -> exponent.json
"""
from __future__ import annotations

import math
import statistics
from typing import Dict, List, Tuple

import numpy as np

import probe                                          # noqa: E402
import measure_wide as mw                             # noqa: E402
import skeleton                                       # noqa: E402

ROOT, WIDE, REFDATA = probe.ROOT, probe.WIDE, probe.REFDATA

#: the raster's long side for the thinning: 400 puts five pixels across a
#: text stem and lands a quadrant's diagonal crossing to about a hundredth.
STEPS = 400

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry is measure_wide.WideProfile's.  The glyph is "
        "rastered by the same nonzero-winding rule every instrument reads, "
        "thinned to a one-pixel ridge (tools/skeleton.py, 400 pixels on the "
        "long side), and the ridge's pixels are read back in font units.  "
        "A face that does not draw the glyph is absent."),
    "the ring's quadrants": (
        "the ridge's topmost, bottommost, leftmost and rightmost pixels are "
        "its four extremes; each pair of a vertical and a horizontal extreme "
        "bounds one quadrant, a box whose corner is at the vertical "
        "extreme's column and the horizontal extreme's row.  Within the "
        "box, each ridge pixel has coordinates (u, w) in [0, 1] measured "
        "from the vertical extreme's column and the horizontal extreme's "
        "row; the pixel nearest the diagonal u == w gives t = (u + w) / 2, "
        "and the quadrant's exponent is -ln 2 / ln t.  A t outside "
        "(0.3, 0.99) is no reading."),
    "the o": (
        "`o_ring_exponent` is the MEDIAN of the o's four quadrants, which "
        "is what damps one quadrant's +/-0.2 to about +/-0.05."),
    "the b": (
        "`b_bowl_exponent` is the median of b's two right-hand quadrants: "
        "ridge pixels right of 0.3 of the ink width and inside the x-height "
        "band, their topmost, bottommost and rightmost as the extremes."),
    "refusal": (
        "a face whose ridge yields fewer than four (o) or two (b) readings "
        "is absent from that row rather than guessed."),
}

LANDED: Tuple[str, ...] = ("o_ring_exponent", "b_bowl_exponent")

_TYPING: Dict[str, Tuple[str, str, str, str, str, str]] = {
    "o_ring_exponent": (
        "ratio", "centreline", "none", "none (a superellipse exponent)", "o",
        "the exponent n of the superellipse the o's ring centreline follows, "
        "the median of its four quadrants' diagonal crossings; "
        "`bowl.squareness` is (n - 2) / 4 and this is its envelope's quantity, "
        "not its correlate"),
    "b_bowl_exponent": (
        "ratio", "centreline", "none", "none (a superellipse exponent)", "b",
        "the same reading on b's bowl, its two right-hand quadrants: whether a "
        "bowl attached to a stem is rounder than the free ring"),
}

DOMAINS: Dict[str, Dict[str, object]] = {
    name: {"axis": axis, "cross_subject": False, "domain": domain, "note": note,
           "reference": reference, "space": space, "subject": subject}
    for name, (domain, space, axis, reference, subject, note) in _TYPING.items()
}

EXPECTED: Dict[str, Dict[str, float]] = {'b_bowl_exponent': {'geometric-representative': 2.184524,
                     'grotesque-representative': 2.278087,
                     'humanist-representative': 2.253188,
                     'serif-representative': 2.19914},
 'o_ring_exponent': {'geometric-representative': 2.127582,
                     'grotesque-representative': 2.242638,
                     'humanist-representative': 2.312187,
                     'serif-representative': 2.222161}}


def _ridge(gg, size: int = STEPS) -> np.ndarray:
    skel = skeleton.thin(skeleton.raster(gg, size))
    rows_, cols = np.nonzero(skel)
    height, width = skel.shape
    x0, y0, x1, y1 = gg.bounds
    return np.column_stack(((cols / width) * (x1 - x0) + x0,
                            y0 + (1.0 - rows_ / height) * (y1 - y0)))


def _quadrant(points: np.ndarray, vertical, horizontal) -> float | None:
    """One quadrant's exponent from the extreme pair that bounds it."""
    ax = abs(horizontal[0] - vertical[0])
    ay = abs(vertical[1] - horizontal[1])
    if ax <= 0.0 or ay <= 0.0:
        return None
    lo_x, hi_x = min(horizontal[0], vertical[0]), max(horizontal[0], vertical[0])
    lo_y, hi_y = min(horizontal[1], vertical[1]), max(horizontal[1], vertical[1])
    inside = points[(lo_x <= points[:, 0]) & (points[:, 0] <= hi_x)
                    & (lo_y <= points[:, 1]) & (points[:, 1] <= hi_y)]
    if len(inside) == 0:
        return None
    u = np.abs(inside[:, 0] - vertical[0]) / ax
    w = np.abs(inside[:, 1] - horizontal[1]) / ay
    i = int(np.argmin(np.abs(u - w)))
    t = 0.5 * (u[i] + w[i])
    if not 0.3 < t < 0.99:
        return None
    return -math.log(2.0) / math.log(t)


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    gg = profile.g("o")
    if gg is not None and gg.bounds:
        pts = _ridge(gg)
        top, bottom = pts[pts[:, 1].argmax()], pts[pts[:, 1].argmin()]
        left, right = pts[pts[:, 0].argmin()], pts[pts[:, 0].argmax()]
        reads = [r for r in (_quadrant(pts, top, right), _quadrant(pts, top, left),
                             _quadrant(pts, bottom, left), _quadrant(pts, bottom, right))
                 if r is not None]
        if len(reads) == 4:
            out["o_ring_exponent"] = round(statistics.median(reads), 6)
    gg = profile.g("b")
    if gg is not None and gg.bounds and profile.xh:
        pts = _ridge(gg)
        x0, _y0, x1, _y1 = gg.bounds
        pts = pts[((pts[:, 0] - x0) / (x1 - x0) > 0.3)
                  & (pts[:, 1] < 1.1 * profile.xh) & (pts[:, 1] > -0.1 * profile.xh)]
        if len(pts):
            top, bottom, right = pts[pts[:, 1].argmax()], pts[pts[:, 1].argmin()], pts[pts[:, 0].argmax()]
            reads = [r for r in (_quadrant(pts, top, right), _quadrant(pts, bottom, right))
                     if r is not None]
            if len(reads) == 2:
                out["b_bowl_exponent"] = round(statistics.median(reads), 6)
    return out


class Exponent(probe.Probe):
    """A bowl's superellipse exponent, off the skeleton."""

    module = "measure_exponent"
    batch = "exponent"
    out = "exponent.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("the superellipse exponent a bowl's centreline follows, read "
                  "off the skeleton: the o's ring and b's attached bowl")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {label:26s} {klass:10s} {len(row)} reading(s)", flush=True)


PROBE = Exponent()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
