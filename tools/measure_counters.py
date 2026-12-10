"""Measure normalized closed-counter areas in the reference fonts.

TEST-PLAN §0 asks for *normalized closed-counter areas (counter area ÷
x-height²)* for the letters whose counters the counter-regulation gate is
scored against.  This is the ground truth that gate needs, and it is produced
the way TEST-PLAN §f0 counts counters — from the **raster**, by labelling the
enclosed background — rather than from contour winding, so a counter that a
font draws with an overlapping outline still counts once.

Method (deterministic, no font engine):

1. rasterize the glyph with :mod:`phene_type.evaluate.raster` at a 512 px
   x-height, 4× supersampled (TEST-PLAN §0's shape resolution);
2. threshold at half coverage and flood the background in from the border
   with 8-connectivity — what that does not reach is enclosed;
3. label the remaining components; a component under
   :data:`MIN_COMPONENT_FRACTION` of the glyph's ink area is antialiasing
   noise and is dropped;
4. report each component's area in x-height² and its bounding box in
   x-heights, measured from the glyph's own ink-left and the baseline, so the
   numbers are directly comparable to a build of ours at any upm.

Usage::

    python tools/measure_counters.py [--out refdata/metrics/counter-areas.json]

The faces are the population's drop-in group, read from the manifest.  No font
binary is tracked and a drop-in face is supplied by the cloner
(ARCHITECTURE §11, ``refdata/LICENSE-NOTES.md``), so a face that is absent is
skipped and recorded as missing and the tool still runs on what is present.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import numpy as np

REPO = Path(__file__).resolve().parents[1]
import sys

for _candidate in (REPO, REPO / "src"):  # the checkout, then its own package
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

from phene_type.evaluate.raster import (   # noqa: E402
    DEFAULT_SUPERSAMPLE,
    enclosed_components,
    load_font,
    rasterize_shape,
)

#: Letters measured (o e a b d p q g) — every lowercase with a
#: closed counter in the eventual a-z corpus.
LETTERS = "oeabdpqg"
#: A component smaller than this fraction of the glyph's ink is noise.
MIN_COMPONENT_FRACTION = 0.002
#: Raster x-height, matching TEST-PLAN §0's shape resolution.
X_HEIGHT_PX = 512
#: Ink threshold on the grayscale coverage.
THRESHOLD = 0.5

def reference_set(refdata: Path = REPO / "refdata"
                  ) -> tuple[tuple[str, str, dict], ...]:
    """``((id, filename, load options), ...)`` — read from the manifest.

    The population's **drop-in** entries: the faces a cloner supplies rather
    than fetches, which is the group this tool's published table was measured
    on.  Membership is the manifest's decision, so a face joining or leaving
    the group changes the table without anything here being edited.  The
    table is tracked, so a face is keyed by its neutral manifest ``id`` and
    never by its name (:func:`phene_type.model.population.face_ids`).
    """
    from phene_type.model.population import manifest

    out: list[tuple[str, str, dict]] = []
    for key, entry in sorted(manifest(refdata).items()):
        if not entry.get("drop_in_file"):
            continue
        family = entry.get("drop_in_family")
        out.append((str(entry["id"]),
                    str(entry["drop_in_file"]),
                    {"family": family} if family else {}))
    return tuple(out)


REFERENCES = reference_set()


def measure_font(label: str, path: Path, options: dict) -> dict:
    font = load_font(path, label=label, **options)
    # no "file": a face's filename is its name, and the manifest holds it
    out: dict[str, object] = {
        "upem": font.upem,
        "x_height": font.x_height,
        "x_height_px": X_HEIGHT_PX,
        "per_glyph": {},
    }
    for char in LETTERS:
        try:
            shape = font.shape(char)
        except KeyError:                  # pragma: no cover - complete fonts
            continue
        raster = rasterize_shape(shape, x_height_px=X_HEIGHT_PX,
                                 supersample=DEFAULT_SUPERSAMPLE)
        scale = raster.x_height_px        # px per x-height
        rows = []
        for mask in enclosed_components(
                raster.coverage, threshold=THRESHOLD,
                min_fraction=MIN_COMPONENT_FRACTION):
            ys, xs = np.nonzero(mask)
            rows.append({
                "area_over_xheight2": round(float(mask.sum()) / scale ** 2, 5),
                "left": round(float(xs.min()) / scale, 4),
                "right": round(float(xs.max() + 1) / scale, 4),
                "bottom": round(float(raster.baseline_row - ys.max() - 1) / scale, 4),
                "top": round(float(raster.baseline_row - ys.min()) / scale, 4),
            })
        out["per_glyph"][char] = {          # type: ignore[index]
            "closed_counters": len(rows),
            "counters": rows,
            "total_area_over_xheight2": round(
                sum(row["area_over_xheight2"] for row in rows), 5),
        }
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refdata", type=Path, default=REPO / "refdata")
    parser.add_argument("--out", type=Path,
                        default=REPO / "refdata" / "metrics" / "counter-areas.json")
    args = parser.parse_args(argv)

    result: dict[str, object] = {
        "method": ("enclosed background components of a 512 px x-height raster, "
                   "8-connectivity, areas in x-height^2, boxes in x-heights "
                   "from the glyph's ink-left and the baseline"),
        "letters": LETTERS,
        "fonts": {},
        "missing": [],
    }
    for label, filename, options in REFERENCES:
        path = args.refdata / filename
        if not path.exists():
            result["missing"].append(label)    # type: ignore[union-attr]
            continue
        result["fonts"][label] = measure_font(label, path, options)  # type: ignore[index]

    # per-letter means across the fonts present: the counter gate's target
    means: dict[str, dict[str, float]] = {}
    for char in LETTERS:
        values = [font["per_glyph"][char]["total_area_over_xheight2"]     # type: ignore[index]
                  for font in result["fonts"].values()                    # type: ignore[union-attr]
                  if char in font["per_glyph"]]                           # type: ignore[index]
        if values:
            means[char] = {
                "mean_area_over_xheight2": round(sum(values) / len(values), 5),
                "min": round(min(values), 5),
                "max": round(max(values), 5),
                "n": len(values),
            }
    result["means"] = means

    # 2026-12-09 (docs/BOUNDARIES.md §3): a measure-only face enters the
    # means above, a statistic over the group, and gets no block of its own.
    # The means need two or more of them for that to hold: one alone beside
    # the openly licensed faces could be read back out of them.
    from phene_type.model.population import measure_only_ids

    hidden = measure_only_ids(args.refdata)
    present = sorted(set(result["fonts"]) & hidden)          # type: ignore[arg-type]
    if len(present) == 1:
        raise SystemExit(f"{present[0]} is the only measure-only face present: "
                         "the means would carry its readings; supply the "
                         "other drop-ins or none of them")
    for label in present:
        del result["fonts"][label]                           # type: ignore[union-attr]
    result["withheld"] = len(present)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")
    print(f"wrote {args.out}")
    for char, row in means.items():
        print(f"  {char}: mean {row['mean_area_over_xheight2']:.4f} "
              f"[{row['min']:.4f}, {row['max']:.4f}] over {row['n']} font(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
