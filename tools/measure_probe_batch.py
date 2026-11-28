#!/usr/bin/env python3
"""Official probes for the probe-and-congruence group.

Five groups of probes, run over the wide reference corpus with the same raster
and outline machinery ``tools/measure_wide.py`` and ``tools/measure_settling.py``
use, and landed into ``refdata/wide/verdicts.json`` /
``domains.json`` under the same discipline as
``tools/measure_digit_variants.py``:

``n_vs_u_* / n_vs_h_*``
    the u <- n and h <- n congruence question.  Template:
    ``SettlingProfile.m_mirror_defects`` (the ``b_vs_<x>_*`` family that
    warrants b -> d/p/q).
``one_* / five_* / seven_diag_*``
    the bow question seven.yaml defers ("WHY NOT one AND five TOO ... Probes
    for them are on the wishlist").  Three quantities per limb -- the
    run-midpoint centreline seven's shipped row states, and the limb's two ink
    EDGES -- because a path bow moves both edges together and a taper moves
    one, and the shipped centreline row alone cannot tell them apart.
    Seven's own diagonal is measured the same three ways as the CONTROL; its
    shipped row is not touched.
``Y_crotch_over_cap_height`` / ``j_stem_axis_over_ink_width`` / ``one_arm_over_cap_height``
    the three ``provisional()`` tunables admitted through the counted door,
    each of whose neutral has been sitting under a pre-registered key with no
    probe behind it.
``w_vertex_spread_over_ink_width``
    w's vertex spread: the probe measures the HALF-SPREAD FROM THE DETECTED
    SYMMETRY AXIS, not the full vertex-to-vertex spread, so it is one-to-one
    with the construct's own quantity.
``l_turn_v_over_x_height`` / ``l_tail_waypoint_{h,v}_*``
    the tailed-l seeds.  ``l_tail_terminal_over_x_height`` already exists in
    the bound artifact and is NOT re-measured here; the evidence ladder is
    run on it in the corpus.

Pre-registration
----------------
``METHOD`` below was written before the official run and is the
pre-registration document; ``--check`` asserts this code reproduces the
published numbers over the wide .ttf census set exactly.

Three populations, deliberately distinguished:

* the **wide .ttf census set** -- the 68 ``refdata/wide/*.ttf`` faces, which
  is what the aggregates are pre-registered over.  ``--check`` is about
  this set and this set only, and every number it asserts is an AGGREGATE
  (n / min / mean / max, or a count): no face is named.
* the **replication set** -- one medoid per style class, chosen by the
  population's own selection rule and addressed by ROLE
  (``grotesque-representative``, ``humanist-representative``,
  ``geometric-representative``, ``serif-representative``), resolved at run
  time by ``tools/replication.py``.  ``--verify``'s per-role table is over
  this set.
* the **bound population** -- the 72-face text-face population, which is
  the population ``verdicts.json`` states and the evidence checker binds.
  Every verdict row is over that population.

    python tools/measure_probe_batch.py --verify   # the per-role table
    python tools/measure_probe_batch.py --check    # reproduction guard
    python tools/measure_probe_batch.py            # -> probe-batch.json

The rows this probe produces reach ``verdicts.json`` through
``tools/regenerate_evidence.py``, which regenerates that artifact whole from
every probe's ``official_run()``.
"""
from __future__ import annotations

import glob
import json
import math
import os
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

import probe                                                   # noqa: E402
import measure_wide as mw                                      # noqa: E402
import measure_settling as ms                                  # noqa: E402
import replication                                             # noqa: E402
from measure_settling import (                                 # noqa: E402
    SettlingProfile, Xform, aligned_transform, ink_defect, skeleton_defect,
    stem_anchor,
)

ROOT, WIDE, REFDATA = mw.ROOT, mw.WIDE, mw.REFDATA

