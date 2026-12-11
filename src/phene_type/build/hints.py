"""Font-level hints: the CFF private dictionary's zones and stems (ARCHITECTURE §9).

A rasteriser that honours hints aligns the tops and bottoms of letters to
**alignment zones** and draws a stem near a **standard stem** width at that
width.  Both live in the CFF private dictionary and move no outline: this
module reads the font being built and writes down what it finds.  Per-glyph
stem hints are not written (``docs/PLAN.md``, "The font file").

**Alignment zones (2026-12-11).**  A zone is the pair (flat edge, overshoot
edge) at a metric line the font draws to.  The lines are the genome's own --
the baseline, ``metrics.x_height``, ``metrics.cap_height``,
``metrics.ascender`` and ``metrics.descender`` -- because they are the edges
of every glyph's frame, and the overshoot is the genome's
``metrics.overshoot``, the one distance every renderer carries a round
extreme past its line (ARCHITECTURE §4).  The flat edge is the line; the
overshoot edge lies one overshoot beyond it, above a top line (x-height, cap
height, ascender) and below a bottom line (baseline, descender).  Figures
stand on the cap frame, so the figure height is the cap height and its zone
is the cap height's.  A zone is written only when the built ink reaches it:
at least one glyph's top (for a top line) or bottom (for a bottom line), as
the charstrings store it, lies inside the zone, ends included.

* Two zones closer than ``2 × BlueFuzz + 1`` units (overlapping, or touching
  under the zero fuzz written here) are merged into one zone spanning both.
* The baseline zone opens ``BlueValues`` and the top zones follow in
  ascending order; ``OtherBlues`` holds the bottom zones below the baseline
  (the descender).  With no baseline zone no ``BlueValues`` are written,
  because the first pair must be the baseline's.
* ``BlueFuzz`` is 0: the zones are exact, so nothing needs widening.
* ``BlueScale`` is the format's default, 0.039625, while the tallest zone
  times it stays under 1; past that it is the largest multiple of 1e-6 under
  ``1 / tallest``.
* ``BlueShift`` is the format's default, 7, written explicitly: above the
  ``BlueScale`` size a round extreme 7 units or more past its flat edge is
  drawn overshooting, and every shipped overshoot (10 and 11 units) is.

**Standard stems (2026-12-11).**  Read off the built ink, because the stroke
a renderer draws is not always the genome's stem weight (a broad nib's, a
monoline's, an inline's two halves):

* a **vertical** stem is the median width of the ink runs a horizontal line
  crosses at a quarter of the glyph's frame height -- above a slab's serifs,
  below an H's bar: the ``l`` at a quarter of the x-height for the lowercase,
  the ``H`` at a quarter of the cap height for the capitals (not the ``I``,
  whose stem its own width dial can narrow: 115 units against a stem weight
  of 126 on ``neutral-grotesque`` at 1.4 times its weights, read
  2026-12-11);
* a **horizontal** stem is the mean height of the bottom and top ink runs a
  vertical line crosses at the centre of the glyph's ink: the ``z``'s arms for
  the lowercase, the ``E``'s for the capitals.

``StdVW`` is the lowercase vertical stem and ``StdHW`` the lowercase
horizontal one; ``StemSnapV`` and ``StemSnapH`` hold the distinct lowercase
and capital readings in ascending order.  Each is rounded to a whole unit,
and each entry is left out when its lowercase glyph is not in the build.
"""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from typing import Mapping, Sequence

from fontTools.misc.bezierTools import (calcCubicBounds, solveCubic,
                                        solveQuadratic)

from phene_type.model.description import Genome
from phene_type.render.base import Contour

__all__ = [
    "BLUE_FUZZ",
    "BLUE_SHIFT",
    "DEFAULT_BLUE_SCALE",
    "HORIZONTAL_STEMS",
    "MAX_BLUE_VALUES",
    "MAX_OTHER_BLUES",
    "VERTICAL_STEMS",
    "Zone",
    "alignment_zones",
    "blue_scale",
    "ink_extremes",
    "private_dict",
    "runs",
    "standard_stems",
]

