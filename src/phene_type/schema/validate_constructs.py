"""Static rules for the v2 constructs.

These are the checks that need only the parsed corpus -- no geometry, no
genome, no wide-corpus data.  The three other v2 gates live next door:
:mod:`phene_type.schema.evidence_check` re-resolves every citation against
``verdicts.json`` (F5), :mod:`phene_type.schema.lint` enforces §10.7's coarse
vocabulary (F4), and the resolver refuses any construct whose batch has not
landed (:class:`~phene_type.model.errors.UnimplementedConstruct`).

The rules:

``symmetry-centre-not-structural``
    ``about:``/``axis:`` admit ``centre``, a frame limit, or a landmark that
    is itself structural -- never ``$role.param``, ``tunable`` or any other
    genome-dependent quantity.  Enforced **syntactically**.
``construction-is-with-override`` / ``override-without-evidence``
    ``is`` asserts identity, so any override is an error; ``like`` declares a
    neutral construction, so every override carries its own evidence.
``solve-without-constraint`` / ``constraint-without-solve-target``
    a ``solve`` nothing determines, and a constraint that determines nothing,
    are both errors -- an assertion goes in ``asserts:``, not in the geometry.
    One coordinate of a ``tangent: onward`` end is determined by the quadrant
    the end is cut from (DESCRIPTION-SPEC §3.1); both are not.
``tunable-ungated``
    a ``tunable`` is legal only with ``free(...)`` or a counted
    ``provisional("...")``; there is no third door.
``derive-aperture-unbound``
    the derived opening terminal must be the opening of exactly one aperture.
``on-self-edge``
    a node that is an endpoint of an edge cannot be ``on()`` that edge.
``crossing-unknown-edge``
    ``crossing(...)`` names an edge this alternate does not declare.
``crossing-not-a-node``
    ``crossing(...)`` places a node and is not a coordinate anything else
    may state.
``crossing-node-of-its-own-edge``
    a node may not be an end or a through-node of an edge it is declared to
    cross: the edge would have to be built to find the node and the node to
    build the edge, and a node the edge knows about bends it.
"""

from __future__ import annotations

from typing import Iterator

from phene_type.model.constructs import BLOCK_BATCH, Mirrored, SAME_ANCHORS
from phene_type.model.description import (
    Corpus,
    Genome,
    Character,
    NodeRef,
    Alternate,
    Waypoint,
)
from phene_type.model.errors import Diagnostic
from phene_type.schema.expand import TRANSFORM_AXES
from phene_type.model.placement import PlacementValue
from phene_type.model.placement_constructs import (
    Along,
    Crossing,
    InkInset,
    InkValue,
    LANDED_BATCH,
    LandmarkRef,
    LevelRef,
    MirrorRef,
    Offset,
    OnEdge,
    ScaledRef,
    StepOffset,
    Tunable,
    V2_BATCH,
)

__all__ = [
    "check_v2",
    "pending_expansion",
    "check_v2_genome",
    "unimplemented_constructs",
    "walk_placements",
]


# ---------------------------------------------------------------------------
# walking
# ---------------------------------------------------------------------------

def _inner(value: PlacementValue) -> Iterator[PlacementValue]:
    """A placement and every placement nested inside its v2 payload.

    The walk has to reach **every declaration site**, not every *placement*
    site.  ``ScaledRef`` and ``Offset`` both nest a scalar that may itself be
    a declared DOF, and a nesting the walk does not enter is a census of a
    subset (§2.9's own sentence) -- a DOF nested there would sit outside the
    beyond-observed envelope gate.  A ``ScaledRef``'s multiplier
    is a bare :class:`Tunable` rather than a ``PlacementValue``, so it is
    surfaced as the placement it would have been if the language spelled it
    that way; nothing downstream can tell the difference and every census can
    now see it.
    """
    yield value
    form = value.form
    if isinstance(form, StepOffset) and isinstance(form.reference, PlacementValue):
        yield from _inner(form.reference)
    elif isinstance(form, InkValue) and isinstance(form.inner, PlacementValue):
        yield from _inner(form.inner)
    elif isinstance(form, InkInset) and isinstance(form.reach, PlacementValue):
        yield from _inner(form.reach)
    elif isinstance(form, Offset) and isinstance(form.inner, PlacementValue):
        yield from _inner(form.inner)
    elif isinstance(form, ScaledRef) and isinstance(form.times_tunable, Tunable):
        nested = form.times_tunable
        yield PlacementValue("tunable", form=nested,
                             source=f"tunable({nested.name})",
                             evidence=tuple(nested.evidence),
                             origin=nested.origin)


def walk_placements(alternate: Alternate, *, nested: bool = True
                    ) -> Iterator[tuple[str, PlacementValue]]:
    """Every authored placement of a alternate, v2 blocks included."""
    def emit(where: str, value: PlacementValue):
        for item in (_inner(value) if nested else (value,)):
            yield where, item

    for name, landmark in sorted(alternate.landmarks.items()):
        yield from emit(f"landmarks/{name}/{landmark.axis}", landmark.value)
    for node_id, node in sorted(alternate.nodes.items()):
        yield from emit(f"nodes/{node_id}/at/h", node.at_h)
        yield from emit(f"nodes/{node_id}/at/v", node.at_v)
        if node.tangent is not None:
            # §3.9's terminal tangent is an authored declaration site like any
            # other -- A2's rule, "every census must see all declaration sites,
            # or it is a census of a subset", applied when the site landed.
            yield from emit(f"nodes/{node_id}/tangent", node.tangent)
    for edge_id, edge in sorted(alternate.edges.items()):
        for index, item in enumerate(edge.through):
            if isinstance(item, Waypoint):
                base = f"edges/{edge_id}/through[{index}]"
                yield from emit(f"{base}/h", item.h)
                yield from emit(f"{base}/v", item.v)
                if item.tangent is not None:
                    yield from emit(f"{base}/tangent", item.tangent)
        if edge.box is not None:
            for field in ("left", "right", "top", "bottom"):
                value = getattr(edge.box, field)
                if value is not None:      # §4.3: a same: edge authors no width
                    yield from emit(f"edges/{edge_id}/box/{field}", value)
        if edge.stack is not None:
            # §6.4's stack states two MAGNITUDES -- the clear space and the
            # dot's height -- and they are declaration sites like any other.
            # A walk that stopped at the generated nodes, whose
            # ``tittle_stack`` payload the nesting rule does not enter, would
            # leave a DOF written here invisible to F5, F6, F10 and the
            # beyond-observed gate: a census of a subset.  The AUTHORED site
            # is
            # the stack itself, which is why it is walked here beside
            # ``meets:``'s band rather than through the nodes it writes.
            yield from emit(f"edges/{edge_id}/stack/gap", edge.stack.gap)
            yield from emit(f"edges/{edge_id}/stack/size", edge.stack.size)
        for _index, _block in enumerate(edge.meets):
            _at = (f"edges/{edge_id}/meets"
                   + (f"[{_index}]" if len(edge.meets) > 1 else ""))
            if _block.band is not None:
                yield from emit(f"{_at}/at/inset", _block.band.inset)
            if _block.around is not None:
                # The AUTHORED site of the ring angle is the block, not
                # the node the expander writes it onto -- the same reason the
                # band's inset is walked here.  Walking both would charge one
                # declaration twice.
                yield from emit(f"{_at}/around", _block.around)
            if _block.share is not None:
                # the inside seat's share: a declaration site like around:
                yield from emit(f"{_at}/share", _block.share)
        if edge.symmetry is not None:
            yield from _walk_symmetry(edge.symmetry, f"edges/{edge_id}/symmetry",
                                      emit)
    if alternate.symmetry is not None:
        yield from _walk_symmetry(alternate.symmetry, "symmetry", emit)
    for index, relation in enumerate(alternate.relations):
        if relation.v is not None:
            yield from emit(f"relations[{index}]/v", relation.v)


def _walk_symmetry(symmetry, prefix: str, emit):
    for axis, value in sorted(symmetry.about.items()):
        yield from emit(f"{prefix}/about/{axis}", value)
    for override in symmetry.overrides:
        for axis, value in sorted(override.placement.items()):
            yield from emit(f"{prefix}/overrides/{override.target}/{axis}", value)


def _waypoint_ids(alternate: Alternate) -> set[str]:
    return {item.id for edge in alternate.edges.values() for item in edge.through
            if isinstance(item, Waypoint) and item.id is not None}


def _symmetry_in_scope(alternate: Alternate, edge_id: str | None) -> bool:
    if alternate.symmetry is not None:
        return True
    if edge_id is not None:
        edge = alternate.edges.get(edge_id)
        return edge is not None and edge.symmetry is not None
    return False


def _edge_of(where: str) -> str | None:
    if not where.startswith("edges/"):
        return None
    return where.split("/", 2)[1]


# ---------------------------------------------------------------------------
# the rules
# ---------------------------------------------------------------------------

