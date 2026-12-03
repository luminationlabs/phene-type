"""Quality gates — TEST-PLAN §a and §b, wired for ``phene-type eval``.

What this module produces is a **scores table**: one row per glyph with its
soft IoU and HD95 against the best-matching reference (TEST-PLAN §a scores
against the *class*, so best-of-three is the rule, not an average), the
structural sanity measurements §a lists with measured anchors, the closed
counter areas gated against ``refdata/metrics/counter-areas.json``, and the
§b junction densities from :mod:`phene_type.evaluate.junctions`.  It is written
to ``build/eval/<genome>/scores.json`` and ``scores.md``.

Everything here measures the **rendered outlines** the compiler receives.
TEST-PLAN decision 1 says judge the OTF; the outlines are what the OTF's
charstrings are built from, unchanged but for integer rounding, and taking
them directly keeps the gate runnable without a round trip through fontTools.

Tiering: a gate carries the tier whose acceptance it belongs to, so one run
can report the baseline thresholds while showing how far the default tier's
are.  Nothing is
silently relaxed — a threshold that is not met prints as a failure with the
number that missed it.

Reference fonts that are absent (the two measure-only faces of
:data:`~phene_type.model.observations.REFERENCES`, ARCHITECTURE §11) simply drop
out of the best-of set; the run still produces
every §b number and every structural measurement, and says which references it
had.
"""

from __future__ import annotations

import json
import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Sequence

import numpy as np

from phene_type.evaluate import junctions as junction_probe
from phene_type.evaluate.raster import (
    GlyphShape,
    enclosed_components,
    rasterize_shape,
)
from phene_type.evaluate.shape import compare_glyphs
from phene_type.model.resolved import ResolvedGlyph
from phene_type.render.base import Contour

__all__ = [
    "GateReport",
    "M2_THRESHOLDS",
    "M4_THRESHOLDS",
    "OVERSHOOT_GLYPHS",
    "counter_areas",
    "evaluate",
    "markdown",
    "reference_counter_areas",
]

#: TEST-PLAN §a, the baseline tier's thresholds.
M2_THRESHOLDS = {
    "median_iou": 0.80,
    "min_iou": 0.72,
    "max_hd95": 0.080,
    "n_counter_top_over_xheight": (0.86, 0.88),
    "o_outer_width_over_xheight": (0.90, 0.95),
    "o_outer_aspect": (0.86, 0.91),
    "overshoot_tolerance": 2.0,
    "flat_tolerance": 1.0,
    "counter_area_tolerance": 0.10,
}
#: TEST-PLAN §a, the **default tier** this evaluator runs.  It adds the two
#: rows the baseline does not gate: the
#: median width-normalized IoU (which separates proportion error from shape
#: error) and the median HD95.  Structural bands are not tiered.
M4_THRESHOLDS = dict(
    M2_THRESHOLDS,
    median_iou=0.86,
    min_iou=0.78,
    median_iou_width_normalized=0.88,
    median_hd95=0.040,
)
#: §a: "o/e/c/s ink tops exceed x-height by the genome overshoot".  Listed by
#: letter because that is how TEST-PLAN states it; letters absent from the
#: corpus are skipped rather than assumed.
OVERSHOOT_GLYPHS = ("o", "e", "c", "s")
#: The two counters whose areas are gated against refdata.
COUNTER_GATE_GLYPHS = ("e", "a")


def gates_shape_aggregate(character: str | None) -> bool:
    """Does this glyph enter the §a median/min/max aggregate?

    TEST-PLAN §a: the aggregates are computed over the **letter set** — a-z
    now, a-z A-Z 0-9 once those ship.  Punctuation is scored and reported but
    does not gate: "a comma is not a letterform benchmark", and the references
    disagree with each other about its shape far more than about any letter
    (our comma's best-of-three raw IoU is 0.50).
    """
    return character is not None and len(character) == 1 and character.isalnum()
#: Raster x-height for structural measurements (TEST-PLAN §0's shape scale).
MEASURE_PX = 512


