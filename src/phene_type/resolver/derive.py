"""Stage 4.5 -- the ``on()`` / ``solve`` / ``level()`` constraint pass.

§3.1 puts a resolver stage between placement resolution (stage 4) and
centerline construction (stage 5):

1. build the dependency graph -- node DOF -> (edge geometry it needs,
   constraints naming it); cycles are an error;
2. construct the **independent** edges and solve the dependent DOFs (a line in
   closed form, a curve by root-finding along the constructed centerline);
3. construct the dependent edges.

This module owns steps 1 and 2 and the geometric half of well-posedness
(§2.0 item 13: uniqueness of curve intersections and numeric solvability;
the static half -- ``solve-without-constraint``, ``constraint-without-solve-
target``, ``on-self-edge``, declared-graph cycles -- already runs at load in
:mod:`phene_type.schema.validate_constructs`).  The resolver owns step 3, because it
already knows how to build an edge.

The constraint kinds:

``on``
    one axis of a node is solved from an edge's constructed geometry: the
    intersection of the *other* axis's iso-line with the curve.  The edge is
    built from its **independent** anchors -- every anchor that is itself
    ``on()`` this edge is left out, which is what makes a's three stem-riders
    solvable at once instead of a three-way cycle.
``on`` (both axes)
    the node is the projection of the ``near:`` hint onto the edge.  Where the
    node is a through-node of a ``loop`` or an ``arch`` -- every such node in
    the corpus -- the projection is the one the resolver already performs at
    the attachment stage, *after* the ink-inset fixed point, so the construct
    states where the node lands without changing when it is computed
    (SPEC §3.2: "declared positions are ordering and locating hints").
``angle`` + ``solve``
    an edge's declared centreline direction plus one fully placed endpoint
    determines one open DOF of the other endpoint.  An angle fixes a
    direction, not a length, so two open DOFs on one angled
    edge is an error, not a solve.
``level``
    the v of a named node or waypoint, by reference.
``onward``
    one coordinate of a ``tangent: onward`` end, from the quadrant it is cut
    from (DESCRIPTION-SPEC §3.1); claimed here, written at construction.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Iterator, Mapping, Sequence

from phene_type.model.description import Edge, NodeRef, Alternate, Waypoint
from phene_type.model.errors import Diagnostic
from phene_type.model.placement_constructs import (
    Along,
    AroundRing,
    DERIVED_KINDS,
    LATE_DERIVED_KINDS,
    LevelRef,
    NearHint,
    OnEdge,
)
from phene_type.resolver.geometry import cubic_point, distance, nearest_on_cubics

__all__ = [
    "ATTACHING_FORMS",
    "CARRIER_TOLERANCE",
    "Constraint",
    "Key",
    "carrier_keys",
    "collect",
    "iso_roots",
    "order",
    "relation_dofs",
    "waypoint_keys",
]

#: A third carrier point may sit this far off the line
#: through the first two, as a fraction of the span -- the SAME constant and
#: the same computation the static collinearity check uses
#: (``validate.COLLINEAR_TOLERANCE``), duplicated here only because the
#: resolver does not import the schema's validator at module scope.
CARRIER_TOLERANCE = 0.02

#: A solvable anchor: a node id, or ``(edge id, through index)`` for a waypoint.
Key = object
#: ``(key, "h" | "v")`` -- one degree of freedom.
Dof = tuple

#: Forms whose through-nodes **attach** rather than constrain (SPEC §3.2): the
#: declared position is a locating hint and the resolver projects it onto the
#: constructed curve at its own stage, after the inset fixed point.
ATTACHING_FORMS = ("arch", "ring")
#: Root-finding: samples per cubic for bracketing, then bisections per bracket.
#: 200 bisections of a unit interval reach double precision long before the
#: last one, so the solved coordinate agrees with a closed form to ~1e-12.
_SAMPLES = 64
_BISECTIONS = 200


@dataclass(frozen=True)
class Constraint:
    """One constraint, its target DOFs and the DOFs it must read first."""

    kind: str                      # "on" | "on-both" | "around" | "angle" | "level" | "onward"
    dofs: tuple                    # the DOFs this constraint determines
    needs: tuple                   # DOFs that must be solved before it runs
    where: str
    source: str
    edge: str | None = None
    near: NearHint | None = None
    #: keys left out of ``edge``'s construction (every anchor solved *on* it).
    exclude: frozenset = frozenset()
    #: True when the projection is deferred to the attachment stage.
    deferred: bool = False
    #: The declared ring angle of a ``kind="around"`` constraint, as the
    #: parsed ``dof()`` -- the genome's delta folds in at resolve.
    around: object | None = None


# ---------------------------------------------------------------------------
# collection
# ---------------------------------------------------------------------------

def waypoint_keys(alternate: Alternate) -> dict[str, Key]:
    """``id:``-carrying waypoints, by id -- ``level()``/``mirror()`` targets."""
    out: dict[str, Key] = {}
    for edge_id, edge in sorted(alternate.edges.items()):
        for index, item in enumerate(edge.through):
            if isinstance(item, Waypoint) and item.id is not None:
                out[item.id] = (edge_id, index)
    return out


def anchor_keys(edge: Edge) -> list[Key]:
    """Every anchor an edge's construction reads, in path order."""
    keys: list[Key] = []
    if edge.from_node is not None:
        keys.append(edge.from_node)
    for index, item in enumerate(edge.through):
        if isinstance(item, NodeRef):
            keys.append(item.node)
        elif isinstance(item, Waypoint):
            keys.append((edge.id, index))
    if edge.to_node is not None:
        keys.append(edge.to_node)
    return keys