def _check_references(letter: Character, alternate: Alternate, out: list[Diagnostic]
                      ) -> None:
    prefix = f"{letter.letter}/{alternate.name}"
    node_ids = set(alternate.nodes)
    edge_ids = set(alternate.edges)
    waypoint_ids = _waypoint_ids(alternate)
    targets = node_ids | waypoint_ids

    for where, value in walk_placements(alternate):
        at = f"{prefix}/{where}"
        form = value.form
        if isinstance(form, OnEdge):
            if form.edge not in edge_ids:
                out.append(Diagnostic("error", "on-unknown-edge", at,
                                      f"on({form.edge}) names no edge of this "
                                      f"alternate"))
            elif where.startswith("nodes/"):
                node_id = where.split("/")[1]
                edge = alternate.edges[form.edge]
                if node_id in (edge.from_node, edge.to_node):
                    out.append(Diagnostic(
                        "error", "on-self-edge", at,
                        f"node {node_id!r} is an endpoint of edge {form.edge!r}, "
                        f"so on({form.edge}) is the §3.1 cycle: endpoint "
                        f"axis-sharing is angle: + solve, off-edge sharing is a "
                        f"landmark"))
        elif isinstance(form, Crossing):
            named = (form.first, form.second)
            unknown = [e for e in named if e not in edge_ids]
            if unknown:
                out.append(Diagnostic(
                    "error", "crossing-unknown-edge", at,
                    f"crossing({form.first}, {form.second}) names no edge "
                    f"{unknown[0]!r} of this alternate"))
            elif not where.startswith("nodes/"):
                out.append(Diagnostic(
                    "error", "crossing-not-a-node", at,
                    f"crossing(...) places a NODE at an intersection; it is "
                    f"not a coordinate a waypoint or a block can state"))
            else:
                node_id = where.split("/")[1]
                for edge_id in named:
                    edge = alternate.edges[edge_id]
                    through = {item.node for item in edge.through
                               if isinstance(item, NodeRef)}
                    if node_id in (edge.from_node, edge.to_node) or node_id in through:
                        out.append(Diagnostic(
                            "error", "crossing-node-of-its-own-edge", at,
                            f"node {node_id!r} is a node OF edge {edge_id!r} "
                            f"and cannot also be where {edge_id!r} crosses "
                            f"something: the edge would have to be built to "
                            f"find the node and the node to build the edge. "
                            f"A crossing is read off two members that each "
                            f"know nothing of it -- which is also what stops "
                            f"it bending them"))
        elif isinstance(form, StepOffset):
            if form.away is not None and form.away not in edge_ids:
                out.append(Diagnostic("error", "step-unknown-edge", at,
                                      f"away: {form.away} names no edge of this "
                                      f"alternate"))
            if form.operator == "partway" and form.target not in targets:
                out.append(Diagnostic("error", "partway-unknown-waypoint", at,
                                      f"partway(...) runs toward {form.target}, "
                                      f"which names no waypoint id of this "
                                      f"alternate"))
        elif isinstance(form, LevelRef):
            if form.node not in targets:
                out.append(Diagnostic("error", "level-unknown-node", at,
                                      f"level({form.node}) names no node or "
                                      f"waypoint id of this alternate"))
        elif isinstance(form, MirrorRef):
            if not _symmetry_in_scope(alternate, _edge_of(where)):
                out.append(Diagnostic(
                    "error", "mirror-without-symmetry", at,
                    "mirror(...) is legal only under a declared symmetry: which "
                    "supplies the transform (§2.8)"))
            if form.target not in targets:
                out.append(Diagnostic("error", "mirror-unknown-target", at,
                                      f"mirror({form.target}) names no node or "
                                      f"waypoint id of this alternate"))
        elif isinstance(form, LandmarkRef):
            if form.name not in alternate.landmarks:
                out.append(Diagnostic("error", "unknown-landmark", at,
                                      f"{form.name!r} is not a declared landmark"))
        elif isinstance(form, Tunable):
            if not any(tag.kind in ("free", "provisional") for tag in form.evidence):
                out.append(Diagnostic(
                    "error", "tunable-ungated", at,
                    f"tunable({form.name}, ...) needs either free(<measure>) or "
                    f"provisional(\"<settling measurement>\") -- §2.9's gate has "
                    f"no third door"))

    for edge_id, edge in sorted(alternate.edges.items()):
        at = f"{prefix}/edges/{edge_id}"
        if edge.same is not None:
            if edge.same.as_edge not in edge_ids:
                out.append(Diagnostic("error", "same-unknown-edge", f"{at}/same",
                                      f"as: {edge.same.as_edge} names no edge"))
            elif edge.same.as_edge == edge_id:
                out.append(Diagnostic("error", "same-self", f"{at}/same",
                                      "an edge cannot be the same as itself"))
            if edge.through or edge.from_node or edge.to_node:
                out.append(Diagnostic(
                    "error", "same-with-geometry", f"{at}/same",
                    "an edge with same: takes its geometry from the referenced "
                    "edge; the host may author only its frame span (§4.3)"))
            anchor = edge.same.anchor
            if (anchor is not None and anchor not in SAME_ANCHORS
                    and anchor not in edge_ids):
                out.append(Diagnostic(
                    "error", "same-unknown-anchor", f"{at}/same",
                    f"anchor: {anchor} is neither {list(SAME_ANCHORS)} nor an "
                    f"edge of this alternate (§4.3)"))
        if edge.angle is not None and edge.form != "line":
            out.append(Diagnostic("error", "angle-on-non-line", f"{at}/angle",
                                  f"angle: is a line-edge construct (§3.2), not "
                                  f"{edge.form!r}"))
        if edge.camber is not None:
            # A bow is a deviation from ONE chord, so the edge must
            # have exactly one: a line, with no interior anchor to split it.
            # The other forms already own their curvature (an arc's exponent, a
            # spine's tension, an arch's spring) and a second lever on the same
            # quantity would be two files saying one thing.
            if edge.form != "line":
                out.append(Diagnostic(
                    "error", "camber-on-non-line", f"{at}/camber",
                    f"camber: is a line-edge construct (curvature as style), "
                    f"not {edge.form!r} -- an {edge.form} states its own "
                    f"fullness"))
            elif edge.through:
                out.append(Diagnostic(
                    "error", "camber-with-through-node", f"{at}/camber",
                    "camber: deviates a run from its own end-to-end chord, and a "
                    "line with a through-node has no single chord; the "
                    "through-node would also be left off the bowed stroke it "
                    "is meant to lie on"))

    for index, relation in enumerate(alternate.relations):
        at = f"{prefix}/relations[{index}]"
        for field, name in (("of", relation.of), ("to", relation.to)):
            if name is not None and name not in edge_ids and name not in node_ids:
                out.append(Diagnostic("error", "relation-unknown-element", at,
                                      f"{field}: {name} names no edge or node of "
                                      f"this alternate"))

    for use in alternate.uses:
        at = f"{prefix}/use/{use.letter}/{use.device}"
        if use.strength == "is" and use.overrides:
            out.append(Diagnostic("error", "use-is-with-override", at,
                                  "strength: is asserts the device is the same "
                                  "device; an override contradicts it (B6)"))
        for override in sorted(use.overrides.values(), key=lambda o: o.target):
            # A ledger reference IS the warrant.  An
            # override written as observed()/control()/seed() carries its
            # justification on the row it names -- kind, record or settles,
            # provenance -- which is strictly more than the `default` tag it
            # replaced, so requiring a second tag beside it would be asking
            # the file to say twice what the ledger says once.
            values = list(override.placement.values())
            cited = bool(values) and all(
                value.origin is not None
                or (value.kind == "number" and value.number in (0.0, 0.5, 1.0))
                for value in values) and any(
                value.origin is not None for value in values)
            if not override.warranted and not cited:
                out.append(Diagnostic("error", "override-without-evidence",
                                      f"{at}/overrides/{override.target}",
                                      "an override is a measured deviation and "
                                      "carries mandatory evidence (§5.1/§5.2), "
                                      "a ledger reference that carries it, or "
                                      "an identity: citation of the structural "
                                      "layer (v2.3 §4.4)"))


def _check_symmetry(letter: Character, alternate: Alternate, out: list[Diagnostic]) -> None:
    """B1: the centre of a symmetry is STRUCTURAL, checked syntactically."""
    prefix = f"{letter.letter}/{alternate.name}"
    blocks = [(alternate.symmetry, "symmetry")]
    blocks += [(edge.symmetry, f"edges/{edge_id}/symmetry")
               for edge_id, edge in sorted(alternate.edges.items())
               if edge.symmetry is not None]
    for symmetry, where in blocks:
        if symmetry is None:
            continue
        at = f"{prefix}/{where}"
        for axis, value in sorted(symmetry.about.items()):
            _check_structural(value, f"{at}/about/{axis}", alternate, out, seen=())
        for override in symmetry.overrides:
            if not override.evidence:
                out.append(Diagnostic(
                    "error", "override-without-evidence",
                    f"{at}/overrides/{override.target}",
                    "an override is a measured asymmetry -- the most "
                    "information-dense statement in the glyph -- and its "
                    "evidence is mandatory (§4.2)"))
        for source, image in sorted(symmetry.maps.items()):
            for name in (source, image):
                if name not in alternate.edges and name not in alternate.nodes:
                    out.append(Diagnostic("error", "symmetry-unknown-element",
                                          f"{at}/maps",
                                          f"{name!r} is neither an edge nor a node "
                                          f"of this alternate"))

    # `mirrored` / `unpaired` are through-list schema, not decoration (B4).
    # They are *authoring* rules: once the generator has run the
    # marker is gone and the images are ordinary waypoints, exactly as an
    # expanded `meets:` band leaves ordinary nodes behind.
    for edge_id, edge in sorted(alternate.edges.items()):
        if "symmetry" in alternate.expanded:
            break
        at = f"{prefix}/edges/{edge_id}/through"
        has_mirrored = any(isinstance(item, Mirrored) for item in edge.through)
        for index, item in enumerate(edge.through):
            if isinstance(item, Mirrored):
                if index != len(edge.through) - 1:
                    out.append(Diagnostic(
                        "error", "mirrored-not-last", f"{at}[{index}]",
                        "'mirrored' terminates a through list: it appends the "
                        "images of every preceding waypoint (§4.2)"))
                if not _symmetry_in_scope(alternate, edge_id):
                    out.append(Diagnostic(
                        "error", "mirrored-without-symmetry", f"{at}[{index}]",
                        "'mirrored' needs a symmetry: block to supply the "
                        "transform"))
            elif isinstance(item, Waypoint) and item.unpaired and not has_mirrored:
                out.append(Diagnostic(
                    "error", "unpaired-without-mirrored", f"{at}[{index}]",
                    "unpaired: marks a waypoint the 'mirrored' terminator must "
                    "not reflect; without 'mirrored' it means nothing"))

    ids: dict[str, str] = {}
    for edge_id, edge in sorted(alternate.edges.items()):
        for index, item in enumerate(edge.through):
            if isinstance(item, Waypoint) and item.id is not None:
                if item.id in ids:
                    out.append(Diagnostic(
                        "error", "duplicate-waypoint-id",
                        f"{prefix}/edges/{edge_id}/through[{index}]",
                        f"waypoint id {item.id!r} is already used by "
                        f"{ids[item.id]}"))
                ids[item.id] = f"edges/{edge_id}/through[{index}]"


