"""The v2 placement value forms.

v1 admits three placement values (number | symbolic vertical ref |
``$role.param``); v2 admits ten more, each a closed named construct with
fixed semantics -- no arithmetic, no nesting beyond what is written here.
This module holds the **typed payloads** and the parser for
them; :mod:`phene_type.model.placement` owns the union type and the v1
forms.  A form whose migration batch has not landed raises
:class:`UnimplementedConstruct` naming that batch if a build asks for its
geometry.

+-------------------+--------+-------------------------------------------+
| form              | batch  | spec §                                    |
+===================+========+===========================================+
| ``centre``        | 1      | §2.2 -- the named structural centre        |
| ``on(e)``         | 1      | §2.4 -- the derivation value               |
| ``solve``         | 1      | §2.5 -- constraint-determined placement    |
| ``level(n)``      | 1      | §2.10 -- same height by reference          |
| ``above/below/``  | 2      | §2.7 -- one frozen 0.05 lattice step       |
| ``beside/inboard``|        |                                           |
| ``{ref:,times:}`` | 2      | §2.6 -- scaled metric refs                 |
| landmark name     | 2      | §4.5 -- a glyph-local named coordinate     |
| ``ink(x)``        | 3      | §3.4 -- the ink domain                     |
| ``{derive:``      | 4      | §3.3 -- aperture mouth derivation          |
| ``aperture}``     |        |                                           |
| ``mirror(n)``     | 5      | §2.8 -- under a declared symmetry          |
| ``tunable(n, d)`` | 8      | §2.9 -- a declared style DOF               |
| ``offset(v,      | 20     | a displacement from the enclosing          |
| toward: t)``      |        | symmetry's axis                            |
| ``along(e)``      | 20     | an endpoint on the                         |
|                   |        | carrier of its own line edge               |
| ``around``        | 22     | where round a RING host a member sits      |
|                   |        | leaves it.  Written by ``meets: around:``, |
|                   |        | never spelled in a ``at:``                 |
+-------------------+--------+-------------------------------------------+
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

__all__ = [
    "COMPASS_WORDS",
    "AroundRing",
    "Crossing",
    "DERIVED_KINDS",
    "LATE_DERIVED_KINDS",
    "LANDED_BATCH",
    "Along",
    "Angle",
    "AttachBand",
    "Camber",
    "Derive",
    "InkInset",
    "InkValue",
    "LandmarkRef",
    "LevelRef",
    "MirrorRef",
    "NearHint",
    "NormColumns",
    "Offset",
    "OnEdge",
    "REFLECTED_HEAD",
    "STEP_OPERATORS",
    "STEP_QUANTUM",
    "ScaledRef",
    "reflect_about",
    "reflected_source",
    "reflected_value",
    "StepOffset",
    "TittleStack",
    "Tunable",
    "TOWARD_FLIP",
    "TOWARD_SIGN",
    "V2_BATCH",
    "V2_KINDS",
]

#: The lattice step of §2.7, **frozen** -- not a parameter.
STEP_QUANTUM = 0.05
#: §2.7's four step operators.
STEP_OPERATORS = ("above", "below", "beside", "inboard")
#: ``near:`` compass vocabulary (§2.4); an ordering hint, never geometry.
COMPASS_WORDS = ("bottom", "bottom-left", "bottom-right", "left", "right",
                 "top", "top-left", "top-right")

#: Migration batch that gives each v2 placement kind its resolver semantics.
V2_BATCH: Mapping[str, int] = {
    "centre": 1, "on": 1, "solve": 1, "level": 1,
    "step": 2, "scaled": 2, "landmark": 2,
    "ink": 3, "ink_inset": 3,
    "derive": 4,
    "mirror": 5,
    "tunable": 8,
    "offset": 20, "along": 20,
    "norm": 21,
    "around": 22,
    "crossing": 23,
}
#: Every placement kind this module adds to v1's three.
V2_KINDS = tuple(sorted(V2_BATCH))
#: The highest migration batch whose **resolver semantics** have landed.
#: Everything above it raises
#: :class:`~phene_type.model.errors.UnimplementedConstruct` naming its batch, so
#: a half-resolved construct can never reach the geometry.  Bumped by the
#: batch that lands, and by nothing else.
LANDED_BATCH = 23
#: The placement kinds whose value is produced by the constraint pass
#: rather than by :func:`~phene_type.model.placement.resolve_placement`.
#:
#: ``along`` is one of them: a carrier solve reads another edge's fixed
#: points, which is stage 4.5's business and not stage 4's, so
#: ``resolve_placement`` must refuse it in place rather than half-answer it.
#:
#: ``crossing`` is derived LATER than all the others -- not by stage 4.5 but
#: after the last construction, because the thing it reads is where two
#: FINISHED centrelines meet and neither exists until stage 5 has run.  It is
#: listed here for the same reason as the rest: so that resolving it in place
#: is refused instead of half-answered.
DERIVED_KINDS = ("along", "around", "crossing", "level", "on", "solve")
#: The derived kinds stage 4.5 does NOT own, because they are answered by a
#: pass that runs LATER than it.
#:
#: Stage 4.5 solves a node against an edge built from its independent anchors,
#: which works because the node is one of that edge's own constraints and the
#: pass knows which to leave out.  A ``crossing`` is a constraint on neither
#: edge it names, so there is nothing to leave out and nothing to solve: the
#: answer is where two FINISHED centrelines meet, and stage 5 has not run.
#: Listing it here is what keeps :func:`phene_type.resolver.derive.derived_dofs`
#: from claiming a DOF it cannot determine and then reporting it as
#: ``solve-without-constraint``.
LATE_DERIVED_KINDS = ("crossing",)


@dataclass(frozen=True)
class NearHint:
    """``near:`` -- a compass word or a coarse pair, for ordering only (§2.4)."""

    compass: str | None = None
    h: float | None = None
    v: float | None = None
    #: A hint component is a value like any other, so each
    #: may be a ledger reference; this is the row it was joined from.
    h_origin: object | None = None       # Origin | None
    v_origin: object | None = None       # Origin | None

    def __str__(self) -> str:
        if self.compass is not None:
            return self.compass
        return "{h: %s, v: %s}" % (self.h, self.v)


@dataclass(frozen=True)
class OnEdge:
    """``on(<edge> [, near: ...])`` -- the derivation value (§2.4)."""

    edge: str
    near: NearHint | None = None
    #: True when written as ``at: on(e, ...)``, i.e. both axes derived.
    both_axes: bool = False


@dataclass(frozen=True)
class Crossing:
    """``crossing(<edge>, <edge>)`` -- where two members cross each other.

    The node is placed at the intersection of the two edges' CONSTRUCTED
    centrelines, which is the one derivation neither edge can be asked to
    supply: a crossing is not on either member's own list of places to go
    through, and the moment it is, the member bends to reach it.

    So the construct's defining rule is a NEGATIVE one, checked statically:
    the node may not be an end or a through-node of either edge it names.
    That is what keeps the constraint graph acyclic -- both edges are built
    knowing nothing of the node, and the node is read off them afterwards --
    and it is what lets a letter that crosses itself declare the counter the
    crossing closes without the crossing deforming the stroke that makes it.
    """

    #: the two edges, in the order written; the answer does not depend on it.
    first: str
    second: str


@dataclass(frozen=True)
class AroundRing:
    """Where round a ring host a member's end sits.

    ``host``  the ring edge.
    ``angle`` the declared quantity, as the parsed ``dof(<feature>)``: degrees
              counter-clockwise from ``host``'s own RIGHT EXTREME, measured in
              ``host``'s **normalised frame** -- the box the ring is
              constructed in, mapped to the unit square.

    The normalised frame is what makes the number one number.  The
    description frame is anisotropic and the description-to-font-unit map is
    affine per axis, so normalised box coordinates are invariant under exactly
    that class of map: the declared angle is the same number in the
    description frame and in font units, on a 1000-upm face and on a 2048-upm
    one.  A raw ``atan2`` would make it a function of the genome's ink width.

    **The corpus does not spell this.**  ``meets: {at:, host:, around:}``
    spells it, and the loader writes it onto the node's ``at_h``/``at_v`` --
    the same shape the band form has, where the statement is on the member and
    the node it places carries the placement.  That is why there is no parse
    branch for ``around(...)`` in :func:`~phene_type.model.placement.parse_placement`.
    """

    host: str
    angle: object = None                # PlacementValue (kind "tunable")


@dataclass(frozen=True)
class ScaledRef:
    """``{ref: descender, times: 0.25}`` -- one named scaling, no nesting (§2.6)."""

    ref: str
    times: float
    #: Set when ``times:`` was written as a ledger
    #: reference rather than a number.
    times_origin: object | None = None   # Origin | None
    #: §7.2/§7.3: set when ``times:`` was written as a declared DOF.  The
    #: multiplier then carries its neutral here and the genome's delta folds
    #: in at resolve, exactly as it does for every other tunable.
    times_tunable: object | None = None  # Tunable | None


@dataclass(frozen=True)
class StepOffset:
    """One 0.05 step off a named reference (§2.7).

    ``operator`` is one of :data:`STEP_OPERATORS`.  ``above``/``below``/
    ``beside`` carry a ``reference`` placement; ``beside`` also carries
    ``away``, the edge whose axis the step points away from.  ``inboard``
    carries a frame ``limit`` instead (``left`` or ``right``).

    ``partway`` is not a lattice step: it stands a share of the clear width
    between the edge named by ``away`` and the waypoint named by ``target``
    -- from that edge's flank facing the waypoint to the waypoint's own near
    flank -- and its ``reference`` is the share, a declared freedom.  It shares this payload
    because, like the steps, it reads a reference against a fixed origin.
    """

    operator: str
    reference: object | None = None     # PlacementValue, kept loose to avoid a cycle
    away: str | None = None
    limit: str | None = None
    target: str | None = None


@dataclass(frozen=True)
class MirrorRef:
    """``mirror(<node|id>)`` -- the image under a declared symmetry (§2.8)."""

    target: str


@dataclass(frozen=True)
class Tunable:
    """``tunable(<name>, <default>)`` -- a declared style DOF (§2.9).

    ``evidence`` is the §2.9 gate's tag when written inside the call; the
    loader also accepts the sibling ``evidence:`` key and copies it here, so
    the validator has one place to look.
    """

    name: str
    default: float
    evidence: tuple[object, ...] = ()   # tuple[Evidence, ...]
    #: The ledger row the neutral was joined from, when the
    #: declaration was written value-free.  ``None`` for the two-argument
    #: migration-window form.
    origin: object | None = None        # Origin | None
    #: **`Tunable.reflected`** -- the axis centres this COORDINATE has
    #: been reflected about, in the order the reflections were applied.
    #: Empty for every authored placement: the field is written only by a
    #: generator, by ``schema.expand`` on the two
    #: paths that produce an image of a declaration (``symmetry:``'s
    #: ``_Reflection`` and ``construction:``'s ``_Transform``), and the corpus
    #: surface has no spelling for it.
    #:
    #: The gap it closes is the one ``quoteright.yaml``'s header filed: a
    #: genome-settable coordinate had NO IMAGE under a reflection, because the
    #: generator would have to write ``2c - (neutral + delta)`` and it does not
    #: have the genome's delta at load.  It does not have to: the same freedom,
    #: the same dial and the same neutral ride into the image, and the ONE
    #: reflection is deferred to resolve, where the delta exists.  That is
    #: ``Camber.reflected``'s precedent exactly -- a sense recorded at load and
    #: applied where the number is known -- and ``AttachBand.complement``'s.
    #:
    #: A tuple and not a bool because reflections compose, and because the two
    #: paths do not share a centre: a ``construction:`` reflects about the
    #: frame's own 0.5 (``about: extent`` is that reflection plus a rigid
    #: translation at resolve, ``resolve._turn_about_extent``), while a
    #: ``symmetry:`` reflects about its own declared structural centre.
    #: :func:`reflect_about` keeps the tuple canonical: a second reflection
    #: about the SAME centre is the identity and cancels, so ``mirror(mirror(x))``
    #: is ``x`` and not a two-step fold that happens to agree.
    reflected: tuple[float, ...] = ()

    @property
    def is_reflected(self) -> bool:
        """Whether this coordinate is read as the mirror image of its dial."""
        return bool(self.reflected)


#: The spelling a reflected settable coordinate carries in ``source``, so that
#: every diagnostic, every prose renderer and every dump reads the image as what
#: it is.  It is a DERIVED spelling: ``parse_placement`` has no such head and a
#: corpus that writes one is refused as an unknown construct, exactly as
#: ``ledger()`` is refused at the corpus surface.
REFLECTED_HEAD = "reflected"


def reflect_about(centres: tuple[float, ...], centre: float
                  ) -> tuple[float, ...]:
    """Compose one more reflection about *centre* onto *centres*.

    A reflection is an involution, so reflecting twice about the same centre is
    the identity and the pair cancels.  Two reflections about DIFFERENT centres
    compose to a translation, which the fold in :func:`reflected_value`
    computes exactly; there is nothing to simplify and nothing to refuse.
    """
    if centres and abs(centres[-1] - centre) < 1e-12:
        return centres[:-1]
    return centres + (float(centre),)


def reflected_value(value: float, centres: tuple[float, ...]) -> float:
    """``2c - v``, once per recorded centre, in the order they were applied.

    **This is the one place the arithmetic lives.**  Both generators record a
    centre and neither computes anything; the resolver folds here, after the
    genome's delta has been added, which is the whole of the reflection.
    """
    for centre in centres:
        value = 2.0 * centre - value
    return value


def reflected_source(source: str, centre: float) -> str:
    """The image's own ``source`` text -- and its exact inverse when it cancels."""
    prefix = f"{REFLECTED_HEAD}("
    marker = ", about: "
    if source.startswith(prefix) and marker in source and source.endswith(")"):
        body = source[len(prefix):-1]
        head, _, tail = body.rpartition(marker)
        try:
            same = bool(head) and abs(float(tail) - centre) < 1e-12
        except ValueError:
            same = False
        if same:
            return head                          # the involution, unwritten
    return f"{prefix}{source}{marker}{centre:g})"


