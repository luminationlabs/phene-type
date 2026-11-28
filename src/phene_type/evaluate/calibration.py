"""Cross-design calibration of the shape gates (TEST-PLAN §0).

TEST-PLAN §0 requires every §a threshold to be calibrated against the
*professional disagreement band*: how far apart two respectable faces already
are.  This module measures that band and reports it; it never edits the
thresholds.

The faces are the FIT SET -- the replication
subset the selection rule chooses, one medoid per style class -- addressed by
role, so no two members can be clones and every pair is a real cross-design
disagreement.  A gate set taken from a clone pair would measure trademark
proximity, not quality.  :func:`reference_fonts` and :func:`pairs` compute both
from the rule; nothing here names a face, and EVALUATION-POPULATION §2.3's
leave-one-out population band is the reading that supersedes this one.

Run as ``python -m phene_type.evaluate.calibration``; writes
``refdata/metrics/calibration.json`` and ``refdata/metrics/calibration.md``.
"""

from __future__ import annotations

import argparse
import json
import statistics
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

import numpy as np
from PIL import Image

from phene_type.evaluate.raster import (
    DEFAULT_SUPERSAMPLE,
    DEFAULT_X_HEIGHT_PX,
    GlyphShape,
    Raster,
    ReferenceFont,
    load_font,
    rasterize_shape,
)
from phene_type.evaluate.shape import (
    DEFAULT_SAMPLES_PER_CONTOUR,
    ShapeComparison,
    aligned_coverage,
    hausdorff,
    ink_width,
    outline_samples,
    soft_iou,
)

__all__ = ["CalibrationSettings", "FontSpec", "PairSpec", "pairs",
           "reference_fonts", "run", "main"]

#: The repository root.  ``parents[3]``, and the count is load-bearing:
#: this file is ``src/phene_type/evaluate/calibration.py``, so ``parents[2]``
#: is ``src/`` and ``--refdata``'s default was ``src/refdata`` -- a directory
#: that does not exist.  ``reference_files()`` catches the FileNotFoundError
#: and returns an empty fit set silently, so the tool died in
#: ``statistics.median`` with "no median for empty data" and wrote nothing.
REPO_ROOT = Path(__file__).resolve().parents[3]


#: THE ROLE IS THE ADDRESS.  The report carries no path to any face file and
#: no family name: a role resolves to a file through
#: :mod:`phene_type.evaluate.subsets` at run time, so *which* face was read is
#: the selection rule's answer and is recorded in the rule's own output, not
#: here.  An earlier repair rendered the path repo-relative instead, which
#: removed the machine but not the face -- a path to a font file IS a face's
#: name, and BOUNDARIES §2 rule 6 leaves only ``refdata/fonts.yaml`` allowed
#: to carry one.
#: Nothing may put a ``file``, ``family`` or face-label column back.

GLYPH_SETS: dict[str, str] = {
    "lowercase": "abcdefghijklmnopqrstuvwxyz",
    "uppercase": "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
    "digits": "0123456789",
}


@dataclass(frozen=True)
class FontSpec:
    """Where one reference face lives and how to select it."""

    slug: str
    filename: str
    label: str
    family: str | None = None
    subfamily: str = "Regular"

    def load(self, refdata: Path) -> ReferenceFont:
        path = Path(self.filename)
        if not path.is_absolute():
            path = Path(refdata) / path
        return load_font(path, family=self.family,
                         subfamily=self.subfamily, label=self.label)


@dataclass(frozen=True)
class PairSpec:
    """One measured pair.  ``a`` is the candidate, ``b`` the reference."""

    a: str
    b: str
    role: str
    calibration_band: bool

    @property
    def key(self) -> str:
        return f"{self.a}-vs-{self.b}"


def reference_fonts(refdata: Path | str = "refdata") -> tuple[FontSpec, ...]:
    """The fit set as :class:`FontSpec`s, by ROLE.

    Whatever the selection rule returns for the replication subset, addressed
    by role.  The slug and the label are the role,
    so this module names no face -- which face a role resolves to is the
    rule's answer and is recorded in the rule's own output.
    """
    from phene_type.evaluate.specimen import reference_files

    return tuple(
        FontSpec(role, str(path), role, family=options.get("family"))
        for role, path, options in reference_files(refdata))


