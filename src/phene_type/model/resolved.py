"""ResolvedGlyph — the renderer input (ARCHITECTURE §5).

Everything here is frozen, fully resolved and in **font units**: the genome
has been applied, so every number a renderer needs is concrete and no renderer
ever reads YAML.  Sequences are ordered deterministically: ``segments`` is in
**declaration order** (the corpus file's ``edges:`` order, carried on
:attr:`Segment.order`), every other sequence is sorted by id.
Angles are degrees CCW from +x in font-unit space.

Two conventions are worth stating once, because they are easy to get backwards:

* ``JunctionMember.tangent_deg`` and ``Terminal.direction_deg`` both point
  **away** from the node along the segment — outgoing for a member, outward
  for a terminal.  A member attached by its ``end`` therefore reports the
  reverse of the segment's direction of travel at that end, which is what
  makes member angles directly comparable at a junction (the arch's entry
  angle is the difference between two of them).
* Every junction is a *segment-end* phenomenon: the resolver has split every
  edge at its through-nodes (ARCHITECTURE §6 stage 6), so a through-stroke
  contributes two members, one per side.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from phene_type.model.constructs import taper_multiplier
from phene_type.model.frames import Frame

__all__ = [
    "BoundarySpan",
    "Counter",
    "Cubic",
    "Frame",
    "Junction",
    "JunctionMember",
    "ParamValue",
    "Point",
    "ResolvedGlyph",
    "Segment",
    "StyleSlice",
    "TaperProfile",
    "Terminal",
]

Point = tuple[float, float]
#: One cubic Bézier in font units: ``(p0, c1, c2, p3)``.
Cubic = tuple[Point, Point, Point, Point]
#: Registry parameter value; ``str`` only for enum-valued params.
ParamValue = float | str


@dataclass(frozen=True)
class TaperProfile:
    """One segment's share of its parent edge's ``taper:``.

    The declaration is per **edge** and the resolver splits an edge at its
    through-nodes, so a taper belongs to the whole parent path and each piece
    carries the slice of it that is its own: ``s0``/``s1`` are this piece's
    arc-length range within the parent, normalised to [0, 1] in the parent's
    ``from`` -> ``to`` direction.  Computing the profile per piece would let
    two pieces of one stroke disagree about the width at the node they share
    -- the same defect the overshoot runs are re-joined per parent edge to
    avoid.

    ``ratio`` is RESOLVED: the ledger neutral plus the genome's delta for the
    declared feature, checked at resolve against (0, 1].
    """

    ratio: float
    tent: bool
    at_start: bool
    s0: float
    s1: float

    def at(self, u: float) -> float:
        """``m`` at a piece-local arc fraction ``u`` in [0, 1]."""
        u = min(max(float(u), 0.0), 1.0)
        return taper_multiplier(self.s0 + (self.s1 - self.s0) * u,
                                self.ratio, tent=self.tent,
                                at_start=self.at_start)


@dataclass(frozen=True)
class Segment:
    """A constructed centerline run between two graph attachments.

    ``id`` is ``"<glyph>.<edge id>"``, or ``"<glyph>.<edge id>#0"``,
    ``"#1"``, ... in path order when the edge was split at through-nodes.
    ``parent_edge`` is the corpus edge id, which splitting preserves, so
    role-level styling and the identity role multiset are unaffected by
    splitting.  ``start``/``end`` are node ids and are ``None`` only for an
    unsplit ``loop``.
    """

    id: str
    parent_edge: str
    role: str
    form: str
    centerline: tuple[Cubic, ...]
    start: str | None
    end: str | None
    style: Mapping[str, ParamValue]
    #: This piece's share of its parent edge's declared ``taper:``, or
    #: ``None``.
    taper: TaperProfile | None = None
    #: ``meets: seat: inside`` -- where this piece's stroke leaves a dot from
    #: inside it: ``(the seated end is this piece's START, the stroke's full
    #: width there in font units)``, or ``None``.  A renderer draws the
    #: stroke that wide where it leaves, its own modulation kept along it,
    #: and draws the dot whole: the seat is inside the dot, not a weld.
    seat: tuple[bool, float] | None = None
    #: This segment's place in **emission order**: 0-based, dense, unique within the glyph, and equal to this
    #: segment's index in :attr:`ResolvedGlyph.segments`.  It is the corpus
    #: file's ``edges:`` order, pieces of one split edge kept adjacent and in
    #: path order.
    #:
    #: It is an INDEX, not a name: reading it commits a renderer to no
    #: letter, no edge id and no spelling.  With ``id`` as the only ordering a
    #: renderer would have to sort by name, and a rename would rotate contour
    #: start points.
    order: int = 0


@dataclass(frozen=True)
class JunctionMember:
    """One stroke end meeting at a junction.

    ``stop`` says *this stroke stops here*: this member's own stroke ENDS at
    the junction rather than flowing through it.  It is the corpus's statement
    (``terminals: {<node>: {stop: true}}``), not a reading of the graph, and
    it is the fact a device renderer cannot get from ``Terminal`` -- that is a
    FREE end by definition, so B and D, whose stems begin and end where a bowl
    attaches, have none at all.
    """

    segment: str
    which_end: str  # "start" | "end"
    tangent_deg: float
    stop: bool = False


@dataclass(frozen=True)
class Junction:
    """A place where strokes meet; ``kind`` is the §5.1 taxonomy."""

    id: str
    kind: str
    position: Point
    members: tuple[JunctionMember, ...]
    style: Mapping[str, ParamValue]


@dataclass(frozen=True)
class Terminal:
    """A free stroke end; ``style`` is the §5.2 taxonomy.

    ``shear_reference`` is resolved (never ``auto``) and ``shear_angle_deg`` is the
    deviation from that reference plane.
    """

    id: str
    style: str
    position: Point
    direction_deg: float
    shear_reference: str
    shear_angle_deg: float
    segment: str
    which_end: str
    #: the end's swell in font units -- the diameter of the largest disc it
    #: holds -- where the description declares one (``finish: {swell:}``),
    #: with the genome's delta folded in; ``None`` elsewhere.  Drawn on
    #: every terminal style: a ``teardrop``'s ball, or a cut end's width at
    #: its cut (ARCHITECTURE section 5.2).
    swell: float | None = None


@dataclass(frozen=True)
class BoundarySpan:
    """A stretch of one segment's centerline lining a counter.

    ``t0``/``t1`` are curve parameters on that segment's whole centerline
    (0 at its start, 1 at its end) walked in boundary order, so ``t0 > t1``
    means the walk runs against the segment's own direction.  ``side`` names
    the offset side facing the counter *in the segment's own direction*.
    """

    segment: str
    t0: float
    t1: float
    side: str  # "left" | "right"


@dataclass(frozen=True)
class Counter:
    """A counter region: an ordered boundary walk plus, if open, its mouth."""

    id: str
    type: str  # "closed" | "open" | "aperture"
    boundary: tuple[BoundarySpan, ...]
    opening: tuple[str, ...]
    opening_chord: tuple[Point, Point] | None
    faces: str | None


@dataclass(frozen=True)
class StyleSlice:
    """The genome, resolved, as the renderer sees it.

    ``renderer_params`` is the one renderer-aware field and the resolver emits
    it empty; the pipeline driver injects it after resolution (decision 14).
    """

    stem_width: float
    contrast: float
    params: Mapping[str, Mapping[str, ParamValue]]
    counters: Mapping[str, float]
    renderer_params: Mapping[str, ParamValue]
    #: ``weights.stem``, the LOWERCASE stem the dot device's width is
    #: measured in.  It equals ``stem_width``
    #: everywhere but a cap-framed glyph, where ``stem_width`` is the genome's
    #: ``weights.cap_stem`` and the dot is still the lowercase mark it is in
    #: the period (``exclam_over_period_dot_width_ratio`` 0.9894, n 72).
    #: ``None`` means "no separate stem".
    #:
    #: It is a statement rather than a channel: the ratio a consumer actually
    #: draws the dot at is resolved onto each ``tittle`` segment's own style
    #: slice (``Segment.style["width"]``, expressed against ``stem_width``), so
    #: no renderer or evaluator has to combine two stems for itself.  The same
    #: slice is also where a narrowed tittle would be expressed, which is why
    #: the consumers read the slice and not the two registry numbers.
    dot_stem: float | None = None
    #: ``weights.stress``, the angle in degrees the weight law tilts a round's
    #: axis by (``model/weight.py``); 0, the vertical axis, is the identity,
    #: and a dump omits it there (``resolver.dump.glyph_dict``).
    stress: float = 0.0


@dataclass(frozen=True)
class ResolvedGlyph:
    """One glyph, fully resolved: the contract between resolver and renderer.

    ``segments`` is emitted in **declaration order**: the order the
    corpus file writes its ``edges:``, with the pieces of a split edge kept
    adjacent and in path order, and with :attr:`Segment.order` stating that
    position on the record itself.  A renderer that chooses contour order, or a
    contour's start point, follows it; **no renderer may re-sort segments by
    name**, because an id is a spelling and a spelling is not a design decision.
    """

    name: str
    codepoint: int | None
    frame: Frame
    segments: tuple[Segment, ...]
    junctions: tuple[Junction, ...]
    terminals: tuple[Terminal, ...]
    counters: tuple[Counter, ...]
    style: StyleSlice