def _check_structural(value: PlacementValue, at: str, alternate: Alternate,
                      out: list[Diagnostic], seen: tuple[str, ...]) -> None:
    """One B1 test: is this placement a structural centre?"""
    if value.kind == "centre":
        return
    if value.kind == "number":
        if value.number in (0.0, 1.0):
            return
        out.append(Diagnostic(
            "error", "symmetry-centre-not-structural", at,
            f"a symmetry reflects about a structural centre: 'centre', a frame "
            f"limit (0.0/1.0) or a structural landmark -- {value.source} is a "
            f"bare number, and if it means the centre it must say so (§2.2/B1)"))
        return
    if value.kind == "landmark":
        form = value.form
        assert isinstance(form, LandmarkRef)
        if form.name in seen:
            return
        landmark = alternate.landmarks.get(form.name)
        if landmark is not None:
            _check_structural(landmark.value, at, alternate, out, seen + (form.name,))
        return
    out.append(Diagnostic(
        "error", "symmetry-centre-not-structural", at,
        f"{value.source} is genome-dependent; a symmetry's centre admits only "
        f"'centre', a frame limit or a structural landmark, because a generated "
        f"half that reads a style lever loses its frame obligation under any "
        f"genome that moves the lever (B1)"))


def _check_wellposedness(letter: Character, alternate: Alternate, out: list[Diagnostic]
                         ) -> None:
    """Every solve has a constraint, every constraint has a solve target."""
    prefix = f"{letter.letter}/{alternate.name}"
    angled = {edge_id for edge_id, edge in alternate.edges.items()
              if edge.angle is not None}
    related = {relation.of for relation in alternate.relations}
    related |= {relation.to for relation in alternate.relations if relation.to}

    def incident(node_id: str) -> set[str]:
        out_ids = set()
        for edge_id, edge in alternate.edges.items():
            if node_id in (edge.from_node, edge.to_node):
                out_ids.add(edge_id)
            for item in edge.through:
                if isinstance(item, NodeRef) and item.node == node_id:
                    out_ids.add(edge_id)
        return out_ids

    solved_edges: set[str] = set()
    for node_id, node in sorted(alternate.nodes.items()):
        # A node may omit `at:` exactly when a member's `meets: around:`
        # states where round its host it sits.  One that omits it and that no
        # block places has no position at all, and the loader cannot say so --
        # it sees one node at a time and the block is on an edge.
        if node.at_h.kind == "around" and node.at_h.form is None:
            out.append(Diagnostic(
                "error", "around-node-unplaced",
                f"{prefix}/nodes/{node_id}",
                f"{node_id!r} states no at:, and no member's meets: block "
                f"says where round a host it sits; a node needs a location "
                f"and this one has none"))
            continue
        for axis, value in (("h", node.at_h), ("v", node.at_v)):
            if value.kind != "solve":
                continue
            edges = incident(node_id)
            constraints = (edges & angled) | (edges & related)
            solved_edges |= edges & angled
            other = node.at_v if axis == "h" else node.at_h
            if (node.tangent is not None and node.tangent.kind == "onward"
                    and other.kind != "solve"):
                # §3.1: an onward end's quadrant determines one coordinate
                # from the other
                continue
            if not constraints:
                out.append(Diagnostic(
                    "error", "solve-without-constraint",
                    f"{prefix}/nodes/{node_id}/at/{axis}",
                    "solve is legal only where a constraint determines it "
                    "uniquely -- an angle: on an incident edge, or a relations: "
                    "entry naming this DOF (§2.5)"))
    for edge_id in sorted(angled):
        edge = alternate.edges[edge_id]
        endpoints = [nid for nid in (edge.from_node, edge.to_node) if nid]
        open_dof = any(getattr(alternate.nodes[nid], f"at_{axis}").kind == "solve"
                       for nid in endpoints if nid in alternate.nodes
                       for axis in ("h", "v"))
        if not open_dof:
            out.append(Diagnostic(
                "error", "constraint-without-solve-target",
                f"{prefix}/edges/{edge_id}/angle",
                "an angle: on an edge with no open DOF determines nothing; a "
                "claim about the geometry belongs in asserts:"))


def _check_derivations(letter: Character, alternate: Alternate, out: list[Diagnostic]
                       ) -> None:
    """An aperture-derived terminal binds to exactly one aperture."""
    prefix = f"{letter.letter}/{alternate.name}"
    for node_id, node in sorted(alternate.nodes.items()):
        if node.at_h.kind != "derive" and node.at_v.kind != "derive":
            continue
        hosts = [counter.id for counter in alternate.counters.values()
                 if counter.type == "aperture" and node_id in counter.opening]
        if len(hosts) != 1:
            out.append(Diagnostic(
                "error", "derive-aperture-unbound",
                f"{prefix}/nodes/{node_id}/at",
                f"a node placed by {{derive: aperture}} must be the opening of "
                f"exactly one aperture counter, which binds the derivation; "
                f"this one is the opening of {len(hosts)} ({hosts})"))
        if alternate.degree(node_id) != 1:
            out.append(Diagnostic(
                "error", "derive-aperture-not-terminal",
                f"{prefix}/nodes/{node_id}/at",
                "only a degree-1 node may be placed by {derive: aperture} (§3.3)"))


#: §5.1's override budget: "the linter flags a construction whose override mass
#: exceeds a third of the source's placements".  Past it, the derivation is
#: carrying more exception than claim and the two letters are not one form.
OVERRIDE_BUDGET = 1.0 / 3.0


def _check_construction(corpus: Corpus, letter: Character, out: list[Diagnostic],
                        construction=None, where: str | None = None) -> None:
    """B6: the falsifiable is/like rule, plus source resolution (§5.1)."""
    if construction is None:
        construction = letter.construction
    if construction is None:
        return
    where = where or f"{letter.letter}/construction"
    source = corpus.characters.get(construction.from_letter)
    if construction.from_letter == letter.letter:
        out.append(Diagnostic("error", "construction-self", where,
                              "a letter cannot be constructed from itself"))
    elif source is None:
        out.append(Diagnostic("error", "construction-unknown-source", where,
                              f"from: names unknown letter "
                              f"{construction.from_letter!r}"))
    elif construction.from_alternate not in source.alternates:
        out.append(Diagnostic(
            "error", "construction-unknown-source", where,
            f"{construction.from_letter!r} has no alternate "
            f"{construction.from_alternate!r} ({sorted(source.alternates)})"))
    elif source.construction is not None:
        out.append(Diagnostic(
            "error", "construction-chained", where,
            f"{construction.from_letter!r} is itself derived; a construction "
            f"names a written form, so chains are not expanded"))
    if construction.strength == "is":
        if construction.overrides:
            out.append(Diagnostic(
                "error", "construction-is-with-override", where,
                "strength: is asserts the sharing as letter identity, so any "
                "override is a validation error -- use 'like', whose overrides "
                "are legal with evidence and whose deviations are expected (B6)"))
    else:
        for override in sorted(construction.overrides.values(),
                               key=lambda o: o.target):
            if not override.warranted:
                out.append(Diagnostic(
                    "error", "override-without-evidence",
                    f"{where}/overrides/{override.target}",
                    "a 'like' override is a declared, cited exception; its "
                    "WARRANT is mandatory -- an evidence: tag or an identity: "
                    "citation of the structural layer.  What widens is what "
                    "counts as a warrant, never the requirement that there be "
                    "one (§5.1; v2.3 §4.5)"))
        if not construction.evidence:
            out.append(Diagnostic(
                "warning", "construction-unevidenced", where,
                "'like' declares the sharing as the neutral construction with "
                "deviations expected; say which measurement settles the "
                "strength (§5.1/B6)"))
    _check_turn_centre(construction, source, out, where)
    if source is not None and construction.from_alternate in source.alternates:
        placements = sum(1 for _where, _value in walk_placements(
            source.alternates[construction.from_alternate]))
        overridden = sum(len(o.placement) or 1
                         for o in construction.overrides.values())
        if placements and overridden > OVERRIDE_BUDGET * placements:
            out.append(Diagnostic(
                "warning", "construction-override-budget", where,
                f"{overridden} of {placements} placements are overridden "
                f"({overridden / placements:.0%}); past a third the derivation "
                f"carries more exception than claim and the two letters are "
                f"not one form (§5.1)"))