@dataclass(frozen=True)
class Offset:
    """``offset(<value>, toward: <token>)`` -- a displacement from the axis.

    A quantity that sits *on* the axis a
    symmetry reflects has no expressible image while it is written as a
    coordinate: the generator would have to compute ``2c - (neutral + delta)``
    and it does not have the genome's delta at load.  Declared as a
    **displacement** instead, the image is the same declaration with the side
    token flipped -- a NAME map, exactly like ``on()``'s and ``level()``'s --
    so the declaration transform stays free of arithmetic and the DOF stays
    one DOF with two images.

    ``inner`` is a scalar *reference* (a ``tunable``, ``seed``, ``observed`` or
    ``control``), never a bare number and never a ``$role.param``: a
    genome-settable role parameter inside a reflected value would smuggle
    style into a structural centre.  ``toward`` is one of the four
    frame tokens read as a **direction** (``centre`` is refused: a direction of
    zero is not a direction).

    ``anchor`` is **not an argument**.  It is the centre of the enclosing
    ``symmetry:`` block on this axis, bound at load by
    :func:`~phene_type.schema.expand._expand_symmetry`, which is what keeps
    ``offset()`` from being a general signed-addition primitive: there is
    exactly one anchor in scope and the description cannot choose it.

    The resolved value is ``anchor + sign(toward) * inner`` -- one addition and
    one sign, both internal to the construct, the same shape as ``attach:``'s
    ``1 - band`` and ``beside()``'s ``centre +/- step``.
    """

    inner: object                        # PlacementValue
    toward: str                          # "left" | "right" | "bottom" | "top"
    anchor: float | None = None          # bound at load from the symmetry


