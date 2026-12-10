"""How a slab serif's depth and reach change across its weight axis.

The serif renderer draws a slab's reach and its depth from dials read on the
population, which is drawn at one weight (every face's ``usWeightClass`` is
400 or 500).  How the two change as the stems thicken is not a population
question, and no ledger row can answer it: the ledger has no kind for a
reading over a few faces.  Four of the population's slab faces are fetched
as variable masters, and the manifest pins each at every hundred of its
weight axis (``refdata/fonts.yaml``, role ``weight-instance``).  This tool
reads them beside the population's own pinning at 400 and writes one
tracked table of aggregates: the census below, with no per-face reading
(per-face raw measurements are never published, BOUNDARIES §1; they are
printed).  The subset is the manifest's rule, not a choice: every
population slab face whose download is a variable master.

What is read, per weight
------------------------
On the lowercase l -- a lone stem with a foot slab on both sides and no
other stroke near it -- by scanlines through the outline in font units:

* ``stem``: the stem's ink run at half the x-height;
* ``wing``: the foot's run at 2% of the x-height past the stem's right
  flank -- the slab's reach;
* ``depth``: the highest scanline from the baseline at which the ink still
  covers the point halfway out along that wing -- how deep the slab stands
  into the stroke, plateau and bracket together, where the stroke's own
  flank does not interfere.

And on the H, the control: its left stem's run at a quarter of the cap
height, below the bar.

The fits
--------
Each reading is fitted across a face's weights as a power of its stem,
``reading = c * stem ** p`` (least squares on the logarithms), so ``p`` is
unit-free and the same in stems or font units: ``p = 1`` grows with the
stem, ``p = 0`` holds its length.

* ``depth_over_weight_exponent``: the slab's depth.
* ``reach_over_weight_exponent``: the foot's wing.
* ``control_cap_stem_exponent``: the H's stem over the l's -- a method
  control.  Both are stems of one weight axis, so the exponent must read
  1 within :data:`CONTROL_TOLERANCE`; a face that misses it reads none of
  its rows.

The census is the median over the faces that read, with its spread: the
table's two rows.

Usage::

    python tools/measure_slab_weight.py [--out refdata/wide/slab-weight.json]

A face whose files are not all on disk is recorded as missing and left out
of the census.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

REPO = Path(__file__).resolve().parents[1]
for _candidate in (REPO, REPO / "src"):  # the checkout, then its own package
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

from fontTools.pens.basePen import BasePen     # noqa: E402
from fontTools.ttLib import TTFont              # noqa: E402

#: Segments per curve when an outline is flattened for its scanlines: a
#: font-unit reading needs no finer.
CURVE_STEPS = 24
#: Where the l's stem is read, as a share of the x-height.
STEM_AT = 0.5
#: Where the H's stem is read, as a share of the cap height: below its bar
#: and above its foot slab.
CAP_STEM_AT = 0.25
#: Where the foot's wing is read, as a share of the x-height: inside every
#: slab's plateau.
FOOT_AT = 0.02
#: Scanline step, font units, when the depth is climbed.
DEPTH_STEP = 1.0
#: How far the control's exponent may stand off 1.
CONTROL_TOLERANCE = 0.1
#: The table's precision.
DIGITS = 4

Polys = List[List[Tuple[float, float]]]


class _Flatten(BasePen):
    """An outline as closed polygons, curves cut into straight runs."""

    def __init__(self, glyph_set) -> None:
        super().__init__(glyph_set)
        self.polys: Polys = []
        self._current: List[Tuple[float, float]] = []

    def _moveTo(self, p):
        self._current = [p]

    def _lineTo(self, p):
        self._current.append(p)

    def _curveToOne(self, a, b, c):
        x0, y0 = self._current[-1]
        for i in range(1, CURVE_STEPS + 1):
            t = i / CURVE_STEPS
            m = 1.0 - t
            self._current.append((
                m ** 3 * x0 + 3 * m * m * t * a[0] + 3 * m * t * t * b[0]
                + t ** 3 * c[0],
                m ** 3 * y0 + 3 * m * m * t * a[1] + 3 * m * t * t * b[1]
                + t ** 3 * c[1]))

    def _qCurveToOne(self, a, b):
        x0, y0 = self._current[-1]
        for i in range(1, CURVE_STEPS + 1):
            t = i / CURVE_STEPS
            m = 1.0 - t
            self._current.append((m * m * x0 + 2 * m * t * a[0] + t * t * b[0],
                                  m * m * y0 + 2 * m * t * a[1] + t * t * b[1]))

    def _closePath(self):
        if self._current:
            self.polys.append(self._current)
        self._current = []

    _endPath = _closePath


def _outline(font: TTFont, char: str) -> Polys:
    glyphs = font.getGlyphSet()
    pen = _Flatten(glyphs)
    glyphs[font.getBestCmap()[ord(char)]].draw(pen)
    return pen.polys


def _runs(polys: Polys, y: float) -> List[Tuple[float, float]]:
    """The ink runs a horizontal scanline at *y* crosses, nonzero winding."""
    crossings = []
    for poly in polys:
        n = len(poly)
        for i in range(n):
            (x0, y0), (x1, y1) = poly[i], poly[(i + 1) % n]
            if (y0 <= y < y1) or (y1 <= y < y0):
                x = x0 + (y - y0) * (x1 - x0) / (y1 - y0)
                crossings.append((x, 1 if y1 > y0 else -1))
    crossings.sort()
    out, winding, start = [], 0, 0.0
    for x, d in crossings:
        before = winding
        winding += d
        if before == 0 and winding != 0:
            start = x
        elif before != 0 and winding == 0:
            out.append((start, x))
    return out


def _covers(polys: Polys, x: float, y: float) -> bool:
    return any(a <= x <= b for a, b in _runs(polys, y))


def read_weight(path: Path) -> Dict[str, float]:
    """One file's readings, font units."""
    font = TTFont(path)
    os2 = font["OS/2"]
    x_height, cap_height = float(os2.sxHeight), float(os2.sCapHeight)
    l = _outline(font, "l")
    stem = _runs(l, STEM_AT * x_height)[0]
    foot = _runs(l, FOOT_AT * x_height)[0]
    wing = foot[1] - stem[1]
    probe = stem[1] + 0.5 * wing
    depth = 0.0
    while depth < x_height and _covers(l, probe, depth + DEPTH_STEP):
        depth += DEPTH_STEP
    h_stem = _runs(_outline(font, "H"), CAP_STEM_AT * cap_height)[0]
    return {
        "weight_class": int(os2.usWeightClass),
        "stem": round(stem[1] - stem[0], DIGITS),
        "wing": round(wing, DIGITS),
        "depth": round(depth, DIGITS),
        "cap_stem": round(h_stem[1] - h_stem[0], DIGITS),
    }


