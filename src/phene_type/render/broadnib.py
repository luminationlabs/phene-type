"""Showcase: a broad-edged pen held at one angle (``docs/RENDERERS.md`` §11).

The skeleton is drawn as calligraphy with a broad nib.  A stroke's thickness
comes from the pen and **not** from the genome's weight law: thick where the
stroke runs across the nib, hairline where it runs along it, and every free
end cut on the slant of the nib.  ``style.contrast``, the role weights, the
tapers and the terminal styles are not read at all -- the point of the
renderer is that a renderer may take the skeleton and ignore the weight model
entirely.

The rule
--------
The nib is a thin rectangle with half-vectors ``n`` (along its edge, length
``nib_width / 2``, at ``nib_angle``) and ``m`` (across it, length
``nib_thickness / 2``).  The ink is the sweep of that rectangle along every
centreline -- the Minkowski sum, drawn exactly:

* wherever the travel direction lies strictly between two edge directions of
  the rectangle, the corner furthest to the left of travel, ``v``, and the one
  furthest to the right, ``-v``, stay the same corners, and the sweep of the
  whole rectangle over that stretch is the region between the two translated
  copies ``C + v`` and ``C - v`` of the centreline -- two exact cubics -- joined
  by straight ends.  ``v`` is always at least ``nib_thickness / 2`` to the
  left of travel, so the region never folds;
* the stretches end where the tangent turns parallel to ``n`` or to ``m``
  (each a quadratic in ``t``), at a corner of the centreline, and at the path's
  ends; the rectangle itself is placed at every one of those points, which
  fills the wedge between two neighbouring stretches and draws the pen's own
  slanted end at a free stroke end.

The thickness measured across a straight stroke at angle ``theta`` is
therefore ``nib_width·|sin(theta - nib_angle)| + nib_thickness·|cos(theta -
nib_angle)|``, exactly.

Contiguous segments (one's end on the next one's start, in emission order) are
swept as one path, so a through-node adds no seam.  Contours overlap freely and
are handed to hygiene in :func:`phene_type.render.geom.canonical_order`.  The
renderer reads no name, codepoint, segment id or parent edge.

Options (``renderer_params["broadnib"]`` in a genome, or constructor keywords,
which win; :mod:`phene_type.render.options` says how both are read): ``nib_width`` and ``nib_thickness`` in font units, ``nib_angle`` in
degrees.  The defaults scale from the lowercase stem (``style.dot_stem``, else
``style.stem_width``), so the whole font is written with one pen:
``nib_width`` = :data:`NIB_WIDTH_STEMS` stems and ``nib_thickness`` =
:data:`NIB_THICKNESS_STEMS` stems, at :data:`NIB_ANGLE` degrees.

Declarations: ``topology`` is preserved and nothing is relaxed.  The pen
reaches at most ``|n| + |m|`` past a centreline in x or y, inside the one
stem every renderer is allowed: measured over all five shipped genomes at
seed 7 the ink reaches at most 0.567 stems past the un-grown frame box
(``tests/test_render_broadnib.py`` pins 0.6).
"""

from __future__ import annotations

import math
from typing import Sequence

from phene_type.model.resolved import Cubic, ResolvedGlyph
from phene_type.render import geom
from phene_type.render import options as _options
from phene_type.render.base import Contour, Point, RenderedGlyph, Renderer
from phene_type.render.profiles import DEFAULT_BAND, from_contours
from phene_type.resolver.geometry import cubic_tangent, sub_cubic

__all__ = [
    "BroadNibRenderer",
    "NIB_ANGLE",
    "NIB_THICKNESS_STEMS",
    "NIB_WIDTH_STEMS",
    "Nib",
    "OPTIONS",
    "nib_for",
    "render",
    "sweep",
]

#: Default nib width, in lowercase stems.
NIB_WIDTH_STEMS = 1.25
#: Default nib thickness, in lowercase stems: enough that a hairline never
#: vanishes.
NIB_THICKNESS_STEMS = 0.08
#: Default pen angle, degrees CCW from +x.
NIB_ANGLE = 30.0

#: Two points closer than this (font units) are one point.
_SAME = 1e-6
#: Parameters closer than this to a cubic's end are not split at.
_EDGE_T = 1e-6
#: Two tangent directions that differ by more than this (radians) make a corner.
_CORNER = 1e-3