def carrier_keys(edge: Edge, solving: Key) -> list[Key]:
    """``e``'s fixed points other than ``solving``, NEAREST FIRST.

    The ordering is **normative, not incidental**: the two arithmetically
    identical parameterizations of a
    carrier are not identical in floating point::

        P0 = crotch, P1 = ne :  0.5 + (-0.35 - 0.0)*(1.0 - 0.5)/(1.0 - 0.0)
                                = 0.325               0x1.4cccccccccccdp-2
        P0 = ne, P1 = crotch :  1.0 + (-0.35 - 1.0)*(0.5 - 1.0)/(0.0 - 1.0)
                                = 0.32499999999999996 0x1.4ccccccccccccp-2

    The first equals y's authored literal bit-for-bit; the second is one ULP
    below.  Byte identity is a claim about bits, so the ordering that
    reproduces them is written down and pinned by a test
    rather than left to whichever way ``anchor_keys`` happens to walk.

    ``solving`` is an endpoint (rule 1), so "nearest in path order" is simply
    "the remaining points in path order" when it is the head and "reversed"
    when it is the tail; the distance form below says that once instead of
    branching, and is correct for either.
    """
    keys = anchor_keys(edge)
    if solving not in keys:
        return [key for key in keys if key != solving]
    origin = keys.index(solving)
    rest = [(abs(index - origin), index, key)
            for index, key in enumerate(keys) if key != solving]
    rest.sort()
    return [key for _distance, _index, key in rest]


def _is_through(edge: Edge, key: Key) -> bool:
    return any(isinstance(item, NodeRef) and item.node == key
               for item in edge.through)


def _placements(alternate: Alternate) -> Iterator[tuple[Key, str, str, object]]:
    """``(key, axis, where, placement)`` for every node and waypoint component."""
    for node_id, node in sorted(alternate.nodes.items()):
        yield node_id, "h", f"nodes/{node_id}/at/h", node.at_h
        yield node_id, "v", f"nodes/{node_id}/at/v", node.at_v
    for edge_id, edge in sorted(alternate.edges.items()):
        for index, item in enumerate(edge.through):
            if not isinstance(item, Waypoint):
                continue
            base = f"edges/{edge_id}/through[{index}]"
            yield (edge_id, index), "h", f"{base}/h", item.h
            yield (edge_id, index), "v", f"{base}/v", item.v


