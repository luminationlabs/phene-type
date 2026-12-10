#!/usr/bin/env python3
"""Official probe: the shoulder's notch -- where an arch's outer edge leaves its
stem, below the crown, on the population.

What this probe is for
----------------------
``$shoulder.entry_angle`` is the obliquity with which an arch's centreline
leaves its stem, and no instrument on the medial axis reads it (the
refusals on its envelope, 3f7879e and a54feb5).  Its visible consequence is
the NOTCH at the top of the n: the arch's outer edge emerges from the
stem's flank some way below the crown, and the deeper the notch the more
obliquely the arch left.  The notch is ink, read on the outer contour with
no node to locate, and it is what the eye reads as the shoulder's height.
On our own build the notch deepens monotonically with the entry angle (the
calibration below), so the row is the parameter's closest
published correlate: a PROXY (observations/envelopes.yaml section 4.3),
indicative and never a warrant.

The calibration (2026-09-26, on our own build): at the
shipped springing (0.72) the n's notch reads 0.26, 0.29, 0.33, 0.45, 0.64
and 0.76 stems for entry angles of 5, 10, 18, 30, 45 and 60 degrees; at a
springing of 0.55 it reads 0.50, 0.59, 0.77, 1.12, 1.04 and 1.92, and at
0.75 it reads 0.22 to 0.71.  So the notch is the springing's as much as
the angle's.

Where it is read
----------------
The outer contour's top profile from the stem's right edge to the crown:
the notch is its lowest point, and the row is the crown's height above it
over the face's own lowercase stem.  The crown is the profile's highest
point, so a face whose stem rises past the arch (h) reads the same notch
as one whose stem stops at the x-height (n).  The stem's right edge is the
outer contour's rightmost x in the stem's own band on the left half of the
glyph, between 0.3 and 0.5 of the x-height, where no arch reaches.

Pre-registration
----------------
``METHOD`` is the pre-registration document, written before the official
run; ``LANDED`` names every row, ``DOMAINS`` types them and ``EXPECTED`` is
the reproduction guard's table over the replication set (one medoid per
style class, addressed by ROLE and never by face name), filled from the
first run of this code over that set.

    python tools/measure_shoulder_notch.py --check   # reproduction guard
    python tools/measure_shoulder_notch.py           # -> shoulder_notch.json

The rows reach ``verdicts.json`` through ``tools/regenerate_evidence.py``.
"""
from __future__ import annotations

