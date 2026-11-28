#!/usr/bin/env python3
"""Official probes for the four taper rows, batch ``20-taper``.

Four probes, pre-registered by name and method before
any run, measured over the same populations and with the same raster and
outline machinery ``tools/measure_probe_batch.py`` uses, and landed
into ``refdata/wide/verdicts.json`` / ``domains.json`` under the same
discipline as the other probe modules:

``one_arm_taper_ratio``
    the 1's flag limb, over the bound faces whose 1 draws a flag.  SUBSET
    POPULATION: a 1 that never shows two ink runs draws no flag and yields
    nothing.  The flag detector is ``ProbeProfile._one_flag_band``, reused
    unchanged.
``five_arm_taper_ratio``
    the 5's upper arm, over all 72.  The arm band detector is the band
    construction inside ``ProbeProfile.p_five_bow``, reused here.
``t_stem_taper_ratio`` / ``f_stem_taper_ratio``
    the t's and f's stems from just below the crossbar down to the foot /
    descender, over all 72.  Nothing else in this repository measures whether
    t and f are `taper:` adopters.

Pre-registration
----------------
``METHOD`` below was written before the official run.  Every entry states the
construction this code actually performs, including each threshold, and was
fixed before the first face was measured.

Two populations, deliberately distinguished:

* the **replication set** -- the 68 ``refdata/wide/*.ttf`` faces.  ``--summary``
  is about this set and this set only, and its numbers are recorded in the
  run's blob so the run is reproducible.
* the **bound population** -- the 72-face bound text-face population
  (``measure_probe_batch.bound_population()``), which is the population
  ``verdicts.json`` states and the evidence checker binds.  Every verdict row
  is over that population.

    python tools/measure_taper.py --verify   # the three narrow references
    python tools/measure_taper.py --summary  # the replication-set summary
    python tools/measure_taper.py            # -> refdata/wide/taper-probes.json

The rows this probe produces reach ``verdicts.json`` through
``tools/regenerate_evidence.py``, which regenerates that artifact whole from
every probe's ``official_run()``.
"""
from __future__ import annotations

import json
import math
import os
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

import probe                                                   # noqa: E402
import measure_wide as mw                                      # noqa: E402
import measure_probe_batch as mpb                              # noqa: E402

ROOT, WIDE, REFDATA = probe.ROOT, probe.WIDE, probe.REFDATA


# --------------------------------------------------------------------------
# the pre-registration
# --------------------------------------------------------------------------

#: The brief for these four probes, quoted verbatim.
PREREGISTRATION_2_8 = (
    "**`one_arm_taper_ratio`** -- over the 38 bound faces whose 1 draws a "
    "flag, at the flag's own limb: sample the perpendicular ink thickness at "
    "10 % and 90 % of the limb's chord length (the same band the PROBE-BATCH "
    "flag detector accepts: band >= 0.05 of the ink height, >= 10 rows), and "
    "record thickness(10 %) / thickness(90 %) with 90 % the end nearer the "
    "stem.  Unit `ratio`, so `TOL[\"ratio\"]` binds.  Companion "
    "**`five_arm_taper_ratio`** over all 72, same construction on the 5's "
    "upper arm.\n\n"
    "**`t_stem_taper_ratio`** and **`f_stem_taper_ratio`** -- over all 72, "
    "the perpendicular stem thickness at the crossbar and at 90 % of the way "
    "to the foot (t) or to the descender (f), lower over upper.  **Run these "
    "two before anyone claims t and f as adopters**, because §2.2 shows the "
    "claim currently rests on nothing in this repository."
)

#: The limb's chord, stated once because both limb probes obey it.
_CHORD = (
    "THE LIMB'S CHORD IS THE SEPARABLE SPAN.  A limb can only be measured "
    "where a scanline separates it from what it joins, so the chord runs "
    "between the OUTERMOST COLUMNS ON WHICH THE LIMB IS SEPARABLE, of 201 "
    "scanned across the limb's raw h-span.  For the 1's flag the raw span is "
    "ink-left to the stem's left edge; the limb's run in a column is that "
    "column's TOPMOST ink run (left of the stem's left edge the topmost ink "
    "IS the flag -- a foot serif reaching left is a lower run and is not "
    "taken), and the column is separable while that run's top stays more "
    "than 0.02 of the ink height below the glyph's ink top, a run that has "
    "reached the ink top having merged into the stem's top corner and no "
    "longer being the flag alone.  For the 5's arm the raw span is the "
    "widest row's [bl, br] and a column is separable when its topmost run "
    "does NOT continue below the arm band's bottom by more than 0.01 of the "
    "ink height -- the probe batch's own corner test: a column that does "
    "is the corner turning down into the drop, which is the joint and not "
    "the arm.  "
    "One rule, applied to both limbs: the measurable limb is the part a "
    "scanline can tell apart.  The bow probe's own run filter (the run's top "
    "inside the two-run band widened by 0.02 of the ink height) will NOT do "
    "here: it exists to pick a run for a probe that already insets 15 % at "
    "each end, and it throws away columns on which the flag is perfectly "
    "separable -- on one of the narrow references it leaves 36 % of the raw "
    "span and produces no run at all at the 90 % sample.  The rule above "
    "replaces it, and leaves the two limb probes with one chord rule instead "
    "of two."
)