def relation_dofs(alternate: Alternate) -> dict[Dof, object]:
    """DOFs a ``relations:`` entry owns, not stage 4.5 (§4.1).

    A relation "may *solve* at most the DOFs explicitly marked ``solve`` in the
    elements it names", and it solves them in the **ink** fixed point of stage
    5, not in the constraint pass: the quantity it states is a ratio of
    rendered extents, which no amount of placement algebra can reach.  So
    those DOFs are the relation's, and stage 4.5 neither orders them nor
    reports them as solves nothing determines.
    """
    out: dict[Dof, object] = {}
    for relation in alternate.relations:
        edge = alternate.edges.get(relation.of)
        if edge is None:
            continue
        anchors = set(anchor_keys(edge))
        for key, axis, _where, value in _placements(alternate):
            if key in anchors and value.kind == "solve":
                out[(key, axis)] = relation
    return out


def derived_dofs(alternate: Alternate) -> dict[Dof, tuple[str, object]]:
    """Every DOF the constraint pass owns, with its ``where`` and placement."""
    relations = relation_dofs(alternate)
    out: dict[Dof, tuple[str, object]] = {}
    for key, axis, where, value in _placements(alternate):
        if (value.kind in DERIVED_KINDS
                and value.kind not in LATE_DERIVED_KINDS
                and (key, axis) not in relations):
            out[(key, axis)] = (where, value)
    return out


