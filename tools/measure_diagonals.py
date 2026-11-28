#!/usr/bin/env python3
"""Measure perpendicular stroke thickness of *straight* strokes in the references.

``refdata/metrics/*.json`` records vertical stems, horizontal bars and round
strokes but no diagonals, and ARCHITECTURE §7.1's
``contrast + (1 - contrast) * |sin θ| ** p`` law has to be fitted to
something.  This script produces the calibration points.

Method (outline stack only — the same flattening/winding scanline machinery
``tools/measure_refs.py`` uses):

1. take scanlines across a clean band of the glyph (no junction, no terminal,
   no curve).  Steep strokes are cut by *horizontal* scanlines (``axis="h"``),
   shallow/horizontal strokes by *vertical* ones (``axis="v"``);
2. pick the wanted ink run at the middle of the band by index from the left
   (bottom for ``axis="v"``) and then *track that run outwards by overlap*, so
   the measurement survives a run count that changes elsewhere in the band;
3. least-squares each edge's position against the scanline coordinate to get
   the two edge slopes; average them for the stroke direction θ (degrees from
   horizontal);
4. perpendicular thickness = run length × |sin θ| (``axis="h"``) or × |cos θ|
   (``axis="v"``).

Thickness is reported over *two* references, because they are not the same
number: ``over_stem`` is over the lowercase stem (``n``), which is what the
committed calibration table in ``src/phene_type/model/weight.py`` uses, and
``over_local`` is over the stem of the stroke's own band — lowercase ``n`` for
lowercase, ``H``/``I`` for caps, ``1``/``4`` for digits.  Caps stems measured
5-12% heavier than lowercase stems in every reference this was run over, so a
caps diagonal compared against the lowercase stem is inflated by that much.

Every stroke is gated before it is reported (:func:`_measure_probe`):

* enough scanlines tracked, over enough of the requested band;
* both edges straight — max residual from the fitted line under
  :data:`LINEARITY_TOL` font units, after trimming at most :data:`MAX_TRIM`
  scanlines off the band ends (this is what rejects a curved sweep);
* the two edges near enough to parallel — under :data:`PARALLEL_TOL` degrees
  (this is what rejects a wedge, e.g. the flag of ``1``).

and cross-checked against an independent measurement: a ray cast along the
stroke *normal* from the middle of the band, whose ink run length is the
perpendicular thickness without going through the ``sin θ`` identity at all.
``perp_check`` disagreeing with ``perpendicular`` means the stroke is not
parallel-sided and the single "thickness" number is an average, not a fact.

Run with no arguments to print the tables; ``--json`` adds the raw blob.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# ...and this checkout's own package, ahead of any installed copy: the manifest
# reader below is only as current as the tree the tool is being run against.
sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from measure_refs import GlyphGeometry, load_font  # noqa: E402

REFDATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "refdata")

def _drop_in_faces() -> Tuple[Tuple[str, str, str], ...]:
    """``((file, family selector for a collection, label), ...)``, from the manifest.

    The population's **drop-in** group: the faces a cloner supplies rather than
    fetches, which is the group this calibration was taken over.  Nothing here
    spells a face -- the manifest decides who is in the group and what each one
    is called, so a face joining or leaving it moves the table by itself.
    """
    from phene_type.model.population import manifest

    return tuple(
        (str(entry["drop_in_file"]), entry.get("drop_in_family") or None,
         str(entry.get("drop_in_name") or key).lower())
        for key, entry in sorted(manifest(REFDATA).items())
        if entry.get("drop_in_file"))


#: font file, family selector for a .ttc, label
FONTS = _drop_in_faces()

#: scanlines per band.
SAMPLES = 25
#: at least this many of them must track the run, over at least
#: ``MIN_SPAN_FRACTION`` of the requested band.
MIN_TRACKED = 11
MIN_SPAN_FRACTION = 0.55
#: max distance (font units) of an edge sample from its least-squares line
#: before the "edge" is called curved rather than straight.
LINEARITY_TOL = 4.0
#: max disagreement (degrees) between the two edge directions before the
#: stroke is called a wedge and its single thickness meaningless.
PARALLEL_TOL = 5.0
#: warn (but still report) above this edge disagreement.
PARALLEL_WARN = 1.5
#: at most this many scanlines may be trimmed off the band ends to find a
#: straight sub-band.  Junction/terminal contamination is a few scanlines; a
#: stroke that needs more than this trimmed is curved, not contaminated.
MAX_TRIM = 4
#: a tracked run may not grow by more than this factor in one step; a bigger
#: jump is a junction merge, not the same stroke.
MERGE_GUARD = 1.6

EPS = 1e-9


@dataclass(frozen=True)
class Probe:
    """One stroke to measure.

    ``band`` is (low, high) as a fraction of ``ref``:

    * ``"x"``    — x-height, band along y, horizontal scanlines;
    * ``"cap"``  — cap height, band along y, horizontal scanlines;
    * ``"bbox"`` — the glyph's own bounding box on the scanline-normal axis.

    ``index`` selects the ink run at the middle of the band, counted from the
    left (``axis="h"``) or from the bottom (``axis="v"``).  It is a *starting*
    pick only: the run is then tracked by overlap, so the count may change.
    """

    char: str
    limb: str
    band: Tuple[float, float]
    index: int
    ref: str = "x"
    axis: str = "h"
    group: str = "lower"


#: Bands avoid junctions, terminals and curves.  These are measurement setup —
#: *where* to put the calipers — not thickness values; every number reported
#: comes off the outline.
PROBES: Tuple[Probe, ...] = (
    # ---- lowercase diagonals (the original calibration set) --------------
    Probe("v", "left", (0.30, 0.85), 0, "x", "h", "lower"),
    Probe("v", "right", (0.30, 0.85), 1, "x", "h", "lower"),
    Probe("w", "limb1", (0.32, 0.76), 0, "x", "h", "lower"),
    Probe("w", "limb2", (0.32, 0.76), 1, "x", "h", "lower"),
    Probe("w", "limb3", (0.32, 0.76), 2, "x", "h", "lower"),
    Probe("w", "limb4", (0.32, 0.76), 3, "x", "h", "lower"),
    Probe("x", "up-left", (0.72, 0.95), 0, "x", "h", "lower"),
    Probe("x", "up-right", (0.72, 0.95), 1, "x", "h", "lower"),
    Probe("y", "left", (0.30, 0.85), 0, "x", "h", "lower"),
    Probe("y", "right", (0.30, 0.85), 1, "x", "h", "lower"),
    Probe("z", "diagonal", (0.20, 0.82), 0, "x", "h", "lower"),
    Probe("k", "arm", (0.62, 0.95), 1, "x", "h", "lower"),
    Probe("k", "leg", (0.08, 0.36), 1, "x", "h", "lower"),
    # ---- uppercase diagonals --------------------------------------------
    Probe("A", "left", (0.44, 0.76), 0, "cap", "h", "upper"),
    Probe("A", "right", (0.44, 0.76), 1, "cap", "h", "upper"),
    Probe("K", "arm", (0.60, 0.93), 1, "cap", "h", "upper"),
    Probe("K", "leg", (0.06, 0.36), 1, "cap", "h", "upper"),
    Probe("M", "diag1", (0.28, 0.72), 1, "cap", "h", "upper"),
    Probe("M", "diag2", (0.28, 0.72), 2, "cap", "h", "upper"),
    Probe("N", "diagonal", (0.30, 0.72), 1, "cap", "h", "upper"),
    Probe("V", "left", (0.25, 0.85), 0, "cap", "h", "upper"),
    Probe("V", "right", (0.25, 0.85), 1, "cap", "h", "upper"),
    Probe("W", "limb1", (0.28, 0.78), 0, "cap", "h", "upper"),
    Probe("W", "limb2", (0.28, 0.78), 1, "cap", "h", "upper"),
    Probe("W", "limb3", (0.28, 0.78), 2, "cap", "h", "upper"),
    Probe("W", "limb4", (0.28, 0.78), 3, "cap", "h", "upper"),
    Probe("X", "up-left", (0.62, 0.95), 0, "cap", "h", "upper"),
    Probe("X", "up-right", (0.62, 0.95), 1, "cap", "h", "upper"),
    Probe("Y", "up-left", (0.62, 0.95), 0, "cap", "h", "upper"),
    Probe("Y", "up-right", (0.62, 0.95), 1, "cap", "h", "upper"),
    Probe("Z", "diagonal", (0.18, 0.80), 0, "cap", "h", "upper"),
    # ---- digit limbs -----------------------------------------------------
    Probe("4", "diagonal", (0.46, 0.78), 0, "cap", "h", "digit"),
    Probe("7", "diagonal", (0.10, 0.75), 0, "cap", "h", "digit"),
    Probe("1", "flag", (0.66, 0.82), 0, "cap", "h", "digit"),
    Probe("2", "sweep", (0.22, 0.48), 0, "cap", "h", "digit"),
    # ---- horizontals: the theta = 0 anchors of the same law -------------
    Probe("e", "bar", (0.34, 0.62), 1, "bbox", "v", "horiz"),
    Probe("t", "bar", (0.04, 0.26), 0, "bbox", "v", "horiz"),
    Probe("f", "bar", (0.06, 0.24), 0, "bbox", "v", "horiz"),
    Probe("H", "crossbar", (0.30, 0.70), 0, "bbox", "v", "horiz"),
    Probe("E", "arm-mid", (0.30, 0.85), 1, "bbox", "v", "horiz"),
    Probe("F", "arm-mid", (0.32, 0.85), 0, "bbox", "v", "horiz"),
    Probe("T", "bar", (0.10, 0.40), 0, "bbox", "v", "horiz"),
    Probe("L", "foot", (0.35, 0.88), 0, "bbox", "v", "horiz"),
    Probe("A", "crossbar", (0.42, 0.60), 0, "bbox", "v", "horiz"),
)


# --------------------------------------------------------------------------
# geometry helpers
# --------------------------------------------------------------------------

def _fit_line(ts, vs):
    """Least-squares ``v = a * t + b``; returns (slope, intercept)."""
    n = len(ts)
    mean_t = sum(ts) / n
    mean_v = sum(vs) / n
    num = sum((t - mean_t) * (v - mean_v) for t, v in zip(ts, vs))
    den = sum((t - mean_t) ** 2 for t in ts)
    slope = num / den if den else 0.0
    return slope, mean_v - slope * mean_t


def _max_residual(ts, vs, slope, intercept):
    return max(abs(v - (slope * t + intercept)) for t, v in zip(ts, vs))


def _line_runs(contours, origin, direction):
    """Ink intervals (in the parameter of ``direction``) along an arbitrary line.

    Generalises :meth:`GlyphGeometry._runs` off the axes so the perpendicular
    cross-check can be taken along the stroke normal.  Nonzero winding, same as
    a real rasteriser.
    """
    ox, oy = origin
    dx, dy = direction
    nx, ny = -dy, dx                      # line normal; signed distance basis
    crossings: List[Tuple[float, int]] = []
    for contour in contours:
        n = len(contour)
        for i in range(n):
            ax, ay = contour[i]
            bx, by = contour[(i + 1) % n]
            sa = (ax - ox) * nx + (ay - oy) * ny
            sb = (bx - ox) * nx + (by - oy) * ny
            if sa == sb:
                continue
            if (sa <= 0.0 < sb) or (sb <= 0.0 < sa):
                u = sa / (sa - sb)
                px = ax + u * (bx - ax)
                py = ay + u * (by - ay)
                t = (px - ox) * dx + (py - oy) * dy
                crossings.append((t, 1 if sb > sa else -1))
    if not crossings:
        return []
    crossings.sort()
    runs = []
    wind = 0
    start = 0.0
    for t, step in crossings:
        prev = wind
        wind += step
        if prev == 0 and wind != 0:
            start = t
        elif prev != 0 and wind == 0:
            runs.append((start, t))
    return [r for r in runs if (r[1] - r[0]) > EPS]


def _runs_at(geom: GlyphGeometry, axis: str, coord: float):
    return geom.h_runs(coord) if axis == "h" else geom.v_runs(coord)


def _track(geom: GlyphGeometry, axis: str, coords: Sequence[float], index: int):
    """Follow one ink run outwards from the middle of the band.

    Returns ``(kept_coords, kept_runs)`` for the contiguous span around the
    middle scanline on which the run stays identifiable, or ``None``.
    """
    mid = len(coords) // 2
    runs_mid = _runs_at(geom, axis, coords[mid])
    if index >= len(runs_mid):
        return None
    found: Dict[int, Tuple[float, float]] = {mid: runs_mid[index]}
    for step in (-1, 1):
        cur = runs_mid[index]
        i = mid
        while True:
            i += step
            if i < 0 or i >= len(coords):
                break
            best = None
            best_ov = 0.0
            for run in _runs_at(geom, axis, coords[i]):
                ov = min(run[1], cur[1]) - max(run[0], cur[0])
                if ov > best_ov:
                    best_ov, best = ov, run
            if best is None:
                break
            w_cur = cur[1] - cur[0]
            w_new = best[1] - best[0]
            if best_ov < 0.35 * min(w_cur, w_new):
                break                      # jumped to a different stroke
            if w_new > MERGE_GUARD * w_cur:
                break                      # merged into a junction
            found[i] = best
            cur = best
    keys = sorted(found)
    return [coords[i] for i in keys], [found[i] for i in keys]


# --------------------------------------------------------------------------
# measurement
# --------------------------------------------------------------------------

def _measure_probe(geom: GlyphGeometry, probe: Probe, ref_lo: float,
                   ref_hi: float, stem: float):
    """Measure one probe; returns a dict with ``ok`` and either data or ``why``."""
    lo = ref_lo + (ref_hi - ref_lo) * probe.band[0]
    hi = ref_lo + (ref_hi - ref_lo) * probe.band[1]
    span = hi - lo
    coords = [lo + span * i / (SAMPLES - 1) for i in range(SAMPLES)]

    tracked = _track(geom, probe.axis, coords, probe.index)
    if tracked is None:
        return {"ok": False, "why": f"no run at index {probe.index} mid-band"}
    kept_coords, runs = tracked
    if len(kept_coords) < MIN_TRACKED:
        return {"ok": False,
                "why": f"only {len(kept_coords)}/{SAMPLES} scanlines tracked"}
    kept_span = kept_coords[-1] - kept_coords[0]
    if kept_span < MIN_SPAN_FRACTION * span:
        return {"ok": False,
                "why": f"tracked span {kept_span:.0f}u < "
                       f"{MIN_SPAN_FRACTION:.0%} of band {span:.0f}u"}

    # Trim contaminated band *ends* (junction flare, terminal) until both
    # edges are straight, but never past the minimum span: a stroke that is
    # curved all the way through cannot be trimmed into a straight one.
    trimmed = 0
    while True:
        lows = [r[0] for r in runs]
        highs = [r[1] for r in runs]
        s_lo, b_lo = _fit_line(kept_coords, lows)
        s_hi, b_hi = _fit_line(kept_coords, highs)
        per_sample = [max(abs(lo - (s_lo * c + b_lo)),
                          abs(hi - (s_hi * c + b_hi)))
                      for c, lo, hi in zip(kept_coords, lows, highs)]
        res = max(per_sample)
        if res <= LINEARITY_TOL:
            break
        if (trimmed >= MAX_TRIM
                or len(kept_coords) - 1 < MIN_TRACKED
                or (kept_coords[-2] - kept_coords[1]) < MIN_SPAN_FRACTION * span):
            return {"ok": False,
                    "why": f"edge not straight (max residual {res:.1f}u > "
                           f"{LINEARITY_TOL:.0f}u over {kept_span:.0f}u) — "
                           f"curved stroke"}
        drop = 0 if per_sample[0] >= per_sample[-1] else -1
        kept_coords.pop(drop)
        runs.pop(drop)
        trimmed += 1
    kept_span = kept_coords[-1] - kept_coords[0]
    widths = [r[1] - r[0] for r in runs]

    def _theta(slope):
        if probe.axis == "h":                       # slope is dx/dy
            return math.degrees(math.atan2(1.0, abs(slope)))
        return math.degrees(math.atan2(abs(slope), 1.0))   # slope is dy/dx

    th_lo, th_hi = _theta(s_lo), _theta(s_hi)
    skew = abs(th_lo - th_hi)
    if skew > PARALLEL_TOL:
        return {"ok": False,
                "why": f"edges not parallel ({th_lo:.1f}° vs {th_hi:.1f}°) — "
                       f"wedge, no single thickness"}

    slope = 0.5 * (s_lo + s_hi)
    theta = _theta(slope)
    width = sum(widths) / len(widths)
    sin_t = math.sin(math.radians(theta))
    cos_t = math.cos(math.radians(theta))
    thickness = width * (sin_t if probe.axis == "h" else cos_t)

    # -- independent cross-check: ray along the stroke normal --------------
    if probe.axis == "h":
        u = (slope, 1.0)
    else:
        u = (1.0, slope)
    norm = math.hypot(*u)
    u = (u[0] / norm, u[1] / norm)
    normal = (-u[1], u[0])
    mid = len(kept_coords) // 2
    c = kept_coords[mid]
    centre = ((runs[mid][0] + runs[mid][1]) / 2.0, c) if probe.axis == "h" \
        else (c, (runs[mid][0] + runs[mid][1]) / 2.0)
    perp_check = None
    for a, b in _line_runs(geom.contours, centre, normal):
        if a <= 0.0 <= b:
            perp_check = b - a
            break

    return {
        "ok": True,
        "theta_deg": round(theta, 2),
        "theta_edges": [round(th_lo, 2), round(th_hi, 2)],
        "edge_skew_deg": round(skew, 2),
        "run": round(width, 2),
        "run_min": round(min(widths), 2),
        "run_max": round(max(widths), 2),
        "perpendicular": round(thickness, 2),
        "perp_check": None if perp_check is None else round(perp_check, 2),
        "over_stem": round(thickness / stem, 4) if stem else None,
        "check_over_stem": (None if (perp_check is None or not stem)
                            else round(perp_check / stem, 4)),
        "scanlines": len(kept_coords),
        "band_used": [round(kept_coords[0], 1), round(kept_coords[-1], 1)],
        "band_trimmed": trimmed,
        "max_edge_residual": round(res, 2),
        "warn": (["edges skew %.1f°" % skew] if skew > PARALLEL_WARN else []),
    }


def measure(path, family, label):
    font, _index = load_font(os.path.join(REFDATA, path), family=family)
    upm = font["head"].unitsPerEm
    glyph_set = font.getGlyphSet()
    cmap = font.getBestCmap()
    os2 = font["OS/2"]
    x_height = getattr(os2, "sxHeight", 0) or GlyphGeometry(
        glyph_set, cmap[ord("x")]).bounds[3]
    cap_height = getattr(os2, "sCapHeight", 0) or GlyphGeometry(
        glyph_set, cmap[ord("H")]).bounds[3]

    def _stem(chars, height):
        widths = []
        for ch in chars:
            if ord(ch) not in cmap:
                continue
            runs = GlyphGeometry(glyph_set, cmap[ord(ch)]).h_runs(height)
            if runs:
                widths.append(min(b - a for a, b in runs))
        return min(widths) if widths else None

    stem = _stem("nlhi", 0.5 * x_height)               # lowercase reference
    stem_cap = _stem("HI", 0.20 * cap_height)          # caps reference
    stem_digit = _stem("14", 0.12 * cap_height)        # digit reference
    zone_stem = {"lower": stem, "upper": stem_cap, "digit": stem_digit}

    out = {"upm": upm, "x_height": x_height, "cap_height": cap_height,
           "stem": stem, "stem_cap": stem_cap, "stem_digit": stem_digit,
           "strokes": {}, "rejected": {}}
    for probe in PROBES:
        code = ord(probe.char)
        if code not in cmap:
            out["rejected"][f"{probe.char}.{probe.limb}"] = "glyph absent"
            continue
        geom = GlyphGeometry(glyph_set, cmap[code])
        if probe.ref == "x":
            ref_lo, ref_hi = 0.0, x_height
        elif probe.ref == "cap":
            ref_lo, ref_hi = 0.0, cap_height
        else:                                # own bbox, on the band axis
            bx0, by0, bx1, by1 = geom.bounds
            ref_lo, ref_hi = (bx0, bx1) if probe.axis == "v" else (by0, by1)
        if probe.group == "horiz":
            local = stem_cap if probe.char.isupper() else stem
        else:
            local = zone_stem.get(probe.group, stem)
        result = _measure_probe(geom, probe, ref_lo, ref_hi, stem)
        key = f"{probe.char}.{probe.limb}"
        if result["ok"]:
            result["group"] = probe.group
            result["stem_local"] = local
            result["over_local"] = (round(result["perpendicular"] / local, 4)
                                    if local else None)
            out["strokes"][key] = result
        else:
            out["rejected"][key] = result["why"]
    return out


# --------------------------------------------------------------------------
# reporting
# --------------------------------------------------------------------------

def _order():
    seen = []
    for probe in PROBES:
        key = f"{probe.char}.{probe.limb}"
        if key not in seen:
            seen.append((probe.group, key))
    return seen


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", action="store_true", help="also dump raw JSON")
    args = ap.parse_args()

    everything = {}
    for path, family, label in FONTS:
        full = os.path.join(REFDATA, path)
        if not os.path.exists(full):
            print(f"skip {label}: {full} absent", file=sys.stderr)
            continue
        everything[label] = measure(path, family, label)

    labels = list(everything)
    print("upm 2048.  stems: " + "   ".join(
        f"{l}: lc={everything[l]['stem']:.0f} cap={everything[l]['stem_cap']:.0f} "
        f"digit={everything[l]['stem_digit']:.0f}" for l in labels))
    print("cells: theta / thickness over LOWERCASE stem / [over the stroke's own "
          "band stem]")
    print()
    header = f"{'stroke':14}" + "".join(f"{l:>24}" for l in labels)
    last_group = None
    for group, key in _order():
        if group != last_group:
            print()
            print(f"--- {group} " + "-" * (len(header) - len(group) - 5))
            print(header)
            last_group = group
        cells = []
        for label in labels:
            entry = everything[label]["strokes"].get(key)
            if entry is None:
                cells.append("--")
            else:
                cells.append(f"{entry['theta_deg']:6.2f}d "
                             f"{entry['over_stem']:.3f}x "
                             f"[{entry['over_local']:.3f}]")
        print(f"{key:14}" + "".join(f"{c:>24}" for c in cells))

    print()
    print("rejected strokes (reason):")
    for label in labels:
        for key, why in sorted(everything[label]["rejected"].items()):
            print(f"  {label:10} {key:14} {why}")
    warned = [(l, k, e) for l in labels
              for k, e in everything[l]["strokes"].items() if e["warn"]]
    if warned:
        print()
        print("non-parallel-sided (thickness is a band average):")
        for label, key, entry in warned:
            print(f"  {label:10} {key:14} edges "
                  f"{entry['theta_edges'][0]:.2f}/{entry['theta_edges'][1]:.2f} deg, "
                  f"run {entry['run_min']:.0f}-{entry['run_max']:.0f}u")

    if args.json:
        print()
        print(json.dumps(everything, indent=1))


if __name__ == "__main__":
    main()