#: The sign ``toward:`` puts on the displacement, per axis.  ``right`` and
#: ``top`` are the positive directions of the description frame; ``left`` and
#: ``bottom`` the negative ones.  The axis discipline is the frame tokens' own
#: (``left``/``right`` are h, ``bottom``/``top`` are v), so there is no new axis
#: logic here to get wrong.
TOWARD_SIGN: Mapping[str, float] = {
    "left": -1.0, "right": +1.0, "bottom": -1.0, "top": +1.0,
}
#: The image of a ``toward:`` token under a reflection of its own axis.
TOWARD_FLIP: Mapping[str, str] = {
    "left": "right", "right": "left", "bottom": "top", "top": "bottom",
}


@dataclass(frozen=True)
class Along:
    """``along(<edge>)`` -- an endpoint on the CARRIER of its own line edge.

    ``on(e)`` is refused from an endpoint of
    ``e`` by the unconditional ``on-self-edge`` gate, and rightly: stage 4.5's
    graph has one vertex per edge *geometry* and ``n -> geometry(e) -> n`` is a
    cycle.  But the line through ``e``'s *other* fixed points does not depend
    on ``n`` at all.  ``along(e)`` names that line -- the edge's **carrier** --
    and the constraint pass gives it its own graph vertex, ``carrier(e)``,
    which depends on ``e``'s fixed points *other than the solving node*.
    ``n -> carrier(e) -> {...}`` is acyclic, and the existing cycle detector
    keeps working unchanged on the graph it is given.

    Reading: *this node lies on the line its own edge already is, continued.*
    """

    edge: str


