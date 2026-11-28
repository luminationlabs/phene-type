#!/usr/bin/env python3
"""Quantitative profiling of reference fonts for PheneType.

Extracts a machine-readable metric profile from the FIT SET -- the reference
subset the selection rule chooses (``phene_type.evaluate.subsets``), addressed
by role -- so that algorithmically generated fonts can be scored against it.
One profile per role, written to ``refdata/metrics/<role>.json``.

Everything is measured in font units and additionally reported in per-mille of
the unitsPerEm (``*_pm`` fields) so fonts with different UPMs compare directly.

Two independent measurement stacks are used so results can be cross-checked:

* **outline stack** - fontTools glyph outlines flattened to polygons, with
  winding-rule scanline intersection maths.
* **raster stack** - Pillow/FreeType rasterisation of the real font file at a
  large ppem, sampled as a pixel grid.

Run as a script to write ``refdata/metrics/<role>.json`` for each role of the
fit set.  Those files are per-face readings under a role's name, so they are
reference measurements and gitignored (BOUNDARIES §3); they regenerate from
the population.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
from fontTools.pens.basePen import BasePen
from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTCollection, TTFont
from PIL import Image, ImageDraw, ImageFont

import uharfbuzz as hb

Point = Tuple[float, float]
Contour = List[Point]
Run = Tuple[float, float]

EPS = 1e-9
#: Provenance paths are written repository-relative: which file was read,
#: never where on whose disk.
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

LOWER = "abcdefghijklmnopqrstuvwxyz"
UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
DIGITS = "0123456789"

SPACING_STRINGS = ["nnnnnn", "oooooo", "nonono", "hamburgevons", "minimum"]

KERN_PAIRS = [
    "AV", "AW", "AT", "AY", "LT", "LV", "LY", "PA", "TA", "Ta", "Te", "To",
    "Tr", "Ty", "VA", "Va", "Vo", "WA", "Wa", "We", "Yo", "av", "aw", "ay",
    "r,", "v,", "f)",
]

SANITY_BOUNDS = {
    "x_height_ratio": (0.48, 0.58),
    "cap_height_ratio": (0.65, 0.76),
    "stem_ratio": (0.06, 0.11),
    "overshoot_ratio": (0.003, 0.025),
    "contrast_ratio": (0.70, 1.05),
}


# --------------------------------------------------------------------------
# font loading
# --------------------------------------------------------------------------

def describe_collection(path: str) -> List[Dict]:
    """Return name records for every face in a .ttc collection."""
    faces = []
    with TTCollection(path, lazy=True) as coll:
        for i, font in enumerate(coll.fonts):
            name = font["name"]
            faces.append({
                "index": i,
                "family": name.getDebugName(1),
                "subfamily": name.getDebugName(2),
                "full_name": name.getDebugName(4),
                "ps_name": name.getDebugName(6),
                "typographic_family": name.getDebugName(16),
                "typographic_subfamily": name.getDebugName(17),
            })
    return faces


def load_font(path: str, family: Optional[str] = None,
              subfamily: str = "Regular") -> Tuple[TTFont, int]:
    """Load a TTFont, selecting a face out of a TrueType collection by name.

    Returns ``(font, face_index)``; ``face_index`` is 0 for single-face files.
    """
    if not path.lower().endswith(".ttc"):
        return TTFont(path), 0
    faces = describe_collection(path)
    wanted = None
    for face in faces:
        fam = face["family"]
        sub = face["subfamily"]
        if family is not None and fam != family:
            continue
        if sub != subfamily:
            continue
        wanted = face
        break
    if wanted is None:
        raise ValueError(
            f"no face {family!r}/{subfamily!r} in {path}; have: "
            + ", ".join(f"{f['family']}/{f['subfamily']}" for f in faces))
    coll = TTCollection(path, lazy=True)
    return coll.fonts[wanted["index"]], wanted["index"]


# --------------------------------------------------------------------------
# outline extraction and polygon geometry
# --------------------------------------------------------------------------

class FlattenPen(BasePen):
    """Pen that flattens any outline (glyf or CFF) into polygon contours."""

    def __init__(self, glyph_set, steps: int = 64):
        super().__init__(glyph_set)
        self.steps = steps
        self.contours: List[Contour] = []
        self._cur: Optional[Contour] = None

    def _moveTo(self, pt: Point) -> None:
        self._cur = [(float(pt[0]), float(pt[1]))]
        self.contours.append(self._cur)

    def _lineTo(self, pt: Point) -> None:
        self._cur.append((float(pt[0]), float(pt[1])))

    def _curveToOne(self, p1: Point, p2: Point, p3: Point) -> None:
        p0 = self._cur[-1]
        n = self.steps
        for i in range(1, n + 1):
            t = i / n
            mt = 1.0 - t
            a = mt * mt * mt
            b = 3 * mt * mt * t
            c = 3 * mt * t * t
            d = t * t * t
            self._cur.append((
                a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
                a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1],
            ))

    def _closePath(self) -> None:
        pass

    def _endPath(self) -> None:
        pass


class GlyphGeometry:
    """Flattened outline of one glyph plus scanline / point-in-shape queries."""

    def __init__(self, glyph_set, glyph_name: str, steps: int = 64):
        self.name = glyph_name
        pen = FlattenPen(glyph_set, steps=steps)
        glyph_set[glyph_name].draw(pen)
        self.contours = [c for c in pen.contours if len(c) >= 3]
        bpen = BoundsPen(glyph_set)
        glyph_set[glyph_name].draw(bpen)
        self.bounds = bpen.bounds  # exact bbox (None for blank glyphs)
        self.n_contours = len(self.contours)

    # -- scanlines -------------------------------------------------------
    @staticmethod
    def _runs(contours: Sequence[Contour], v: float, axis: int) -> List[Run]:
        """Ink intervals along ``axis`` at coordinate ``v`` on the other axis.

        ``axis=0`` -> horizontal scanline at y=v returning x intervals.
        ``axis=1`` -> vertical scanline at x=v returning y intervals.
        Uses the nonzero winding rule, so overlapping contours behave like a
        real rasteriser.
        """
        o = 1 - axis  # the axis the scanline coordinate lives on
        crossings: List[Tuple[float, int]] = []
        for contour in contours:
            n = len(contour)
            for i in range(n):
                a = contour[i]
                b = contour[(i + 1) % n]
                a_o, b_o = a[o], b[o]
                if a_o == b_o:
                    continue
                if (a_o <= v < b_o) or (b_o <= v < a_o):
                    t = (v - a_o) / (b_o - a_o)
                    pos = a[axis] + t * (b[axis] - a[axis])
                    crossings.append((pos, 1 if b_o > a_o else -1))
        if not crossings:
            return []
        crossings.sort()
        runs: List[Run] = []
        wind = 0
        start = 0.0
        for pos, direction in crossings:
            prev = wind
            wind += direction
            if prev == 0 and wind != 0:
                start = pos
            elif prev != 0 and wind == 0:
                runs.append((start, pos))
        return [r for r in runs if (r[1] - r[0]) > EPS]

    def h_runs(self, y: float) -> List[Run]:
        """Ink x-intervals on the horizontal line at height ``y``."""
        return self._runs(self.contours, y, axis=0)

    def v_runs(self, x: float) -> List[Run]:
        """Ink y-intervals on the vertical line at ``x``."""
        return self._runs(self.contours, x, axis=1)

    def contains(self, pt: Point) -> bool:
        """Nonzero-winding point-in-shape test."""
        x, y = pt
        wind = 0
        for contour in self.contours:
            n = len(contour)
            for i in range(n):
                x0, y0 = contour[i]
                x1, y1 = contour[(i + 1) % n]
                if y0 == y1:
                    continue
                if (y0 <= y < y1) or (y1 <= y < y0):
                    t = (y - y0) / (y1 - y0)
                    xc = x0 + t * (x1 - x0)
                    if xc > x:
                        wind += 1 if y1 > y0 else -1
        return wind != 0

    def gaps_at(self, y: float) -> List[Run]:
        """White intervals between successive ink runs on the line at ``y``."""
        runs = self.h_runs(y)
        return [(runs[i][1], runs[i + 1][0]) for i in range(len(runs) - 1)]

    def track_gap(self, y_from: float, y_to: float, gap: Run,
                  steps: int = 500) -> Tuple[float, Run]:
        """Follow one white gap (a counter) from ``y_from`` towards ``y_to``.

        Returns the last scanline height at which the gap still exists and the
        gap interval there.  Following the gap by overlap - rather than simply
        counting runs - keeps the counter apart from unrelated white such as
        the exterior notch above an n/h shoulder junction or the ascender of h.
        """
        cur = gap
        last = y_from
        for i in range(1, steps + 1):
            y = y_from + (y_to - y_from) * i / steps
            best = None
            best_ov = 0.0
            for cand in self.gaps_at(y):
                ov = min(cand[1], cur[1]) - max(cand[0], cur[0])
                if ov > best_ov:
                    best_ov = ov
                    best = cand
            if best is None:
                break
            cur = best
            last = y
        return last, cur

    def perpendicular_thickness(self, n_inner: int = 400,
                                n_outer: int = 1200) -> Optional[Dict]:
        """Stroke thickness of a ring glyph, measured perpendicular.

        For every sample on the counter (inner) contour, the distance to the
        nearest point of the outer contour is the local stroke thickness.  The
        max/min over the ring give the thick and thin parts of the stroke
        without depending on the direction of a scanline.
        """
        inner = self.inner_contours()
        if not inner:
            return None
        outer = np.asarray(_resample_closed(self.outer_contour(), n_outer))
        pts = np.asarray(_resample_closed(inner[0], n_inner))
        d = np.sqrt(((pts[:, None, :] - outer[None, :, :]) ** 2).sum(-1))
        nearest = d.min(axis=1)
        i_max = int(np.argmax(nearest))
        i_min = int(np.argmin(nearest))
        return {
            "max": float(nearest[i_max]),
            "min": float(nearest[i_min]),
            "max_at": [round(float(pts[i_max][0]), 1),
                       round(float(pts[i_max][1]), 1)],
            "min_at": [round(float(pts[i_min][0]), 1),
                       round(float(pts[i_min][1]), 1)],
        }

    def outer_contour(self) -> Contour:
        """Contour with the largest bbox area (the outside of the letter)."""
        def area(c: Contour) -> float:
            xs = [p[0] for p in c]
            ys = [p[1] for p in c]
            return (max(xs) - min(xs)) * (max(ys) - min(ys))
        return max(self.contours, key=area)

    def inner_contours(self) -> List[Contour]:
        outer = self.outer_contour()
        return [c for c in self.contours if c is not outer]


def bbox_of(contour: Contour) -> Tuple[float, float, float, float]:
    xs = [p[0] for p in contour]
    ys = [p[1] for p in contour]
    return (min(xs), min(ys), max(xs), max(ys))


def widest_run(runs: Sequence[Run]) -> Optional[Run]:
    return max(runs, key=lambda r: r[1] - r[0]) if runs else None


def run_width(run: Optional[Run]) -> Optional[float]:
    return None if run is None else run[1] - run[0]


# --------------------------------------------------------------------------
# raster stack (independent measurement path)
# --------------------------------------------------------------------------

class GlyphRaster:
    """FreeType rasterisation of a single character, with unit<->pixel maps."""

    def __init__(self, path: str, face_index: int, upem: int, char: str,
                 ppem: int):
        self.ppem = ppem
        self.scale = ppem / upem  # pixels per font unit
        font = ImageFont.truetype(path, size=ppem, index=face_index)
        # generous canvas; origin placed at (ox, oy) = pen start on baseline
        self.ox = int(round(ppem * 1.0))
        self.oy = int(round(ppem * 1.6))
        width = int(round(ppem * 3.2))
        height = int(round(ppem * 2.6))
        img = Image.new("L", (width, height), 0)
        draw = ImageDraw.Draw(img)
        draw.text((self.ox, self.oy), char, font=font, fill=255, anchor="ls")
        self.array = np.asarray(img, dtype=np.float32) / 255.0

    # -- coordinate transforms ------------------------------------------
    def px_x(self, x_units: float) -> float:
        return self.ox + x_units * self.scale

    def px_y(self, y_units: float) -> float:
        return self.oy - y_units * self.scale

    def units_x(self, px: float) -> float:
        return (px - self.ox) / self.scale

    def units_y(self, py: float) -> float:
        return (self.oy - py) / self.scale

    # -- queries ---------------------------------------------------------
    def ink_bbox_units(self) -> Optional[Tuple[float, float, float, float]]:
        ys, xs = np.nonzero(self.array > 0.5)
        if len(xs) == 0:
            return None
        return (self.units_x(xs.min()), self.units_y(ys.max() + 1),
                self.units_x(xs.max() + 1), self.units_y(ys.min()))

    def h_runs_units(self, y_units: float, threshold: float = 0.5) -> List[Run]:
        """Ink x-intervals at height ``y_units``, measured on the pixel grid."""
        row_idx = int(round(self.px_y(y_units)))
        if row_idx < 0 or row_idx >= self.array.shape[0]:
            return []
        row = self.array[row_idx] > threshold
        runs: List[Run] = []
        start = None
        for i, on in enumerate(row):
            if on and start is None:
                start = i
            elif not on and start is not None:
                runs.append((self.units_x(start), self.units_x(i)))
                start = None
        if start is not None:
            runs.append((self.units_x(start), self.units_x(len(row))))
        return runs

    def window_coverage(self, cx: float, cy: float, half: float) -> float:
        """Mean ink coverage in a square window given in font units."""
        x0 = int(round(self.px_x(cx - half)))
        x1 = int(round(self.px_x(cx + half)))
        y0 = int(round(self.px_y(cy + half)))
        y1 = int(round(self.px_y(cy - half)))
        x0, x1 = max(0, x0), min(self.array.shape[1], x1)
        y0, y1 = max(0, y0), min(self.array.shape[0], y1)
        if x1 <= x0 or y1 <= y0:
            return float("nan")
        return float(self.array[y0:y1, x0:x1].mean())


# --------------------------------------------------------------------------
# the measurement suite
# --------------------------------------------------------------------------

class FontProfile:
    def __init__(self, path: str, label: str, family: Optional[str] = None,
                 subfamily: str = "Regular", ppem_x_height: int = 512):
        self.path = path
        self.label = label
        self.font, self.face_index = load_font(path, family, subfamily)
        self.glyph_set = self.font.getGlyphSet()
        self.cmap = self.font.getBestCmap()
        self.upem = self.font["head"].unitsPerEm
        self.hmtx = self.font["hmtx"]
        self._geom: Dict[str, GlyphGeometry] = {}
        self._raster: Dict[str, GlyphRaster] = {}
        self.ppem_x_height = ppem_x_height
        self.warnings: List[str] = []

    # -- helpers ---------------------------------------------------------
    def gname(self, char: str) -> Optional[str]:
        return self.cmap.get(ord(char))

    def geom(self, char: str) -> Optional[GlyphGeometry]:
        name = self.gname(char)
        if name is None:
            return None
        if char not in self._geom:
            self._geom[char] = GlyphGeometry(self.glyph_set, name)
        return self._geom[char]

    def pm(self, value: Optional[float]) -> Optional[float]:
        """Convert font units to per-mille of UPM."""
        if value is None:
            return None
        return round(value * 1000.0 / self.upem, 2)

    def raster(self, char: str) -> GlyphRaster:
        if char not in self._raster:
            xh = self.measured_globals()["x_height_x_glyph"]
            ppem = int(round(self.ppem_x_height * self.upem / xh))
            self._raster[char] = GlyphRaster(self.path, self.face_index,
                                             self.upem, char, ppem)
        return self._raster[char]

    # -- 1. global metrics ------------------------------------------------
    def table_globals(self) -> Dict:
        os2 = self.font["OS/2"]
        hhea = self.font["hhea"]
        out = {
            "unitsPerEm": self.upem,
            "os2_version": os2.version,
            "os2_sxHeight": getattr(os2, "sxHeight", None),
            "os2_sCapHeight": getattr(os2, "sCapHeight", None),
            "os2_sTypoAscender": os2.sTypoAscender,
            "os2_sTypoDescender": os2.sTypoDescender,
            "os2_sTypoLineGap": os2.sTypoLineGap,
            "os2_usWinAscent": os2.usWinAscent,
            "os2_usWinDescent": os2.usWinDescent,
            "hhea_ascender": hhea.ascent,
            "hhea_descender": hhea.descent,
            "hhea_lineGap": hhea.lineGap,
        }
        return out

    def measured_globals(self) -> Dict:
        if getattr(self, "_mglobals", None) is not None:
            return self._mglobals
        def ymax(ch):
            g = self.geom(ch)
            return None if g is None or g.bounds is None else g.bounds[3]
        def ymin(ch):
            g = self.geom(ch)
            return None if g is None or g.bounds is None else g.bounds[1]
        asc_glyphs = {c: ymax(c) for c in "bdfhkl"}
        # 'f' overshoots the ascender line in all three references, so the
        # design ascender is taken from the flat-topped ascenders only.
        design_asc = max(v for c, v in asc_glyphs.items()
                         if c != "f" and v is not None)
        desc_glyphs = {c: ymin(c) for c in "pqgyj"}
        out = {
            "x_height_x_glyph": ymax("x"),
            "cap_height_H_glyph": ymax("H"),
            "ascender_h_glyph": ymax("h"),
            "ascender_max_lowercase": max(v for v in asc_glyphs.values()
                                          if v is not None),
            "ascender_design_bdhkl": design_asc,
            "ascender_per_glyph": asc_glyphs,
            "descender_p_glyph": ymin("p"),
            "descender_min_lowercase": min(v for v in desc_glyphs.values()
                                           if v is not None),
            "descender_per_glyph": desc_glyphs,
        }
        self._mglobals = out
        return out

    # -- 2. overshoot ------------------------------------------------------
    def overshoot(self) -> Dict:
        mg = self.measured_globals()
        xh = mg["x_height_x_glyph"]
        cap = mg["cap_height_H_glyph"]
        out = {"reference_x_height": xh, "reference_cap_height": cap,
               "round_tops_vs_x_height": {}, "round_bottoms_vs_baseline": {},
               "cap_round_top_vs_cap_height": {}}
        for ch in "oecs":
            g = self.geom(ch)
            if g is None or g.bounds is None:
                continue
            over = g.bounds[3] - xh
            out["round_tops_vs_x_height"][ch] = {
                "top": g.bounds[3], "overshoot": round(over, 2),
                "overshoot_pm": self.pm(over),
                "overshoot_pct_of_upem": round(over * 100.0 / self.upem, 3),
            }
        for ch in "oecs":
            g = self.geom(ch)
            if g is None or g.bounds is None:
                continue
            under = -g.bounds[1]
            out["round_bottoms_vs_baseline"][ch] = {
                "bottom": g.bounds[1], "overshoot": round(under, 2),
                "overshoot_pm": self.pm(under),
                "overshoot_pct_of_upem": round(under * 100.0 / self.upem, 3),
            }
        for ch in "OCGS":
            g = self.geom(ch)
            if g is None or g.bounds is None:
                continue
            over = g.bounds[3] - cap
            out["cap_round_top_vs_cap_height"][ch] = {
                "top": g.bounds[3], "overshoot": round(over, 2),
                "overshoot_pm": self.pm(over),
                "overshoot_pct_of_upem": round(over * 100.0 / self.upem, 3),
            }
        vals = [d["overshoot"] for d in out["round_tops_vs_x_height"].values()]
        out["mean_lowercase_top_overshoot"] = round(sum(vals) / len(vals), 2)
        out["mean_lowercase_top_overshoot_pm"] = self.pm(
            sum(vals) / len(vals))
        return out

    # -- 3. stems and strokes ---------------------------------------------
    def stem_widths(self) -> Dict:
        """Vertical stem widths sampled by scanline at mid x-height."""
        xh = self.measured_globals()["x_height_x_glyph"]
        y = xh * 0.5
        out = {"sample_y": round(y, 1), "per_glyph": {}}
        for ch in "nlhi":
            g = self.geom(ch)
            if g is None:
                continue
            runs = g.h_runs(y)
            widths = [round(b - a, 2) for a, b in runs]
            # the stem is the leftmost run for n/h/i/l (the straight stem);
            # for a two-run n both runs are stems.
            stem = widths[0] if widths else None
            out["per_glyph"][ch] = {
                "runs": [[round(a, 2), round(b, 2)] for a, b in runs],
                "run_widths": widths,
                "stem": stem,
                "stem_pm": self.pm(stem),
            }
        stems = [v["stem"] for v in out["per_glyph"].values()
                 if v["stem"] is not None]
        out["stem_median"] = round(float(np.median(stems)), 2) if stems else None
        out["stem_median_pm"] = self.pm(out["stem_median"])
        out["stem_ratio_of_upem"] = (round(out["stem_median"] / self.upem, 5)
                                     if out["stem_median"] else None)
        # raster cross-check on n
        g = self.geom("n")
        if g is not None:
            r = self.raster("n")
            rruns = r.h_runs_units(y)
            out["raster_check_n"] = {
                "ppem": r.ppem,
                "run_widths": [round(b - a, 2) for a, b in rruns],
                "stem": round(rruns[0][1] - rruns[0][0], 2) if rruns else None,
            }
        return out

    def horizontal_bars(self) -> Dict:
        """Thickness of horizontal strokes in e, f, t."""
        mg = self.measured_globals()
        xh = mg["x_height_x_glyph"]
        out = {}

        # e crossbar: vertical cut through the middle of the bowl; the bar is
        # the interior run (between the bottom curve and the top curve).
        g = self.geom("e")
        if g is not None and g.bounds is not None:
            cx = (g.bounds[0] + g.bounds[2]) / 2.0
            runs = g.v_runs(cx)
            bar = None
            if len(runs) >= 3:
                # pick the run whose centre is nearest mid x-height
                interior = runs[1:-1]
                bar = min(interior,
                          key=lambda r: abs((r[0] + r[1]) / 2 - xh * 0.52))
            elif len(runs) == 2:
                bar = runs[0]
            if bar is not None:
                out["e_bar"] = {
                    "x_probe": round(cx, 1),
                    "runs": [[round(a, 2), round(b, 2)] for a, b in runs],
                    "thickness": round(bar[1] - bar[0], 2),
                    "thickness_pm": self.pm(bar[1] - bar[0]),
                }

        # f and t crossbars: cut left of the stem, through the arm only.
        for ch in "ft":
            g = self.geom(ch)
            if g is None or g.bounds is None:
                continue
            x0, _, x1, _ = g.bounds
            probe = x0 + (x1 - x0) * 0.10
            runs = g.v_runs(probe)
            # keep runs that sit inside the x-height band (the crossbar)
            band = [r for r in runs if 0.2 * xh < (r[0] + r[1]) / 2 < 1.15 * xh]
            bar = min(band, key=lambda r: r[1] - r[0]) if band else None
            if bar is not None:
                out[f"{ch}_bar"] = {
                    "x_probe": round(probe, 1),
                    "runs": [[round(a, 2), round(b, 2)] for a, b in runs],
                    "thickness": round(bar[1] - bar[0], 2),
                    "thickness_pm": self.pm(bar[1] - bar[0]),
                }
        return out

    def round_stroke_thickness(self, ch: str) -> Dict:
        """Stroke thickness of a round glyph at 0/90/180/270 degrees."""
        g = self.geom(ch)
        if g is None or g.bounds is None:
            return {}
        x0, y0, x1, y1 = g.bounds
        cx = (x0 + x1) / 2.0
        cy = (y0 + y1) / 2.0
        h = g.h_runs(cy)
        v = g.v_runs(cx)
        res = {"centre": [round(cx, 1), round(cy, 1)],
               "h_runs": [[round(a, 2), round(b, 2)] for a, b in h],
               "v_runs": [[round(a, 2), round(b, 2)] for a, b in v]}
        if len(h) >= 2:
            res["deg_180_left"] = round(h[0][1] - h[0][0], 2)
            res["deg_0_right"] = round(h[-1][1] - h[-1][0], 2)
        if len(v) >= 2:
            res["deg_270_bottom"] = round(v[0][1] - v[0][0], 2)
            res["deg_90_top"] = round(v[-1][1] - v[-1][0], 2)
        if "deg_0_right" in res and "deg_90_top" in res:
            vert = (res["deg_0_right"] + res["deg_180_left"]) / 2.0
            horiz = (res["deg_90_top"] + res["deg_270_bottom"]) / 2.0
            res["vertical_stroke_mean"] = round(vert, 2)
            res["horizontal_stroke_mean"] = round(horiz, 2)
            res["horizontal_to_vertical_ratio"] = round(horiz / vert, 4)
            res["vertical_stroke_mean_pm"] = self.pm(vert)
            res["horizontal_stroke_mean_pm"] = self.pm(horiz)
        # Widest horizontal cross-section of the side stroke.  Restricted to a
        # band around the vertical centre: further up or down the scanline cuts
        # the stroke obliquely and the run length stops being a thickness.
        band = 0.05 * (y1 - y0)
        widest = 0.0
        widest_y = None
        steps = 200
        for i in range(steps + 1):
            y = cy - band + 2 * band * i / steps
            runs = g.h_runs(y)
            if len(runs) < 2:
                continue
            w = runs[0][1] - runs[0][0]
            if w > widest:
                widest = w
                widest_y = y
        res["widest_h_cross_section"] = round(widest, 2)
        res["widest_h_cross_section_pm"] = self.pm(widest)
        res["widest_h_cross_section_y"] = round(widest_y, 1) if widest_y else None
        res["h_cross_section_band"] = [round(cy - band, 1), round(cy + band, 1)]
        perp = g.perpendicular_thickness()
        if perp:
            res["perpendicular_thickness_max"] = round(perp["max"], 2)
            res["perpendicular_thickness_min"] = round(perp["min"], 2)
            res["perpendicular_thickness_max_pm"] = self.pm(perp["max"])
            res["perpendicular_thickness_min_pm"] = self.pm(perp["min"])
            res["perpendicular_thin_over_thick"] = round(
                perp["min"] / perp["max"], 4)
            res["perpendicular_thick_at"] = perp["max_at"]
            res["perpendicular_thin_at"] = perp["min_at"]
        return res

    def round_vs_straight(self) -> Dict:
        """Round-stroke weight vs straight-stem weight.

        ``o_over_n_ratio`` uses the perpendicular ring thickness of o, which is
        the only direction-independent thickness; a horizontal scanline taken
        away from the vertical centre cuts the stroke obliquely and reads too
        wide, so the scanline figures are reported alongside as a check.
        """
        o = self.round_stroke_thickness("o")
        stems = self.stem_widths()
        stem = stems["per_glyph"].get("n", {}).get("stem")
        widest = o.get("widest_h_cross_section")
        perp = o.get("perpendicular_thickness_max")
        out = {
            "n_stem": stem,
            "o_widest_h_cross_section": widest,
            "o_max_perpendicular_thickness": perp,
            "o_vertical_stroke_mean": o.get("vertical_stroke_mean"),
            "o_over_n_ratio": round(perp / stem, 4) if perp and stem else None,
            "o_over_n_ratio_h_scanline": (
                round(widest / stem, 4) if widest and stem else None),
            "o_vertical_over_n_ratio": (
                round(o["vertical_stroke_mean"] / stem, 4)
                if o.get("vertical_stroke_mean") and stem else None),
        }
        return out

    # -- 4. per-glyph metrics ---------------------------------------------
    def per_glyph(self) -> Dict:
        out = {}
        for ch in LOWER + UPPER + DIGITS:
            name = self.gname(ch)
            if name is None:
                self.warnings.append(f"missing glyph for {ch!r}")
                continue
            adv, lsb = self.hmtx[name]
            g = self.geom(ch)
            bounds = g.bounds
            if bounds is None:
                rsb = None
                bbox = None
            else:
                bbox = [round(v, 1) for v in bounds]
                rsb = adv - lsb - (bounds[2] - bounds[0])
            out[ch] = {
                "glyph_name": name,
                "advance": adv,
                "advance_pm": self.pm(adv),
                "lsb": lsb,
                "rsb": round(rsb, 1) if rsb is not None else None,
                "bbox": bbox,
                "n_contours": g.n_contours,
            }
        return out

    # -- 5. counters and apertures ----------------------------------------
    def counters(self) -> Dict:
        xh = self.measured_globals()["x_height_x_glyph"]
        out = {}
        # n: interior white width between the stems at mid x-height
        g = self.geom("n")
        if g is not None:
            runs = g.h_runs(xh * 0.5)
            if len(runs) >= 2:
                gap = runs[1][0] - runs[0][1]
                out["n_counter_width"] = round(gap, 2)
                out["n_counter_width_pm"] = self.pm(gap)
                out["n_counter_over_lc_stem"] = round(
                    gap / (runs[0][1] - runs[0][0]), 3)
            # counter top: follow the counter gap upwards from mid x-height
            if len(runs) >= 2:
                gap0 = (runs[0][1], runs[1][0])
                top, gap_top = g.track_gap(xh * 0.5, xh * 1.05, gap0)
                out["n_counter_top"] = round(top, 1)
                out["n_counter_height"] = round(top, 1)  # open at the baseline
                out["n_counter_height_pm"] = self.pm(top)
                out["n_counter_top_over_x_height"] = round(top / xh, 4)
                out["n_arch_thickness_at_apex"] = round(
                    self.geom("n").bounds[3] - top, 1)
        # o counter: inner contour bbox, plus scanline cross-check
        g = self.geom("o")
        if g is not None and g.n_contours >= 2:
            inner = g.inner_contours()[0]
            bx0, by0, bx1, by1 = bbox_of(inner)
            w = bx1 - bx0
            h = by1 - by0
            out["o_counter_width"] = round(w, 2)
            out["o_counter_height"] = round(h, 2)
            out["o_counter_width_pm"] = self.pm(w)
            out["o_counter_height_pm"] = self.pm(h)
            out["o_counter_aspect_w_over_h"] = round(w / h, 4)
            cx = (g.bounds[0] + g.bounds[2]) / 2.0
            cy = (g.bounds[1] + g.bounds[3]) / 2.0
            hr = g.h_runs(cy)
            vr = g.v_runs(cx)
            if len(hr) >= 2:
                out["o_counter_width_scanline"] = round(hr[1][0] - hr[0][1], 2)
            if len(vr) >= 2:
                out["o_counter_height_scanline"] = round(vr[1][0] - vr[0][1], 2)
            ow = g.bounds[2] - g.bounds[0]
            oh = g.bounds[3] - g.bounds[1]
            out["o_outer_width"] = round(ow, 2)
            out["o_outer_height"] = round(oh, 2)
            out["o_outer_aspect_w_over_h"] = round(ow / oh, 4)
        # apertures
        out["apertures"] = {ch: self.aperture(ch) for ch in "ecsa"}
        return out

    def aperture(self, ch: str, samples: int = 600,
                 min_arc_fraction: float = 0.15) -> Dict:
        """Narrowest white throat of an open counter.

        Densely resamples the outer contour and finds the shortest segment
        between two points that are far apart along the contour but whose
        midpoint lies outside the ink - i.e. the mouth of the letter, not the
        stroke thickness.
        """
        g = self.geom(ch)
        if g is None:
            return {}
        contour = g.outer_contour()
        pts = _resample_closed(contour, samples)
        arr = np.asarray(pts)
        n = len(arr)
        min_sep = int(n * min_arc_fraction)
        best = None
        for i in range(n):
            js = range(i + min_sep, min(n, i + n - min_sep))
            for j in js:
                dx = arr[j][0] - arr[i][0]
                dy = arr[j][1] - arr[i][1]
                d2 = dx * dx + dy * dy
                if best is not None and d2 >= best[0]:
                    continue
                mid = ((arr[i][0] + arr[j][0]) / 2, (arr[i][1] + arr[j][1]) / 2)
                if g.contains(mid):
                    continue
                best = (d2, tuple(arr[i]), tuple(arr[j]))
        if best is None:
            return {"aperture": None}
        dist = math.sqrt(best[0])
        return {
            "aperture": round(dist, 2),
            "aperture_pm": self.pm(dist),
            "p1": [round(best[1][0], 1), round(best[1][1], 1)],
            "p2": [round(best[2][0], 1), round(best[2][1], 1)],
        }

    # -- 6. junction darkness ---------------------------------------------
    def junction_darkness(self) -> Dict:
        """Ink density at stem/shoulder junctions vs the plain stem.

        Professional faces taper the inside of the junction, so the junction
        window carries proportionally less ink than a naive union of a
        rectangular stem and a constant-width arch would.
        """
        xh = self.measured_globals()["x_height_x_glyph"]
        stems = self.stem_widths()
        out = {"window_half_size_stems": 0.75, "per_glyph": {}}
        for ch in "nmhu":
            g = self.geom(ch)
            if g is None:
                continue
            mid_runs = g.h_runs(xh * 0.5)
            if len(mid_runs) < 2:
                continue
            stem_run = mid_runs[0]
            stem = stem_run[1] - stem_run[0]
            half = 0.75 * stem
            # Locate the junction as the closed end of the first counter: the
            # top for n/m/h, the bottom for u.  Tracking the gap by overlap
            # avoids latching onto the exterior notch above the shoulder or
            # onto the ascender of h.
            gap0 = (mid_runs[0][1], mid_runs[1][0])
            if ch == "u":
                y_j, _ = g.track_gap(xh * 0.5, -xh * 0.05, gap0)
            else:
                y_j, _ = g.track_gap(xh * 0.5, xh * 1.05, gap0)
            if y_j is None:
                continue
            x_j = stem_run[1]  # inner edge of the left stem
            r = self.raster(ch)
            junction = r.window_coverage(x_j, y_j, half)
            plain = r.window_coverage((stem_run[0] + stem_run[1]) / 2.0,
                                      xh * 0.5, half)
            out["per_glyph"][ch] = {
                "ppem": r.ppem,
                "junction_point": [round(x_j, 1), round(y_j, 1)],
                "stem_window_centre": [
                    round((stem_run[0] + stem_run[1]) / 2.0, 1),
                    round(xh * 0.5, 1)],
                "window_half_units": round(half, 1),
                "junction_coverage": round(junction, 4),
                "stem_coverage": round(plain, 4),
                "ratio": round(junction / plain, 4) if plain else None,
            }
        ratios = [v["ratio"] for v in out["per_glyph"].values() if v["ratio"]]
        out["mean_ratio"] = round(float(np.mean(ratios)), 4) if ratios else None
        counter_w = self.counters().get("n_counter_width")
        if counter_w:
            naive = naive_junction_ratio(self.upem, xh, stems["stem_median"],
                                         counter_w, self.ppem_x_height)
            out["naive_reference"] = naive
            if naive["ratio"] and out["mean_ratio"]:
                out["mean_over_naive"] = round(
                    out["mean_ratio"] / naive["ratio"], 4)
        return out

    # -- 7. spacing rhythm -------------------------------------------------
    def _hb_font(self) -> "hb.Font":
        if getattr(self, "_hbfont", None) is None:
            blob = hb.Blob.from_file_path(self.path)
            face = hb.Face(blob, self.face_index)
            font = hb.Font(face)
            font.scale = (self.upem, self.upem)
            self._hbfont = font
        return self._hbfont

    def shape(self, text: str, features: Optional[Dict] = None) -> List[Dict]:
        font = self._hb_font()
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(font, buf, features)
        glyph_names = self.font.getGlyphOrder()
        out = []
        pen = 0
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
            out.append({
                "glyph": glyph_names[info.codepoint]
                if info.codepoint < len(glyph_names) else info.codepoint,
                "cluster": info.cluster,
                "x_advance": pos.x_advance,
                "x_offset": pos.x_offset,
                "pen_x": pen,
            })
            pen += pos.x_advance
        return out

    def spacing_rhythm(self) -> Dict:
        xh = self.measured_globals()["x_height_x_glyph"]
        # stem centre offset within 'n', and ink bbox of n / o
        gn = self.geom("n")
        go = self.geom("o")
        runs_n = gn.h_runs(xh * 0.5)
        stem_centre_n = (runs_n[0][0] + runs_n[0][1]) / 2.0
        out = {"stem_centre_in_n": round(stem_centre_n, 1), "strings": {}}
        for text in SPACING_STRINGS:
            shaped = self.shape(text, {"kern": True})
            positions = [s["pen_x"] for s in shaped]
            advances = [s["x_advance"] for s in shaped]
            entry = {
                "glyphs": [s["glyph"] for s in shaped],
                "pen_positions": positions,
                "advances": advances,
                "total_advance": sum(advances),
            }
            # ink gaps between successive characters
            gaps = []
            for i in range(len(text) - 1):
                a, b = text[i], text[i + 1]
                ga, gb = self.geom(a), self.geom(b)
                if ga is None or gb is None or ga.bounds is None \
                        or gb.bounds is None:
                    gaps.append(None)
                    continue
                left_edge = positions[i] + ga.bounds[2]
                right_edge = positions[i + 1] + gb.bounds[0]
                gaps.append(round(right_edge - left_edge, 1))
            entry["ink_gaps"] = gaps
            if set(text) == {"n"}:
                intervals = [round(positions[i + 1] - positions[i], 1)
                             for i in range(len(positions) - 1)]
                entry["stem_intervals"] = intervals
                entry["stem_interval_pm"] = self.pm(intervals[0])
            entry["stem_positions"] = [
                round(positions[i] + stem_centre_n, 1)
                for i, c in enumerate(text) if c == "n"]
            out["strings"][text] = entry
        # derived spacing rhythm summary
        def sb(ch):
            g = self.geom(ch)
            name = self.gname(ch)
            adv, lsb = self.hmtx[name]
            rsb = adv - lsb - (g.bounds[2] - g.bounds[0])
            return lsb, rsb, adv
        ln, rn, an = sb("n")
        lo, ro, ao = sb("o")
        out["summary"] = {
            "n_advance": an, "o_advance": ao,
            "n_lsb": ln, "n_rsb": round(rn, 1),
            "o_lsb": lo, "o_rsb": round(ro, 1),
            "nn_stem_interval": an,
            "nn_stem_interval_pm": self.pm(an),
            "nn_ink_gap": round(rn + ln, 1),
            "no_ink_gap": round(rn + lo, 1),
            "on_ink_gap": round(ro + ln, 1),
            "oo_ink_gap": round(ro + lo, 1),
            "no_over_nn_gap": round((rn + lo) / (rn + ln), 4),
            "oo_over_nn_gap": round((ro + lo) / (rn + ln), 4),
            "n_sidebearing_over_stem": round(
                ln / (runs_n[0][1] - runs_n[0][0]), 4),
        }
        return out

    # -- 8. kerning --------------------------------------------------------
    def kerning(self) -> Dict:
        out = {"has_GPOS": "GPOS" in self.font, "has_kern_table":
               "kern" in self.font, "pairs": {}}
        nonzero = 0
        for pair in KERN_PAIRS:
            with_kern = self.shape(pair, {"kern": True})
            without = self.shape(pair, {"kern": False})
            adv_with = sum(s["x_advance"] for s in with_kern)
            adv_without = sum(s["x_advance"] for s in without)
            delta = adv_with - adv_without
            if delta:
                nonzero += 1
            out["pairs"][pair] = {
                "advance_with_kern": adv_with,
                "advance_without_kern": adv_without,
                "kern": delta,
                "kern_pm": self.pm(delta),
            }
        out["nonzero_pairs"] = nonzero
        out["total_pairs"] = len(KERN_PAIRS)
        vals = [v["kern"] for v in out["pairs"].values() if v["kern"]]
        out["mean_nonzero_kern"] = round(float(np.mean(vals)), 1) if vals else 0
        out["mean_nonzero_kern_pm"] = self.pm(out["mean_nonzero_kern"]) \
            if vals else 0
        return out

    # -- 9. verification ---------------------------------------------------
    def verification(self, profile: Dict) -> Dict:
        checks = []

        def add(name, a_label, a, b_label, b, tol_units=None, tol_frac=None):
            delta = None if (a is None or b is None) else round(a - b, 2)
            rel = (None if (delta is None or not b) else
                   round(abs(delta) / abs(b), 5))
            ok = True
            if delta is not None:
                if tol_units is not None:
                    ok = abs(delta) <= tol_units
                if tol_frac is not None:
                    ok = ok and (rel is not None and rel <= tol_frac)
            checks.append({
                "check": name, "method_a": a_label, "value_a": a,
                "method_b": b_label, "value_b": b, "delta": delta,
                "relative_delta": rel, "within_tolerance": bool(ok),
            })

        mg = profile["global_metrics"]["measured"]
        tg = profile["global_metrics"]["tables"]
        upem = self.upem

        # 1. x-height: OS/2 vs measured bbox of 'x'
        add("x_height", "OS/2.sxHeight", tg["os2_sxHeight"],
            "bbox yMax of 'x'", mg["x_height_x_glyph"], tol_units=upem * 0.01)
        # 2. cap height: OS/2 vs measured bbox of 'H'
        add("cap_height", "OS/2.sCapHeight", tg["os2_sCapHeight"],
            "bbox yMax of 'H'", mg["cap_height_H_glyph"], tol_units=upem * 0.01)
        # 3. stem of n: outline scanline vs FreeType raster scanline
        st = profile["stems"]
        add("n_stem_width", "outline scanline",
            st["per_glyph"]["n"]["stem"], "raster scanline",
            st.get("raster_check_n", {}).get("stem"), tol_frac=0.02)
        # 4. advance of n: hmtx vs harfbuzz shaping
        hb_adv = profile["spacing_rhythm"]["strings"]["nnnnnn"]["advances"][0]
        add("n_advance", "hmtx", profile["per_glyph"]["n"]["advance"],
            "harfbuzz shaping", hb_adv, tol_units=0)
        # 5. o counter width: inner contour bbox vs scanline gap
        co = profile["counters"]
        add("o_counter_width", "inner contour bbox", co.get("o_counter_width"),
            "scanline gap", co.get("o_counter_width_scanline"),
            tol_frac=0.01)
        # 6. o bbox from outline vs FreeType raster ink bbox
        go = self.geom("o")
        r = self.raster("o")
        rb = r.ink_bbox_units()
        if rb is not None and go.bounds is not None:
            add("o_bbox_width", "outline bounds",
                round(go.bounds[2] - go.bounds[0], 2), "raster ink bbox",
                round(rb[2] - rb[0], 2), tol_frac=0.02)
            add("o_bbox_height", "outline bounds",
                round(go.bounds[3] - go.bounds[1], 2), "raster ink bbox",
                round(rb[3] - rb[1], 2), tol_frac=0.02)
        # 7. n advance: hmtx vs sum of lsb + ink width + rsb
        pg = profile["per_glyph"]["n"]
        if pg["bbox"]:
            recomposed = pg["lsb"] + (pg["bbox"][2] - pg["bbox"][0]) + pg["rsb"]
            add("n_advance_decomposition", "hmtx advance", pg["advance"],
                "lsb + inkwidth + rsb", round(recomposed, 1), tol_units=0.5)
        # 8. lsb from hmtx vs measured xMin
        add("n_lsb", "hmtx lsb", pg["lsb"], "bbox xMin",
            pg["bbox"][0] if pg["bbox"] else None, tol_units=1.0)

        # 9. o side stroke: horizontal scanline vs perpendicular ring distance
        ro = profile["round_strokes"]["o"]
        add("o_side_stroke", "horizontal scanline at centre",
            ro.get("widest_h_cross_section"), "perpendicular ring distance",
            ro.get("perpendicular_thickness_max"), tol_frac=0.03)
        # 10. o top stroke: vertical scanline vs perpendicular ring distance
        add("o_top_stroke", "vertical scanline at centre",
            ro.get("deg_90_top"), "perpendicular ring distance",
            ro.get("perpendicular_thickness_min"), tol_frac=0.03)

        # sanity bounds
        xh = mg["x_height_x_glyph"]
        cap = mg["cap_height_H_glyph"]
        stem = st["stem_median"]
        over = profile["overshoot"]["mean_lowercase_top_overshoot"]
        contrast = ro.get("horizontal_to_vertical_ratio")
        bounds = []

        def bound(name, value, key):
            lo, hi = SANITY_BOUNDS[key]
            bounds.append({"metric": name, "value": round(value, 5),
                           "min": lo, "max": hi,
                           "in_range": bool(lo <= value <= hi)})

        bound("x_height / upem", xh / upem, "x_height_ratio")
        bound("cap_height / upem", cap / upem, "cap_height_ratio")
        bound("stem / upem", stem / upem, "stem_ratio")
        bound("mean overshoot / upem", over / upem, "overshoot_ratio")
        if contrast:
            bound("o horizontal:vertical stroke", contrast, "contrast_ratio")

        return {
            "cross_checks": checks,
            "all_cross_checks_within_tolerance": all(
                c["within_tolerance"] for c in checks),
            "sanity_bounds": bounds,
            "all_sanity_bounds_in_range": all(b["in_range"] for b in bounds),
        }

    # -- assembly ----------------------------------------------------------
    def build(self) -> Dict:
        name_tbl = self.font["name"]
        mg = self.measured_globals()
        tg = self.table_globals()
        profile: Dict = {
            "label": self.label,
            "file": os.path.basename(self.path),
            "path": os.path.relpath(self.path, REPO),
            "face_index": self.face_index,
            "family": name_tbl.getDebugName(1),
            "subfamily": name_tbl.getDebugName(2),
            "version": name_tbl.getDebugName(5),
            "outline_format": "CFF" if "CFF " in self.font else
                              ("CFF2" if "CFF2" in self.font else "glyf"),
            "n_glyphs": self.font["maxp"].numGlyphs,
        }
        profile["global_metrics"] = {
            "tables": tg,
            "measured": {k: (round(v, 1) if isinstance(v, float) else v)
                         for k, v in mg.items()
                         if not isinstance(v, dict)},
            "measured_detail": {k: v for k, v in mg.items()
                                if isinstance(v, dict)},
            "ratios": {
                "x_height_over_upem": round(mg["x_height_x_glyph"] / self.upem, 5),
                "cap_height_over_upem": round(
                    mg["cap_height_H_glyph"] / self.upem, 5),
                "x_height_over_cap_height": round(
                    mg["x_height_x_glyph"] / mg["cap_height_H_glyph"], 5),
                "ascender_over_upem": round(
                    mg["ascender_max_lowercase"] / self.upem, 5),
                "descender_over_upem": round(
                    mg["descender_min_lowercase"] / self.upem, 5),
            },
            "table_vs_measured_delta": {
                "x_height": (None if tg["os2_sxHeight"] is None else
                             round(tg["os2_sxHeight"] - mg["x_height_x_glyph"], 1)),
                "cap_height": (None if tg["os2_sCapHeight"] is None else
                               round(tg["os2_sCapHeight"] -
                                     mg["cap_height_H_glyph"], 1)),
                "ascender_typo_vs_h": round(
                    tg["os2_sTypoAscender"] - mg["ascender_h_glyph"], 1),
                "descender_typo_vs_p": round(
                    tg["os2_sTypoDescender"] - mg["descender_p_glyph"], 1),
            },
        }
        profile["overshoot"] = self.overshoot()
        profile["stems"] = self.stem_widths()
        profile["horizontal_bars"] = self.horizontal_bars()
        profile["round_strokes"] = {
            "o": self.round_stroke_thickness("o"),
            "O": self.round_stroke_thickness("O"),
        }
        profile["round_vs_straight"] = self.round_vs_straight()
        profile["per_glyph"] = self.per_glyph()
        profile["counters"] = self.counters()
        profile["junction_darkness"] = self.junction_darkness()
        profile["spacing_rhythm"] = self.spacing_rhythm()
        profile["kerning"] = self.kerning()
        profile["verification"] = self.verification(profile)
        profile["warnings"] = self.warnings
        return profile


def naive_junction_ratio(upem: int, x_height: float, stem: float,
                         counter_width: float, ppem_x_height: int = 512
                         ) -> Dict:
    """Junction darkness of a *naive* synthetic n, as an interpretation anchor.

    The naive shape is the plain union a generator produces without any
    junction work: two full-height rectangular stems (flat tops at the
    x-height) plus a constant-width semicircular arch of the same weight as
    the stem, overlaid so the inside of the joint stays a filled sharp corner.
    Measured with exactly the same window probe as the real fonts, so the two
    numbers are directly comparable.
    """
    width = 2 * stem + counter_width
    r_out = width / 2.0
    r_in = r_out - stem
    spring = x_height - r_out          # height where the arch leaves the stems
    counter_top = spring + r_in
    scale = ppem_x_height / x_height    # pixels per font unit
    ox, oy = int(round(0.6 * ppem_x_height)), int(round(1.6 * ppem_x_height))
    img = Image.new("L", (int(width * scale) + 2 * ox, oy + ox), 0)
    d = ImageDraw.Draw(img)

    def px(x, y):
        return (ox + x * scale, oy - y * scale)

    cx, cy = width / 2.0, spring
    d.pieslice([*px(cx - r_out, cy + r_out), *px(cx + r_out, cy - r_out)],
               180, 360, fill=255)
    d.pieslice([*px(cx - r_in, cy + r_in), *px(cx + r_in, cy - r_in)],
               180, 360, fill=0)
    d.rectangle([*px(0, x_height), *px(stem, 0)], fill=255)
    d.rectangle([*px(width - stem, x_height), *px(width, 0)], fill=255)
    arr = np.asarray(img, dtype=np.float32) / 255.0

    def coverage(x, y, half):
        x0 = int(round(ox + (x - half) * scale))
        x1 = int(round(ox + (x + half) * scale))
        y0 = int(round(oy - (y + half) * scale))
        y1 = int(round(oy - (y - half) * scale))
        return float(arr[max(0, y0):y1, max(0, x0):x1].mean())

    half = 0.75 * stem
    counter_top = x_height - stem  # inner ring apex of a constant-width arch
    junction = coverage(stem, counter_top, half)
    plain = coverage(stem / 2.0, x_height * 0.5, half)
    return {
        "description": "two rectangular stems + constant-width semicircular "
                       "arch, sharp inner corner",
        "stem": round(stem, 1),
        "counter_width": round(counter_width, 1),
        "counter_top": round(counter_top, 1),
        "arch_thickness_at_apex": round(stem, 1),
        "junction_coverage": round(junction, 4),
        "stem_coverage": round(plain, 4),
        "ratio": round(junction / plain, 4) if plain else None,
    }


def _resample_closed(contour: Contour, n: int) -> List[Point]:
    """Resample a closed polygon to ``n`` evenly spaced points."""
    pts = list(contour)
    if pts[0] != pts[-1]:
        pts.append(pts[0])
    seg_len = []
    total = 0.0
    for i in range(len(pts) - 1):
        d = math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
        seg_len.append(d)
        total += d
    out: List[Point] = []
    step = total / n
    target = 0.0
    i = 0
    acc = 0.0
    for _ in range(n):
        while i < len(seg_len) and acc + seg_len[i] < target:
            acc += seg_len[i]
            i += 1
        if i >= len(seg_len):
            out.append(pts[-1])
            continue
        t = 0.0 if seg_len[i] == 0 else (target - acc) / seg_len[i]
        out.append((pts[i][0] + t * (pts[i + 1][0] - pts[i][0]),
                    pts[i][1] + t * (pts[i + 1][1] - pts[i][1])))
        target += step
    return out


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def references() -> List[Dict]:
    """The faces to profile: the FIT SET, by ROLE.

    Whatever the selection rule returns for the replication subset.  Every
    profile is filed under the ROLE rather than the face, so nothing
    downstream has to know which face it read.
    """
    sys.path.insert(0, os.path.join(REPO, "tools"))
    sys.path.insert(0, os.path.join(REPO, "src"))
    import replication                                   # noqa: E402

    return [{"slug": role, "path": path, "label": role,
             "family": family, "subfamily": "Regular"}
            for role, path, _klass, family in replication.roles()]


def measure_all(refs_dir: str, out_dir: str,
                ppem_x_height: int = 512) -> Dict[str, Dict]:
    os.makedirs(out_dir, exist_ok=True)
    results = {}
    for ref in references():
        path = ref["path"]
        if not os.path.exists(path):
            print(f"! missing {path}", file=sys.stderr)
            continue
        print(f"measuring {ref['label']} ...", flush=True)
        prof = FontProfile(path, ref["label"], ref["family"], ref["subfamily"],
                           ppem_x_height=ppem_x_height).build()
        out_path = os.path.join(out_dir, f"{ref['slug']}.json")
        with open(out_path, "w") as fh:
            json.dump(prof, fh, indent=2, sort_keys=False)
        print(f"  -> {out_path}")
        results[ref["slug"]] = prof
    return results


def main(argv: Optional[Sequence[str]] = None) -> int:
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--refs-dir", default=os.path.join(here, "refs"))
    ap.add_argument("--out-dir", default=os.path.join(here, "refs", "metrics"))
    ap.add_argument("--ppem-x_height", type=int, default=512,
                    help="x-height in pixels for the raster probes")
    args = ap.parse_args(argv)
    results = measure_all(args.refs_dir, args.out_dir, args.ppem_x_height)
    for slug, prof in results.items():
        v = prof["verification"]
        print(f"{slug}: cross-checks ok="
              f"{v['all_cross_checks_within_tolerance']} "
              f"sanity ok={v['all_sanity_bounds_in_range']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