def pairs(specs: Sequence[FontSpec]) -> tuple[PairSpec, ...]:
    """Every unordered pair of the fit set, all inside the band.

    The replication set takes one face per style class, so no two of its
    members can be clones of each other and every pair is a real cross-design
    disagreement -- a pair of clones would measure trademark proximity rather
    than quality.  The exclusion machinery is kept -- a
    :class:`PairSpec` still carries ``calibration_band`` -- because the day a
    subset does contain two near-clones the answer must still be "exclude
    that pair", decided by measuring their agreement rather than by
    recognising their names.
    """
    return tuple(
        PairSpec(a.slug, b.slug, "calibration band", True)
        for i, a in enumerate(specs) for b in specs[i + 1:])

#: Key of the synthesized per-glyph stricter bound over the calibration pairs.
COMBINED_KEY = "combined-band"

#: TEST-PLAN §a gates: (label, summary key, "min"|"max", pass, target, tier).
GATES: tuple[tuple[str, str, str, float, float, str], ...] = (
    ("median raw IoU", "iou_median", "min", 0.86, 0.90,
     "default; hostile six >= 0.80"),
    ("minimum raw IoU, any glyph", "iou_min", "min", 0.78, 0.84,
     "default; hostile six >= 0.72"),
    ("median width-normalized IoU", "iou_width_normalized_median", "min",
     0.88, 0.92, "default"),
    ("median HD95 (x-height)", "hd95_median", "max", 0.040, 0.025, "default"),
    ("max HD95, any glyph (x-height)", "hd95_max", "max", 0.080, 0.050, ""),
)

_SET_OF_CHAR = {char: name for name, chars in GLYPH_SETS.items() for char in chars}


@dataclass(frozen=True)
class CalibrationSettings:
    """Knobs shared by every measurement in one calibration run."""

    x_height_px: float = float(DEFAULT_X_HEIGHT_PX)
    supersample: int = DEFAULT_SUPERSAMPLE
    samples_per_contour: int = DEFAULT_SAMPLES_PER_CONTOUR
    percentile: float = 95.0


class _ShapeCache:
    """Memoizes the per-font work so each pair only pays for its own overlay."""

    def __init__(self, fonts: dict[str, ReferenceFont],
                 settings: CalibrationSettings) -> None:
        self._fonts = fonts
        self._settings = settings
        self._shapes: dict[tuple[str, str], GlyphShape] = {}
        self._rasters: dict[tuple[str, str], Raster] = {}
        self._samples: dict[tuple[str, str], np.ndarray] = {}
        self._widths: dict[tuple[str, str], float] = {}

    def shape(self, slug: str, char: str) -> GlyphShape:
        key = (slug, char)
        if key not in self._shapes:
            self._shapes[key] = self._fonts[slug].shape(char)
        return self._shapes[key]

    def raster(self, slug: str, char: str) -> Raster:
        key = (slug, char)
        if key not in self._rasters:
            self._rasters[key] = rasterize_shape(
                self.shape(slug, char), x_height_px=self._settings.x_height_px,
                supersample=self._settings.supersample)
        return self._rasters[key]

    def stretched(self, slug: str, char: str, x_scale: float) -> Raster:
        return rasterize_shape(self.shape(slug, char),
                               x_height_px=self._settings.x_height_px,
                               x_scale=x_scale,
                               supersample=self._settings.supersample)

    def samples(self, slug: str, char: str) -> np.ndarray:
        key = (slug, char)
        if key not in self._samples:
            self._samples[key] = outline_samples(
                self.shape(slug, char),
                samples_per_contour=self._settings.samples_per_contour,
                x_height_px=self._settings.x_height_px)
        return self._samples[key]

    def ink_width(self, slug: str, char: str) -> float:
        key = (slug, char)
        if key not in self._widths:
            self._widths[key] = ink_width(self.shape(slug, char))
        return self._widths[key]

    def compare(self, a: str, b: str, char: str) -> ShapeComparison:
        raster_a, raster_b = self.raster(a, char), self.raster(b, char)
        iou = soft_iou(*aligned_coverage(raster_a, raster_b))
        width_a, width_b = self.ink_width(a, char), self.ink_width(b, char)
        ratio = width_b / width_a if width_a > 0.0 else 0.0
        if ratio > 0.0 and abs(ratio - 1.0) > 1e-12:
            iou_wn = soft_iou(*aligned_coverage(
                self.stretched(a, char, ratio), raster_b))
        else:
            iou_wn = iou
        hd95, hd_max = hausdorff(self.samples(a, char), self.samples(b, char),
                                 percentile=self._settings.percentile)
        return ShapeComparison(iou=iou, iou_width_normalized=iou_wn, hd95=hd95,
                               hd_max=hd_max, ink_width_ratio=ratio)


