"""Shape-metric unit tests: synthetic shapes with analytically known scores."""

from __future__ import annotations

import dataclasses
import math

import numpy as np
import pytest

from conftest import requires_replication_set, requires_v1_fit_set
from phene_type.evaluate.raster import (
    GlyphShape,
    circle_contour,
    polygon_contour,
    rasterize_contours,
    rasterize_shape,
    translate_contours,
)
from phene_type.evaluate.shape import (
    aligned_coverage,
    compare_glyphs,
    hausdorff,
    ink_width,
    outline_samples,
    soft_iou,
)


def _box(width: float, height: float = 1000.0, *, y0: float = 0.0,
         name: str = "box") -> GlyphShape:
    contour = polygon_contour([(0, y0), (width, y0), (width, y0 + height),
                               (0, y0 + height)])
    return GlyphShape(name, (contour,), x_height=1000.0)


SQUARE = _box(1000.0, name="square")
CIRCLE = GlyphShape("circle", (circle_contour(500, 500, 500),), x_height=1000.0)


# --- soft IoU --------------------------------------------------------------

def test_identical_glyph_scores_perfectly() -> None:
    result = compare_glyphs(SQUARE, SQUARE)
    assert result.iou == 1.0
    assert result.iou_width_normalized == 1.0
    assert result.hd95 == 0.0
    assert result.hd_max == 0.0
    assert result.ink_width_ratio == pytest.approx(1.0)


def test_half_overlapping_squares_have_analytic_soft_iou() -> None:
    contour = polygon_contour([(0, 0), (100, 0), (100, 100), (0, 100)])
    a = rasterize_contours([contour], width=200, height=100)
    b = rasterize_contours([contour], width=200, height=100, tx=50.0)
    assert soft_iou(a, b) == pytest.approx(1.0 / 3.0, abs=1e-12)


def test_soft_iou_is_the_grayscale_generalisation_of_jaccard() -> None:
    a = np.array([[1.0, 0.5, 0.0]])
    b = np.array([[0.5, 0.5, 1.0]])
    assert soft_iou(a, b) == pytest.approx(1.0 / 2.5)


def test_narrower_glyph_loses_exactly_its_missing_width() -> None:
    """A 625-unit box inside a 1000-unit box: intersection/union = 0.625.

    625 units is 320 px at the default x-height, an exact multiple of the
    supersample grid, so the expected value is reachable without quantization
    slack.
    """
    result = compare_glyphs(_box(625.0), SQUARE)
    assert result.iou == pytest.approx(0.625, abs=1e-12)
    assert result.ink_width_ratio == pytest.approx(1.6)


def test_width_normalisation_removes_pure_proportion_error() -> None:
    result = compare_glyphs(_box(625.0), SQUARE)
    assert result.iou_width_normalized == pytest.approx(1.0, abs=1e-12)


def test_vertical_offset_is_penalised_because_baselines_are_aligned() -> None:
    """TEST-PLAN §0 aligns baselines, never ink tops: a raised glyph must lose."""
    raised = _box(1000.0, y0=250.0)
    assert compare_glyphs(raised, SQUARE).iou == pytest.approx(0.6, abs=1e-9)


# --- Hausdorff -------------------------------------------------------------

def test_circle_in_square_hausdorff_matches_the_corner_distance() -> None:
    """HDmax is the square's corner-to-incircle gap: r(sqrt(2) - 1) per x-height."""
    expected = 0.5 * (math.sqrt(2.0) - 1.0)
    hd95, hd_max = hausdorff(
        outline_samples(SQUARE, samples_per_contour=4000),
        outline_samples(CIRCLE, samples_per_contour=4000),
    )
    assert hd_max == pytest.approx(expected, abs=2e-3)
    assert 0.0 < hd95 < hd_max


def test_hausdorff_is_symmetric() -> None:
    a = outline_samples(SQUARE, samples_per_contour=400)
    b = outline_samples(CIRCLE, samples_per_contour=400)
    assert hausdorff(a, b) == hausdorff(b, a)


def test_hausdorff_is_reported_in_x_height_units() -> None:
    """Doubling the design units with the x-height must not move the number."""
    doubled = GlyphShape("square2", translate_contours(
        tuple(tuple(tuple((x * 2, y * 2) for x, y in seg) for seg in c)
              for c in SQUARE.contours), 0.0, 0.0), x_height=2000.0)
    small = outline_samples(SQUARE, samples_per_contour=800)
    big = outline_samples(doubled, samples_per_contour=800)
    assert np.abs(small - big).max() < 1e-9


def test_outline_samples_honour_the_minimum_sample_count() -> None:
    donut = GlyphShape("o", (circle_contour(500, 500, 500),
                             circle_contour(500, 500, 250, clockwise=True)),
                       x_height=1000.0)
    assert outline_samples(donut, samples_per_contour=400).shape == (800, 2)


# --- alignment invariance --------------------------------------------------

def test_horizontal_translation_does_not_change_any_score() -> None:
    moved = GlyphShape("circle", translate_contours(CIRCLE.contours, 317.5, 0.0),
                       x_height=1000.0)
    for a, b in ((moved, SQUARE), (SQUARE, moved)):
        shifted = dataclasses.astuple(compare_glyphs(a, b))
        original = dataclasses.astuple(
            compare_glyphs(CIRCLE if a is moved else SQUARE,
                           SQUARE if a is moved else CIRCLE))
        assert shifted == pytest.approx(original, abs=1e-12)