import os
import sys
from typing import Dict, Optional, Tuple

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import probe                                          # noqa: E402
import measure_wide as mw                             # noqa: E402
import skeleton                                       # noqa: E402

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry is measure_wide.WideProfile's: the ink bounding "
        "box comes from the ORIGINAL outline and the filled shape is the "
        "nonzero-winding one every other instrument reads.  Every row is a "
        "height over the face's own lowercase stem; a face that does not "
        "draw the letter, draws it with an empty outline, or states no "
        "x-height or lowercase stem, is absent from its row."),
    "the stem's edge": (
        "the outer contour (the one of greatest area) sampled every "
        "fortieth of a stem; its rightmost x among the points on the left "
        "half of the ink box between 0.3 and 0.5 of the x-height is the "
        "stem's right edge -- a band no arch of n, h, m or r reaches."),
    "the notch": (
        "the top profile: the highest inked y at each of 200 columns from "
        "a tenth of a stem left of the stem's right edge to the crown's "
        "column, the crown being the outer contour's highest point right of "
        "the stem.  The notch is the profile's lowest point, and the row is "
        "the crown's height above it over the lowercase stem.  A profile "
        "whose lowest point is less than a fiftieth of a stem below the "
        "crown has no notch -- the arch's outer edge leaves the stem at the "
        "crown -- and reads 0."),
    "the inner springing": (
        "the height at which the arch's INNER edge leaves the stem: the "
        "highest of the outer contour's sampled points that lie on the "
        "stem's right edge (within a twentieth of a stem of it) below the "
        "notch, over the x-height.  It is where the counter's ceiling meets "
        "the stem, half a stroke above the centreline's own springing, and "
        "it is read on the letter whose springing it is -- where "
        "$shoulder.spring has been a proxy read on the U."),
    "the ridge at a fifth": (
        "the arch's centreline where it is clean: tools/skeleton.py's ridge, "
        "read in the column a FIFTH of the way from the left stem's centre "
        "to the right stem's centre (both centres the ridge's median x in "
        "the band 0.1 to 0.4 of the x-height, one on each half of the ink "
        "box) -- 0.8 stems from the springing stem's axis on a four-stem "
        "gap, three tenths of a stem outside its edge and past the merge "
        "zone.  The row is the highest ridge pixel within a fiftieth of the "
        "gap of that column and above 0.45 of the x-height, over the "
        "x-height.  Unlike a direction read on the ridge, a height is not "
        "confounded by the merge, and on our own build it falls "
        "monotonically as the entry angle rises (PLAN's table): it is the "
        "row the entry angle is solved against."),
    "the ridge profile": (
        "the same ridge read at seven columns, 0.2 to 0.8 of the way from the "
        "springing stem's centre to the far stem's (the stems located as for "
        "the fifth; for u and U, whose arch hangs, the band is 0.6 to 0.9 of "
        "the reference height and the ridge pixel is the LOWEST in the "
        "column below 0.55 of it), each over the x-height -- the cap height "
        "for U.  The springing stem is the one the arch leaves: the left "
        "stem of n and h, the RIGHT stem of u, and the right stem of U by "
        "convention (its two sides read alike).  The 0.1 and 0.9 columns are "
        "inside the stems' merge zones and are not read."),
    "the springing quadrant": (
        "the superellipse quadrant through the four springing-side columns "
        "0.2, 0.3, 0.4 and 0.5 -- the construction's own model (ARCHITECTURE "
        "5.3): a quadrant with a vertical tangent on the stem's axis at its "
        "centre and a horizontal one at the crown, the crown being the 0.5 "
        "column's reading.  Its two free numbers, the centre's height and "
        "the exponent, are fitted by exhaustive search (exponent 1.3 to 3.0 "
        "by 0.05, semi-axis 0.05 to 0.8 of the reference height by 0.0025) "
        "to least RMS over the four columns.  The centre is stated as "
        "`$shoulder.spring` states it -- the distance from the arch's "
        "via-opposite frame extreme: the baseline for n and h, the x-height "
        "for u, the cap height for U -- so the row IS the dial's quantity, as "
        "the o's ring exponent is `$bowl.squareness`'s.  The far-side "
        "quadrant, where the arch becomes the far stem, is not fitted: it "
        "reads as a small near-elliptical quadrant on every class and is "
        "stated by one column, the ridge a fifth from the far stem's centre "
        "(the 0.8 column for n and h, 0.2 for u and U), the row "
        "`$shoulder.descent` is solved against."),
    "the rows": (
        "`<letter>_arch_spring_over_x_height` (U: over cap height) for n, h, "
        "u and U: the springing quadrant's centre as a via-opposite distance; "
        "`<letter>_arch_spring_exponent`: its exponent; "
        "`<letter>_arch_ridge_at_far_fifth_over_x_height` (U: cap height): "
        "the ridge's height a fifth of the way from the far stem's centre.  "
        "`<letter>_arch_ridge_at_fifth_over_x_height` for n and h: the "
        "centreline's height a fifth of the way across.  "
        "`<letter>_shoulder_notch_over_lc_stem` for n, h, m (its first "
        "arch) and r: the notch's depth below the crown, and "
        "`<letter>_inner_spring_over_x_height` for n, h and m: the inner "
        "springing.  The notch rows are the closest published correlate of "
        "$shoulder.entry_angle and bind to it as a PROXY: on our own build "
        "the depth rises with the entry angle at a fixed springing (the "
        "table in PLAN), but the depth is also the springing's and the "
        "weight's, so the row indicates and never warrants.  The inner "
        "springing rows are evidence beside $shoulder.spring's proxy."),
}

LETTERS: Tuple[str, ...] = ("n", "h", "m", "r")

#: the arches whose ridge profile is read: (letter, reference, hangs)
PROFILED: Tuple[Tuple[str, str, bool], ...] = (
    ("n", "x_height", False), ("h", "x_height", False),
    ("u", "x_height", True), ("U", "cap_height", True))
_PROFILE_COLUMNS: Tuple[float, ...] = (0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8)

