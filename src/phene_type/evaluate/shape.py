"""Per-glyph shape-comparison metrics (TEST-PLAN §a).

All metrics compare two :class:`~phene_type.evaluate.raster.GlyphShape` objects
under the alignment TEST-PLAN §0 fixes: **scale is per-font**, set so each
font's own x-height maps to the same pixel height; **baselines are aligned**;
and each glyph is translated so its ink bounding box's left edge is at x = 0.
Nothing here normalizes per glyph, so a glyph that is too wide or sits too low
is penalized, which is the point.

Units
-----
IoU is dimensionless in ``[0, 1]``.  Hausdorff distances are reported in units
of x-height (1.0 = one x-height), independent of the raster resolution.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from phene_type.evaluate.raster import (
    DEFAULT_FLATNESS_PX,
    DEFAULT_SUPERSAMPLE,
    DEFAULT_X_HEIGHT_PX,
    GlyphShape,
    Raster,
    flatten_contours,
    polygon_bounds,
    rasterize_shape,
)

__all__ = [
    "DEFAULT_SAMPLES_PER_CONTOUR",
    "ShapeComparison",
    "aligned_coverage",
    "compare_glyphs",
    "hausdorff",
    "ink_width",
    "outline_samples",
    "soft_iou",
]

#: TEST-PLAN §a requires ≥ 400 outline samples per contour.
DEFAULT_SAMPLES_PER_CONTOUR = 400
#: Block size for the pairwise distance matrix, bounding peak memory.
_DISTANCE_CHUNK = 512


@dataclass(frozen=True)
class ShapeComparison:
    """Result of comparing two glyphs at matched x-height.

    ``iou`` and ``iou_width_normalized`` are soft IoU in ``[0, 1]``; ``hd95``
    and ``hd_max`` are in units of x-height; ``ink_width_ratio`` is the second
    glyph's ink width over the first's, both in x-height units, i.e. the
    horizontal factor applied to the first glyph for the width-normalized IoU.
    """

    iou: float
    iou_width_normalized: float
    hd95: float
    hd_max: float
    ink_width_ratio: float


# ---------------------------------------------------------------------------
# raster metrics
# ---------------------------------------------------------------------------

def aligned_coverage(a: Raster, b: Raster) -> tuple[np.ndarray, np.ndarray]:
    """Pad two rasters onto one canvas: baselines on the same row, x = 0 shared.

    Both rasters already have their ink bounding box's left edge at column 0
    (:func:`~phene_type.evaluate.raster.rasterize_shape`), so only zero padding is
    needed — no resampling, hence no interpolation error.
    """
    above = max(a.baseline_row, b.baseline_row)
    below = max(a.height - a.baseline_row, b.height - b.baseline_row)
    width = max(a.width, b.width)
    out = []
    for raster in (a, b):
        canvas = np.zeros((above + below, width), dtype=np.float64)
        top = above - raster.baseline_row
        canvas[top:top + raster.height, :raster.width] = raster.coverage
        out.append(canvas)
    return out[0], out[1]


def soft_iou(a: np.ndarray, b: np.ndarray) -> float:
    """Soft intersection-over-union: ``Σ min(a, b) / Σ max(a, b)``.

    The grayscale generalization of IoU used by TEST-PLAN §a; on binary input
    it reduces to the ordinary Jaccard index.  Returns 0.0 when both rasters
    are empty (no ink to agree on).
    """
    if a.shape != b.shape:
        raise ValueError(f"raster shapes differ: {a.shape} vs {b.shape}")
    union = float(np.maximum(a, b).sum())
    if union <= 0.0:
        return 0.0
    return float(np.minimum(a, b).sum()) / union


def ink_width(shape: GlyphShape, *, flatness: float = 1e-4) -> float:
    """Ink bounding-box width in units of the glyph's own font x-height."""
    scale = 1.0 / shape.x_height
    polygons = flatten_contours(shape.contours, sx=scale, sy=scale,
                                flatness=flatness)
    if not polygons:
        return 0.0
    xmin, _, xmax, _ = polygon_bounds(polygons)
    return xmax - xmin


# ---------------------------------------------------------------------------
# outline metrics
# ---------------------------------------------------------------------------