#: The chord-parameter convention, stated once because both limb probes and
#: both stem probes obey it and the sign of every verdict depends on it.
_ORIENTATION = (
    "CHORD ORIENTATION.  The limb's chord is parameterised 0 at its FREE end "
    "(the terminal that meets nothing) and 1 at its JOINT end (the end nearer "
    "the stem).  The reported ratio is always "
    "thickness(0.10) / thickness(0.90) -- the free end over the joint end -- "
    "so a limb that tapers towards its free terminal reads BELOW 1 and a "
    "monoline limb reads 1.  For the 1's flag the free end is the LEFT tip "
    "and the joint is the stem on the right, so the chord runs left -> right.  "
    "For the 5's arm the joint is the LEFT corner where the bar turns down "
    "into the drop and the free end is the RIGHT terminal, so the chord runs "
    "right -> left.  The stem probes obey the same sense by construction: "
    "'lower over upper' is the far end over the crossbar end, so a stem that "
    "narrows downward reads below 1."
)

#: How a perpendicular thickness is obtained.  Fixed in METHOD before the
#: run.
_PERPENDICULAR = (
    "PERPENDICULAR THICKNESS.  The 1's flag and the 5's arm run roughly "
    "horizontally, so they are sampled by COLUMN and the raw reading is the "
    "height H of the limb's own ink run in that column.  H is NOT reported "
    "raw: a stroke of perpendicular thickness T running at angle theta to the "
    "horizontal is cut by a vertical line in a chord of length T / |cos "
    "theta|, so the reported thickness is T = H * |cos theta| = H / "
    "sqrt(1 + m^2), where m = dy/dx is the limb's LOCAL slope estimated by "
    "least squares from the run-midpoint track over the columns within 0.15 "
    "of the chord length of the sample column (at least 3 such columns, "
    "otherwise the fit over the whole track is used).  The correction is "
    "applied identically at both sample points and in both limb probes; it "
    "matters, because the 1's flag is steep and its slope is not the same at "
    "the tip as at the stem, and an uncorrected ratio would report that "
    "difference as taper.  The t and f stems are plumb, so a SCANLINE's run "
    "WIDTH is already the perpendicular thickness and no correction is "
    "applied to them."
)