class Nib:
    """A rectangular pen: half-vectors ``n`` (along the edge) and ``m`` (across)."""

    __slots__ = ("width", "thickness", "angle", "n", "m")

    def __init__(self, width: float, thickness: float, angle: float) -> None:
        if not (math.isfinite(width) and width > 0.0):
            raise ValueError(f"nib_width must be a positive number, not {width!r}")
        if not (math.isfinite(thickness) and thickness > 0.0):
            raise ValueError(
                f"nib_thickness must be a positive number, not {thickness!r}")
        if not math.isfinite(angle):
            raise ValueError(f"nib_angle must be a finite number, not {angle!r}")
        self.width = float(width)
        self.thickness = float(thickness)
        self.angle = float(angle)
        a = math.radians(self.angle)
        self.n: Point = (0.5 * width * math.cos(a), 0.5 * width * math.sin(a))
        self.m: Point = (-0.5 * thickness * math.sin(a),
                         0.5 * thickness * math.cos(a))

    def corner_left_of(self, direction: Point) -> Point:
        """The corner furthest to the left of travel along ``direction``."""
        normal = (-direction[1], direction[0])
        sn = 1.0 if _dot(self.n, normal) >= 0.0 else -1.0
        sm = 1.0 if _dot(self.m, normal) >= 0.0 else -1.0
        return (sn * self.n[0] + sm * self.m[0], sn * self.n[1] + sm * self.m[1])

    def outline_at(self, point: Point) -> Contour:
        """The pen's own rectangle placed at ``point``."""
        n, m = self.n, self.m
        corners = [(point[0] + sn * n[0] + sm * m[0],
                    point[1] + sn * n[1] + sm * m[1])
                   for sn, sm in ((1, 1), (-1, 1), (-1, -1), (1, -1))]
        return geom.orient_ccw(tuple(
            geom.line_cubic(corners[i], corners[(i + 1) % 4]) for i in range(4)))


def _dot(a: Point, b: Point) -> float:
    return a[0] * b[0] + a[1] * b[1]


def _cross(a: Point, b: Point) -> float:
    return a[0] * b[1] - a[1] * b[0]


def _parallel_parameters(cubic: Cubic, h: Point) -> list[float]:
    """Parameters in (0, 1) where the cubic's tangent is parallel to ``h``.

    ``cross(C'(t), h)`` is a quadratic in ``t``; its real roots are returned.
    """
    p0, p1, p2, p3 = cubic
    # C'(t) = 3[(1-t)^2 (p1-p0) + 2t(1-t)(p2-p1) + t^2 (p3-p2)]
    d0 = _cross((p1[0] - p0[0], p1[1] - p0[1]), h)
    d1 = _cross((p2[0] - p1[0], p2[1] - p1[1]), h)
    d2 = _cross((p3[0] - p2[0], p3[1] - p2[1]), h)
    a = d0 - 2.0 * d1 + d2
    b = 2.0 * (d1 - d0)
    c = d0
    scale = max(abs(a), abs(b), abs(c))
    if scale <= 1e-12:
        return []
    a, b, c = a / scale, b / scale, c / scale
    roots: list[float] = []
    if abs(a) < 1e-12:
        if abs(b) > 1e-12:
            roots.append(-c / b)
    else:
        disc = b * b - 4.0 * a * c
        if disc >= 0.0:
            root = math.sqrt(disc)
            q = -0.5 * (b + math.copysign(root, b))
            roots.append(q / a)
            if abs(q) > 1e-15:
                roots.append(c / q)
    return sorted(t for t in roots if _EDGE_T < t < 1.0 - _EDGE_T)


def _translate(cubic: Cubic, v: Point) -> Cubic:
    return tuple((p[0] + v[0], p[1] + v[1]) for p in cubic)  # type: ignore[return-value]


def _is_point(cubic: Cubic) -> bool:
    return max(math.hypot(p[0] - cubic[0][0], p[1] - cubic[0][1])
               for p in cubic[1:]) <= _SAME


def _angle_between(a: Point, b: Point) -> float:
    return abs(math.atan2(_cross(a, b), _dot(a, b)))


def sweep(path: Sequence[Cubic], nib: Nib) -> list[Contour]:
    """The contours whose union is ``nib`` swept along the path ``path``.

    One region per stretch of constant extreme corners, plus the pen's
    rectangle at every stretch end (see the module docstring).
    """
    cubics = [c for c in path if not _is_point(c)]
    if not cubics:
        return [nib.outline_at(path[0][0])] if path else []
    # 1. cut the path into pieces whose extreme corner is constant
    pieces: list[Cubic] = []
    for cubic in cubics:
        ts = sorted(set(_parallel_parameters(cubic, nib.n)
                        + _parallel_parameters(cubic, nib.m)))
        bounds = [0.0] + ts + [1.0]
        for t0, t1 in zip(bounds, bounds[1:]):
            if t1 - t0 > _EDGE_T:
                piece = sub_cubic(cubic, t0, t1)
                if not _is_point(piece):
                    pieces.append(piece)
    # 2. group consecutive pieces that keep the same corner and meet smoothly
    runs: list[tuple[Point, list[Cubic]]] = []
    for piece in pieces:
        corner = nib.corner_left_of(cubic_tangent(piece, 0.5))
        if runs:
            last_corner, last = runs[-1]
            joined = (math.hypot(last[-1][3][0] - piece[0][0],
                                 last[-1][3][1] - piece[0][1]) <= _SAME)
            if joined and last_corner == corner:
                last.append(piece)
                continue
        runs.append((corner, [piece]))
    # 3. one region per run, the rectangle at every run end
    contours: list[Contour] = []
    stamps: list[Point] = []
    for corner, run in runs:
        left = [_translate(c, corner) for c in run]
        right = [_translate(geom.reverse_cubic(c), (-corner[0], -corner[1]))
                 for c in reversed(run)]
        region = left + [geom.line_cubic(left[-1][3], right[0][0])] + right \
            + [geom.line_cubic(right[-1][3], left[0][0])]
        contours.append(geom.orient_ccw(geom.close_contour(tuple(region))))
        stamps.extend((run[0][0], run[-1][3]))
    for point in stamps:
        contours.append(nib.outline_at(point))
    return contours


