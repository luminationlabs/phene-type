"""Typed in-memory form of description layers 1-4, plus the genome (layer 5).

These are the loader's output and the validator's and resolver's input.  They
are a faithful, *unresolved* image of the YAML: placement values are parsed
(:mod:`phene_type.model.placement`) but not evaluated, defaults that depend on
the genome are not filled in, and nothing has been converted to font units.
Everything is frozen; mappings are plain dicts that callers must iterate in
sorted-key order (ARCHITECTURE §6, determinism).
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from typing import Mapping

from phene_type.model.constructs import (
    Assert,
    Construction,
    Device,
    DeviceUse,
    Finish,
    Landmark,
    Meets,
    Mirrored,
    Relation,
    Same,
    Stack,
    Symmetry,
    Taper,
    TerminalSpec,
    WIDTH_KINDS,
    Width,
)
from phene_type.model.errors import ResolveError
from phene_type.model.evidence import Evidence
from phene_type.model.placement import PlacementValue
from phene_type.model.placement_constructs import Angle

__all__ = [
    "AxisSetting",
    "Box",
    "ClassTable",
    "Constraint",
    "Corpus",
    "CounterSpec",
    "DEFAULT_FORM_BY_ROLE",
    "Edge",
    "DIAL_BLOCKS",
    "Genome",
    "IdentityRow",
    "Character",
    "Node",
    "NodeRef",
    "SANS_STYLES",
    "SERIF_AXIS",
    "SERIF_STYLES",
    "STYLES",
    "STYLE_CLASSES",
    "class_of",
    "ParamSpec",
    "ParamRegistry",
    "Through",
    "TunableSetting",
    "Alternate",
    "Finish",
    "TerminalSpec",
    "WIDTH_KINDS",
    "Waypoint",
    "Width",
]

#: The two axes, the style vocabularies and the four bound CLASSES.  Defined
#: once, in :mod:`phene_type.model.evidence` (the leaf of the three modules),
#: and re-exported here because a genome declares the axes and an evidence tag
#: names the class they derive: one vocabulary, not two.
from phene_type.model.evidence import (                  # noqa: E402
    SANS_STYLES, SERIF_AXIS, SERIF_STYLES, STYLES, STYLE_CLASSES, class_of,
)

#: Default ``form`` per role (DESCRIPTION-SPEC §3.2 table).
DEFAULT_FORM_BY_ROLE: Mapping[str, str] = {
    "stem": "line", "crossbar": "line", "arm": "line", "leg": "line",
    "ear": "line", "spur": "line",
    "bowl": "arc", "tail": "arc", "link": "arc",
    "shoulder": "arch",
    "spine": "s_curve",
    "loop": "ring", "tittle": "ring",
}


@dataclass(frozen=True)
class Node:
    """A graph node: a junction *xor* a terminal, plus a location (§3.1).

    ``tangent`` is the terminal tangent: the direction a
    **curved** edge leaves (or arrives at) its own end, stated where the
    language otherwise derives it from the neighbouring chord.  It is legal on
    a degree-1 terminal alone, which is the one place a direction carries no
    ambiguity about *which* member is meant; every other case is a static
    refusal in :mod:`phene_type.schema.validate_constructs`.
    """

    id: str
    at_h: PlacementValue
    at_v: PlacementValue
    junction: str | None = None
    terminal: str | None = None
    tangent: PlacementValue | None = None


@dataclass(frozen=True)
class Waypoint:
    """A literal ``through`` waypoint with an optional authored tangent.

    ``id`` names the waypoint so a symmetry can generate its image
    (``mirror(<id>)``) and an override can re-place it; ``unpaired`` marks the
    waypoint a symmetric path crosses once, near the centre, which the
    ``mirrored`` terminator does not reflect.
    """

    h: PlacementValue
    v: PlacementValue
    tangent: PlacementValue | None = None
    id: str | None = None
    unpaired: bool = False


@dataclass(frozen=True)
class NodeRef:
    """A ``through`` entry naming a junction that lies on the edge.

    ``tangent`` is set only by a ``use:``'s ``crossings:``: the waypoint the
    consumer's node replaced carried it, and it is a fact about the path at
    that point -- the s's inflection slope -- which the node does not own.
    """

    node: str
    tangent: PlacementValue | None = None


Through = Waypoint | NodeRef | Mirrored


@dataclass(frozen=True)
class Box:
    """A ``loop`` edge's four placement handles (§3.2).

    ``left``/``right`` are ``None`` on an edge carrying ``same:`` (§4.3): the
    host "may author only its frame span", and the ratio generates the other
    axis inside stage 5's ink fixed point.
    """

    left: PlacementValue | None
    right: PlacementValue | None
    top: PlacementValue
    bottom: PlacementValue


@dataclass(frozen=True)
class Edge:
    """One structural edge: anatomy role + geometric form + graph endpoints.

    The v2 fields are all optional and all additive: ``angle`` (§3.2, a
    centreline direction), ``meets`` (§2.2, this member's end at a meeting --
    and, in its band form, the generator that supplies ``from``/``to``),
    ``same`` (§4.3, this edge is that edge transformed),
    ``symmetry`` (§4.2, edge-level generation) and ``evidence`` (a tag on the
    edge's own claim).
    """

    id: str
    role: str
    form: str
    from_node: str | None = None
    to_node: str | None = None
    through: tuple[Through, ...] = ()
    via: str | None = None
    box: Box | None = None
    angle: Angle | None = None
    #: ``camber:``, a signed chord-deviation ratio on a line edge
    #: (curvature as style, the way ``$spine.tension`` is fullness as style).
    camber: object | None = None         # Camber | None
    #: ``meets:``, one block per END of this member.  A block carries the
    #: band, the tangent, the rail, the offset confluence (``seat: along``)
    #: and ``around:``, so a meeting is a corpus statement rather than
    #: a genome enum plus a junction kind.
    #:
    #: **A SEQUENCE**, keyed by ``at:``: an edge may meet a host at BOTH ends,
    #: and g's ``link`` does — its top on the eye and its foot on the loop.
    #: One block could not say so, and a second edge-level key would have
    #: duplicated this one.  A corpus that writes a single mapping still means
    #: a one-element sequence.  ``()`` is "this
    #: member states no meeting", which is every edge but eight.
    meets: tuple[Meets, ...] = ()
    same: Same | None = None
    symmetry: Symmetry | None = None
    #: v2 §6.4 -- the tittle stack, the device's own generator.
    stack: Stack | None = None
    #: ``taper:``, the one WIDTH fact a description
    #: may state: a node id (the narrow end, structure) and a ratio (the
    #: magnitude, a declared DOF).  It lives here, beside ``angle:`` and
    #: ``camber:``, because those are the other two per-edge geometric statements
    #: -- where the centreline points, how far it leaves its own chord, and
    #: now how the stroke's width runs along it.  The three are orthogonal by
    #: construction and ``taper:`` is emphatically NOT a signed extension of
    #: ``camber:``: the measurement that tells a path bow from a taper takes
    #: three readings per limb (centreline, outer edge, inner edge), and
    #: merging them in the language would throw away that distinction.
    taper: Taper | None = None
    #: ``ends: circular``, an ``s_curve``'s one statement about how its
    #: free ends are drawn: each span that runs to a free end is a circular
    #: arc for the turn it makes, its legs never fuller than the role's
    #: tension.  ``None`` -- every edge but the tilde's spine -- draws every
    #: span at the role's tension, as before (DESCRIPTION-SPEC §3.2).
    ends: str | None = None
    evidence: tuple[Evidence, ...] = ()
    #: This edge's position in the ``edges:`` mapping **as authored**,
    #: 0-based.  It is the only channel by which declaration order reaches the
    #: resolved model, and through it the renderers.  Emitting segments in
    #: segment-**id** order instead would make contour order and contour start
    #: points a function of how an edge was spelled, and every rename an F7
    #: event.
    #:
    #: A derived alternate's image edge keeps its SOURCE edge's index -- a
    #: ``construction:`` transform renames and may reverse an edge, never adds
    #: or removes one -- and a ``use:``-welded device edge is renumbered after
    #: the host's own edges (``_expand_uses``).  ``0`` is the default only for
    #: a graph built in a test by hand; the resolver's sort key carries the
    #: edge id as a tie-break so such a graph still resolves deterministically.
    order: int = 0

    def meets_at(self, node_id: str) -> "Meets | None":
        """This member's ``meets:`` block for the end standing at ``node_id``.

        ``None`` where the member states no meeting there.  Blocks are keyed
        by ``at:`` and the loader refuses two naming one node, so at most one
        can match.
        """
        for block in self.meets:
            if block.at == node_id:
                return block
        return None

    @property
    def sole_meets(self) -> "Meets | None":
        """The one block, where this member states at most one meeting.

        For the reader that genuinely means *this edge's meeting*: the band
        form, which places an edge with no
        ``from``/``to`` at all, and the tangent/rail/along seats, none of
        which any corpus edge states twice.  Raises where there are two,
        rather than silently answering about the first.
        """
        if not self.meets:
            return None
        if len(self.meets) > 1:
            raise ValueError(
                f"edge {self.id!r} states {len(self.meets)} meets: blocks; the "
                f"caller wants one and must say which end (meets_at)")
        return self.meets[0]


@dataclass(frozen=True)
class CounterSpec:
    """A declared counter region (§3.3), before the resolver walks its boundary."""

    id: str
    type: str
    bounds: tuple[str, ...]
    opening: tuple[str, ...] = ()
    faces: str | None = None
    #: §14.5 item 5 -- the FEATURE this aperture's throat is, declared by the
    #: description and named generically (e: ``under-eye``; a bowl-and-hook
    #: aperture: ``bowl-hook``).  ``classtables.aperture_neutral`` is keyed by
    #: it, so any future glyph declaring ``throat: under-eye`` participates in
    #: e's row -- which is what makes the table feature-keyed rather than
    #: "per host", i.e. per hosting GLYPH (§13.0.2).
    throat: str | None = None
    #: The aperture's NEUTRAL throat, as a ``tunable(<feature>, <neutral>)``
    #: declared style DOF (§2.9).  Its population row is FREE, which is what
    #: makes the quantity a degree of freedom the genome owns rather than a
    #: class-indexed table cell, with the row's own population range as its
    #: §13.1 envelope.  ``None`` on every counter that does not derive its
    #: opening.
    neutral: object | None = None      # Tunable | None


@dataclass(frozen=True)
class Alternate:
    """One complete alternative structure for a letter (no diffs; decision 4).

    ``width`` overrides the letter's own ``width:`` for this alternate only
    (DESCRIPTION-SPEC decision 22).  A alternate is a different *form*,
    and width is a property of the form: the tailed l needs the room its tail
    occupies, which the one-stem plain l does not -- and it says so as a
    relation, ``width: like(j)``, because j's body IS the measured width of
    exactly that device.  ``None`` means "the letter's own width".
    """

    name: str
    nodes: Mapping[str, Node]
    edges: Mapping[str, Edge]
    counters: Mapping[str, CounterSpec]
    tags: tuple[str, ...] = ()
    width: Width | None = None
    #: The `{cluster:}` or `dof()` this alternate's own `like()` chain
    #: reaches, filled in by the loader once the whole corpus is in hand.
    #: ``None`` when ``width`` is ``None`` or already a root.
    width_root: Width | None = None
    #: v2 §4.5 -- glyph-local named coordinates, resolved before stage 4.5.
    landmarks: Mapping[str, Landmark] = field(default_factory=dict)
    #: v2 §4.2 -- the alternate-level generator.
    symmetry: Symmetry | None = None
    #: v2 §5.1/§8.4 -- alternate-scope derivation (a/single derives from b).
    construction: "Construction | None" = None
    #: v2 §4.1 -- closed-form relations over named elements.
    relations: tuple[Relation, ...] = ()
    #: v2 §5.2 -- devices instantiated into this alternate's graph.
    uses: tuple[DeviceUse, ...] = ()
    #: ``terminals:``, keyed by node: one stroke END's ``finish:`` plane and
    #: its ``stop:``.  Absent means ``auto`` everywhere and no stop.
    terminals: Mapping[str, TerminalSpec] = field(default_factory=dict)
    #: Generators already expanded into this graph (e.g. ``"meets"``).
    #: The static rules that police the *authored* form read it, so an
    #: expanded generator is not re-reported as an authoring mistake.
    expanded: tuple[str, ...] = ()
    #: ``where``-style paths of the elements a generator WROTE (§8.0's counting
    #: rule: the budget and the census read the authored body).  A generated
    #: waypoint carries its source's evidence and its source's number; counting
    #: it would charge the file twice for one fact.
    generated: tuple[str, ...] = ()
    #: ``disabled: true`` -- the form is described and well-formed, and **no
    #: genome may select it**.  It is a statement about AVAILABILITY, not about
    #: the description: the reference population contains no face that draws
    #: this form, so nothing can be measured about it and nothing should be
    #: shipped on a guess.  A disabled alternate's seed rows stay in the
    #: ledger with their provenance -- they are PARKED, not closed -- and
    #: `lint` reports them in their own column instead of counting them as
    #: the corpus's unmeasured debt.
    disabled: bool = False
    #: The prose that must accompany ``disabled: true``: why this tree draws
    #: nobody's version of the form.  ``None`` when the alternate is live.
    disabled_reason: str | None = None

    def degree(self, node_id: str) -> int:
        """Graph degree: edge endpoints plus 2 per ``through`` reference (§3.1).

        **An ``along`` seat does not count.**  ``meets: {seat: along}``
        says this member's end roots on ANOTHER member's centreline, away from
        the node -- the resolver rewrites the endpoint to a synthetic junction
        there, so the member is not at this meeting at all and the node's
        degree is what is left.  That is what lets K's ``joint`` declare
        ``branch`` (stem through, plus the arm) against an exact degree: the
        fourth member is the leg, and the leg is not there.

        A ``rail`` seat DOES count: it moves one endpoint's position onto the
        host's flank and keeps the node, its kind and both endpoints, exactly
        as ARCHITECTURE §5.1's dated amendment says.
        """
        total = 0
        for edge in self.edges.values():
            block = edge.meets_at(node_id)
            seated_away = block is not None and block.seat == "along"
            if edge.from_node == node_id and not seated_away:
                total += 1
            if edge.to_node == node_id and not seated_away:
                total += 1
            for item in edge.through:
                if isinstance(item, NodeRef) and item.node == node_id:
                    total += 2
        return total


@dataclass(frozen=True)
class Character:
    """One character file: layers 1-4 for every alternate.

    A character, not a letter: twenty-four of the seventy-nine the shipped
    corpus describes are digits and punctuation.  "Glyph" is reserved for the
    shape a renderer draws from one of these.
    """

    letter: str
    codepoint: int
    vertical: str
    width: Width
    default: str
    alternates: Mapping[str, Alternate]
    advance_only: bool = False
    source_path: str = ""
    source_text: str = ""
    #: v2 §5.1 -- this letter is another letter, transformed.
    construction: Construction | None = None
    #: v2 §5.2 -- sub-assemblies this letter exports by name.
    devices: Mapping[str, Device] = field(default_factory=dict)
    #: v2 §6.2 -- evidence-only assertions, checked by F5, steering no geometry.
    asserts: tuple[Assert, ...] = ()

    #: The `{cluster:}` or `dof()` this letter's `like()` chain reaches.
    #: ``None`` until :func:`schema.loader._resolve_width_roots` fills it, and
    #: equal to ``width`` wherever ``width`` is already a root.
    width_root: Width | None = None

    def width_key_of(self, alternate_name: str) -> str:
        """The GENOME WIDTH KEY in force for one alternate.

        The name a `{cluster:}` or a `dof()` states, or the one the
        alternate's/letter's `like()` chain reaches.  The chain is walked once
        at load; this is the read.
        """
        alternate = self.alternates.get(alternate_name)
        if alternate is not None and alternate.width is not None:
            root = alternate.width_root or alternate.width
        else:
            root = self.width_root or self.width
        if root.kind == "like":
            raise ResolveError(
                f"{self.letter}: width {root.source} was never resolved to a "
                f"cluster or a dof -- the corpus did not load through "
                f"schema.loader.load_corpus")
        return root.name

    def width_of(self, alternate_name: str) -> Width:
        """The ``width:`` statement in force for one alternate.

        The statement, not the number: a ``like()`` is resolved to the genome
        key it reaches by :meth:`Corpus.width_key`.
        """
        alternate = self.alternates.get(alternate_name)
        if alternate is not None and alternate.width is not None:
            return alternate.width
        return self.width


@dataclass(frozen=True)
class Envelope:
    """The observed envelope on a style parameter.

    *Identity is what must hold; the envelope is where material reality has
    been observed; style is a position within it.*  The envelope is that
    missing middle term, and it makes a fourth kind of statement checkable:
    **no observed face does this**.

    ``measure`` names a row of the bound verdicts artifact, and the envelope's
    range **is** that row's population ``[min, max]`` with its per-class bands
    -- read from the artifact by
    :func:`phene_type.schema.envelopes.carrier_ranges`, never written down.

    There is no written-out cache of those numbers: a range computed from
    the row cannot drift from it, so the property is true by construction
    rather than by a check.  What ``observations/envelopes.yaml`` holds is
    the BINDING -- which row, proxy
    or not, and the note.

    ``measure is None`` is ``envelope: unobserved`` -- legal, honest, and
    COUNTED (F6's ``unobserved-envelope`` column, which must not grow).  It
    exposes which style knobs are observation-grounded and which are
    constructor-fitted, and ``wants`` carries the one measurement that would
    close it (the per-parameter probe wishlist), so the column is a work list
    rather than a shrug.

    ``proxy`` flags that the row is the closest published
    correlate rather than the quantity itself -- a cross-glyph probe, a
    different quantity, or an observable correlate of a constructor exponent.
    A proxy binding **may never be cited as evidence anywhere**, because you
    cannot hard-gate a claim on a quantity the probe does not actually measure;
    it is indicative, and the prose says so.

    ``as_`` is the CONVERSION from the row's numbers to the dial's, where
    the two are the same quantity in different terms: arithmetic over exactly
    one ``row(<measure>)``, the surface a control's ``derive:`` already takes,
    naming the row this envelope binds.  ``junction.taper`` is one case -- the
    dial is the RELIEF and the row measures what survives, so the dial
    is ``1 - row`` -- and ``spine.slope`` the other, where the row reads a
    back-leaning spine as 140-160 degrees and the dial states the same line as
    a tangent signed CCW from the horizontal.  It is an expression and not a
    note because a note leaves the band in the row's units, and a band in the
    wrong units is a number no dial ever takes.
    """

    measure: str | None = None
    proxy: bool = False
    wants: str = ""
    as_: str = ""
    source: str = ""

    @property
    def unobserved(self) -> bool:
        return self.measure is None


@dataclass(frozen=True)
class ParamSpec:
    """One entry of the role-parameter registry (``corpus/params.yaml``)."""

    role: str
    name: str
    type: str
    #: A registry entry states NO value.  The floor every house inherits is
    #: ``genomes/base.yaml``, because a
    #: number about how a letter sits inside a freedom is style, and
    #: BOUNDARIES §1 calls this layer number-free.  What is left is the
    #: DECLARATION: the name, the type, the stage, the bridge and, for an
    #: enum, the closed set of words the freedom may take.
    values: tuple[str, ...] = ()
    doc: str = ""
    #: The stage whose output expresses this parameter's
    #: intent -- ``shape`` (resolver/skeleton), ``presentation``
    #: (renderer/ink) or ``validation`` (config, outside F12's scope).  It is
    #: a CLASSIFICATION, not an isolation guarantee: the guarantees are
    #: carried by ``bridge``.
    stage: str = ""
    #: The declared crossing this parameter takes when the resolver reads it:
    #: ``nominal-ink``, ``terminal-shear``, or ``None`` for a bridge-free
    #: parameter, which is the set F12's behavioural half tests.
    bridge: str | None = None

    #: v2 §6.1: a registry entry states the evidence for its own value once,
    #: and F5 re-checks it like any other citation.  Its consumers carry their
    #: own scope note where the entry's subject measures do not cover them.
    evidence: tuple[Evidence, ...] = ()


@dataclass(frozen=True)
class ClassTable:
    """One ``classtables:`` entry -- a class-indexed scalar table (§6.4, B2).

    ``rows`` maps a wide-corpus style class to its value; ``genome.class``
    indexes it at resolve time.  A class with no row is an **error**, never a
    grand-mean substitution (§6.3's fallback rule): a genome may proceed only
    by setting the value in its own overlay, which is then style, on its own
    head.

    The registry does not WRITE ``rows:``.  A class table is
    ``norm(<row>, class: …)`` by another name, so the values are ``kind:
    norm`` rows of the ledger, bound
    through ``observations/bindings.yaml`` (``measured: row(M), by: class``)
    and joined here as the file loads.  What the registry declares is the
    table's NAME, its stage and its bridge: that a class-indexed freedom
    exists.

    A row's value may itself be a mapping, keyed by a **declared feature**
    (§14.5 item 5): ``aperture_neutral[class][throat]``.  That second key is a
    feature name a description declares, never a glyph -- the correction that
    took "per host" out of §6.4.
    """

    name: str
    rows: Mapping[str, float | Mapping[str, float]]
    doc: str = ""
    evidence: tuple[Evidence, ...] = ()
    #: A class table is a registry entry and carries the
    #: same stage tag.  ``spur_reach`` is shape-stage but bridge-dependent --
    #: it is consumed through ``ink_inset`` in the resolver's ink pass.
    stage: str = ""
    bridge: str | None = None

    def row(self, style_class: str):
        """The value for one style class, or ``KeyError`` -- never a default."""
        return self.rows[style_class]


@dataclass(frozen=True)
class ParamRegistry:
    """The closed set of ``$role.param`` names, by role then param."""

    params: Mapping[str, Mapping[str, ParamSpec]]
    #: v2 §6.4 -- class-indexed scalar tables, indexed by ``genome.class``.
    classtables: Mapping[str, ClassTable] = field(default_factory=dict)

    def has(self, role: str, param: str) -> bool:
        return role in self.params and param in self.params[role]

    def names(self) -> dict[str, tuple[str, ...]]:
        """The closed name set, role by role.

        The registry states no value, so the
        floor a genome overlays is ``genomes/base.yaml``
        (:func:`phene_type.schema.loader.base_params`) and what the registry
        contributes is exactly this -- which names exist.
        """
        return {role: tuple(sorted(entries))
                for role, entries in sorted(self.params.items())}

    def class_value(self, table: str, style_class: str,
                    feature: str | None = None) -> float:
        """One class table's row for a style class -- **error, not silence**.

        §6.3's fallback rule: a class-indexed table with no row for
        the genome's class is a resolve-time error.  A genome may proceed only
        by setting the value explicitly in its own overlay, which is then
        style, on its own head -- never a silent grand-mean substitution.
        """
        entry = self.classtables.get(table)
        if entry is None:
            raise ResolveError(f"unknown class table {table!r}; the registry "
                               f"declares {sorted(self.classtables)}")
        if style_class not in entry.rows:
            raise ResolveError(
                f"class table {table!r} has no row for class {style_class!r} "
                f"(rows: {sorted(entry.rows)}); §6.3 forbids a grand-mean "
                f"substitution -- the genome must set the value in its own "
                f"overlay, as style, or the table must gain the row")
        value = entry.rows[style_class]
        if not isinstance(value, Mapping):
            return float(value)
        # §14.5 item 5: a feature-keyed row.  The key is the feature the
        # description declares (an aperture's `throat:`), so a host that
        # declares none cannot be served -- and saying so is the point: the
        # old spelling served it by being that glyph.
        if feature is None:
            raise ResolveError(
                f"class table {table!r} is keyed by a declared feature "
                f"({sorted(value)}); the consumer must name which one it is "
                f"(\u00a714.5) -- a table indexed by the hosting glyph is what "
                f"this keying replaces")
        if feature not in value:
            raise ResolveError(
                f"class table {table!r} has no row for feature {feature!r} "
                f"under class {style_class!r} (features: {sorted(value)}); a "
                f"feature with no measured, BANDED row of its own keeps its "
                f"authored value until one exists (\u00a76.4)")
        return float(value[feature])


@dataclass(frozen=True)
class IdentityRow:
    """One row of ``corpus/identity.yaml`` (DESCRIPTION-SPEC §7)."""

    closed: int
    open: int
    aperture: int
    terminals: int
    inflections: int
    roles: tuple[str, ...]
    #: v2.3 §4.4 -- the metric lines this glyph's SKELETON touches, by name.
    #: Optional: a row without it claims nothing, exactly as a row without
    #: ``roles:`` would.  A REACH claim, not an extremes claim, and the
    #: difference is what makes the dimension writable at all -- i's and j's
    #: dots top out at ``x_height + $tittle.gap + $tittle.size``, where no
    #: metric is, and f's hook ink top is 1.375 x-heights.  "The lowest and
    #: highest metric the skeleton reaches" is unwritable for a fifth of the
    #: lowercase; "metrics the skeleton touches" is writable everywhere, still
    #: falsifiable, and is exactly the claim h's override makes.
    reaches: tuple[str, ...] = ()


@dataclass(frozen=True)
class Constraint:
    """One alternate-conflict constraint (``corpus/alternate-conflicts.yaml``).

    **Tag-keyed** (§14.4): ``when`` and ``warns_against`` are sets of style
    TAGS, not letter->alternate maps, which is what keeps a constraint free of
    letter keys just as ``genome.alternates`` is.

    What survives here is only what tags cannot express structurally: the
    story-coherence pair is **subsumed** (a and g share their story tags, so
    one assertion moves both and the illegal mixture is inexpressible), and
    what is left is the weak, taste-level l/y idiom clash.
    """

    id: str
    when: tuple[str, ...]
    warns_against: tuple[str, ...]
    strength: str


@dataclass(frozen=True)
class TunableSetting:
    """One entry of a genome's ``tunables:`` block.

    The genome addresses the **feature name**, never a glyph, and the value is
    a signed **delta from each declaration's own neutral default**, in that
    value's own units -- the one shape that respects both §13.0.1 (an envelope
    may not drive a rendering, so envelope-relative addressing is out) and
    §13.0.2 (``tunables.B.waist`` would re-key by identity).

    ``beyond_observed`` records the §13.1 marker: a delta landing any declarer
    outside its own observed envelope must be written
    ``"beyond-observed(+0.10)"``, and a marked delta whose declarers all land
    inside is equally an error -- no crying wolf.  The marker is *labeling*,
    the only enforcement §13.0.1 permits; the value itself then flows through
    resolution exactly as an unmarked one (F8).
    """

    delta: float
    beyond_observed: bool = False
    source: str = ""


@dataclass(frozen=True)
class AxisSetting:
    """One entry of a genome's ``axes:`` block -- a coordinate on one axis.

    ``t`` is the axis coordinate: ``0`` is the 5th percentile of that factor's
    score over the study population and ``1`` the 95th, so ``[0, 1]`` is the
    OBSERVED span and every driven parameter is geared linearly across it.

    ``beyond_observed`` records §13.1's marker.  A ``t`` outside ``[0, 1]`` is
    legal -- an axis is a convenience over the parameters, not a fence -- but
    never silent: it is written ``"beyond-observed(1.3)"``, the same marker a
    tunable delta outside its envelope takes.
    """

    t: float
    beyond_observed: bool = False
    source: str = ""


@dataclass(frozen=True)
class Corpus:
    """The whole corpus: characters, the three registries and the ledger."""

    characters: Mapping[str, Character]
    registry: ParamRegistry
    identity: Mapping[str, Mapping[str, IdentityRow]]
    constraints: tuple[Constraint, ...] = ()
    #: The observation ledger, joined into the characters at
    #: parse time.  Kept on the corpus so F5/F6/F10/F11 and the prose renderer
    #: can read the rows the descriptions reference.
    observations: object = None      # Ledger
    #: The binding table, the ledger's other half.  A description names
    #: only ``dof(<feature>)``; this says which row each feature reads, and it
    #: records which glyphs cited which feature as the corpus parsed -- which
    #: is what the ``shared_by:`` lint is checked against.
    bindings: object = None          # BindingTable
    #: The envelope table, the observation tier's third file.
    #: ``style parameter -> Envelope`` -- which population row each style
    #: parameter is judged against, or the probe that would give it one.
    #: Swapped with the ledger and the binding table; the three of them are
    #: one tier.
    envelopes: Mapping[str, "Envelope"] = field(default_factory=dict)
    #: The axis registry beside ``params.yaml`` (``corpus/axes.yaml``): the
    #: named knobs a genome turns, each gearing several style parameters at
    #: once.  Empty for a corpus that ships none.
    axes: object = None              # schema.axes.AxisRegistry

    @property
    def letters(self) -> Mapping[str, Character]:
        """Deprecated alias of :attr:`characters`.

        Kept for one release so existing callers keep working; it will be
        removed after that.
        """
        warnings.warn(
            "Corpus.letters is deprecated; use Corpus.characters",
            DeprecationWarning, stacklevel=2)
        return self.characters

    def width_key(self, glyph: str, alternate: str = "") -> str:
        """The genome width key one glyph's ``width:`` reaches.

        A ``{cluster: x}`` or a ``dof(x)`` IS the key; a ``like(g)`` reads the
        referent's, following the chain to its root.  The chain is checked for
        cycles and for a referent that does not exist **as the corpus parses**
        (``loader._check_width_graph``), so by the time anything asks this
        question the answer exists.
        """
        seen: list[str] = []
        name, alt = glyph, alternate
        while True:
            letter = self.characters[name]
            width = letter.width_of(alt or letter.default)
            if width.kind != "like":
                return width.name
            if name in seen:                            # pragma: no cover
                raise ResolveError(f"width: like() cycle at {name}: "
                                   f"{' -> '.join(seen + [name])}")
            seen.append(name)
            name, alt = width.name, ""

    def width_members(self) -> "dict[str, list[str]]":
        """``{width name: [glyph, ...]}`` -- every glyph that reaches each key.

        The declarer plus every ``like()`` that chains to it, over every
        alternate of every letter, because an alternate may state its own
        width (``Character.width_of``).  A width NAME's members are the glyphs
        whose width IS that number, which is exactly the set the generator's
        R1 averages.
        """
        out: dict[str, set[str]] = {}
        for name, letter in self.characters.items():
            for alt in (list(getattr(letter, "alternates", {}) or {})
                        or ["default"]):
                try:
                    key = self.width_key(name, alt)
                except Exception:
                    continue
                out.setdefault(key, set()).add(name)
        return {k: sorted(v) for k, v in sorted(out.items())}


#: The genome blocks a dotted dial path may address, in reading order.
DIAL_BLOCKS = ("axes", "metrics", "weights", "widths", "counters", "roles",
               "cap_roles", "terminal_roles", "cap_terminal_roles", "tunables",
               "spacing",
               "kerning", "renderer_params")


def stem_width(k: float, stem: float, upm: float) -> float:
    """The em value of a width stated as ``stems(<k>)``: ``k`` lowercase stems.

    Rounded to four places, the grid every generated width lands on, and
    computed as ``tools/generate_genomes.py`` has always computed a width it
    derived from the stem -- so stating the multiple moves no outline.
    """
    return round(k * stem / upm, 4)


def _deep_copy_block(value: object) -> object:
    """A mutable copy of one genome block, nested mappings and all."""
    if isinstance(value, Mapping):
        return {key: _deep_copy_block(item) for key, item in value.items()}
    return value


@dataclass(frozen=True)
class Genome:
    """A style genome (layer 5, DESCRIPTION-SPEC §6)."""

    name: str
    version: int
    metrics: Mapping[str, float]
    weights: Mapping[str, float]
    #: Keyed by WIDTH NAME -- a cluster the population isolates or a
    #: per-glyph width dof.
    widths: Mapping[str, float]
    roles: Mapping[str, Mapping[str, float | str]] = field(default_factory=dict)
    #: sparse role-parameter overlay applied ONLY to cap-frame glyphs, on top
    #: of ``roles`` (like ``weights.cap_stem`` -- caps are styled
    #: differently in real fonts, and one $spine set cannot serve s and S).
    cap_roles: Mapping[str, Mapping[str, float | str]] = field(default_factory=dict)
    #: sparse ``$terminal`` overlay keyed by the ANATOMY ROLE of the stroke a
    #: terminal ends.  ``cap_roles`` scopes a role block by FRAME; this
    #: scopes the terminal block by the stroke's role, which is what lets a
    #: house cut its stem feet square and its aperture terminals oblique.
    #: Keys are the 13 anatomy roles (``model.weight.ROLES``), values the
    #: ``terminal`` block's own registry params; an unlisted role takes
    #: ``roles.terminal`` unchanged.
    terminal_roles: Mapping[str, Mapping[str, float | str]] = field(default_factory=dict)
    #: ``terminal_roles`` for cap-frame glyphs only, on top of it, as
    #: ``cap_roles`` is ``roles`` for cap-frame glyphs.  A glyph takes it by
    #: the frame it is DRAWN in (a terminal is ink), so the S and the dollar
    #: sign, which draw the s's spine in the cap frame, read it and the s
    #: does not.  Same keys and values as ``terminal_roles``.
    cap_terminal_roles: Mapping[str, Mapping[str, float | str]] = field(default_factory=dict)
    #: v2 §14.4 -- the style TAGS this house asserts, e.g.
    #: ``[double_storey, tailed]``.  For each letter the candidates are its
    #: alternates whose ``tags:`` intersect this set: none selects the letter's
    #: own ``default:``, exactly one selects it, more than one is a validation
    #: error resolved by asserting a more specific tag.  There is no letter
    #: key anywhere on this path (§13.0.2, F9c).
    alternates: tuple[str, ...] = ()
    #: v2 §14.2 -- the transform-TYPE-keyed derivation preference:
    #: ``rotation`` | ``mirror`` | ``as-declared``.  It selects among the
    #: alternates a *description* declares for one target, and can therefore
    #: never change which letter results -- only which of that letter's own
    #: declared derivations draws it.  Replaces the identity-keyed
    #: ``glyphs.<letter>.transform`` channel, which was not merely
    #: identity-keyed but geometrically incoherent (the b-rotated-is-q hazard,
    #: uncatchable by an identity row -- §14.2).
    derivations: str = "as-declared"
    #: v2 §14.3 -- the FEATURE-name delta channel: ``{waist: +0.02}`` moves
    #: every glyph declaring ``tunable(waist, …)`` by that delta from its own
    #: neutral.  Feature-keyed by construction: the schema admits no glyph
    #: name here (F9c), and deliberate non-sharing is expressed by declaring
    #: distinct feature names (P's ``bowl_widest`` vs B's ``upper_widest``).
    tunables: Mapping[str, "TunableSetting"] = field(default_factory=dict)
    counters: Mapping[str, float] = field(default_factory=dict)
    spacing: Mapping[str, object] = field(default_factory=dict)
    kerning: Mapping[str, object] = field(default_factory=dict)
    renderer_params: Mapping[str, Mapping[str, object]] = field(default_factory=dict)
    seed: int = 0
    renderer: str = "monoline"
    #: v2 §6.3 -- THE SERIF AXIS, required in every v2 genome file.  ``renderer:`` names the plugin
    #: and these two axes name the genome's place in the trade's own
    #: classification; they are orthogonal by design (every shipped genome
    #: renders through ``grotesque`` the plugin).
    serif: bool = False
    #: THE STYLE AXIS -- one of :data:`STYLES`.
    style: str = ""
    #: The SHARED KNOBS this genome turns: ``{axis name: AxisSetting}``, the
    #: ``axes:`` block of the file.  Every parameter an axis drives is geared
    #: as the genome LOADS, so the blocks above already hold the effective
    #: value and nothing downstream needs to know an axis was involved.
    axes: Mapping[str, "AxisSetting"] = field(default_factory=dict)
    #: ``{dotted dial path: axis name}`` for every dial the gearing wrote --
    #: what :func:`phene_type.api.describe_genome` reports as
    #: ``kind="axis:<name>"``, and what :meth:`with_params` re-gears.  A dial
    #: the genome pinned with ``off-axis(...)`` is deliberately NOT here: the
    #: pin is the author's number, not the axis's.
    axis_driven: Mapping[str, str] = field(default_factory=dict)
    #: The dial paths an active axis drives and this genome pinned anyway,
    #: each spelled ``off-axis(<value>)`` in the file.
    axis_pinned: tuple[str, ...] = ()
    #: ``widths.scale`` -- scales the WHITE of every width and keeps its
    #: strokes: a width name whose glyphs a horizontal cut crosses ``k``
    #: times is drawn ``k * stem + scale * (width - k * stem)`` wide.  What a
    #: name's strokes are is read off the resolved glyphs, so the resolver
    #: applies it (``resolver.resolve.drawn_widths``) and :attr:`widths`
    #: stays the table the genome states.  1.0 is the identity and the
    #: shipped state.
    width_scale: float = 1.0
    #: ``{width key: k}`` for every width the file states as ``stems(<k>)``:
    #: a multiple of the lowercase stem (``weights.stem``).  Such a width is
    #: re-derived when the stem moves, is not one ``widths.scale`` scales,
    #: and stops being one when it is set by hand.
    stem_widths: Mapping[str, float] = field(default_factory=dict)
    #: ``{glyph: (left, right)}`` -- the font units of ink this genome's own
    #: renderer draws past the glyph's body on each side, R7's reading
    #: (:func:`phene_type.build.reach.reach_sides`), written by
    #: ``tools/generate_genomes.py`` for the glyphs a class crown step places
    #: (``beside()``).  Not a dial: a derived reading, as a width's reach
    #: subtraction is.  The step's row is an offset over the INK width, from
    #: the ink centre, so the resolver converts it into the body frame with
    #: this reach (``resolve._step``).  Empty for a genome whose renderer
    #: draws nothing past the body, which reads exactly as before.
    reach: Mapping[str, tuple[float, float]] = field(default_factory=dict)

    def paths(self) -> tuple[str, ...]:
        """Every dotted dial path this genome sets, sorted.

        ``"metrics.x_height"``, ``"roles.bowl.weight"``,
        ``"tunables.aperture_floor"`` — the spelling :meth:`with_params` takes
        and :func:`phene_type.api.describe_genome` reports.
        """
        out: list[str] = []

        def walk(prefix: str, value: object) -> None:
            if isinstance(value, Mapping):
                for key in sorted(value):
                    walk(f"{prefix}.{key}", value[key])
            else:
                out.append(prefix)

        for block in DIAL_BLOCKS:
            walk(block, getattr(self, block))
        #: ``widths.scale`` is a dial of the widths block that is not a width:
        #: it multiplies every one of them, so it is settable and it is not a
        #: key of the table.
        out.append("widths.scale")
        return tuple(sorted(out))

    def with_params(self, params: "Mapping[str, object] | None" = None,
                    **more: object) -> "Genome":
        """A copy of this genome with the named dotted paths set.

        ``genome.with_params({"metrics.x_height": 520})`` — or, equivalently,
        ``genome.with_params(**{"metrics.x_height": 520})``.  Nothing is
        mutated: the receiver is unchanged and a new :class:`Genome` comes
        back, so a sweep over values is a comprehension rather than a
        bookkeeping exercise.

        A ``tunables.<feature>`` value is that block's **delta**, as the file
        spells it; the ``beyond-observed`` marker already on the entry is
        carried over, because changing the number does not change whether the
        author meant to claim an excursion.

        A path the genome does not have raises :class:`ResolveError` naming
        the nearest ones it does — the point of a dotted path is that a typo
        is catchable, so it is caught.
        """
        wanted: dict[str, object] = dict(params or {})
        wanted.update(more)
        if not wanted:
            return self
        known = set(self.paths())
        #: ``widths.scale`` is applied where the widths are drawn rather than
        #: living in the table, so it is taken out here and set below.
        scale = (float(wanted.pop("widths.scale"))       # type: ignore[arg-type]
                 if "widths.scale" in wanted else None)
        if not wanted and scale is not None:
            return self._scaled(scale)
        unknown = sorted(path for path in wanted if path not in known)
        if unknown:
            import difflib
            lines = []
            for path in unknown:
                near = difflib.get_close_matches(path, sorted(known), n=3)
                lines.append(f"{path} (nearest: {', '.join(near)})" if near
                             else f"{path} (no close match)")
            raise ResolveError(
                f"genome {self.name!r} has no dial " + "; ".join(lines))
        blocks: dict[str, dict] = {}
        for path, value in wanted.items():
            block, _, rest = path.partition(".")
            tree = blocks.setdefault(block, _deep_copy_block(getattr(self, block)))
            keys = rest.split(".")
            cursor = tree
            for key in keys[:-1]:
                cursor = cursor[key]
            leaf = keys[-1]
            current = cursor.get(leaf)
            if isinstance(current, TunableSetting):
                value = TunableSetting(delta=float(value),          # type: ignore[arg-type]
                                       beyond_observed=current.beyond_observed,
                                       source=current.source)
            if isinstance(current, AxisSetting):
                value = AxisSetting(t=float(value),                 # type: ignore[arg-type]
                                    beyond_observed=current.beyond_observed,
                                    source=current.source)
            cursor[leaf] = value
        import dataclasses as _dc
        out_genome = _dc.replace(self, **blocks)
        #: An axis moved means every dial it drives moves with it -- that is
        #: the whole point of a shared knob, and ``with_params`` would be a
        #: trap if it set the coordinate and left the parameters where they
        #: were.
        moved = {name: out_genome.axes[name] for name in self.axes
                 if f"axes.{name}" in wanted}
        if moved:
            from phene_type.schema import axes as _axes       # noqa: PLC0415
            out_genome = _axes.regeared(out_genome, moved)
        #: A dial an axis drives, set by hand, becomes that author's number:
        #: it stops being geared, exactly as an ``off-axis()`` pin in the file
        #: would have been.
        by_hand = [path for path in wanted if path in out_genome.axis_driven]
        if by_hand:
            out_genome = _dc.replace(
                out_genome,
                axis_driven={k: v for k, v in out_genome.axis_driven.items()
                             if k not in by_hand},
                axis_pinned=tuple(sorted(set(out_genome.axis_pinned)
                                         | set(by_hand))))
        #: A width set by hand is the author's number from then on, stated
        #: like the file's own and drawn under ``widths.scale`` like them; a
        #: width that was a multiple of the stem stops being one, exactly as
        #: a hand-set geared dial stops being geared.
        hand_widths = {path.split(".", 1)[1]
                       for path in wanted if path.startswith("widths.")}
        if hand_widths:
            out_genome = _dc.replace(
                out_genome,
                stem_widths={k: v for k, v in out_genome.stem_widths.items()
                             if k not in hand_widths})
        #: A width stated in stems follows the stem: that is what stating it
        #: so means.
        if out_genome.stem_widths and ("weights.stem" in wanted
                                       or "metrics.upm" in wanted):
            out_genome = out_genome._stems_rederived()
        if scale is not None:
            out_genome = out_genome._scaled(scale)
        return out_genome

    def _stems_rederived(self) -> "Genome":
        """A copy whose ``stems(<k>)`` widths are re-derived from the stem."""
        import dataclasses as _dc
        stem = float(self.weights["stem"])
        upm = float(self.metrics["upm"])
        derived = {key: stem_width(k, stem, upm)
                   for key, k in self.stem_widths.items()}
        return _dc.replace(self, widths={**self.widths, **derived})

    def _scaled(self, scale: float) -> "Genome":
        """A copy with ``widths.scale`` set.  The table is unchanged: the
        resolver draws the scale (``resolver.resolve.drawn_widths``)."""
        import dataclasses as _dc
        if scale <= 0:
            raise ResolveError(
                f"widths.scale: a width scale is positive; got {scale}")
        return _dc.replace(self, width_scale=float(scale))

    @property
    def style_class(self) -> str:
        """The wide-corpus CLASS this house belongs to, from its two axes.

        DERIVED, never declared: it
        indexes every class-scoped table (§6.4) and is what a
        ``norm(<measure>, class: ...)`` evidence tag is checked against, and
        the crossing that produces it happens here and in
        :func:`phene_type.model.description.class_of` alone.
        """
        return class_of(self.serif, self.style)


def __getattr__(name: str) -> object:
    """Deprecated spellings, kept importable for one release.

    ``Letter`` is the old name of :class:`Character`.  The corpus describes
    characters — twenty-four of the seventy-nine are digits and punctuation —
    so the class was renamed and the old name warns instead of breaking.
    """
    if name == "Letter":
        warnings.warn("Letter is deprecated; use Character",
                      DeprecationWarning, stacklevel=2)
        return Character
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