@dataclass(frozen=True)
class LevelRef:
    """``level(<node>)`` -- the v of a named node, v-axis only (§2.10)."""

    node: str


@dataclass(frozen=True)
class InkValue:
    """``ink(<number|ref>)`` -- the value is an ink extreme, not a centerline (§3.4)."""

    inner: object                        # PlacementValue


@dataclass(frozen=True)
class InkInset:
    """``ink_inset(<limit>, $classtables.<table>)`` -- the spur-reach mechanism (§3.6).

    *The stroke's ink edge sits in from the named frame limit by the
    referenced class value.*  The constructor owns the half-weight, so the
    centreline lands at ``1 - reach - w/2`` -- and it is the ink-domain
    formulation that makes the numbers meet: v1's centreline 0.85 plus a half
    stem is an ink edge at 0.94, i.e. an inset of 0.06, against the measured
    grotesque 0.055.  The settling record's naive centreline reading, 0.15,
    sat 0.067 outside tolerance: a domain lesson, not a disagreement.

    The reach comes through one of two doors (DESCRIPTION-SPEC §2).  A
    **class table**, not a ``$role.param``, for a BANDED quantity
    (``a_stem_inset_over_ink_width``, mean 0.083, r = 0.997 against the spur
    probe): §6.4's table is the only door BANDED values come through.  Or a
    **freedom** (``dof(<feature>)``) bound to a FREE row, whose value the
    genome carries as it does any freedom's: ``reach`` is then that freedom's
    placement and ``table`` is empty.
    """

    limit: str                       # "left" | "right"
    table: str                       # a classtables entry name, or ""
    reach: object = None             # the dof()'s PlacementValue, or None