LANDED: Tuple[str, ...] = tuple(f"{letter}_shoulder_notch_over_lc_stem" for letter in LETTERS) + tuple(
    f"{letter}_inner_spring_over_x_height" for letter in ("n", "h", "m")) + tuple(
    f"{letter}_arch_ridge_at_fifth_over_x_height" for letter in ("n", "h")) + tuple(
    f"{letter}_arch_spring_over_{ref}" for letter, ref, _ in PROFILED) + tuple(
    f"{letter}_arch_spring_exponent" for letter, _, _ in PROFILED) + tuple(
    f"{letter}_arch_ridge_at_far_fifth_over_{ref}" for letter, ref, _ in PROFILED)

DOMAINS: Dict[str, Dict[str, object]] = {
    f"{letter}_shoulder_notch_over_lc_stem": {
        "axis": "v", "cross_subject": False, "domain": "length", "space": "ink",
        "reference": "the arch's crown", "subject": letter,
        "note": (f"how far below its crown the {letter}'s arch's outer edge leaves the "
                 "stem's flank, over the lowercase stem: the shoulder's notch, the "
                 "visible correlate of the obliquity the arch leaves the stem with")}
    for letter in LETTERS
}
DOMAINS.update({
    f"{letter}_inner_spring_over_x_height": {
        "axis": "v", "cross_subject": False, "domain": "v-position", "space": "ink",
        "reference": "x-height", "subject": letter,
        "note": (f"the height at which the {letter}'s arch's inner edge leaves the stem's "
                 "flank -- where the counter's ceiling meets the stem -- over the "
                 "x-height: the springing read on the letter whose springing it is")}
    for letter in ("n", "h", "m")
})
DOMAINS.update({
    f"{letter}_arch_ridge_at_fifth_over_x_height": {
        "axis": "v", "cross_subject": False, "domain": "v-position", "space": "centreline",
        "reference": "x-height", "subject": letter,
        "note": (f"the height of the {letter}'s arch's centreline (the skeleton's ridge) a "
                 "fifth of the way from the stem's centre to the far stem's, over the "
                 "x-height: where the springing run stands once clear of the junction, "
                 "the row $shoulder.entry_angle is solved against")}
    for letter in ("n", "h")
})

DOMAINS.update({
    f"{letter}_arch_spring_over_{ref}": {
        "axis": "v", "cross_subject": False, "domain": "v-position", "space": "centreline",
        "reference": ref.replace("_", " "), "subject": letter,
        "note": (f"the centre of the superellipse quadrant the {letter}'s arch rises from "
                 "its springing stem in (the skeleton's ridge at 0.2, 0.3, 0.4 and 0.5 "
                 "of the way across, fitted), as a distance from the arch's "
                 f"via-opposite frame extreme over the {ref.replace('_', ' ')}: "
                 "$shoulder.spring's own quantity")}
    for letter, ref, _ in PROFILED
})
DOMAINS.update({
    f"{letter}_arch_spring_exponent": {
        "axis": "none", "cross_subject": False, "domain": "ratio", "space": "centreline",
        "reference": "none (a superellipse exponent)", "subject": letter,
        "note": (f"the exponent n of the superellipse quadrant the {letter}'s arch rises "
                 "from its springing stem in, fitted with its centre; "
                 "`shoulder.squareness` is (n - 2) / 4 and this is its envelope's "
                 "quantity -- below 2 the quadrant is rounder than an ellipse, which "
                 "is where every class reads")}
    for letter, _, _ in PROFILED
})
DOMAINS.update({
    f"{letter}_arch_ridge_at_far_fifth_over_{ref}": {
        "axis": "v", "cross_subject": False, "domain": "v-position", "space": "centreline",
        "reference": ref.replace("_", " "), "subject": letter,
        "note": (f"the height of the {letter}'s arch's centreline (the skeleton's ridge) a "
                 "fifth of the way from the FAR stem's centre to the springing stem's, "
                 f"over the {ref.replace('_', ' ')}: where the far quadrant stands once "
                 "clear of the far junction, the row $shoulder.descent is solved against")}
    for letter, ref, _ in PROFILED
})