def collect(alternate: Alternate, *, prefix: str = "") -> tuple[tuple[Constraint, ...],
                                                            tuple[Diagnostic, ...]]:
    """Every constraint of one alternate, plus the well-posedness diagnostics.

    "Exactly one constraint per solved DOF, and no constraint without a solve
    target" (§2.5) is checked here over the *whole* set: the static
    half in :mod:`phene_type.schema.validate_constructs` sees one node at a time and
    cannot see a DOF two constraints both claim.
    """
    diagnostics: list[Diagnostic] = []
    constraints: list[Constraint] = []
    owned = derived_dofs(alternate)
    ids = waypoint_keys(alternate)

    def at(where: str) -> str:
        return f"{prefix}{where}" if prefix else where

    # Which keys each edge must leave out of its own construction: every anchor
    # whose position that edge is being asked to determine (§3.1 step 2).
    dependents: dict[str, set[Key]] = {}
    for (key, _axis), (_where, value) in sorted(owned.items(), key=lambda kv: repr(kv[0])):
        if value.kind == "on":
            form = value.form
            assert isinstance(form, OnEdge)
            dependents.setdefault(form.edge, set()).add(key)

    # --- angle: on a line edge determines one open DOF of one endpoint -------
    for edge_id, edge in sorted(alternate.edges.items()):
        if edge.angle is None:
            continue
        where = at(f"edges/{edge_id}/angle")
        opens = [(node_id, axis)
                 for node_id in (edge.from_node, edge.to_node)
                 if node_id is not None and node_id in alternate.nodes
                 for axis in ("h", "v")
                 if getattr(alternate.nodes[node_id], f"at_{axis}").kind == "solve"]
        if not opens:
            continue                   # the static rule already reports this
        if len(opens) > 1:
            diagnostics.append(Diagnostic(
                "error", "angle-under-determines", where,
                f"an angle fixes a direction, not a length: "
                f"{edge_id!r} carries {len(opens)} open degrees of freedom "
                f"({sorted(f'{n}.{a}' for n, a in opens)}) and can determine "
                f"only one"))
            continue
        node_id, axis = opens[0]
        other = edge.to_node if node_id == edge.from_node else edge.from_node
        needs = ((node_id, "v" if axis == "h" else "h"),)
        if other is not None:
            needs += ((other, "h"), (other, "v"))
        constraints.append(Constraint(
            kind="angle", dofs=((node_id, axis),), needs=needs,
            where=at(f"nodes/{node_id}/at/{axis}"), source=str(edge.angle),
            edge=edge_id))

    # --- along(): the CARRIER of an edge, not its geometry -------------------
    #
    # The whole trick of the construct.  `carrier(e)`
    # is a distinct graph vertex from `geometry(e)`: it depends on e's fixed
    # points OTHER than the solving node, so `tail.end -> carrier(up) ->
    # {crotch, ne}` is acyclic while `tail.end -> geometry(up) -> tail.end` is
    # not.  The existing cycle detector then keeps working unchanged on the
    # graph it is given -- and it still catches the genuinely circular case (a
    # through-node that is itself on() the same edge), which a naive
    # reuse-`geometry(e)` implementation reports backwards: a false cycle for
    # y and no cycle at all for the real one.
    for key, axis, where, value in _placements(alternate):
        if value.kind != "along":
            continue
        form = value.form
        assert isinstance(form, Along)
        edge = alternate.edges.get(form.edge)
        if edge is None:
            continue                   # the static rule already reports this
        other_axis = "v" if axis == "h" else "h"
        needs: list[Dof] = [(key, other_axis)]
        for point in carrier_keys(edge, key):
            for point_axis in ("h", "v"):
                if (point, point_axis) in owned:
                    needs.append((point, point_axis))
        constraints.append(Constraint(
            kind="along", dofs=((key, axis),), needs=tuple(needs),
            where=at(where), source=value.source, edge=form.edge))

    # --- around(): where round a ring host one end sits ----------------------
    #
    # Both axes at once, like `on-both`, because a point on a ring is ONE
    # degree of freedom and the pair is that one answer written twice.  It
    # needs nothing: a ring's geometry is its BOX, not its anchors
    # (`_edge_needs` says so for every ring), and the angle is measured in
    # that box's own normalised frame -- which is what keeps the derivation
    # acyclic where the host lists this very node in its `through:`.
    seen_around: set[Key] = set()
    for key, axis, where, value in _placements(alternate):
        if value.kind != "around":
            continue
        if key in seen_around:
            continue
        seen_around.add(key)
        form = value.form
        if form is None:
            continue                   # the static rule reports the unplaced node
        assert isinstance(form, AroundRing)
        if form.host not in alternate.edges:
            continue                   # the static rule already reports this
        constraints.append(Constraint(
            kind="around", dofs=((key, "h"), (key, "v")), needs=(),
            where=at(where.rsplit("/", 1)[0]), source=value.source,
            edge=form.host, around=form.angle))

    # --- an onward end's solved coordinate (§3.1) ----------------------------
    #
    # The quadrant the end is cut from, continued with the previous
    # quadrant's own semi-axes, determines one coordinate from the other.
    # The quadrant exists only once the arc's anchors are inset, so the
    # answer is written at construction (`resolve._onward_solved_ends`);
    # here the DOF is claimed and given its neighbouring anchor's coordinate
    # until then.
    for node_id, node in sorted(alternate.nodes.items()):
        if node.tangent is None or node.tangent.kind != "onward":
            continue
        opens = [axis for axis in ("h", "v")
                 if getattr(node, f"at_{axis}").kind == "solve"]
        if len(opens) != 1:
            continue                   # the static rule already reports this
        axis = opens[0]
        edge_id = next((eid for eid, edge in sorted(alternate.edges.items())
                        if node_id in (edge.from_node, edge.to_node)), None)
        if edge_id is None:
            continue
        keys = anchor_keys(alternate.edges[edge_id])
        neighbour = keys[1] if keys[0] == node_id else keys[-2]
        needs: tuple = ((node_id, "v" if axis == "h" else "h"),)
        if (neighbour, axis) in owned:
            needs += ((neighbour, axis),)
        constraints.append(Constraint(
            kind="onward", dofs=((node_id, axis),), needs=needs,
            where=at(f"nodes/{node_id}/at/{axis}"), source="tangent: onward",
            edge=edge_id, deferred=True))

    # --- on() and level() ----------------------------------------------------
    seen_both: set[Key] = set()
    for key, axis, where, value in _placements(alternate):
        if value.kind not in ("on", "level"):
            continue
        other_axis = "v" if axis == "h" else "h"
        if value.kind == "on":
            form = value.form
            assert isinstance(form, OnEdge)
            edge = alternate.edges.get(form.edge)
            if edge is None:
                continue               # the static rule already reports this
            twin = _paired_axis(alternate, key, axis)
            both = (twin is not None and twin.kind == "on" and twin.form == form)
            if both:
                if key in seen_both:
                    continue
                seen_both.add(key)
                deferred = (edge.form in ATTACHING_FORMS and _is_through(edge, key))
                if form.near is None:
                    diagnostics.append(Diagnostic(
                        "error", "on-both-axes-without-hint", at(where),
                        f"{value.source} places both axes, which is the "
                        f"projection of a hint onto {form.edge!r}; state the "
                        f"hint with near: (§2.4)"))
                    continue
                needs = () if deferred else _edge_needs(edge, dependents, owned)
                constraints.append(Constraint(
                    kind="on-both", dofs=((key, "h"), (key, "v")), needs=needs,
                    where=at(where.rsplit("/", 1)[0]), source=value.source,
                    edge=form.edge, near=form.near,
                    exclude=frozenset(dependents.get(form.edge, ())),
                    deferred=deferred))
                continue
            needs = _edge_needs(edge, dependents, owned) + ((key, other_axis),)
            constraints.append(Constraint(
                kind="on", dofs=((key, axis),), needs=needs, where=at(where),
                source=value.source, edge=form.edge, near=form.near,
                exclude=frozenset(dependents.get(form.edge, ()))))
        else:
            form = value.form
            assert isinstance(form, LevelRef)
            target = form.node if form.node in alternate.nodes else ids.get(form.node)
            if target is None:
                continue               # the static rule already reports this
            constraints.append(Constraint(
                kind="level", dofs=((key, axis),), needs=((target, "v"),),
                where=at(where), source=value.source))

    # --- well-posedness: exactly one constraint per solved DOF ---------------
    claims: dict[Dof, list[Constraint]] = {}
    for constraint in constraints:
        for dof in constraint.dofs:
            claims.setdefault(dof, []).append(constraint)
    for dof, owners in sorted(claims.items(), key=lambda item: repr(item[0])):
        if len(owners) > 1:
            key, axis = dof
            diagnostics.append(Diagnostic(
                "error", "over-constrained-dof", owners[0].where,
                f"{_name(key)}.{axis} is determined by {len(owners)} constraints "
                f"({', '.join(sorted(c.source for c in owners))}); §2.5 admits "
                f"exactly one constraint per solved DOF -- a second statement "
                f"of the same fact belongs in asserts:"))
    for dof, (where, value) in sorted(owned.items(), key=lambda kv: repr(kv[0])):
        if dof not in claims:
            key, axis = dof
            diagnostics.append(Diagnostic(
                "error", "solve-without-constraint", at(where),
                f"{value.source} on {_name(key)}.{axis} is determined by nothing; "
                f"a solve is legal only where a constraint determines it "
                f"uniquely (§2.5)"))
    return tuple(constraints), tuple(diagnostics)