@dataclass(frozen=True)
class NormColumns:
    """``observed(<key>)`` of a ``norm`` ledger row -- the class columns (§1.4).

    A ``norm`` row is the one ledger kind that is GENOME-INDEXED: its value is
    a column per style class, so the parse-time join has
    no number to inline, because ``load_corpus`` has no genome.  What it
    inlines instead is this: the row's key and its
    columns, carried to the resolver, which reads the genome's own ``class:``
    exactly where ``registry.class_value(...)`` reads it for a class table
    (§6.4).  A genome whose class has no column is an error naming both, never
    a silent fall back to a grand mean: V2 §6.3's error-not-silence.

    ``dial`` names the feature whose genome ``tunables:`` delta is added to
    the genome's own column, and is set only where the binding carries
    ``correction: genome`` (a class-indexed row a genome may hold off its
    class's column, as a subclass reading does).  ``None`` is a column read
    straight, with no genome dial.
    """

    key: str
    columns: Mapping[str, float]
    dial: str | None = None


@dataclass(frozen=True)
class Derive:
    """``at: {derive: aperture}`` -- the mouth terminal solves from openness (§3.3)."""

    what: str = "aperture"


@dataclass(frozen=True)
class TittleStack:
    """A dot height generated by ``stack:`` -- never authored (§6.4).

    ``over + gap`` places the dot's foot and ``over + gap + size`` its top.  The
    addition is internal to the construct, exactly as ``attach:``'s ``1 - band``
    is: the corpus states three facts by name and no arithmetic at all.
    """

    over: str                      # the metric the clear space is measured from
    gap: "PlacementValue"
    size: "PlacementValue | None" = None


@dataclass(frozen=True)
class AttachBand:
    """A band edge generated by ``attach:`` -- never authored (§4.4).

    §4.4 places the generated branch nodes at ``v: 1 - band`` and ``v: band``
    and says the arithmetic is *internal to the construct*: the language
    exposes none.  This is that internal value -- ``band``, optionally
    complemented -- so the generated placement stays a first-class
    ``PlacementValue`` the ordinary machinery resolves, without a subtraction
    ever becoming sayable.
    """

    band: object                     # PlacementValue
    complement: bool = False