#: the reproduction guard's table, filled from the first run over the
#: replication set (see the module docstring).
EXPECTED: Dict[str, Dict[str, float]] = {'U_arch_ridge_at_far_fifth_over_cap_height': {'geometric-representative': 0.1023,
                                               'grotesque-representative': 0.0883,
                                               'humanist-representative': 0.099,
                                               'serif-representative': 0.0738},
 'U_arch_spring_exponent': {'geometric-representative': 2.0,
                            'grotesque-representative': 2.0,
                            'humanist-representative': 2.2,
                            'serif-representative': 2.45},
 'U_arch_spring_over_cap_height': {'geometric-representative': 0.6616,
                                   'grotesque-representative': 0.7319,
                                   'humanist-representative': 0.6745,
                                   'serif-representative': 0.6364},
 'h_arch_ridge_at_far_fifth_over_x_height': {'geometric-representative': 0.9014,
                                             'grotesque-representative': 0.9083,
                                             'humanist-representative': 0.9213,
                                             'serif-representative': 0.9362},
 'h_arch_ridge_at_fifth_over_x_height': {'geometric-representative': 0.863014,
                                         'grotesque-representative': 0.844371,
                                         'humanist-representative': 0.851543,
                                         'serif-representative': 0.808344},
 'h_arch_spring_exponent': {'geometric-representative': 2.0,
                            'grotesque-representative': 1.9,
                            'humanist-representative': 1.75,
                            'serif-representative': 1.55},
 'h_arch_spring_over_x_height': {'geometric-representative': 0.537,
                                 'grotesque-representative': 0.5282,
                                 'humanist-representative': 0.6087,
                                 'serif-representative': 0.5709},
 'h_inner_spring_over_x_height': {'geometric-representative': 0.646188,
                                  'grotesque-representative': 0.829606,
                                  'humanist-representative': 0.866732,
                                  'serif-representative': 0.7501},
 'h_shoulder_notch_over_lc_stem': {'geometric-representative': 1.141277,
                                   'grotesque-representative': 1.132235,
                                   'humanist-representative': 0.839113,
                                   'serif-representative': 1.155549},
 'm_inner_spring_over_x_height': {'geometric-representative': 0.674263,
                                  'grotesque-representative': 0.741409,
                                  'humanist-representative': 0.725326,
                                  'serif-representative': 0.736926},
 'm_shoulder_notch_over_lc_stem': {'geometric-representative': 1.340718,
                                   'grotesque-representative': 1.248141,
                                   'humanist-representative': 1.179959,
                                   'serif-representative': 1.17775},
 'n_arch_ridge_at_far_fifth_over_x_height': {'geometric-representative': 0.9012,
                                             'grotesque-representative': 0.9085,
                                             'humanist-representative': 0.9184,
                                             'serif-representative': 0.9318},
 'n_arch_ridge_at_fifth_over_x_height': {'geometric-representative': 0.862904,
                                         'grotesque-representative': 0.84608,
                                         'humanist-representative': 0.852293,
                                         'serif-representative': 0.819328},
 'n_arch_spring_exponent': {'geometric-representative': 2.15,
                            'grotesque-representative': 1.85,
                            'humanist-representative': 1.65,
                            'serif-representative': 1.5},
 'n_arch_spring_over_x_height': {'geometric-representative': 0.4779,
                                 'grotesque-representative': 0.5628,
                                 'humanist-representative': 0.6458,
                                 'serif-representative': 0.6188},
 'n_inner_spring_over_x_height': {'geometric-representative': 0.648634,
                                  'grotesque-representative': 0.815578,
                                  'humanist-representative': 0.74462,
                                  'serif-representative': 0.753714},
 'n_shoulder_notch_over_lc_stem': {'geometric-representative': 1.140804,
                                   'grotesque-representative': 1.21811,
                                   'humanist-representative': 0.912558,
                                   'serif-representative': 1.144396},
 'r_shoulder_notch_over_lc_stem': {'geometric-representative': 1.713477,
                                   'grotesque-representative': 1.044442,
                                   'humanist-representative': 1.224397,
                                   'serif-representative': 1.633315},
 'u_arch_ridge_at_far_fifth_over_x_height': {'geometric-representative': 0.0988,
                                             'grotesque-representative': 0.095,
                                             'humanist-representative': 0.0816,
                                             'serif-representative': 0.0672},
 'u_arch_spring_exponent': {'geometric-representative': 1.95,
                            'grotesque-representative': 1.75,
                            'humanist-representative': 1.7,
                            'serif-representative': 1.35},
 'u_arch_spring_over_x_height': {'geometric-representative': 0.5479,
                                 'grotesque-representative': 0.6003,
                                 'humanist-representative': 0.6308,
                                 'serif-representative': 0.6574}}

_COLUMNS = 200