#: Zones are exact; nothing widens them.
BLUE_FUZZ = 0
#: The format's default, written explicitly (see the module docstring).
BLUE_SHIFT = 7
#: The format's default ``BlueScale``.
DEFAULT_BLUE_SCALE = 0.039625
#: Pairs the format allows in ``BlueValues`` and ``OtherBlues``.
MAX_BLUE_VALUES = 7
MAX_OTHER_BLUES = 5

#: The metric lines a zone sits on: (genome metric, side).  ``baseline`` is
#: the frame's 0.
LINES = (("descender", "bottom"), ("baseline", "bottom"),
         ("x_height", "top"), ("cap_height", "top"), ("ascender", "top"))
#: (glyph, the metric a quarter of whose height its stem is read at),
#: lowercase first.
VERTICAL_STEMS = (("l", "x_height"), ("H", "cap_height"))
#: Glyphs whose bottom and top arms are read, lowercase first.
HORIZONTAL_STEMS = ("z", "E")


def _round(value: float) -> int:
    return int(math.floor(value + 0.5) if value >= 0 else math.ceil(value - 0.5))


@dataclass(frozen=True)
class Zone:
    """One alignment zone, ``bottom <= top``, in font units."""

    bottom: int
    top: int
    side: str                   # "bottom" or "top"
    lines: tuple[str, ...]      # the metric lines it holds

    @property
    def height(self) -> int:
        return self.top - self.bottom

    def holds(self, value: int) -> bool:
        return self.bottom <= value <= self.top


def ink_extremes(outlines: Mapping[str, Sequence[Contour]]
                 ) -> dict[str, tuple[int, int]]:
    """Each inked glyph's ``(bottom, top)``, rounded as the charstrings are."""
    out: dict[str, tuple[int, int]] = {}
    for name, contours in outlines.items():
        lows: list[float] = []
        highs: list[float] = []
        for contour in contours:
            for cubic in contour:
                _, low, _, high = calcCubicBounds(*cubic)
                lows.append(low)
                highs.append(high)
        if lows:
            out[name] = (_round(min(lows)), _round(max(highs)))
    return out


def alignment_zones(genome: Genome, extremes: Mapping[str, tuple[int, int]]
                    ) -> tuple[tuple[Zone, ...], tuple[Zone, ...]]:
    """``(BlueValues zones, OtherBlues zones)`` under the module's rule."""
    overshoot = max(0, _round(float(genome.metrics["overshoot"])))
    candidates: list[Zone] = []
    for metric, side in LINES:
        line = 0 if metric == "baseline" else _round(float(genome.metrics[metric]))
        if side == "top":
            zone = Zone(line, line + overshoot, side, (metric,))
            reached = any(zone.holds(top) for _, top in extremes.values())
        else:
            zone = Zone(line - overshoot, line, side, (metric,))
            reached = any(zone.holds(bottom) for bottom, _ in extremes.values())
        if reached:
            candidates.append(zone)
    candidates.sort(key=lambda zone: (zone.bottom, zone.top))
    merged: list[Zone] = []
    for zone in candidates:
        if merged and zone.bottom - merged[-1].top < 2 * BLUE_FUZZ + 1:
            last = merged.pop()
            side = "bottom" if "bottom" in (last.side, zone.side) else "top"
            zone = Zone(min(last.bottom, zone.bottom), max(last.top, zone.top),
                        side, last.lines + zone.lines)
        merged.append(zone)
    base = [zone for zone in merged if "baseline" in zone.lines]
    if not base:
        blues: tuple[Zone, ...] = ()
    else:
        blues = tuple(base) + tuple(zone for zone in merged
                                    if zone.bottom > base[0].top)
    others = tuple(zone for zone in merged
                   if zone.top < (base[0].bottom if base else 0)
                   and zone.side == "bottom")
    return blues, others