def _check_turn_centre(construction, source, out: list[Diagnostic],
                       where: str) -> None:
    """``about: extent``'s static rules.

    ``turn-about-unknown-word`` fires at parse.  These two need the enclosing
    block: an ``extent`` on a transform that reflects nothing says nothing, and
    a source with no node has no middle to turn about.  The third rule --
    ``turn-about-a-degenerate-extent`` -- needs the genome and fires at
    resolve, because whether the source's nodes are collinear along a reflected
    axis is a fact about resolved placements and not about the text.
    """
    if construction.about == "frame":
        return
    if not TRANSFORM_AXES.get(construction.transform, ()):
        out.append(Diagnostic(
            "error", "turn-about-a-reframe", f"{where}/about",
            f"about: extent names the centre a REFLECTION is taken about, and "
            f"{construction.transform!r} reflects no axis: a reframe redraws "
            f"the glyph in another frame and turns nothing, so the field says "
            f"nothing here (§3.8)"))
        return
    if source is None:
        return
    if getattr(source, "advance_only", False):
        out.append(Diagnostic(
            "error", "turn-about-an-empty-extent", f"{where}/about",
            f"{construction.from_letter!r} is advance_only: it has no "
            f"structure, so it has no middle to be turned about (§3.8)"))
        return
    alternate = source.alternates.get(construction.from_alternate)
    if alternate is not None and not alternate.nodes:
        out.append(Diagnostic(
            "error", "turn-about-an-empty-extent", f"{where}/about",
            f"{construction.from_letter}/{construction.from_alternate} declares "
            f"no node; a mark with no nodes has no middle (§3.8)"))


def _check_taper(letter: Character, alternate: Alternate, out: list[Diagnostic]
                 ) -> None:
    """``taper:``'s static rules.

    Every one is checkable without geometry.  Together they say what the field
    means before any curve is built: a taper names ends of the declaring edge,
    it names them once each, and it terminates at a **free end** -- which is
    the line between the two mechanisms that write width along a stroke.

    That last rule is the one worth stating out loud.  The registry already
    owns *"weight relief where strokes meet"* -- ``$junction.taper``, with its
    own falloff extent, presentation-tagged and bridge-free.  A
    description-side taper running into a junction would be a second mechanism
    writing the same ink, which is ground rule 11's refusal.  The line is:
    **``$junction.taper`` is relief at a JOINT; ``taper:`` is a profile along a
    MEMBER, and it must terminate at a free end.**  The exclamation's bar foot
    is degree 1; the quote's tip is; the paren's two ends are.

    The resolve-time rules -- ``taper-widens``, ``taper-nonpositive`` and the
    ``taper-inert`` warning -- fire where the genome's delta has been folded
    in, because a house may move a declared DOF and only the *resolved* ratio
    is the one the renderer draws.
    """
    prefix = f"{letter.letter}/{alternate.name}"
    for edge_id, edge in sorted(alternate.edges.items()):
        taper = edge.taper
        if taper is None:
            continue
        at = f"{prefix}/edges/{edge_id}/taper"
        if edge.stack is not None:
            out.append(Diagnostic(
                "error", "taper-on-a-stack", at,
                f"{edge_id!r} carries a stack:, which grows its own two nodes "
                f"upward from a metric line and has no from/to of its own, so "
                f"at: has nothing to name (§2.7)"))
            continue
        if edge.form == "ring":
            out.append(Diagnostic(
                "error", "taper-on-a-loop", at,
                f"{edge_id!r} is a loop -- a closed box with no endpoints -- "
                f"and a taper is a statement about where a stroke ENDS thin "
                f"(§2.7)"))
            continue
        _band = next((b.band for b in edge.meets if b.band is not None), None)
        if _band is not None:
            out.append(Diagnostic(
                "error", "taper-on-a-band-host", at,
                f"{edge_id!r} takes its ends from meets: {{at: band("
                f"{_band.host!r}, ...)}}, so both are band "
                f"JUNCTIONS; a taper to a junction is a claim about the joint, "
                f"and the joint's ink relief is $junction.taper's.  A taper is "
                f"a profile along a member and terminates at a free end "
                f"(§2.7)"))
            continue
        if len(taper.at) == 2 and taper.at[0] == taper.at[1]:
            out.append(Diagnostic(
                "error", "taper-duplicate-node", at,
                f"the two-node form names {taper.at[0]!r} twice; the tent form "
                f"is 'narrow at BOTH ends', so its two ends are two nodes "
                f"(§2.7)"))
            continue
        for node_id in taper.at:
            if node_id not in alternate.nodes:
                out.append(Diagnostic(
                    "error", "taper-unknown-node", at,
                    f"at: names no node {node_id!r} of this alternate"))
                continue
            if node_id not in (edge.from_node, edge.to_node):
                out.append(Diagnostic(
                    "error", "taper-not-my-node", at,
                    f"{node_id!r} is not an endpoint of {edge_id!r}; a taper "
                    f"says where the stroke ENDS thin, and an interior "
                    f"through-node is not an end (§2.7)"))
                continue
            degree = alternate.degree(node_id)
            if degree > 1:
                out.append(Diagnostic(
                    "error", "taper-into-a-junction", at,
                    f"{node_id!r} has degree {degree}: it is a MEETING, and "
                    f"the ink relief where strokes meet is $junction.taper's, "
                    f"which owns a falloff extent of its own.  Two mechanisms "
                    f"may not write one stroke's ink; a taper is a profile "
                    f"along a member and terminates at a free end (§2.7)"))


def _check_asserts(letter: Character, out: list[Diagnostic]) -> None:
    for index, claim in enumerate(letter.asserts):
        if claim.evidence.kind == "default":
            out.append(Diagnostic(
                "error", "assert-not-a-claim", f"{letter.letter}/asserts[{index}]",
                "asserts: carries evidence-only *claims* about the letter; "
                "'default' asserts nothing (§6.2)"))


def _check_devices(corpus: Corpus, letter: Character, alternate: Alternate,
                   out: list[Diagnostic]) -> None:
    prefix = f"{letter.letter}/{alternate.name}"
    for use in alternate.uses:
        at = f"{prefix}/use/{use.letter}/{use.device}"
        owner = corpus.characters.get(use.letter)
        if owner is None:
            out.append(Diagnostic("error", "use-unknown-letter", at,
                                  f"no letter {use.letter!r} in the corpus"))
            continue
        device = owner.devices.get(use.device)
        if device is None:
            out.append(Diagnostic(
                "error", "use-unknown-device", at,
                f"{use.letter!r} exports no device {use.device!r} "
                f"({sorted(owner.devices)})"))
            continue
        for port, host in sorted(use.weld.items()):
            if port == "axis":
                # a `stack:` device stands on the consumer's own vertical, and
                # the weld is what says which one (§6.4, ledger 11)
                if host not in alternate.landmarks:
                    out.append(Diagnostic(
                        "error", "use-unknown-host", at,
                        f"weld axis {host!r} is not a landmark of this alternate"))
                continue
            if port not in device.ports:
                out.append(Diagnostic(
                    "error", "use-unknown-port", at,
                    f"the device has no port {port!r} ({sorted(device.ports)})"))
                continue
            if host not in alternate.edges and host not in alternate.nodes:
                out.append(Diagnostic("error", "use-unknown-host", at,
                                      f"weld host {host!r} is neither an edge nor "
                                      f"a node of this alternate"))
                continue
            # §6/B3: `weld:` was validated for its KEY and then read for
            # `axis` alone -- l's `weld: {host: stem}` says nothing that
            # anything checks, and if l pointed its stem elsewhere the line
            # would still read as before.  The fix is one static incidence
            # check on data the expander already has.
            image = use.rename(device.ports[port])
            host_element = alternate.edges.get(host)
            incident = (image == host if host_element is None else
                        image in (host_element.from_node, host_element.to_node)
                        or any(isinstance(item, NodeRef) and item.node == image
                               for item in host_element.through))
            if not incident:
                out.append(Diagnostic(
                    "error", "weld-not-incident", at,
                    f"weld {port!r} -> {host!r}: the port instantiates as "
                    f"{image!r}, which {host!r} does not meet, so the weld "
                    f"describes a join this graph does not make"))
        for port, kind in sorted(use.ports.items()):
            if port not in device.ports:
                continue
            image = use.rename(device.ports[port])
            node = alternate.nodes.get(image)
            if node is not None and node.junction == kind \
                    and _port_degree_in_owner(corpus, use, device.ports[port]) \
                    == alternate.degree(image):
                out.append(Diagnostic(
                    "warning", "port-junction-inert", at,
                    f"port {port!r} is declared {kind!r}, which is what the "
                    f"device already carries at an unchanged degree; the line "
                    f"states nothing, and it will silently stop being true if "
                    f"the device changes"))


