#!/usr/bin/env python3
"""Official probe: the deepest nick in a glyph's outline, where strokes join.

What this probe is for
----------------------
The sign-off sheets show small notches and steps where strokes join
on the sans builds: a step at the double-storey a's foot, a nick where a
bowl's outer edge leaves a stem a few units short of the stem's own end
(g, q, b, d, p), a barb in a counter where a bowl curls off its stem (d, p,
the at sign).  The dimple gate (tests/test_shape_quality.py) reads the turn
of one edge of the six and the nine; nothing read a nick anywhere else.  A
nick is a short stretch of outline that runs out to one side of its own
chord and back across to the other -- a step, or a dent with a corner on
each side -- and a smooth curve, a single corner, a rounded corner or a
fillet never does that over a short stretch: each lies on one side of its
own chord.  This probe reads the deepest such stretch on the population's
ink, so "the references draw no nick this small" is a row and a build's
nick is judged against it.

Pre-registration
----------------
``METHOD`` is the pre-registration document, fixed before the first official
run.  ``EXPECTED`` is the reproduction guard's table over the replication set
(one medoid per style class, addressed by ROLE), filled from the first run.

    python tools/measure_join_nick.py --check   # reproduction guard
    python tools/measure_join_nick.py           # -> join_nick.json
"""
from __future__ import annotations

import math
import os
import sys
from typing import Dict, Optional, Sequence, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np                                    # noqa: E402

import probe                                          # noqa: E402
from measure_settling import SettlingProfile          # noqa: E402

#: the glyphs read: every letter on the sign-off sheets' list, and the other
#: bowl-on-stem letters that share the a's and the g's joins
GLYPHS: Tuple[Tuple[str, str], ...] = (
    ("a", "a"), ("b", "b"), ("d", "d"), ("g", "g"), ("p", "p"), ("q", "q"),
    ("y", "y"), ("G", "G"), ("K", "K"), ("Q", "Q"), ("R", "R"), ("@", "at"))

#: the stretch a nick is read over, and the step the outline is walked at,
#: both in the face's own lowercase stems
STRETCH, STEP = 0.125, 1.0 / 64.0

METHOD: Dict[str, str] = {
    "conventions": (
        "Geometry is measure_settling.SettlingProfile's always-simplified "
        "outline (`cg`): the glyph's contours with their overlaps removed, "
        "each curve flattened to 64 chords.  Every length is over the "
        "face's own lowercase stem (WideProfile.lc_stem).  A face that does "
        "not draw the glyph, or states no lowercase stem, is absent from "
        "its row."),
    "the nick": (
        "Each contour is resampled at equal arc-length steps of a "
        "sixty-fourth of a stem.  For every stretch of the contour an "
        "eighth of a stem long (eight steps), starting at every sample and "
        "wrapping round the closed contour, the samples' signed distances "
        "from the stretch's own chord are read; the stretch's nick is the "
        "SMALLER of its greatest distance on the left of the chord and its "
        "greatest distance on the right.  A stretch that lies on one side "
        "of its chord -- a straight run, a curve, a single corner, a "
        "rounded corner, a fillet -- reads 0; a step, or a dent with a "
        "corner on each side, reads up to half its depth.  The glyph's "
        "reading is the deepest nick on any of its contours, over the "
        "lowercase stem, rounded to four decimals."),
    "the rows": (
        "`<glyph>_outline_nick_over_lc_stem` for a, b, d, g, p, q, y, G, K, "
        "Q, R and the at sign (`at_`)."),
    "the decision rule": (
        "Fixed before the first run.  A build honours a row when its own "
        "reading, by this instrument, lies within its class's standard "
        "deviation of the class mean."),
}

LANDED: Tuple[str, ...] = tuple(f"{key}_outline_nick_over_lc_stem"
                                for _ch, key in GLYPHS)

DOMAINS: Dict[str, Dict[str, object]] = {
    f"{key}_outline_nick_over_lc_stem": {
        "axis": "none", "cross_subject": False, "domain": "length",
        "space": "ink", "reference": "lowercase stem", "subject": key,
        "note": (f"the deepest nick in the {key}'s outline: over every "
                 "stretch an eighth of a stem long, the smaller of the "
                 "outline's greatest distances on the two sides of the "
                 "stretch's chord, over the lowercase stem -- 0 for a "
                 "curve, a corner or a fillet, up to half its depth for a step")}
    for _ch, key in GLYPHS}