def power(xs: Sequence[float], ys: Sequence[float]) -> float:
    """The least-squares slope of ln(y) on ln(x)."""
    lx = [math.log(x) for x in xs]
    ly = [math.log(y) for y in ys]
    mx, my = statistics.fmean(lx), statistics.fmean(ly)
    den = sum((a - mx) ** 2 for a in lx)
    return sum((a - mx) * (b - my) for a, b in zip(lx, ly)) / den


def groups(refdata: Path) -> Dict[str, List[Tuple[int, Path]]]:
    """``{population face id: [(weight, path), ...]}`` from the manifest:
    each population face some weight instance names, at its own weight and
    at every instance's."""
    from phene_type.fonts import load_manifest

    manifest = load_manifest(refdata / "fonts.yaml")
    by_id = {entry.id: entry for entry in manifest}
    out: Dict[str, List[Tuple[int, Path]]] = {}
    for entry in manifest.weight_instances():
        face = by_id[str(entry.instance_of)]
        if face.id not in out:
            out[face.id] = [(int(face.weight), manifest.resolve(face))]
        out[face.id].append((int(entry.weight), manifest.resolve(entry)))
    return {face: sorted(rows) for face, rows in sorted(out.items())}


def _census(values: Sequence[float]) -> Optional[Dict[str, float]]:
    if not values:
        return None
    return {"median": round(statistics.median(values), DIGITS),
            "min": round(min(values), DIGITS),
            "max": round(max(values), DIGITS),
            "n": len(values)}


def measure(refdata: Path) -> dict:
    faces: Dict[str, dict] = {}
    missing: List[str] = []
    for face, rows in groups(refdata).items():
        if not all(path.is_file() for _, path in rows):
            missing.append(face)
            continue
        weights = {str(w): read_weight(path) for w, path in rows}
        stems = [r["stem"] for r in weights.values()]
        control = power(stems, [r["cap_stem"] for r in weights.values()])
        row = {"weights": weights,
               "control_cap_stem_exponent": round(control, DIGITS),
               "control_passes": abs(control - 1.0) <= CONTROL_TOLERANCE}
        if row["control_passes"]:
            row["depth_over_weight_exponent"] = round(
                power(stems, [r["depth"] for r in weights.values()]), DIGITS)
            row["reach_over_weight_exponent"] = round(
                power(stems, [r["wing"] for r in weights.values()]), DIGITS)
        faces[face] = row
    read = [row for row in faces.values() if row["control_passes"]]
    return {
        "per_face": faces,
        "method": ("lowercase l and H scanlines in font units across each "
                   "face's weight axis: stem at half the x-height, the foot's "
                   "wing at 2% of it past the stem's right flank, the depth "
                   "the highest scanline still covering half the wing; each "
                   "fitted as a power of the stem (least squares on the "
                   "logarithms), the H's stem a control that must read 1 "
                   f"within {CONTROL_TOLERANCE}"),
        "faces": len(faces),
        "control_failed": sum(not row["control_passes"]
                              for row in faces.values()),
        "census": {
            key: _census([row[key] for row in read])
            for key in ("depth_over_weight_exponent",
                        "reach_over_weight_exponent")
        },
        "missing": missing,
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--refdata", type=Path, default=REPO / "refdata")
    parser.add_argument("--out", type=Path,
                        default=REPO / "refdata" / "wide" / "slab-weight.json")
    args = parser.parse_args(argv)
    result = measure(args.refdata)
    # per-face readings are printed and never written: a tracked table
    # holds aggregates only (BOUNDARIES §1)
    per_face = result.pop("per_face")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n",
                        encoding="utf-8")
    print(f"wrote {args.out}")
    for face, row in per_face.items():
        print(f"  {face}: " + "  ".join(
            f"{w} stem {r['stem']:g} wing {r['wing']:.0f} depth "
            f"{r['depth']:g} ({r['depth'] / r['stem']:.2f} st)"
            for w, r in sorted(row["weights"].items(),
                               key=lambda kv: int(kv[0]))))
        print(f"  {face}: control {row['control_cap_stem_exponent']:.3f}"
              + (f"  depth {row['depth_over_weight_exponent']:.3f}"
                 f"  reach {row['reach_over_weight_exponent']:.3f}"
                 if row["control_passes"] else "  (control fails)"))
    for key, row in result["census"].items():
        if row:
            print(f"  {key}: median {row['median']:.3f} "
                  f"[{row['min']:.3f}, {row['max']:.3f}] over {row['n']}")
    if result["missing"]:
        print(f"  missing: {', '.join(result['missing'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