def _port_degree_in_owner(corpus: Corpus, use, node_id: str) -> int:
    """The port's degree in the device's own letter -- §6/B4's monotone floor."""
    owner = corpus.characters.get(use.letter)
    if owner is None:
        return -1
    alternate = owner.alternates.get(owner.default) or next(
        iter(owner.alternates.values()))
    return alternate.degree(node_id)


def _check_device_exports(letter: Character, out: list[Diagnostic]) -> None:
    for name, device in sorted(letter.devices.items()):
        where = f"{letter.letter}/devices/{name}"
        alternates = letter.alternates.values()
        for node_id in device.nodes:
            if not any(node_id in alternate.nodes for alternate in alternates):
                out.append(Diagnostic("error", "device-unknown-node", where,
                                      f"no alternate of {letter.letter!r} declares "
                                      f"node {node_id!r}"))
        for edge_id in device.edges:
            if not any(edge_id in alternate.edges for alternate in alternates):
                out.append(Diagnostic("error", "device-unknown-edge", where,
                                      f"no alternate of {letter.letter!r} declares "
                                      f"edge {edge_id!r}"))
        for port, node_id in sorted(device.ports.items()):
            if node_id not in device.nodes:
                out.append(Diagnostic("error", "device-port-outside", where,
                                      f"port {port!r} names {node_id!r}, which the "
                                      f"device does not export"))


# ---------------------------------------------------------------------------
# entry points
# ---------------------------------------------------------------------------

def pending_expansion(alternate: Alternate) -> tuple[str, ...]:
    """Generators in this alternate whose expansion has not landed yet.

    ``meets:``'s band, ``symmetry: generates:`` and ``use:`` all *create*
    nodes and edges before
    validation sees the graph -- §4.4 is explicit that "degree/junction
    validation then sees an ordinary graph".  Until those expansions exist, a
    file that uses them has a deliberately incomplete graph, so the v1
    structural rules would report the *absence of the expansion*, not a defect
    in the description.  The validator defers them and says so, once, rather
    than reporting false errors that would block the very expansions that
    fix them.
    """
    reasons: list[str] = []
    if (alternate.symmetry is not None and alternate.symmetry.generates
            and "symmetry" not in alternate.expanded):
        reasons.append("symmetry: generates:")
    for edge_id, edge in sorted(alternate.edges.items()):
        if (any(block.band is not None for block in edge.meets)
                and "meets" not in alternate.expanded):
            reasons.append(f"edges/{edge_id}/meets:")
        # `same:` is NOT in this list: §4.3's generation for a loop is two box
        # SIDES, and an ink-domain ratio can only be solved where the ink is --
        # stage 5's fixed point (§3.5).  The graph it hands the structural
        # rules is complete as authored.
        if (edge.symmetry is not None and edge.symmetry.generates
                and "symmetry" not in alternate.expanded):
            reasons.append(f"edges/{edge_id}/symmetry: generates:")
    if alternate.uses and "use" not in alternate.expanded:
        reasons.append("use:")
    return tuple(reasons)


# ---------------------------------------------------------------------------
# offset, the static half
# ---------------------------------------------------------------------------

def _components(alternate: Alternate) -> Iterator[tuple[str, str, str | None,
                                                    PlacementValue]]:
    """``(where, axis, edge id, value)`` for every node and waypoint component.

    Unnested on purpose: these rules are about *where a construct is written*,
    which is a property of the site and not of anything nested inside it.
    """
    for node_id, node in sorted(alternate.nodes.items()):
        yield f"nodes/{node_id}/at/h", "h", None, node.at_h
        yield f"nodes/{node_id}/at/v", "v", None, node.at_v
    for edge_id, edge in sorted(alternate.edges.items()):
        for index, item in enumerate(edge.through):
            if not isinstance(item, Waypoint):
                continue
            base = f"edges/{edge_id}/through[{index}]"
            yield f"{base}/h", "h", edge_id, item.h
            yield f"{base}/v", "v", edge_id, item.v


def _check_offset(letter: Character, alternate: Alternate, out: list[Diagnostic]) -> None:
    """The three static rules of ``offset``, plus its warning.

    ``offset()`` displaces from *the* axis in scope, and the description cannot
    name it.  So the three ways the anchor can be wrong are all properties of
    the enclosing block, checkable without geometry: there is no symmetry; the
    symmetry does not reflect this axis; the symmetry's axis is a frame limit,
    in which case one side of the displacement falls outside the frame by
    construction.
    """
    prefix = f"{letter.letter}/{alternate.name}"
    for where, axis, edge_id, value in _components(alternate):
        if value.kind != "offset":
            continue
        if any(where.startswith(path) for path in alternate.generated):
            continue                   # the image restates its source's claim
        at = f"{prefix}/{where}"
        symmetry = (alternate.symmetry if edge_id is None
                    else (alternate.edges[edge_id].symmetry or alternate.symmetry))
        if symmetry is None:
            out.append(Diagnostic(
                "error", "offset-without-symmetry", at,
                f"{value.source} displaces from the enclosing symmetry's axis, "
                f"and this alternate declares no symmetry: block -- the anchor is "
                f"not an argument and there is nothing for it to be"))
            continue
        about = symmetry.about.get(axis)
        if about is None:
            out.append(Diagnostic(
                "error", "offset-off-axis", at,
                f"{value.source} is written on the {axis!r} axis and the "
                f"symmetry in scope reflects "
                f"{sorted(symmetry.about) or 'no axis'}; a displacement from an "
                f"axis that is not reflected has no image to be the mirror "
                f"of"))
            continue
        if about.kind == "number" and about.number in (0.0, 1.0):
            out.append(Diagnostic(
                "error", "offset-on-a-frame-axis", at,
                f"the symmetry reflects about the frame limit "
                f"{about.source!r}, so one side of {value.source} falls outside "
                f"the frame by construction; offset() anchors on a structural "
                f"CENTRE"))
    # An `overrides:` entry may legitimately sever the pair -- a measured
    # asymmetry is the most information-dense statement in a glyph -- but it
    # must be visible, because the reflection identity F14a asserts is false
    # for that component afterwards.  Warned, never refused, and exempted from
    # F14a BY NAME rather than by silence.
    offsets = {where.split("/")[1] for where, _axis, edge_id, value
               in _components(alternate)
               if value.kind == "offset" and edge_id is None}
    if alternate.symmetry is not None and offsets:
        images = {image for image, source in alternate.symmetry.generates.items()
                  if source in offsets}
        for override in alternate.symmetry.overrides:
            target = override.target
            named = target[len("mirror("):-1] if target.startswith("mirror(") \
                else target
            if target in images or named in offsets:
                out.append(Diagnostic(
                    "warning", "offset-image-overridden",
                    f"{prefix}/symmetry/overrides/{target}",
                    f"{target} re-places the image of an offset() declaration, "
                    f"which severs the pair: p + p' = 2c no longer holds for "
                    f"this component.  Legal and first-class -- a measured "
                    f"asymmetry is a real statement -- but it is exempted from "
                    f"the reflection identity BY NAME, so it says so here"))


# ---------------------------------------------------------------------------
# along, the static half
# ---------------------------------------------------------------------------

def _fixed_points_of(edge, solving: str) -> tuple[list[object], list[str]]:
    """An edge's anchors other than ``solving``, in path order, and their names."""
    keys: list[object] = []
    names: list[str] = []
    if edge.from_node is not None and edge.from_node != solving:
        keys.append(edge.from_node)
        names.append(edge.from_node)
    for index, item in enumerate(edge.through):
        if isinstance(item, NodeRef):
            if item.node == solving:
                continue
            keys.append(item.node)
            names.append(item.node)
        elif isinstance(item, Waypoint):
            keys.append((edge.id, index))
            names.append(f"{edge.id}#{index}")
    if edge.to_node is not None and edge.to_node != solving:
        keys.append(edge.to_node)
        names.append(edge.to_node)
    return keys, names


def _check_along(letter: Character, alternate: Alternate, out: list[Diagnostic]) -> None:
    """The five static rules of ``along``.

    All five are checkable without geometry, which is the point: ``along()`` is
    a stricter head than ``on()``, not a weakened ``on-self-edge`` gate, and a
    reader can tell whether one is legal by reading the edge it names.
    """
    prefix = f"{letter.letter}/{alternate.name}"
    edge_ids = set(alternate.edges)
    for node_id, node in sorted(alternate.nodes.items()):
        axes = [axis for axis in ("h", "v")
                if getattr(node, f"at_{axis}").kind == "along"]
        if not axes:
            continue
        if len(axes) == 2:
            out.append(Diagnostic(
                "error", "along-both-axes", f"{prefix}/nodes/{node_id}/at",
                "a carrier fixes a LINE, not a point: exactly one axis may be "
                "along, and the other must be independently determined"))
            continue
        axis = axes[0]
        at = f"{prefix}/nodes/{node_id}/at/{axis}"
        value = getattr(node, f"at_{axis}")
        form = value.form
        assert isinstance(form, Along)
        if form.edge not in edge_ids:
            out.append(Diagnostic("error", "along-unknown-edge", at,
                                  f"along({form.edge}) names no edge of this "
                                  f"alternate"))
            continue
        edge = alternate.edges[form.edge]
        if node_id not in (edge.from_node, edge.to_node):
            out.append(Diagnostic(
                "error", "along-not-an-endpoint", at,
                f"node {node_id!r} is not an endpoint of {form.edge!r}; a node "
                f"in the middle of an edge is on(e) and says so -- along() is "
                f"the edge CONTINUED past its own end"))
            continue
        if edge.form != "line":
            out.append(Diagnostic(
                "error", "along-needs-a-line", at,
                f"along({form.edge}) names the carrier of a line and "
                f"{form.edge!r} is a {edge.form!r}; an arc has no carrier "
                f"line"))
            continue
        if edge.camber is not None:
            out.append(Diagnostic(
                "error", "along-with-camber", at,
                f"{form.edge!r} carries a camber:, and a cambered line deviates from "
                f"its own chord -- it has no carrier to continue"))
            continue
        _keys, names = _fixed_points_of(edge, node_id)
        cardinal = (edge.angle is not None
                    and edge.angle.kind in ("horizontal", "vertical"))
        if len(names) + (1 if cardinal else 0) < 2:
            out.append(Diagnostic(
                "error", "along-underdetermined", at,
                f"the carrier of {form.edge!r} is determined by {len(names)} "
                f"other fixed point(s) ({names or 'none'}) and needs two -- the "
                f"other endpoint plus a through-node, or the other endpoint "
                f"plus a CARDINAL angle:.  A numeric angle: does not qualify: "
                f"it does not transfer across the anisotropic frame, and "
                f"admitting one here would reintroduce the frozen-angle "
                f"reading through a side door"))