@dataclass
class GateReport:
    """Everything one evaluation run measured, plus its pass/fail verdicts."""

    genome: str
    renderer: str
    references: tuple[str, ...]
    glyphs: dict = field(default_factory=dict)
    shape: dict = field(default_factory=dict)
    structural: dict = field(default_factory=dict)
    counters: dict = field(default_factory=dict)
    junctions: dict = field(default_factory=dict)
    failures: list = field(default_factory=list)
    notes: list = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.failures

    def to_json(self) -> str:
        return json.dumps({
            "genome": self.genome,
            "renderer": self.renderer,
            "references": list(self.references),
            "thresholds": {k: (list(v) if isinstance(v, tuple) else v)
                           for k, v in M4_THRESHOLDS.items()},
            "glyphs": self.glyphs,
            "shape": self.shape,
            "structural": self.structural,
            "counters": self.counters,
            "junctions": self.junctions,
            "failures": self.failures,
            "notes": self.notes,
            "passed": self.passed,
        }, indent=2, sort_keys=True) + "\n"


# ---------------------------------------------------------------------------
# measurements
# ---------------------------------------------------------------------------

def _shape_of(name: str, contours: Sequence[Contour], glyph: ResolvedGlyph
              ) -> GlyphShape:
    return GlyphShape(name=name, contours=tuple(contours),
                      x_height=glyph.frame.x_height, upem=glyph.frame.upm,
                      source="phene-type")


def counter_areas(shape: GlyphShape, *, x_height_px: int = MEASURE_PX
                  ) -> list[dict]:
    """Closed-counter areas of one rendered glyph, in x-height² (§0 method).

    The same measurement ``tools/measure_counters.py`` takes on the references,
    so the two are directly comparable: enclosed background components of a
    512 px x-height raster, 8-connected.
    """
    raster = rasterize_shape(shape, x_height_px=x_height_px)
    scale = float(raster.x_height_px)
    rows: list[dict] = []
    for mask in enclosed_components(raster.coverage):
        ys, xs = np.nonzero(mask)
        rows.append({
            "area_over_xheight2": round(float(mask.sum()) / scale ** 2, 5),
            "left": round(float(xs.min()) / scale, 4),
            "right": round(float(xs.max() + 1) / scale, 4),
            "bottom": round(float(raster.baseline_row - ys.max() - 1) / scale, 4),
            "top": round(float(raster.baseline_row - ys.min()) / scale, 4),
        })
    return rows


def reference_counter_areas(path: Path | str
                            = "refdata/metrics/counter-areas.json") -> dict:
    """The reference counter-area means, or ``{}`` when the file has not been
    made."""
    path = Path(path)
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8")).get("means", {})


def _ink_bounds(contours: Sequence[Contour]) -> tuple[float, float, float, float]:
    xs = [p[0] for contour in contours for cubic in contour for p in cubic]
    ys = [p[1] for contour in contours for cubic in contour for p in cubic]
    return (min(xs), min(ys), max(xs), max(ys))


def _ink_top(shape: GlyphShape) -> float:
    """Topmost ink in font units, from the raster (not control points)."""
    raster = rasterize_shape(shape, x_height_px=MEASURE_PX)
    rows = np.nonzero((raster.coverage >= 0.5).any(axis=1))[0]
    if not len(rows):
        return 0.0
    return (raster.baseline_row - float(rows.min())) / MEASURE_PX \
        * shape.x_height


def _ink_extent(shape: GlyphShape) -> tuple[float, float, float]:
    """``(width, height, bottom)`` of the rendered ink, in font units."""
    raster = rasterize_shape(shape, x_height_px=MEASURE_PX)
    ink = raster.coverage >= 0.5
    rows = np.nonzero(ink.any(axis=1))[0]
    cols = np.nonzero(ink.any(axis=0))[0]
    if not len(rows) or not len(cols):
        return (0.0, 0.0, 0.0)
    unit = shape.x_height / MEASURE_PX
    top = (raster.baseline_row - float(rows.min())) * unit
    bottom = (raster.baseline_row - float(rows.max()) - 1.0) * unit
    return ((float(cols.max()) + 1.0 - float(cols.min())) * unit,
            top - bottom, bottom)


