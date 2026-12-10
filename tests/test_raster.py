"""Rasterizer unit tests against shapes with analytically known answers."""

from __future__ import annotations

import hashlib
import math

import numpy as np
import pytest

from conftest import requires_collection_face, requires_replication_set
from phene_type.evaluate.raster import (
    GlyphShape,
    circle_contour,
    enclosed_labels,
    flatten_contours,
    label_components,
    load_font,
    polygon_contour,
    rasterize_contours,
    rasterize_shape,
    translate_contours,
)

SQUARE = polygon_contour([(0, 0), (100, 0), (100, 100), (0, 100)])
SQUARE_CW = polygon_contour([(0, 0), (0, 100), (100, 100), (100, 0)])


def _sha256(array: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(array).tobytes()).hexdigest()


# --- exact polygon fills ---------------------------------------------------

def test_axis_aligned_square_area_is_exact() -> None:
    coverage = rasterize_contours([SQUARE], width=200, height=100)
    assert coverage.sum() == pytest.approx(10_000.0, abs=1e-9)
    assert coverage[:, :100].min() == 1.0
    assert coverage[:, 100:].max() == 0.0


def test_clockwise_contour_still_fills_under_nonzero_rule() -> None:
    """Winding -1 is nonzero: contour direction alone must not empty a shape."""
    coverage = rasterize_contours([SQUARE_CW], width=200, height=100)
    assert coverage.sum() == pytest.approx(10_000.0, abs=1e-9)


def test_half_overlapping_squares_have_analytic_iou() -> None:
    a = rasterize_contours([SQUARE], width=200, height=100)
    b = rasterize_contours([SQUARE], width=200, height=100, tx=50.0)
    iou = np.minimum(a, b).sum() / np.maximum(a, b).sum()
    assert iou == pytest.approx(1.0 / 3.0, abs=1e-12)


def test_subpixel_offset_produces_partial_coverage() -> None:
    """Antialiasing has supersample**2 + 1 levels; a half-pixel shift shows it."""
    coverage = rasterize_contours([SQUARE], width=200, height=100, tx=0.5,
                                  supersample=4)
    column = coverage[:, 100]
    assert column.min() == pytest.approx(0.5)
    assert set(np.unique(coverage).tolist()) <= {i / 16 for i in range(17)}


# --- curves ----------------------------------------------------------------

def test_circle_area_matches_pi_r_squared() -> None:
    coverage = rasterize_contours([circle_contour(100, 100, 80)], width=200,
                                  height=200)
    assert coverage.sum() == pytest.approx(math.pi * 80 ** 2, rel=2e-3)


@pytest.mark.parametrize("flatness", [1.0, 0.25, 0.05])
def test_flattening_error_stays_within_tolerance(flatness: float) -> None:
    """The polyline must stay within ``flatness`` of the true Bezier curve."""
    curve = ((0.0, 0.0), (0.0, 800.0), (900.0, 800.0), (900.0, 0.0))
    polygon = flatten_contours([(curve, (curve[3], curve[3], curve[0], curve[0]))],
                               flatness=flatness)[0]
    t = np.linspace(0.0, 1.0, 20_001)[:, None]
    s = 1.0 - t
    control = np.array(curve)
    exact = (s ** 3 * control[0] + 3 * s ** 2 * t * control[1]
             + 3 * s * t ** 2 * control[2] + t ** 3 * control[3])
    arc = polygon[:np.argmax(polygon[:, 0]) + 1]          # the curved side only
    seg = arc[1:] - arc[:-1]
    length2 = (seg ** 2).sum(axis=1)
    rel = exact[:, None, :] - arc[None, :-1, :]
    u = np.clip((rel * seg[None, :, :]).sum(axis=2) / length2[None, :], 0.0, 1.0)
    foot = arc[None, :-1, :] + u[:, :, None] * seg[None, :, :]
    deviation = np.hypot(*(exact[:, None, :] - foot).transpose(2, 0, 1)).min(axis=1)
    assert deviation.max() <= flatness + 1e-9