METHOD = {
    "pre-registration": PREREGISTRATION_2_8,
    "conventions": (
        "Geometry comes from SettlingProfile.cg() (always overlap-simplified, "
        "the module docstring of measure_settling.py explains why), through "
        "measure_probe_batch.ProbeProfile, which this batch subclasses so the "
        "1's flag detector and the 5's arm-band detector are literally that "
        "module's code and not a re-implementation.  Every quantity is a "
        "within-glyph ratio of two ink thicknesses of the SAME stroke in the "
        "SAME face; no font metric enters, and the two thicknesses are in the "
        "same units so the ratio is scale-free."),
    "orientation": _ORIENTATION,
    "chord": _CHORD,
    "perpendicular": _PERPENDICULAR,
    "one_arm_taper_ratio": (
        "The flag band is `ProbeProfile._one_flag_band`, unchanged: "
        "the rows on which the 1 shows exactly two ink runs, a face "
        "qualifying with at least 10 such rows spanning at least 0.05 of the "
        "ink height with the band's top above 0.40 of it so a foot serif "
        "cannot claim it.  That detector alone decides which faces enter the "
        "population.  The raw h-span is ink-left to the stem's left edge, the "
        "stem's left edge being the minimum over the band's rows of the "
        "second run's left, exactly as the bow probe defines it; the "
        "measured chord is the separable part of it (`chord`), with parameter "
        "0 at the LEFT (the free tip) and 1 at the RIGHT (the end nearer the "
        "stem).  At a sample column the flag's run is the "
        "column's topmost ink run and its height is corrected for the local "
        "slope as `perpendicular` says.  Both sample columns must yield such "
        "a run and both corrected thicknesses must be positive, or the face "
        "is a FAILURE.  SUBSET POPULATION: only the faces the flag detector "
        "accepts."),
    "five_arm_taper_ratio": (
        "The arm is the 5's top bar and its band is `ProbeProfile`'s, "
        "unchanged: "
        "the widest row of the top 30 % of the glyph, walking up and down "
        "while the row's total ink width stays at or above 0.60 of that "
        "widest, giving the band [ybot, ytop] and the widest row's h-span "
        "[bl, br].  The measured chord is the separable part of [bl, br] "
        "(`chord`), with parameter 0 at the RIGHT (the free terminal) and 1 "
        "at the LEFT (the joint, where the bar turns down into the drop) -- "
        "the 5's arm joins its drop on the left where the 1's flag joins its "
        "stem on the right, so the chord runs the other way and the reported "
        "ratio still reads free-end over joint-end.  Thickness is the "
        "column's run height, clipped above at ytop as that module clips it, "
        "slope-corrected as `perpendicular` says.  Both sample columns must "
        "be separable with a positive corrected thickness, or the face is a "
        "FAILURE.  Whole population."),
    "t_stem_taper_ratio / f_stem_taper_ratio": (
        "One construction, run on t and on f.  THE CROSSBAR is the widest row "
        "of the UPPER HALF of the glyph's ink box (401 rows from the ink top "
        "down to mid-height, the row of greatest total ink width); the bar's "
        "band is found by walking DOWN from that row while the row's total "
        "ink width stays at or above 0.60 of the widest -- the same 0.60 "
        "walk the 5's arm band uses, so the two probes of this batch treat a "
        "bar the same way.  THE UPPER SAMPLE is the row 0.02 of the ink "
        "height BELOW the bar's band bottom, so none of the bar's own ink is "
        "in it.  SEPARATING THE STEM FROM THE BAR: at that row the glyph must "
        "show EXACTLY ONE ink run -- below the crossbar a t and an f are a "
        "bare stem -- and that run's width must lie in [0.40, 2.00] lowercase "
        "stem widths where the face has a lowercase stem.  Either test "
        "failing means the row is still inside the bar (or inside a hook), "
        "and the face is a FAILURE rather than a wrong number.  That run is "
        "the stem, its width is the upper thickness, and its midpoint is the "
        "PLUMB LINE x_ref.  THE LOWER SAMPLE is at 90 % of the way from the "
        "upper sample row down to the glyph's INK BOTTOM (t's foot, f's "
        "descender).  SEPARATING THE STEM FROM THE TAIL: the stem run is "
        "tracked down in 200 equal steps, at each step taking the run of "
        "greatest overlap with the previous step's run; three tests must all "
        "hold at the lower sample or the face is a FAILURE -- (a) the chain "
        "never breaks (some run overlaps the previous one at every step), "
        "(b) the run at 90 % still straddles the plumb line x_ref, and (c) "
        "its width is at most 1.50 times the upper width.  (c) is the tail "
        "test: a stem may taper to any degree and still be a stem, but a run "
        "that has GROWN by half has swallowed the tail's curl, the foot serif "
        "or f's descending hook, and is not the stem any more.  The reported "
        "ratio is lower over upper, so a stem that narrows downward reads "
        "below 1.  Whole population."),
    "failures": (
        "Every probe appends a human-readable line to `self.failures` when it "
        "cannot measure a face, exactly as the probe-batch probes do, and the "
        "run's blob records them per face under `probe_failures` and counted "
        "under `failure_reasons`.  A null result is a result: the "
        "pre-registration names 'the probe fails to measure on more than "
        "half the faces' as one of the four dispositions, so a probe that finds "
        "nothing is reported as a finding and not repaired after the fact."),
}


#: subject population for the SUBSET row
POP_FLAGGED_ONE = "faces whose 1 draws a flag (the glyph shows two ink runs)"

#: thresholds, all fixed before the run (see METHOD)
CORNER_CLEARANCE = 0.01        # of the ink height, below the arm band's bottom
MERGE_CLEARANCE = 0.02         # of the ink height, below the 1's ink top
BAR_BAND_FRAC = 0.60           # the width fraction the bar-band walk holds to
BAR_CLEARANCE = 0.02           # of the ink height, below the crossbar band
STEM_LO, STEM_HI = 0.40, 2.00  # the stem run's width, in lowercase stems
TAIL_GROWTH = 1.50             # beyond this the run is the tail, not the stem
SLOPE_WINDOW = 0.15            # of the chord, the local slope fit's half-width
SAMPLE_LO, SAMPLE_HI = 0.10, 0.90


