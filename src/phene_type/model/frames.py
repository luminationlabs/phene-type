"""Metric frames and the description-frame -> font-unit conversion.

Two frames exist (ARCHITECTURE §4) and the conversion between them happens
exactly once, in the resolver.

description frame
    Both axes ink-referenced.  ``v`` = 0 at the baseline and 1 at the frame
    top (x-height for ``frame.vertical: x``, cap height for ``cap``); ``h`` = 0
    at the leftmost ink extreme and 1 at the rightmost.  Values outside
    ``[0, 1]`` are legal.  The unit is *anisotropic*: one h unit and one v unit
    are different physical lengths, so angles are meaningless here.
font-unit frame
    y = 0 on the baseline, x = 0 at the left body edge, ``upm`` units per em,
    isotropic.  Every angle in the system is measured here, in degrees CCW
    from +x.

Because the description frame is ink-referenced, a placement *on* a frame
limit means "the ink reaches this limit", not "the centerline sits here"; the
resolver insets such placements by half the local nominal stroke weight
(:mod:`phene_type.model.weight`, ARCHITECTURE §4).  :class:`FrameLimit` is how a
placement reports that it sits on a limit and which way is outward.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = [
    "Frame",
    "FrameLimit",
    "FrameMap",
    "METRIC_NAMES",
    "VERTICAL_FRAMES",
]

#: Symbolic vertical references usable as a ``v`` placement (DESCRIPTION-SPEC §2).
METRIC_NAMES = ("ascender", "baseline", "cap_height", "descender", "x_height")
#: Legal values of ``frame.vertical``.
VERTICAL_FRAMES = ("cap", "x")


@dataclass(frozen=True)
class Frame:
    """Resolved metrics of one glyph, in font units (ARCHITECTURE §5).

    ``baseline`` is always 0.0 and ``body_left`` always 0.0; both are present
    so renderers never have to remember the convention.  ``descender`` is
    negative.  ``overshoot`` is applied by renderers *outside* the frame on
    round extremes and never appears in resolved centerline positions.
    """

    upm: int
    baseline: float
    x_height: float
    cap_height: float
    ascender: float
    descender: float
    overshoot: float
    body_left: float
    body_right: float

    def metric(self, name: str) -> float:
        """Font-unit y of a symbolic vertical reference."""
        if name == "baseline":
            return self.baseline
        if name == "x_height":
            return self.x_height
        if name == "cap_height":
            return self.cap_height
        if name == "ascender":
            return self.ascender
        if name == "descender":
            return self.descender
        raise KeyError(name)


@dataclass(frozen=True)
class FrameLimit:
    """A frame limit an authored placement sits on.

    ``axis`` is ``"h"`` or ``"v"``; ``outward`` is ``+1`` when the ink limit
    lies in the +axis direction (right / up) and ``-1`` otherwise.  The
    resolver insets the centerline *against* ``outward`` by half the local
    nominal weight so nominal ink lands on the limit.
    """

    axis: str
    outward: int

    @property
    def direction(self) -> tuple[float, float]:
        """Unit outward direction in font units."""
        if self.axis == "h":
            return (float(self.outward), 0.0)
        return (0.0, float(self.outward))


@dataclass(frozen=True)
class FrameMap:
    """Description-frame -> font-unit conversion for one glyph.

    ``vertical`` selects which metric span maps to ``v`` ∈ [0, 1]; ``frame``
    carries the font-unit metrics including this glyph's body width.
    """

    frame: Frame
    vertical: str

    @property
    def span(self) -> float:
        """Font units spanned by ``v`` ∈ [0, 1]."""
        return self.frame.cap_height if self.vertical == "cap" else self.frame.x_height

    def x(self, h: float) -> float:
        """Font-unit x of a description-frame ``h``."""
        return self.frame.body_left + h * (self.frame.body_right - self.frame.body_left)

    def y(self, v: float) -> float:
        """Font-unit y of a description-frame ``v``."""
        return self.frame.baseline + v * self.span

    def h_of(self, x: float) -> float:
        """Description-frame ``h`` of a font-unit ``x`` (the inverse of :meth:`x`).

        The constraint pass (§3.1) solves in font units, because
        that is where the curves live, and then has to ask the description-frame
        question "does this land on a frame limit?" of the answer.
        """
        width = self.frame.body_right - self.frame.body_left
        if abs(width) < 1e-12:
            return 0.0
        return (x - self.frame.body_left) / width

    def v_of(self, y: float) -> float:
        """Description-frame ``v`` of a font-unit ``y`` (the inverse of :meth:`y`)."""
        if abs(self.span) < 1e-12:
            return 0.0
        return (y - self.frame.baseline) / self.span

    def v_of_metric(self, name: str) -> float:
        """Description-frame ``v`` of a symbolic vertical reference."""
        return (self.frame.metric(name) - self.frame.baseline) / self.span