def _paired_axis(alternate: Alternate, key: Key, axis: str):
    other = "v" if axis == "h" else "h"
    if isinstance(key, str):
        node = alternate.nodes.get(key)
        return None if node is None else getattr(node, f"at_{other}")
    edge_id, index = key
    edge = alternate.edges.get(edge_id)
    if edge is None or index >= len(edge.through):
        return None
    item = edge.through[index]
    return getattr(item, other) if isinstance(item, Waypoint) else None


def _edge_needs(edge: Edge, dependents: Mapping[str, set[Key]],
                owned: Mapping[Dof, object]) -> tuple:
    """The DOFs an edge's independent construction reads."""
    if edge.form == "ring":
        return ()                      # a loop's geometry is its box, not anchors
    excluded = dependents.get(edge.id, set())
    needs: list[Dof] = []
    for key in anchor_keys(edge):
        if key in excluded:
            continue
        for axis in ("h", "v"):
            if (key, axis) in owned:
                needs.append((key, axis))
    return tuple(needs)


def _name(key: Key) -> str:
    return key if isinstance(key, str) else f"{key[0]}#{key[1]}"


# ---------------------------------------------------------------------------
# ordering
# ---------------------------------------------------------------------------

def order(constraints: Sequence[Constraint], owned: Mapping[Dof, object],
          *, prefix: str = "") -> tuple[list[Constraint], tuple[Diagnostic, ...]]:
    """Topological order of the constraint graph; a cycle is a named error."""
    pending = list(constraints)
    emitted: set[Dof] = set()
    out: list[Constraint] = []
    while pending:
        ready = [c for c in pending
                 if all(need not in owned or need in emitted for need in c.needs)]
        if not ready:
            names = sorted(f"{_name(k)}.{a}"
                           for c in pending for k, a in c.dofs)
            where = sorted(c.where for c in pending)[0]
            return out, (Diagnostic(
                "error", "derivation-cycle", where,
                f"the derivations of {', '.join(names)} depend on each other; a "
                f"cycle in the constraint graph has no solution and is an error "
                f"(§3.1 step 1)"),)
        ready.sort(key=lambda c: (c.where, c.source))
        for constraint in ready:
            out.append(constraint)
            emitted.update(constraint.dofs)
        chosen = {id(c) for c in ready}
        pending = [c for c in pending if id(c) not in chosen]
    return out, ()


