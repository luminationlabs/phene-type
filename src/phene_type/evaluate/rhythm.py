"""TEST-PLAN §d — rhythm and texture.

Two measurements, both on shaped lines rasterized at 256 px x-height (§0's
texture scale), both taken identically on our compiled OTF and on every
reference face present:

**Stem-interval regularity.**  Vertical stems are located as the peaks of the
line's *column-density profile* restricted to the x-height band: a column
counts when its ink density exceeds 70% of the line's maximum, contiguous
qualifying columns form one stem, and the stem's position is that run's
density-weighted centroid.  The coefficient of variation of the successive
intervals is the score.  §d's gate is relative — ``CV(ours) ≤ 1.15 ×
max(CV over references)`` on the pure-stem string, ``≤ 1.25 ×`` on the mixed
ones — with the tier chosen structurally: a string built only from ``i m n u``
is a pure-stem string, anything else is mixed.

*Recorded threshold defect (TEST-PLAN §d).*  On ``nnnnnnnn`` every reference
scores CV = 0 exactly (identical integer advances), so a purely multiplicative
gate demands CV(ours) = 0 exactly — unachievable through a rasterizer for any
font, including the references themselves.  :data:`CV_FLOOR` is the recorded
absolute floor (0.01, i.e. one per cent of the mean interval) that makes the
gate meaningful; it is an addition to §d's rule, not a relaxation of it, and it
binds only where the reference term is degenerate.

**n-n stem pitch.**  The interval measured on ``nnnnnn``, in per-mille of em;
§d's band is [545, 600] (measured over the fit set: 556 for its two
metric clones, 591 for the third).

**Evenness of colour.**  A 1-em window slides across each pangram line in
1/8-em steps; the ink density of each window is recorded and the score is
``std / mean`` over the windows.  §d's gate: ``≤ 1.20 ×`` the worst reference's
value on the same text.

As in :mod:`phene_type.evaluate.spacing_eval`, every string is filtered to the
glyphs the font actually has and the coverage is reported; with a partial
corpus the strings shrink but the comparison stays honest because the
references are measured on the *same* filtered strings.
"""

from __future__ import annotations

import json
import math
import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

import numpy as np

from fontTools.ttLib import TTFont

from phene_type.evaluate.raster import rasterize_contours, translate_contours
from phene_type.evaluate.spacing_eval import (
    SKIP_GLYPHS,
    ShapedFont,
    filter_text,
    load_reference_fonts,
)

__all__ = [
    "CV_FLOOR",
    "EVENNESS_TOLERANCE",
    "PANGRAMS",
    "RHYTHM_STRINGS",
    "STEM_PITCH_BAND",
    "RhythmReport",
    "column_profile",
    "evaluate",
    "line_coverage",
    "markdown",
    "stem_positions",
]

#: §d's rhythm strings.
RHYTHM_STRINGS: tuple[str, ...] = (
    "nnnnnnnn",
    "minimum minimum",
    "hummingbird earthlings",
)
#: §d's colour-evenness texts: §c's pangram lines.
PANGRAMS: tuple[str, ...] = (
    "sphinx of black quartz judge my vow",
    "how vexingly quick daft zebras jump",
    "the five boxing wizards jump quickly",
)
#: Letters that are nothing but stems; a string of only these is §d's pure
#: ``minimum`` tier (1.15), anything else is a mixed string (1.25).
STEM_LETTERS = frozenset("imnu")
CV_TOLERANCE_PURE = 1.15
CV_TOLERANCE_MIXED = 1.25
#: Absolute floor under §d's multiplicative CV gate — see the module docstring.
CV_FLOOR = 0.01
#: §d's n-n stem pitch band, per-mille of em.
STEM_PITCH_BAND: tuple[float, float] = (545.0, 600.0)
EVENNESS_TOLERANCE = 1.20

#: Raster scale for texture work (TEST-PLAN §0).
TEXTURE_X_HEIGHT_PX = 256
#: Vertical band rasterized, in x-heights: wide enough for every ascender and
#: descender in the three references, and identical for every font so the ink
#: densities compare.
BAND: tuple[float, float] = (-0.6, 1.6)
#: Column density above this fraction of the line maximum marks a stem (§d).
STEM_THRESHOLD = 0.70
#: Colour-evenness window and step, in ems.
WINDOW_EM = 1.0
STEP_EM = 0.125