def _n_counter_top(shape: GlyphShape) -> float | None:
    """Top of n's counter over x-height, measured on the rendered ink.

    The counter of n is open at the baseline, so it is not an enclosed
    component: it is found as the highest row on which the counter's own gap
    -- the white between the stem and the arch at mid x-height -- is still
    open, tracked upward row by row as the gap that overlaps the last row's.
    "Any gap on the row" would do on a square shoulder, but an arch that
    leaves its stem below the crown opens a second white above the counter's
    ceiling, the shoulder's notch, which is not the counter (found when the
    arch's weight became the population's ramp, 2026-09-27).
    """
    raster = rasterize_shape(shape, x_height_px=MEASURE_PX)
    ink = raster.coverage >= 0.5
    start = raster.baseline_row - int(0.5 * MEASURE_PX)

    def gaps(row: int) -> list[tuple[int, int]]:
        columns = np.nonzero(ink[row])[0]
        out: list[tuple[int, int]] = []
        for a, b in zip(columns, columns[1:]):
            if b > a + 1:
                out.append((int(a) + 1, int(b) - 1))
        return out

    if start < 0 or start >= ink.shape[0]:
        return None
    current = gaps(start)
    if not current:
        return None
    gap = max(current, key=lambda g: g[1] - g[0])       # the counter's, the widest
    highest = start
    for row in range(start - 1, -1, -1):
        following = [g for g in gaps(row) if g[0] <= gap[1] and g[1] >= gap[0]]
        if not following:
            break
        gap = max(following, key=lambda g: g[1] - g[0])
        highest = row
    return (raster.baseline_row - highest) / MEASURE_PX


# ---------------------------------------------------------------------------
# the run
# ---------------------------------------------------------------------------

def evaluate(resolved: Mapping[str, ResolvedGlyph],
             outlines: Mapping[str, tuple[Contour, ...]],
             references: Sequence[tuple[str, object]], *,
             genome: str, renderer: str,
             counter_reference: Mapping[str, Mapping[str, float]] | None = None,
             tier: Mapping[str, object] = M4_THRESHOLDS,
             style_class: str = "") -> GateReport:
    """Score every rendered glyph and return the full §a/§b report."""
    names = [name for name in sorted(resolved) if outlines.get(name)]
    report = GateReport(genome=genome, renderer=renderer,
                        references=tuple(label for label, _ in references))
    if counter_reference is None:
        counter_reference = reference_counter_areas()

    ious: list[float] = []
    hd95s: list[float] = []
    width_normalized: list[float] = []
    for name in names:
        glyph = resolved[name]
        shape = _shape_of(name, outlines[name], glyph)
        row: dict[str, object] = {}
        per_reference: dict[str, dict[str, float]] = {}
        best: tuple[str, object] | None = None
        # a reference is keyed by *character*, and a corpus glyph's name is not
        # always one (`period`, `comma`, `space`), so go through the codepoint
        character = (chr(glyph.codepoint) if glyph.codepoint is not None
                     else (name if len(name) == 1 else None))
        for label, font in references:
            if character is None:
                continue
            try:
                other = font.shape(character)     # type: ignore[attr-defined]
            except KeyError:                       # pragma: no cover
                continue
            comparison = compare_glyphs(shape, other)
            per_reference[label] = {
                "iou": round(comparison.iou, 4),
                "iou_width_normalized": round(comparison.iou_width_normalized, 4),
                "hd95": round(comparison.hd95, 4),
                "hd_max": round(comparison.hd_max, 4),
                "ink_width_ratio": round(comparison.ink_width_ratio, 4),
            }
            if best is None or comparison.iou > best[1].iou:   # type: ignore[union-attr]
                best = (label, comparison)
        row["references"] = per_reference
        if best is not None:
            label, comparison = best
            row["best"] = label
            row["iou"] = round(comparison.iou, 4)
            row["hd95"] = round(comparison.hd95, 4)
            row["hd_max"] = round(comparison.hd_max, 4)
            row["iou_width_normalized"] = round(
                comparison.iou_width_normalized, 4)
            row["gated"] = gates_shape_aggregate(character)
            if row["gated"]:
                ious.append(comparison.iou)
                hd95s.append(comparison.hd95)
                width_normalized.append(comparison.iou_width_normalized)

        width, height, bottom = _ink_extent(shape)
        frame = glyph.frame
        row["ink_width_over_xheight"] = round(width / frame.x_height, 4)
        row["ink_top"] = round(_ink_top(shape), 2)
        row["ink_bottom"] = round(bottom, 2)
        row["counters"] = counter_areas(shape)
        report.glyphs[name] = row

    if ious:
        report.shape = {
            "median_iou": round(statistics.median(ious), 4),
            "min_iou": round(min(ious), 4),
            "median_iou_width_normalized": round(
                statistics.median(width_normalized), 4),
            "median_hd95": round(statistics.median(hd95s), 4),
            "max_hd95": round(max(hd95s), 4),
            "glyphs": len(ious),
            "gated_set": "letters (punctuation reported, not gated)",
        }
        if report.shape["median_iou"] < tier["median_iou"]:      # type: ignore[operator]
            report.failures.append(
                f"§a median raw IoU {report.shape['median_iou']} < "
                f"{tier['median_iou']}")
        if report.shape["min_iou"] < tier["min_iou"]:            # type: ignore[operator]
            gated = [n for n in names if report.glyphs[n].get("gated")]
            worst = min(gated, key=lambda n: report.glyphs[n].get("iou", 1.0))
            report.failures.append(
                f"§a min raw IoU {report.shape['min_iou']} < {tier['min_iou']} "
                f"(worst glyph: {worst})")
        if report.shape["max_hd95"] > tier["max_hd95"]:          # type: ignore[operator]
            report.failures.append(
                f"§a max HD95 {report.shape['max_hd95']} > {tier['max_hd95']}")
        floor = tier.get("median_iou_width_normalized")
        if floor is not None \
                and report.shape["median_iou_width_normalized"] < floor:
            report.failures.append(
                f"§a median width-normalized IoU "
                f"{report.shape['median_iou_width_normalized']} < {floor}")
        cap = tier.get("median_hd95")
        if cap is not None and report.shape["median_hd95"] > cap:
            report.failures.append(
                f"§a median HD95 {report.shape['median_hd95']} > {cap}")

    report.structural = _structural(resolved, outlines, names, report, tier)
    report.counters = _counters(report, counter_reference, tier)

    stem = float(next(iter(resolved.values())).style.stem_width)
    report.junctions = junction_probe.summarize(
        junction_probe.measure_all(resolved, outlines, stem,
                                   style_class=style_class))
    for failure in report.junctions["failures"]:
        report.failures.append(f"§b {failure}")
    return report