#: the reproduction guard's table, filled from the first run over the
#: replication set (see the module docstring).
EXPECTED: Dict[str, Dict[str, float]] = {
    "G_outline_nick_over_lc_stem": {"geometric-representative": 0.0, "grotesque-representative": 0.0, "humanist-representative": 0.0001, "serif-representative": 0.0},
    "K_outline_nick_over_lc_stem": {"geometric-representative": 0.0, "grotesque-representative": 0.0, "humanist-representative": 0.0008, "serif-representative": 0.0},
    "Q_outline_nick_over_lc_stem": {"geometric-representative": 0.0, "grotesque-representative": 0.0, "humanist-representative": 0.0, "serif-representative": 0.0002},
    "R_outline_nick_over_lc_stem": {"geometric-representative": 0.0, "grotesque-representative": 0.0, "humanist-representative": 0.0005, "serif-representative": 0.0002},
    "a_outline_nick_over_lc_stem": {"geometric-representative": 0.0, "grotesque-representative": 0.0018, "humanist-representative": 0.0001, "serif-representative": 0.0002},
    "at_outline_nick_over_lc_stem": {"geometric-representative": 0.0003, "grotesque-representative": 0.0005, "humanist-representative": 0.0006, "serif-representative": 0.0007},
    "b_outline_nick_over_lc_stem": {"geometric-representative": 0.0, "grotesque-representative": 0.0, "humanist-representative": 0.0, "serif-representative": 0.0},
    "d_outline_nick_over_lc_stem": {"geometric-representative": 0.0, "grotesque-representative": 0.0, "humanist-representative": 0.0002, "serif-representative": 0.0},
    "g_outline_nick_over_lc_stem": {"geometric-representative": 0.0, "grotesque-representative": 0.0, "humanist-representative": 0.0005, "serif-representative": 0.0004},
    "p_outline_nick_over_lc_stem": {"geometric-representative": 0.0, "grotesque-representative": 0.0, "humanist-representative": 0.0, "serif-representative": 0.0},
    "q_outline_nick_over_lc_stem": {"geometric-representative": 0.0, "grotesque-representative": 0.0, "humanist-representative": 0.0003, "serif-representative": 0.0},
    "y_outline_nick_over_lc_stem": {"geometric-representative": 0.0, "grotesque-representative": 0.0, "humanist-representative": 0.0002, "serif-representative": 0.0002},
}


def _resample(contour: Sequence[Tuple[float, float]], step: float) -> np.ndarray:
    """The closed contour at equal arc-length steps of about ``step``."""
    points = np.asarray(contour, dtype=float)
    points = np.vstack([points, points[:1]])
    lengths = np.hypot(*np.diff(points, axis=0).T)
    walked = np.concatenate([[0.0], np.cumsum(lengths)])
    total = float(walked[-1])
    count = max(int(total / step), 8)
    at = np.linspace(0.0, total, count, endpoint=False)
    return np.stack([np.interp(at, walked, points[:, 0]),
                     np.interp(at, walked, points[:, 1])], axis=1)


def contour_nick(contour: Sequence[Tuple[float, float]], stem: float
                 ) -> Tuple[float, Optional[Tuple[float, float]]]:
    """The deepest nick on one closed contour, in font units, and where."""
    samples = _resample(contour, stem * STEP)
    count = len(samples)
    span = int(round(STRETCH / STEP))
    if count < span + 2:
        return 0.0, None
    index = (np.arange(count)[:, None] + np.arange(span + 1)[None, :]) % count
    windows = samples[index]                       # (count, span + 1, 2)
    chord = windows[:, -1, :] - windows[:, 0, :]
    length = np.hypot(chord[:, 0], chord[:, 1])
    ok = length > 1e-9
    normal = np.zeros_like(chord)
    normal[ok, 0] = -chord[ok, 1] / length[ok]
    normal[ok, 1] = chord[ok, 0] / length[ok]
    offsets = np.einsum("wkd,wd->wk", windows - windows[:, :1, :], normal)
    nick = np.minimum(offsets.max(axis=1), -offsets.min(axis=1))
    nick[~ok] = 0.0
    best = int(np.argmax(nick))
    where = tuple(float(v) for v in windows[best, span // 2])
    return float(nick[best]), where


def glyph_nick(contours, stem: float) -> Tuple[float, Optional[Tuple[float, float]]]:
    """The deepest nick on any of a glyph's contours, over the stem."""
    best: Tuple[float, Optional[Tuple[float, float]]] = (0.0, None)
    for contour in contours:
        if len(contour) < 3:
            continue
        depth, where = contour_nick(contour, stem)
        if depth > best[0]:
            best = (depth, where)
    return best[0] / stem, best[1]


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    stem = profile.lc_stem
    if not stem:
        return out
    for ch, key in GLYPHS:
        g = profile.cg(ch)
        if g is None or g.bounds is None or not g.contours:
            continue
        value, _where = glyph_nick(g.contours, stem)
        out[f"{key}_outline_nick_over_lc_stem"] = round(value, 4)
    return out


class JoinNick(probe.Probe):
    """The deepest nick in a glyph's outline, where strokes join."""

    module = "measure_join_nick"
    batch = "join-nick"
    out = "join_nick.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("the deepest nick -- a step, or a dent cornered on both "
                  "sides -- an eighth of a stem long or shorter in the "
                  "outlines of the letters whose strokes join on the "
                  "sign-off sheets' list")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return SettlingProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {klass:15s} {len(row)} reading(s)", flush=True)


PROBE = JoinNick()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