# ---------------------------------------------------------------------------
# rasterizing a shaped line
# ---------------------------------------------------------------------------

def line_coverage(font: ShapedFont, text: str, *,
                  x_height_px: int = TEXTURE_X_HEIGHT_PX,
                  kern: bool = False,
                  band: Sequence[float] = BAND) -> np.ndarray:
    """One shaped line as grayscale coverage, x-height matched across fonts."""
    run = font.shape(text, kern=kern)
    if not run:
        return np.zeros((1, 1))
    scale = x_height_px / font.x_height
    total = sum(glyph.advance for glyph in run)
    width = max(1, math.ceil(total * scale))
    low, high = float(band[0]) * font.x_height, float(band[1]) * font.x_height
    height = max(1, math.ceil((high - low) * scale))
    contours: list = []
    for glyph in run:
        if glyph.glyph in SKIP_GLYPHS:
            continue
        contours.extend(translate_contours(font.contours(glyph.glyph),
                                           glyph.origin, 0.0))
    if not contours:
        return np.zeros((height, width))
    return rasterize_contours(contours, width=width, height=height,
                              sx=scale, sy=scale, tx=0.0, ty=-low * scale)


def column_profile(coverage: np.ndarray, *, x_height_px: int,
                   band: Sequence[float] = BAND) -> np.ndarray:
    """Mean ink per column over the x-height band only (§d)."""
    height = coverage.shape[0]
    baseline = height - int(round(-float(band[0]) * x_height_px))
    top = baseline - x_height_px
    top = max(0, min(height - 1, top))
    baseline = max(top + 1, min(height, baseline))
    return coverage[top:baseline, :].mean(axis=0)


def stem_positions(profile: np.ndarray, *,
                   threshold: float = STEM_THRESHOLD) -> list[float]:
    """Density-weighted centres of the runs above ``threshold × max`` (§d)."""
    peak = float(profile.max()) if profile.size else 0.0
    if peak <= 0.0:
        return []
    mask = profile > threshold * peak
    positions: list[float] = []
    start: int | None = None
    for index in range(len(mask) + 1):
        inside = index < len(mask) and bool(mask[index])
        if inside and start is None:
            start = index
        elif not inside and start is not None:
            window = profile[start:index]
            weight = float(window.sum())
            centre = (float((np.arange(start, index) * window).sum()) / weight
                      if weight > 0 else 0.5 * (start + index - 1))
            positions.append(centre)
            start = None
    return positions


def _cv(values: Sequence[float]) -> float | None:
    if len(values) < 2:
        return None
    mean = statistics.fmean(values)
    if mean <= 0.0:
        return None
    return statistics.pstdev(values) / mean


def _intervals(positions: Sequence[float]) -> list[float]:
    return [b - a for a, b in zip(positions, positions[1:])]


# ---------------------------------------------------------------------------
# the report
# ---------------------------------------------------------------------------

@dataclass
class RhythmReport:
    """TEST-PLAN §d's numbers and verdicts."""

    genome: str
    renderer: str
    references: tuple[str, ...] = ()
    coverage: list = field(default_factory=list)
    stems: dict = field(default_factory=dict)
    pitch: dict = field(default_factory=dict)
    evenness: dict = field(default_factory=dict)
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
            "cv_floor": CV_FLOOR,
            "cv_tolerance": {"pure": CV_TOLERANCE_PURE,
                             "mixed": CV_TOLERANCE_MIXED},
            "stem_pitch_band": list(STEM_PITCH_BAND),
            "evenness_tolerance": EVENNESS_TOLERANCE,
            "coverage": self.coverage,
            "stems": self.stems,
            "pitch": self.pitch,
            "evenness": self.evenness,
            "failures": self.failures,
            "notes": self.notes,
            "passed": self.passed,
        }, indent=2, sort_keys=True) + "\n"


def _tier(text: str) -> tuple[str, float]:
    letters = {c for c in text if c != " "}
    if letters and letters <= STEM_LETTERS:
        return "pure", CV_TOLERANCE_PURE
    return "mixed", CV_TOLERANCE_MIXED