def _springs_incident(alternate: Alternate, edge, node_id: str) -> bool:
    """Whether ``edge`` meets ``node_id`` at all (endpoint or through-node)."""
    if node_id in (edge.from_node, edge.to_node):
        return True
    return any(isinstance(item, NodeRef) and item.node == node_id
               for item in edge.through)


#: v2.3 §4.4 -- the dimensions of ``identity.yaml`` an ``identity:`` citation
#: may name.  One today; §6/C3 is the note that check 2 below is the only thing
#: between a mis-named dimension and a false warrant, and must be re-examined
#: the moment a second one exists.
IDENTITY_DIMENSIONS = ("reaches",)

#: Value kinds that carry no magnitude and so may wear an ``identity:``
#: warrant: a frame token, a metric name, a landmark, a centre.  Everything
#: else -- a number, a ``seed()``, an ``observed()``, a ``tunable()``, a scaled
#: ref, any derived construct -- is refused.  This is rule 3 of §4.4 and it is
#: the whole safety of the construct: without it ``identity:`` is a laundering
#: channel through which any number could stop being counted.
_NUMBER_FREE_KINDS = ("metric", "centre", "landmark")


def _identity_row(corpus: Corpus, letter_name: str, alternate_name: str | None):
    rows = corpus.identity.get(letter_name)
    if not rows:
        return None
    if alternate_name is not None and alternate_name in rows:
        return rows[alternate_name]
    return next(iter(rows.values()), None)


def _check_identity_warrants(corpus: Corpus, letter: Character,
                             out: list[Diagnostic]) -> None:
    """The three checks an ``identity:`` citation faces (v2.3 §4.4).

    F5's five dimensions -- existence, verdict, value, domain, subject -- all
    bind on evidence TAGS and are simply not applicable to a citation that
    names no measure.  These three are ``identity:``'s own, and they are
    strictly more than ``default`` is subject to today: ``default`` is a tag
    with no arguments and is checked for nothing at all.

    An inherited citation resolves against **the inheriting glyph's own**
    identity row, never the source's, because identity is exactly the thing a
    derived glyph may differ in.
    """
    sites: list[tuple[str, str | None, object]] = []
    if letter.construction is not None:
        for override in sorted(letter.construction.overrides.values(),
                               key=lambda o: o.target):
            sites.append((f"{letter.letter}/construction/overrides/"
                          f"{override.target}", None, override))
    for alternate_name, alternate in sorted(letter.alternates.items()):
        prefix = f"{letter.letter}/{alternate_name}"
        if alternate.construction is not None:
            for override in sorted(alternate.construction.overrides.values(),
                                   key=lambda o: o.target):
                sites.append((f"{prefix}/construction/overrides/"
                              f"{override.target}", alternate_name, override))
        if alternate.symmetry is not None:
            for override in alternate.symmetry.overrides:
                sites.append((f"{prefix}/symmetry/overrides/{override.target}",
                              alternate_name, override))
        for use in alternate.uses:
            for override in sorted(use.overrides.values(),
                                   key=lambda o: o.target):
                sites.append((f"{prefix}/use/{use.letter}/{use.device}/"
                              f"overrides/{override.target}", alternate_name,
                              override))
    for where, alternate_name, override in sites:
        dimension = getattr(override, "identity", None)
        if dimension is None:
            continue
        if dimension not in IDENTITY_DIMENSIONS:
            out.append(Diagnostic(
                "error", "identity-dimension-absent", where,
                f"identity: {dimension!r} names no dimension of identity.yaml "
                f"(it carries {list(IDENTITY_DIMENSIONS)})"))
            continue
        row = _identity_row(corpus, letter.letter, alternate_name)
        reach = tuple(getattr(row, dimension, ()) or ()) if row else ()
        if not reach:
            out.append(Diagnostic(
                "error", "identity-dimension-absent", where,
                f"{letter.letter}'s identity row declares no {dimension!r}, so "
                f"there is nothing for this warrant to cite"))
            continue
        for axis, value in sorted(override.placement.items()):
            at = f"{where}/{axis}"
            if value.kind not in _NUMBER_FREE_KINDS:
                out.append(Diagnostic(
                    "error", "identity-warrant-over-a-magnitude", at,
                    f"an identity citation warrants a statement that had no "
                    f"number in it; {value.source or value.kind!r} is a "
                    f"{value.kind!r} value.  Without this rule identity: is a "
                    f"laundering channel: any number could be declared "
                    f"identity and the census would stop counting it (§4.4 "
                    f"rule 3)"))
                continue
            if value.kind == "metric" and value.source not in reach:
                out.append(Diagnostic(
                    "error", "identity-not-in-the-reach", at,
                    f"{value.source!r} is not a metric {letter.letter}'s "
                    f"identity row says its skeleton reaches "
                    f"({list(reach)})"))


