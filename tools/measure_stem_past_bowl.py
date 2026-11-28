#!/usr/bin/env python3
"""Official probe: how far a stem's free end stands past where its bowl's
outer edge leaves it.

What this probe is for
----------------------
Where a bowl meets its stem at the stem's free end -- b's and d's foot, p's
and q's top, the double-storey a's foot -- the bowl's OUTER edge leaves the
stem's side some way short of the stem's own end, and the stretch of stem
between is a spur.  On the sans builds that stretch is a stub a few units
long (0.10 of a stem on b d p q, 0.31-0.40 on the a): the nick
tools/measure_join_nick.py reads, and the nub on the sheet at the a's
foot.  Filling the stub reads as a clean join to that probe but leaves the
population's bowl-branch reader (tools/measure_bowl_density.py) one
skeleton meeting short, because the references draw a SPUR there and not a
merge.  How long that spur is had no row: the attach-band rows
(`<l>_attach_lo_over_x_height`) read the counter's side of the join, and
`b_foot_spur_over_lc_stem` reads ink past the stem's far side.  This probe
reads the bowl's side.

Pre-registration
----------------
``METHOD`` is the pre-registration document, fixed before the first official
run.  ``EXPECTED`` is the reproduction guard's table over the replication set
(one medoid per style class, addressed by ROLE), filled from the first run.

    python tools/measure_stem_past_bowl.py --check   # reproduction guard
    python tools/measure_stem_past_bowl.py           # -> stem_past_bowl.json
"""
from __future__ import annotations

import os
import sys
from typing import Dict, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import probe                                          # noqa: E402
import measure_wide as mw                             # noqa: E402

#: letter -> (which end of the stem the bowl meets, the stem's side of the ink)
SITES: Dict[str, Tuple[str, str]] = {
    "a": ("foot", "right"), "b": ("foot", "left"), "d": ("foot", "right"),
    "p": ("top", "left"), "q": ("top", "right")}

#: the column outside the stem's edge, and the readings kept, in stems
OUTSIDE, LOWEST, HIGHEST = 0.05, 0.0, 2.0

METHOD: Dict[str, str] = {
    "conventions": (
        "Geometry is measure_wide.WideProfile's glyph (its overlap-removed "
        "outline where the raw one overlaps); vertical ink runs are its "
        "exact scanline runs.  Every length is over the face's own "
        "lowercase stem (WideProfile.lc_stem).  A face that does not draw "
        "the letter, or states no x-height or lowercase stem, is absent."),
    "the stem": (
        "Located by one horizontal scanline that crosses the stem alone: "
        "for b and d halfway between the x-height and the glyph's ink top, "
        "for p and q halfway between the glyph's ink bottom and the "
        "baseline, for the a at 0.72 of the x-height, between its bowl and "
        "its hook.  The stem is that scanline's first ink run on b and p "
        "and its last on a, d and q; its centre is the run's midpoint and "
        "its bowl-side edge the run's end that faces the bowl."),
    "the reading": (
        "Two vertical scanlines: one at the stem's centre, one a twentieth "
        "of a stem outside its bowl-side edge.  At a FOOT (a, b, d) the "
        "stem's end is the lowest ink at the centre and the bowl's outer "
        "edge the lowest ink outside; at a TOP (p, q) the stem's end is the "
        "highest ink at the centre and the bowl's edge the highest ink "
        "outside.  The reading is the distance from the stem's end to the "
        "bowl's edge, over the lowercase stem, rounded to four decimals: 0 "
        "where the bowl's edge runs into the stem's end corner, a stem or "
        "so where the stem stands on as a spur.  A reading outside 0 to 2 "
        "stems is a scanline that found another feature (a tail, a "
        "descender's own curve) and the face is absent from that row."),
    "the rows": (
        "`<letter>_stem_past_bowl_over_lc_stem` for a, b, d, p and q."),
    "the decision rule": (
        "Fixed before the first run.  A build honours a row when its own "
        "reading, by this instrument, lies within its class's standard "
        "deviation of the class mean."),
}