def _local_slope(track: Sequence[Tuple[float, float]], x: float,
                 half_width: float) -> float:
    """dy/dx of ``track`` near ``x``; the whole-track fit if the window is thin."""
    near = [p for p in track if abs(p[0] - x) <= half_width]
    if len(near) < 3:
        near = list(track)
    if len(near) < 2:
        return 0.0
    xs = np.array([p[0] for p in near], float)
    ys = np.array([p[1] for p in near], float)
    if float(xs.max() - xs.min()) < 1e-9:
        return 0.0
    return float(np.polyfit(xs, ys, 1)[0])


def _perp(height: float, slope: float) -> float:
    """A vertical chord of ``height`` through a limb of slope ``slope``."""
    return height / math.sqrt(1.0 + slope * slope)


class TaperProfile(mpb.ProbeProfile):
    """``ProbeProfile`` plus the four taper probes."""

    # -- the two limbs -----------------------------------------------------
    def _limb_taper(self, name: str, raw_lo: float, raw_hi: float,
                    free: str, thickness_at) -> Dict[str, float]:
        """The shared limb construction: separable chord, slope, two samples.

        ``[raw_lo, raw_hi]`` is the limb's raw h-span; ``thickness_at(x)``
        returns ``(bottom, top)`` of the limb's own ink run in that column, or
        ``None`` when the limb is not separable there.  ``free`` is the side
        (``"left"`` / ``"right"``) carrying the limb's FREE terminal, i.e.
        chord parameter 0.
        """
        scan = [raw_lo + (raw_hi - raw_lo) * i / 200.0 for i in range(201)]
        track: List[Tuple[float, float]] = []
        for x in scan:
            run = thickness_at(x)
            if run is None:
                continue
            track.append((x, (run[0] + run[1]) / 2.0))
        if len(track) < 5:
            self.failures.append(
                f"{name}: limb separable on {len(track)} of 201 columns, need 5")
            return {}
        xs = [p[0] for p in track]
        chord0, chord1 = ((min(xs), max(xs)) if free == "left"
                          else (max(xs), min(xs)))
        length = abs(chord1 - chord0)
        if length <= 0:
            self.failures.append(f"{name}: limb chord has no length")
            return {}
        out: Dict[str, float] = {}
        thick: Dict[float, float] = {}
        for frac in (SAMPLE_LO, SAMPLE_HI):
            x = chord0 + (chord1 - chord0) * frac
            run = thickness_at(x)
            if run is None:
                self.failures.append(
                    f"{name}: no limb ink run at {frac:.0%} of the chord")
                return {}
            m = _local_slope(track, x, SLOPE_WINDOW * length)
            t = _perp(run[1] - run[0], m)
            if not (t > 0):
                self.failures.append(
                    f"{name}: non-positive thickness at {frac:.0%} of the chord")
                return {}
            thick[frac] = t
        out[f"{name}_taper_ratio"] = thick[SAMPLE_LO] / thick[SAMPLE_HI]
        return out

    def p_one_flag_taper(self) -> Dict[str, float]:
        found = self._one_flag_band()          # the flag detector, unchanged
        if found is None:
            self.failures.append("one_flag: the 1 draws no flag band")
            return {}
        g, lo, hi = found
        x0, y0, x1, y1 = g.bounds
        h = y1 - y0
        rows = [y for y in (lo + (hi - lo) * i / 200.0 for i in range(201))
                if len(g.h_runs(y)) == 2]
        if not rows:
            self.failures.append("one_flag: the two-run band is empty")
            return {}
        stem_left = min(g.h_runs(y)[1][0] for y in rows)
        span = stem_left - x0
        if span <= 0:
            self.failures.append("one_flag: the flag has no h-span")
            return {}

        def run_at(x: float):
            col = g.v_runs(x)
            if not col:
                return None
            t = max(col, key=lambda r: r[1])          # the topmost run: the flag
            if t[1] > y1 - MERGE_CLEARANCE * h:       # merged into the stem top
                return None
            return t

        return self._limb_taper("one_arm", x0, stem_left, "left", run_at)

    def p_five_arm_taper(self) -> Dict[str, float]:
        g = self.cg("5")
        if g is None:
            self.failures.append("five_arm: no 5")
            return {}
        x0, y0, x1, y1 = g.bounds
        h = y1 - y0
        if h <= 0:
            self.failures.append("five_arm: the 5 has no ink height")
            return {}
        # the arm band, unchanged
        rows = [y1 - h * 0.30 * i / 200.0 for i in range(201)]
        widths = [sum(b - a for a, b in g.h_runs(y)) for y in rows]
        wmax = max(widths)
        if wmax <= 0:
            self.failures.append("five_arm: no ink in the top 30%")
            return {}
        best = int(np.argmax(widths))
        j = best
        while j + 1 < len(widths) and widths[j + 1] >= BAR_BAND_FRAC * wmax:
            j += 1
        k = best
        while k - 1 >= 0 and widths[k - 1] >= BAR_BAND_FRAC * wmax:
            k -= 1
        ybot, ytop = rows[j], rows[k]
        if ytop - ybot < 0.02 * h:
            self.failures.append("five_arm: the arm band is thinner than 0.02")
            return {}
        wide = g.h_runs(rows[best])
        if not wide:
            self.failures.append("five_arm: the widest row has no ink")
            return {}
        bl, br = wide[0][0], wide[-1][1]
        if br - bl <= 0:
            self.failures.append("five_arm: the arm has no h-span")
            return {}

        def run_at(x: float):
            col = [t for t in g.v_runs(x) if t[1] >= ybot - 1e-9]
            if not col:
                return None
            t = max(col, key=lambda r: r[1])
            if t[0] < ybot - CORNER_CLEARANCE * h:   # the corner into the drop
                return None
            return (t[0], min(t[1], ytop))

        return self._limb_taper("five_arm", bl, br, "right", run_at)

    # -- the two stems -----------------------------------------------------
    def _stem_taper(self, ch: str, name: str) -> Dict[str, float]:
        g = self.cg(ch)
        if g is None:
            self.failures.append(f"{name}_stem: no {ch}")
            return {}
        x0, y0, x1, y1 = g.bounds
        h = y1 - y0
        if h <= 0:
            self.failures.append(f"{name}_stem: the {ch} has no ink height")
            return {}
        rows = [y1 - h * 0.50 * i / 400.0 for i in range(401)]   # top -> mid
        widths = [sum(b - a for a, b in g.h_runs(y)) for y in rows]
        wmax = max(widths)
        if wmax <= 0:
            self.failures.append(f"{name}_stem: no ink in the upper half")
            return {}
        best = int(np.argmax(widths))
        j = best
        while j + 1 < len(widths) and widths[j + 1] >= BAR_BAND_FRAC * wmax:
            j += 1
        y_upper = rows[j] - BAR_CLEARANCE * h
        if y_upper <= y0:
            self.failures.append(
                f"{name}_stem: the crossbar band reaches the ink bottom")
            return {}
        r = g.h_runs(y_upper)
        if len(r) != 1:
            self.failures.append(
                f"{name}_stem: {len(r)} ink runs below the crossbar, need 1")
            return {}
        stem = r[0]
        w_up = stem[1] - stem[0]
        if w_up <= 0:
            self.failures.append(f"{name}_stem: the stem run has no width")
            return {}
        if self.lc_stem:
            ratio = w_up / self.lc_stem
            if not (STEM_LO <= ratio <= STEM_HI):
                self.failures.append(
                    f"{name}_stem: the run below the crossbar is "
                    f"{ratio:.2f} lowercase stems, outside "
                    f"[{STEM_LO:.2f}, {STEM_HI:.2f}] -- not a bare stem")
                return {}
        x_ref = (stem[0] + stem[1]) / 2.0
        y_low = y_upper - SAMPLE_HI * (y_upper - y0)
        prev = stem
        for i in range(1, 201):
            y = y_upper - (y_upper - y_low) * i / 200.0
            cand = [t for t in g.h_runs(y) if t[1] > prev[0] and t[0] < prev[1]]
            if not cand:
                self.failures.append(
                    f"{name}_stem: the stem run breaks at "
                    f"{(y_upper - y) / (y_upper - y_low):.0%} of the descent")
                return {}
            base = prev
            prev = max(cand, key=lambda t: min(t[1], base[1]) - max(t[0], base[0]))
        w_low = prev[1] - prev[0]
        if not (prev[0] <= x_ref <= prev[1]):
            self.failures.append(
                f"{name}_stem: the run at 90% no longer straddles the "
                f"stem's plumb line -- not plumb-continuous with the stem")
            return {}
        if w_low > TAIL_GROWTH * w_up:
            self.failures.append(
                f"{name}_stem: the run at 90% has grown to {w_low / w_up:.2f} "
                f"of the stem width -- the tail/foot has merged, not "
                f"plumb-continuous with the stem")
            return {}
        return {f"{name}_stem_taper_ratio": w_low / w_up}

    def p_t_stem_taper(self) -> Dict[str, float]:
        return self._stem_taper("t", "t")

    def p_f_stem_taper(self) -> Dict[str, float]:
        return self._stem_taper("f", "f")

    PROBES: Tuple[Tuple[str, str], ...] = (
        ("one_flag_taper", "p_one_flag_taper"),
        ("five_arm_taper", "p_five_arm_taper"),
        ("t_stem_taper", "p_t_stem_taper"),
        ("f_stem_taper", "p_f_stem_taper"),
    )