def _structural(resolved: Mapping[str, ResolvedGlyph],
                outlines: Mapping[str, tuple[Contour, ...]],
                names: Sequence[str], report: GateReport,
                tier: Mapping[str, object]) -> dict:
    """§a's structural sanity checks with their measured anchors."""
    out: dict[str, object] = {}
    frame = resolved[names[0]].frame

    if "n" in names:
        ratio = _n_counter_top(_shape_of("n", outlines["n"], resolved["n"]))
        out["n_counter_top_over_xheight"] = (None if ratio is None
                                             else round(ratio, 4))
        low, high = tier["n_counter_top_over_xheight"]            # type: ignore[misc]
        if ratio is None or not (low <= ratio <= high):
            report.failures.append(
                f"§a n counter top / x-height {ratio} outside [{low}, {high}]")

    if "o" in names:
        shape = _shape_of("o", outlines["o"], resolved["o"])
        width, height, _ = _ink_extent(shape)
        out["o_outer_width_over_xheight"] = round(width / frame.x_height, 4)
        out["o_outer_aspect_w_over_h"] = round(width / height, 4)
        low, high = tier["o_outer_width_over_xheight"]            # type: ignore[misc]
        if not (low <= width / frame.x_height <= high):
            report.failures.append(
                f"§a o outer width / x-height "
                f"{out['o_outer_width_over_xheight']} outside [{low}, {high}]")
        low, high = tier["o_outer_aspect"]                        # type: ignore[misc]
        if not (low <= width / height <= high):
            report.failures.append(
                f"§a o outer w:h {out['o_outer_aspect_w_over_h']} "
                f"outside [{low}, {high}]")

    rounds: dict[str, float] = {}
    for name in names:
        if name not in OVERSHOOT_GLYPHS:
            continue
        top = _ink_top(_shape_of(name, outlines[name], resolved[name]))
        rounds[name] = round(top - frame.x_height, 2)
        if abs(top - frame.x_height - frame.overshoot) > tier["overshoot_tolerance"]:
            report.failures.append(
                f"§a {name} round top overshoots by {rounds[name]} units, "
                f"expected {frame.overshoot} ± {tier['overshoot_tolerance']}")
    out["round_top_overshoot"] = rounds

    flats: dict[str, float] = {}
    for name in names:
        glyph = resolved[name]
        shape = _shape_of(name, outlines[name], glyph)
        raster = rasterize_shape(shape, x_height_px=MEASURE_PX)
        ink = raster.coverage >= 0.5
        left = _ink_bounds(outlines[name])[0]
        for terminal in glyph.terminals:
            limit = _on_limit(terminal.position[1], glyph)
            if terminal.style not in ("sheared", "teardrop") or limit is None:
                continue
            column = int(round((terminal.position[0] - left)
                               / glyph.frame.x_height * MEASURE_PX))
            column = min(max(column, 0), ink.shape[1] - 1)
            centre = raster.baseline_row - (terminal.position[1]
                                            / glyph.frame.x_height * MEASURE_PX)
            slack = float(glyph.style.stem_width) / glyph.frame.x_height \
                * MEASURE_PX
            rows = _terminal_run(ink[:, column], centre, slack)
            if rows is None:
                continue
            edge = (raster.baseline_row - float(rows[0])) / MEASURE_PX \
                * glyph.frame.x_height
            if limit < glyph.frame.x_height * 0.5:      # a foot, not a top
                edge = (raster.baseline_row - float(rows[1]) - 1.0) \
                    / MEASURE_PX * glyph.frame.x_height
            error = edge - limit
            flats[f"{name}.{terminal.id}"] = round(error, 2)
            if abs(error) <= tier["flat_tolerance"]:
                continue
            outward = 1.0 if limit >= glyph.frame.x_height * 0.5 else -1.0
            covered = (0.0 < error * outward
                       <= glyph.frame.overshoot + tier["flat_tolerance"])
            if covered:
                # §7.3 lets a round extreme pass the metric line by one
                # overshoot; where such a stroke overlaps a flat terminal's
                # column the column reads high without the terminal's own cut
                # plane being wrong.  Recorded, not failed — the cut plane
                # itself is checked structurally in tests/test_grotesque.py.
                report.notes.append(
                    f"§a {name}.{terminal.id}: flat cut terminal column reads "
                    f"{round(error, 2)} past the metric line, within the "
                    f"overshoot allowance — an overlapping round stroke covers "
                    f"this terminal")
                continue
            report.failures.append(
                f"§a {name}.{terminal.id}: flat cut terminal ink at "
                f"{round(edge, 2)}, metric line at {limit}")
    out["flat_terminal_error"] = flats
    return out