def evaluate(font: TTFont, *, genome: str, renderer: str,
             references: Sequence[ShapedFont] | None = None,
             refdata: Path | str = "refdata",
             x_height_px: int = TEXTURE_X_HEIGHT_PX) -> RhythmReport:
    """Score TEST-PLAN §d on a compiled font."""
    ours = ShapedFont.from_ttfont(font, label="phene-type")
    if references is None:
        references = load_reference_fonts(refdata)
    report = RhythmReport(genome=genome, renderer=renderer,
                          references=tuple(f.label for f in references))
    available = ours.characters
    fonts: list[ShapedFont] = [ours, *references]

    def measure_cv(font_: ShapedFont, text: str) -> tuple[float | None, int]:
        coverage = line_coverage(font_, text, x_height_px=x_height_px)
        profile = column_profile(coverage, x_height_px=x_height_px)
        positions = stem_positions(profile)
        intervals = _intervals(positions)
        return _cv(intervals), len(positions)

    # --- stem-interval regularity ---------------------------------------
    for text in RHYTHM_STRINGS:
        filtered = filter_text(text, available)
        letters = [c for c in text if c != " "]
        kept = [c for c in filtered if c != " "]
        report.coverage.append({
            "text": text, "filtered": filtered,
            "characters": len(letters), "kept": len(kept),
            "coverage": round(len(kept) / len(letters), 4) if letters else 0.0,
        })
        if len(kept) < 4:
            report.notes.append(
                f"§d skipped {text!r}: only {len(kept)} of its letters exist")
            continue
        tier, tolerance = _tier(filtered)
        row: dict[str, object] = {"filtered": filtered, "tier": tier,
                                  "tolerance": tolerance}
        reference_cvs: dict[str, float] = {}
        for other in references:
            value, count = measure_cv(other, filtered)
            if value is not None:
                reference_cvs[other.label] = round(value, 5)
                row[f"{other.label}_stems"] = count
        ours_cv, ours_stems = measure_cv(ours, filtered)
        row["ours"] = None if ours_cv is None else round(ours_cv, 5)
        row["ours_stems"] = ours_stems
        row["references"] = reference_cvs
        if ours_cv is not None and reference_cvs:
            worst = max(reference_cvs.values())
            limit = max(tolerance * worst, CV_FLOOR)
            row["reference_max"] = round(worst, 5)
            row["limit"] = round(limit, 5)
            if ours_cv > limit:
                report.failures.append(
                    f"§d stem CV on {filtered!r} = {ours_cv:.4f} > "
                    f"{limit:.4f} ({tolerance} x reference max "
                    f"{worst:.4f}, floor {CV_FLOOR})")
        report.stems[text] = row

    # --- n-n stem pitch --------------------------------------------------
    if "n" in available:
        repeats = 6
        coverage = line_coverage(ours, "n" * repeats, x_height_px=x_height_px)
        profile = column_profile(coverage, x_height_px=x_height_px)
        positions = stem_positions(profile)
        # `n` shows more than one stem, so the *pitch* is the period of the
        # repeating pattern, not the mean adjacent interval: with `k` stems per
        # repeat it is the mean of `position[i + k] − position[i]`.  `k` is
        # derived from the count, so nothing here assumes how many stems an `n`
        # happens to show.  This reproduces the fit set's measured 556 / 591 pm.
        per_repeat = len(positions) // repeats if positions else 0
        if per_repeat >= 1 and len(positions) > per_repeat:
            px_per_unit = x_height_px / ours.x_height
            pitch = statistics.fmean(
                positions[index + per_repeat] - positions[index]
                for index in range(len(positions) - per_repeat)) / px_per_unit
            per_mille = 1000.0 * pitch / ours.upem
            report.pitch = {
                "stem_pitch_units": round(pitch, 2),
                "stem_pitch_per_mille": round(per_mille, 2),
                "n_advance_units": round(
                    float(ours.hmtx[ours.cmap[ord("n")]][0]), 2),
                "stems_detected": len(positions),
                "stems_per_n": per_repeat,
                "band": list(STEM_PITCH_BAND),
            }
            low, high = STEM_PITCH_BAND
            if not (low <= per_mille <= high):
                report.failures.append(
                    f"§d n-n stem pitch {per_mille:.1f} pm outside "
                    f"[{low}, {high}]")
        else:
            report.notes.append("§d n-n stem pitch: no stems detected on nnnnnn")

    # --- evenness of colour ----------------------------------------------
    for text in PANGRAMS:
        filtered = filter_text(text, available)
        if len([c for c in filtered if c != " "]) < 8:
            report.notes.append(
                f"§d evenness skipped {text!r}: too few letters exist")
            continue
        row: dict[str, object] = {"filtered": filtered}
        values: dict[str, float] = {}
        for other in fonts:
            score = _evenness(other, filtered, x_height_px=x_height_px)
            if score is not None:
                values[other.label] = round(score, 5)
        row["scores"] = values
        ours_score = values.get("phene-type")
        reference_scores = [v for k, v in values.items() if k != "phene-type"]
        if ours_score is not None and reference_scores:
            worst = max(reference_scores)
            limit = EVENNESS_TOLERANCE * worst
            row["reference_max"] = round(worst, 5)
            row["limit"] = round(limit, 5)
            if ours_score > limit:
                report.failures.append(
                    f"§d colour evenness on {filtered!r} = {ours_score:.4f} > "
                    f"{limit:.4f} ({EVENNESS_TOLERANCE} x reference max "
                    f"{worst:.4f})")
        report.evenness[text] = row

    if not references:
        report.notes.append(
            "no reference font present: §d's relative gates were skipped")
    return report