METHOD = {
    "conventions": (
        "Geometry comes from SettlingProfile.cg() (always overlap-simplified, "
        "the module docstring of measure_settling.py explains why).  Every "
        "quantity is a within-glyph ratio over the glyph's own ink box or "
        "over the suite's named x-height / lowercase-stem references; no font "
        "metric enters otherwise."),
    "n_vs_u/h": (
        "n is carried onto the target by aligned_transform(): the two stems "
        "are brought together at 0.50 x-height and NOTHING is scaled, exactly "
        "as the b -> d/p/q family does.  The comparison band is [0.02, 0.98] "
        "x-height for both targets -- h's ascender is outside it by "
        "construction, as b's is in the b -> p comparison.  u takes "
        "`rotate180`; h takes `identity`, a new alignment kind with no "
        "reflection (ay=1, by=0) and stems aligned left-to-left, which is the "
        "transform h <- n would need since h is n with its stem carried to "
        "the ascender and nothing else moved.  Three rows per target: "
        "1 - IoU over the band (`_mirror_ink_defect`), the run-midpoint "
        "residual over the lowercase stem (`_skeleton_rms_over_lc_stem`), and "
        "the fraction of scanlines on which the two disagree about how many "
        "strokes there are (`_skeleton_runcount_mismatch`)."),
    "bow": (
        "The tracked limb is sampled, a chord is drawn between the first and "
        "last sampled points, and the reported number is the largest SIGNED "
        "perpendicular deviation over the chord length, sign by "
        "((bx-ax)*(py-ay) - (by-ay)*(px-ax))/L -- positive = left of the "
        "direction a->b.  THREE quantities per limb: the run-midpoint "
        "centreline (`_bow_over_chord`, the quantity seven's shipped row "
        "states), the limb's outer ink edge (`_outer_bow_over_chord`) and its "
        "inner ink edge (`_inner_bow_over_chord`).  A path bow moves both "
        "edges together; a taper moves one, and the centreline alone cannot "
        "tell them apart -- a face can draw the 1's flag as a wedge whose "
        "medial axis curves while the stroke's own path does not."),
    "seven_diag_bow": (
        "THE CONTROL.  Seven's diagonal, measured the same three ways, over "
        "the rows at 0.06..0.78 of the ink height on which the 7 shows "
        "exactly one ink run -- measure_wide.m_seven's own band.  Ordered "
        "bottom -> top, so positive = bowed left, seven.yaml's own sign.  The "
        "shipped `seven_bow_over_chord` row is NOT touched by this batch; "
        "these two rows exist so the one/five result can be read against a "
        "limb the corpus already knows to be bowed."),
    "one_bow": (
        "The flag band is the rows on which the 1 shows exactly two ink runs; "
        "a face qualifies with at least 10 such rows spanning at least 0.05 "
        "of the ink height, the band's top above 0.40 of it so a foot serif "
        "cannot claim it.  Sampling is by COLUMN across the flag's own h-span "
        "(ink-left to the stem's left edge inside the band), inset 15% at "
        "each end so neither the cut terminal nor the merge into the stem is "
        "sampled; at each column the flag's ink run gives its top (outer), "
        "its bottom (inner) and their mean (centre).  Ordered left -> right, "
        "so positive = bowed UP.  SUBSET POPULATION: a 1 that never shows two "
        "runs draws no flag and yields nothing."),
    "five_bow": (
        "The arm is the 5's top bar.  Its band is found from the widest row "
        "of the top 30% of the glyph, walking up and down while the row's "
        "total ink width stays at or above 0.60 of that widest.  Sampling is "
        "by COLUMN across the widest row's h-span, inset 2% at each end; a "
        "column whose top ink run continues below the band is the corner "
        "turning down into the drop and is skipped.  Ordered left -> right, "
        "so positive = bowed UP."),
    "Y_crotch_over_cap_height": (
        "Y's crotch node is a CENTRELINE point (`junction: confluence`), so the "
        "probe is a centreline one.  Over the rows in 0.05..0.95 of the ink "
        "height on which the Y shows exactly two runs, track each run's "
        "midpoint, least-squares fit x = m*y + c to each, and report the v of "
        "the two fits' intersection over the glyph's own ink height.  The ink "
        "notch bottom is NOT the quantity: two converging strokes' inner "
        "edges meet ABOVE their centrelines' intersection."),
    "j_stem_axis_over_ink_width": (
        "The midpoint of j's stem run at 0.50 x-height, from ink-left, over "
        "the glyph's own ink width -- tail and tittle included, because the "
        "ink box is what the letter occupies."),
    "one_arm_over_cap_height": (
        "one.yaml's header defines the quantity: 'the flag's tip (the lowest "
        "row carrying leftmost ink)'.  Restricted to rows above 0.50 of the "
        "ink height so a foot serif cannot claim it: find the leftmost ink x "
        "over those rows; the tip is the LOWEST row whose leftmost ink is "
        "within 0.02 of the ink width of it.  Over the glyph's own ink "
        "height.  SUBSET POPULATION, gated by the same flag detector the bow "
        "probe uses."),
    "w_vertex_spread_over_ink_width": (
        "The HALF-SPREAD FROM THE DETECTED SYMMETRY AXIS, not the full "
        "vertex-to-vertex spread.  The axis is DETECTED -- the x minimising "
        "1 - IoU between the w and its own reflection in that x, searched at "
        "200 steps over the middle third of the ink box and then refined "
        "three times by a factor of ten.  The two vertices are the midpoints "
        "of the two ink runs on the lowest row inside the bottom 3% of the "
        "ink height that carries exactly two runs.  The reported value is the "
        "mean of (axis - left vertex) and (right vertex - axis) over the ink "
        "width; both halves are reported separately so the asymmetry is "
        "visible and not folded in, together with the axis's offset from the "
        "ink-box centre and the residual mirror defect at the detected axis "
        "(diagnostics: a modulated w is not ink-symmetric even about its true "
        "axis).  One-to-one with the construct: w.yaml places v1 at "
        "h seed(w_vertex_spread) and generates v2 by reflection about "
        "h: centre, so the seeded value IS the half-spread from the axis."),
    "l_turn_v_over_x_height": (
        "t.yaml's own construction for the same device: the height at which "
        "the stem's LEFT edge leaves its straight plumb plateau.  Read the "
        "left edge on 201 rows from 0.60 x-height down to the baseline; the "
        "plateau is the median of the readings above 0.30 x-height; the turn "
        "is the highest row whose left edge has moved more than 0.02 x-height "
        "from it.  Over x-height."),
    "l_tail_waypoint_h_over_ink_width": (
        "t.yaml's own construction: the tail's ink centre AT THE BASELINE -- "
        "the midpoint of the rightmost ink run at 0.02 x-height -- over the "
        "glyph's own ink width."),
    "l_tail_waypoint_v_over_x_height": (
        "t.yaml's own construction: the tail's ink BOTTOM, the lowest y its "
        "ink reaches right of the stem, over x-height.  Signed: negative "
        "below the baseline."),
    "l_tailed": (
        "The existing census rule (SettlingProfile.m_tails): an l counts as "
        "tailed when its foot reaches more than TAILED_L_REACH lowercase "
        "stems right of the stem AND is asymmetric, which is what separates a "
        "tail from a serif -- a serif l reaches both ways.  All three l rows "
        "are SUBSET POPULATION over the tailed faces."),
}

#: The pre-registered expectations over the WIDE .TTF CENSUS SET (the
#: 68 ``refdata/wide/*.ttf`` faces).  ``--check`` reproduces every one of them.
#: Every entry is a whole-set AGGREGATE and names no face -- the reference
#: columns this tool carries are :data:`VERIFY`'s, and those are the
#: replication set's roles.  ``_tailed_l_n`` is the COUNT of the faces whose l
#: is drawn with a tail, not the list of them; the run's own output carries the
#: list, where per-face readings belong (BOUNDARIES §3).
EXPECTED: Dict[str, object] = {
    "Y_crotch_over_cap_height": {
        "max": 0.5059,
        "mean": 0.3972,
        "min": 0.3093,
        "n": 68
    },
    "_faces": 68,
    "_tailed_l_n": 13,
    "n_vs_h_mirror_ink_defect": {
        "max": 0.1477,
        "mean": 0.032,
        "min": 0.0,
        "n": 68
    },
    "n_vs_h_skeleton_rms_over_lc_stem": {
        "max": 0.1362,
        "mean": 0.052,
        "min": 0.0,
        "n": 68
    },
    "n_vs_h_skeleton_runcount_mismatch": {
        "max": 0.0733,
        "mean": 0.0078,
        "min": 0.0,
        "n": 68
    },
    "n_vs_u_mirror_ink_defect": {
        "max": 0.2914,
        "mean": 0.0876,
        "min": 0.0,
        "n": 68
    },
    "n_vs_u_skeleton_rms_over_lc_stem": {
        "max": 0.2725,
        "mean": 0.087,
        "min": 0.0,
        "n": 68
    },
    "n_vs_u_skeleton_runcount_mismatch": {
        "max": 0.1367,
        "mean": 0.0169,
        "min": 0.0,
        "n": 68
    },
    "five_bow_over_chord": {
        "max": 0.0227,
        "mean": -0.0151,
        "min": -0.1187,
        "n": 68
    },
    "five_inner_bow_over_chord": {
        "max": 0.0453,
        "mean": -0.0297,
        "min": -0.2258,
        "n": 68
    },
    "five_outer_bow_over_chord": {
        "max": 0.0363,
        "mean": 0.0012,
        "min": -0.0119,
        "n": 68
    },
    "j_stem_axis_over_ink_width": {
        "max": 0.8738,
        "mean": 0.7624,
        "min": 0.5,
        "n": 68
    },
    "l_tail_waypoint_h_over_ink_width": {
        "max": 0.6572,
        "mean": 0.6047,
        "min": 0.5228,
        "n": 13
    },
    "l_tail_waypoint_v_over_x_height": {
        "max": 0.0,
        "mean": -0.013,
        "min": -0.024,
        "n": 13
    },
    "l_turn_v_over_x_height": {
        "max": 0.177,
        "mean": 0.0981,
        "min": 0.054,
        "n": 13
    },
    "one_bow_over_chord": {
        "max": 0.1197,
        "mean": -0.0506,
        "min": -0.2719,
        "n": 25
    },
    "one_arm_over_cap_height": {
        "max": 0.8493,
        "mean": 0.7685,
        "min": 0.7013,
        "n": 34
    },
    "one_inner_bow_over_chord": {
        "max": 0.1171,
        "mean": -0.1119,
        "min": -0.4899,
        "n": 25
    },
    "one_outer_bow_over_chord": {
        "max": 0.1223,
        "mean": 0.0006,
        "min": -0.1052,
        "n": 25
    },
    "seven_diagonal_inner_bow_over_chord": {
        "max": 0.0978,
        "mean": 0.0132,
        "min": -0.0545,
        "n": 68
    },
    "seven_diagonal_outer_bow_over_chord": {
        "max": 0.1331,
        "mean": 0.0179,
        "min": -0.0064,
        "n": 68
    },
    "w_axis_minus_ink_centre_over_width": {
        "max": 0.0142,
        "mean": 0.0017,
        "min": -0.0161,
        "n": 68
    },
    "w_symmetry_axis_defect": {
        "max": 0.5905,
        "mean": 0.1752,
        "min": 0.0,
        "n": 68
    },
    "w_vertex_spread_left_over_width": {
        "max": 0.2434,
        "mean": 0.2137,
        "min": 0.1727,
        "n": 68
    },
    "w_vertex_spread_over_ink_width": {
        "max": 0.2417,
        "mean": 0.2105,
        "min": 0.1756,
        "n": 68
    },
    "w_vertex_spread_right_over_width": {
        "max": 0.24,
        "mean": 0.2073,
        "min": 0.161,
        "n": 68
    }
}