def _terminal_run(column: "np.ndarray", centre: float, slack: float
                  ) -> tuple[int, int] | None:
    """First and last row of the ink run this terminal's own stroke occupies.

Taking the whole column's topmost ink would only find the terminal's own
    edge when nothing else in the glyph shares the column: on i and j the
    tittle sits directly above the stem top, so the column's top ink is the
    *dot* and the stem's flat cut reads 179 units past the x-line.  Anchoring
    on the terminal's own node and walking the contiguous run through it
    restricts the measurement to the stroke that owns the terminal.
    """
    height = int(column.shape[0])
    if height == 0:
        return None
    start = min(max(int(round(centre)), 0), height - 1)
    if not column[start]:
        # the node sits on the metric line; the ink may start a row either way
        for step in range(1, int(slack) + 2):
            for probe in (start - step, start + step):
                if 0 <= probe < height and column[probe]:
                    start = probe
                    break
            else:
                continue
            break
        else:
            return None
    low = start
    while low - 1 >= 0 and column[low - 1]:
        low -= 1
    high = start
    while high + 1 < height and column[high + 1]:
        high += 1
    return (low, high)


def _on_limit(y: float, glyph: ResolvedGlyph, tolerance: float = 0.5
              ) -> float | None:
    """The frame limit ``y`` sits on, if any (baseline, x-line, cap, ...)."""
    frame = glyph.frame
    for limit in (frame.baseline, frame.x_height, frame.cap_height,
                  frame.ascender, frame.descender):
        if abs(y - limit) <= tolerance:
            return limit
    return None


def _counters(report: GateReport,
              reference: Mapping[str, Mapping[str, float]],
              tier: Mapping[str, object]) -> dict:
    """e's eye and a's bowl within ±10 % of the reference means."""
    out: dict[str, object] = {"reference": dict(reference), "per_glyph": {}}
    for name, row in report.glyphs.items():
        total = sum(counter["area_over_xheight2"]
                    for counter in row.get("counters", []))
        entry: dict[str, object] = {"total_area_over_xheight2": round(total, 5)}
        target = reference.get(name, {}).get("mean_area_over_xheight2")
        if target:
            entry["reference_mean"] = target
            entry["deviation"] = round(total / target - 1.0, 4)
        out["per_glyph"][name] = entry              # type: ignore[index]
        if target and name in COUNTER_GATE_GLYPHS:
            if abs(total / target - 1.0) > tier["counter_area_tolerance"]:
                report.failures.append(
                    f"counters: {name} area {round(total, 4)} deviates "
                    f"{entry['deviation']:+.1%} from the reference mean "
                    f"{target} (limit ±"
                    f"{tier['counter_area_tolerance']:.0%})")
    return out