LANDED: Tuple[str, ...] = tuple(f"{ch}_stem_past_bowl_over_lc_stem" for ch in SITES)

DOMAINS: Dict[str, Dict[str, object]] = {
    f"{ch}_stem_past_bowl_over_lc_stem": {
        "axis": "v", "cross_subject": False, "domain": "length", "space": "ink",
        "reference": "lowercase stem", "subject": ch,
        "note": (f"how far the {ch}'s stem stands past where its bowl's outer "
                 f"edge leaves its side, at the stem's {end}: the spur the "
                 "join leaves, over the lowercase stem -- 0 where the bowl's "
                 "edge runs into the stem's end corner")}
    for ch, (end, _side) in SITES.items()}

#: the reproduction guard's table, filled from the first run over the
#: replication set (see the module docstring).
EXPECTED: Dict[str, Dict[str, float]] = {
    "a_stem_past_bowl_over_lc_stem": {"geometric-representative": 0.6417, "grotesque-representative": 0.804, "humanist-representative": 0.6221, "serif-representative": 0.8319},
    "b_stem_past_bowl_over_lc_stem": {"geometric-representative": 0.9975, "grotesque-representative": 0.9611, "humanist-representative": 0.6014, "serif-representative": 0.9866},
    "d_stem_past_bowl_over_lc_stem": {"geometric-representative": 0.9975, "grotesque-representative": 0.9611, "humanist-representative": 0.7873, "serif-representative": 1.0053},
    "p_stem_past_bowl_over_lc_stem": {"geometric-representative": 0.9959, "grotesque-representative": 0.9944, "humanist-representative": 0.7615, "serif-representative": 0.9793},
    "q_stem_past_bowl_over_lc_stem": {"geometric-representative": 0.9959, "grotesque-representative": 0.9944, "humanist-representative": 0.5146, "serif-representative": 0.7278},
}


def stem_past_bowl(profile, ch: str) -> Optional[float]:
    """The reading for one letter (METHOD), or ``None``."""
    end, side = SITES[ch]
    g = profile.g(ch)
    stem = profile.lc_stem
    if g is None or g.bounds is None or not stem or not profile.xh:
        return None
    x0, y0, x1, y1 = g.bounds
    if ch in "bd":
        level = 0.5 * (profile.xh + y1)
    elif ch in "pq":
        level = 0.5 * (y0 + 0.0)
    else:
        level = 0.72 * profile.xh
    runs = g.h_runs(level)
    if not runs:
        return None
    left, right = runs[0] if ch in "bp" else runs[-1]
    centre = 0.5 * (left + right)
    outside = (right + OUTSIDE * stem) if side == "left" else (left - OUTSIDE * stem)
    at_centre, at_outside = g.v_runs(centre), g.v_runs(outside)
    if not at_centre or not at_outside:
        return None
    if end == "foot":
        value = min(a for a, _b in at_outside) - min(a for a, _b in at_centre)
    else:
        value = max(b for _a, b in at_centre) - max(b for _a, b in at_outside)
    value /= stem
    if not LOWEST <= value <= HIGHEST:
        return None
    return value


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    for ch in SITES:
        value = stem_past_bowl(profile, ch)
        if value is not None:
            out[f"{ch}_stem_past_bowl_over_lc_stem"] = round(value, 4)
    return out


class StemPastBowl(probe.Probe):
    """How far a stem's free end stands past where its bowl leaves it."""

    module = "measure_stem_past_bowl"
    batch = "stem-past-bowl"
    out = "stem_past_bowl.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("how far a stem's free end stands past where its bowl's "
                  "outer edge leaves it, at a b d's foot and p q's top")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {klass:15s} {len(row)} reading(s)", flush=True)


PROBE = StemPastBowl()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