# --------------------------------------------------------------------------
# the rows this tool lands
# --------------------------------------------------------------------------

NEW_ROWS = (
    "f_stem_taper_ratio",
    "five_arm_taper_ratio",
    "one_arm_taper_ratio",
    "t_stem_taper_ratio",
)

SUBSET_ROWS = {"one_arm_taper_ratio": POP_FLAGGED_ONE}

_PERP_NOTE = (
    "the vertical run height corrected for the limb's local slope "
    "(T = H / sqrt(1 + m^2), m from the run-midpoint track), so the reading "
    "is a perpendicular thickness and not a scanline chord")

DOMAINS = {
    "one_arm_taper_ratio": {
        "axis": "none",
        "cross_subject": False,
        "domain": "length-ratio",
        "note": ("one's flag limb: the perpendicular ink thickness at 10 % of "
                 "the flag's chord (the free tip) over the thickness at 90 % "
                 "(the end nearer the stem), so below 1 the flag narrows "
                 "towards its tip -- a wedge.  " + _PERP_NOTE + ".  SUBSET "
                 "POPULATION: only the faces whose 1 draws a flag, gated by "
                 "the probe batch's flag detector"),
        "reference": "the same limb's thickness at the other sample point",
        "space": "ink",
        "subject": "one",
    },
    "five_arm_taper_ratio": {
        "axis": "none",
        "cross_subject": False,
        "domain": "length-ratio",
        "note": ("five's upper arm: the perpendicular ink thickness at 10 % "
                 "of the arm's chord (the free right terminal) over the "
                 "thickness at 90 % (the left corner where the bar turns down "
                 "into the drop), so below 1 the arm narrows towards its free "
                 "terminal.  " + _PERP_NOTE + ".  The corner columns, whose "
                 "ink continues below the arm band, are the joint and not the "
                 "limb, and bound the chord"),
        "reference": "the same limb's thickness at the other sample point",
        "space": "ink",
        "subject": "five",
    },
    "t_stem_taper_ratio": {
        "axis": "none",
        "cross_subject": False,
        "domain": "length-ratio",
        "note": ("t's stem: the run width 90 % of the way from just below the "
                 "crossbar down to the ink bottom, over the run width just "
                 "below the crossbar -- lower over upper, so below 1 the stem "
                 "narrows downward.  The stem is plumb, so a scanline's run "
                 "width IS the perpendicular thickness.  A face whose run at "
                 "90 % is not plumb-continuous with the stem (the tail's curl "
                 "or a foot serif has merged into it) is a failure, not a "
                 "number"),
        "reference": "the same stem's width at the crossbar",
        "space": "ink",
        "subject": "t",
    },
    "f_stem_taper_ratio": {
        "axis": "none",
        "cross_subject": False,
        "domain": "length-ratio",
        "note": ("f's stem: the run width 90 % of the way from just below the "
                 "crossbar down to the ink bottom (the descender where the f "
                 "has one), over the run width just below the crossbar -- "
                 "lower over upper, so below 1 the stem narrows downward.  "
                 "The stem is plumb, so a scanline's run width IS the "
                 "perpendicular thickness.  A face whose run at 90 % is not "
                 "plumb-continuous with the stem (a descending hook has "
                 "merged into it) is a failure, not a number"),
        "reference": "the same stem's width at the crossbar",
        "space": "ink",
        "subject": "f",
    },
}