def _outer(gg):
    def area(c):
        return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(c, c[1:] + c[:1]))) / 2.0
    return max(gg.contours, key=area)


def _resample(contour, step: float) -> np.ndarray:
    pts = [tuple(p) for p in contour]
    pts.append(pts[0])
    out = [pts[0]]
    carry = 0.0
    for a, b in zip(pts, pts[1:]):
        d = ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5
        if d == 0.0:
            continue
        t = carry
        while t <= d:
            out.append((a[0] + (b[0] - a[0]) * t / d, a[1] + (b[1] - a[1]) * t / d))
            t += step
        carry = t - d
    return np.array(out)


def notch(profile, letter: str) -> Optional[Tuple[float, Optional[float]]]:
    gg = profile.g(letter)
    if gg is None or gg.bounds is None or not profile.xh or not profile.lc_stem:
        return None
    stem, xh = profile.lc_stem, profile.xh
    x0, y0, x1, y1 = gg.bounds
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return None
    pts = _resample(_outer(gg), stem / 40.0)
    band = pts[(pts[:, 1] > 0.3 * xh) & (pts[:, 1] < 0.5 * xh) & (pts[:, 0] < x0 + 0.5 * (x1 - x0))]
    if not len(band):
        return None
    stem_right = float(band[:, 0].max())
    right = pts[pts[:, 0] > stem_right]
    if not len(right):
        return None
    crown = right[np.argmax(right[:, 1])]
    if crown[0] <= stem_right - 0.1 * stem:
        return None
    columns = np.linspace(stem_right - 0.1 * stem, float(crown[0]), _COLUMNS)
    tops = []
    for x in columns:
        runs = gg.v_runs(x)
        tops.append(max(r[1] for r in runs) if runs else float("nan"))
    tops = np.array(tops)
    if np.all(np.isnan(tops)):
        return None
    depth = (float(crown[1]) - float(np.nanmin(tops))) / stem
    notch_y = float(np.nanmin(tops))
    on_stem = pts[(np.abs(pts[:, 0] - stem_right) < stem / 20.0) & (pts[:, 1] < notch_y)]
    inner = float(on_stem[:, 1].max()) / xh if len(on_stem) else None
    return (round(depth if depth >= 0.02 else 0.0, 6), None if inner is None else round(inner, 6))


def ridge_at_fifth(profile, letter: str) -> Optional[float]:
    """The arch's centreline height a fifth of the way across (METHOD)."""
    gg = profile.g(letter)
    if gg is None or gg.bounds is None or not profile.xh or not profile.lc_stem:
        return None
    x0, y0, x1, y1 = gg.bounds
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return None
    xh = profile.xh
    size = skeleton.STEPS
    scale = (size - 8) / max(x1 - x0, y1 - y0)
    skel = skeleton.thin(skeleton.raster(gg, size))
    rows, _cols = skel.shape
    ys, xs = np.nonzero(skel)
    fx = x0 + (xs - 4) / scale
    fy = y0 + (rows - 4 - ys) / scale
    low = (fy > 0.1 * xh) & (fy < 0.4 * xh)
    half = x0 + 0.5 * (x1 - x0)
    left, right = fx[low & (fx < half)], fx[low & (fx > half)]
    if not len(left) or not len(right):
        return None
    left_x, right_x = float(np.median(left)), float(np.median(right))
    gap = right_x - left_x
    if gap <= 0:
        return None
    column = np.abs(fx - (left_x + 0.2 * gap)) < 0.02 * gap
    heights = fy[column & (fy > 0.45 * xh)]
    if not len(heights):
        return None
    return round(float(heights.max()) / xh, 6)


