"""Aperture throat measurement and adjustment (DESCRIPTION-SPEC §5.1).

Applies to counters declared ``type: aperture`` only — never to ``open``
counters, which are structural openings no style knob may touch.

The **neutral throat** is the distance from the mouth terminal to the nearest
point of the counter's boundary, under a two-case self-exclusion rule
(DESCRIPTION-SPEC §5.1): when the counter is bounded by more than
one edge, the mouth terminal's *entire own edge* is excluded — the throat must
land on a different edge (a's hook-to-bowl gap, not the hook's own curl); when
the counter is bounded by a single edge (s), only the boundary within 25% of
the host edge's arc length of the terminal is excluded, which is what makes a
single-edge counter computable at all.  ``$aperture.openness`` multiplies that
authored neutral throat, so a genome opens or closes every aperture together.

Distances here are centerline distances, because that is the geometry the
resolver owns; the ink throat a renderer produces is smaller by roughly one
stroke weight.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Sequence

from phene_type.resolver.geometry import Cubic, Point, cubic_point, distance

__all__ = ["BoundaryPiece", "Throat", "measure_throat", "solve_displacement"]

#: Fraction of the host edge's arc length excluded around the mouth terminal.
SELF_EXCLUSION = 0.25
#: Samples per cubic used for the throat search.
_SAMPLES = 64


@dataclass(frozen=True)
class BoundaryPiece:
    """One piece of a counter's boundary available to the throat search."""

    id: str
    cubics: tuple[Cubic, ...]
    parent_edge: str
    #: arc length from the parent edge's start to this piece's start
    arc_offset: float = 0.0


@dataclass(frozen=True)
class Throat:
    """The measured throat of one aperture."""

    point: Point
    distance: float
    piece: str
    parameter: float  # whole-path parameter on that piece


def _arc_samples(cubics: Sequence[Cubic]) -> list[tuple[float, float, Point]]:
    """``(path parameter, arc length from the piece start, point)`` samples."""
    out: list[tuple[float, float, Point]] = []
    total = 0.0
    count = len(cubics)
    previous: Point | None = None
    for index, cubic in enumerate(cubics):
        for step in range(_SAMPLES + 1):
            if index and step == 0:
                continue
            t = step / _SAMPLES
            point = cubic_point(cubic, t)
            if previous is not None:
                total += distance(previous, point)
            previous = point
            out.append(((index + t) / count if count else 0.0, total, point))
    return out


def measure_throat(mouth: Point, pieces: Sequence[BoundaryPiece], host_edge: str,
                   host_length: float, terminal_arc: float) -> Throat | None:
    """Nearest boundary point outside the self-exclusion neighbourhood.

    ``terminal_arc`` is the mouth terminal's arc position along the host edge
    (0 at the edge's start, ``host_length`` at its end).

    Two-case exclusion (DESCRIPTION-SPEC §5.1): multi-edge counters exclude
    the host edge entirely; single-edge counters exclude the 25% arc-length
    neighbourhood of the terminal.
    """
    multi_edge = len({piece.parent_edge for piece in pieces}) > 1
    excluded = SELF_EXCLUSION * host_length
    best: Throat | None = None
    for piece in pieces:
        if multi_edge and piece.parent_edge == host_edge:
            continue
        for parameter, arc, point in _arc_samples(piece.cubics):
            if not multi_edge and piece.parent_edge == host_edge:
                if abs(piece.arc_offset + arc - terminal_arc) < excluded:
                    continue
            gap = distance(mouth, point)
            if best is None or gap < best.distance:
                best = Throat(point=point, distance=gap, piece=piece.id,
                              parameter=parameter)
    return best


def solve_displacement(throat_of: Callable[[float], float], neutral: float,
                       openness: float, limits: tuple[float, float],
                       tolerance: float, max_iterations: int = 8,
                       samples: int = 4) -> tuple[float, bool, bool]:
    """Terminal displacement reaching ``openness * neutral``.

    ``throat_of`` measures the throat with the mouth terminal displaced by a
    signed arc distance along its own stroke (positive extends the stroke,
    which closes the mouth), or, for a terminal standing on a frame limit,
    a signed distance along that limit (positive away from the way the
    stroke leaves it).  ``limits`` is ``(retract, extend)``: the retract
    side is the 20% arc-length travel clamp; the extend side is additionally
    capped by frame containment (DESCRIPTION-SPEC §5.1.4 — the frame wins
    over the arc-length clamp).  Returns
    ``(displacement, converged, clamped)``; a bind before convergence is
    reported, not raised — the build proceeds on best effort.

    **The terminal moves only the way that takes the throat toward the
    target -- back along its stroke to open the mouth, on past its end to
    close it -- and never past a turn in the throat.**  Retracting opens a
    mouth only until the terminal has come far enough round its counter to
    face the stroke across it; past that turn, retracting closes the mouth
    again by cutting the letter away (an s retracted round its whole lower
    curve to a stub measures a throat as small as one closed by extending).
    So the side is chosen by the sign of the move and walked outward in
    ``samples`` steps; the first step that reaches the target is bisected,
    and the walk stops at the first step where the throat turns back.  Where
    the target is not reached before the clamp or the turn, the terminal
    keeps the step nearest it on the stretch walked (never worse than as
    authored) and the bind is reported.  ``max_iterations`` caps the calls
    to ``throat_of``, walk and bisection together.
    """
    target = openness * neutral
    if abs(neutral - target) <= tolerance:
        return (0.0, True, False)
    opening = target > neutral
    reach = -limits[0] if opening else limits[1]
    sign = 1.0 if opening else -1.0          # the throat grows the way we walk
    best = (0.0, neutral - target)
    previous = (0.0, neutral)
    used = 0
    bracket: tuple[float, float] | None = None
    for step in range(1, samples + 1):
        if used >= max_iterations or abs(reach) <= 1e-9:
            break
        displacement = reach * step / samples
        throat = throat_of(displacement)
        used += 1
        if sign * (throat - previous[1]) <= 0.0:
            break                            # the throat turned: stop short
        if abs(throat - target) < abs(best[1]):
            best = (displacement, throat - target)
        if sign * (throat - target) >= 0.0:
            bracket = (previous[0], displacement)
            break
        previous = (displacement, throat)
    if bracket is None:
        converged = abs(best[1]) <= tolerance
        return (best[0], converged, not converged)
    if abs(best[1]) <= tolerance:
        return (best[0], True, False)
    short, past = bracket
    while used < max_iterations:
        middle = 0.5 * (short + past)
        value = throat_of(middle) - target
        used += 1
        if abs(value) < abs(best[1]):
            best = (middle, value)
        if abs(value) <= tolerance:
            return (middle, True, False)
        if sign * value >= 0.0:
            past = middle
        else:
            short = middle
    return (best[0], abs(best[1]) <= tolerance, False)