def _summarise(scores: dict[str, ShapeComparison],
               chars: Iterable[str]) -> dict[str, float | int | str]:
    """Median/min/max over a glyph subset; empty subsets are omitted upstream."""
    selected = [(char, scores[char]) for char in chars if char in scores]
    ious = [s.iou for _, s in selected]
    ious_wn = [s.iou_width_normalized for _, s in selected]
    hd95s = [s.hd95 for _, s in selected]
    hd_maxes = [s.hd_max for _, s in selected]
    return {
        "count": len(selected),
        "iou_median": statistics.median(ious),
        "iou_min": min(ious),
        "iou_max": max(ious),
        "iou_width_normalized_median": statistics.median(ious_wn),
        "iou_width_normalized_min": min(ious_wn),
        "hd95_median": statistics.median(hd95s),
        "hd95_max": max(hd95s),
        "hd_max_max": max(hd_maxes),
        "worst_iou_glyph": min(selected, key=lambda item: item[1].iou)[0],
        "worst_hd95_glyph": max(selected, key=lambda item: item[1].hd95)[0],
    }


def _debug_slug(char: str) -> str:
    """Filename-safe, case-insensitive-safe name for a glyph."""
    if char.islower():
        return f"lower-{char}"
    if char.isupper():
        return f"upper-{char}"
    return f"digit-{char}"


def write_overlay_png(path: Path, a: Raster, b: Raster) -> None:
    """Overlay two aligned rasters: red = ``a`` only, blue = ``b`` only, black = both.

    The debugging view for an implausible score — a misalignment shows up as
    the whole glyph in red beside the whole glyph in blue.
    """
    cov_a, cov_b = aligned_coverage(a, b)
    rgb = np.stack([1.0 - cov_b, 1.0 - np.maximum(cov_a, cov_b), 1.0 - cov_a],
                   axis=-1)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((np.clip(rgb, 0.0, 1.0) * 255.0).astype(np.uint8)).save(path)