# --------------------------------------------------------------------------
# the disposition table, applied to a row
# --------------------------------------------------------------------------

#: the adoption bar: "the ratio row reads FREE with a mean at or above 0.95"
MONOLINE_BAR = 0.95


def disposition(row: Optional[Dict], n_pop: int) -> Dict[str, object]:
    """Which branch of the disposition table a row falls in."""
    if row is None:
        return {"branch": "null result",
                "adopt": False,
                "why": ("the probe produced no row: fewer than the analyser's "
                        "minimum of measurable faces")}
    if row["n"] * 2 < n_pop:
        return {"branch": "null result",
                "adopt": False,
                "why": (f"measured on {row['n']} of {n_pop} faces -- more than "
                        f"half the faces failed, so the limb is not separable "
                        f"by scanline and the glyph does not adopt")}
    if row["verdict"] == "BANDED":
        return {"branch": "BANDED",
                "adopt": True,
                "why": ("the taper is class-indexed: the neutral becomes a "
                        "`kind: norm` row with class columns and the banded "
                        "protocol applies")}
    if row["verdict"] == "FREE" and row["mean"] >= MONOLINE_BAR:
        return {"branch": "FREE with mean >= 0.95",
                "adopt": False,
                "why": (f"mean {row['mean']:.4f} is at or above {MONOLINE_BAR}: "
                        f"the limb is effectively monoline, the glyph does not "
                        f"adopt, and the refusal is the evidence")}
    if row["verdict"] == "FREE":
        return {"branch": "FREE and materially below 1",
                "adopt": True,
                "why": (f"mean {row['mean']:.4f} is materially below 1: the "
                        f"limb tapers, `taper:` is the construct and the mean "
                        f"is the neutral")}
    return {"branch": f"{row['verdict']} (outside the disposition table)",
            "adopt": False,
            "why": ("the table names FREE, BANDED and the null result; an "
                    "INVARIANT ratio row is none of them and is reported as "
                    "it stands")}