def blue_scale(zones: Sequence[Zone]) -> float:
    """The format's default unless the tallest zone needs a smaller one."""
    tallest = max((zone.height for zone in zones), default=0)
    if tallest * DEFAULT_BLUE_SCALE < 1:
        return DEFAULT_BLUE_SCALE
    return (math.ceil(1e6 / tallest) - 1) / 1e6


def runs(contours: Sequence[Contour], value: float, axis: int
         ) -> list[tuple[float, float]]:
    """The ink runs a line crosses, as ``(start, end)`` along the line.

    ``axis`` 1 reads the horizontal line ``y = value`` (runs along x); ``axis``
    0 the vertical line ``x = value`` (runs along y).  The outline is a
    cleaned union (ARCHITECTURE §8), so crossings pair up in order.
    """
    other = 1 - axis
    hits: list[float] = []
    for contour in contours:
        for cubic in contour:
            a0, a1, a2, a3 = (point[axis] for point in cubic)
            if min(a0, a1, a2, a3) > value or max(a0, a1, a2, a3) < value:
                continue
            a = -a0 + 3 * a1 - 3 * a2 + a3
            b = 3 * a0 - 6 * a1 + 3 * a2
            c = -3 * a0 + 3 * a1
            d = a0 - value
            if abs(a) > 1e-12:
                roots = solveCubic(a, b, c, d)
            elif abs(b) > 1e-12:
                roots = solveQuadratic(b, c, d)
            elif abs(c) > 1e-12:
                roots = [-d / c]
            else:
                roots = []
            for t in roots:
                if -1e-9 <= t < 1 - 1e-9:
                    u = 1 - t
                    hits.append(u ** 3 * cubic[0][other]
                                + 3 * u * u * t * cubic[1][other]
                                + 3 * u * t * t * cubic[2][other]
                                + t ** 3 * cubic[3][other])
    hits.sort()
    return [(hits[i], hits[i + 1]) for i in range(0, len(hits) - 1, 2)]


def _vertical_stem(contours: Sequence[Contour], height: float) -> float | None:
    widths = [end - start for start, end in runs(contours, height / 4, 1)]
    return statistics.median(widths) if widths else None


def _horizontal_stem(contours: Sequence[Contour]) -> float | None:
    xs = [point[0] for contour in contours for cubic in contour
          for point in cubic]
    if not xs:
        return None
    found = runs(contours, (min(xs) + max(xs)) / 2, 0)
    if len(found) < 2:
        return None
    return ((found[0][1] - found[0][0]) + (found[-1][1] - found[-1][0])) / 2


def standard_stems(genome: Genome, outlines: Mapping[str, Sequence[Contour]]
                   ) -> dict[str, object]:
    """``StdVW``, ``StdHW``, ``StemSnapV``, ``StemSnapH`` read off the ink."""
    out: dict[str, object] = {}
    vertical = [None if name not in outlines else
                _vertical_stem(outlines[name], float(genome.metrics[metric]))
                for name, metric in VERTICAL_STEMS]
    horizontal = [None if name not in outlines else
                  _horizontal_stem(outlines[name])
                  for name in HORIZONTAL_STEMS]
    for std, snap, readings in (("StdVW", "StemSnapV", vertical),
                                ("StdHW", "StemSnapH", horizontal)):
        if readings[0] is None:
            continue
        out[std] = _round(readings[0])
        out[snap] = sorted({_round(value) for value in readings
                            if value is not None})
    return out


def private_dict(genome: Genome, outlines: Mapping[str, Sequence[Contour]]
                 ) -> dict[str, object]:
    """The private dictionary's hint entries for the font being built."""
    blues, others = alignment_zones(genome, ink_extremes(outlines))
    out: dict[str, object] = {}
    if blues:
        out["BlueValues"] = [edge for zone in blues
                             for edge in (zone.bottom, zone.top)]
    if others:
        out["OtherBlues"] = [edge for zone in others
                             for edge in (zone.bottom, zone.top)]
    if blues or others:
        out["BlueScale"] = blue_scale(blues + others)
        out["BlueShift"] = BLUE_SHIFT
        out["BlueFuzz"] = BLUE_FUZZ
    out.update(standard_stems(genome, outlines))
    return out