def _chains(glyph: ResolvedGlyph) -> list[list[Cubic]]:
    """Centrelines in emission order, contiguous ones joined into one path.

    A segment whose start sits on the previous path's end and leaves in the
    same direction continues that path.  This is geometry, not identity: it
    reads no id and no parent edge.
    """
    chains: list[list[Cubic]] = []
    for segment in glyph.segments:
        cubics = [c for c in segment.centerline if not _is_point(c)]
        if not cubics:
            if segment.centerline:
                chains.append([segment.centerline[0]])
            continue
        if chains and not _is_point(chains[-1][-1]):
            last = chains[-1][-1]
            if (math.hypot(last[3][0] - cubics[0][0][0],
                           last[3][1] - cubics[0][0][1]) <= _SAME
                    and _angle_between(cubic_tangent(last, 1.0),
                                       cubic_tangent(cubics[0], 0.0)) <= _CORNER):
                chains[-1].extend(cubics)
                continue
        chains.append(cubics)
    return chains


#: The options, constructor keywords and ``renderer_params`` keys alike.
OPTIONS = ("nib_width", "nib_thickness", "nib_angle")


def _number(key: str, value: object) -> float:
    if key == "nib_angle":
        return _options.number("broadnib", key, value)
    return _options.number("broadnib", key, value, above=0.0)


def nib_for(glyph: ResolvedGlyph, *, nib_width: float | None = None,
            nib_thickness: float | None = None,
            nib_angle: float | None = None) -> Nib:
    """The pen this glyph is written with.

    Keywords win, then the genome's ``renderer_params``, then the defaults,
    which scale from the lowercase stem so caps and lowercase share one pen
    (:mod:`phene_type.render.options`).
    """
    raw = _options.read("broadnib", {"nib_width": nib_width,
                                     "nib_thickness": nib_thickness,
                                     "nib_angle": nib_angle},
                        glyph.style.renderer_params)
    given = {key: _number(key, value) for key, value in raw.items()}
    stem = float(glyph.style.dot_stem or glyph.style.stem_width)
    return Nib(given.get("nib_width", NIB_WIDTH_STEMS * stem),
               given.get("nib_thickness", NIB_THICKNESS_STEMS * stem),
               given.get("nib_angle", NIB_ANGLE))


def render(glyph: ResolvedGlyph, *, nib_width: float | None = None,
           nib_thickness: float | None = None, nib_angle: float | None = None,
           band: Sequence[float] = DEFAULT_BAND) -> RenderedGlyph:
    """Write one resolved glyph with a broad nib."""
    nib = nib_for(glyph, nib_width=nib_width, nib_thickness=nib_thickness,
                  nib_angle=nib_angle)
    contours: list[Contour] = []
    for chain in _chains(glyph):
        contours.extend(sweep(chain, nib))
    # identical pen stamps (two strokes ending on one node) are one stamp
    unique: dict[tuple, Contour] = {}
    for contour in contours:
        unique.setdefault(geom._cycle_key(contour), contour)
    frozen = geom.canonical_order(unique.values())
    return RenderedGlyph(
        name=glyph.name,
        contours=frozen,
        advance=float(glyph.frame.body_right - glyph.frame.body_left),
        profiles=from_contours(frozen, glyph.frame, band=band),
    )


class BroadNibRenderer(Renderer):
    """Calligraphy with a broad-edged pen held at a fixed angle (showcase)."""

    name = "broadnib"
    tier = "showcase"

    def __init__(self, *, nib_width: float | None = None,
                 nib_thickness: float | None = None,
                 nib_angle: float | None = None,
                 band: Sequence[float] = DEFAULT_BAND,
                 **unknown: object) -> None:
        _options.check_keys("broadnib", unknown, OPTIONS)
        for key, value in (("nib_width", nib_width),
                           ("nib_thickness", nib_thickness),
                           ("nib_angle", nib_angle)):
            if value is not None:
                _number(key, value)
        self.nib_width = nib_width
        self.nib_thickness = nib_thickness
        self.nib_angle = nib_angle
        self.band = (float(band[0]), float(band[1]))

    def render(self, glyph: ResolvedGlyph) -> RenderedGlyph:
        return render(glyph, nib_width=self.nib_width,
                      nib_thickness=self.nib_thickness,
                      nib_angle=self.nib_angle, band=self.band)