# ---------------------------------------------------------------------------
# reporting
# ---------------------------------------------------------------------------

def markdown(report: GateReport) -> str:
    """The scores table as a human-readable markdown page."""
    lines: list[str] = []
    lines.append(f"# PheneType quality gates — {report.genome} / "
                 f"{report.renderer}")
    lines.append("")
    lines.append(f"References scored against: "
                 f"{', '.join(report.references) or 'none present'}")
    lines.append("")
    lines.append("## §a per-glyph shape (best of the references)")
    lines.append("")
    lines.append("| glyph | best | raw IoU | width-norm IoU | HD95 (xh) | "
                 "HDmax (xh) | ink width / xh | ink top | counters |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    for name in sorted(report.glyphs):
        row = report.glyphs[name]
        counters = ", ".join(f"{c['area_over_xheight2']:.4f}"
                             for c in row.get("counters", [])) or "—"
        lines.append(
            f"| {name} | {row.get('best', '—')} | {row.get('iou', '—')} | "
            f"{row.get('iou_width_normalized', '—')} | {row.get('hd95', '—')} | "
            f"{row.get('hd_max', '—')} | {row.get('ink_width_over_xheight')} | "
            f"{row.get('ink_top')} | {counters} |")
    lines.append("")
    if report.shape:
        thresholds = M4_THRESHOLDS
        lines.append("| §a aggregate | value | threshold | verdict |")
        lines.append("|---|---|---|---|")
        for key, comparator, threshold in (
                ("median_iou", ">=", thresholds["median_iou"]),
                ("min_iou", ">=", thresholds["min_iou"]),
                ("median_iou_width_normalized", ">=",
                 thresholds["median_iou_width_normalized"]),
                ("median_hd95", "<=", thresholds["median_hd95"]),
                ("max_hd95", "<=", thresholds["max_hd95"])):
            value = report.shape[key]
            ok = value >= threshold if comparator == ">=" else value <= threshold
            lines.append(f"| {key} | {value} | {comparator} {threshold} | "
                         f"{'PASS' if ok else 'FAIL'} |")
        lines.append("")

    lines.append("## §a structural sanity")
    lines.append("")
    for key, value in report.structural.items():
        lines.append(f"- `{key}`: {value}")
    lines.append("")

    lines.append("## Counter areas (÷ x-height²) vs the reference means")
    lines.append("")
    lines.append("| glyph | ours | reference mean | deviation |")
    lines.append("|---|---|---|---|")
    for name in sorted(report.counters.get("per_glyph", {})):
        entry = report.counters["per_glyph"][name]
        if not entry.get("reference_mean"):
            continue
        lines.append(f"| {name} | {entry['total_area_over_xheight2']} | "
                     f"{entry['reference_mean']} | "
                     f"{entry['deviation']:+.1%} |")
    lines.append("")

    lines.append("## §b junction density (1.5-stem window)")
    lines.append("")
    lines.append("| glyph | junction | kind | degree | ratio | band | verdict |")
    lines.append("|---|---|---|---|---|---|---|")
    for row in report.junctions.get("junctions", []):
        band = row["band"]
        lines.append(
            f"| {row['glyph']} | {row['junction']} | {row['kind']} | "
            f"{row['degree']} | {row['ratio']} | {band[0]}–{band[1]} | "
            f"{'PASS' if row['passed'] else 'FAIL — ' + row['note']} |")
    lines.append("")
    mean = report.junctions.get("mean_ratio")
    lines.append(f"mean ratio {mean}; naive-union signatures "
                 f"({junction_probe.NAIVE_SIGNATURE}+ at degree 3): "
                 f"{report.junctions.get('naive_signature') or 'none'}")
    lines.append("")

    if report.notes:
        lines.append("## Notes (measured, not gated)")
        lines.append("")
        for note in report.notes:
            lines.append(f"- {note}")
        lines.append("")

    lines.append("## Verdict")
    lines.append("")
    if report.passed:
        lines.append("All gates passed.")
    else:
        for failure in report.failures:
            lines.append(f"- FAIL: {failure}")
    lines.append("")
    return "\n".join(lines)


def write(report: GateReport, directory: Path | str) -> tuple[Path, ...]:
    """Write ``scores.json`` and ``scores.md`` into ``directory``."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    paths = (directory / "scores.json", directory / "scores.md")
    paths[0].write_text(report.to_json(), encoding="utf-8")
    paths[1].write_text(markdown(report), encoding="utf-8")
    return paths