# --------------------------------------------------------------------------
# populations and runs
# --------------------------------------------------------------------------

def _measure(faces):
    """``(measures, classes, failures)`` over *faces* -- the probe's sweep."""
    return PROBE.sweep(faces=faces, guard=False, skip_empty=False,
                       banner=None)


def _summary(measures: Dict[str, Dict[str, float]]) -> Dict[str, object]:
    out: Dict[str, object] = {}
    for name in NEW_ROWS:
        vals = [v[name] for v in measures.values() if name in v]
        if not vals:
            out[name] = {"n": 0}
            continue
        out[name] = {"n": len(vals),
                     "mean": round(float(np.mean(vals)), 4),
                     "min": round(min(vals), 4), "max": round(max(vals), 4)}
    return out


def replication_summary() -> Dict[str, object]:
    # ``mpb.wide_ttf_set()`` -- the 68 ``refdata/wide/*.ttf`` faces the
    # summary is pre-registered over.
    faces = [(label, "?", path, None)
             for label, path in mpb.wide_ttf_set()]
    measures, _classes, failures = _measure(faces)
    out = _summary(measures)
    out["_faces"] = len(measures)
    out["_failed_faces"] = {k: v for k, v in sorted(failures.items())}
    return out


def _failure_reasons(failures: Dict[str, List[str]]) -> Dict[str, Dict[str, int]]:
    """Per-probe failure counts, keyed by the reason's leading clause."""
    out: Dict[str, Dict[str, int]] = {}
    for lines in failures.values():
        for line in lines:
            probe = line.split(":", 1)[0]
            reason = line.split(":", 1)[1].strip() if ":" in line else line
            # collapse the numbers out of a reason so like reasons collect
            key = "".join("#" if c.isdigit() else c for c in reason)
            out.setdefault(probe, {})
            out[probe][key] = out[probe].get(key, 0) + 1
    return out


# --------------------------------------------------------------------------
# the narrow-reference sanity check
# --------------------------------------------------------------------------

def _narrow_refs() -> List[Tuple[str, str, Optional[str]]]:
    """The population's DROP-IN faces, resolved to the files this tree has.

    A loader of files whose contents the manifest decides
    (``measure_wide.drop_ins()``, resolved once as ``mw.KNOWN``).

    It moves no row: ``narrow_references`` is provenance in this module's
    sidecar and the four ``NEW_ROWS`` are computed over the bound population
    before it is read.
    """
    return [(label, os.path.join(REFDATA, fname), family)
            for label, fname, family in mw.KNOWN
            if os.path.exists(os.path.join(REFDATA, fname))]


def narrow_values() -> Dict[str, Dict[str, float]]:
    out: Dict[str, Dict[str, float]] = {}
    for label, path, family in _narrow_refs():
        res = TaperProfile(path, label, "grotesque", family).measure_probe_batch()
        out[label] = {"measures": res["measures"], "failures": res["failures"]}
    return out