@dataclass(frozen=True)
class LandmarkRef:
    """A reference to a alternate-level ``landmarks:`` entry (§4.5)."""

    name: str


@dataclass(frozen=True)
class Camber:
    """``camber:`` on a ``form: line`` edge -- curvature as style.

    **The quantity.** The signed maximum perpendicular deviation of the
    stroke's centreline from its own end-to-end chord, over the chord length.
    A ruler-straight limb is 0.0.  This is, deliberately, the quantity
    ``seven_bow_over_chord`` measures over the wide corpus, in that probe's own
    units, so the declared number and the observed envelope are the same kind
    of thing and F5 can check one against the other without a conversion.

    **The sign.** Positive = deviation to the LEFT of the chord *directed from
    its lower endpoint to its upper endpoint* (ties broken left-to-right).
    The rule is canonical rather than authoring-order-dependent -- reversing
    ``from:``/``to:`` must not flip a drawing -- and it is the probe's own
    convention, so a corpus value and a measured value carry the same sign.
    (A counter-relative sign was considered and rejected: seven declares no
    counters at all, so "toward the counter" is undefined exactly where the
    only measured bow lives.)

    **The scope.** One edge, declared on that edge.  Camber is emphatically NOT a
    role parameter: v w x y z k A V W X Y Z N draw straight arms and legs in
    every reference, so a ``$limb.bow`` at role grain would bow fourteen
    limbs to fix one.  The references bow SOME limbs, not others, and a
    per-declaration DOF is the only style parameter that says so.

    **The sense under a construction.**  ``reflected`` is the set of frame
    axes a ``construction:`` reflected this declaration
    about -- ``()`` for every authored bow, and the corpus cannot spell it.
    It is the internal half of the construct, exactly as
    :class:`AttachBand`'s ``complement`` is: the transform flips *which side
    of its own chord* the stroke leaves, and the flip is a name-free fact the
    language has no word for.

    The sign cannot be resolved where the axes are recorded, because the
    canonical direction **The sign** states is chosen by the chord's own
    orientation: a positive bow always deviates toward **-x** on a chord that
    is not horizontal (the canonical direction runs upward, so its left-hand
    normal has a negative x component whatever the slope) and toward **+y** on
    one that is (the tie-break runs left-to-right, so the normal points up).
    So the image's sign flips exactly when the transform reflects the axis the
    deviation lies along -- ``h`` for a bowed chord that is not horizontal,
    ``v`` for one that is -- which is a fact about resolved endpoints and is
    read where they exist (``resolve._effective_camber``).  ``ratio`` therefore
    stays the AUTHORED magnitude, which is what the census, the envelope gate
    and F5 read: a turned bow is one fact drawn the other way round, not a
    second number.
    """

    ratio: float
    tunable: object | None = None        # Tunable | None
    evidence: tuple[object, ...] = ()
    source: str = ""
    #: The ledger row this amount was joined from, when the bow was
    #: written as ``observed(...)`` / ``control(...)`` / ``seed(...)`` rather
    #: than as a tunable -- exactly :class:`~phene_type.model.constructs.Taper`'s
    #: own ``origin``, and read by the F10 census for the same reason: a
    #: relocated magnitude is not an authored one.
    origin: object | None = None         # Origin | None
    #: Frame axes a ``construction:`` reflected this declaration about.
    reflected: tuple[str, ...] = ()

    def __str__(self) -> str:
        return self.source


@dataclass(frozen=True)
class Angle:
    """``angle:`` on a ``form: line`` edge (§3.2).

    Normative domain: the **centreline** direction in physical
    font-unit space, degrees counter-clockwise from the positive x-axis --
    the convention of every ``*_angle_deg`` probe in ``analysis.md``, never
    an ink-edge fit.  ``kind`` is ``horizontal``, ``vertical``, ``degrees``
    or ``tunable``.
    """

    kind: str
    degrees: float | None = None
    tunable: Tunable | None = None
    evidence: tuple[object, ...] = ()
    source: str = ""

    def __str__(self) -> str:
        return self.source