#: subject populations for the SUBSET rows
POP_FLAGGED_ONE = "faces whose 1 draws a flag (the glyph shows two ink runs)"
POP_TAILED_L = "faces whose l is drawn with a finishing tail"

BAND_LO, BAND_HI = 0.02, 0.98          # the x-height comparison band


def aligned_identity(src, dst, xh: float) -> Xform:
    """``src`` laid on ``dst``'s stem with no reflection and no scaling.

    The ``identity`` member of aligned_transform's family: h <- n moves the
    stem's top to the ascender and nothing else, so the alignment that
    warrants it must not reflect either axis.
    """
    a_src = stem_anchor(src, "left", 0.50 * xh)
    a_dst = stem_anchor(dst, "left", 0.50 * xh)
    if a_src is None or a_dst is None:
        a_src, a_dst = src.bounds[0], dst.bounds[0]
    return Xform(src, 1.0, a_dst - a_src, 1.0, 0.0)


def bow_of(pts: Sequence[Tuple[float, float]]) -> Optional[float]:
    """Largest signed perpendicular deviation from the end-to-end chord."""
    (ax, ay), (bx, by) = pts[0], pts[-1]
    length = math.hypot(bx - ax, by - ay)
    if length < 1e-6:
        return None
    dev = [((bx - ax) * (py - ay) - (by - ay) * (px - ax)) / length
           for px, py in pts]
    return dev[int(np.argmax(np.abs(dev)))] / length


