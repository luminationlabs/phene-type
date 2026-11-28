#!/usr/bin/env python3
"""Official probe: the asterisk, in both of its forms.

What this probe is for
----------------------
The asterisk is spokes radiating from one point, and the population draws it
two ways: five spokes (72 degrees apart) or six (60 degrees apart), always
with one spoke straight up and the mark mirror-symmetric about its own
centre column.  The project decided (2026-09-15) that the asterisk ships a
common default plus a tagged alternate, under the rule (``docs/PLAN.md``)
that no character ships with an unmeasured value -- so this
probe first says which form each face draws (``asterisk_five_pointed_share``
is the population's vote, and the default follows it), then measures each
form over the faces that draw it, and lastly reads the ink density at the
centre, which is the number the new junction kind the asterisk needs -- five
or more edge-ends at one point -- has to be banded on.

What is measured, and why each row exists
-----------------------------------------
Every row but the share comes in a ``five`` and a ``six`` reading, each over
its own subset of faces; ``<f>`` stands for either.

* **the box**: ``asterisk_<f>_ink_width_over_cap_height``,
  ``asterisk_<f>_top_``/``_foot_over_cap_height``.  The five-pointed foot
  is evidence (its lowest ink is the lower pair's tips, which the
  description places); the six-pointed foot is the bottom spoke's tip.
* **the centre**: ``asterisk_<f>_centre_v_over_cap_height``, the ink
  centroid's height, which is where the spokes meet on a mark whose spokes
  are equal; ``asterisk_<f>_centre_h_over_ink_width`` is the centroid's
  h, the evidence for the mirror symmetry (0.5 is exact), consumed by
  nothing.
* **the tips**: the top spoke's tip is at the centre column and the ink
  top; the upper pair's and the lower pair's tips are
  ``asterisk_<f>_upper_tip_h_over_ink_width`` / ``_v_over_cap_height`` and
  ``_lower_tip_``, the RIGHT tip of each pair (the left is its mirror),
  read as the mean of the pair's two readings folded about the centre.
* **the spokes' weight**: ``asterisk_<f>_spoke_over_lc_stem``, the chord a
  spoke cuts at 0.6 of its reach over the lowercase stem.  Evidence for the
  role that draws the spokes; consumed by nothing.
* **the centre's density**: ``asterisk_<f>_centre_density_ratio``, the
  mean ink coverage of a window 1.5 lowercase stems square centred on the
  centroid over the same window centred on the top spoke at 0.7 of its
  reach -- TEST-PLAN §b's junction-darkness probe, read on the reference
  faces so that the ``star`` junction kind's band is measured, as the
  cross's was at x's crossing, and not invented.

Pre-registration
----------------
``METHOD`` is the pre-registration document, written before the official
run; ``DOMAINS`` types every landed row and ``EXPECTED`` is the
reproduction guard's table over the replication set (one medoid per style
class, addressed by ROLE and never by face name).

    python tools/measure_asterisk.py --check   # reproduction guard
    python tools/measure_asterisk.py           # -> asterisk.json

The rows this probe produces reach ``verdicts.json`` through
``tools/regenerate_evidence.py``, which regenerates that artifact whole from
every probe's ``official_run()``.
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

import probe                                          # noqa: E402
import measure_wide as mw                             # noqa: E402

ROOT, WIDE, REFDATA = probe.ROOT, probe.WIDE, probe.REFDATA

#: the spoke census: the ink is sampled around a circle of this radius, as
#: a fraction of the ink width, about the ink box's centre; the number of
#: ink runs met around it is the number of spokes.
CENSUS_RADIUS = 0.38
CENSUS_STEPS = 720

#: the two forms' spoke spacings, degrees, and the tips each form states.
FORMS: Dict[str, Tuple[int, Tuple[float, ...]]] = {
    "five": (5, (72.0, 144.0)),
    "six": (6, (60.0, 120.0)),
}

#: where along a spoke's reach its chord is read, and where the density
#: probe's reference window sits.
SPOKE_STATION, REFERENCE_STATION = 0.6, 0.7

#: the density window's side, in lowercase stems (TEST-PLAN §b's
#: ``WINDOW_STEMS``), and the scanlines it is read on.
WINDOW_STEMS, WINDOW_LINES = 1.5, 64

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry is measure_wide.WideProfile's: the ink bounding "
        "box comes from the ORIGINAL outline (a BoundsPen on the uncleaned "
        "glyph) and the scanlines run from the same cached geometry every "
        "other probe reads.  Every quantity is a within-font ratio -- a "
        "length over the face's own cap height or lowercase stem, a position "
        "over the mark's own ink width, or a ratio of two of this module's "
        "own readings.  Vertical positions are font-unit heights above the "
        "BASELINE over cap height.  A face that does not draw the asterisk, "
        "or draws it with an empty outline, is absent from every row."),
    "the census": (
        "720 points around a circle of radius 0.38 of the ink width about "
        "the ink box's centre; the number of separate ink runs met around "
        "it is the spoke count.  A face reading five lands the `five` rows "
        "and one reading six the `six` rows; any other count lands only the "
        "share.  `asterisk_five_pointed_share` is 1 on a five-spoked face "
        "and 0 otherwise, so its population mean is the share of faces that "
        "draw the five-pointed form, which is what the default rests on."),
    "the centre and the tips": (
        "the centre is the ink's area centroid, read on 240 scanlines "
        "across the ink height.  Each spoke's direction is the middle of "
        "its run around the census circle, measured from the centroid; the "
        "top spoke is the one nearest 90 degrees, and every other spoke is "
        "matched to the form's expected angle from the top spoke (72 or 144 "
        "for five, 60, 120 or 180 for six) on either side.  A spoke's tip is "
        "the farthest ink point along the ray from the centroid in its "
        "direction, stepped one font unit at a time.  A pair's tip rows are "
        "the mean of the right tip's reading and the left tip's folded "
        "about the centroid's h; the h row is that fold added to 0.5."),
    "the spokes' weight": (
        "the angular width of the top spoke's run around a circle of 0.6 of "
        "its reach, converted to a chord (2 r sin(half the angle)), over "
        "the lowercase stem."),
    "the centre's density": (
        "TEST-PLAN §b's probe, read on the reference face: the mean ink "
        "coverage of a square window 1.5 lowercase stems on a side centred "
        "on the centroid, over the same window centred on the top spoke at "
        "0.7 of its reach, each coverage the mean over 64 scanlines of the "
        "ink length inside the window over its side."),
    "refusal": (
        "PRE-REGISTERED: a row whose reading the population does not settle "
        "-- fewer than the analyser's minimum n, or a verdict the kind its "
        "consumer needs cannot take -- holds its form back; a form the "
        "population does not settle is not shipped as an alternate on a "
        "value nothing measured."),
    "verdicts": (
        "tools/analyze_wide.py::analyse, run unmodified at the probe base's "
        "defaults: grain 'class', the tolerance ladder by domain."),
}


def _form_rows(form: str) -> Tuple[str, ...]:
    return (
        f"asterisk_{form}_ink_width_over_cap_height",
        f"asterisk_{form}_top_over_cap_height",
        f"asterisk_{form}_foot_over_cap_height",
        f"asterisk_{form}_centre_v_over_cap_height",
        f"asterisk_{form}_centre_h_over_ink_width",
        f"asterisk_{form}_upper_tip_h_over_ink_width",
        f"asterisk_{form}_upper_tip_v_over_cap_height",
        f"asterisk_{form}_lower_tip_h_over_ink_width",
        f"asterisk_{form}_lower_tip_v_over_cap_height",
        f"asterisk_{form}_spoke_over_lc_stem",
        f"asterisk_{form}_centre_density_ratio",
    )


#: the rows this probe lands, in the order it reports them.
LANDED: Tuple[str, ...] = (("asterisk_five_pointed_share",)
                           + _form_rows("five") + _form_rows("six"))


def _typing(form: str) -> Dict[str, Tuple[str, str, str, str, str]]:
    f = form
    return {
        f"asterisk_{f}_ink_width_over_cap_height": (
            "ink-width", "ink", "h", "cap height", f"the {f}-pointed asterisk's ink width"),
        f"asterisk_{f}_top_over_cap_height": (
            "v-position", "ink", "v", "cap height",
            f"the {f}-pointed asterisk's ink top: the top spoke's tip"),
        f"asterisk_{f}_foot_over_cap_height": (
            "v-position", "ink", "v", "cap height",
            f"the {f}-pointed asterisk's ink bottom"),
        f"asterisk_{f}_centre_v_over_cap_height": (
            "v-position", "ink", "v", "cap height",
            f"the {f}-pointed asterisk's centre: where its spokes meet, as the ink centroid"),
        f"asterisk_{f}_centre_h_over_ink_width": (
            "h-position", "ink", "h", "own ink width",
            f"the {f}-pointed asterisk's centroid across its width: the evidence "
            "for its mirror symmetry (0.5 is exact); consumed by nothing"),
        f"asterisk_{f}_upper_tip_h_over_ink_width": (
            "h-position", "ink", "h", "own ink width",
            f"the {f}-pointed asterisk's upper-right tip across its width"),
        f"asterisk_{f}_upper_tip_v_over_cap_height": (
            "v-position", "ink", "v", "cap height",
            f"the {f}-pointed asterisk's upper-right tip's height"),
        f"asterisk_{f}_lower_tip_h_over_ink_width": (
            "h-position", "ink", "h", "own ink width",
            f"the {f}-pointed asterisk's lower-right tip across its width"),
        f"asterisk_{f}_lower_tip_v_over_cap_height": (
            "v-position", "ink", "v", "cap height",
            f"the {f}-pointed asterisk's lower-right tip's height"),
        f"asterisk_{f}_spoke_over_lc_stem": (
            "ratio", "ink", "none", "the lowercase stem",
            f"the {f}-pointed asterisk's spoke chord over the lowercase stem: the "
            "answer to the role that draws the spokes; consumed by nothing"),
        f"asterisk_{f}_centre_density_ratio": (
            "ratio", "ink", "none", "its own spoke's window",
            f"ink density at the {f}-pointed asterisk's centre over a plain spoke's, "
            "TEST-PLAN section b's window: the band the star junction kind is "
            "held to"),
    }


_TYPING: Dict[str, Tuple[str, str, str, str, str]] = {
    "asterisk_five_pointed_share": (
        "ratio", "ink", "none", "none (a share)",
        "1 on a face drawing five spokes, 0 otherwise: the population's own "
        "share of the five-pointed form, which the default follows"),
    **_typing("five"), **_typing("six"),
}

DOMAINS: Dict[str, Dict[str, object]] = {
    name: {
        "axis": axis,
        "cross_subject": False,
        "domain": domain,
        "note": note,
        "reference": reference,
        "space": space,
        "subject": "asterisk",
    }
    for name, (domain, space, axis, reference, note) in _TYPING.items()
}

#: the rows measured over a SUBSET of the population, and what the subset is.
SUBSET: Dict[str, str] = {
    **{name: "the faces drawing a five-pointed asterisk" for name in _form_rows("five")},
    **{name: "the faces drawing a six-pointed asterisk" for name in _form_rows("six")},
}

#: the reproduction guard's table: this module's own `measure_face` over the
#: replication set, addressed by ROLE.  Filled from the first run of this
#: code over that set; it can only change if this code changes, or if the
#: population's own selection rule answers differently.
EXPECTED: Dict[str, Dict[str, float]] = {'asterisk_five_centre_density_ratio': {'geometric-representative': 1.986836,
                                        'serif-representative': 1.11716},
 'asterisk_five_centre_h_over_ink_width': {'geometric-representative': 0.499718,
                                           'serif-representative': 0.499819},
 'asterisk_five_centre_v_over_cap_height': {'geometric-representative': 0.794132,
                                            'serif-representative': 0.794774},
 'asterisk_five_foot_over_cap_height': {'geometric-representative': 0.599698,
                                        'serif-representative': 0.519254},
 'asterisk_five_ink_width_over_cap_height': {'geometric-representative': 0.418429,
                                             'serif-representative': 0.625454},
 'asterisk_five_lower_tip_h_over_ink_width': {'geometric-representative': 0.788304,
                                              'serif-representative': 0.804226},
 'asterisk_five_lower_tip_v_over_cap_height': {'geometric-representative': 0.627846,
                                               'serif-representative': 0.532682},
 'asterisk_five_pointed_share': {'geometric-representative': 1.0,
                                 'grotesque-representative': 0.0,
                                 'humanist-representative': 0.0,
                                 'serif-representative': 1.0},
 'asterisk_five_spoke_over_lc_stem': {'geometric-representative': 0.663385,
                                      'serif-representative': 0.712204},
 'asterisk_five_top_over_cap_height': {'geometric-representative': 1.0,
                                       'serif-representative': 1.119403},
 'asterisk_five_upper_tip_h_over_ink_width': {'geometric-representative': 0.96296,
                                              'serif-representative': 0.992789},
 'asterisk_five_upper_tip_v_over_cap_height': {'geometric-representative': 0.857849,
                                               'serif-representative': 0.894279},
 'asterisk_six_centre_density_ratio': {'grotesque-representative': 1.979952,
                                       'humanist-representative': 2.484099},
 'asterisk_six_centre_h_over_ink_width': {'grotesque-representative': 0.499977,
                                          'humanist-representative': 0.500052},
 'asterisk_six_centre_v_over_cap_height': {'grotesque-representative': 0.718924,
                                           'humanist-representative': 0.826565},
 'asterisk_six_foot_over_cap_height': {'grotesque-representative': 0.437584,
                                       'humanist-representative': 0.602233},
 'asterisk_six_ink_width_over_cap_height': {'grotesque-representative': 0.53557,
                                            'humanist-representative': 0.421493},
 'asterisk_six_lower_tip_h_over_ink_width': {'grotesque-representative': 0.954566,
                                             'humanist-representative': 0.961267},
 'asterisk_six_lower_tip_v_over_cap_height': {'grotesque-representative': 0.578185,
                                              'humanist-representative': 0.713216},
 'asterisk_six_spoke_over_lc_stem': {'grotesque-representative': 0.721242,
                                     'humanist-representative': 0.494611},
 'asterisk_six_top_over_cap_height': {'grotesque-representative': 1.0,
                                      'humanist-representative': 1.050942},
 'asterisk_six_upper_tip_h_over_ink_width': {'grotesque-representative': 0.954913,
                                             'humanist-representative': 0.961918},
 'asterisk_six_upper_tip_v_over_cap_height': {'grotesque-representative': 0.857992,
                                              'humanist-representative': 0.940136}}


# --------------------------------------------------------------------------
# geometry helpers
# --------------------------------------------------------------------------

def _inside(gg, x: float, y: float) -> bool:
    return any(lo <= x <= hi for lo, hi in gg.h_runs(y))


def _spoke_runs(gg, cx: float, cy: float, radius: float) -> List[Tuple[float, float]]:
    """The angular runs of ink around a circle, ``(start, end)`` in degrees."""
    inside = []
    for i in range(CENSUS_STEPS):
        a = 2.0 * math.pi * i / CENSUS_STEPS
        inside.append(_inside(gg, cx + radius * math.cos(a), cy + radius * math.sin(a)))
    runs: List[Tuple[float, float]] = []
    for i in range(CENSUS_STEPS):
        if inside[i] and not inside[i - 1]:
            j = i
            while inside[j % CENSUS_STEPS] and j < i + CENSUS_STEPS:
                j += 1
            runs.append((i * 360.0 / CENSUS_STEPS, j * 360.0 / CENSUS_STEPS))
    return runs


def _centroid(gg, box, lines: int = 240) -> Tuple[float, float]:
    x0, y0, x1, y1 = box
    area = mx = my = 0.0
    for i in range(lines):
        y = y0 + (y1 - y0) * (i + 0.5) / lines
        for lo, hi in gg.h_runs(y):
            length = hi - lo
            area += length
            mx += length * (lo + hi) / 2.0
            my += length * y
    if area <= 0:
        return (x0 + x1) / 2.0, (y0 + y1) / 2.0
    return mx / area, my / area


def _reach(gg, cx: float, cy: float, angle: float, limit: float) -> float:
    """How far ink runs from the centre along the ray at ``angle`` degrees."""
    dx, dy = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    reach = 0.0
    for t in range(1, int(limit) + 1):
        if _inside(gg, cx + t * dx, cy + t * dy):
            reach = float(t)
    return reach


def _coverage(gg, cx: float, cy: float, side: float) -> float:
    x0, x1 = cx - side / 2.0, cx + side / 2.0
    total = 0.0
    for i in range(WINDOW_LINES):
        y = cy - side / 2.0 + side * (i + 0.5) / WINDOW_LINES
        total += sum(max(0.0, min(hi, x1) - max(lo, x0)) for lo, hi in gg.h_runs(y))
    return total / (side * WINDOW_LINES)


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    cap, lcs = profile.cap, profile.lc_stem
    gg = profile.g("*")
    if not cap or gg is None or gg.bounds is None:
        return out
    x0, y0, x1, y1 = gg.bounds
    width, height = x1 - x0, y1 - y0
    if width <= 0 or height <= 0:
        return out
    cx, cy = _centroid(gg, gg.bounds)
    runs = _spoke_runs(gg, (x0 + x1) / 2.0, (y0 + y1) / 2.0, CENSUS_RADIUS * width)
    count = len(runs)
    out["asterisk_five_pointed_share"] = 1.0 if count == 5 else 0.0
    form = next((name for name, (spokes, _) in FORMS.items() if spokes == count), None)
    if form is None:
        return out
    f = form
    out[f"asterisk_{f}_ink_width_over_cap_height"] = round(width / cap, 6)
    out[f"asterisk_{f}_top_over_cap_height"] = round(y1 / cap, 6)
    out[f"asterisk_{f}_foot_over_cap_height"] = round(y0 / cap, 6)
    out[f"asterisk_{f}_centre_v_over_cap_height"] = round(cy / cap, 6)
    out[f"asterisk_{f}_centre_h_over_ink_width"] = round((cx - x0) / width, 6)
    # spoke directions from the centroid: the middle of each run, re-read as
    # a direction from the centroid rather than the box centre
    angles = []
    for start, end in runs:
        mid = math.radians((start + end) / 2.0)
        bx, by = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        px, py = bx + CENSUS_RADIUS * width * math.cos(mid), by + CENSUS_RADIUS * width * math.sin(mid)
        angles.append(math.degrees(math.atan2(py - cy, px - cx)) % 360.0)
    top = min(angles, key=lambda a: abs(a - 90.0))
    tips: Dict[str, List[Tuple[float, float]]] = {"upper": [], "lower": []}
    _spokes, expected = FORMS[form]
    for angle in angles:
        rel = (angle - top) % 360.0
        if rel == 0.0:
            continue
        fold = min(rel, 360.0 - rel)          # degrees from the top, either side
        which = min(("upper", "lower"), key=lambda k: abs(fold - expected[0 if k == "upper" else 1]))
        if abs(fold - expected[0 if which == "upper" else 1]) > 20.0:
            continue
        reach = _reach(gg, cx, cy, angle, width)
        tips[which].append((cx + reach * math.cos(math.radians(angle)),
                            cy + reach * math.sin(math.radians(angle))))
    for which, points in tips.items():
        if len(points) == 2:
            dx = sum(abs(px - cx) for px, _py in points) / 2.0
            v = sum(py for _px, py in points) / 2.0
            out[f"asterisk_{f}_{which}_tip_h_over_ink_width"] = round(0.5 + dx / width, 6)
            out[f"asterisk_{f}_{which}_tip_v_over_cap_height"] = round(v / cap, 6)
    top_reach = _reach(gg, cx, cy, top, width)
    if top_reach > 0:
        station = _spoke_runs(gg, cx, cy, SPOKE_STATION * top_reach)
        run = min(station, key=lambda r: abs(((r[0] + r[1]) / 2.0 - top + 180.0) % 360.0 - 180.0),
                  default=None)
        if run is not None and lcs:
            chord = 2.0 * SPOKE_STATION * top_reach * math.sin(math.radians((run[1] - run[0]) / 2.0))
            out[f"asterisk_{f}_spoke_over_lc_stem"] = round(chord / lcs, 6)
        if lcs:
            side = WINDOW_STEMS * lcs
            rx = cx + REFERENCE_STATION * top_reach * math.cos(math.radians(top))
            ry = cy + REFERENCE_STATION * top_reach * math.sin(math.radians(top))
            plain = _coverage(gg, rx, ry, side)
            if plain > 0:
                out[f"asterisk_{f}_centre_density_ratio"] = round(
                    _coverage(gg, cx, cy, side) / plain, 6)
    return {k: v for k, v in out.items() if v == v}


# --------------------------------------------------------------------------
# the probe
# --------------------------------------------------------------------------

class Asterisk(probe.Probe):
    """The asterisk, in both of its forms."""

    module = "measure_asterisk"
    batch = "asterisk"
    out = "asterisk.json"
    landed = LANDED
    order = "landed"
    subset = SUBSET
    #: `argmin` / `argmax` are the LABELS of the faces at a row's extremes,
    #: and no landed row may carry a face name (`tests/test_face_names.py`;
    #: a kept pair writes neutral ids).  Nothing reads them: a row's own
    #: `min` and `max` are the numbers.
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("the asterisk in its five- and six-pointed forms: which the "
                  "population draws, where each form's spokes reach, and the "
                  "ink density at the centre the star junction is banded on")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def official_run(self, **kw):
        """The base's run through ``analyse_landed``: the six-pointed rows are
        over the 27 faces that draw that form, which cannot clear half the
        population, and ``subset`` is what lands them flagged as what they
        are."""
        sweep = self.sweep()
        rows = self.analyse_landed(sweep.measures)
        landed = self.stamp(rows)
        dropped = self.dropped(landed)
        self.report(landed, dropped)
        return self.header(fonts=sweep.measures, classes=sweep.classes,
                           rows=landed, dropped_rows=dropped,
                           domains=self.domains_for(landed))

    def profile(self, label, klass, path, family):
        """The plainer wide profile: this probe reads boxes and scanlines."""
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {label:26s} {klass:10s} {len(row):2d} readings", flush=True)


PROBE = Asterisk()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