# ---------------------------------------------------------------------------
# geometry
# ---------------------------------------------------------------------------

def iso_roots(cubics: Sequence[tuple], axis: int, target: float,
              tolerance: float = 1e-9) -> list[tuple[float, tuple[float, float]]]:
    """Every point of a path whose ``axis`` coordinate equals ``target``.

    Returned as ``(path parameter, point)``, in path order, duplicates within
    ``tolerance`` merged.  This is the "1-D root find along the constructed
    centerline" of §3.1 step 2; for a straight run it is exact to double
    precision, which is what makes a migrated tee reproduce its authored
    coordinate rather than merely approximate it.
    """
    count = len(cubics)
    roots: list[tuple[float, tuple[float, float]]] = []

    def value(index: int, t: float) -> float:
        return cubic_point(cubics[index], t)[axis] - target

    for index in range(count):
        previous_t = 0.0
        previous = value(index, 0.0)
        if index == 0 and abs(previous) <= tolerance:
            roots.append((0.0, cubic_point(cubics[0], 0.0)))
        for step in range(1, _SAMPLES + 1):
            t = step / _SAMPLES
            current = value(index, t)
            if abs(current) <= tolerance:
                roots.append(((index + t) / count, cubic_point(cubics[index], t)))
            elif previous * current < 0.0:
                low, high = previous_t, t
                for _ in range(_BISECTIONS):
                    middle = 0.5 * (low + high)
                    if value(index, low) * value(index, middle) <= 0.0:
                        high = middle
                    else:
                        low = middle
                    if high - low < 1e-15:
                        break
                middle = 0.5 * (low + high)
                roots.append(((index + middle) / count,
                              cubic_point(cubics[index], middle)))
            previous_t, previous = t, current
    merged: list[tuple[float, tuple[float, float]]] = []
    for parameter, point in roots:
        if merged and distance(merged[-1][1], point) <= 1e-6:
            continue
        merged.append((parameter, point))
    return merged


def hint_point(near: NearHint, *, to_font: Callable[[float, float], tuple],
               cubics: Sequence[tuple]) -> tuple[float, float]:
    """The point a ``near:`` hint names, in font units.

    A coarse pair is that description-frame position.  A compass word names the
    corresponding extreme of the edge's own bounding box -- an ordering and
    locating device, never geometry (§2.4), and the projection makes it land on
    the curve either way.
    """
    if near.compass is None:
        assert near.h is not None and near.v is not None
        return to_font(near.h, near.v)
    xs = [point[0] for cubic in cubics for point in cubic]
    ys = [point[1] for cubic in cubics for point in cubic]
    left, right, bottom, top = min(xs), max(xs), min(ys), max(ys)
    word = near.compass
    x = (left if "left" in word else right if "right" in word
         else 0.5 * (left + right))
    y = (top if "top" in word else bottom if "bottom" in word
         else 0.5 * (bottom + top))
    return (x, y)


def project(point: tuple[float, float], cubics: Sequence[tuple]
            ) -> tuple[float, float]:
    """The point of a path nearest ``point`` (§2.4's both-axes form)."""
    index, t, _gap = nearest_on_cubics(cubics, point)
    return cubic_point(cubics[index], t)


def direction_of(angle) -> tuple[float, float] | None:
    """Unit centreline direction of an ``angle:``, in font units (§3.2)."""
    if angle.kind == "horizontal":
        return (1.0, 0.0)
    if angle.kind == "vertical":
        return (0.0, 1.0)
    if angle.degrees is None:
        return None
    radians = math.radians(angle.degrees)
    return (math.cos(radians), math.sin(radians))