def test_aligned_coverage_pads_without_resampling() -> None:
    tall = rasterize_shape(_box(400.0, 1400.0))
    short = rasterize_shape(_box(900.0, 600.0))
    a, b = aligned_coverage(tall, short)
    assert a.shape == b.shape
    assert a.sum() == pytest.approx(tall.coverage.sum())
    assert b.sum() == pytest.approx(short.coverage.sum())


def test_ink_width_is_measured_in_x_heights() -> None:
    assert ink_width(_box(600.0)) == pytest.approx(0.6, abs=1e-9)


# --- reference fonts -------------------------------------------------------

#: The letters most likely to expose a difference between two close designs.
_CLONE_LETTERS = "aenos"


def _pair_comparisons(fonts):
    """``{(label, label): {char: Comparison}}`` for every pair of *fonts*."""
    out = {}
    for i, (left_label, left) in enumerate(fonts):
        for right_label, right in fonts[i + 1:]:
            out[(left_label, right_label)] = {
                c: compare_glyphs(left.shape(c), right.shape(c))
                for c in _CLONE_LETTERS
            }
    return out


def _closest_pair(comparisons):
    """The pair with the highest mean IoU -- the near-clone pair, by measure.

    The pair is FOUND, not named: no test may say which two faces of the v1
    fit set are near-clones of each other, and none has to -- the metric
    under test identifies them.
    """
    return max(comparisons,
               key=lambda key: sum(c.iou for c in comparisons[key].values()))


@pytest.mark.slow
@requires_v1_fit_set
def test_the_v1_fit_set_holds_a_near_clone_pair(v1_fit_fonts) -> None:
    """The clone claim, on the letters most likely to expose a difference.

    Two of the v1 fit set's three faces are near-clones of one another, and
    that closeness is why the spread over the set is as narrow as it is.  They are close but not identical: ``a`` and ``s`` carry one of the
    two's spur and its squarer terminals, so the floor sits well below the
    ``n`` score.  The numbers are the ones this test has always asserted.
    """
    assert len(v1_fit_fonts) >= 2
    comparisons = _pair_comparisons(v1_fit_fonts)
    scores = {c: result.iou
              for c, result in comparisons[_closest_pair(comparisons)].items()}
    assert min(scores.values()) > 0.84, scores
    assert scores["n"] > 0.95, scores


@pytest.mark.slow
@requires_v1_fit_set
def test_the_third_face_is_further_from_either_clone(v1_fit_fonts) -> None:
    """The near-clone pair beats every other pair of the set, letter by letter.

    Asserted over BOTH of the remaining pairs rather than one, which is the
    stronger of the two statements and names no face.
    """
    assert len(v1_fit_fonts) >= 3, "no third face to be further away"
    comparisons = _pair_comparisons(v1_fit_fonts)
    clone_pair = _closest_pair(comparisons)
    for pair, results in comparisons.items():
        if pair == clone_pair:
            continue
        for char in _CLONE_LETTERS:
            clone = comparisons[clone_pair][char]
            other = results[char]
            assert other.iou < clone.iou, (pair, char)
            assert other.hd95 > clone.hd95, (pair, char)


@pytest.mark.slow
@requires_replication_set
def test_self_comparison_of_a_real_glyph_is_exact(a_reference_face) -> None:
    result = compare_glyphs(a_reference_face.shape("g"),
                            a_reference_face.shape("g"))
    assert result.iou == 1.0
    assert result.hd_max == 0.0


# ---------------------------------------------------------------------------
# evaluator scoping (TEST-PLAN §a) and the flat-terminal probe
# ---------------------------------------------------------------------------

def test_a_aggregates_gate_letters_and_only_letters() -> None:
    """TEST-PLAN §a: punctuation is scored and reported but does not gate.

    The references disagree about a comma far more than about any letter — ours
    scores 0.50 best-of-three against them — and §a says plainly that "a comma
    is not a letterform benchmark".  The set widens to A-Z and 0-9 by the
    same rule, so the predicate is "alphanumeric", not a letter list.
    """
    from phene_type.evaluate.gates import gates_shape_aggregate

    for character in ("a", "z", "m", "A", "Z", "0", "9"):
        assert gates_shape_aggregate(character), character
    for character in (".", ",", ";", "-", " ", None, "period"):
        assert not gates_shape_aggregate(character), character


def test_flat_terminal_probe_reads_the_terminal_s_own_stroke() -> None:
    """The probe walks the ink run through the terminal's node, not the whole
    column: on i and j the tittle shares the stem's column, and taking the
    column's topmost ink reported the stem's flat cut 179 units past the
    x-line — a false positive, not a renderer defect.
    """
    import numpy as np

    from phene_type.evaluate.gates import _terminal_run

    column = np.zeros(40, dtype=bool)
    column[4:8] = True        # a tittle, well above the stem
    column[16:30] = True      # the stem the terminal belongs to
    assert _terminal_run(column, 16.0, 4.0) == (16, 29)
    assert _terminal_run(column, 15.4, 4.0) == (16, 29)   # node just off the ink
    assert _terminal_run(column, 5.0, 4.0) == (4, 7)      # the tittle's own run
    assert _terminal_run(np.zeros(40, dtype=bool), 16.0, 4.0) is None