class ProbeProfile(SettlingProfile):
    """``SettlingProfile`` plus this module's probes."""

    # -- A: n-congruence ---------------------------------------------------
    #: (target, alignment kind) — the two ``like``/transform claims on trial
    CONGRUENCE_SPECS = (("u", "rotate180"), ("h", "identity"))

    def p_congruence(self) -> Dict[str, float]:
        out: Dict[str, float] = {}
        gn = self.cg("n")
        if gn is None or not self.lc_stem:
            self.failures.append("congruence: no n or no stem")
            return out
        ylo, yhi = BAND_LO * self.xh, BAND_HI * self.xh
        for dst, kind in self.CONGRUENCE_SPECS:
            gd = self.cg(dst)
            if gd is None:
                self.failures.append(f"congruence[{dst}]: glyph missing")
                continue
            img = (aligned_identity(gn, gd, self.xh) if kind == "identity"
                   else aligned_transform(gn, gd, kind, self.xh))
            d = ink_defect(img, gd, ylo, yhi)
            if d is not None:
                out[f"n_vs_{dst}_mirror_ink_defect"] = d
            s = skeleton_defect(img, gd, ylo, yhi, self.lc_stem)
            if s is not None:
                out[f"n_vs_{dst}_skeleton_rms_over_lc_stem"] = s["rms"]
                out[f"n_vs_{dst}_skeleton_runcount_mismatch"] = s["mismatch"]
        return out

    # -- B: bows -----------------------------------------------------------
    def _one_flag_band(self):
        """``(glyph, lo, hi)`` of the rows where the 1 shows two ink runs."""
        g = self.cg("1")
        if g is None:
            return None
        x0, y0, x1, y1 = g.bounds
        h = y1 - y0
        two = [y0 + h * i / 400.0 for i in range(401)
               if len(g.h_runs(y0 + h * i / 400.0)) == 2]
        if len(two) < 10:
            return None
        lo, hi = min(two), max(two)
        if hi - lo < 0.05 * h or hi < y0 + 0.40 * h:
            return None
        return g, lo, hi

    def p_one_bow(self) -> Dict[str, float]:
        found = self._one_flag_band()
        if found is None:
            return {}
        g, lo, hi = found
        x0, y0, x1, y1 = g.bounds
        h = y1 - y0
        rows = [y for y in (lo + (hi - lo) * i / 200.0 for i in range(201))
                if len(g.h_runs(y)) == 2]
        stem_left = min(g.h_runs(y)[1][0] for y in rows)
        span = stem_left - x0
        if span <= 0:
            return {}
        outer, inner, centre = [], [], []
        for i in range(41):
            x = x0 + span * (0.15 + 0.70 * i / 40.0)
            col = [t for t in g.v_runs(x)
                   if lo - 0.02 * h <= t[1] <= hi + 0.02 * h]
            if not col:
                continue
            t = max(col, key=lambda run: run[1])
            outer.append((x, t[1]))
            inner.append((x, t[0]))
            centre.append((x, (t[0] + t[1]) / 2.0))
        if len(centre) < 10:
            self.failures.append("one_bow: flag too short to sample")
            return {}
        return self._bow_rows("one", outer, inner, centre)

    def p_five_bow(self) -> Dict[str, float]:
        g = self.cg("5")
        if g is None:
            return {}
        x0, y0, x1, y1 = g.bounds
        h = y1 - y0
        rows = [y1 - h * 0.30 * i / 200.0 for i in range(201)]
        widths = [sum(b - a for a, b in g.h_runs(y)) for y in rows]
        wmax = max(widths)
        if wmax <= 0:
            return {}
        best = int(np.argmax(widths))
        j = best
        while j + 1 < len(widths) and widths[j + 1] >= 0.60 * wmax:
            j += 1
        k = best
        while k - 1 >= 0 and widths[k - 1] >= 0.60 * wmax:
            k -= 1
        ybot, ytop = rows[j], rows[k]
        if ytop - ybot < 0.02 * h:
            return {}
        run = g.h_runs(rows[best])
        if not run:
            return {}
        bl, br = run[0][0], run[-1][1]
        inset = 0.02 * (br - bl)
        outer, inner, centre = [], [], []
        for i in range(41):
            x = bl + inset + (br - bl - 2 * inset) * i / 40.0
            col = [t for t in g.v_runs(x) if t[1] >= ybot - 1e-9]
            if not col:
                continue
            t = max(col, key=lambda r: r[1])
            if t[0] < ybot - 0.01 * h:      # the corner turning down: not bar
                continue
            top = min(t[1], ytop)
            outer.append((x, top))
            inner.append((x, t[0]))
            centre.append((x, (t[0] + top) / 2.0))
        if len(centre) < 15:
            self.failures.append("five_bow: bar too short to sample")
            return {}
        return self._bow_rows("five", outer, inner, centre)

    def p_seven_bow_control(self) -> Dict[str, float]:
        g = self.cg("7")
        if g is None:
            return {}
        x0, y0, x1, y1 = g.bounds
        h = y1 - y0
        outer, inner, centre = [], [], []
        for i in range(61):
            y = y0 + h * (0.06 + 0.72 * i / 60.0)
            r = g.h_runs(y)
            if len(r) != 1:
                continue
            inner.append((r[0][0], y))
            outer.append((r[0][1], y))
            centre.append(((r[0][0] + r[0][1]) / 2.0, y))
        if len(centre) < 20:
            self.failures.append("seven control: no single-run diagonal")
            return {}
        rows = self._bow_rows("seven_diagonal", outer, inner, centre)
        rows.pop("seven_diagonal_bow_over_chord", None)  # the shipped row states it
        return rows

    @staticmethod
    def _bow_rows(prefix: str, outer, inner, centre) -> Dict[str, float]:
        out: Dict[str, float] = {}
        for suffix, pts in (("_bow_over_chord", centre),
                            ("_outer_bow_over_chord", outer),
                            ("_inner_bow_over_chord", inner)):
            value = bow_of(pts)
            if value is not None:
                out[prefix + suffix] = value
        return out

    # -- C: the three provisional tunables ---------------------------------
    def p_Y_crotch(self) -> Dict[str, float]:
        g = self.cg("Y")
        if g is None:
            return {}
        x0, y0, x1, y1 = g.bounds
        h = y1 - y0
        left, right = [], []
        for i in range(201):
            y = y0 + h * (0.05 + 0.90 * i / 200.0)
            r = g.h_runs(y)
            if len(r) != 2:
                continue
            left.append(((r[0][0] + r[0][1]) / 2.0, y))
            right.append(((r[1][0] + r[1][1]) / 2.0, y))
        if len(left) < 20:
            self.failures.append("Y_crotch: no two-run band")
            return {}

        def fit(pts):
            ys = np.array([p[1] for p in pts])
            xs = np.array([p[0] for p in pts])
            return np.polyfit(ys, xs, 1)

        m1, c1 = fit(left)
        m2, c2 = fit(right)
        if abs(m1 - m2) < 1e-9:
            self.failures.append("Y_crotch: the two arms are parallel")
            return {}
        return {"Y_crotch_over_cap_height": ((c2 - c1) / (m1 - m2) - y0) / h}

    def p_j_axis(self) -> Dict[str, float]:
        g = self.cg("j")
        if g is None:
            return {}
        x0, _, x1, _ = g.bounds
        width = x1 - x0
        r = g.h_runs(0.50 * self.xh)
        if not r or width <= 0:
            self.failures.append("j_stem_axis: no stem run at mid x-height")
            return {}
        stem = r[-1]
        return {"j_stem_axis_over_ink_width":
                ((stem[0] + stem[1]) / 2.0 - x0) / width}

    def p_one_flag(self) -> Dict[str, float]:
        if self._one_flag_band() is None:
            return {}
        g = self.cg("1")
        x0, y0, x1, y1 = g.bounds
        h, width = y1 - y0, x1 - x0
        rows = [y0 + h * (0.50 + 0.499 * i / 300.0) for i in range(301)]
        lefts = [(g.h_runs(y)[0][0] if g.h_runs(y) else None) for y in rows]
        seen = [v for v in lefts if v is not None]
        if not seen:
            return {}
        xl = min(seen)
        tip = None
        for y, v in zip(rows, lefts):
            if v is not None and v <= xl + 0.02 * width:
                tip = y if tip is None else min(tip, y)
        if tip is None:
            return {}
        return {"one_arm_over_cap_height": (tip - y0) / h}

    # -- D: w's half-spread from the detected axis -------------------------
    def p_w(self) -> Dict[str, float]:
        g = self.cg("w")
        if g is None:
            return {}
        x0, y0, x1, y1 = g.bounds
        width, h = x1 - x0, y1 - y0
        if width <= 0 or h <= 0:
            return {}

        def defect(ax: float) -> float:
            d = ink_defect(Xform(g, -1.0, 2.0 * ax), g,
                           y0 + 0.02 * h, y1 - 0.02 * h, samples=150)
            return 1e9 if d is None else d

        lo, hi = x0 + width / 3.0, x1 - width / 3.0
        step = (hi - lo) / 200.0
        axis = min((defect(lo + step * i), lo + step * i)
                   for i in range(201))[1]
        for _ in range(3):
            axis = min((defect(axis + k * step / 10.0), axis + k * step / 10.0)
                       for k in range(-10, 11))[1]
            step /= 10.0
        vertices = None
        for i in range(31):
            r = g.h_runs(y0 + h * 0.03 * i / 30.0)
            if len(r) == 2:
                vertices = r
                break
        if vertices is None:
            self.failures.append("w: no two-run row at the foot")
            return {}
        vl = (vertices[0][0] + vertices[0][1]) / 2.0
        vr = (vertices[1][0] + vertices[1][1]) / 2.0
        left, right = (axis - vl) / width, (vr - axis) / width
        return {"w_vertex_spread_over_ink_width": (left + right) / 2.0,
                "w_vertex_spread_left_over_width": left,
                "w_vertex_spread_right_over_width": right,
                "w_axis_minus_ink_centre_over_width":
                    (axis - (x0 + x1) / 2.0) / width,
                "w_symmetry_axis_defect": defect(axis)}

    # -- E: l / l-tailed ---------------------------------------------------
    def p_l(self) -> Dict[str, float]:
        out: Dict[str, float] = {}
        tail = self._tail("l", 0.50, 0.04)
        g = self.cg("l")
        st = self.stem_edges("l", 0.50)
        tailed = False
        if tail and g is not None and st is not None and self.lc_stem:
            base = g.h_runs(self.xh * 0.04)
            if base:
                left = (st[0] - base[0][0]) / self.lc_stem
                tailed = (tail["reach_over_lc_stem"] > ms.TAILED_L_REACH
                          and tail["reach_over_lc_stem"] - left
                          > ms.TAILED_L_REACH)
        self.census["l_tailed"] = bool(tailed)
        if not tailed or g is None or st is None:
            return out
        x0, _, x1, _ = g.bounds
        width = x1 - x0
        ys = [self.xh * 0.60 * (1.0 - i / 200.0) for i in range(201)]
        lefts = [(g.h_runs(y)[0][0] if g.h_runs(y) else None) for y in ys]
        plateau_at = [v for v, y in zip(lefts, ys)
                      if v is not None and y >= self.xh * 0.30]
        if plateau_at:
            plateau = float(np.median(plateau_at))
            for y, v in zip(ys, lefts):
                if v is not None and abs(v - plateau) > 0.02 * self.xh:
                    out["l_turn_v_over_x_height"] = y / self.xh
                    break
        base = g.h_runs(self.xh * 0.02)
        if base and width > 0:
            run = base[-1]
            out["l_tail_waypoint_h_over_ink_width"] = (
                (run[0] + run[1]) / 2.0 - x0) / width
        low = None
        for i in range(101):
            col = g.v_runs(st[1] + (x1 - st[1]) * i / 100.0)
            if col:
                low = col[0][0] if low is None else min(low, col[0][0])
        if low is not None:
            out["l_tail_waypoint_v_over_x_height"] = low / self.xh
        return out

    PROBES: Tuple[Tuple[str, str], ...] = (
        ("congruence", "p_congruence"),
        ("one_bow", "p_one_bow"),
        ("five_bow", "p_five_bow"),
        ("seven_control", "p_seven_bow_control"),
        ("Y_crotch", "p_Y_crotch"),
        ("j_axis", "p_j_axis"),
        ("one_flag", "p_one_flag"),
        ("w_spread", "p_w"),
        ("l_tailed", "p_l"),
    )

    def measure_probe_batch(self) -> Dict[str, object]:
        vals: Dict[str, float] = {}
        self.failures = []
        for group, meth in self.PROBES:
            try:
                d = getattr(self, meth)()
            except Exception as exc:                       # noqa: BLE001
                self.failures.append(f"{group}: {type(exc).__name__}: {exc}")
                continue
            for k, v in (d or {}).items():
                if v is None or (isinstance(v, float)
                                 and (math.isnan(v) or math.isinf(v))):
                    self.failures.append(f"{group}.{k}: non-finite")
                    continue
                vals[k] = round(float(v), 6)
        return {"label": self.label, "class": self.klass,
                "census": dict(self.census), "measures": vals,
                "failures": list(self.failures)}