def _check_meets(letter: Character, alternate: Alternate, out: list[Diagnostic]
                 ) -> None:
    """The static rules of ``meets:``.

    One block, so one rule set: the rail rules and the departure and
    attachment rules, stated once.  Two refusals are unstatable
    here by construction.  A meeting cannot take back a delegation --
    ``confluence`` is not a kind, ``$junction.confluence`` is not a parameter,
    and every member of every meeting states its own seat.  Two mechanisms
    cannot write one tangent: there is one tangent statement per block, and a
    block is one member's end.

    Every rule below is checkable without geometry.
    """
    prefix = f"{letter.letter}/{alternate.name}"
    edge_ids = set(alternate.edges)
    tangent_graph: dict[str, str] = {}
    seat_graph: dict[str, str] = {}
    for edge_id, edge in sorted(alternate.edges.items()):
      # One block per END, so the rules below run once per block.
      # Every `continue` in the body means "this BLOCK is settled", which is
      # what each of them meant when an edge could state only one.
      for _index, meets in enumerate(edge.meets):
        at = (f"{prefix}/edges/{edge_id}/meets"
              + (f"[{_index}]" if len(edge.meets) > 1 else ""))
        host_id = meets.host_edge

        # --- the band form: it PLACES this edge's ends, so it has its own three
        if meets.band is not None:
            if host_id not in edge_ids:
                out.append(Diagnostic(
                    "error", "meets-band-unknown-edge", at,
                    f"at: band({host_id}, ...) names no edge"))
                continue
            if host_id == edge_id:
                out.append(Diagnostic(
                    "error", "meets-band-self", at,
                    "an edge cannot band onto itself"))
                continue
            if "meets" not in alternate.expanded and (
                    edge.from_node is not None or edge.to_node is not None):
                out.append(Diagnostic(
                    "error", "meets-band-with-endpoints", at,
                    f"{edge_id!r} declares from:/to: and a band, which "
                    f"generates both; the band is the generator OR the ends "
                    f"are authored, never both"))
            if meets.seat != "axis":
                out.append(Diagnostic(
                    "error", "meets-band-seat", at,
                    f"a band places two ends ON the host's axis, so seat: "
                    f"{meets.seat!r} contradicts the form that placed them"))
            if meets.tangent or meets.angle is not None:
                out.append(Diagnostic(
                    "error", "meets-band-with-a-departure", at,
                    f"a band places BOTH of {edge_id!r}'s ends, and a "
                    f"departure is the direction one end takes; there is no "
                    f"end here for it to name"))
            continue

        # --- the node form -------------------------------------------------
        node = alternate.nodes.get(meets.at)
        if node is None:
            out.append(Diagnostic(
                "error", "meets-unknown-node", at,
                f"at: names no node {meets.at!r} of this alternate"))
            continue
        if meets.at not in (edge.from_node, edge.to_node):
            out.append(Diagnostic(
                "error", "meets-not-my-node", at,
                f"{meets.at!r} is not an endpoint of {edge_id!r}; a meeting is "
                f"stated at the end the member meets with, never at a node it "
                f"merely passes through"))
            continue
        # `Alternate.degree()` does NOT count a member seated `along` (such
        # a member roots on another member's centreline, away from the node).  These two rules ask how big the MEETING is, which is the
        # graph degree with the declaring member counted, so it adds itself
        # back.  Without that, an `along` seat at a degree-2 meeting reports
        # "a free end meets nothing" -- true of the node once the member has
        # left it, and the wrong thing to say about the statement that made it
        # leave.
        degree = alternate.degree(meets.at) + (1 if meets.seat == "along"
                                               else 0)
        if degree < 2:
            out.append(Diagnostic(
                "error", "meets-on-a-terminal", at,
                f"{meets.at!r} has degree {degree}: a free end meets nothing, "
                f"so there is no meeting to state"))
            continue
        if host_id is not None:
            if host_id == edge_id:
                out.append(Diagnostic(
                    "error", "meets-host-is-self", at,
                    f"host: names the declaring edge {edge_id!r}; a member "
                    f"cannot meet itself"))
                continue
            host = alternate.edges.get(host_id)
            if host is None or not _springs_incident(alternate, host, meets.at):
                out.append(Diagnostic(
                    "error", "meets-unknown-host", at,
                    f"host: names {host_id!r}, which is not an edge of this "
                    f"alternate meeting {meets.at!r}"))
                continue
        else:
            host = None

        # --- around: WHERE ROUND the host this end sits -------------------
        if meets.around is not None:
            assert host is not None      # the loader requires host: for around:
            if host.form != "ring":
                out.append(Diagnostic(
                    "error", "meets-around-not-a-ring", at,
                    f"host: names {host_id!r}, a {host.form!r}: around: is an "
                    f"angle measured round a CLOSED curve from its own right "
                    f"extreme, and an open form has ends instead"))
                continue
            if node.at_h.kind != "around" or node.at_v.kind != "around":
                out.append(Diagnostic(
                    "error", "meets-around-node-also-placed", at,
                    f"{meets.at!r} carries its own at: ({node.at_h.source} / "
                    f"{node.at_v.source}), and this block states where round "
                    f"{host_id!r} it sits; a node's position is stated once"))
                continue

        # --- the seat ------------------------------------------------------
        if meets.seat == "rail":
            assert host is not None      # the loader requires host: for a rail
            if host.form == "ring":
                out.append(Diagnostic(
                    "error", "meets-rail-on-a-loop", at,
                    f"{host_id!r} is a loop: `on(<loop>)` with a `near:` hint "
                    f"is the construct that puts a node on a closed curve, and "
                    f"a rail of a closed curve has an inner and an outer side "
                    f"that a far endpoint does not choose between"))
                continue
            if meets.tangent or meets.angle is not None:
                out.append(Diagnostic(
                    "error", "meets-rail-with-a-departure", at,
                    f"{edge_id!r} seats on {host_id!r}'s RAIL at {meets.at!r} "
                    f"and states a departure there; a departure is the "
                    f"direction a member takes at a node it stands in, and "
                    f"seat: rail says it does not stand there"))
                continue
            seat_graph[edge_id] = host_id
        elif meets.seat == "along":
            assert host is not None
            if degree < 3:
                out.append(Diagnostic(
                    "error", "meets-along-needs-a-sibling", at,
                    f"{meets.at!r} has degree {degree}: seat: along roots this "
                    f"member on ANOTHER member's centreline away from the "
                    f"node, and a degree-2 meeting is the two members "
                    f"themselves -- rooting one on the other is rooting it on "
                    f"the meeting it just left"))
                continue
            seat_graph[edge_id] = host_id
        elif meets.seat == "inside":
            assert host is not None      # the loader requires host: for it
            if host.role != "tittle" or host.form != "line":
                out.append(Diagnostic(
                    "error", "meets-inside-not-a-tittle", at,
                    f"{host_id!r} is a {host.role!r} {host.form!r}: seat: "
                    f"inside leaves from within a dot, a tittle line whose "
                    f"ink is wider than the stroke that leaves it; a stroke "
                    f"host has rails a member seats on (seat: rail)"))
                continue
            seat_graph[edge_id] = host_id
            # an inside seat states where the member leaves, not a
            # departure: its direction is the host's, by the junction
            continue

        # --- the tangent statement ------------------------------------------
        if not meets.tangent and meets.angle is None:
            continue
        if node.junction == "tee":
            out.append(Diagnostic(
                "error", "meets-departure-on-a-tee", at,
                f"{meets.at!r} is a tee, which asserts an ABUTMENT: the "
                f"members stop against one another rather than continue, "
                f"so one node cannot carry both claims"))
            continue
        if _blend_would_write(alternate, edge, meets.at):
            out.append(Diagnostic(
                "error", "meets-departure-over-a-blend", at,
                f"{meets.at!r} is a degree-2 'tangent' junction joining an "
                f"arc to a line, whose tangent the resolver's own blend "
                f"already writes; two mechanisms may not write one "
                f"direction"))
            continue
        if meets.tangent:
            if edge.form not in ("arc", "s_curve"):
                out.append(Diagnostic(
                    "error", "meets-tangent-not-a-curve", at,
                    f"{edge_id!r} is a {edge.form!r}: a departure is a "
                    f"direction the member's own constructor would "
                    f"otherwise choose, and a line has both endpoints "
                    f"authored and no freedom to give"))
                continue
            tangent_graph[edge_id] = host_id
        else:
            if node.junction != "joint":
                out.append(Diagnostic(
                    "error", "meets-angle-not-a-joint", at,
                    f"{meets.at!r} is a {node.junction!r} junction; an "
                    f"angle: off the member's own cardinal states the "
                    f"direction a member leaves a JOINT in, and a meeting "
                    f"that is not a joint is one the members continue "
                    f"through -- that is tangent:"))
                continue
            if edge.form != "arc":
                out.append(Diagnostic(
                    "error", "meets-angle-not-an-arc", at,
                    f"{edge_id!r} is a {edge.form!r}: an angle: off the "
                    f"member's own cardinal turns the CARDINAL departure an "
                    f"arc's constructor takes at its own endpoint, and only "
                    f"'arc' has one"))
                continue
    _refuse_meets_cycle(tangent_graph, prefix, "meets-tangent-cycle",
                        "the tangent of {node!r} depends on its own geometry "
                        "through {chain}; a cycle in the construction graph "
                        "has no solution", out)
    _refuse_meets_cycle(seat_graph, prefix, "meets-seat-cycle",
                        "the seat of {node!r} is placed by its own host "
                        "through {chain}; two members each seating on the "
                        "other have no solution", out)


def _refuse_meets_cycle(graph: dict[str, str], prefix: str, code: str,
                        text: str, out: list[Diagnostic]) -> None:
    """One cycle walk for both graphs a ``meets:`` block can build."""
    for start in sorted(graph):
        seen = [start]
        node = graph[start]
        while node in graph:
            if node in seen:
                out.append(Diagnostic(
                    "error", code, f"{prefix}/edges/{start}/meets",
                    text.format(node=node, chain=" -> ".join(seen))))
                break
            seen.append(node)
            node = graph[node]


def _check_terminal_tangent(letter: Character, alternate: Alternate,
                            out: list[Diagnostic]) -> None:
    """Where a node may state the direction it is left in.

    The construct exists because a curved edge's END direction is the one
    direction the language derives and never lets an author state: a waypoint
    may carry ``tangent:`` and an endpoint may not, so "the very bottom of the
    tail is tangent to vertical" -- a design sentence, and a population row
    -- had no form.  ``construct_scurve`` and ``construct_arc`` both already
    accept an end tangent; only the door was missing.

    It is deliberately the NARROWEST door that says the sentence.  Five
    refusals, each of them a case where a direction at that node either has no
    unique referent or already has an author:

    * **degree 1 only.**  At a node of degree 2 or more, "the tangent here" does
      not name a member.  Two members meeting is what ``junction:`` is for, and
      the smoothness of that meeting is the junction KIND's claim -- a
      ``tangent:`` beside it would be a second mechanism writing one direction,
      which is the defect ``meets:``'s single tangent statement avoids.
    * **curved edges only.**  A ``line`` has both endpoints authored and no
      freedom to give (the same sentence ``meets-tangent-not-a-curve`` is
      refused with); a ``loop`` and an ``arch`` are closed constructions whose ends the
      form itself fixes.
    * **an ENDPOINT, not a rider.**  A node listed in ``through:`` lies ON the
      edge; its direction is the path's, and pinning it there is a waypoint
      tangent, which the language already has.
    * **not a derived opening.**  ``at: {derive: aperture}`` says the point is
      where the aperture CUTS this edge; the cut decides the direction, and an
      author who knew it would not need the derivation.
    * **not over a blend.**  Belt and braces with the degree rule: the
      resolver's own ``_blend_tangents`` writes an arc's end at a degree-2
      ``tangent`` junction, and two mechanisms may not write one direction.
    """
    prefix = f"{letter.letter}/{alternate.name}"
    for node_id, node in sorted(alternate.nodes.items()):
        if node.tangent is None:
            continue
        at = f"{prefix}/nodes/{node_id}/tangent"
        degree = alternate.degree(node_id)
        if degree != 1:
            out.append(Diagnostic(
                "error", "tangent-not-a-terminal", at,
                f"{node_id!r} has degree {degree}; a terminal tangent states "
                f"the direction of THE member ending here, and only a degree-1 "
                f"terminal has exactly one.  A meeting's smoothness is the "
                f"junction KIND's claim (§5.1)"))
            continue
        if node.junction is not None:
            out.append(Diagnostic(
                "error", "tangent-on-a-junction", at,
                f"{node_id!r} declares junction: {node.junction!r}; §3.1 makes "
                f"a node a junction XOR a terminal, and a terminal tangent is "
                f"a statement about a terminal"))
            continue
        edges = [(edge_id, edge) for edge_id, edge in sorted(alternate.edges.items())
                 if node_id in (edge.from_node, edge.to_node)]
        if len(edges) != 1:
            out.append(Diagnostic(
                "error", "tangent-not-an-endpoint", at,
                f"{node_id!r} is not the endpoint of exactly one edge "
                f"({len(edges)} found); a node a path merely passes THROUGH "
                f"carries its tangent as a waypoint's, which the language "
                f"already states"))
            continue
        edge_id, edge = edges[0]
        if edge.form not in ("arc", "s_curve"):
            out.append(Diagnostic(
                "error", "tangent-not-a-curve", at,
                f"{edge_id!r} is a {edge.form!r}: a terminal tangent is the "
                f"direction a CURVED member's own constructor would otherwise "
                f"derive from its neighbouring chord, and a {edge.form!r} has "
                f"no such freedom to give"))
            continue
        if node.tangent.kind == "onward" and edge.form != "arc":
            out.append(Diagnostic(
                "error", "onward-not-an-arc", at,
                f"{edge_id!r} is a {edge.form!r}: 'onward' runs an ARC's "
                f"quadrant on past its end in the shape of the one before, "
                f"and a {edge.form!r} has no such quadrant"))
            continue
        if node.at_h.kind == "derive" or node.at_v.kind == "derive":
            out.append(Diagnostic(
                "error", "tangent-on-a-derived-opening", at,
                f"{node_id!r} is placed at: {{derive: ...}}, so this end is "
                f"where the aperture CUTS the edge (§3.3) and the cut decides "
                f"the direction; an author who knew it would not derive it"))
            continue
        if _blend_would_write(alternate, edge, node_id):
            out.append(Diagnostic(
                "error", "tangent-over-a-blend", at,
                f"{node_id!r} is a degree-2 'tangent' junction joining an arc "
                f"to a line, whose direction the resolver's own blend already "
                f"writes; two mechanisms may not write one direction"))


