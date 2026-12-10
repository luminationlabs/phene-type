"""The ink a renderer draws past a glyph's body, side by side (R7's reach).

A width dial is the glyph's BODY, the box its strokes' nominal ink spans
(DESCRIPTION-SPEC §1).  A renderer may draw ink past it: the serif renderer's
slabs at a stem's foot or head, a teardrop's disc.  ``tools/generate_genomes.py``'s
rule R7 subtracts that reach from an ink-width row to get the body, and tier 1
(:mod:`phene_type.evaluate.skeleton_adapters`) adds it back to the body to get
the ink box a population row measures.  Both read it here, so the two are one
reading and cannot drift apart.

The reading: draw the glyph once by the genome's renderer and once by
:data:`BODY_RENDERER`, the stroke body every ink renderer here shares, and on
each side take the drawn ink past the body's own ink, or past the frame where
that ink stands past it.  Only a side the strokes SPAN counts: a stem centred
in a wider frame (the I) has a frame its row already made wide enough.  A side
within :data:`REACH_TOLERANCE` reads zero.
"""

from __future__ import annotations

from typing import Mapping

from phene_type.model.description import Genome
from phene_type.model.resolved import ResolvedGlyph

__all__ = ["BODY_RENDERER", "REACH_TOLERANCE", "draws_past_body",
           "reach_sides"]

#: R7's body: the stroke body every ink renderer here shares -- the serif
#: renderer draws grotesque's body and adds its devices to it.
BODY_RENDERER = "grotesque"
#: R7's tolerance: ink past the body by no more than ARCHITECTURE §7.3's one
#: frame unit is inside the frame, and counts as none.
REACH_TOLERANCE = 1.0


def draws_past_body(renderer: str) -> bool:
    """Whether ``renderer``'s reach is read at all: the body renderer draws
    the body, so nothing is drawn to find that it draws nothing past it."""
    return renderer != BODY_RENDERER


def reach_sides(resolved: Mapping[str, ResolvedGlyph], genome: Genome,
                renderer: str | None = None
                ) -> dict[str, tuple[float, float]]:
    """Per glyph, ``(left, right)``: the font units ``renderer`` draws past
    the body on each side.

    ``renderer`` defaults to the genome's own.  A side within
    :data:`REACH_TOLERANCE`, or one the strokes do not span, reads 0.0, and a
    glyph with no reach on either side is left out; a renderer that draws
    nothing past the body returns ``{}`` without drawing.
    """
    renderer = renderer or genome.renderer
    if not draws_past_body(renderer):
        return {}
    from phene_type.build import driver                 # noqa: PLC0415

    def extents(engine: str) -> dict[str, tuple[float, float]]:
        _, outlines = driver.render_glyphs(resolved, genome, renderer=engine)
        out = {}
        for name, contours in outlines.items():
            xs = [p[0] for contour in contours for seg in contour for p in seg]
            if xs:
                out[name] = (min(xs), max(xs))
        return out

    body, drawn = extents(BODY_RENDERER), extents(renderer)
    out: dict[str, tuple[float, float]] = {}
    for name in sorted(set(body) & set(drawn)):
        frame = resolved[name].frame
        # Only a side the strokes SPAN corrects: there the stroke's ink
        # stands on the frame's edge or past it, and moving the frame moves
        # the ink past it.  The I's one stem stands centred in a frame its
        # row made wide enough for the slabs, so its frame already holds them
        # and reads as it stands.  A stroke past the edge (the y's tail, a few
        # units at a narrow body) spans as one on it does: were it read as
        # short of the edge, the y's reach would flip between one slab and
        # two as its width crossed that point, and never settle.
        spans = (body[name][0] - frame.body_left <= REACH_TOLERANCE,
                 frame.body_right - body[name][1] <= REACH_TOLERANCE)
        # On a side the strokes span, the reach is the ink past the frame's
        # edge or past the strokes' own ink, whichever reach is longer.  A
        # terminal the renderer draws past the body (a teardrop's disc on
        # the r's arm or the f's hook) is drawn by the body renderer too:
        # read against the strokes alone it was body, read against the
        # frame it is reach, as a slab is.  A side the strokes do not span
        # reads nothing past the frame either: there the ink does not move
        # with the frame, so ink read past it grows as the frame narrows
        # and the reach never settles (the transitional I's slabs, 12.7
        # units past its frame, ran to 76 in six passes).
        # The frame is read where the strokes' ink stands past it by more
        # than the tolerance: within it the two are one edge, and the
        # outline's whole-unit rounding would otherwise move every reach by
        # a fraction of a unit.
        inner = (frame.body_left
                 if frame.body_left - body[name][0] > REACH_TOLERANCE
                 else body[name][0],
                 frame.body_right
                 if body[name][1] - frame.body_right > REACH_TOLERANCE
                 else body[name][1])
        left = inner[0] - drawn[name][0] if spans[0] else 0.0
        right = drawn[name][1] - inner[1] if spans[1] else 0.0
        left = left if left > REACH_TOLERANCE else 0.0
        right = right if right > REACH_TOLERANCE else 0.0
        if left or right:
            out[name] = (left, right)
    return out