def verify() -> int:
    """Print the narrow references so the DIRECTION can be checked.

    One of these faces draws its 1-flag as a WEDGE -- its two ink edges bow
    in opposite senses, which is a taper and not a path bow.  A tapering flag
    must read BELOW 1 here.  This mode asserts nothing:
    it prints the numbers, under the labels the manifest gives the faces, so a
    human can see whether the probe points the way the repository already says
    the glyph is drawn.
    """
    values = narrow_values()
    print("narrow references (the direction check, not a bar):")
    print("  a tapering limb reads BELOW 1; one of these faces draws its "
          "1-flag as a wedge, so one_arm_taper_ratio < 1 is the "
          "expected sign there\n")
    print(f"  {'measure':24s} " + "".join(f"{lab:>12s}"
                                          for lab in sorted(values)))
    for name in NEW_ROWS:
        cells = []
        for lab in sorted(values):
            v = values[lab]["measures"].get(name)
            cells.append(f"{'—':>12s}" if v is None else f"{v:12.4f}")
        print(f"  {name:24s} " + "".join(cells))
    print()
    for lab in sorted(values):
        for line in values[lab]["failures"]:
            print(f"  [{lab}] {line}")
    return 0




class Taper(probe.Probe):
    """The four pre-registered taper probes."""

    module = "measure_taper"
    batch = "20-taper"
    out = "taper-probes.json"
    landed = NEW_ROWS
    keep = "landed"
    analyse_kw = {"min_n_abs": 5, "min_n_frac": 0.0}
    method = METHOD
    domains = DOMAINS
    round_note = "the taper batch, batch 20-taper"
    population_note = (
        "measures are over the 72-face bound text-face population "
        "(measure_wide2.py's population filter, via "
        "measure_probe_batch.bound_population()), the population "
        "verdicts.json states and the evidence checker binds; "
        "`replication` is over the 68-face refdata/wide/*.ttf "
        "replication set and exists so the run is reproducible")

    def profile(self, label, klass, path, family):
        return TaperProfile(path, label, klass, family)

    def measure_face(self, profile):
        return profile.measure_probe_batch()["measures"]

    def official_run(self, **kw):
        faces = self.population()
        print(f"bound population: {len(faces)} bound text faces")
        sweep = self.sweep(faces=faces, guard=False, skip_empty=False,
                           banner=None)
        rows, _pop = self.analyse(sweep.measures)
        landed = self.stamp(rows)
        for r in landed:
            if r["measure"] in SUBSET_ROWS:
                r["flags"] = list(r["flags"]) + ["SUBSET-POPULATION"]
                r["population"] = SUBSET_ROWS[r["measure"]]
        for r in landed:
            print(f"  {r['verdict']:9s} {r['measure']:24s} "
                  f"unit {r['unit']:5s} n {r['n']:2d}  "
                  f"mean {r['mean']:+.4f}  sd {r['sd']:.4f}  "
                  f"range {r['range']:.4f}  "
                  f"[{r['min']:+.4f}, {r['max']:+.4f}]  "
                  f"eta2 {r['eta2'] if r['eta2'] is None else round(r['eta2'], 4)}"
                  f"  tol {r['tol']}")
        by = {r["measure"]: r for r in landed}
        dispositions = {name: disposition(by.get(name), len(faces))
                        for name in NEW_ROWS}
        counts = {name: sum(1 for v in sweep.measures.values() if name in v)
                  for name in NEW_ROWS}
        print("\nmeasured faces per probe:")
        for name in NEW_ROWS:
            print(f"  {name:24s} {counts[name]:2d} / {len(faces)}")
        print("\ndisposition:")
        for name in NEW_ROWS:
            d = dispositions[name]
            print(f"  {name:24s} {d['branch']}\n      {d['why']}")
        return self.header(
            population=sorted(label for label, _k, _p, _f in faces),
            measured_faces=counts, fonts=sweep.measures,
            probe_failures=sweep.failures,
            failure_reasons=_failure_reasons(sweep.failures),
            rows=landed, domains=self.domains, disposition=dispositions,
            narrow_references=narrow_values(),
            replication=replication_summary())

    def check(self) -> int:
        """This probe pre-registers a disposition, not a reference column.

        Its guard is ``--verify`` (the direction check over the narrow
        references) and ``--summary`` (the replication-set summary), both
        below: neither is a bar, and there is no table of numbers to
        reproduce.
        """
        return verify()

    def arguments(self, ap):
        ap.add_argument("--verify", action="store_true",
                        help="print the three narrow references "
                             "(direction check)")
        ap.add_argument("--summary", action="store_true",
                        help="print the replication-set summary")

    def dispatch(self, args):
        if args.verify:
            return verify()
        if args.summary:
            print(json.dumps(replication_summary(), indent=1, sort_keys=True))
            return 0
        return None


PROBE = Taper()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
