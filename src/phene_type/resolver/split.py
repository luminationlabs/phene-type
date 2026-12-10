"""Edge splitting at through-nodes (ARCHITECTURE §6 stage 6).

Every edge is cut at each node that lies on it, so after this stage **every
junction is a segment-end phenomenon**: a through-stroke contributes two
members to its junction (the incoming segment's end and the outgoing one's
start), each with its own tangent, and a counter can name exactly the
sub-stroke that lines it.

Splitting never re-shapes: the pieces are exact reparametrizations of the
parent centerline (de Casteljau), and they keep the parent's ``parent_edge``,
``role`` and ``form``, which is what preserves the identity role multiset.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from phene_type.resolver.geometry import Cubic, sub_path

__all__ = ["Piece", "split_path"]


@dataclass(frozen=True)
class Piece:
    """One segment of a split edge, in path order."""

    index: int
    cubics: tuple[Cubic, ...]
    start: str | None
    end: str | None


def split_path(cubics: tuple[Cubic, ...], cuts: Sequence[tuple[float, str]],
               start: str | None, end: str | None, *, closed: bool = False
               ) -> tuple[Piece, ...]:
    """Cut a centerline at ``(path parameter, node id)`` pairs.

    ``closed`` marks a loop: the pieces then run from one cut to the next and
    the last wraps through the seam, so a loop with one through-node yields one
    segment that starts and ends there.  With no cuts the path is returned
    whole, and a closed path with no cuts keeps ``start``/``end`` as ``None``.
    """
    ordered = sorted(cuts, key=lambda item: (item[0], item[1]))
    if not ordered:
        return (Piece(0, cubics, start, end),)
    if not closed:
        pieces: list[Piece] = []
        bounds = [0.0] + [t for t, _ in ordered] + [1.0]
        names = [start] + [node for _, node in ordered] + [end]
        for index in range(len(bounds) - 1):
            piece = sub_path(cubics, bounds[index], bounds[index + 1])
            pieces.append(Piece(index, piece, names[index], names[index + 1]))
        return tuple(pieces)
    pieces = []
    count = len(ordered)
    for index in range(count):
        t0, node0 = ordered[index]
        t1, node1 = ordered[(index + 1) % count]
        if index + 1 < count:
            piece = sub_path(cubics, t0, t1)
        else:
            piece = sub_path(cubics, t0, 1.0) + sub_path(cubics, 0.0, t1)
        pieces.append(Piece(index, piece, node0, node1))
    return tuple(pieces)
