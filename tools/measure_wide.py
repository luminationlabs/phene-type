#!/usr/bin/env python3
"""Measure the WIDE reference corpus and classify every property.

Purpose
-------
``refdata/metrics/`` was built from the population's three drop-in faces, all
of them neo-grotesques.  A number of "structural facts" asserted in
``corpus/*.yaml`` headers rest on those three agreeing — which is a very weak
test, because the three are the same design class and two of them are one
spacing design.  This tool measures the same properties over 30-45
professional text faces spanning four style classes so each property can be
labelled:

  INVARIANT  the property is the same everywhere (letter IDENTITY)
  BANDED     tight inside a style class, different between classes (CLASS NORM)
  FREE       varies widely everywhere (STYLE)

Normalisation
-------------
No measure is reported in raw font units.  Every measure is either

* a ratio of two lengths inside the same font (bar height over cap height,
  stroke over stem, x over the glyph's own ink width), or
* per-mille of the em (``*_pm``) for the handful of absolute sizes.

Ratios against the glyph's *own ink box* are preferred over ratios against the
advance width, because sidebearings are a spacing decision, not a shape one.

Serif robustness
----------------
Serif faces trip probes tuned on sans.  Three rules are applied throughout and
noted per probe in ``METHOD``:

1. **Stems are measured mid-stroke.**  Lowercase stems at 0.50 x-height,
   cap stems at 0.30 and 0.70 cap-height (median of the two), both far from
   the serif brackets at the extremities.  For ``H`` the two heights also
   straddle the crossbar so the bar is never included.
2. **Extremities are sampled in a band, not at a point.**  A serif turns a
   single terminal point into a 10%-of-width slab; probes that want "where the
   stroke ends" take the extremum over an explicit band and record the band.
3. **Run *tracking* rather than run *counting*.**  Serif brackets change how
   many ink runs a scanline crosses; every probe that follows a feature
   follows it by interval overlap (the ``track_gap`` idea from
   ``measure_refs.py``) instead of trusting a run index.

Failures are logged per font per measure; a font missing a glyph, or a probe
that cannot find its feature, yields ``null`` and a log line rather than a
crash.

Usage
-----
    python tools/measure_wide.py --verify        # reproduce the 3 known fonts
    python tools/measure_wide.py                 # measure the wide corpus
    python tools/measure_wide.py --debug-overlays
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
import traceback
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from fontTools.pens.boundsPen import BoundsPen  # noqa: E402

from measure_refs import (  # noqa: E402
    FlattenPen,
    FontProfile,
    GlyphGeometry,
    bbox_of,
    widest_run,
)

try:
    import pathops                       # skia-pathops, already a dependency
except ImportError:                      # pragma: no cover
    pathops = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFDATA = os.path.join(ROOT, "refdata")
WIDE = os.path.join(REFDATA, "wide")

Run = Tuple[float, float]


# ==========================================================================
# small geometry helpers
# ==========================================================================

def runs_at(g: GlyphGeometry, y: float) -> List[Run]:
    return g.h_runs(y)


def ink_left(g: GlyphGeometry, y: float) -> Optional[float]:
    r = g.h_runs(y)
    return r[0][0] if r else None


def ink_right(g: GlyphGeometry, y: float) -> Optional[float]:
    r = g.h_runs(y)
    return r[-1][1] if r else None


def v_ink_bottom(g: GlyphGeometry, x: float) -> Optional[float]:
    r = g.v_runs(x)
    return r[0][0] if r else None


def v_ink_top(g: GlyphGeometry, x: float) -> Optional[float]:
    r = g.v_runs(x)
    return r[-1][1] if r else None


def tallest_v_run(g: GlyphGeometry, x: float) -> Optional[Run]:
    """The vertical ink run at ``x`` whose top is highest.

    Serif feet make short runs at the baseline; the run that reaches highest is
    the one belonging to the main stroke, which is what every "how low does
    this stroke come" probe actually wants.
    """
    r = g.v_runs(x)
    return max(r, key=lambda t: t[1]) if r else None


def track_run(g: GlyphGeometry, axis: str, start: float, stop: float,
              seed: Run, steps: int = 240,
              merge_guard: float = 2.2) -> List[Tuple[float, Run]]:
    """Follow one ink run from ``start`` to ``stop`` by interval overlap.

    ``axis='h'`` scans horizontal scanlines (the coordinate is y); ``axis='v'``
    scans vertical ones (the coordinate is x).  Returns the list of
    ``(coordinate, run)`` pairs for as far as the run survived.  Tracking stops
    when the run vanishes or grows by more than ``merge_guard`` in one step,
    which is what a junction merge looks like.
    """
    fn = g.h_runs if axis == "h" else g.v_runs
    cur = seed
    out: List[Tuple[float, Run]] = [(start, seed)]
    for i in range(1, steps + 1):
        c = start + (stop - start) * i / steps
        best, best_ov = None, 0.0
        for cand in fn(c):
            ov = min(cand[1], cur[1]) - max(cand[0], cur[0])
            if ov > best_ov:
                best_ov, best = ov, cand
        if best is None:
            break
        if (best[1] - best[0]) > merge_guard * max(cur[1] - cur[0], 1e-6):
            break
        cur = best
        out.append((c, cur))
    return out


class CleanGeometry(GlyphGeometry):
    """:class:`GlyphGeometry` built from an overlap-removed copy of the outline.

    Some faces — most often families that ship only a variable font, where the
    sources were never overlap-removed — draw a counter as a *slit* rather than
    as a separate contour: the path runs round the outside, dives into the eye
    of an ``e`` through a hairline, loops the counter backwards, and comes back
    out.  Nonzero-winding rasterisation renders that correctly, so it is not a
    bug in the font, but it defeats any probe that reasons about contours:
    ``inner_contours()`` finds no counter, and the aperture search finds the
    3-unit hairline instead of the letter's mouth.

    Running the path through skia-pathops' ``simplify`` re-expresses the same
    filled region with one contour per boundary, which is what the probes
    assume.  The bounding box is taken from the *original* outline so it stays
    bit-identical to what ``measure_refs`` reports.
    """

    def __init__(self, glyph_set, glyph_name: str, steps: int = 64):
        self.name = glyph_name
        sp = pathops.Path()
        glyph_set[glyph_name].draw(sp.getPen(glyphSet=glyph_set))
        sp.simplify(fix_winding=True, keep_starting_points=False)
        pen = FlattenPen(glyph_set, steps=steps)
        sp.draw(pen)
        self.contours = [c for c in pen.contours if len(c) >= 3]
        bpen = BoundsPen(glyph_set)
        glyph_set[glyph_name].draw(bpen)
        self.bounds = bpen.bounds
        self.n_contours = len(self.contours)


#: Every glyph the overlap-removal pass covers.  A contour is how a font
#: HAPPENS to have been exported -- a designer's overlapping strokes, or a
#: counter drawn as a slit -- and not a part of the letterform: the measuring
#: stick is the shape as it renders.  The scanline readers already honour
#: that (``GlyphGeometry._runs`` fills by nonzero winding), so this list is
#: what any reading that reasons about CONTOURS needs, and it must therefore
#: hold every character a probe reads, not the letters and digits alone.
#: The symbols joined it when the at sign's inner counter was found reading
#: an overlapping stroke's outer boundary on three faces and no counter at
#: all on a fourth.
def _counter_count(geom) -> int:
    """How many contours of ``geom`` lie inside another contour's box.

    The count of HOLES in the rendered shape, which is the thing a probe
    that reasons about contours is really asking for.  It is compared
    before and after overlap removal: a glyph can come out of `simplify`
    with the same NUMBER of contours and a different topology -- two
    overlapping pieces becoming an outline and its counter -- and the
    substitution guard has to see that, or the probe reads a slit where
    the rendered shape has a hole.
    """
    boxes = []
    for contour in geom.contours:
        xs = [p[0] for p in contour]
        ys = [p[1] for p in contour]
        boxes.append((min(xs), min(ys), max(xs), max(ys)))
    return sum(1 for i, b in enumerate(boxes)
               if any(i != j and b[0] > o[0] and b[1] > o[1]
                      and b[2] < o[2] and b[3] < o[3]
                      for j, o in enumerate(boxes)))


ALL_CHARS = ("abcdefghijklmnopqrstuvwxyz"
             "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
             "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")


def fit_slope(xs: Sequence[float], ys: Sequence[float]) -> Optional[float]:
    """Least-squares dy/dx.  ``None`` when the sample is degenerate."""
    if len(xs) < 3:
        return None
    x = np.asarray(xs, float)
    y = np.asarray(ys, float)
    if x.std() < 1e-9:
        return None
    return float(np.polyfit(x, y, 1)[0])


def _runs_len(runs: Sequence[Run]) -> float:
    return sum(b - a for a, b in runs)


def _runs_intersect(a: Sequence[Run], b: Sequence[Run]) -> List[Run]:
    out, i, j = [], 0, 0
    while i < len(a) and j < len(b):
        lo, hi = max(a[i][0], b[j][0]), min(a[i][1], b[j][1])
        if hi > lo:
            out.append((lo, hi))
        if a[i][1] < b[j][1]:
            i += 1
        else:
            j += 1
    return out


def symmetry_defect(g: GlyphGeometry, mode: str, samples: int = 240
                    ) -> Optional[float]:
    """``1 - IoU`` between the glyph and its own symmetric image.

    ``mode='point'`` rotates the glyph 180 degrees about its ink-box centre;
    ``mode='mirror'`` reflects it in the ink box's vertical centreline.  Both
    are evaluated scanline by scanline as an area ratio, so the answer is a
    single bounded number: 0 is exact symmetry, and it degrades smoothly.

    This replaces the obvious "compare the left edge at ``y`` with the right
    edge at ``H-y``" residual, which is unusable on real letters: an edge
    function jumps discontinuously wherever a terminal starts or ends, and
    pairing two heights across such a jump manufactures an enormous residual
    out of a shape that is in fact nearly symmetric.  Comparing *areas* has no
    such failure mode.
    """
    if g.bounds is None:
        return None
    x0, y0, x1, y1 = g.bounds
    inter_tot = 0.0
    union_tot = 0.0
    for i in range(samples):
        y = y0 + (y1 - y0) * (i + 0.5) / samples
        a = g.h_runs(y)
        yb = (y0 + y1 - y) if mode == "point" else y
        b = [(x0 + x1 - r[1], x0 + x1 - r[0]) for r in reversed(g.h_runs(yb))]
        inter = _runs_len(_runs_intersect(a, b))
        inter_tot += inter
        union_tot += _runs_len(a) + _runs_len(b) - inter
    if union_tot <= 0:
        return None
    return 1.0 - inter_tot / union_tot


def median(vals: Sequence[Optional[float]]) -> Optional[float]:
    v = [x for x in vals if x is not None]
    return float(statistics.median(v)) if v else None


# ==========================================================================
# per-font profile
# ==========================================================================

class WideProfile:
    """One font: normalisers, cached geometry, and the structural probes."""

    def __init__(self, path: str, label: str, klass: str,
                 family: Optional[str] = None, subfamily: str = "Regular"):
        self.label = label
        self.klass = klass
        self.path = path
        self.fp = FontProfile(path, label, family, subfamily)
        self.upem = self.fp.upem
        self.failures: List[str] = []
        self.notes: List[str] = []

        mg = self.fp.measured_globals()
        self.xh = mg["x_height_x_glyph"]
        self.cap = mg["cap_height_H_glyph"]
        self.asc = mg["ascender_design_bdhkl"]
        self.desc = mg["descender_min_lowercase"]

        # The aperture search and the counter suite are the two expensive
        # measurements, and several probes want the same answers.  Redirect the
        # FontProfile's own entry points at memoised wrappers so that the
        # internal callers (``counters`` -> ``aperture``, ``junction_darkness``
        # -> ``counters``) share one result each instead of recomputing.
        self._raw_aperture = self.fp.aperture
        self._raw_counters = self.fp.counters
        self.fp.aperture = self.ap
        self.fp.counters = self.counters

        self.cleaned_glyphs: List[str] = []
        self._install_clean_geometry()

        # stems, measured mid-stroke away from serifs
        self.lc_stem = self._lowercase_stem()
        self.cap_stem = self._cap_stem()

    def _install_clean_geometry(self) -> None:
        """Pre-seed the FontProfile geometry cache with overlap-removed copies.

        Only glyphs whose contour count actually changes are replaced.  On a
        clean outline ``simplify`` is a no-op in shape but not in point
        positions, and leaving those glyphs alone is what lets this tool
        reproduce ``refdata/metrics/*.json`` to the last decimal on the three
        known faces.  Seeding ``FontProfile._geom`` (rather than only this
        class's own accessor) means the inherited probes — apertures, counters,
        round-stroke thickness, junction darkness — see the cleaned outline too.
        """
        if pathops is None:
            self.notes.append("skia-pathops unavailable: overlaps not removed")
            return
        for ch in ALL_CHARS:
            name = self.fp.gname(ch)
            if name is None:
                continue
            try:
                raw = self.fp.geom(ch)
                if raw is None:
                    continue
                clean = CleanGeometry(self.fp.glyph_set, name)
            except Exception as exc:
                self.failures.append(f"clean[{ch}]: {type(exc).__name__}: {exc}")
                continue
            # The guard is on TOPOLOGY, not on the contour count alone: a
            # glyph whose overlapping pieces `simplify` re-expresses as an
            # outline plus its counter keeps its count and changes its
            # holes, and a probe reading contours must see the holes the
            # rasteriser sees.  Glyphs that come back identical in both are
            # still left alone, which is what keeps the already-clean ones
            # reproducing to the last decimal.
            moved = (clean.n_contours != raw.n_contours
                     or _counter_count(clean) != _counter_count(raw))
            if moved and clean.n_contours > 0:
                self.fp._geom[ch] = clean
                self.cleaned_glyphs.append(ch)

    # -- glyph access ----------------------------------------------------
    def ap(self, ch: str) -> Dict:
        """Cached ``FontProfile.aperture``.

        The aperture search is O(n^2) over a 600-point resampling of the outer
        contour; three probes want the same glyph's throat, so it is computed
        once per glyph per font.
        """
        if not hasattr(self, "_ap_cache"):
            self._ap_cache: Dict[str, Dict] = {}
        if ch not in self._ap_cache:
            try:
                self._ap_cache[ch] = self._raw_aperture(ch) or {}
            except Exception as exc:
                self.failures.append(f"aperture[{ch}]: {type(exc).__name__}: {exc}")
                self._ap_cache[ch] = {}
        return self._ap_cache[ch]

    def counters(self) -> Dict:
        """Cached ``FontProfile.counters`` (it is itself four aperture runs)."""
        if getattr(self, "_counters_cache", None) is None:
            self._counters_cache = self._raw_counters()
        return self._counters_cache

    def g(self, ch: str) -> Optional[GlyphGeometry]:
        try:
            gg = self.fp.geom(ch)
        except Exception:
            return None
        if gg is None or gg.bounds is None or not gg.contours:
            return None
        return gg

    def box(self, ch: str):
        gg = self.g(ch)
        return gg.bounds if gg else None

    def pm(self, v: Optional[float]) -> Optional[float]:
        return None if v is None else round(v * 1000.0 / self.upem, 3)

    # -- normalising stems ------------------------------------------------
    def _lowercase_stem(self) -> Optional[float]:
        """Median leftmost-run width of n/l/i/h at 0.50 x-height.

        Mid x-height is clear of serif brackets (which live within ~12% of the
        baseline and of the x-line) in every serif face in the corpus.
        """
        widths = []
        for ch in "nhli":
            gg = self.g(ch)
            if gg is None:
                continue
            r = gg.h_runs(self.xh * 0.50)
            if r:
                widths.append(r[0][1] - r[0][0])
        return median(widths)

    def _cap_stem(self) -> Optional[float]:
        """Median leftmost-run width of H/I at 0.30 and 0.70 cap-height.

        Both heights are clear of the serifs *and* straddle H's crossbar, so
        the bar is never mistaken for the stem.
        """
        widths = []
        for ch in "HI":
            gg = self.g(ch)
            if gg is None:
                continue
            for f in (0.30, 0.70):
                r = gg.h_runs(self.cap * f)
                if r:
                    widths.append(r[0][1] - r[0][0])
        return median(widths)

    # ------------------------------------------------------------------
    # probes.  Each returns a dict of scalar measures (or {}).
    # ------------------------------------------------------------------

    # -- global proportions ---------------------------------------------
    def m_globals(self) -> Dict[str, float]:
        out = {
            "font_x_height_over_em": self.xh / self.upem,
            "font_cap_height_over_em": self.cap / self.upem,
            "font_x_height_over_cap_height": self.xh / self.cap,
            "font_ascender_over_em": self.asc / self.upem,
            "font_ascender_over_cap_height": self.asc / self.cap,
            "font_descender_over_em": abs(self.desc) / self.upem,
            "font_descender_over_x_height": abs(self.desc) / self.xh,
            "font_lc_stem_pm": self.pm(self.lc_stem),
            "font_cap_stem_pm": self.pm(self.cap_stem),
            "font_lc_stem_over_x_height": (self.lc_stem / self.xh
                                      if self.lc_stem else None),
            "font_cap_stem_over_lc_stem": (self.cap_stem / self.lc_stem
                                      if self.lc_stem and self.cap_stem
                                      else None),
        }
        return out

    def m_overshoot(self) -> Dict[str, float]:
        ov = self.fp.overshoot()
        out = {}
        tops = [d["overshoot"] for d in ov["round_tops_vs_x_height"].values()]
        bots = [d["overshoot"] for d in ov["round_bottoms_vs_baseline"].values()]
        caps = [d["overshoot"] for d in ov["cap_round_top_vs_cap_height"].values()]
        if tops:
            out["font_overshoot_lc_top_over_x_height"] = float(np.mean(tops)) / self.xh
        if bots:
            out["font_overshoot_lc_bottom_over_x_height"] = float(np.mean(bots)) / self.xh
        if caps:
            out["font_overshoot_cap_top_over_cap_height"] = float(np.mean(caps)) / self.cap
        # o alone, the cleanest single case
        o = ov["round_tops_vs_x_height"].get("o")
        if o:
            out["o_overshoot_top_over_x_height"] = o["overshoot"] / self.xh
        return out

    def m_contrast(self) -> Dict[str, float]:
        """Round-stroke contrast of o and O.

        ``horizontal_to_vertical_ratio`` from ``measure_refs`` is the vertical
        cut at the crown over the horizontal cut at the flank, i.e. the
        thin/thick ratio of a modulated round.  Serif faces read well below 1;
        grotesques sit just under 1.
        """
        out = {}
        for ch, key in (("o", "o"), ("O", "O")):
            r = self.fp.round_stroke_thickness(ch)
            if not r:
                continue
            if r.get("horizontal_to_vertical_ratio") is not None:
                out[f"{key}_contrast_h_over_v"] = r["horizontal_to_vertical_ratio"]
            if r.get("perpendicular_thin_over_thick") is not None:
                out[f"{key}_contrast_perp_thin_over_thick"] = \
                    r["perpendicular_thin_over_thick"]
            if r.get("perpendicular_thickness_max") and self.lc_stem:
                ref = self.lc_stem if ch == "o" else (self.cap_stem or self.lc_stem)
                out[f"{key}_thick_over_lc_stem"] = \
                    r["perpendicular_thickness_max"] / ref
        return out

    # -- bars ------------------------------------------------------------
    def _bar_at_centre(self, ch: str, ref: float, lo: float, hi: float,
                       x_frac: float = 0.50) -> Optional[Run]:
        """The horizontal bar of ``ch``, cut by a vertical line at ``x_frac``.

        Returns the ink run whose centre falls inside ``[lo, hi] * ref``.  The
        vertical cut is taken at a fraction of the *ink* box, and the accepted
        band is generous, so a serif bar (thicker, bracketed) is still found.
        """
        gg = self.g(ch)
        if gg is None:
            return None
        x0, _, x1, _ = gg.bounds
        x = x0 + (x1 - x0) * x_frac
        cands = [r for r in gg.v_runs(x)
                 if lo * ref <= (r[0] + r[1]) / 2 <= hi * ref]
        if not cands:
            return None
        # the bar is the *thinnest* qualifying run: at the centre of H/A/E the
        # only other thing a vertical cut can hit is a stem or an apex, both
        # much longer in y.
        return min(cands, key=lambda r: r[1] - r[0])

    def m_bars(self) -> Dict[str, float]:
        out: Dict[str, float] = {}

        # H crossbar: cut at the middle of the ink box, which lies between the
        # two stems for every H.
        bar = self._bar_at_centre("H", self.cap, 0.20, 0.85)
        if bar:
            out["H_bar_centre_over_cap_height"] = ((bar[0] + bar[1]) / 2) / self.cap
            if self.cap_stem:
                out["H_bar_weight_over_cap_stem"] = (bar[1] - bar[0]) / self.cap_stem

        # E middle arm.  Cut right of the stem but left of the arm ends, at
        # 55% of the ink width, so a serif arm terminal is not sampled.
        bar = self._bar_at_centre("E", self.cap, 0.25, 0.75, x_frac=0.55)
        if bar:
            out["E_midarm_centre_over_cap_height"] = ((bar[0] + bar[1]) / 2) / self.cap
            if self.cap_stem:
                out["E_midarm_weight_over_cap_stem"] = (bar[1] - bar[0]) / self.cap_stem
        gg = self.g("E")
        if gg is not None:
            x0, _, x1, _ = gg.bounds
            w = x1 - x0
            # arm reach: rightmost ink of the top / middle / bottom arm
            for name, yf in (("top", 0.94), ("mid", None), ("bot", 0.06)):
                if name == "mid":
                    if bar is None:
                        continue
                    y = (bar[0] + bar[1]) / 2
                else:
                    y = self.cap * yf
                r = gg.h_runs(y)
                if r:
                    out[f"E_{name}_arm_reach_over_ink_width"] = (r[-1][1] - x0) / w

        # A crossbar
        bar = self._bar_at_centre("A", self.cap, 0.10, 0.70)
        if bar:
            out["A_bar_centre_over_cap_height"] = ((bar[0] + bar[1]) / 2) / self.cap
            if self.cap_stem:
                out["A_bar_weight_over_cap_stem"] = (bar[1] - bar[0]) / self.cap_stem

        # e crossbar height and weight
        gg = self.g("e")
        if gg is not None:
            x0, y0, x1, y1 = gg.bounds
            cx = (x0 + x1) / 2
            runs = gg.v_runs(cx)
            if len(runs) >= 3:
                interior = runs[1:-1]
                b = min(interior, key=lambda r: abs((r[0] + r[1]) / 2 - self.xh * 0.52))
                out["e_bar_centre_over_x_height"] = ((b[0] + b[1]) / 2) / self.xh
                if self.lc_stem:
                    out["e_bar_weight_over_lc_stem"] = (b[1] - b[0]) / self.lc_stem
            else:
                self.failures.append("e_bar: fewer than 3 runs at the ink centre")

        # t and f crossbars: height from the bar found left of the stem
        for ch, ref, refname in (("t", self.xh, "x_height"), ("f", self.xh, "x_height")):
            gg = self.g(ch)
            if gg is None:
                continue
            x0, _, x1, _ = gg.bounds
            probe = x0 + (x1 - x0) * 0.10
            runs = gg.v_runs(probe)
            band = [r for r in runs if 0.2 * self.xh < (r[0] + r[1]) / 2 < 1.15 * self.xh]
            if not band:
                self.failures.append(f"{ch}_bar: no run in the x-height band")
                continue
            b = min(band, key=lambda r: r[1] - r[0])
            out[f"{ch}_bar_centre_over_{refname}"] = ((b[0] + b[1]) / 2) / ref
            if self.lc_stem:
                out[f"{ch}_bar_weight_over_lc_stem"] = (b[1] - b[0]) / self.lc_stem
        return out

    # -- apertures -------------------------------------------------------
    def m_apertures(self) -> Dict[str, float]:
        out = {}
        for ch in "cesa":
            a = self.ap(ch)
            if a.get("aperture"):
                out[f"{ch}_aperture_over_x_height"] = a["aperture"] / self.xh
        for ch in "CGS":
            a = self.ap(ch)
            if a.get("aperture"):
                out[f"{ch}_aperture_over_cap_height"] = a["aperture"] / self.cap
        return out

    # -- STRUCTURAL CANDIDATES -------------------------------------------

    def m_S_symmetry(self) -> Dict[str, float]:
        """Point (180-degree rotational) symmetry of S and s.

        The headline number is ``1 - IoU`` between the glyph and its own
        180-degree rotation about the ink-box centre (:func:`symmetry_defect`):
        an area comparison, bounded in [0, 1], with 0 meaning exact point
        symmetry.  ``*_edge_rms`` is the older edge-pairing residual — the RMS
        of ``(L(y) + R(H-y) - (x0+x1)) / width`` over the middle 80% of the ink
        box — kept because it is directional (it says *where* the asymmetry is),
        but it is not the verdict statistic: an edge function jumps wherever a
        terminal begins or ends, and a pair straddling such a jump produces a
        residual near 1 on a shape that is visibly almost symmetric.
        """
        out = {}
        for ch, key in (("S", "S"), ("s", "s")):
            gg = self.g(ch)
            if gg is None:
                continue
            d = symmetry_defect(gg, "point")
            if d is not None:
                out[f"{key}_point_symmetry_defect"] = d
            m = symmetry_defect(gg, "mirror")
            if m is not None:
                out[f"{key}_mirror_symmetry_defect"] = m
            if d is not None and m is not None and m > 1e-9:
                # A thin stroke makes ANY small displacement cost a lot of IoU,
                # so the absolute defect is not comparable between a light and a
                # heavy face.  The ratio of the two defects is: it asks which of
                # the two symmetries the letter actually has, and the stroke
                # weight cancels.  Well under 1 = point-symmetric.
                out[f"{key}_point_over_mirror_defect"] = d / m
            x0, y0, x1, y1 = gg.bounds
            w, h = x1 - x0, y1 - y0
            res = []
            for i in range(41):
                fr = 0.10 + 0.80 * i / 40
                y = y0 + h * fr
                yy = y0 + h * (1.0 - fr)
                L = ink_left(gg, y)
                R = ink_right(gg, yy)
                if L is None or R is None:
                    continue
                res.append((L + R - (x0 + x1)) / w)
            if len(res) >= 20:
                out[f"{key}_point_symmetry_edge_rms_over_ink_width"] = float(
                    np.sqrt(np.mean(np.square(res))))
        return out

    def _upper_lower_widest(self, ch: str, ref: float) -> Dict[str, float]:
        """Widest right-reach of the upper vs the lower bowl of B / 3 / 8.

        The waist is located as the height in the middle 30% of the ink box at
        which the right edge comes furthest in; the two bowls are then the
        bands above and below it.  Locating the waist by measurement (rather
        than assuming 0.5) is what makes this work on a serif B, whose junction
        sits materially above centre.
        """
        gg = self.g(ch)
        if gg is None:
            return {}
        x0, y0, x1, y1 = gg.bounds
        w, h = x1 - x0, y1 - y0
        # waist
        best_y, best_r = None, None
        for i in range(61):
            y = y0 + h * (0.35 + 0.30 * i / 60)
            R = ink_right(gg, y)
            if R is None:
                continue
            if best_r is None or R < best_r:
                best_r, best_y = R, y
        if best_y is None:
            return {}

        def band_max(lo, hi):
            m = None
            at = None
            for i in range(81):
                y = lo + (hi - lo) * i / 80
                R = ink_right(gg, y)
                if R is None:
                    continue
                if m is None or R > m:
                    m, at = R, y
            return m, at

        up, up_y = band_max(best_y + 0.04 * h, y1 - 0.06 * h)
        lo, lo_y = band_max(y0 + 0.06 * h, best_y - 0.04 * h)
        if up is None or lo is None:
            return {}
        return {
            "upper_over_lower": (up - x0) / (lo - x0) if (lo - x0) > 0 else None,
            "waist_over_ink_height": (best_y - y0) / h,
            "waist_pinch_over_ink_width": (min(up, lo) - best_r) / w,
            "upper_widest_v_over_ink_height": (up_y - y0) / h,
            "lower_widest_v_over_ink_height": (lo_y - y0) / h,
        }

    def m_bowls(self) -> Dict[str, float]:
        out = {}
        for ch, key, ref in (("B", "B", self.cap), ("3", "three", self.cap),
                             ("8", "eight", self.cap)):
            d = self._upper_lower_widest(ch, ref)
            for k, v in d.items():
                if v is not None:
                    out[f"{key}_{k}"] = v
        return out

    def m_A(self) -> Dict[str, float]:
        """A apex: is it a point or a flat?

        Flat width is the ink run 2% of cap-height below the apex, over the
        glyph's ink width and over the cap stem.  Sampling *below* the very top
        makes the number insensitive to the 1-2 unit rounding of a joined
        miter, and the stem-relative figure separates "a flat as wide as the
        stroke" (a genuine flat top) from "a blunted point".
        """
        gg = self.g("A")
        if gg is None:
            return {}
        x0, y0, x1, y1 = gg.bounds
        w = x1 - x0
        out = {}
        y = y1 - 0.02 * self.cap
        r = gg.h_runs(y)
        if r:
            flat = sum(b - a for a, b in r)
            out["A_apex_flat_over_ink_width"] = flat / w
            if self.cap_stem:
                out["A_apex_flat_over_cap_stem"] = flat / self.cap_stem
            out["A_apex_centre_over_ink_width"] = \
                ((r[0][0] + r[-1][1]) / 2 - x0) / w
        # foot spread: how far apart the two feet are, over the ink width
        r = gg.h_runs(self.cap * 0.03)
        if len(r) >= 2:
            out["A_foot_gap_over_ink_width"] = (r[-1][0] - r[0][1]) / w
        return out

    def m_M(self) -> Dict[str, float]:
        """Does the middle vertex of M reach the baseline?

        Measured on the *white* between the two inner diagonals rather than on
        the ink.  Starting from a scanline at 0.62 cap — where M always shows
        the V-shaped counter as a distinct white gap — the gap is tracked
        downwards by interval overlap and its width recorded.  The vertex is at
        the height where that width is smallest: the two diagonals meet there.

        Doing it this way is what makes the answer right on a serif M.  An
        ink-side probe has to tell the vertex wedge apart from an inward foot
        serif, and every rule for doing so (take the deepest run, take the
        tallest run) is biased: near the tip the vertex run is *short*, so a
        "must reach half cap-height" guard throws away exactly the cuts that
        contain the answer and reports the vertex several per-cent too high.
        The white gap has no such ambiguity — below the tip it re-opens as the
        gap between the two feet, and the minimum in between is the vertex.

        0.0 means the vertex reaches the baseline.
        """
        gg = self.g("M")
        if gg is None:
            return {}
        x0, y0, x1, y1 = gg.bounds
        w = x1 - x0
        cxg = (x0 + x1) / 2.0
        out = {}
        y_start = 0.62 * self.cap
        gaps = gg.gaps_at(y_start)
        if gaps:
            cur = min(gaps, key=lambda r: abs((r[0] + r[1]) / 2 - cxg))
            best_y, best_wd, best_gap = y_start, cur[1] - cur[0], cur
            x_c = (cur[0] + cur[1]) / 2.0
            steps = 400
            for i in range(1, steps + 1):
                y = y_start * (1.0 - i / steps)
                cands = gg.gaps_at(y)
                nxt, ov_best = None, 0.0
                for cand in cands:
                    ov = min(cand[1], cur[1]) - max(cand[0], cur[0])
                    if ov > ov_best:
                        ov_best, nxt = ov, cand
                if nxt is None:
                    # the gap closed outright: the diagonals meet here
                    best_y, best_wd, best_gap = y, 0.0, (x_c, x_c)
                    break
                cur = nxt
                wd = cur[1] - cur[0]
                if wd < best_wd:
                    best_y, best_wd, best_gap = y, wd, cur
            # Stage 2.  The counter closing is where the two diagonals *meet*,
            # not where the letter ends: below that point they continue as one
            # merged wedge, and it is the bottom of that wedge that either
            # reaches the baseline or does not.  Track the merged ink run down
            # from just under the meeting point; its lowest surviving height is
            # the vertex.
            x_mid = (best_gap[0] + best_gap[1]) / 2.0 if best_gap else cxg
            y_probe = best_y - 0.005 * self.cap
            seed = None
            for r in gg.h_runs(y_probe):
                if r[0] - 1e-6 <= x_mid <= r[1] + 1e-6:
                    seed = r
                    break
            if seed is None:
                cands = gg.h_runs(y_probe)
                seed = (min(cands, key=lambda r: abs((r[0] + r[1]) / 2 - x_mid))
                        if cands else None)
            if seed is not None:
                trace = track_run(gg, "h", y_probe, -0.03 * self.cap, seed,
                                  steps=300, merge_guard=2.5)
                out["M_vertex_over_cap_height"] = trace[-1][0] / self.cap
            else:
                out["M_vertex_over_cap_height"] = best_y / self.cap
                self.failures.append("M: no merged wedge below the counter")
            out["M_diagonals_meet_over_cap_height"] = best_y / self.cap
            out["M_vertex_gap_over_cap_stem"] = (
                best_wd / self.cap_stem if self.cap_stem else None)
        else:
            self.failures.append("M: no counter gap at 0.62 cap")
        # splay: left outer edge at 10% vs 90% of cap
        lo = ink_left(gg, self.cap * 0.15)
        hi = ink_left(gg, self.cap * 0.85)
        if lo is not None and hi is not None:
            out["M_left_splay_over_ink_width"] = (lo - hi) / w
        out["M_width_over_cap_height"] = w / self.cap
        return {k: v for k, v in out.items() if v is not None}

    def _free_terminal(self, ch: str, upper: bool) -> Dict[str, float]:
        """Tip of the free stroke end of 6 (upper right) or 9 (lower left).

        The tip is the extremum of the outer edge inside a band that contains
        only the free stroke: the top 28% of the ink box for 6 (arc only, the
        bowl stops below it) and the bottom 28% for 9.  Reporting both the tip
        height and its horizontal reach separates "the terminal ends high and
        far out" from "the arc simply peaks".
        """
        gg = self.g(ch)
        if gg is None:
            return {}
        x0, y0, x1, y1 = gg.bounds
        w, h = x1 - x0, y1 - y0
        best_v, best_y = None, None
        for i in range(81):
            f = (0.72 + 0.28 * i / 80) if upper else (0.28 * i / 80)
            y = y0 + h * f
            v = ink_right(gg, y) if upper else ink_left(gg, y)
            if v is None:
                continue
            better = (best_v is None or (v > best_v if upper else v < best_v))
            if better:
                best_v, best_y = v, y
        if best_y is None:
            return {}
        return {
            "terminal_height_over_ink_height": (best_y - y0) / h,
            "terminal_reach_over_ink_width": ((best_v - x0) / w if upper
                                              else (x1 - best_v) / w),
            "ink_height_over_cap_height": h / self.cap,
        }

    def m_six_nine(self) -> Dict[str, float]:
        out = {}
        for ch, key, up in (("6", "six", True), ("9", "nine", False)):
            for k, v in self._free_terminal(ch, up).items():
                out[f"{key}_{k}"] = v
        return out

    def m_J(self) -> Dict[str, float]:
        """J's tail: how far left it reaches and how high it hooks back up.

        The hook's return height is the top of the vertical ink run taken 8% of
        the ink width right of the leftmost ink — inside the hook, clear of its
        rounded end.  A J with no tail (a plain descending stem, or one that
        stops at the baseline) shows a near-zero left reach, which is the
        number that distinguishes the two designs.
        """
        gg = self.g("J")
        if gg is None:
            return {}
        x0, y0, x1, y1 = gg.bounds
        w = x1 - x0
        out = {"J_width_over_cap_height": w / self.cap,
               "J_depth_over_cap_height": y0 / self.cap}
        # the stem is the rightmost run high up
        r = gg.h_runs(self.cap * 0.80)
        if not r:
            return out
        stem_left = r[-1][0]
        out["J_tail_left_reach_over_cap_stem"] = (
            (stem_left - x0) / self.cap_stem if self.cap_stem else None)
        out["J_tail_left_reach_over_ink_width"] = (stem_left - x0) / w
        x = x0 + 0.08 * w
        run = tallest_v_run(gg, x)
        if run is not None:
            out["J_tail_return_over_cap_height"] = run[1] / self.cap
        return {k: v for k, v in out.items() if v is not None}

    def m_e(self) -> Dict[str, float]:
        """e's aperture terminal reach.

        The aperture probe returns the two facing points across the throat; the
        one further right is the tip of the lower terminal.  Its x over the
        glyph's ink width says how far the terminal is carried round — the
        single number that separates a closed humanist e from an open
        grotesque one.
        """
        gg = self.g("e")
        if gg is None:
            return {}
        x0, y0, x1, y1 = gg.bounds
        w = x1 - x0
        a = self.ap("e")
        out = {}
        if a.get("p1") and a.get("p2"):
            p = max([a["p1"], a["p2"]], key=lambda p: p[0])
            q = min([a["p1"], a["p2"]], key=lambda p: p[0])
            out["e_terminal_reach_over_ink_width"] = (p[0] - x0) / w
            out["e_terminal_height_over_x_height"] = p[1] / self.xh
            out["e_aperture_upper_height_over_x_height"] = q[1] / self.xh
        out["e_width_over_x_height"] = w / self.xh
        return out

    def m_U(self) -> Dict[str, float]:
        """U: mirror symmetry, and the height at which the bowl springs.

        Mirror symmetry is ``1 - IoU`` against the glyph's own reflection in
        the ink box's vertical centreline.  In a serif U with one straight and
        one bracketed stem the defect is large *by design*, which is exactly
        the class difference this measure is looking for.

        Springing height is where the counter, walking **down from its widest
        point**, has narrowed by 2%.  Starting from the widest point rather
        than from the top of the ink box is what makes this right on a serif U:
        its top serifs pinch the counter, so the widest counter is a little way
        below the ink top, and a naive downward walk from the top reports the
        underside of the serif bracket instead of the springing — off by more
        than half the glyph.
        """
        out = {}
        for ch, ref, key in (("U", self.cap, "U"), ("u", self.xh, "u")):
            gg = self.g(ch)
            if gg is None:
                continue
            x0, y0, x1, y1 = gg.bounds
            w, h = x1 - x0, y1 - y0
            d = symmetry_defect(gg, "mirror")
            if d is not None:
                out[f"{key}_mirror_symmetry_defect"] = d
            pt = symmetry_defect(gg, "point")
            if pt is not None:
                out[f"{key}_point_symmetry_defect"] = pt
                if d is not None and pt > 1e-9:
                    out[f"{key}_mirror_over_point_defect"] = d / pt
            res = []
            for i in range(41):
                y = y0 + h * (0.08 + 0.84 * i / 40)
                L, R = ink_left(gg, y), ink_right(gg, y)
                if L is None or R is None:
                    continue
                res.append(((L - x0) - (x1 - R)) / w)
            if len(res) >= 20:
                out[f"{key}_mirror_edge_residual_max_over_ink_width"] = float(np.max(np.abs(res)))
            widths = []
            for i in range(161):
                y = y0 + h * (0.02 + 0.94 * i / 160)
                r = gg.h_runs(y)
                if len(r) >= 2:
                    widths.append((y, r[-1][0] - r[0][1]))
            if widths:
                i_max = max(range(len(widths)), key=lambda j: widths[j][1])
                wmax = widths[i_max][1]
                spring = None
                for j in range(i_max, -1, -1):        # walk down from the widest
                    if widths[j][1] < 0.98 * wmax:
                        spring = widths[j][0]
                        break
                if spring is not None:
                    out[f"{key}_springing_over_ink_height"] = (spring - y0) / h
                out[f"{key}_counter_widest_over_ink_height"] = (
                    widths[i_max][0] - y0) / h
                out[f"{key}_counter_width_over_ink_width"] = wmax / w
        return out

    def m_t(self) -> Dict[str, float]:
        """t: stem placement inside the ink box and the reach of the bar.

        ``t`` is the one lowercase whose stem is *not* at the left ink edge:
        the crossbar overhangs it on both sides and the foot curves right.  The
        stem centre is taken at 0.55 x-height, above the foot curve and below
        the bar's bracket.
        """
        gg = self.g("t")
        if gg is None:
            return {}
        x0, y0, x1, y1 = gg.bounds
        w = x1 - x0
        out = {"t_width_over_x_height": w / self.xh,
               "t_ascender_over_x_height": y1 / self.xh}
        r = gg.h_runs(self.xh * 0.55)
        if r:
            stem = max(r, key=lambda t: t[1] - t[0])
            out["t_stem_centre_over_ink_width"] = ((stem[0] + stem[1]) / 2 - x0) / w
        # bar: the widest run in the crossbar band
        bar_y = None
        best = None
        for i in range(61):
            y = self.xh * (0.55 + 0.35 * i / 60)
            rr = gg.h_runs(y)
            if not rr:
                continue
            span = rr[-1][1] - rr[0][0]
            if best is None or span > best:
                best, bar_y = span, y
        if bar_y is not None:
            rr = gg.h_runs(bar_y)
            out["t_bar_right_over_ink_width"] = (rr[-1][1] - x0) / w
            out["t_bar_left_over_ink_width"] = (rr[0][0] - x0) / w
            out["t_bar_height_over_x_height"] = bar_y / self.xh
        # foot: does the tail reach the right ink edge?
        rr = gg.h_runs(self.xh * 0.05)
        if rr:
            out["t_foot_right_over_ink_width"] = (rr[-1][1] - x0) / w
        return out

    def _knee(self, ch: str, ref: float) -> Dict[str, float]:
        """K/k: the knee, i.e. where the arm and the leg part company.

        Only *interior* vertical ink runs are considered — runs that touch
        neither the baseline nor the reference line (0.06 to 0.94 of ``ref``).
        That single filter removes everything a serif K throws at this probe in
        one go: the stem (which spans the full height), the stem's top and
        bottom serif slabs (which reach out to the right of the stem and would
        otherwise be counted as extra runs), and, on ``k``, the ascender.  What
        is left in the band right of the stem is the arm-and-leg wedge, and
        nothing else.

        Scanning rightwards, the knee is the **first** cut on which that wedge
        appears as two separate interior runs; the knee height is the centre of
        the white notch between them.  ``knee_notch_over_width`` is how far
        right of the stem that happens: near zero when the arm and leg meet the
        stem separately with the notch cut back to it (the usual serif
        construction) and clearly positive when they merge into one wedge
        first (the usual grotesque construction).  That number *is* the
        distinction between the two designs.
        """
        gg = self.g(ch)
        if gg is None:
            return {}
        x0, y0, x1, y1 = gg.bounds
        w = x1 - x0
        r = gg.h_runs(ref * 0.78)          # above the arm junction, below the
        if not r:                          # top serif: the stem and nothing else
            self.failures.append(f"{ch}: no stem run at 0.78 of the reference")
            return {}
        stem_r = r[0][1]

        def interior(x):
            return [t for t in gg.v_runs(x)
                    if t[0] > 0.06 * ref and t[1] < 0.94 * ref
                    and t[1] - t[0] > 0.02 * ref]

        out = {}
        steps = 300
        for i in range(steps + 1):
            x = x0 + 0.02 * w + (x1 - x0 - 0.02 * w) * i / steps
            runs = interior(x)
            if len(runs) >= 2:
                gaps = [(runs[j][1], runs[j + 1][0]) for j in range(len(runs) - 1)]
                gap = min(gaps, key=lambda t: abs((t[0] + t[1]) / 2 - 0.45 * ref))
                out["joint_height_over_body_height"] = ((gap[0] + gap[1]) / 2) / ref
                out["joint_x_over_ink_width"] = (x - x0) / w
                out["joint_ink_trap_over_ink_width"] = max(0.0, (x - stem_r) / w)
                break
        if "joint_height_over_body_height" not in out:
            self.failures.append(f"{ch}: arm and leg never separate")
        for name, lo, hi in (("arm", 0.62, 0.92), ("leg", 0.10, 0.40)):
            ys, xs = [], []
            for i in range(31):
                y = ref * (lo + (hi - lo) * i / 30)
                rr = gg.h_runs(y)
                if len(rr) < 2:
                    continue
                seg = rr[-1]
                ys.append(y)
                xs.append((seg[0] + seg[1]) / 2)
            if len(ys) >= 8:
                m = fit_slope(ys, xs)
                if m is not None and abs(m) > 1e-6:
                    out[f"{name}_angle_deg"] = abs(math.degrees(math.atan(1.0 / m)))
        return out

    def m_K(self) -> Dict[str, float]:
        out = {}
        for ch, key, ref in (("K", "K", self.cap), ("k", "k", self.xh)):
            for k, v in self._knee(ch, ref).items():
                out[f"{key}_{k}"] = v
        return out

    def m_seven(self) -> Dict[str, float]:
        """7's diagonal: chord deviation, positive when bowed to the left.

        The diagonal's centreline is tracked from just under the top bar down
        to just above the baseline; the deviation reported is the largest
        signed distance from the straight chord joining the tracked endpoints,
        over the chord length.  A ruler-straight 7 reads ~0.
        """
        gg = self.g("7")
        if gg is None:
            return {}
        x0, y0, x1, y1 = gg.bounds
        h = y1 - y0
        pts = []
        for i in range(61):
            y = y0 + h * (0.06 + 0.72 * i / 60)
            r = gg.h_runs(y)
            if len(r) != 1:
                continue
            pts.append(((r[0][0] + r[0][1]) / 2, y))
        if len(pts) < 20:
            self.failures.append("seven: could not track a single-run diagonal")
            return {}
        (ax, ay), (bx, by) = pts[0], pts[-1]
        L = math.hypot(bx - ax, by - ay)
        if L < 1e-6:
            return {}
        dev = []
        for px, py in pts:
            # signed perpendicular distance; positive = left of the chord
            dev.append(((bx - ax) * (py - ay) - (by - ay) * (px - ax)) / L)
        i = int(np.argmax(np.abs(dev)))
        return {
            "seven_bow_over_chord": dev[i] / L,
            "seven_diagonal_angle_deg": abs(math.degrees(
                math.atan2(by - ay, bx - ax))),
        }

    def m_four(self) -> Dict[str, float]:
        """4's diagonal weight against its own vertical stem.

        Both are measured in the band between the crossbar and the apex, where
        a horizontal cut crosses exactly the diagonal then the stem.  The
        diagonal's horizontal run is converted to a perpendicular thickness
        with ``sin(theta)`` from its own tracked slope, so the ratio is a true
        stroke-weight ratio rather than a scanline artefact.
        """
        gg = self.g("4")
        if gg is None:
            return {}
        x0, y0, x1, y1 = gg.bounds
        h = y1 - y0
        ys, cx, wd, stem = [], [], [], []
        for i in range(41):
            y = y0 + h * (0.55 + 0.30 * i / 40)
            r = gg.h_runs(y)
            if len(r) < 2:
                continue
            ys.append(y)
            cx.append((r[0][0] + r[0][1]) / 2)
            wd.append(r[0][1] - r[0][0])
            stem.append(r[-1][1] - r[-1][0])
        if len(ys) < 10:
            self.failures.append("four: could not separate diagonal from stem")
            return {}
        m = fit_slope(ys, cx)
        if m is None:
            return {}
        theta = math.atan2(1.0, m)           # from horizontal
        perp = float(np.median(wd)) * abs(math.sin(theta))
        st = float(np.median(stem))
        out = {"four_diagonal_angle_deg": abs(math.degrees(theta))}
        if st > 0:
            out["four_diagonal_over_lc_stem"] = perp / st
        if self.lc_stem:
            out["four_stem_over_lc_stem"] = st / self.lc_stem
        return out

    def m_G(self) -> Dict[str, float]:
        """G's bar and chin.

        The bar is the horizontal stroke reaching in from the right; it is
        found as the ink run on a vertical cut at 88% of the ink width whose
        centre lies in the lower-middle of the cap band.  ``chin_depth`` is how
        far the ink at that cut descends below the bar's underside, over
        cap-height: a G with a chin (a vertical spur below the bar) reads well
        above zero, a barless G reads ``null``.
        """
        gg = self.g("G")
        if gg is None:
            return {}
        x0, y0, x1, y1 = gg.bounds
        w = x1 - x0
        out = {"G_width_over_cap_height": w / self.cap}
        x = x0 + 0.88 * w
        runs = [r for r in gg.v_runs(x) if 0.15 * self.cap < (r[0] + r[1]) / 2 < 0.72 * self.cap]
        if not runs:
            self.failures.append("G: no bar/chin ink on the right-hand cut")
            return out
        seg = max(runs, key=lambda r: r[1] - r[0])
        out["G_bar_top_over_cap_height"] = seg[1] / self.cap
        out["G_bar_bottom_over_cap_height"] = seg[0] / self.cap
        out["G_spur_depth_over_cap_height"] = (seg[1] - seg[0]) / self.cap
        if self.cap_stem:
            out["G_spur_depth_over_cap_stem"] = (seg[1] - seg[0]) / self.cap_stem
        # how far left the bar reaches
        y = (seg[0] + seg[1]) / 2
        r = gg.h_runs(y)
        if r:
            out["G_bar_left_over_ink_width"] = (r[-1][0] - x0) / w
        return out

    def m_spurs(self) -> Dict[str, float]:
        """Spur detection on a, b, q and G.

        A spur is ink at the foot of a stem that reaches further out than the
        stem does at mid-height.  Measured as
        ``(extreme x in the baseline band) - (stem edge at mid-height)`` over
        the *stem width*, so the threshold means the same thing in a light and
        a heavy face.  The baseline band is 0-8% of x-height, which is where a
        spur lives and also, unavoidably, where a serif lives — so on serif
        faces this number reports the serif, and is reported as such.
        """
        out = {}
        # a: spur at the bottom right of the stem
        gg = self.g("a")
        if gg is not None and self.lc_stem:
            r_mid = gg.h_runs(self.xh * 0.50)
            if r_mid:
                stem_right = r_mid[-1][1]
                base = None
                for i in range(17):
                    y = self.xh * (0.005 + 0.08 * i / 16)
                    v = ink_right(gg, y)
                    if v is not None and (base is None or v > base):
                        base = v
                if base is not None:
                    out["a_spur_over_lc_stem"] = (base - stem_right) / self.lc_stem
                    x0, _, x1, _ = gg.bounds
                    out["a_spur_over_ink_width"] = (base - stem_right) / (x1 - x0)
        # b: foot at the bottom left of the stem; q: bottom right
        for ch, side in (("b", "left"), ("q", "right")):
            gg = self.g(ch)
            if gg is None or not self.lc_stem:
                continue
            r_mid = gg.h_runs(self.xh * 0.50)
            if not r_mid:
                continue
            edge = r_mid[0][0] if side == "left" else r_mid[-1][1]
            base = None
            for i in range(17):
                y = self.xh * (0.005 + 0.08 * i / 16)
                v = ink_left(gg, y) if side == "left" else ink_right(gg, y)
                if v is None:
                    continue
                if base is None or (v < base if side == "left" else v > base):
                    base = v
            if base is not None:
                d = (edge - base) if side == "left" else (base - edge)
                out[f"{ch}_foot_spur_over_lc_stem"] = d / self.lc_stem
        return out

    def m_tails(self) -> Dict[str, float]:
        """l and y tails.

        ``l`` : ink width over the lowercase stem.  A plain stem reads ~1.0
        (plus any serif); a tailed l reads well above.  Because a serif l reads
        2-3 by virtue of its serifs alone, the companion measure
        ``l_foot_asymmetry_over_lc_stem`` reports how much of that extra width is on the
        right only — which is what a *tail* is, as opposed to a serif.

        ``y`` : depth of the descender over x-height, and how far left the tail
        travels from the junction, over x-height.  A straight-diagonal y reads
        a small leftward travel; a hooked y reads a large one.
        """
        out = {}
        gg = self.g("l")
        if gg is not None and self.lc_stem:
            x0, y0, x1, y1 = gg.bounds
            out["l_width_over_lc_stem"] = (x1 - x0) / self.lc_stem
            r_mid = gg.h_runs(self.xh * 0.50)
            if r_mid:
                sl, sr = r_mid[0][0], r_mid[0][1]
                base = gg.h_runs(self.xh * 0.03)
                if base:
                    left_ext = (sl - base[0][0]) / self.lc_stem
                    right_ext = (base[-1][1] - sr) / self.lc_stem
                    out["l_foot_left_over_lc_stem"] = left_ext
                    out["l_foot_right_over_lc_stem"] = right_ext
                    out["l_foot_asymmetry_over_lc_stem"] = right_ext - left_ext
        gg = self.g("y")
        if gg is not None:
            x0, y0, x1, y1 = gg.bounds
            out["y_depth_over_x_height"] = -y0 / self.xh
            # junction: where the two diagonals meet, near the baseline
            r0 = gg.h_runs(self.xh * 0.06)
            bot = None
            for i in range(21):
                yy = y0 + (0.0 - y0) * 0.25 * i / 20
                v = ink_left(gg, yy)
                if v is not None and (bot is None or v < bot):
                    bot = v
            if r0 and bot is not None:
                jx = (r0[0][0] + r0[-1][1]) / 2
                out["y_tail_left_travel_over_x_height"] = (jx - bot) / self.xh
            out["y_width_over_x_height"] = (x1 - x0) / self.xh
        return out

    def m_junction(self) -> Dict[str, float]:
        j = self.fp.junction_darkness()
        out = {}
        if j.get("mean_ratio"):
            out["font_junction_mean_ratio"] = j["mean_ratio"]
        if j.get("mean_over_naive"):
            out["font_junction_over_naive_ratio"] = j["mean_over_naive"]
        n = j.get("per_glyph", {}).get("n")
        if n and n.get("ratio"):
            out["n_junction_ratio"] = n["ratio"]
        c = self.counters()
        if c.get("n_counter_over_lc_stem"):
            out["n_counter_over_lc_stem"] = c["n_counter_over_lc_stem"]
        if c.get("n_counter_top_over_x_height"):
            out["n_counter_top_over_x_height"] = c["n_counter_top_over_x_height"]
        if c.get("o_counter_aspect_w_over_h"):
            out["o_counter_aspect_ratio"] = c["o_counter_aspect_w_over_h"]
        return out

    def m_spine(self) -> Dict[str, float]:
        """Spine weight distribution of s and S.

        A vertical cut at the ink centre of an S crosses, bottom to top, the
        base arc, the spine, and the crown arc.  The two arcs' run lengths are
        their vertical thickness; the spine's perpendicular thickness comes
        from a horizontal cut at mid-height times ``sin(theta)`` of its own
        tracked slope.  The ratios crown/spine and base/crown are the shape
        facts: a modulated serif S has thin arcs and a thick spine, a
        monolinear grotesque has them equal.
        """
        out = {}
        for ch, key, ref in (("S", "S", self.cap), ("s", "s", self.xh)):
            gg = self.g(ch)
            if gg is None:
                continue
            x0, y0, x1, y1 = gg.bounds
            w, h = x1 - x0, y1 - y0
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            vr = [r for r in gg.v_runs(cx) if r[1] - r[0] > 0.01 * h]
            if len(vr) >= 3:
                base, crown = vr[0], vr[-1]
                out[f"{key}_base_thickness_over_body_height"] = (base[1] - base[0]) / ref
                out[f"{key}_crown_thickness_over_body_height"] = (crown[1] - crown[0]) / ref
                out[f"{key}_base_over_crown"] = ((base[1] - base[0]) /
                                                 (crown[1] - crown[0]))
            # spine
            ys, cxs, wds = [], [], []
            for i in range(21):
                y = y0 + h * (0.42 + 0.16 * i / 20)
                r = gg.h_runs(y)
                if len(r) != 1:
                    continue
                ys.append(y)
                cxs.append((r[0][0] + r[0][1]) / 2)
                wds.append(r[0][1] - r[0][0])
            if len(ys) >= 8:
                m = fit_slope(ys, cxs)
                if m is not None:
                    theta = math.atan2(1.0, m)
                    perp = float(np.median(wds)) * abs(math.sin(theta))
                    out[f"{key}_spine_angle_deg"] = abs(math.degrees(theta))
                    stem = self.lc_stem if ch == "s" else (self.cap_stem or self.lc_stem)
                    if stem:
                        out[f"{key}_spine_over_lc_stem"] = perp / stem
                    if len(vr) >= 3 and perp > 0:
                        out[f"{key}_crown_over_spine"] = (vr[-1][1] - vr[-1][0]) / perp
            # terminal thickness, in a band near the right/top end
            r = gg.v_runs(x0 + 0.90 * w)
            top = [t for t in r if (t[0] + t[1]) / 2 > 0.55 * (y0 + y1)]
            if top:
                out[f"{key}_upper_terminal_over_body_height"] = \
                    (top[-1][1] - top[-1][0]) / ref
        return out

    def m_digits(self) -> Dict[str, float]:
        """Figure style: lining, hybrid, or oldstyle.

        Reported as continuous quantities rather than a threshold count.  A
        thresholded "how many digits descend" is unusable, because the round
        digits of a *lining* face already dip below the baseline: on one of
        the population's own neo-grotesques 0/3/5/6/8/9 all sit 2.5-2.8% of
        cap-height under it, which is overshoot, not a descender, and any
        cut-off low enough to ignore that is high enough to miss a shallow
        oldstyle.

        ``digits_top_spread_over_cap_height`` is the discriminator that does work:
        lining figures all reach the same height, so their tops span almost
        nothing, whereas oldstyle figures put 6 and 8 up at the ascender and
        0/1/2 down at the x-height.  ``digits_min_bottom_over_cap_height`` says how far
        the deepest digit goes below the baseline, on the same continuous
        scale, so overshoot and descender are told apart by size rather than by
        a rule.
        """
        out = {}
        hs, tops, bots = [], [], []
        for ch in "0123456789":
            b = self.box(ch)
            if b is None:
                continue
            hs.append((b[3] - b[1]) / self.cap)
            tops.append(b[3] / self.cap)
            bots.append(b[1] / self.cap)
        if hs:
            out["digits_height_over_cap_height_median"] = float(np.median(hs))
            out["digits_height_over_cap_height_spread"] = float(max(hs) - min(hs))
            out["digits_top_spread_over_cap_height"] = float(max(tops) - min(tops))
            out["digits_max_top_over_cap_height"] = float(max(tops))
            out["digits_min_bottom_over_cap_height"] = float(min(bots))
        b = self.box("1")
        if b is not None:
            out["one_width_over_cap_height"] = (b[2] - b[0]) / self.cap
        return out

    # -- run everything ---------------------------------------------------
    PROBES: Tuple[Tuple[str, str], ...] = (
        ("globals", "m_globals"),
        ("overshoot", "m_overshoot"),
        ("contrast", "m_contrast"),
        ("bars", "m_bars"),
        ("apertures", "m_apertures"),
        ("S_symmetry", "m_S_symmetry"),
        ("bowls", "m_bowls"),
        ("A", "m_A"),
        ("M", "m_M"),
        ("six_nine", "m_six_nine"),
        ("J", "m_J"),
        ("e", "m_e"),
        ("U", "m_U"),
        ("t", "m_t"),
        ("K", "m_K"),
        ("seven", "m_seven"),
        ("four", "m_four"),
        ("G", "m_G"),
        ("spurs", "m_spurs"),
        ("tails", "m_tails"),
        ("junction", "m_junction"),
        ("spine", "m_spine"),
        ("digits", "m_digits"),
    )

    def measure(self) -> Dict:
        vals: Dict[str, Optional[float]] = {}
        for group, meth in self.PROBES:
            try:
                d = getattr(self, meth)()
            except Exception as exc:
                self.failures.append(f"{group}: {type(exc).__name__}: {exc}")
                continue
            for k, v in (d or {}).items():
                if v is None or (isinstance(v, float) and
                                 (math.isnan(v) or math.isinf(v))):
                    self.failures.append(f"{group}.{k}: non-finite")
                    continue
                vals[k] = round(float(v), 6)
        missing = [c for c in
                   "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
                   if self.fp.gname(c) is None]
        return {
            "label": self.label,
            "class": self.klass,
            "path": os.path.relpath(self.path, ROOT),
            "upem": self.upem,
            "x_height": round(self.xh, 2),
            "cap_height": round(self.cap, 2),
            "lc_stem": round(self.lc_stem, 2) if self.lc_stem else None,
            "cap_stem": round(self.cap_stem, 2) if self.cap_stem else None,
            "missing_glyphs": missing,
            "overlap_cleaned_glyphs": "".join(self.cleaned_glyphs),
            "notes": self.notes,
            "measures": vals,
            "failures": self.failures,
        }


# ==========================================================================
# verification against the committed 3-font metrics
# ==========================================================================

def drop_ins() -> tuple:
    """The population's DROP-IN faces, read from the manifest.

    ``(manifest key, filename under refdata/, sub-family or None)``.  A
    **loader of files** for the population, whose contents the manifest
    decides.  It carries no standing -- the faces here are population members
    that happen to need dropping in rather than fetching, and the
    reference-subset rule takes them as candidates on exactly the same terms as
    every fetched face.
    """
    from phene_type.model.population import manifest

    return tuple(
        (key, str(entry["drop_in_file"]), entry.get("drop_in_family") or None)
        for key, entry in sorted(manifest(REFDATA).items())
        if entry.get("drop_in_file"))


#: The drop-in loader list, resolved once at import.
KNOWN = drop_ins()


def verify() -> int:
    """Reproduce ``refdata/metrics/<role>.json`` values with this code path.

    What it proves: this module's probes against ``tools/measure_refs.py``'s
    independent stack, on the same file, to the same tolerances.  It reads the
    **fit set by role**, not profiles named after faces, because those profiles
    are untracked and a guard that cannot run guards nothing.

    A role whose profile has not been generated is skipped with a note (run
    ``tools/measure_refs.py`` first), not silently passed.
    """
    import replication

    ok = True
    ran = 0
    print("verifying measure_wide against refdata/metrics/<role>.json\n")
    for label, path, klass, family in replication.roles():
        profile = os.path.join(REFDATA, "metrics", f"{label}.json")
        if not os.path.exists(profile):
            print(f"  {label}: no profile at {os.path.relpath(profile, ROOT)}"
                  f" — run tools/measure_refs.py\n")
            continue
        ran += 1
        ref = json.load(open(profile))
        wp = WideProfile(path, label, klass, family)
        res = wp.measure()
        m = res["measures"]
        gm = ref["global_metrics"]["measured"]
        checks = [
            ("x_height (units)", wp.xh, gm["x_height_x_glyph"], 0.01),
            ("cap_height (units)", wp.cap, gm["cap_height_H_glyph"], 0.01),
            ("lc stem (units)", wp.lc_stem, ref["stems"]["stem_median"], 0.01),
            ("x/cap ratio", m["font_x_height_over_cap_height"],
             gm["x_height_x_glyph"] / gm["cap_height_H_glyph"], 1e-6),
            ("o h:v contrast", m["o_contrast_h_over_v"],
             ref["round_strokes"]["o"]["horizontal_to_vertical_ratio"], 1e-6),
            ("junction mean ratio", m["font_junction_mean_ratio"],
             ref["junction_darkness"]["mean_ratio"], 1e-6),
            ("n counter / stem", m["n_counter_over_lc_stem"],
             ref["counters"]["n_counter_over_lc_stem"], 1e-6),
            ("e bar weight (units)",
             m["e_bar_weight_over_lc_stem"] * wp.lc_stem,
             ref["horizontal_bars"]["e_bar"]["thickness"], 0.02),
            ("t bar weight (units)",
             m["t_bar_weight_over_lc_stem"] * wp.lc_stem,
             ref["horizontal_bars"]["t_bar"]["thickness"], 0.02),
            ("c aperture (units)",
             m["c_aperture_over_x_height"] * wp.xh,
             ref["counters"]["apertures"]["c"]["aperture"], 0.02),
        ]
        print(f"  {label}")
        for name, got, want, tol in checks:
            if got is None or want is None:
                print(f"    ?? {name}: got={got} want={want}")
                ok = False
                continue
            d = abs(got - want)
            good = d <= tol
            ok = ok and good
            print(f"    {'OK ' if good else 'BAD'} {name}: "
                  f"{got:.6g} vs {want:.6g} (|d|={d:.3g}, tol={tol:g})")
        if res["failures"]:
            print(f"    probe failures: {res['failures']}")
        print()
    if not ran:
        print("VERIFICATION SKIPPED: no fit-set profile on this machine "
              "(fetch the population, then tools/measure_refs.py)")
        return 1
    print(f"VERIFICATION over {ran} role(s)",
          "PASSED" if ok else "FAILED")
    return 0 if ok else 1


# ==========================================================================
# corpus driver
# ==========================================================================

def fetched_faces(batches: Optional[Sequence[int]] = None
                  ) -> List[Tuple[str, str]]:
    """``(label, crossed class)`` for every fetched face, from the manifest.

    The faces under ``refdata/wide/``, in manifest order, optionally only
    those of the given acquisition *batches* (the manifest's ``batch:``).  The
    crossed class is the old fetch records' ``klass``: ``serif`` for a serif,
    the style word for a sans -- a log label only, which ``_tag`` and
    ``analyze_wide.class_of`` replace with the two axes wherever a statistic
    reads it.  The manifest is the population's one authority; the two batch
    fetch records this used to walk carried the same faces with the same
    tags and named every face, so they are gone from the tree.
    """
    from phene_type.model.population import manifest

    out = []
    for key, entry in manifest(REFDATA).items():
        if not entry.get("file"):
            continue
        if batches is not None and entry.get("batch") not in batches:
            continue
        klass = "serif" if entry["serif"] else str(entry["style"])
        out.append((key, klass))
    return out


def load_corpus() -> List[Tuple[str, str, str, Optional[str]]]:
    """(label, class, path, ttc family) for every font to measure.

    The 46-face first population: the manifest's batch-1 fetched faces, then
    the drop-in faces.
    """
    from phene_type.model.population import face_files

    files = face_files(REFDATA)
    out = []
    for key, klass in fetched_faces(batches=(1,)):
        p = str(files[key][0])
        if os.path.exists(p):
            out.append((key, klass, p, None))
    # ...then the drop-in faces, so the old narrow conclusions can be located
    # inside the wide distribution.  One family is measured twice (a dropped-in
    # file and the fetched instantiation of the same family); the drop-in copy
    # is flagged as a duplicate and excluded from the population statistics,
    # which DUPLICATES below works out from the manifest.
    for label, fname, family in KNOWN:
        p = os.path.join(REFDATA, fname)
        if os.path.exists(p):
            out.append((label, "grotesque", p, family))
    return out


#: Labels that are drop-in copies rather than new corpus members: the manifest
#: decides who they are, exactly as ``drop_ins()`` does.
NARROW_REFS = {label for label, _f, _fam in KNOWN}


def _duplicates() -> Dict[str, str]:
    """``{label: the corpus label it duplicates}`` — worked out, not listed.

    A drop-in entry carries the manifest's own **name** for its face, and a
    fetched entry's manifest key IS that name; so a drop-in whose name is also
    a key in the manifest is the same family arriving twice, once as a file the
    cloner supplies and once as a file the repository fetches.  Measuring both
    is deliberate (they are different builds and the difference is worth
    seeing), counting both in the population statistics is not — one family
    would get two votes.
    """
    from phene_type.model.population import manifest

    index = manifest(REFDATA)
    return {key: str(entry["drop_in_name"])
            for key, entry in sorted(index.items())
            if entry.get("drop_in_file") and entry.get("drop_in_name") in index}


#: Labels excluded from population statistics because the same family is
#: already in the corpus under another label.
DUPLICATES = _duplicates()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--out", default=os.path.join(WIDE, "metrics.json"))
    args = ap.parse_args(argv)

    if args.verify:
        return verify()

    fonts = load_corpus()
    print(f"measuring {len(fonts)} fonts", flush=True)
    results = {}
    for label, klass, path, family in fonts:
        try:
            wp = WideProfile(path, label, klass, family)
            res = wp.measure()
        except Exception as exc:
            print(f"  FAIL {label}: {exc}")
            traceback.print_exc()
            results[label] = {"label": label, "class": klass,
                              "path": os.path.relpath(path, ROOT),
                              "fatal": f"{type(exc).__name__}: {exc}",
                              "measures": {}, "failures": []}
            continue
        res["narrow_ref"] = label in NARROW_REFS
        if label in DUPLICATES:
            res["duplicate_of"] = DUPLICATES[label]
        results[label] = res
        nf = len(res["failures"])
        print(f"  {label:18s} {klass:10s} {len(res['measures']):3d} measures"
              + (f", {nf} probe failures" if nf else ""), flush=True)

    # The TWO AXES (`serif` / `style`) onto every face,
    # from the manifest and from nowhere else: they are what
    # `analyze_wide.class_of` reads, and a measured profile does not carry a
    # taxonomy of its own.
    import analyze_wide as _aw
    for label, res in results.items():
        res.update(_aw.axes_of(label))
        res["class"] = _aw.class_of(res)      # a readable label, derived

    blob = {
        "generated_by": "tools/measure_wide.py",
        "method": METHOD,
        "fonts": results,
    }
    with open(args.out, "w") as fh:
        json.dump(blob, fh, indent=1, sort_keys=True)
    print(f"\nwrote {args.out}")
    return 0


METHOD = {
    "normalisation": (
        "Every measure is a within-font ratio or per-mille of the em. Lengths "
        "along a glyph are given over that glyph's own ink box, never over its "
        "advance width."),
    "lc_stem": (
        "median leftmost-run width of n/h/l/i on the scanline at 0.50 "
        "x-height; mid-stroke, clear of serif brackets."),
    "cap_stem": (
        "median leftmost-run width of H/I at 0.30 and 0.70 cap-height; both "
        "clear of serifs and straddling H's crossbar."),
    "overlap removal": (
        "glyphs whose contour count changes under skia-pathops' simplify are "
        "replaced by the simplified outline, because some faces draw a counter "
        "as a hairline slit in one self-intersecting contour. Glyphs whose "
        "count is unchanged are left alone, so the three known faces still "
        "reproduce refdata/metrics exactly."),
    "S_point_symmetry_defect": (
        "1 - IoU between the glyph and its own 180-degree rotation about the "
        "ink-box centre, evaluated scanline by scanline as an area ratio. 0 = "
        "exact point symmetry. An area comparison is used instead of pairing "
        "left and right edges because an edge function jumps at every terminal "
        "and a pair straddling the jump fabricates a huge residual."),
    "U springing": (
        "walking DOWN FROM THE WIDEST counter scanline, the first height at "
        "which the counter has narrowed 2%. Starting from the widest point "
        "rather than from the ink top is what keeps a serif U's top serifs "
        "from being reported as the springing."),
    "K/k joint": (
        "considering only INTERIOR vertical runs (touching neither the baseline "
        "nor the reference line, which removes the stem, its serif slabs and "
        "k's ascender in one filter), the joint is the first cut on which the "
        "arm-and-leg wedge shows as two runs; the joint height is the centre "
        "of the ink trap between them, and joint_ink_trap_over_ink_width says "
        "how far right of the stem that happens (~0 for the serif construction "
        "where the trap is cut back to the stem, positive for the grotesque "
        "one)."),
    "B/three/eight bowls": (
        "the waist is located as the minimum right-reach in the middle 30% of "
        "the ink box; upper_over_lower is the two bowls' right-reach from the "
        "ink left edge."),
    "H_bar_centre_over_cap_height": (
        "vertical cut at the ink-box centre; the thinnest run whose centre "
        "lies in 0.20-0.85 cap."),
    "A_apex_flat_over_ink_width": (
        "total horizontal ink 2% of cap below the apex, over ink width; also "
        "given over the cap stem, which separates a true flat from a blunted "
        "point."),
    "M_vertex_over_cap_height": (
        "lowest point of the tallest vertical ink run over the middle fifth of "
        "the ink box. Using the *tallest* run ignores a serif M's inward foot "
        "serifs. 0.0 = the vertex reaches the baseline."),
    "six/nine terminal": (
        "extremum of the outer edge inside the top 28% (6) or bottom 28% (9) "
        "of the ink box, which contains only the free stroke."),
    "J_tail_return_over_cap_height": (
        "top of the tallest vertical ink run 8% of the ink width right of the "
        "leftmost ink, i.e. inside the hook and clear of its rounded end."),
    "e_terminal_reach_over_ink_width": (
        "x of the rightmost of the two aperture-throat points, from the ink "
        "left edge, over ink width."),
    "seven_bow_over_chord": (
        "largest signed perpendicular deviation of the tracked diagonal "
        "centreline from its own end-to-end chord, over the chord length; "
        "positive = bowed left."),
    "four_diagonal_over_lc_stem": (
        "median horizontal run of the diagonal times sin(theta) of its own "
        "fitted slope, over the median run of 4's vertical stem, both in the "
        "band between crossbar and apex."),
    "G chin": (
        "vertical ink run on a cut at 88% of the ink width whose centre lies "
        "in 0.15-0.72 cap; its length is the chin depth."),
    "spurs": (
        "(extreme x in the 0-8% x-height band) minus (stem edge at 0.50 "
        "x-height), over the lowercase stem. On a serif face this reports the "
        "serif, which is the intended reading: it is the same ink."),
    "spine": (
        "vertical cut at the ink centre gives base and crown arc thickness; a "
        "horizontal cut at mid-height times sin(theta) of the tracked slope "
        "gives the spine's perpendicular thickness."),
    "angles": (
        "every *_angle_deg is the direction of the stroke centreline measured "
        "counter-clockwise from the positive x-axis, travelling upwards. A "
        "back-leaning stroke such as an S spine therefore reads 90-180 (153 "
        "deg = 27 deg of backward lean), not 0-90."),
    "figure style": (
        "reported continuously, never thresholded: digits_top_spread_over_cap_height "
        "(near zero for lining, large for oldstyle) and "
        "digits_min_bottom_over_cap_height. A count of 'digits below the baseline' "
        "cannot work — a lining face's round digits already overshoot the "
        "baseline by up to 3% of cap-height."),
    "junction": (
        "unchanged from tools/measure_refs.py: rasterised window coverage at "
        "the closed end of the n/m/h/u counter over the same window on the "
        "plain stem."),
}


if __name__ == "__main__":
    raise SystemExit(main())
