"""Deterministic rasterization of glyph outlines (TEST-PLAN §0).

Coordinate conventions
----------------------
design space
    Font units as stored in the font file: x to the right, y up, y = 0 on the
    baseline.  Every :class:`CubicContour` in this module is in design space.
pixel space
    Device pixels: x to the right, y **up**, origin at the bottom-left corner
    of the image.  A design point ``(x, y)`` maps to
    ``(x * sx + tx, y * sy + ty)``.
array space
    ``numpy`` indexing ``[row, col]`` with row 0 at the *top* of the image.

Rasterization fills the outline directly under the **nonzero winding rule**
at ``supersample × supersample`` sample points per output pixel (sample
centres, exact analytic span endpoints in x), then box-averages to grayscale
coverage in ``[0, 1]``.  There is no font engine, no hinting and no dropout
control, so the result is a pure function of the outline data and is
byte-identical across runs on the same machine.

Curves are flattened to polygons *after* the transform, so the flatness
tolerance is expressed in output pixels.  ``TEST-PLAN`` §0 requires ≤ 0.25 px;
the default here is tighter (see :data:`DEFAULT_FLATNESS_PX`) because chord
flattening error is one-sided and would otherwise bias IoU by a few tenths of
a percent.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

import numpy as np
from fontTools.pens.basePen import BasePen
from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTCollection, TTFont

__all__ = [
    "CubicContour",
    "CubicSegment",
    "DEFAULT_FLATNESS_PX",
    "DEFAULT_SUPERSAMPLE",
    "DEFAULT_X_HEIGHT_PX",
    "GlyphShape",
    "Point",
    "Raster",
    "ReferenceFont",
    "circle_contour",
    "enclosed_components",
    "flatten_contours",
    "load_font",
    "polygon_bounds",
    "polygon_contour",
    "rasterize_contours",
    "rasterize_shape",
    "translate_contours",
]

Point = tuple[float, float]
#: ``(p0, c1, c2, p3)`` — a cubic Bézier segment, endpoints included.
CubicSegment = tuple[Point, Point, Point, Point]
#: A closed contour: consecutive segments share endpoints, last joins first.
CubicContour = tuple[CubicSegment, ...]

#: x-height in pixels used for shape work (TEST-PLAN §0).
DEFAULT_X_HEIGHT_PX = 512
#: Linear supersampling factor; coverage has ``supersample**2 + 1`` levels.
DEFAULT_SUPERSAMPLE = 4
#: Max chord deviation of the flattened polygon from the true curve, in
#: *output* pixels.  TEST-PLAN §0 allows ≤ 0.25; we use less.
DEFAULT_FLATNESS_PX = 0.05

#: Circle-from-cubics control-point ratio (max radial error ~2.7e-4 · r).
_KAPPA = 0.5522847498307936
_MAX_FLATTEN_STEPS = 4096
#: Element budget for one scanline chunk, bounding peak memory.
_CHUNK_BUDGET = 4_000_000


# ---------------------------------------------------------------------------
# outline extraction
# ---------------------------------------------------------------------------

class _CubicPen(BasePen):
    """Pen collecting every contour as a closed chain of cubic Bézier segments.

    Straight lines become cubics with control points at the 1/3 and 2/3 marks
    (an exact reparametrization), TrueType quadratics are converted to cubics
    by :class:`~fontTools.pens.basePen.BasePen`, and composite glyphs are
    decomposed.  Contours left open by the source are closed with a straight
    segment, which is what a filler must assume anyway.
    """

    def __init__(self, glyph_set) -> None:
        super().__init__(glyph_set)
        self.contours: list[CubicContour] = []
        self._segments: list[CubicSegment] = []
        self._start: Point | None = None
        self._current: Point | None = None

    def _moveTo(self, pt) -> None:
        self._finish()
        self._start = (float(pt[0]), float(pt[1]))
        self._current = self._start

    def _lineTo(self, pt) -> None:
        self._line_segment((float(pt[0]), float(pt[1])))

    def _curveToOne(self, pt1, pt2, pt3) -> None:
        assert self._current is not None
        p3 = (float(pt3[0]), float(pt3[1]))
        self._segments.append((
            self._current,
            (float(pt1[0]), float(pt1[1])),
            (float(pt2[0]), float(pt2[1])),
            p3,
        ))
        self._current = p3

    def _closePath(self) -> None:
        self._finish()

    def _endPath(self) -> None:
        self._finish()

    def _line_segment(self, p3: Point) -> None:
        assert self._current is not None
        p0 = self._current
        dx = p3[0] - p0[0]
        dy = p3[1] - p0[1]
        c1 = (p0[0] + dx / 3.0, p0[1] + dy / 3.0)
        c2 = (p0[0] + 2.0 * dx / 3.0, p0[1] + 2.0 * dy / 3.0)
        self._segments.append((p0, c1, c2, p3))
        self._current = p3

    def _finish(self) -> None:
        if self._start is not None and self._current is not None:
            if self._current != self._start:
                self._line_segment(self._start)
            if self._segments:
                self.contours.append(tuple(self._segments))
        self._segments = []
        self._start = None
        self._current = None


@dataclass(frozen=True)
class GlyphShape:
    """One glyph's outlines plus the x-height of the font they came from.

    ``contours`` are in design space (font units).  ``x_height`` is in the same
    units and is what every scale in this package is matched on: TEST-PLAN §0
    requires the *font's own* x-height to set the scale, never a per-glyph
    normalization.
    """

    name: str
    contours: tuple[CubicContour, ...]
    x_height: float
    upem: int = 1000
    source: str = ""


class ReferenceFont:
    """A single font face opened for outline extraction.

    Handles TTF (``glyf``), OTF (``CFF``/``CFF2``) and TrueType collections.
    """

    def __init__(self, ttfont: TTFont, *, path: Path, face_index: int,
                 label: str) -> None:
        self.ttfont = ttfont
        self.path = path
        self.face_index = face_index
        self.label = label
        self._glyph_set = ttfont.getGlyphSet()
        self._cmap = ttfont.getBestCmap()
        self.upem = int(ttfont["head"].unitsPerEm)
        self.x_height = self._measure_x_height()

    def __repr__(self) -> str:  # pragma: no cover - diagnostics only
        return (f"ReferenceFont({self.label!r}, upem={self.upem}, "
                f"x_height={self.x_height:g})")

    def _measure_x_height(self) -> float:
        """x-height in design units: ``OS/2.sxHeight`` if present, else ink top of ``x``."""
        os2 = self.ttfont.get("OS_2")
        if os2 is not None and getattr(os2, "version", 0) >= 2:
            value = getattr(os2, "sxHeight", 0) or 0
            if value > 0:
                return float(value)
        name = self.glyph_name("x")
        pen = BoundsPen(self._glyph_set)
        self._glyph_set[name].draw(pen)
        if pen.bounds is None:
            raise ValueError(f"{self.label}: cannot measure x-height, 'x' is empty")
        return float(pen.bounds[3])

    #: Corpus glyph names that are words, not characters (punctuation).
    _NAMED_GLYPHS = {"period": ".", "comma": ",", "space": " "}

    def glyph_name(self, char: str) -> str:
        """Glyph name for a character or a named corpus glyph (period, comma)."""
        char = self._NAMED_GLYPHS.get(char, char)
        try:
            return self._cmap[ord(char)]
        except KeyError as exc:
            raise KeyError(f"{self.label}: no glyph for {char!r}") from exc

    def contours(self, char: str) -> tuple[CubicContour, ...]:
        """Design-space cubic contours for ``char``, components decomposed."""
        pen = _CubicPen(self._glyph_set)
        self._glyph_set[self.glyph_name(char)].draw(pen)
        return tuple(pen.contours)

    def shape(self, char: str) -> GlyphShape:
        """This font's :class:`GlyphShape` for ``char``."""
        return GlyphShape(
            name=char,
            contours=self.contours(char),
            x_height=self.x_height,
            upem=self.upem,
            source=self.label,
        )