# --------------------------------------------------------------------------
# populations
# --------------------------------------------------------------------------

def wide_ttf_set() -> List[Tuple[str, str]]:
    """``(label, path)`` for the 68 ``refdata/wide/*.ttf`` faces.

    The set the aggregates are pre-registered over, and the one
    ``--check`` reproduces.  It is a whole-set census, not a reference set:
    nothing here is addressed by face.
    """
    return [(os.path.basename(p)[:-4], p)
            for p in sorted(glob.glob(os.path.join(WIDE, "*.ttf")))]


#: The 72-face bound population, ``(label, class, path, ttc family)``.  One
#: body, in :mod:`probe`; bound here because ``measure_taper`` asks this
#: module for the population it shares.
bound_population = probe.bound_population


def replication_profiles() -> List[Tuple[str, "ProbeProfile"]]:
    """``(role, ProbeProfile)`` for the replication set.

    One medoid per style class, chosen by the population's own selection rule
    and addressed by role (``tools/replication.py``).  A role whose font file
    is not on this machine is one fewer column.
    """
    return [(role, ProbeProfile(path, role, klass, family))
            for role, path, klass, family in replication.roles()]


# --------------------------------------------------------------------------
# the per-role table over the replication set
# --------------------------------------------------------------------------

#: (measure, {role: value}, tolerance, what the column is).
#:
#: The columns are the REPLICATION SET's ROLES -- one medoid per style class --
#: and which face each role resolves to is the selection rule's answer,
#: recomputed from the population at run time (``tools/replication.py``).
#: Every value below is this module's own probes over that set.
#:
#: What this costs, stated plainly: the yaml headers state readings for no
#: role, so ``--verify`` cannot cross-check the probes against numbers already
#: written in the repository.  It is a second reproduction guard, over the four
#: roles, on the three quantities that are double-read.  The columns it checked
#: against named faces are archived in
#: ``refdata/replication-history/measure_probe_batch.json``.
VERIFY = (
    ("one_arm_over_cap_height",
     {"grotesque-representative": 0.7029,
      "humanist-representative": 0.7279}, 0.005,
     "the flag's tip: the lowest row carrying leftmost ink, over cap.  "
     "SUBSET: the geometric and serif representatives draw no flag on the 1, "
     "so the quantity does not exist for them"),
    ("seven_diagonal_outer_bow_over_chord",
     {"grotesque-representative": 0.0,
      "humanist-representative": 0.0,
      "geometric-representative": 0.0,
      "serif-representative": 0.0}, 0.002,
     "seven's diagonal, its OUTER ink edge: the chord deviation the CONTROL "
     "reads.  All four roles draw the diagonal straight"),
    ("seven_diagonal_inner_bow_over_chord",
     {"grotesque-representative": 0.0,
      "humanist-representative": 0.0,
      "geometric-representative": 0.0,
      "serif-representative": 0.0}, 0.002,
     "the same four numbers on the INNER edge: a PATH bow moves both edges "
     "together, which is the assumption every one/five reading below rests "
     "on"),
)


def verify() -> int:
    values: Dict[str, Dict[str, float]] = {}
    for role, profile in replication_profiles():
        values[role] = profile.measure_probe_batch()["measures"]
    print(f"the replication set: {len(values)} role(s) "
          + (", ".join(sorted(values)) or "none on this machine"))
    bad = 0
    for measure, expect, tol, source in VERIFY:
        print(f"\n{measure}\n  {source}")
        for role, want in expect.items():
            got = values.get(role, {}).get(measure)
            ok = got is not None and abs(got - want) <= tol
            bad += 0 if ok else 1
            shown = "—" if got is None else f"{got:+.4f}"
            print(f"  [{'OK ' if ok else 'BAD'}] {role:26s} "
                  f"want {want:+.4f}  got {shown}")
    print()
    print("verification: PASSED" if not bad else f"verification: {bad} MISS(ES)")
    return 0 if not bad else 1


# --------------------------------------------------------------------------
# the reproduction guard
# --------------------------------------------------------------------------