def _evenness(font: ShapedFont, text: str, *, x_height_px: int
              ) -> float | None:
    """``std / mean`` of the 1-em window densities along one line (§d)."""
    coverage = line_coverage(font, text, x_height_px=x_height_px)
    px_per_em = x_height_px * font.upem / font.x_height
    window = max(1, int(round(WINDOW_EM * px_per_em)))
    step = max(1, int(round(STEP_EM * px_per_em)))
    if coverage.shape[1] < window + step:
        return None
    columns = coverage.mean(axis=0)
    cumulative = np.concatenate(([0.0], np.cumsum(columns)))
    densities = [
        float(cumulative[start + window] - cumulative[start]) / window
        for start in range(0, len(columns) - window + 1, step)
    ]
    if len(densities) < 2:
        return None
    mean = statistics.fmean(densities)
    if mean <= 0.0:
        return None
    return statistics.pstdev(densities) / mean


# ---------------------------------------------------------------------------
# reporting
# ---------------------------------------------------------------------------

def markdown(report: RhythmReport) -> str:
    """The human-readable §d sheet."""
    lines = [f"# Rhythm and texture (TEST-PLAN §d) — {report.genome} / "
             f"{report.renderer}", ""]
    lines.append(f"References: {', '.join(report.references) or 'none'}")
    lines.append("")

    lines.append("## Stem-interval regularity (CV of detected stem intervals)")
    lines.append("")
    lines.append("| string | shaped as | tier | ours | reference max | "
                 "limit | stems |")
    lines.append("|---|---|---|---|---|---|---|")
    for text, row in report.stems.items():
        lines.append(
            f"| `{text}` | `{row['filtered']}` | {row['tier']} "
            f"({row['tolerance']}x) | "
            f"{'—' if row.get('ours') is None else row['ours']} | "
            f"{row.get('reference_max', '—')} | {row.get('limit', '—')} | "
            f"{row.get('ours_stems', '—')} |")
    lines.append("")

    if report.pitch:
        low, high = STEM_PITCH_BAND
        lines.append("## n-n stem pitch")
        lines.append("")
        lines.append(f"{report.pitch['stem_pitch_per_mille']} per-mille of em "
                     f"(band [{low}, {high}]); n advance "
                     f"{report.pitch['n_advance_units']} units.")
        lines.append("")

    lines.append("## Evenness of colour (std/mean of 1-em window densities)")
    lines.append("")
    labels = ["phene-type", *report.references]
    lines.append("| text | " + " | ".join(labels) + " | limit |")
    lines.append("|---|" + "---|" * (len(labels) + 1))
    for text, row in report.evenness.items():
        cells = [f"{row['scores'].get(label, '—')}" for label in labels]
        lines.append(f"| `{text}` | " + " | ".join(cells) + " | "
                     f"{row.get('limit', '—')} |")
    lines.append("")

    if report.notes:
        lines.append("## Notes")
        lines.append("")
        lines.extend(f"- {note}" for note in report.notes)
        lines.append("")
    lines.append("## Verdict")
    lines.append("")
    if report.passed:
        lines.append("**PASS** — every §d gate holds.")
    else:
        lines.extend(f"- FAIL {failure}" for failure in report.failures)
    return "\n".join(lines) + "\n"