def run(refdata: Path, *, glyphs: str, settings: CalibrationSettings,
        debug_below: float, debug_dir: Path) -> dict:
    """Measure every pair over ``glyphs`` and return the report as plain data."""
    specs = reference_fonts(refdata)
    measured_pairs = pairs(specs)
    fonts = {spec.slug: spec.load(refdata) for spec in specs}
    cache = _ShapeCache(fonts, settings)

    report: dict = {
        "generated_by": "phene_type.evaluate.calibration",
        "settings": {
            "x_height_px": settings.x_height_px,
            "supersample": settings.supersample,
            "samples_per_contour": settings.samples_per_contour,
            "hausdorff_percentile": settings.percentile,
            "alignment": "baselines aligned; ink bbox left edge at x = 0; "
                         "scale per-font, x-height-matched",
            "glyphs": glyphs,
        },
        "fonts": {
            spec.slug: {
                "label": fonts[spec.slug].label,
                "face_index": fonts[spec.slug].face_index,
                "upem": fonts[spec.slug].upem,
                "x_height": fonts[spec.slug].x_height,
                "x_height_per_em": fonts[spec.slug].x_height / fonts[spec.slug].upem,
            }
            for spec in specs
        },
        "self_check": {},
        "pairs": [],
        "debug_renders": [],
    }

    # A glyph compared with itself must score exactly 1.0 / 0.0; anything else
    # means the pipeline is not the identity on identical input.
    for slug in fonts:
        result = cache.compare(slug, slug, "n")
        report["self_check"][slug] = {
            "glyph": "n", "iou": result.iou, "hd95": result.hd95,
            "hd_max": result.hd_max,
        }

    measured: dict[str, dict[str, ShapeComparison]] = {}
    for pair in measured_pairs:
        scores = {char: cache.compare(pair.a, pair.b, char) for char in glyphs}
        measured[pair.key] = scores
        report["pairs"].append(
            _pair_report(pair.key, pair.a, pair.b, pair.role,
                         pair.calibration_band, scores, glyphs))
        for char, score in scores.items():
            if score.iou < debug_below:
                name = f"{pair.key}-{_debug_slug(char)}.png"
                write_overlay_png(debug_dir / name, cache.raster(pair.a, char),
                                  cache.raster(pair.b, char))
                report["debug_renders"].append({
                    "pair": pair.key, "glyph": char, "iou": score.iou,
                    "file": f"debug/{name}",
                })

    band_keys = [pair.key for pair in measured_pairs if pair.calibration_band]
    combined = _stricter_bound([measured[key] for key in band_keys], glyphs)
    report["pairs"].append(_pair_report(
        COMBINED_KEY,
        "|".join(sorted({p.a for p in measured_pairs if p.calibration_band})),
        "|".join(sorted({p.b for p in measured_pairs if p.calibration_band})),
        "combined calibration band: per-glyph stricter bound over "
        + " and ".join(band_keys),
        True, combined, glyphs))

    report["gate_sanity"] = [
        {
            "metric": label,
            "gate_pass": pass_value,
            "gate_target": target,
            "tier": tier,
            "direction": direction,
            "observed": {p["key"]: p["summary"]["all"][key]
                         for p in report["pairs"]},
            "bands_meeting_pass_gate": [
                p["key"] for p in report["pairs"]
                if p["calibration_band"]
                and (p["summary"]["all"][key] >= pass_value if direction == "min"
                     else p["summary"]["all"][key] <= pass_value)
            ],
        }
        for label, key, direction, pass_value, target, tier in GATES
    ]
    return report


def _pair_report(key: str, a: str, b: str, role: str, calibration_band: bool,
                 scores: dict[str, ShapeComparison], glyphs: str) -> dict:
    summary = {"all": _summarise(scores, glyphs)}
    for name, chars in GLYPH_SETS.items():
        subset = [c for c in glyphs if c in chars]
        if subset:
            summary[name] = _summarise(scores, subset)
    return {
        "key": key,
        "a": a,
        "b": b,
        "role": role,
        "calibration_band": calibration_band,
        "glyphs": {
            char: {
                "iou": s.iou,
                "iou_width_normalized": s.iou_width_normalized,
                "hd95": s.hd95,
                "hd_max": s.hd_max,
                "ink_width_ratio": s.ink_width_ratio,
            }
            for char, s in scores.items()
        },
        "summary": summary,
    }


def _stricter_bound(bands: Sequence[dict[str, ShapeComparison]],
                    glyphs: str) -> dict[str, ShapeComparison]:
    """Per-glyph smaller disagreement across the calibration pairs (TEST-PLAN §0).

    Smaller disagreement means the *higher* IoU and the *lower* Hausdorff
    distance, so the combined band is the strictest bound the references
    justify.  Each metric is taken independently, exactly as a best-of-three
    reference score would be; ``ink_width_ratio`` follows the IoU winner.
    """
    combined: dict[str, ShapeComparison] = {}
    for char in glyphs:
        entries = [band[char] for band in bands if char in band]
        if not entries:
            continue
        best = max(entries, key=lambda s: s.iou)
        combined[char] = ShapeComparison(
            iou=best.iou,
            iou_width_normalized=max(s.iou_width_normalized for s in entries),
            hd95=min(s.hd95 for s in entries),
            hd_max=min(s.hd_max for s in entries),
            ink_width_ratio=best.ink_width_ratio,
        )
    return combined


def _round(value, digits: int = 6):
    """Round floats recursively so the JSON is stable across runs."""
    if isinstance(value, float):
        return round(value, digits)
    if isinstance(value, dict):
        return {k: _round(v, digits) for k, v in value.items()}
    if isinstance(value, list):
        return [_round(v, digits) for v in value]
    return value