def _blend_would_write(alternate: Alternate, edge, node_id: str) -> bool:
    """Whether ``_blend_tangents`` already writes this member's tangent here.

    Mirrors the resolver's own predicate: a degree-2 ``tangent`` node whose two
    members are one ``arc`` and one ``line``.  Kept as a static reading of the
    same three facts, so the refusal is reportable before any curve is built.
    """
    node = alternate.nodes.get(node_id)
    if node is None or node.junction != "tangent" or alternate.degree(node_id) != 2:
        return False
    if edge.form != "arc":
        return False
    partners = [other for other_id, other in sorted(alternate.edges.items())
                if other_id != edge.id and node_id in (other.from_node,
                                                       other.to_node)]
    return len(partners) == 1 and partners[0].form == "line"


def check_v2(corpus: Corpus) -> tuple[Diagnostic, ...]:
    """Every static v2 rule over a whole corpus."""
    out: list[Diagnostic] = []
    for _, letter in sorted(corpus.characters.items()):
        _check_construction(corpus, letter, out)
        for alternate_name, alternate in sorted(letter.alternates.items()):
            if alternate.construction is not None:
                _check_construction(
                    corpus, letter, out, alternate.construction,
                    f"{letter.letter}/{alternate_name}/construction")
        _check_asserts(letter, out)
        _check_identity_warrants(corpus, letter, out)
        _check_device_exports(letter, out)
        for _, alternate in sorted(letter.alternates.items()):
            _check_references(letter, alternate, out)
            _check_symmetry(letter, alternate, out)
            _check_offset(letter, alternate, out)
            _check_along(letter, alternate, out)
            _check_meets(letter, alternate, out)
            _check_terminal_tangent(letter, alternate, out)
            _check_taper(letter, alternate, out)
            _check_wellposedness(letter, alternate, out)
            _check_derivations(letter, alternate, out)
            _check_devices(corpus, letter, alternate, out)
    return tuple(out)


def terminal_policy_conflicts(corpus: Corpus, genome: Genome
                              ) -> tuple[Diagnostic, ...]:
    """Where a genome's terminal policy contradicts an authored plane.

    An authored ``finish: {plane: ...}`` is a claim that the plane is
    **structure** -- the population reads it the same on every face -- and the
    resolver takes it.  A genome that ALSO names a plane for the anatomy role
    of the stroke ending there is saying the plane is its own to choose, and
    the two statements cannot both be true.  The corpus wins, because a
    structural claim is not a style lever; the divergence is REPORTED so that
    a genome whose house rule has been quietly overruled is visible instead of
    silent.

    It is report-only: a genome answers such a contradiction by overriding
    the role back to ``auto`` in its own ``terminal_roles``.

    ``$terminal.angle`` is NOT a conflict: the angle is the genuine style dial
    and applies on top of whichever plane, authored or chosen.
    """
    from phene_type.schema.validate import effective_alternates

    out: list[Diagnostic] = []
    chosen = effective_alternates(corpus, genome)
    for name, letter in sorted(corpus.characters.items()):
        alternate = letter.alternates.get(chosen.get(name, letter.default))
        if alternate is None:
            continue
        for node_id, spec in sorted(alternate.terminals.items()):
            finish = spec.finish
            if finish is None or finish.reference == "auto":
                continue
            for edge_id, edge in sorted(alternate.edges.items()):
                if node_id not in (edge.from_node, edge.to_node):
                    continue
                reference = _role_shear_reference(genome, edge.role)
                if reference in (None, "auto"):
                    continue
                if reference == finish.reference:
                    # the genome states the plane the corpus authors
                    # (`cross-stroke` is `perpendicular`): nothing to override
                    continue
                out.append(Diagnostic(
                    "warning", "terminal-policy-over-structure",
                    f"{name}/terminals/{node_id}",
                    f"this end's plane is authored {finish.source} -- a claim "
                    f"that the plane is structure -- and genome "
                    f"{genome.name!r} sets shear_reference: {reference!r} for "
                    f"role {edge.role!r}; the corpus wins and the genome's "
                    f"word does not reach this end"))
    return tuple(out)


def _role_shear_reference(genome: Genome, role: str) -> str | None:
    """The plane this genome's policy would name for one anatomy role."""
    block = dict(genome.roles.get("terminal", {}))
    overlay = genome.terminal_roles.get(role, {}) if genome.terminal_roles else {}
    block.update(overlay)
    value = block.get("shear_reference")
    return None if value is None else str(value)


def check_v2_genome(corpus: Corpus, genome: Genome) -> tuple[Diagnostic, ...]:
    """The genome-dependent v2 rules: alternate pinning.

    §14.4 rewords this, unchanged in substance: the validator warns when a
    construction's pinned source alternate differs from the source letter's
    **tag-selected** alternate.  The pin holds either way -- a derivation is
    from a *form* -- and the warning is how the divergence is seen.
    """
    from phene_type.schema.validate import effective_alternates

    out: list[Diagnostic] = []
    chosen = effective_alternates(corpus, genome)
    for name, letter in sorted(corpus.characters.items()):
        construction = letter.construction
        if construction is None:
            continue
        selected = chosen.get(construction.from_letter)
        if selected is not None and selected != construction.from_alternate:
            out.append(Diagnostic(
                "warning", "construction-alternate-pinning",
                f"{name}/construction",
                f"this glyph is derived from "
                f"{construction.from_letter}/{construction.from_alternate}, but "
                f"genome {genome.name!r} selects "
                f"{construction.from_letter}/{selected}; the derivation is from "
                f"a *form*, so the pin holds and the two are now different "
                f"letters"))
    out.extend(terminal_policy_conflicts(corpus, genome))
    return tuple(out)


def unimplemented_constructs(letter: Character, alternate: Alternate
                             ) -> tuple[tuple[str, int, str], ...]:
    """Every v2 construct in one alternate whose migration batch has not landed.

    Returns ``(construct, batch, where)`` triples.  The resolver raises on the
    first of them: a half-resolved construct is worse than an error.
    """
    found: list[tuple[str, int, str]] = []
    for where, value in walk_placements(alternate):
        if value.kind in V2_BATCH and V2_BATCH[value.kind] > LANDED_BATCH:
            found.append((value.source or value.kind, V2_BATCH[value.kind], where))
    for name in ("landmarks", "symmetry", "relations"):
        block = getattr(alternate, name)
        if block and BLOCK_BATCH[name] > LANDED_BATCH:
            found.append((f"{name}:", BLOCK_BATCH[name], name))
    if alternate.uses and BLOCK_BATCH["use"] > LANDED_BATCH:
        found.append(("use:", BLOCK_BATCH["use"], "use"))
    for edge_id, edge in sorted(alternate.edges.items()):
        for field, block in (("meets", edge.meets or None), ("same", edge.same),
                             ("symmetry", edge.symmetry), ("angle", edge.angle)):
            if block is None:
                continue
            if field in alternate.expanded:
                continue
            batch = 1 if field == "angle" else BLOCK_BATCH[field]
            if batch > LANDED_BATCH:
                found.append((f"{field}:", batch, f"edges/{edge_id}/{field}"))
    return tuple(sorted(found, key=lambda item: (item[1], item[2])))