def _summary(measures: Dict[str, Dict[str, float]]) -> Dict[str, object]:
    out: Dict[str, object] = {}
    names = sorted({k for v in measures.values() for k in v})
    for name in names:
        vals = [v[name] for v in measures.values() if name in v]
        out[name] = {"n": len(vals),
                     "mean": round(float(np.mean(vals)), 4),
                     "min": round(min(vals), 4), "max": round(max(vals), 4)}
    return out


def _wide_summary() -> Tuple[Dict[str, object], List[str]]:
    """The pre-registered aggregates over the 68-face wide .ttf census set.

    ``_tailed_l_n`` is a COUNT: the guard pre-registers how many faces draw a
    tailed l, not which -- no tool names a population face.  The names are
    returned alongside, for the run's own output, where per-face readings
    belong.
    """
    measures, tailed = {}, []
    for label, path in wide_ttf_set():
        res = ProbeProfile(path, label, "?", None).measure_probe_batch()
        measures[label] = res["measures"]
        if res["census"].get("l_tailed"):
            tailed.append(label)
    summary = _summary(measures)
    summary["_faces"] = len(measures)
    summary["_tailed_l_n"] = len(tailed)
    return summary, sorted(tailed)


def check() -> int:
    if not EXPECTED:
        print("no pre-registered numbers recorded yet; run without --check "
              "first and paste the summary into EXPECTED")
        return 1
    got, _ = _wide_summary()
    bad = []
    print(f"wide .ttf census set: {got['_faces']} .ttf faces of "
          f"refdata/wide/")
    for key, want in EXPECTED.items():
        have = got.get(key)
        ok = have == want
        if not ok:
            bad.append(f"{key}: {have!r} != {want!r}")
        label = key if key.startswith("_") else key
        print(f"  [{'OK ' if ok else 'BAD'}] {label}")
    if bad:
        print("\nREPRODUCTION FAILED:")
        for line in bad:
            print("  " + line)
        return 1
    print("\nreproduction: every pre-registered number reproduced")
    return 0


# --------------------------------------------------------------------------
# the official run
# --------------------------------------------------------------------------

#: the rows this tool lands in the bound artifact
NEW_ROWS = (
    "n_vs_h_mirror_ink_defect",
    "n_vs_h_skeleton_rms_over_lc_stem",
    "n_vs_h_skeleton_runcount_mismatch",
    "n_vs_u_mirror_ink_defect",
    "n_vs_u_skeleton_rms_over_lc_stem",
    "n_vs_u_skeleton_runcount_mismatch",
    "five_bow_over_chord",
    "five_inner_bow_over_chord",
    "five_outer_bow_over_chord",
    "j_stem_axis_over_ink_width",
    "l_tail_waypoint_h_over_ink_width",
    "l_tail_waypoint_v_over_x_height",
    "l_turn_v_over_x_height",
    "one_bow_over_chord",
    "one_arm_over_cap_height",
    "one_inner_bow_over_chord",
    "one_outer_bow_over_chord",
    "seven_diagonal_inner_bow_over_chord",
    "seven_diagonal_outer_bow_over_chord",
    "w_vertex_spread_over_ink_width",
    "Y_crotch_over_cap_height",
)

#: rows whose subject population is a subset of the corpus
SUBSET_ROWS = {
    "one_bow_over_chord": POP_FLAGGED_ONE,
    "one_inner_bow_over_chord": POP_FLAGGED_ONE,
    "one_outer_bow_over_chord": POP_FLAGGED_ONE,
    "one_arm_over_cap_height": POP_FLAGGED_ONE,
    "l_turn_v_over_x_height": POP_TAILED_L,
    "l_tail_waypoint_h_over_ink_width": POP_TAILED_L,
    "l_tail_waypoint_v_over_x_height": POP_TAILED_L,
}

_CONGRUENCE_NOTE = (
    "n carried onto the target by the §5.1 transform named in the row, stems "
    "aligned at 0.50 x-height with nothing scaled, over the [0.02, 0.98] "
    "x-height band -- the b -> d/p/q construction, applied to the two "
    "derivations STATUS-REVIEW §6.2 left unprobed")