def _markdown(report: dict) -> str:
    pairs = report["pairs"]
    settings = report["settings"]
    lines: list[str] = []
    lines.append("# Cross-design calibration")
    lines.append("")
    lines.append(
        "Generated by `python -m phene_type.evaluate.calibration`. Machine-readable "
        "companion: `calibration.json`. This file reports what the reference "
        "fonts measure against each other; it does not change any threshold in "
        "`docs/TEST-PLAN.md`.")
    lines.append("")
    lines.append(
        f"Rasterized at x-height = {settings['x_height_px']:g} px, "
        f"{settings['supersample']}x supersampled; "
        f"{settings['samples_per_contour']} outline samples per contour; "
        f"HD reported in units of x-height. Alignment: {settings['alignment']}.")
    lines.append("")

    lines.append("## Roles measured")
    lines.append("")
    lines.append("The fit set is addressed by ROLE and nothing here names a "
                 "face: which file each role resolves to is "
                 "`phene_type.evaluate.subsets`' answer at run time, recorded "
                 "in the selection rule's own output.")
    lines.append("")
    lines.append("| role | upem | x-height | x-height/em |")
    lines.append("|---|---:|---:|---:|")
    for slug, info in report["fonts"].items():
        lines.append(f"| `{slug}` | {info['upem']} | {info['x_height']:g} | "
                     f"{info['x_height_per_em']:.4f} |")
    lines.append("")
    ratios = [info["x_height_per_em"] for info in report["fonts"].values()]
    spread = (max(ratios) - min(ratios)) if ratios else 0.0
    lines.append(f"The {len(ratios)} x-heights differ by up to "
                 f"{spread * 100:.1f}% of the em, so a scale matched on upem "
                 f"instead of x-height would fake a shape error of several IoU "
                 f"points.")
    lines.append("")

    lines.append("## Sanity: a glyph against itself")
    lines.append("")
    lines.append("| font | glyph | IoU | HD95 | HDmax |")
    lines.append("|---|---|---:|---:|---:|")
    for slug, info in report["self_check"].items():
        lines.append(f"| `{slug}` | {info['glyph']} | {info['iou']:.6f} | "
                     f"{info['hd95']:.6f} | {info['hd_max']:.6f} |")
    lines.append("")

    lines.append("## Pair summaries")
    lines.append("")
    lines.append("| pair | role | n | median IoU | min IoU | median IoU (width-norm) "
                 "| median HD95 | max HD95 | worst glyph |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---|")
    for pair in pairs:
        s = pair["summary"]["all"]
        lines.append(
            f"| {pair['a']} vs {pair['b']} | {pair['role']} | {s['count']} | "
            f"{s['iou_median']:.4f} | {s['iou_min']:.4f} | "
            f"{s['iou_width_normalized_median']:.4f} | {s['hd95_median']:.4f} | "
            f"{s['hd95_max']:.4f} | `{s['worst_iou_glyph']}` |")
    lines.append("")

    for name in GLYPH_SETS:
        if not any(name in pair["summary"] for pair in pairs):
            continue
        lines.append(f"### {name}")
        lines.append("")
        lines.append("| pair | n | median IoU | min IoU | median HD95 | max HD95 |")
        lines.append("|---|---:|---:|---:|---:|---:|")
        for pair in pairs:
            s = pair["summary"].get(name)
            if s is None:
                continue
            lines.append(
                f"| {pair['a']} vs {pair['b']} | {s['count']} | "
                f"{s['iou_median']:.4f} | {s['iou_min']:.4f} | "
                f"{s['hd95_median']:.4f} | {s['hd95_max']:.4f} |")
        lines.append("")

    lines.append("## Per-glyph")
    lines.append("")
    header = "| glyph |" + "".join(
        f" {p['a'][:4]}-{p['b'][:4]} IoU | {p['a'][:4]}-{p['b'][:4]} HD95 |"
        for p in pairs)
    lines.append(header)
    lines.append("|---|" + "---:|" * (2 * len(pairs)))
    for char in report["settings"]["glyphs"]:
        row = f"| `{char}` |"
        for pair in pairs:
            g = pair["glyphs"][char]
            row += f" {g['iou']:.4f} | {g['hd95']:.4f} |"
        lines.append(row)
    lines.append("")

    lines.append("## Suggested gate sanity")
    lines.append("")
    lines.append(
        "TEST-PLAN §a's gates are reproduced here against the measured "
        "disagreement band. A gate that the calibration bands themselves cannot "
        "clear is stricter than professional disagreement; §0 says such a "
        "threshold should be revisited (in TEST-PLAN, not here).")
    lines.append("")
    columns = [f"{p['a']} vs {p['b']}" for p in pairs]
    lines.append("| metric | gate: pass | gate: target | "
                 + " | ".join(columns) + " | bands clearing pass |")
    lines.append("|---|---:|---:|" + "---:|" * len(columns) + "---|")
    for entry in report["gate_sanity"]:
        observed = " | ".join(
            f"{entry['observed'][p['key']]:.4f}" for p in pairs)
        clearing = ", ".join(entry["bands_meeting_pass_gate"]) or "**none**"
        lines.append(
            f"| {entry['metric']} | {entry['gate_pass']:.3f} | "
            f"{entry['gate_target']:.3f} | {observed} | {clearing} |")
    lines.append("")

    if report["debug_renders"]:
        lines.append("## Debug renders")
        lines.append("")
        lines.append("Overlays written for every pair scoring below the debug "
                     "threshold (red = first font only, blue = second only, "
                     "black = agreement).")
        lines.append("")
        lines.append("| pair | glyph | IoU | file |")
        lines.append("|---|---|---:|---|")
        for entry in report["debug_renders"]:
            lines.append(f"| {entry['pair']} | `{entry['glyph']}` | "
                         f"{entry['iou']:.4f} | `{entry['file']}` |")
        lines.append("")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m phene_type.evaluate.calibration",
        description=__doc__.splitlines()[0])
    parser.add_argument("--refdata", type=Path, default=REPO_ROOT / "refdata",
                        help="directory holding the reference font files")
    parser.add_argument("--out-dir", type=Path, default=None,
                        help="output directory (default: <refdata>/metrics)")
    parser.add_argument("--glyph-set", default="all",
                        choices=["all", *GLYPH_SETS],
                        help="which glyphs to measure (default: all)")
    parser.add_argument("--x-height-px", type=float, default=float(DEFAULT_X_HEIGHT_PX))
    parser.add_argument("--supersample", type=int, default=DEFAULT_SUPERSAMPLE)
    parser.add_argument("--samples", type=int, default=DEFAULT_SAMPLES_PER_CONTOUR,
                        help="outline samples per contour for Hausdorff")
    parser.add_argument("--debug-below", type=float, default=0.70,
                        help="write an overlay PNG for any pair scoring below this IoU")
    args = parser.parse_args(argv)

    glyphs = ("".join(GLYPH_SETS.values()) if args.glyph_set == "all"
              else GLYPH_SETS[args.glyph_set])
    out_dir: Path = args.out_dir or (args.refdata / "metrics")
    out_dir.mkdir(parents=True, exist_ok=True)

    settings = CalibrationSettings(x_height_px=args.x_height_px,
                                   supersample=args.supersample,
                                   samples_per_contour=args.samples)
    report = run(args.refdata, glyphs=glyphs, settings=settings,
                 debug_below=args.debug_below, debug_dir=out_dir / "debug")
    report = _round(report)

    (out_dir / "calibration.json").write_text(
        json.dumps(report, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    (out_dir / "calibration.md").write_text(_markdown(report) + "\n",
                                            encoding="utf-8")

    for pair in report["pairs"]:
        s = pair["summary"]["all"]
        print(f"{pair['a']:>10} vs {pair['b']:<10} [{pair['role']}] "
              f"median IoU {s['iou_median']:.4f}  min {s['iou_min']:.4f}  "
              f"median HD95 {s['hd95_median']:.4f}  max {s['hd95_max']:.4f}")
    print(f"wrote {out_dir / 'calibration.json'} and {out_dir / 'calibration.md'}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