def _collection_faces(path: Path) -> list[dict[str, object]]:
    with TTCollection(str(path), lazy=True) as collection:
        return [
            {
                "index": i,
                "family": font["name"].getDebugName(1),
                "subfamily": font["name"].getDebugName(2),
                "full_name": font["name"].getDebugName(4),
            }
            for i, font in enumerate(collection.fonts)
        ]


def load_font(path: str | Path, *, family: str | None = None,
              subfamily: str = "Regular", face_index: int | None = None,
              label: str | None = None) -> ReferenceFont:
    """Open a font face from a ``.ttf``, ``.otf`` or ``.ttc`` file.

    For a collection, either give ``face_index`` outright or name the face with
    ``family``/``subfamily``; for a single-face file both are ignored beyond a
    ``face_index`` of 0.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(path)
    is_collection = path.suffix.lower() == ".ttc"
    if not is_collection:
        index = 0 if face_index is None else int(face_index)
        font = TTFont(str(path), fontNumber=index, lazy=False)
    else:
        if face_index is None:
            faces = _collection_faces(path)
            match = next(
                (f for f in faces
                 if (family is None or f["family"] == family)
                 and f["subfamily"] == subfamily),
                None,
            )
            if match is None:
                have = ", ".join(f"{f['family']}/{f['subfamily']}" for f in faces)
                raise ValueError(
                    f"no face {family!r}/{subfamily!r} in {path}; have: {have}")
            index = int(match["index"])
        else:
            index = int(face_index)
        font = TTFont(str(path), fontNumber=index, lazy=False)
    if label is None:
        name = font["name"]
        label = name.getDebugName(4) or name.getDebugName(1) or path.stem
    return ReferenceFont(font, path=path, face_index=index, label=label)


# ---------------------------------------------------------------------------
# synthetic contours
# ---------------------------------------------------------------------------

def polygon_contour(points: Sequence[Point]) -> CubicContour:
    """Closed contour of straight segments through ``points`` (design space).

    A repeated final point is dropped; closure is implicit.  Contour direction
    follows the given point order and therefore decides the winding sign.
    """
    pts = [(float(x), float(y)) for x, y in points]
    if len(pts) >= 2 and pts[0] == pts[-1]:
        pts = pts[:-1]
    if len(pts) < 3:
        raise ValueError("a polygon contour needs at least 3 distinct points")
    segments: list[CubicSegment] = []
    for i, p0 in enumerate(pts):
        p3 = pts[(i + 1) % len(pts)]
        dx, dy = p3[0] - p0[0], p3[1] - p0[1]
        segments.append((
            p0,
            (p0[0] + dx / 3.0, p0[1] + dy / 3.0),
            (p0[0] + 2.0 * dx / 3.0, p0[1] + 2.0 * dy / 3.0),
            p3,
        ))
    return tuple(segments)


def circle_contour(cx: float, cy: float, radius: float, *,
                   clockwise: bool = False) -> CubicContour:
    """Four-segment Bézier circle, counter-clockwise unless ``clockwise``.

    Direction matters: under the nonzero rule a contour nested inside another
    punches a hole only when the two run in opposite directions.
    """
    k = _KAPPA * radius
    # counter-clockwise starting at (cx + r, cy)
    quads = [
        ((cx + radius, cy), (cx + radius, cy + k), (cx + k, cy + radius), (cx, cy + radius)),
        ((cx, cy + radius), (cx - k, cy + radius), (cx - radius, cy + k), (cx - radius, cy)),
        ((cx - radius, cy), (cx - radius, cy - k), (cx - k, cy - radius), (cx, cy - radius)),
        ((cx, cy - radius), (cx + k, cy - radius), (cx + radius, cy - k), (cx + radius, cy)),
    ]
    if clockwise:
        quads = [(p3, c2, c1, p0) for (p0, c1, c2, p3) in reversed(quads)]
    return tuple(quads)


def translate_contours(contours: Iterable[CubicContour], dx: float,
                       dy: float) -> tuple[CubicContour, ...]:
    """Rigidly translate contours in design space."""
    return tuple(
        tuple(
            tuple((px + dx, py + dy) for px, py in segment)  # type: ignore[misc]
            for segment in contour
        )
        for contour in contours
    )


# ---------------------------------------------------------------------------
# flattening
# ---------------------------------------------------------------------------

def _flatten_cubic(p0: Point, c1: Point, c2: Point, p3: Point,
                   tolerance: float, out_x: list[float],
                   out_y: list[float]) -> None:
    """Append the cubic's interior+end points, omitting ``p0``.

    Uniform subdivision into ``n`` chords has deviation ≤ ``max|B''| / (8n²)``
    and ``max|B''| ≤ 6·max(|p0-2c1+c2|, |c1-2c2+p3|)``, which fixes ``n``.
    """
    d1x, d1y = p0[0] - 2.0 * c1[0] + c2[0], p0[1] - 2.0 * c1[1] + c2[1]
    d2x, d2y = c1[0] - 2.0 * c2[0] + p3[0], c1[1] - 2.0 * c2[1] + p3[1]
    curvature = 6.0 * math.sqrt(max(d1x * d1x + d1y * d1y, d2x * d2x + d2y * d2y))
    if curvature <= 0.0:
        out_x.append(p3[0])
        out_y.append(p3[1])
        return
    n = int(math.ceil(math.sqrt(curvature / (8.0 * tolerance))))
    n = max(1, min(_MAX_FLATTEN_STEPS, n))
    for i in range(1, n + 1):
        t = i / n
        s = 1.0 - t
        a, b = s * s * s, 3.0 * s * s * t
        c, d = 3.0 * s * t * t, t * t * t
        out_x.append(a * p0[0] + b * c1[0] + c * c2[0] + d * p3[0])
        out_y.append(a * p0[1] + b * c1[1] + c * c2[1] + d * p3[1])


def flatten_contours(contours: Iterable[CubicContour], *, sx: float = 1.0,
                     sy: float = 1.0, tx: float = 0.0, ty: float = 0.0,
                     flatness: float = DEFAULT_FLATNESS_PX) -> list[np.ndarray]:
    """Flatten cubic contours to closed polygons under ``p → (p·s + t)``.

    The transform is applied to the control points *before* subdivision, so
    ``flatness`` (max chord deviation) is measured in the output space.
    Returns one ``(N, 2)`` float array per contour; the closing edge from the
    last point back to the first is implicit.
    """
    polygons: list[np.ndarray] = []
    for contour in contours:
        xs: list[float] = []
        ys: list[float] = []
        for p0, c1, c2, p3 in contour:
            tp0 = (p0[0] * sx + tx, p0[1] * sy + ty)
            tc1 = (c1[0] * sx + tx, c1[1] * sy + ty)
            tc2 = (c2[0] * sx + tx, c2[1] * sy + ty)
            tp3 = (p3[0] * sx + tx, p3[1] * sy + ty)
            if not xs:
                xs.append(tp0[0])
                ys.append(tp0[1])
            _flatten_cubic(tp0, tc1, tc2, tp3, flatness, xs, ys)
        if len(xs) < 4:
            continue
        # the last emitted point duplicates the contour start
        polygon = np.empty((len(xs) - 1, 2), dtype=np.float64)
        polygon[:, 0] = xs[:-1]
        polygon[:, 1] = ys[:-1]
        polygons.append(polygon)
    return polygons


def polygon_bounds(polygons: Sequence[np.ndarray]) -> tuple[float, float, float, float]:
    """``(xmin, ymin, xmax, ymax)`` over every polygon, in their own space."""
    if not polygons:
        raise ValueError("no polygons: empty outline has no bounds")
    stacked = np.concatenate(polygons, axis=0)
    return (float(stacked[:, 0].min()), float(stacked[:, 1].min()),
            float(stacked[:, 0].max()), float(stacked[:, 1].max()))


# ---------------------------------------------------------------------------
# scanline fill
# ---------------------------------------------------------------------------

def _scanline_nonzero(x0: np.ndarray, y0: np.ndarray, x1: np.ndarray,
                      y1: np.ndarray, width: int, height: int) -> np.ndarray:
    """Nonzero-winding fill of directed edges, one sample per cell centre.

    Edges are in array space (y down, cell ``(r, c)`` sampled at
    ``(c + 0.5, r + 0.5)``).  Returns a ``(height, width)`` bool array.
    """
    mask = np.zeros((height, width), dtype=bool)
    if x0.size == 0:
        return mask
    dy = y1 - y0
    keep = dy != 0.0  # horizontal edges never cross a scanline
    if not keep.any():
        return mask
    x0, y0, x1, y1, dy = x0[keep], y0[keep], x1[keep], y1[keep], dy[keep]
    y_lo = np.minimum(y0, y1)
    y_hi = np.maximum(y0, y1)
    slope = (x1 - x0) / dy
    winding = np.where(dy > 0.0, 1, -1).astype(np.int32)

    n_edges = x0.size
    chunk = max(1, min(height, _CHUNK_BUDGET // n_edges))
    stride = width + 1
    for row0 in range(0, height, chunk):
        row1 = min(height, row0 + chunk)
        ys = np.arange(row0, row1, dtype=np.float64) + 0.5
        band = np.nonzero((y_lo < ys[-1] + 0.5) & (y_hi > ys[0] - 0.5))[0]
        if band.size < 2:
            continue
        crossing = ((y_lo[band][None, :] <= ys[:, None])
                    & (ys[:, None] < y_hi[band][None, :]))
        xs = x0[band][None, :] + (ys[:, None] - y0[band][None, :]) * slope[band][None, :]
        xs = np.where(crossing, xs, np.inf)
        dirs = np.where(crossing, winding[band][None, :], 0)
        order = np.argsort(xs, axis=1, kind="stable")
        xs = np.take_along_axis(xs, order, axis=1)
        dirs = np.take_along_axis(dirs, order, axis=1)
        inside = np.cumsum(dirs, axis=1)[:, :-1] != 0

        # cell c is covered by span [xa, xb) iff xa <= c + 0.5 < xb
        starts = np.ceil(np.clip(xs[:, :-1] - 0.5, 0.0, float(width))).astype(np.int64)
        ends = np.ceil(np.clip(xs[:, 1:] - 0.5, 0.0, float(width))).astype(np.int64)
        selected = inside & (ends > starts)
        if not selected.any():
            continue
        rows = np.broadcast_to(
            np.arange(row1 - row0, dtype=np.int64)[:, None], selected.shape)[selected]
        flat = rows * stride
        size = (row1 - row0) * stride
        delta = (np.bincount(flat + starts[selected], minlength=size)
                 - np.bincount(flat + ends[selected], minlength=size))
        mask[row0:row1] = np.cumsum(delta.reshape(row1 - row0, stride), axis=1)[:, :width] > 0
    return mask


def _fill_supersampled(polygons: Sequence[np.ndarray], width: int, height: int,
                       supersample: int) -> np.ndarray:
    """Fill polygons given in *supersample* pixel space, box-downsample to coverage.

    ``polygons`` are in pixel space scaled by ``supersample`` with y up and the
    origin at the image's bottom-left corner.
    """
    sub_w, sub_h = width * supersample, height * supersample
    if polygons:
        x0 = np.concatenate([p[:, 0] for p in polygons])
        y0 = np.concatenate([sub_h - p[:, 1] for p in polygons])
        x1 = np.concatenate([np.roll(p[:, 0], -1) for p in polygons])
        y1 = np.concatenate([sub_h - np.roll(p[:, 1], -1) for p in polygons])
        mask = _scanline_nonzero(x0, y0, x1, y1, sub_w, sub_h)
    else:
        mask = np.zeros((sub_h, sub_w), dtype=bool)
    return mask.reshape(height, supersample, width, supersample).mean(axis=(1, 3))


def rasterize_contours(contours: Iterable[CubicContour], *, width: int,
                       height: int, sx: float = 1.0, sy: float = 1.0,
                       tx: float = 0.0, ty: float = 0.0,
                       supersample: int = DEFAULT_SUPERSAMPLE,
                       flatness_px: float = DEFAULT_FLATNESS_PX) -> np.ndarray:
    """Rasterize arbitrary cubic contours onto a fixed ``width × height`` canvas.

    A design point ``(x, y)`` lands at pixel-space ``(x·sx + tx, y·sy + ty)``,
    measured up from the image's bottom-left corner.  Returns grayscale
    coverage in ``[0, 1]`` as a ``(height, width)`` float array, row 0 at the
    top.  Anything outside the canvas is clipped.
    """
    if width <= 0 or height <= 0:
        raise ValueError("canvas must have positive extent")
    if supersample < 1:
        raise ValueError("supersample must be >= 1")
    polygons = flatten_contours(
        contours,
        sx=sx * supersample, sy=sy * supersample,
        tx=tx * supersample, ty=ty * supersample,
        flatness=flatness_px * supersample,
    )
    return _fill_supersampled(polygons, width, height, supersample)


def _flood(mask: np.ndarray, seeds: Iterable[tuple[int, int]]) -> np.ndarray:
    """8-connected flood fill of ``mask`` from ``seeds``; iterative, so deep
    counters cannot blow the recursion limit."""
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


def enclosed_components(coverage: np.ndarray, *, threshold: float = 0.5,
                        min_fraction: float = 0.002) -> list[np.ndarray]:
    """Boolean masks of the enclosed background regions, largest first.

    The counters of a rasterized glyph, found the way TEST-PLAN §f0 counts
    them: threshold the coverage, flood the background in from the border with
    8-connectivity, and label what the flood did not reach.  Components smaller
    than ``min_fraction`` of the glyph's ink are antialiasing noise (a hairline
    gap where two strokes just touch) and are dropped.
    """
    ink = coverage >= threshold
    background = ~ink
    height, width = background.shape
    border = [(0, c) for c in range(width)] + [(height - 1, c) for c in range(width)]
    border += [(r, 0) for r in range(height)] + [(r, width - 1) for r in range(height)]
    remaining = background & ~_flood(background, border)
    limit = min_fraction * float(ink.sum())
    found: list[np.ndarray] = []
    while remaining.any():
        row, col = (int(index) for index in np.argwhere(remaining)[0])
        component = _flood(remaining, [(row, col)])
        if component.sum() >= limit:
            found.append(component)
        remaining = remaining & ~component
    found.sort(key=lambda mask: -int(mask.sum()))
    return found


@dataclass(frozen=True)
class Raster:
    """A glyph rasterized and aligned per TEST-PLAN §0.

    ``coverage`` is ``(height, width)`` grayscale ink in ``[0, 1]``, row 0 at
    the top.  Column 0 is the ink bounding box's left edge; ``baseline_row`` is
    the row index at which design ``y = 0`` falls (an integer, so two rasters
    align by integer padding).  Scales are pixels per design unit.
    """

    coverage: np.ndarray
    x_height_px: float
    px_per_unit_x: float
    px_per_unit_y: float
    baseline_row: int

    @property
    def height(self) -> int:
        return int(self.coverage.shape[0])

    @property
    def width(self) -> int:
        return int(self.coverage.shape[1])


def rasterize_shape(shape: GlyphShape, *,
                    x_height_px: float = DEFAULT_X_HEIGHT_PX,
                    x_scale: float = 1.0,
                    supersample: int = DEFAULT_SUPERSAMPLE,
                    flatness_px: float = DEFAULT_FLATNESS_PX) -> Raster:
    """Rasterize one glyph at matched x-height, aligned per TEST-PLAN §0.

    The glyph is scaled so the *font's own* x-height maps to ``x_height_px``
    pixels (optionally stretched horizontally by ``x_scale`` for the
    width-normalized metric), then translated so the ink bounding box's left
    edge sits at column 0 while the baseline keeps its own row.  The canvas is
    the smallest integral box containing both the ink and the baseline.
    """
    if shape.x_height <= 0:
        raise ValueError(f"{shape.source or shape.name}: non-positive x-height")
    sy = x_height_px / shape.x_height
    sx = sy * x_scale
    polygons = flatten_contours(
        shape.contours,
        sx=sx * supersample, sy=sy * supersample,
        flatness=flatness_px * supersample,
    )
    if not polygons:
        return Raster(np.zeros((1, 1)), float(x_height_px), sx, sy, 1)

    xmin, ymin, xmax, ymax = polygon_bounds(polygons)
    xmin, ymin = xmin / supersample, ymin / supersample
    xmax, ymax = xmax / supersample, ymax / supersample
    y_bottom = math.floor(min(ymin, 0.0))
    y_top = math.ceil(max(ymax, 0.0))
    if y_top == y_bottom:
        y_top += 1
    width = max(1, math.ceil(xmax - xmin))
    height = y_top - y_bottom
    offset = np.array([-xmin * supersample, -y_bottom * supersample])
    shifted = [polygon + offset for polygon in polygons]
    coverage = _fill_supersampled(shifted, width, height, supersample)
    return Raster(coverage, float(x_height_px), sx, sy, int(y_top))
