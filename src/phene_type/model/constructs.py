"""The v2 block constructs: generators, relations and cross-glyph sharing.

Where :mod:`phene_type.model.placement_constructs` types the *values* of §2,
this module types the *blocks* of §§3-6, each with its own schema:

============= ========= =========================================
block         batch     spec §
============= ========= =========================================
``landmarks:``   2      §4.5 -- glyph-local named coordinates
``meets:``       2      §2.2 -- one member's end at a meeting
``terminals:``   2      one stroke END's finish and stop
``relations:``   5      §4.1 -- the two closed relation kinds
``symmetry:``    5      §4.2 -- the within-glyph generator
``same:``        5      §4.3 -- element identity within a glyph
``construction:``6      §5.1 -- whole-glyph derivation
``devices:``     7      §5.2 -- named sub-assembly export
``use:``         7      §5.2 -- device instantiation
``asserts:``     -      §6.2 -- evidence-only assertions (no geometry)
============= ========= =========================================

``asserts:`` has no batch: it steers no geometry by construction, so the
evidence checker is the whole of its implementation.

Everything here is frozen and iterated in sorted-key order, like the rest of
the model.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from phene_type.model.evidence import Evidence
from phene_type.model.placement import PlacementValue

__all__ = [
    "Assert",
    "BLOCK_BATCH",
    "Construction",
    "Device",
    "DeviceUse",
    "FINISH_PLANES",
    "FINISH_RESOLVES",
    "Finish",
    "Landmark",
    "MEETS_SEATS",
    "Meets",
    "MeetsBand",
    "Mirrored",
    "Override",
    "RELATION_KINDS",
    "Relation",
    "SAME_ANCHORS",
    "SAME_TRANSFORMS",
    "SHARE_MODES",
    "Stack",
    "STRENGTHS",
    "Same",
    "Symmetry",
    "SymmetryOverride",
    "TRANSFORMS",
    "TURN_CENTRES",
    "WIDTH_KINDS",
    "Taper",
    "TerminalSpec",
    "Width",
    "taper_multiplier",
]

#: Migration batch that gives each v2 block its resolver/expansion semantics.
BLOCK_BATCH: Mapping[str, int] = {
    "landmarks": 2, "meets": 2,
    "relations": 5, "symmetry": 5, "same": 5,
    "construction": 6,
    "devices": 7, "use": 7,
    "terminals": 2,
}
#: §4.1's relation list, closed at two kinds.
RELATION_KINDS = ("widest-at", "width-ratio")
#: §5.1's closed transform set.  ``reframe`` takes a frame argument.
TRANSFORMS = ("mirror-h", "mirror-v", "reframe(cap)", "reframe(x)", "rotate180")
#: ``construction: about:``, the turn's CENTRE, closed
#: at two words.  ``frame`` is the shipped behaviour and the default (the image
#: of a coordinate on a reflected axis is ``1 - v``, in frame units);
#: ``extent`` reflects about the midpoint of the SOURCE alternate's own resolved
#: centreline extent along that axis.  The set is closed for the reason
#: :data:`TRANSFORMS` is: a third word would be a parameter wearing a type
#: name.
TURN_CENTRES = ("frame", "extent")
#: §4.3's transform and anchor vocabularies.
SAME_TRANSFORMS = ("mirror-h", "scale", "translate")
SAME_ANCHORS = ("centred",)
#: §5.1's two sharing strengths.
STRENGTHS = ("is", "like")


@dataclass(frozen=True)
class Landmark:
    """One ``landmarks:`` entry -- a named single-axis coordinate (§4.5).

    A landmark is one glyph's shared fact, defined once per alternate and
    referenced by name wherever a placement value is legal.  It is **not**
    genome-overridable as a landmark: style freedom goes through a ``tunable``
    *inside* it, facing §2.9's gate.
    """

    name: str
    axis: str                      # "h" or "v"
    value: PlacementValue
    evidence: tuple[Evidence, ...] = ()


#: ``meets: seat:``, the three ways one member's end can sit at a meeting.  Closed, and closed for a reason: each
#: word names a DIFFERENT SURFACE of the host, and the population has exactly
#: three.
#:
#: * ``axis`` -- on the host's centreline at the node.  The default, and
#:   what ``through:`` + ``junction:`` says on its own.
#: * ``rail`` -- on the host's OFFSET BOUNDARY, half the host's own resolved
#:   weight off the node, on the side this member's far end lies
#:   (§2.15).
#: * ``along`` -- on the HOST MEMBER's centreline, ``gap:`` stem widths from
#:   the node (ARCHITECTURE §5.1).
#:
#: * ``inside`` -- within a ``tittle`` host: the member leaves from the
#:   host's middle, ``share:`` of the host's width there, its rail on the
#:   side it bulges toward running on the host's own rail (DESCRIPTION-SPEC
#:   §3.3).
#:
#: ``axis`` and ``rail`` are lateral facts about the host STROKE; ``along`` is
#: a longitudinal fact about a SIBLING member.  That is why ``host:`` names the
#: stem at a ``rail`` seat and the previous limb at an ``along`` one.
MEETS_SEATS = ("axis", "rail", "along", "inside")

#: What the ``at:`` node's stated height places at an ``along`` seat: the node
#: itself, or the ROOT, where the member leaves its host.
MEETS_PLACED = ("node", "root")


#: The planes a ``finish:`` may name.
#: ``auto`` is ARCHITECTURE §5.2's chain; the other three are the complete set
#: of planes that chain can RETURN, so an authored plane is always one the
#: engine could have chosen for itself.
#:
#: * ``auto`` -- the §5.2 chain.  The default, and the statement that this
#:   end's plane is STYLE: ``$terminal.angle`` is its dial.
#: * ``on`` -- ``on(<metric line>)``, the plane of a named horizontal metric
#:   line this end sits on.  Resolves to ``horizontal``.
#: * ``vertical`` -- the plane of a body-box edge.  The box's limits are ink
#:   limits, not lines a design draws against, so they carry no metric name
#:   and the direction is the name.
#: * ``cross-stroke`` -- square to this stroke.  Resolves to
#:   ``perpendicular``; the one plane that is a relation to the stroke rather
#:   than a fact about the frame.
#:
#: ``horizontal`` and ``perpendicular`` are NOT here and are refused by name:
#: a horizontal plane in this corpus is always some metric line's, and
#: ``on(<line>)`` says which -- which is what makes the claim checkable
#: against the node's own placement.
FINISH_PLANES = ("auto", "on", "vertical", "cross-stroke")

#: What each authored plane resolves to in ``Terminal.shear_reference``, which
#: is the closed set every renderer keys on (``horizontal`` / ``vertical`` /
#: ``perpendicular``).
FINISH_RESOLVES: Mapping[str, str] = {
    "on": "horizontal", "vertical": "vertical",
    "cross-stroke": "perpendicular",
}


@dataclass(frozen=True)
class Finish:
    """``finish: {plane: ...}`` -- the plane one free end's face is cut on.

    ``plane`` is one of :data:`FINISH_PLANES`; ``line`` is the metric line the
    ``on(...)`` form names and is ``None`` for every other plane.

    An authored plane is a claim that the plane is **structure**, so it is
    authored only where the population says so, and ``auto`` stays everywhere
    the plane is style.
    """

    plane: str = "auto"
    line: str | None = None
    #: ``swell: dof(<name>)`` -- how wide this free end is at its widest, over
    #: the lowercase stem: the diameter of the largest disc the terminal holds
    #: (tools/measure_terminal_swell.py).  ``None`` where the description
    #: states none.  Every terminal style draws it: a ``teardrop`` as a ball
    #: where it is wider than the stroke at the neck, and a cut end as the
    #: stroke's width at the cut (ARCHITECTURE section 5.2), so a sans and a
    #: serif genome share one description.
    swell: float | None = None
    swell_tunable: object | None = None        # Tunable | None
    swell_source: str = ""

    @property
    def reference(self) -> str:
        """The ``shear_reference`` this plane means, or ``auto``."""
        return FINISH_RESOLVES.get(self.plane, "auto")

    @property
    def source(self) -> str:
        """The authored text, for a diagnostic that quotes the claim back."""
        return f"on({self.line})" if self.plane == "on" else self.plane


#: The three things a description may say about its own width.  None of them
#: is a rank.
WIDTH_KINDS = ("like", "cluster", "dof")


@dataclass(frozen=True)
class Width:
    """``width:`` -- how wide this letter's body is, said without a rank.

    Exactly one of three forms, and the loader refuses anything else:

    * ``width: like(<glyph>)`` -- a **relation**: this letter is as wide as
      that one.  It costs the genome nothing; the number is the referent's.
      This is the purer essence, because a cluster is a population artifact
      whose membership can differ between a sans and a serif population while
      "b is as wide as d" is a statement about the letters.
    * ``width: {cluster: <name>}`` -- a **group the population isolates**:
      the diameter-0.030 agglomeration over the reference class's ink widths
      puts exactly these glyphs in one cluster.
      One genome key per cluster.
    * ``width: dof(<name>)`` -- this glyph's **own width freedom**, named for
      the glyph with the binding table's own glyph-scoping separator
      (``o@width``).  One genome key per dof.

    A ``like()`` chain must terminate at a ``cluster`` or a ``dof`` and may
    not cycle; :func:`phene_type.model.description.Corpus.width_root` walks
    it and the loader refuses both failures as the corpus parses.
    """

    kind: str
    name: str

    @property
    def source(self) -> str:
        """The authored text, for a diagnostic that quotes the claim back."""
        if self.kind == "cluster":
            return f"{{cluster: {self.name}}}"
        return f"{self.kind}({self.name})"

    @property
    def is_relation(self) -> bool:
        return self.kind == "like"


@dataclass(frozen=True)
class TerminalSpec:
    """One entry of a glyph's ``terminals:`` block, keyed by node.

    Two facts about one end of a stroke, and they are orthogonal:

    * ``finish`` -- the plane a **free** end is cut on (§5.2).
    * ``stop`` -- that the strokes meeting at this node **end** here rather
      than flowing through it -- *this stroke stops here*, which a device
      renderer cannot get from ``Terminal``, since that is free ends by
      definition and B and D have none.

    A free end takes ``finish:``; a junction member takes ``stop: true``, and
    may carry a ``finish:`` beside it naming the plane its device sits on.
    """

    finish: Finish | None = None
    stop: bool = False


@dataclass(frozen=True)
class MeetsBand:
    """``at: band(<host>, inset: <dof>)`` -- the band form of ``meets: at:``.

    The bowl-attachment band (§4.4).  It is the
    one ``at:`` form that names no node, because it PLACES two: the generator
    expands it into ``<edge>.top`` / ``<edge>.foot`` at ``{h: on(<host>),
    v: 1 - inset}`` / ``{h: on(<host>), v: inset}``, which become this edge's
    ``from``/``to`` and enter the host's ``through:`` list.  The ``1 - inset``
    arithmetic is internal to the construct: the language exposes none.

    The host is named INSIDE the form, so a band block does not also write
    ``host:`` -- one statement, once.
    """

    host: str
    inset: PlacementValue


@dataclass(frozen=True)
class Meets:
    """``meets:`` on an EDGE -- the one block for one member's end.

    One question, asked once: *where does this member's end sit relative to
    the host, and at what tangent?*

    ``at``      the node this member's end is at, **or** ``band`` for the band
                form (exactly one of the two is set).
    ``host``    the edge this member abuts.  Required for ``rail`` and
                ``along`` seats and for ``tangent:``; the band form names its
                host inside the form instead.
    ``seat``    one of :data:`MEETS_SEATS`; ``axis`` by default.
    ``gap``     ``along`` only: a ``$<role>.<param>`` in stem widths.  ``None``
                means the role-scoped default, ``$junction.limb_gap``, so a
                genome keeps one-word control of every limb gap.
    ``tangent`` ``True`` where the member leaves along ``host``'s own
                tangent.
    ``angle``   a ``$<role>.<param>`` in degrees, the departure from the base
                direction -- ``host``'s tangent where ``tangent`` is set (was
                ``springs:`` with a role-param ``by:``), the member's own form
                cardinal otherwise (was ``departs:``).
    ``around``  WHERE ROUND the host this member leaves it, as a
                ``dof()`` in degrees counter-clockwise from the host ring's
                own right extreme, measured in the host's NORMALISED frame
                (its centreline bounding box mapped to the unit square).  It
                is the only key of the block that STATES THE NODE'S POSITION,
                and it replaced the ten ``on(<ring>, near: {h:, v:})`` hints
                the ledger carried as seeds: a point on a ring is one degree
                of freedom, the hint spelled two, and the extra number was
                not geometry but an ordering rule.  Legal only where
                ``host``'s form is ``ring``.

    ``around`` and ``angle`` are orthogonal and the names are not a near-miss:
    ``around`` is WHERE the member leaves the host, ``angle`` is IN WHAT
    DIRECTION it leaves.  The key is not spelled ``along`` because
    :data:`MEETS_SEATS` already owns that word for a seat.

    **A kind is not here, and that is deliberate.**  ARCHITECTURE §5.1's own
    diagnosis of ``roots:`` -- *"a kind is one word for the whole meeting and
    this is a fact about one member"* -- cuts both ways: a seat, a gap and a
    tangent are one member's facts and live here; the KIND is the meeting's
    own word and stays on the node, where the 50-odd degree-2 junctions that
    have no member and no host can still declare one.
    """

    at: str | None = None
    band: MeetsBand | None = None
    host: str | None = None
    seat: str = "axis"
    gap: str | None = None
    tangent: bool = False
    angle: str | None = None
    #: ``around: dof(<feature>)`` -- the declared ring angle, as the
    #: parsed placement value (kind ``tunable``), or ``None``.
    around: object | None = None        # PlacementValue | None
    #: ``share: dof(<feature>)`` -- ``inside`` only: the member's width where
    #: it leaves, over the host's width there, as the parsed placement value
    #: (kind ``tunable``), or ``None``.
    share: object | None = None         # PlacementValue | None
    #: ``placed: root`` -- ``along`` only: the height the ``at:`` node states
    #: is where this member ROOTS on its host, and the node stands the gap
    #: back along the host from there.  ``"node"`` (the default) is the
    #: node's own height.
    placed: str = "node"
    evidence: tuple[Evidence, ...] = ()

    @property
    def places_node(self) -> bool:
        """Whether this block STATES its node's position.

        True for ``around:`` and nothing else.  A ``seat:`` moves an
        endpoint off a node that something else placed; ``around:`` is the
        placement.
        """
        return self.around is not None

    @property
    def host_edge(self) -> str | None:
        """The edge this member abuts, whichever form named it."""
        return self.band.host if self.band is not None else self.host


@dataclass(frozen=True)
class Relation:
    """One ``relations:`` entry (§4.1).

    ``kind`` is one of :data:`RELATION_KINDS`.  ``width-ratio`` names ``of``
    and ``to`` and states ``value``; ``widest-at`` names ``of`` and states
    ``v``.  ``domain`` is the domain the relation claims, checked against the
    cited measure's own domain by F5 (§3.5, B3d).
    """

    kind: str
    of: str
    to: str | None = None
    value: float | None = None
    v: PlacementValue | None = None
    domain: str | None = None
    evidence: tuple[Evidence, ...] = ()
    #: The ledger row ``value:`` was joined from, when the
    #: relation cited one instead of carrying its own number.
    value_origin: object | None = None   # Origin | None


@dataclass(frozen=True)
class SymmetryOverride:
    """One ``overrides:`` entry: a measured asymmetry, with mandatory evidence."""

    target: str                    # "mirror(side)" or a generated node id
    placement: Mapping[str, PlacementValue]
    evidence: tuple[Evidence, ...] = ()


@dataclass(frozen=True)
class Symmetry:
    """``symmetry:`` -- the within-glyph generator (§4.2).

    ``about`` (point) or ``axis`` (mirror) is **structural only** (B1): the
    validator rejects ``$role.param``, ``tunable`` and every other
    genome-dependent quantity syntactically, because a generated half that
    reads a style lever loses its frame obligation under any genome that moves
    the lever.
    """

    kind: str                      # "point" | "mirror"
    about: Mapping[str, PlacementValue] = None   # type: ignore[assignment]
    maps: Mapping[str, str] = None               # type: ignore[assignment]
    generates: Mapping[str, str] = None          # type: ignore[assignment]
    overrides: tuple[SymmetryOverride, ...] = ()
    evidence: tuple[Evidence, ...] = ()

    def __post_init__(self) -> None:
        for field in ("about", "maps", "generates"):
            if getattr(self, field) is None:
                object.__setattr__(self, field, {})


@dataclass(frozen=True)
class Same:
    """``same:`` -- this edge's geometry is that edge's, transformed (§4.3)."""

    as_edge: str
    transform: str
    anchor: str | None = None
    ratio_value: float | None = None
    ratio_domain: str | None = None
    ratio_evidence: tuple[Evidence, ...] = ()
    #: The ledger row ``ratio.value`` was joined from.
    ratio_origin: object | None = None   # Origin | None


@dataclass(frozen=True)
class Construction:
    """``construction:`` -- whole-glyph derivation by reference (§5.1).

    ``from_letter``/``from_alternate`` pin the source *form*, explicitly and
    by design: a derivation is from a form, not from whatever a genome
    selects, and the validator warns when a genome's selection differs.
    ``strength`` is ``is`` (no override may exist; identity is asserted) or
    ``like`` (overrides are legal *with evidence*, and deviations are
    expected, enumerated and welcome).
    """

    from_letter: str
    from_alternate: str
    transform: str
    strength: str
    #: v2 §14.2 -- other transforms of the SAME source that also yield this
    #: letter: a chirality freedom the description declares, validated exactly
    #: like the neutral (identity row, F3 name maps).  ``u`` may be ``n``
    #: rotated or ``n`` mirrored; ``d`` admits no alternate, because only a
    #: mirror-h of b yields a d.  A genome's ``derivations: {prefer: ...}``
    #: chooses among *these* and nothing else, which is what makes the
    #: preference unable to change which letter results.
    alternates: tuple[str, ...] = ()
    #: The turn's CENTRE, ``frame`` (the default) or ``extent``.  The
    #: language has three 180-degree turns (``mirror()`` under ``symmetry:
    #: {kind: point}`` within a glyph, ``transform: rotate180`` between them,
    #: and the genome's selection channel); this is the word for *where the
    #: turn's centre is*.  Under ``frame`` the
    #: derived left quote lands **525.5 font units low** in neutral-grotesque
    #: -- 1.001 x-heights, 2.04x the mark's own height -- because the frame is
    #: the right centre only when the mark fills the reflected axis (the paren
    #: spans 1.341 cap of a cap frame; b/d/p/q span their frames) and the wrong
    #: one when the mark occupies a narrow band inside it (the quote occupies
    #: 0.683-1.042 of a cap frame, whose centre is at 0.5, not 0.862).  Under
    #: ``extent`` the same derivation lands 5.3 units low: 99.0 % of the error
    #: is the centre.
    #:
    #: ``extent`` is structural: the worry about a generated half reflected
    #: about a style lever is that it loses its frame obligation.  Under
    #: ``about: extent`` the
    #: image band **is** the source band, in every genome, *by construction* --
    #: the turn maps ``[lo, hi]`` to ``[lo, hi]`` whatever they resolve to.  It
    #: cannot smuggle a style choice because it makes no choice.
    about: str = "frame"
    evidence: tuple[Evidence, ...] = ()
    overrides: Mapping[str, "Override"] = None    # type: ignore[assignment]
    rename: Mapping[str, str] = None              # type: ignore[assignment]

    def __post_init__(self) -> None:
        for field in ("overrides", "rename"):
            if getattr(self, field) is None:
                object.__setattr__(self, field, {})


@dataclass(frozen=True)
class Override:
    """One ``overrides:`` entry of a ``construction:`` or ``use:``.

    An override may re-place a component, **or re-evidence it** at the same
    position with the deriving glyph's own measurement; both
    carry mandatory evidence.
    """

    target: str
    placement: Mapping[str, PlacementValue] = None   # type: ignore[assignment]
    evidence: tuple[Evidence, ...] = ()
    #: v2.3 §4.4 -- an ``identity: <dimension>`` CITATION of the structural
    #: layer, in the ``evidence:`` slot's position and **not** an evidence
    #: kind.: identity is not an evidence class, and the
    #: grammar closes at six kinds.  What is wider is what counts as a
    #: WARRANT -- an ``evidence:`` tag or an ``identity:``
    #: citation -- never the requirement that there be one.  Admitted only
    #: where the placement carries no magnitude, which is what keeps it from
    #: being a laundering channel.
    identity: str | None = None

    def __post_init__(self) -> None:
        if self.placement is None:
            object.__setattr__(self, "placement", {})

    @property
    def is_evidence_only(self) -> bool:
        return not self.placement

    @property
    def warranted(self) -> bool:
        """An ``evidence:`` tag OR an ``identity:`` citation (§4.5)."""
        return bool(self.evidence) or self.identity is not None


@dataclass(frozen=True)
class Stack:
    """``stack:`` on a tittle edge -- the dot's clear space and height (§6.4).

    Batch 2's ledger item 11 recorded the gap: ``tittle.gap`` (clear space
    between the x-line and the dot's foot) and ``tittle.size`` (the dot's own
    height) have no expressible consumer, because no v2 value form composes a
    metric with a parameter and ground rule 1 forbids arithmetic.  The
    composition belongs to the tittle DEVICE, which owns the stack, and this
    is that construct: a generator whose
    arithmetic is internal, generating ``<edge>.foot`` at ``over + gap`` and
    ``<edge>.top`` at ``over + gap + size``.  The language exposes none of the
    addition; the corpus states three facts by name.
    """

    over: str                      # the metric the clear space is measured from
    gap: PlacementValue
    size: PlacementValue
    axis: PlacementValue           # the vertical the stack stands on
    evidence: tuple[Evidence, ...] = ()


def taper_multiplier(s: float, ratio: float, *, tent: bool,
                     at_start: bool) -> float:
    """``m(s)``: the taper multiplier, normatively, once.

    ``s`` is arc length along the constructed centreline, normalised to
    [0, 1] in the edge's own ``from`` -> ``to`` direction; ``ratio`` is the
    RESOLVED ratio (the ledger neutral plus the genome's delta); ``tent`` says
    both endpoints were named and ``at_start`` says the single named end is
    the path's start::

        one node named, at the s = 1 end:  m(s) = 1 + (ratio - 1) * s
        one node named, at the s = 0 end:  m(s) = 1 + (ratio - 1) * (1 - s)
        both endpoints named (the tent):   m(s) = ratio
                                                  + 2 * (1 - ratio)
                                                    * min(s, 1 - s)

    so ``m`` is 1 at the wide end, ``ratio`` at each named end, and exactly 1
    at the tent's waist.  The nominal weight the renderer draws is
    ``w_law(s) * m(s)``.

    **Linear in ARC LENGTH, and this function is where that is fixed.**  Two
    thicknesses do not determine a profile: linear in arc length, linear in the
    frame coordinate and a mild superellipse are indistinguishable on the
    exclamation's straight vertical bar (they coincide) and distinguishable on
    the quote's arc.  Arc length is chosen because the two width modulations
    the renderer already carries -- junction relief and the spine cusp -- are
    arc-length parameterised in the same stroke profile, so it is the reading
    that costs no new machinery and matches the ones beside it; a third
    parameterisation in one function is a drift the measurement cannot
    referee.  It is a choice, not a finding.

    The tent's waist is not a convention either:
    ``parenleft_thickness_over_lc_stem`` is **1.0017** over 72 faces -- the
    paren *is* a stem thick at its middle -- and ``parenleft_waist_v_over_span``
    is 0.4999 with sd 0.0097.  ``m(1/2) = 1`` is the measurement.
    """
    s = min(max(float(s), 0.0), 1.0)
    if tent:
        return ratio + 2.0 * (1.0 - ratio) * min(s, 1.0 - s)
    u = (1.0 - s) if at_start else s
    return 1.0 + (ratio - 1.0) * u


@dataclass(frozen=True)
class Taper:
    """``taper:`` on an EDGE -- the one width fact a description may state.

    Read: *this member's stroke narrows toward
    ⟨at⟩, to ⟨ratio⟩ of the width the weight law gives it.*

    **Why it exists.**  A description's whole vocabulary for stroke width was
    one word -- the ``role:`` -- so every edge of one role in one frame under
    one genome was the same width at the same angle, everywhere in the corpus,
    and there was no field an author could write to say otherwise.  The
    72-face population says that is one word short: ``exclam_bar_taper_ratio``
    (foot over top) has a **maximum of exactly 1.000** over 72 faces -- four
    faces draw the bar monoline, sixty-eight narrow it downward, and not one
    inverts it.  The magnitude is FREE with a range of 0.735; the *sign* is
    pinned by the whole population.  That is a direction the structure states
    and a magnitude the genome owns, which is exactly two grammatical
    positions.

    **``at`` names a NODE, never an end** (``from``/``to``), on ``springs:``'s
    own ground: a mirror or rotation reverses an edge's sense, so a field
    keyed to "the ``from`` end" would have to be flipped by the transform,
    while a node id maps through the rename table exactly as ``on()``'s edge
    id does.  It is what makes ``taper: {at: mark.tip}`` under ``rotate180``
    map to ``at: mark.tip`` and the turned mark come out thick at the bottom
    for free (§3.5).

    One node is the wedge; **two** is the tent -- the parenthesis, thick at
    its waist and relieved at both terminals.  ``m(1/2) = 1`` there is not a
    convention: ``parenleft_thickness_over_lc_stem`` is 1.0017, i.e. the paren
    *is* a stem thick at its middle.

    **``ratio`` is in (0, 1] and is never a bare number and never a
    ``$role.param``.**  Above 1 is refused (``taper-widens``) and the refusal
    is the construct's structural content: the description says which end is
    thin *by naming it*, so a face that inverted the bar would be a different
    **description**, not a different number -- which keeps
    ``_check_body_box``'s conservatism sound.  A role parameter is refused
    because a role is shared by every glyph of that role and the population
    has no such shared quantity: the exclamation's 0.606, the quote's 0.539
    and the paren's 0.769 are three different facts about three marks.

    **The multiplier.**  Let ``s`` be arc length along the constructed
    centreline normalised to [0, 1], ``w_law(s)`` the weight law's value at
    the local tangent and role, and ``r`` the resolved ratio::

        one node named (say the s = 1 end): m(s) = 1 + (r - 1) * s
        both endpoints named:              m(s) = r + 2 * (1 - r) * min(s, 1 - s)

    and ``w(s) = w_law(s) * m(s)``.  Linear in **arc length**, normatively, so
    a later implementation cannot quietly pick another reading: the two
    existing width modulations (``reliefs``, ``cusp``) are arc-length
    parameterised in the renderer's own stroke profile, and a third
    parameterisation in one function is a drift the data cannot referee
    (§7 item 3).

    **Why a multiplier and not a replacement.**  ``$shoulder.taper``
    *replaces* ``contrast`` because the measured arch apex is heavier than the
    contrast law predicts and the law is wrong there.  Nothing here says the
    law is wrong: the exclamation's bar is vertical, the law gives it full
    weight, and the population says the *bar* narrows.  Multiplying keeps the
    two statements separable, so a genome that raises ``contrast`` still gets
    a bar whose two ends stand in the declared ratio.

    ``ratio`` carries the authored/ledger magnitude and ``tunable`` the DOF
    the genome moves, exactly as :class:`~phene_type.model.placement_constructs.Camber`
    does.  Unlike ``camber:`` there is no sense for a transform to flip: a ratio
    is dimensionless and sense-independent, so the transform maps ``at`` and
    nothing else.
    """

    #: the end(s) this member is NARROWEST at -- one node id, or two
    at: tuple[str, ...]
    #: the resolved magnitude in (0, 1], before the genome's delta
    ratio: float
    #: the declared DOF, when ``ratio:`` is a ``tunable(...)``
    tunable: object | None = None          # Tunable | None
    evidence: tuple[Evidence, ...] = ()
    #: the authored text, for prose and diagnostics
    source: str = ""
    #: the ledger row the magnitude was joined from, when it was joined
    origin: object | None = None           # Origin | None

    @property
    def is_tent(self) -> bool:
        """Whether both endpoints are named -- the two-node form (§2.4)."""
        return len(self.at) == 2








#: §5.2's two sharing modes (0b-forced).  ``full`` shares structure *and*
#: frame-relative numbers; ``structure`` shares the graph, roles, forms and
#: port, and the consumer authors its own placements.
SHARE_MODES = ("full", "structure")


@dataclass(frozen=True)
class Device:
    """One exported ``devices:`` entry -- nodes + edges + ports (§5.2)."""

    name: str
    nodes: tuple[str, ...]
    edges: tuple[str, ...]
    ports: Mapping[str, str]


@dataclass(frozen=True)
class DeviceUse:
    """One ``use:`` entry -- a device instantiated and welded into this graph."""

    letter: str
    device: str
    weld: Mapping[str, str]
    #: §5.2's ``share:`` mode -- the split 0b forced.  ``full`` instantiates the
    #: device's numbers too; ``structure`` takes only its graph and the
    #: consumer authors its own placements, each facing the ordinary evidence
    #: rules.  The falsification behind the split: tailed-l tails are
    #: systematically SHORTER than the same face's t tail (FREE, mean -0.572
    #: lowercase stems), so l ← t is real as structure and false as metrics.
    share: str = "full"
    strength: str = "like"
    overrides: Mapping[str, Override] = None      # type: ignore[assignment]
    #: v2.3 §3.3 -- ``ports: {<port>: {junction: <kind>}}``: the junction kind
    #: each named port carries **in this graph**.  A node's junction kind is a
    #: fact about the graph it is in, and a device instantiates its nodes as if
    #: it were a fact about the device; the device is right to have no opinion
    #: (it cannot know what will be welded to its port) and the consumer, which
    #: does know, had no channel to say it.  This is that channel.  It is NOT
    #: an override: ``construction-override-budget`` does not count it and
    #: ``strength: is`` admits it, because a port-junction is not an exception
    #: to the device -- it is the device working.  ``_check_graph`` still runs
    #: afterwards with ``_JUNCTION_DEGREE`` unchanged, so a wrong kind is still
    #: a ``degree-mismatch``: the construct adds a place to write a true
    #: statement, never an exemption.
    ports: Mapping[str, str] = None               # type: ignore[assignment]
    #: Phase 8 batch 6 -- ``crossings: {<local node>: <waypoint id>}``: a
    #: named waypoint of the device's edge becomes the consumer's own junction
    #: node, so a consumer stroke can pass THROUGH the device where the
    #: device already names the place (the dollar sign's bar through the s's
    #: crown, inflection and belly).  The node is declared in the consumer
    #: with its kind and no ``at:``; its placement is the waypoint's, the
    #: owner's number, and the waypoint's tangent rides on the node reference.
    crossings: Mapping[str, str] = None           # type: ignore[assignment]
    #: v2.3 §3.3 -- ``as: {<owner id>: <consumer id>}``, the rename map
    #: ``construction:`` already has.  Its purpose is the same device TWICE in
    #: one alternate, which today is a dead end (the second instantiation would
    #: overwrite the first).
    renames: Mapping[str, str] = None             # type: ignore[assignment]
    #: The frame axes a ``construction:`` reflected the CONSUMER about,
    #: recorded here so the
    #: device is instantiated turned with the glyph that welds it.  ``()`` for
    #: every authored use, and the corpus cannot spell it -- it is the internal
    #: half of the construct, exactly as :class:`Camber`'s ``reflected`` and
    #: ``AttachBand``'s ``complement`` are.
    #:
    #: **Why the device turns with the consumer**, for the derivation's
    #: warrant rather than for taste -- ``_expand_uses`` runs last, so without
    #: this it would weld the device in **unturned**:
    #:
    #: 1. Every derivation's evidence row is measured over the **whole ink of
    #:    both glyphs** -- ``b_vs_q_skeleton_rms_over_lc_stem``,
    #:    ``quoteleft_over_quoteright_turn_defect``.  An image containing an
    #:    unturned part is not the object those rows measure, so the citation
    #:    that warrants the derivation would be about a different drawing.
    #:    Turning the device is what makes the citation true.
    #: 2. Rule Zero.  If a turned consumer needed its device the other way up,
    #:    the only expression left would be authoring a second device -- the
    #:    corpus stating one fact twice, which is what §4.2 and §5.1 exist to
    #:    prevent.
    #: 3. The owner is still never edited (§5.2).  The turn is applied to the
    #:    **instance**, where the device is welded into this graph, and the
    #:    device's own declaration is read exactly as before.  ``period``'s dot
    #:    is point-symmetric, so turning it is the identity and the dot family's
    #:    unity is untouched; the marks that are NOT symmetric -- the comma's
    #:    head and tail -- are precisely the ones a turned consumer needs turned.
    #: 4. The refusals carry over unchanged and honestly: a device carrying a
    #:    ``stack:`` under a vertical reflection raises ``turn-over-a-stack``,
    #:    because a hanging stack is still not something the language can say.
    #:
    #: The ids do **not** turn.  ``as:`` has already given the consumer its own
    #: names for the device's parts, and mapping them again here would rename a
    #: graph the author has just finished naming; what turns is where the parts
    #: sit and which way their strokes run.
    turned: tuple[str, ...] = ()
    evidence: tuple[Evidence, ...] = ()

    def __post_init__(self) -> None:
        if self.overrides is None:
            object.__setattr__(self, "overrides", {})
        if self.ports is None:
            object.__setattr__(self, "ports", {})
        if self.renames is None:
            object.__setattr__(self, "renames", {})

    def rename(self, identifier: str) -> str:
        """This device id as it is instantiated here (identity without ``as:``)."""
        return self.renames.get(identifier, identifier)


@dataclass(frozen=True)
class Assert:
    """One ``asserts:`` entry -- an evidence-only claim, steering no geometry."""

    evidence: Evidence


@dataclass(frozen=True)
class Mirrored:
    """The bare ``mirrored`` entry that terminates a ``through`` list (§4.2).

    It appends, in reverse order, the images of the preceding waypoints
    *except* those flagged ``unpaired: true`` -- a waypoint the path crosses
    once, near the centre (s's inflection).
    """

    marker: str = "mirrored"