DOMAINS = {
    "n_vs_u_mirror_ink_defect": {
        "axis": "none", "cross_subject": True, "domain": "area-defect",
        "reference": "none", "space": "ink", "subject": ["n", "u"],
        "note": "1 - IoU between u and n under `rotate180`; " + _CONGRUENCE_NOTE},
    "n_vs_u_skeleton_rms_over_lc_stem": {
        "axis": "none", "cross_subject": True, "domain": "centreline-rms",
        "reference": "lowercase stem width", "space": "centreline",
        "subject": ["n", "u"],
        "note": ("run-midpoint (approximate medial axis) residual between u "
                 "and n under `rotate180` -- the domain a `strength: like` "
                 "claim is actually about; " + _CONGRUENCE_NOTE)},
    "n_vs_u_skeleton_runcount_mismatch": {
        "axis": "none", "cross_subject": True, "domain": "scanline-fraction",
        "reference": "none", "space": "centreline", "subject": ["n", "u"],
        "note": ("fraction of scanlines on which u and rotated n disagree "
                 "about how many strokes there are; " + _CONGRUENCE_NOTE)},
    "n_vs_h_mirror_ink_defect": {
        "axis": "none", "cross_subject": True, "domain": "area-defect",
        "reference": "none", "space": "ink", "subject": ["n", "h"],
        "note": ("1 - IoU between h and n under `identity`, over the x-height "
                 "band only -- h's ascender is outside it by construction, as "
                 "b's is in the b -> p comparison; " + _CONGRUENCE_NOTE)},
    "n_vs_h_skeleton_rms_over_lc_stem": {
        "axis": "none", "cross_subject": True, "domain": "centreline-rms",
        "reference": "lowercase stem width", "space": "centreline",
        "subject": ["n", "h"],
        "note": ("run-midpoint residual between h and n under `identity` over "
                 "the x-height band; " + _CONGRUENCE_NOTE)},
    "n_vs_h_skeleton_runcount_mismatch": {
        "axis": "none", "cross_subject": True, "domain": "scanline-fraction",
        "reference": "none", "space": "centreline", "subject": ["n", "h"],
        "note": ("fraction of scanlines on which h and n disagree about how "
                 "many strokes there are; " + _CONGRUENCE_NOTE)},
    "one_bow_over_chord": {
        "axis": "none", "cross_subject": False, "domain": "length",
        "reference": "the tracked stroke's own chord", "space": "ink",
        "subject": "one",
        "note": ("largest signed deviation of one's FLAG centreline (the "
                 "column-wise run midpoint) from its own chord, over the "
                 "chord length; positive = bowed up.  Read beside the two "
                 "edge rows: a taper moves this row without bowing the "
                 "stroke's path")},
    "one_outer_bow_over_chord": {
        "axis": "none", "cross_subject": False, "domain": "length",
        "reference": "the tracked stroke's own chord", "space": "ink",
        "subject": "one",
        "note": ("the same deviation for the flag's OUTER (upper) ink edge; "
                 "positive = bowed up")},
    "one_inner_bow_over_chord": {
        "axis": "none", "cross_subject": False, "domain": "length",
        "reference": "the tracked stroke's own chord", "space": "ink",
        "subject": "one",
        "note": ("the same deviation for the flag's INNER (lower) ink edge; "
                 "positive = bowed up.  Where this disagrees with the outer "
                 "row the flag is TAPERED, not bowed")},
    "five_bow_over_chord": {
        "axis": "none", "cross_subject": False, "domain": "length",
        "reference": "the tracked stroke's own chord", "space": "ink",
        "subject": "five",
        "note": ("largest signed deviation of five's top BAR centreline from "
                 "its own chord, over the chord length; positive = bowed up")},
    "five_outer_bow_over_chord": {
        "axis": "none", "cross_subject": False, "domain": "length",
        "reference": "the tracked stroke's own chord", "space": "ink",
        "subject": "five",
        "note": "the same deviation for the bar's OUTER (upper) ink edge"},
    "five_inner_bow_over_chord": {
        "axis": "none", "cross_subject": False, "domain": "length",
        "reference": "the tracked stroke's own chord", "space": "ink",
        "subject": "five",
        "note": "the same deviation for the bar's INNER (lower) ink edge"},
    "seven_diagonal_outer_bow_over_chord": {
        "axis": "none", "cross_subject": False, "domain": "length",
        "reference": "the tracked stroke's own chord", "space": "ink",
        "subject": "seven",
        "note": ("THE CONTROL for the one/five bow rows: the deviation of "
                 "seven's diagonal OUTER ink edge from its own chord.  Its "
                 "centreline is the shipped seven_bow_over_chord, which this "
                 "batch does not touch")},
    "seven_diagonal_inner_bow_over_chord": {
        "axis": "none", "cross_subject": False, "domain": "length",
        "reference": "the tracked stroke's own chord", "space": "ink",
        "subject": "seven",
        "note": ("the control's other edge; the two agree to 0.0013 on the "
                 "narrow references, which is what a PATH bow looks like")},
    "Y_crotch_over_cap_height": {
        "axis": "v", "cross_subject": False, "domain": "v-position",
        "reference": "own ink height", "space": "centreline", "subject": "Y",
        "note": ("where Y's two arm CENTRELINES intersect, over the glyph's "
                 "own ink height -- the crotch node's own quantity.  Not the "
                 "ink notch bottom, which sits above it")},
    "j_stem_axis_over_ink_width": {
        "axis": "h", "cross_subject": False, "domain": "h-position",
        "reference": "own ink width", "space": "ink", "subject": "j",
        "note": ("the centre of j's stem run at 0.50 x-height, from ink-left, "
                 "over the glyph's own ink width (tail and tittle included)")},
    "one_arm_over_cap_height": {
        "axis": "v", "cross_subject": False, "domain": "v-position",
        "reference": "own ink height", "space": "ink", "subject": "one",
        "note": ("the flag's TIP -- the lowest row carrying leftmost ink "
                 "above mid-height -- over the glyph's own ink height, the "
                 "construction one.yaml's own header states")},
    "w_vertex_spread_over_ink_width": {
        "axis": "h", "cross_subject": False, "domain": "length",
        "reference": "own ink width", "space": "ink", "subject": "w",
        "note": ("the HALF-SPREAD of w's two foot vertices from its DETECTED "
                 "symmetry axis, over the ink width (owner ruling, "
                 "LANGUAGE-GAPS 2026-09-01) -- one-to-one with the construct, "
                 "which places one vertex and reflects the other")},
    "l_turn_v_over_x_height": {
        "axis": "v", "cross_subject": False, "domain": "v-position",
        "reference": "x-height", "space": "ink", "subject": "l",
        "note": ("the height at which a tailed l's stem leaves its plumb "
                 "plateau -- t.yaml's own construction for the same device")},
    "l_tail_waypoint_h_over_ink_width": {
        "axis": "h", "cross_subject": False, "domain": "h-position",
        "reference": "own ink width", "space": "ink", "subject": "l",
        "note": ("the tail's ink centre at the baseline, over the glyph's own "
                 "ink width -- t.yaml's own construction for the waypoint")},
    "l_tail_waypoint_v_over_x_height": {
        "axis": "v", "cross_subject": False, "domain": "v-position",
        "reference": "x-height", "space": "ink", "subject": "l",
        "note": ("the tail ink's lowest reach right of the stem, over "
                 "x-height; signed, negative below the baseline")},
}


# --------------------------------------------------------------------------
# settling, and the two adoption bars
# --------------------------------------------------------------------------

#: (where, what, measure, neutral, detail) — our own settling line for each
#: row a ledger neutral cites.
SETTLING_REGISTER = (
    ("Y.yaml", "Y `crotch.v` — `tunable(crotch_height, evidence: "
     "provisional(Y_crotch_over_cap_height, ...))`", "Y_crotch_over_cap_height", 0.45,
     "where Y's two arms' centrelines meet, over the glyph's own ink height"),
    ("j.yaml", "j `axis` — `tunable(stem_axis, evidence: "
     "provisional(j_stem_axis_over_ink_width, ...))`", "j_stem_axis_over_ink_width",
     0.78, "the stem/dot shared vertical, over the glyph's own ink width"),
    ("one.yaml", "one `flag.end.v` — `tunable(flag_height, evidence: "
     "provisional(one_arm_over_cap_height, ...))`", "one_arm_over_cap_height", 0.75,
     "how far up the glyph the flag's tip sits"),
    ("w.yaml", "w `v1.h` — `seed(w_vertex_spread)`",
     "w_vertex_spread_over_ink_width", 0.25,
     "how far each foot vertex sits from w's own symmetry axis"),
    ("l.yaml/tailed", "l/tailed `turn.v` — `seed(l_turn_height)`",
     "l_turn_v_over_x_height", 0.25,
     "where the stem stops being plumb and the tail begins"),
    ("l.yaml/tailed", "l/tailed `tail#0.h` — `seed(l_tail_fullness_h)`",
     "l_tail_waypoint_h_over_ink_width", 0.60,
     "how far right the tail's belly carries at the baseline"),
    ("l.yaml/tailed", "l/tailed `tail#0.v` — `seed(l_tail_fullness_v)`",
     "l_tail_waypoint_v_over_x_height", 0.05,
     "how deep the tail's belly hangs"),
)