def outline_samples(shape: GlyphShape, *,
                    samples_per_contour: int = DEFAULT_SAMPLES_PER_CONTOUR,
                    x_height_px: float = DEFAULT_X_HEIGHT_PX,
                    flatness_px: float = DEFAULT_FLATNESS_PX) -> np.ndarray:
    """Points sampled uniformly by arc length along the outline.

    Coordinates are in units of x-height and aligned exactly as the rasters
    are (ink bounding box's left edge at x = 0, baseline at y = 0), so raster
    and outline metrics describe the same superposition.  ``flatness_px`` is
    interpreted at ``x_height_px``, i.e. the polygonization is as accurate as
    the raster's.  Returns an ``(N, 2)`` array.
    """
    if samples_per_contour < 1:
        raise ValueError("samples_per_contour must be >= 1")
    scale = 1.0 / shape.x_height
    polygons = flatten_contours(shape.contours, sx=scale, sy=scale,
                                flatness=flatness_px / x_height_px)
    if not polygons:
        return np.zeros((0, 2), dtype=np.float64)
    xmin, _, _, _ = polygon_bounds(polygons)

    sampled: list[np.ndarray] = []
    for polygon in polygons:
        closed = np.vstack([polygon, polygon[:1]])
        steps = np.hypot(np.diff(closed[:, 0]), np.diff(closed[:, 1]))
        keep = steps > 0.0
        if not keep.any():
            continue
        closed = np.vstack([closed[:-1][keep], closed[:1]])
        steps = steps[keep]
        arc = np.concatenate([[0.0], np.cumsum(steps)])
        targets = np.arange(samples_per_contour) * (arc[-1] / samples_per_contour)
        points = np.empty((samples_per_contour, 2), dtype=np.float64)
        points[:, 0] = np.interp(targets, arc, closed[:, 0]) - xmin
        points[:, 1] = np.interp(targets, arc, closed[:, 1])
        sampled.append(points)
    if not sampled:
        return np.zeros((0, 2), dtype=np.float64)
    return np.concatenate(sampled, axis=0)


def _directed_distances(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """For each point of ``a``, the distance to the nearest point of ``b``."""
    out = np.empty(a.shape[0], dtype=np.float64)
    for start in range(0, a.shape[0], _DISTANCE_CHUNK):
        block = a[start:start + _DISTANCE_CHUNK]
        d2 = ((block[:, None, 0] - b[None, :, 0]) ** 2
              + (block[:, None, 1] - b[None, :, 1]) ** 2)
        out[start:start + block.shape[0]] = np.sqrt(d2.min(axis=1))
    return out


def hausdorff(a_points: np.ndarray, b_points: np.ndarray, *,
              percentile: float = 95.0) -> tuple[float, float]:
    """Symmetric Hausdorff distance as ``(HD95, HDmax)``, in x-height units.

    Both directed nearest-neighbour distance sets (a→b and b→a) are pooled and
    the percentile is taken over that union, so neither direction can hide a
    discrepancy.  ``HDmax`` is the classic symmetric Hausdorff distance.
    """
    if a_points.shape[0] == 0 or b_points.shape[0] == 0:
        raise ValueError("Hausdorff needs points on both outlines")
    pooled = np.concatenate([_directed_distances(a_points, b_points),
                             _directed_distances(b_points, a_points)])
    return float(np.percentile(pooled, percentile)), float(pooled.max())


# ---------------------------------------------------------------------------
# combined comparison
# ---------------------------------------------------------------------------

def compare_glyphs(a: GlyphShape, b: GlyphShape, *,
                   x_height_px: float = DEFAULT_X_HEIGHT_PX,
                   supersample: int = DEFAULT_SUPERSAMPLE,
                   samples_per_contour: int = DEFAULT_SAMPLES_PER_CONTOUR,
                   percentile: float = 95.0) -> ShapeComparison:
    """Full TEST-PLAN §a metric set for glyph ``a`` measured against glyph ``b``.

    ``a`` is the candidate and ``b`` the reference: the width-normalized IoU
    stretches ``a`` horizontally until its ink width matches ``b``'s, which
    separates proportion error from shape error.
    """
    raster_a = rasterize_shape(a, x_height_px=x_height_px, supersample=supersample)
    raster_b = rasterize_shape(b, x_height_px=x_height_px, supersample=supersample)
    iou = soft_iou(*aligned_coverage(raster_a, raster_b))

    width_a, width_b = ink_width(a), ink_width(b)
    ratio = width_b / width_a if width_a > 0.0 else 0.0
    if ratio > 0.0 and abs(ratio - 1.0) > 1e-12:
        stretched = rasterize_shape(a, x_height_px=x_height_px, x_scale=ratio,
                                    supersample=supersample)
        iou_wn = soft_iou(*aligned_coverage(stretched, raster_b))
    else:
        iou_wn = iou

    hd95, hd_max = hausdorff(
        outline_samples(a, samples_per_contour=samples_per_contour,
                        x_height_px=x_height_px),
        outline_samples(b, samples_per_contour=samples_per_contour,
                        x_height_px=x_height_px),
        percentile=percentile,
    )
    return ShapeComparison(iou=iou, iou_width_normalized=iou_wn, hd95=hd95,
                           hd_max=hd_max, ink_width_ratio=ratio)