def ridge_profile(profile, letter: str, reference: float, hangs: bool
                  ) -> Optional[Dict[float, float]]:
    """The arch's ridge height at the seven columns across the gap (METHOD)."""
    gg = profile.g(letter)
    if gg is None or gg.bounds is None or not reference or not profile.lc_stem:
        return None
    x0, y0, x1, y1 = gg.bounds
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return None
    size = skeleton.STEPS
    scale = (size - 8) / max(x1 - x0, y1 - y0)
    skel = skeleton.thin(skeleton.raster(gg, size))
    rows, _cols = skel.shape
    ys, xs = np.nonzero(skel)
    fx = x0 + (xs - 4) / scale
    fy = y0 + (rows - 4 - ys) / scale
    band = ((fy > 0.6 * reference) & (fy < 0.9 * reference)) if hangs \
        else ((fy > 0.1 * reference) & (fy < 0.4 * reference))
    half = x0 + 0.5 * (x1 - x0)
    left, right = fx[band & (fx < half)], fx[band & (fx > half)]
    if not len(left) or not len(right):
        return None
    left_x, right_x = float(np.median(left)), float(np.median(right))
    gap = right_x - left_x
    if gap <= 0:
        return None
    out: Dict[float, float] = {}
    for fraction in _PROFILE_COLUMNS:
        column = np.abs(fx - (left_x + fraction * gap)) < 0.02 * gap
        heights = fy[column & (fy < 0.55 * reference)] if hangs \
            else fy[column & (fy > 0.45 * reference)]
        if not len(heights):
            return None
        out[fraction] = float(heights.min() if hangs else heights.max()) / reference
    return out


def springing_quadrant(heights: Tuple[float, float, float, float]
                       ) -> Tuple[float, float]:
    """``(centre, exponent)`` of the quadrant through four crown-positive
    ridge heights at 0.6, 0.4, 0.2 and 0 of the semi-axis from the crown
    (METHOD: the springing quadrant)."""
    xs = np.array([0.6, 0.4, 0.2, 0.0])
    ys = np.array(heights, dtype=float)
    crown = ys[-1]
    semis = np.arange(0.05, 0.8, 0.0025)
    best: Optional[Tuple[float, float, float]] = None
    for exponent in np.arange(1.3, 3.0 + 1e-9, 0.05):
        shape = np.clip(1.0 - xs ** exponent, 0.0, None) ** (1.0 / exponent)
        model = crown - semis[:, None] + semis[:, None] * shape[None, :]
        rms = np.sqrt(np.mean((model - ys[None, :]) ** 2, axis=1))
        index = int(np.argmin(rms))
        if best is None or rms[index] < best[0]:
            best = (float(rms[index]), float(semis[index]), float(exponent))
    assert best is not None
    return (crown - best[1], best[2])


def arch_profile_rows(profile) -> Dict[str, float]:
    """The springing quadrant's centre and exponent, and the far fifth, for
    the four profiled arches (METHOD)."""
    out: Dict[str, float] = {}
    for letter, ref, hangs in PROFILED:
        reference = profile.cap if ref == "cap_height" else profile.xh
        columns = ridge_profile(profile, letter, reference, hangs)
        if columns is None:
            continue
        if hangs:
            # the springing stem is the RIGHT one and the arch hangs: read
            # the columns from the right, as distances from the top
            springing = tuple(1.0 - columns[c] for c in (0.8, 0.7, 0.6, 0.5))
            far = columns[0.2]
        else:
            springing = tuple(columns[c] for c in (0.2, 0.3, 0.4, 0.5))
            far = columns[0.8]
        centre, exponent = springing_quadrant(springing)
        out[f"{letter}_arch_spring_over_{ref}"] = round(float(centre), 6)
        out[f"{letter}_arch_spring_exponent"] = round(float(exponent), 6)
        out[f"{letter}_arch_ridge_at_far_fifth_over_{ref}"] = round(float(far), 6)
    return out


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    out.update(arch_profile_rows(profile))
    for letter in ("n", "h"):
        value = ridge_at_fifth(profile, letter)
        if value is not None:
            out[f"{letter}_arch_ridge_at_fifth_over_x_height"] = value
    for letter in LETTERS:
        value = notch(profile, letter)
        if value is None:
            continue
        depth, inner = value
        out[f"{letter}_shoulder_notch_over_lc_stem"] = depth
        if inner is not None and letter != "r":
            out[f"{letter}_inner_spring_over_x_height"] = inner
    return out


class ShoulderNotch(probe.Probe):
    """The shoulder's notch: where the arch's outer edge leaves the stem."""

    module = "measure_shoulder_notch"
    batch = "shoulder-notch"
    out = "shoulder_notch.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("the shoulder's notch -- how far below the crown an arch's outer "
                  "edge leaves its stem -- on n, h, m and r, in lowercase stems; the "
                  "inner springing; the arch's centreline a fifth of the way across; "
                  "and the springing quadrant the centreline rises in -- its centre "
                  "and exponent -- with the far fifth, on n, h, u and U")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {label:26s} {klass:10s} {len(row)} reading(s)", flush=True)


PROBE = ShoulderNotch()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