def settling_report(rows: Sequence[Dict]) -> List[Dict]:
    by = {r["measure"]: r for r in rows}
    out = []
    for where, what, measure, neutral, detail in SETTLING_REGISTER:
        r = by.get(measure)
        if r is None:
            out.append({"where": where, "what": what, "measure": measure,
                        "verdict": "UNSETTLED", "detail": detail,
                        "settles": ("**UNSETTLED** — the probe found the "
                                    "feature on too few faces to classify")})
            continue
        delta = abs(r["mean"] - neutral)
        inside = "INSIDE" if delta <= r["tol"] else "OUTSIDE"
        out.append({
            "where": where, "what": what, "measure": measure,
            "verdict": r["verdict"], "neutral": neutral,
            "value": (f"mean {r['mean']:+.4f}, range {r['range']:.4f}, "
                      f"n {r['n']}, tol {r['tol']:.3f}"),
            "settles": (f"**{r['verdict']}, {r['mean']:+.4f}** "
                        f"(range {r['range']:.4f} over {r['n']} faces)"),
            "inside": inside,
            "detail": (f"`{measure}` — {detail}; the neutral {neutral:.2f} "
                       f"sits {delta:.4f} from the mean — {inside} the row's "
                       f"own tolerance ({r['tol']:.3f})."),
        })
    return out


#: the congruence bar, fixed before the numbers were seen (METHOD §A): a
#: derivation is warranted when its centreline row's mean is inside the row's
#: own tolerance AND no worse than the weakest shipped b-derivation.
CONGRUENCE_BAR = 0.0857           # b_vs_p_skeleton_rms_over_lc_stem's mean
#: the bow bar (METHOD §B): the two edges must agree in sign and to 0.010, and
#: the centreline must be outside +/-0.010 of zero.
BOW_EDGE_AGREEMENT = 0.010
BOW_DEAD_ZONE = 0.010


def adoption_report(rows: Sequence[Dict]) -> Dict[str, Dict[str, object]]:
    by = {r["measure"]: r for r in rows}
    out: Dict[str, Dict[str, object]] = {}
    for target in ("u", "h"):
        r = by.get(f"n_vs_{target}_skeleton_rms_over_lc_stem")
        if r is None:
            out[f"{target}<-n"] = {"verdict": "NO ROW", "adopt": False}
            continue
        adopt = r["mean"] <= min(r["tol"], CONGRUENCE_BAR)
        out[f"{target}<-n"] = {
            "measure": r["measure"], "verdict": r["verdict"],
            "mean": r["mean"], "tol": r["tol"], "bar": CONGRUENCE_BAR,
            "adopt": bool(adopt),
            "why": (f"centreline residual mean {r['mean']:.4f} over "
                    f"{r['n']} faces against the row's own tolerance "
                    f"{r['tol']:.3f} and the weakest shipped b-derivation "
                    f"{CONGRUENCE_BAR:.4f}")}
    for limb, prefix in (("one's flag", "one"), ("five's arm", "five")):
        c = by.get(f"{prefix}_bow_over_chord")
        o = by.get(f"{prefix}_outer_bow_over_chord")
        i = by.get(f"{prefix}_inner_bow_over_chord")
        if not (c and o and i):
            out[limb] = {"verdict": "NO ROW", "adopt": False}
            continue
        same_sign = (o["mean"] >= 0) == (i["mean"] >= 0)
        agree = abs(o["mean"] - i["mean"]) <= BOW_EDGE_AGREEMENT
        alive = abs(c["mean"]) > BOW_DEAD_ZONE
        out[limb] = {
            "centre": c["mean"], "outer": o["mean"], "inner": i["mean"],
            "n": c["n"], "same_sign": bool(same_sign),
            "edges_agree_to": abs(o["mean"] - i["mean"]),
            "adopt": bool(same_sign and agree and alive),
            "why": (f"centreline {c['mean']:+.4f}, outer {o['mean']:+.4f}, "
                    f"inner {i['mean']:+.4f}; edges "
                    f"{'agree' if agree else 'DISAGREE'} to "
                    f"{abs(o['mean'] - i['mean']):.4f} (bar "
                    f"{BOW_EDGE_AGREEMENT:.3f}), centreline "
                    f"{'outside' if alive else 'inside'} the "
                    f"±{BOW_DEAD_ZONE:.3f} dead zone")}
    return out


class ProbeBatch(probe.Probe):
    """The probe batch: l's tail, 1's flag and their bows."""

    module = "measure_probe_batch"
    batch = "19"
    out = "probe-batch.json"
    landed = NEW_ROWS
    keep = "landed"
    analyse_kw = {"min_n_abs": 5, "min_n_frac": 0.0}
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = "the probe-and-congruence batch"
    population_note = (
        "measures are over the 72-face text-face population "
        "(measure_wide2.py's population filter), the population "
        "verdicts.json states and the evidence checker binds; the "
        "pre-registered numbers of `pre_registered` are over the 68-face "
        "refdata/wide/*.ttf replication set")

    def profile(self, label, klass, path, family):
        return ProbeProfile(path, label, klass, family)

    def measure_face(self, profile):
        return profile.measure_probe_batch()["measures"]

    def replication_profiles(self):
        return replication_profiles()

    def official_run(self, **kw):
        faces = self.population()
        print(f"bound population: {len(faces)} text faces")
        measures: Dict[str, Dict[str, float]] = {}
        classes: Dict[str, str] = {}
        census: Dict[str, Dict[str, object]] = {}
        failures: Dict[str, List[str]] = {}
        for label, klass, path, family in faces:
            res = self.profile(label, klass, path,
                               family).measure_probe_batch()
            measures[label] = res["measures"]
            classes[label] = klass
            census[label] = res["census"]
            if res["failures"]:
                failures[label] = res["failures"]

        rows, _pop = self.analyse(measures)
        landed = self.stamp(rows)
        for r in landed:
            if r["measure"] in SUBSET_ROWS:
                r["flags"] = list(r["flags"]) + ["SUBSET-POPULATION"]
                r["population"] = SUBSET_ROWS[r["measure"]]
        for r in landed:
            print(f"  {r['verdict']:9s} {r['measure']:38s} n {r['n']:2d}  "
                  f"mean {r['mean']:+.4f}  range {r['range']:.4f}  "
                  f"[{r['min']:+.3f}, {r['max']:+.3f}]  tol {r['tol']}")
        tailed = sorted(k for k, v in census.items() if v.get("l_tailed"))
        flagged = sorted(k for k, v in measures.items()
                         if "one_arm_over_cap_height" in v)
        print(f"  tailed l: {len(tailed)} -> {' '.join(tailed)}")
        print(f"  flagged 1: {len(flagged)}")
        return self.header(
            census={"l_tailed": tailed, "one_flagged": flagged},
            fonts=measures, probe_failures=failures, rows=landed,
            domains=self.domains, settling=settling_report(landed),
            adoption=adoption_report(landed))

    check = staticmethod(check)

    def arguments(self, ap):
        ap.add_argument("--verify", action="store_true",
                        help="the per-role table over the replication set")
        ap.add_argument("--summary", action="store_true",
                        help="print the wide .ttf census summary "
                             "(for EXPECTED)")

    def dispatch(self, args):
        if args.verify:
            return verify()
        if args.summary:
            summary, _ = _wide_summary()
            print(json.dumps(summary, indent=1, sort_keys=True))
            return 0
        return None


PROBE = ProbeBatch()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