# --- nonzero winding -------------------------------------------------------

def test_opposite_winding_nested_contours_make_a_hole() -> None:
    outer = circle_contour(100, 100, 80)
    inner = circle_contour(100, 100, 40, clockwise=True)
    coverage = rasterize_contours([outer, inner], width=200, height=200)
    assert coverage[100, 100] == 0.0
    assert coverage.sum() == pytest.approx(math.pi * (80 ** 2 - 40 ** 2), rel=2e-3)


def test_same_winding_nested_contours_make_no_hole() -> None:
    """Even-odd would punch a hole here; the nonzero rule must not."""
    outer = circle_contour(100, 100, 80)
    inner = circle_contour(100, 100, 40)
    coverage = rasterize_contours([outer, inner], width=200, height=200)
    assert coverage[100, 100] == 1.0
    assert coverage.sum() == pytest.approx(math.pi * 80 ** 2, rel=2e-3)


# --- determinism -----------------------------------------------------------

def test_repeated_rasterization_is_byte_identical() -> None:
    contours = [circle_contour(100, 100, 80), circle_contour(100, 100, 40, clockwise=True)]
    first = rasterize_contours(contours, width=200, height=200)
    second = rasterize_contours(contours, width=200, height=200)
    assert _sha256(first) == _sha256(second)


@pytest.mark.slow
@requires_replication_set
def test_glyph_rasterization_is_byte_identical_across_font_reloads(
        a_reference_path) -> None:
    """Any real face reopened from disk must rasterize to the same bytes.

    The face is whichever one the selection rule hands over first: the claim
    is about the rasterizer, not about a design.
    """
    hashes = set()
    for _ in range(2):
        font = load_font(a_reference_path, label="fit-set-face")
        hashes.add(_sha256(rasterize_shape(font.shape("g")).coverage))
    assert len(hashes) == 1


# --- x-height scaling and alignment ---------------------------------------

def test_x_height_maps_to_requested_pixel_height() -> None:
    shape = GlyphShape("box", (polygon_contour([(0, 0), (600, 0), (600, 1000),
                                                (0, 1000)]),), x_height=1000.0)
    raster = rasterize_shape(shape, x_height_px=512)
    assert raster.coverage.shape == (512, 308)
    assert raster.baseline_row == 512


def test_alignment_puts_ink_left_at_column_zero_and_baseline_at_its_row() -> None:
    contours = (polygon_contour([(250, -120), (450, -120), (450, 700), (250, 700)]),)
    raster = rasterize_shape(GlyphShape("bar", contours, x_height=1000.0),
                             x_height_px=512)
    assert raster.coverage[:, 0].max() == 1.0          # ink starts at x = 0
    assert raster.baseline_row == math.ceil(700 * 512 / 1000)
    below = raster.height - raster.baseline_row
    assert below == math.ceil(120 * 512 / 1000)


def test_horizontal_translation_leaves_the_raster_unchanged() -> None:
    """Alignment normalizes x, so a shifted input must rasterize identically."""
    base = GlyphShape("c", (circle_contour(300, 260, 240),), x_height=1000.0)
    moved = GlyphShape("c", translate_contours(base.contours, 317.5, 0.0),
                       x_height=1000.0)
    a = rasterize_shape(base).coverage
    b = rasterize_shape(moved).coverage
    assert a.shape == b.shape
    assert np.abs(a - b).max() < 1e-12


