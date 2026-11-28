"""Exact edge profiles from contours (ARCHITECTURE §10).

The profile is the shared input of the spacing engine and the spacing
evaluation (TEST-PLAN §c), so it is computed **exactly**: each sample row is a
horizontal line, every cubic is intersected with it by solving the cubic
``y(t) = y_row`` in closed form, and the leftmost/rightmost intersection x
across all contours is the row's ink extent.  Nothing here rasterizes — a
raster would quantize the very number the spacing integral is sensitive to.

Why closed-form roots rather than a solver: determinism.  The same
coefficients must produce the same roots on every machine and in every run
(TEST-PLAN §e), so the code uses an explicit Cardano/trigonometric branch plus
a fixed number of Newton polish steps, never an iteration-to-convergence loop.

The band is expressed as a fraction of x-height (``genome.spacing.band``,
default ``[-0.02, 1.02]``) and converted to the font-unit range that
:class:`~phene_type.render.base.EdgeProfile` stores.  It reaches this module as
an argument rather than through the :class:`~phene_type.model.frames.Frame`
because the frame carries metrics, not spacing policy; the default matches the
shipped neutral genome.
"""

from __future__ import annotations

import math
from typing import Iterable, Sequence

from phene_type.model.frames import Frame
from phene_type.render.base import PROFILE_ROWS, Contour, EdgeProfile

__all__ = [
    "DEFAULT_BAND",
    "cubic_roots",
    "from_contours",
    "row_extremes",
    "band_bounds",
]

#: ``genome.spacing.band`` of the shipped neutral genome, in x-heights.
DEFAULT_BAND: tuple[float, float] = (-0.02, 1.02)

#: Roots are accepted this far outside [0, 1] (and then clamped): an endpoint
#: root of a segment whose neighbour also reports it must not be lost to a
#: rounding step of a few ulp.
_ROOT_SLACK = 1e-9
#: Below this the leading coefficient is treated as absent (degree drop).
_TINY = 1e-12
_NEWTON_STEPS = 2


def band_bounds(frame: Frame, band: Sequence[float] = DEFAULT_BAND
                ) -> tuple[float, float]:
    """Font-unit y range of a spacing band given in x-heights."""
    low, high = float(band[0]), float(band[1])
    if high <= low:
        raise ValueError(f"spacing band must be increasing, got {band!r}")
    return (low * frame.x_height, high * frame.x_height)


def _polish(a: float, b: float, c: float, d: float, t: float) -> float:
    """A fixed number of Newton steps on ``a t³ + b t² + c t + d``."""
    for _ in range(_NEWTON_STEPS):
        value = ((a * t + b) * t + c) * t + d
        slope = (3.0 * a * t + 2.0 * b) * t + c
        if slope == 0.0:
            break
        t -= value / slope
    return t


def cubic_roots(a: float, b: float, c: float, d: float) -> tuple[float, ...]:
    """Real roots of ``a t³ + b t² + c t + d`` inside ``[0, 1]``, sorted.

    Degenerate leading coefficients drop the degree, so a straight segment
    (which is a cubic with ``a = b = 0`` in y) is solved as the line it is.
    Roots are clamped into ``[0, 1]`` after a tolerance test, so a root exactly
    at a segment endpoint is reported by both of the segments that share it —
    duplicates are harmless to a min/max.
    """
    roots: list[float] = []
    if abs(a) <= _TINY:
        if abs(b) <= _TINY:
            if abs(c) > _TINY:
                roots.append(-d / c)
            # c == 0 too: the row either misses the segment or lies along it;
            # a segment lying in the row contributes its endpoints, which the
            # neighbouring segments report anyway.
        else:
            disc = c * c - 4.0 * b * d
            if disc >= 0.0:
                root = math.sqrt(disc)
                # numerically stable quadratic roots
                q = -0.5 * (c + math.copysign(root, c)) if c != 0.0 else -0.5 * root
                if abs(q) > _TINY:
                    roots.extend((q / b, d / q))
                else:
                    roots.append(0.0)
    else:
        # depressed cubic  u³ + p u + q  with  t = u − b/(3a)
        shift = b / (3.0 * a)
        p = (c - b * shift) / a
        q = (d - c * shift + 2.0 * b * shift * shift / 3.0) / a
        half_q = 0.5 * q
        third_p = p / 3.0
        disc = half_q * half_q + third_p * third_p * third_p
        if disc > 0.0:
            root = math.sqrt(disc)
            u = math.cbrt(-half_q + root) + math.cbrt(-half_q - root)
            roots.append(u - shift)
        elif disc == 0.0:
            u = math.cbrt(-half_q)
            roots.extend((2.0 * u - shift, -u - shift))
        else:
            radius = math.sqrt(-third_p)
            cosine = max(-1.0, min(1.0, -half_q / (radius ** 3)))
            angle = math.acos(cosine) / 3.0
            for k in (0, 1, 2):
                roots.append(2.0 * radius * math.cos(angle - 2.0 * math.pi * k / 3.0)
                             - shift)
    kept: list[float] = []
    for t in roots:
        if not math.isfinite(t):
            continue
        t = _polish(a, b, c, d, t)
        if -_ROOT_SLACK <= t <= 1.0 + _ROOT_SLACK:
            kept.append(min(1.0, max(0.0, t)))
    return tuple(sorted(kept))


def _bezier(v0: float, v1: float, v2: float, v3: float, t: float) -> float:
    s = 1.0 - t
    return (s * s * s * v0 + 3.0 * s * s * t * v1
            + 3.0 * s * t * t * v2 + t * t * t * v3)


def row_extremes(contours: Iterable[Contour], y: float
                 ) -> tuple[float, float]:
    """``(leftmost, rightmost)`` ink x on the line ``y``.

    Returns ``(+inf, -inf)`` when the line misses the outline entirely, which
    is the "no ink" encoding of :class:`~phene_type.render.base.EdgeProfile`.
    """
    left = math.inf
    right = -math.inf
    for contour in contours:
        for (x0, y0), (x1, y1), (x2, y2), (x3, y3) in contour:
            lo = min(y0, y1, y2, y3)
            hi = max(y0, y1, y2, y3)
            if y < lo or y > hi:
                continue  # the convex hull of the control points misses the row
            a = -y0 + 3.0 * y1 - 3.0 * y2 + y3
            b = 3.0 * y0 - 6.0 * y1 + 3.0 * y2
            c = -3.0 * y0 + 3.0 * y1
            d = y0 - y
            for t in cubic_roots(a, b, c, d):
                x = _bezier(x0, x1, x2, x3, t)
                if x < left:
                    left = x
                if x > right:
                    right = x
    return (left, right)


def from_contours(contours: Iterable[Contour], frame: Frame, *,
                  band: Sequence[float] = DEFAULT_BAND,
                  rows: int = PROFILE_ROWS) -> EdgeProfile:
    """Exact :class:`~phene_type.render.base.EdgeProfile` of a set of contours.

    ``band`` is in x-heights (``genome.spacing.band``); the stored band is in
    font units.  Rows are sampled at their centres.
    """
    contours = tuple(contours)
    low, high = band_bounds(frame, band)
    step = (high - low) / rows
    left: list[float] = []
    right: list[float] = []
    for index in range(rows):
        row_left, row_right = row_extremes(contours, low + (index + 0.5) * step)
        left.append(row_left)
        right.append(row_right)
    return EdgeProfile(rows=rows, band=(low, high),
                       left=tuple(left), right=tuple(right))