@pytest.mark.slow
@requires_replication_set
def test_font_x_height_drives_the_scale_not_the_upem(replication_fonts) -> None:
    """An 'x' tops out exactly at the x-height, so it must be 512 px tall.

    Run over EVERY role of the replication set, which is what makes the claim
    about the upem: the rule's faces span several units-per-em (the classes it
    covers do not agree on one), and every one of them still lands on 512.
    """
    assert replication_fonts
    assert len({font.upem for _role, font in replication_fonts}) > 1, \
        "the roles all share a upem, so this cannot distinguish the two scales"
    for role, font in replication_fonts:
        raster = rasterize_shape(font.shape("x"), x_height_px=512)
        ink_rows = np.nonzero(raster.coverage.sum(axis=1) > 0)[0]
        height_above_baseline = raster.baseline_row - int(ink_rows[0])
        assert height_above_baseline == pytest.approx(512, abs=1), role


@pytest.mark.slow
@requires_collection_face
def test_ttc_face_selection_by_name(collection_face) -> None:
    """A face read out of a COLLECTION by sub-family name, not by index.

    The manifest records the sub-family; the loader must find it and report
    the metrics of THAT face.  The numbers below are the ones this test has
    always asserted -- they are properties of whichever face the manifest's
    collection entry supplies, and they change only if that entry does.
    """
    assert collection_face.face_index == 0
    assert collection_face.upem == 2048
    assert collection_face.x_height == pytest.approx(1071.0)
    assert len(collection_face.contours("o")) == 2


# ---------------------------------------------------------------------------
# component labelling
# ---------------------------------------------------------------------------

def _flood_reference(mask: np.ndarray, seeds) -> np.ndarray:
    """The cell-by-cell 8-connected flood fill ``label_components`` replaced;
    kept here as the definition the labelling is held to."""
    height, width = mask.shape
    filled = np.zeros_like(mask, dtype=bool)
    stack = [seed for seed in seeds if mask[seed]]
    for seed in stack:
        filled[seed] = True
    while stack:
        row, col = stack.pop()
        for drow in (-1, 0, 1):
            for dcol in (-1, 0, 1):
                r, c = row + drow, col + dcol
                if 0 <= r < height and 0 <= c < width \
                        and mask[r, c] and not filled[r, c]:
                    filled[r, c] = True
                    stack.append((r, c))
    return filled


def _labels_reference(mask: np.ndarray) -> tuple[np.ndarray, int]:
    labels = np.zeros(mask.shape, dtype=np.int32)
    remaining = mask.copy()
    count = 0
    while remaining.any():
        row, col = (int(index) for index in np.argwhere(remaining)[0])
        component = _flood_reference(remaining, [(row, col)])
        count += 1
        labels[component] = count
        remaining &= ~component
    return labels, count


@pytest.mark.parametrize("density", [0.05, 0.3, 0.5, 0.7, 0.95])
def test_label_components_matches_a_flood_fill_cell_for_cell(
        density: float) -> None:
    rng = np.random.default_rng(7)
    for height, width in [(1, 1), (1, 9), (9, 1), (7, 11), (24, 17), (40, 40)]:
        mask = rng.random((height, width)) < density
        labels, count = label_components(mask)
        expected, expected_count = _labels_reference(mask)
        assert count == expected_count
        assert np.array_equal(labels, expected)


def test_label_components_joins_diagonal_neighbours_only_when_they_touch() -> None:
    mask = np.array([[1, 0, 0, 1],
                     [0, 1, 0, 0],
                     [0, 0, 0, 1]], dtype=bool)
    labels, count = label_components(mask)
    assert count == 3
    assert labels.tolist() == [[1, 0, 0, 2], [0, 1, 0, 0], [0, 0, 0, 3]]
    assert label_components(np.zeros((3, 4), dtype=bool))[1] == 0


def test_enclosed_labels_drops_what_the_border_reaches() -> None:
    background = np.ones((7, 7), dtype=bool)
    background[1:6, 1:6] = False          # a ring of ink ...
    background[2:5, 2:5] = True           # ... around one counter
    labels, enclosed = enclosed_labels(background)
    assert len(enclosed) == 1
    assert int((labels == enclosed[0]).sum()) == 9
    sea = _flood_reference(background, [(0, 0)])
    assert np.array_equal(labels == enclosed[0], background & ~sea)
