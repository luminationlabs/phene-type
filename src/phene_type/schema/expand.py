"""Description-expansion generators.

A generator writes graph the author did not: ``meets:``'s band form makes the
two branch nodes a bowl springs from, ``symmetry: generates:`` makes the
second half of a symmetric letter, ``construction:`` makes a whole alternate
out of another letter's.  §4.4 is explicit about when that has
to happen -- "before validation and stage 4.5" -- so expansion runs at **load
time**, and every later stage sees an ordinary graph: degree and junction
validation, the linter, the constraint pass and the resolver all read the
expanded alternate and none of them knows a generator was involved.

``symmetry:`` generates the second half of a symmetric letter from the first.
It maps **declarations, not resolved coordinates**: a
generated ``on(down)`` becomes ``on(up)`` through the block's own ``maps:``
and enters stage 4.5 as an ordinary constraint, so a generated half is solved
exactly like an authored one.  Numbers reflect numerically about a
**structural** centre -- ``centre`` or a frame limit, never a genome-dependent
quantity -- which is what makes the generated half
inflection-independent under every genome.  Anything whose reflection would
need arithmetic the language does not have (a ``$role.param``, a step, a
scaled ref) is refused on a reflected axis: that waypoint is either
``unpaired:`` or it is an ``overrides:`` entry, and both of those say
something true.

``meets: {at: band(<host>, inset: <v>)}`` on an edge with no ``from``/``to``
generates two ``branch`` nodes ``<edge>.top`` and ``<edge>.foot`` at
``{h: on(<host>), v: 1 - inset}`` and ``{h: on(<host>), v: inset}``, makes them
the host edge's endpoints, and inserts them into the host edge's ``through``
list.  The arithmetic is internal to the construct -- the complement rides
in
:class:`~phene_type.model.placement_constructs.AttachBand`, which the corpus cannot
spell.

The insertion *position* matters, because a ``through`` list is walked in path
order and the splitter cuts in that order.  The rule: the generated pair is
merged into the host's existing ``through`` entries by the ``v`` each one
declares, oriented by the host edge's own direction, and any entry whose ``v``
is not a plain number keeps its place ahead of them.  On the corpus this puts
a's spur below its bowl attachments, which is where the stem meets them.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Mapping, Sequence

from phene_type.model.constructs import (
    Construction,
    DeviceUse,
    Finish,
    Meets,
    MeetsBand,
    Mirrored,
    SAME_ANCHORS,
    Same,
    Stack,
    Symmetry,
    Taper,
    TerminalSpec,
)
from phene_type.model.description import (
    Box,
    CounterSpec,
    Edge,
    Node,
    NodeRef,
    Alternate,
    Waypoint,
)
from phene_type.model.errors import SchemaError
from phene_type.model.placement import DIRECTION_WORDS, PlacementValue
from phene_type.model.placement_constructs import (
    Along,
    Angle,
    AroundRing,
    AttachBand,
    Camber,
    InkInset,
    InkValue,
    LandmarkRef,
    LevelRef,
    MirrorRef,
    NearHint,
    Offset,
    OnEdge,
    StepOffset,
    TOWARD_FLIP,
    TittleStack,
    Tunable,
    reflect_about,
    reflected_source,
)

__all__ = ["TRANSFORMED_FIELDS", "TRANSFORM_IDS", "expand_corpus",
           "expand_alternate", "reflect_settable", "transform_alternate"]


def _on(edge_id: str) -> PlacementValue:
    return PlacementValue("on", form=OnEdge(edge_id), source=f"on({edge_id})",
                          domain="derived")


def _band(band: PlacementValue, *, complement: bool) -> PlacementValue:
    source = f"1 - {band.source}" if complement else band.source
    # The band is an inset ALONG the host's axis, so the node it places
    # is a centreline position; the `1 - band` that makes it one stays inside
    # the construct (§4.4).
    return PlacementValue("attach_band", form=AttachBand(band, complement),
                          source=source, evidence=tuple(band.evidence),
                          domain="axis")


def _numeric_v(alternate: Alternate, node_id: str) -> float | None:
    node = alternate.nodes.get(node_id)
    if node is None:
        return None
    value = node.at_v
    return value.number if value.kind in ("number", "centre") else None


def _merge_through(alternate: Alternate, host: Edge, existing: Sequence[object],
                   generated: Sequence[tuple[str, float | None]]
                   ) -> tuple[object, ...]:
    """Insert the generated node refs into ``host``'s through list, in path order."""
    descending = True
    ends = [_numeric_v(alternate, node_id)
            for node_id in (host.from_node, host.to_node) if node_id]
    if len(ends) == 2 and None not in ends:
        descending = ends[0] >= ends[1]        # type: ignore[operator]

    def key(v: float | None) -> float:
        if v is None:
            return float("-inf")               # unplaceable entries lead
        return -v if descending else v

    items: list[tuple[float, int, object]] = []
    for index, item in enumerate(existing):
        v = (_numeric_v(alternate, item.node) if isinstance(item, NodeRef)
             else item.v.number if isinstance(item, Waypoint) else None)
        items.append((key(v), index, item))
    for offset, (node_id, v) in enumerate(generated):
        items.append((key(v), -len(generated) + offset, NodeRef(node_id)))
    items.sort(key=lambda entry: (entry[0], entry[1]))
    return tuple(item for _key, _index, item in items)


def expand_alternate(alternate: Alternate, *, where: str) -> Alternate:
    """Expand every generator that has landed; return the ordinary graph.

    Order is fixed: ``symmetry:`` first, then ``stack:``, then ``meets:``'s
    band.  A symmetry states what the letter *is*, and the attachment band is a
    detail of one edge it already has; generating the half first means a band on
    a generated edge
    would be expanded too, while the reverse order would ask the symmetry to
    reflect nodes that the band, not the author, wrote.
    """
    return _expand_meets_around(
        _expand_meets_band(_expand_stack(_expand_symmetry(alternate, where=where),
                                         where=where), where=where),
        where=where)


def _expand_meets_around(alternate: Alternate, *, where: str) -> Alternate:
    """``meets: {at:, host:, around:}``, onto the node it places.

    The statement is the MEMBER's, and every stage after this one reads a
    node's own ``at_h``/``at_v``.  So the block is
    copied down onto the node it names, as one
    :class:`~phene_type.model.placement_constructs.AroundRing` on BOTH axes: a point
    on a ring is one degree of freedom, and the pair is the same value twice
    for the same reason ``on(e, near:)``'s pair was -- the constraint pass
    solves them together.

    The node is NOT recorded in ``generated``.  ``generated`` exists so the
    declaration budget does not charge a file twice for one fact, and here
    there is no second declaration: the node was authored (it carries its
    ``junction:``), and what the generator supplies is the placement the
    member already states.
    """
    placed: dict[str, tuple[str, object, str]] = {}
    for edge_id, edge in sorted(alternate.edges.items()):
        for block in edge.meets:
            if block.around is None or block.at is None:
                continue
            if block.at in placed:
                raise SchemaError(
                    f"{where}/edges/{edge_id}/meets: {block.at!r} is placed "
                    f"round its host by two members ({placed[block.at][2]} and "
                    f"{edge_id}); a node's position is stated once")
            placed[block.at] = (block.host or "", block.around, edge_id)
    if not placed:
        return alternate
    nodes = dict(alternate.nodes)
    for node_id, (host, angle, _by) in sorted(placed.items()):
        node = nodes.get(node_id)
        if node is None:
            continue                      # the static rule reports it
        value = PlacementValue("around", form=AroundRing(host=host, angle=angle),
                               source=f"around({host}, {angle.source})",
                               domain="derived",
                               evidence=tuple(angle.evidence),
                               origin=angle.origin)
        nodes[node_id] = replace(node, at_h=value, at_v=value)
    return replace(alternate, nodes=nodes)


def _expand_stack(alternate: Alternate, *, where: str) -> Alternate:
    """§6.4/ledger 11: the tittle stack, as the two nodes it means.

    ``stack: {over:, gap:, size:, axis:}`` on an edge with no ``from``/``to``
    generates ``<edge>.top`` and ``<edge>.foot`` on the declared axis, at
    ``over + gap + size`` and ``over + gap``.  The shape is §4.4's, deliberately:
    a generator whose arithmetic the language cannot spell, so the file states
    the clear space and the dot's height and never their sum.
    """
    hosts = [(edge_id, edge) for edge_id, edge in sorted(alternate.edges.items())
             if edge.stack is not None
             and edge.from_node is None and edge.to_node is None]
    if not hosts:
        return alternate
    nodes = dict(alternate.nodes)
    edges = dict(alternate.edges)
    generated: set[str] = set()
    for edge_id, edge in hosts:
        stack = edge.stack
        assert stack is not None
        top_id, foot_id = f"{edge_id}.top", f"{edge_id}.foot"
        for name in (top_id, foot_id):
            if name in nodes:
                raise SchemaError(
                    f"{where}/edges/{edge_id}/stack: the stack generates node "
                    f"{name!r}, which this alternate already declares (§6.4)")
        for name, size in ((top_id, stack.size), (foot_id, None)):
            nodes[name] = Node(
                id=name, at_h=stack.axis,
                at_v=PlacementValue(
                    "tittle_stack",
                    form=TittleStack(stack.over, stack.gap, size),
                    source=(f"{stack.over} + {stack.gap.source}"
                            + (f" + {size.source}" if size is not None else "")),
                    evidence=tuple(stack.evidence), domain="axis"))
            generated.add(f"nodes/{name}")
        edges[edge_id] = replace(edge, from_node=top_id, to_node=foot_id)
    return replace(alternate, nodes=nodes, edges=edges,
                   expanded=tuple(sorted(set(alternate.expanded) | {"stack"})),
                   generated=tuple(sorted(set(alternate.generated) | generated)))


#: §5.1's name table, the half of it a within-glyph reflection can use: a
#: vertical reflection maps the metrics by NAME, never numerically, because
#: ascender and descender are both FREE and a numeric flip would smuggle one
#: style's metrics into the transform.
_METRIC_IMAGE = {"ascender": "descender", "descender": "ascender"}


def _number(value: float, evidence) -> PlacementValue:
    return PlacementValue("number", number=value, source=f"{value:g}",
                          evidence=tuple(evidence))


def reflect_settable(value: PlacementValue, centre: float, where: str
                     ) -> PlacementValue:
    """The image of a genome-settable COORDINATE about *centre*.

    **The one function both generators call.**  ``symmetry:`` reflects about
    its own declared structural centre (``_Reflection``) and ``construction:``
    about the frame's 0.5 (``_Transform``; ``about: extent`` is that same
    reflection plus a rigid translation at resolve), and neither of them has a
    genome.  Nothing here computes the image.  The FREEDOM rides through
    unchanged -- same feature name, same neutral, same dial, same evidence and
    same ledger row -- and the one reflection is RECORDED on the form, to be
    applied by :func:`~phene_type.model.placement_constructs.reflected_value` at
    resolve, where ``2c - (neutral + delta)`` is arithmetic the resolver can do
    because the delta exists there.

    That is ``Camber.reflected``'s division of labour, adopted for a
    coordinate instead of a sense: *record the reflection at load, apply it
    where the number is known*.  The image is therefore not a second dial and
    not a second ledger row -- it is the same dial, read from the other side,
    which is what keeps a genome that moves ``s``'s side height from tearing
    ``s`` in half.

    The image's ``source`` is rewritten to ``reflected(<source>, about: <c>)``
    so that every diagnostic, dump and prose renderer reads the image as what
    it is.  The head is DERIVED-only: ``parse_placement`` has no such construct
    and a corpus writing one is refused, exactly as ``ledger()`` is.
    """
    form = value.form
    assert isinstance(form, Tunable), where
    image = replace(form, reflected=reflect_about(form.reflected, centre))
    return PlacementValue(
        "tunable", form=image,
        source=reflected_source(value.source, centre),
        evidence=tuple(value.evidence), origin=value.origin,
        domain=value.domain)


class _Reflection:
    """One declared symmetry, as the map it puts on declarations (§4.2)."""

    def __init__(self, symmetry: Symmetry, *, where: str,
                 landmarks: Mapping[str, object] = ()) -> None:
        self.symmetry = symmetry
        self.where = where
        self.centres: dict[str, float | None] = {"h": None, "v": None}
        for axis, value in symmetry.about.items():
            self.centres[axis] = self._centre(value, where, dict(landmarks), ())

    @staticmethod
    def _centre(value, where: str, landmarks, seen: tuple[str, ...]) -> float:
        """B1, recursively: a landmark is structural only if its value is."""
        if value.kind == "centre":
            return 0.5
        if value.kind == "number" and value.number in (0.0, 1.0):
            return float(value.number)
        if value.kind == "landmark":
            name = value.form.name
            landmark = landmarks.get(name)
            if landmark is not None and name not in seen:
                return _Reflection._centre(landmark.value, where, landmarks,
                                           seen + (name,))
        raise SchemaError(
            f"{where}: a generated half reflects about a structural centre -- "
            f"'centre', a frame limit, or a landmark that is itself one; "
            f"{value.source!r} is not one of those (§4.2/B1)")

    def image_name(self, name: str) -> str:
        """The element a name maps to under the transform (``maps:``, §4.2)."""
        maps = self.symmetry.maps
        if name in maps:
            return maps[name]
        for source, image in maps.items():
            if image == name:
                return source
        for image, source in self.symmetry.generates.items():
            if source == name:
                return image
            if image == name:
                return source
        return name

    def value(self, value: PlacementValue, axis: str, where: str
              ) -> PlacementValue:
        """The image of one authored *declaration* on one axis.

        A reflection turns `ink(left)` into `ink(right)` -- the DOMAIN is
        invariant under every transform this language has, because a mirror
        maps the frame's limits onto each other and an ink claim about one is
        an ink claim about the other.  It is carried here, once, rather than
        re-detected downstream.
        """
        return replace(self._image(value, axis, where), domain=value.domain)

    def _image(self, value: PlacementValue, axis: str, where: str
               ) -> PlacementValue:
        centre = self.centres[axis]
        kind = value.kind
        if kind == "on":
            form = value.form
            assert isinstance(form, OnEdge)
            near = form.near
            if near is not None and near.compass is None:
                near = NearHint(h=self._flip(near.h, "h"),
                                v=self._flip(near.v, "v"))
            edge = self.image_name(form.edge)
            image = OnEdge(edge, near, form.both_axes)
            source = f"on({edge}" + (f", near: {near})" if near else ")")
            return PlacementValue("on", form=image, source=source,
                                  evidence=tuple(value.evidence))
        if kind == "along":
            # A carrier is a name map, exactly like on()'s,
            # and it is sense-independent -- so unlike angle: there is nothing
            # here for edge reversal to get wrong.
            form = value.form
            assert isinstance(form, Along)
            edge = self.image_name(form.edge)
            return PlacementValue("along", form=Along(edge),
                                  source=f"along({edge})",
                                  evidence=tuple(value.evidence))
        if kind == "level":
            form = value.form
            assert isinstance(form, LevelRef)
            node = self.image_name(form.node)
            return PlacementValue("level", form=LevelRef(node),
                                  source=f"level({node})",
                                  evidence=tuple(value.evidence))
        if kind == "offset" and centre is not None:
            # The whole point of the construct: the image
            # is the SAME declaration with the side token flipped.  A name map,
            # like on()'s and level()'s -- the value is carried through
            # UNCHANGED, so one DOF really does have two images and the
            # generator's job shrinks from "compute the image" to "name it".
            form = value.form
            assert isinstance(form, Offset)
            toward = TOWARD_FLIP[form.toward]
            image = Offset(form.inner, toward, form.anchor)
            return PlacementValue(
                "offset", form=image,
                source=f"offset({form.inner.source}, toward: {toward})",
                evidence=tuple(value.evidence), origin=value.origin)
        if centre is None:
            return value                       # this axis is not reflected
        if kind == "tunable":
            # `s`'s point symmetry over `axis(dof(side_height))`, and `z`'s
            # over `axis(dof(top_corner_inboard))`: the image of a settable
            # coordinate is the same freedom read from the other side of the
            # axis (§4.2).
            return reflect_settable(value, centre, where)
        if kind == "solve":
            return value                       # a DOF, not a value
        if kind == "number":
            assert value.number is not None
            return _number(2.0 * centre - float(value.number), value.evidence)
        if kind == "centre":
            if centre == 0.5:
                return value
            return _number(2.0 * centre - 0.5, value.evidence)
        if kind == "metric":
            name = _METRIC_IMAGE.get(value.metric or "")
            if name is None:
                raise SchemaError(
                    f"{where}: the transform has no name for the image of "
                    f"{value.source!r}; §5.1's table maps ascender and "
                    f"descender and nothing else, because a numeric flip of a "
                    f"metric would smuggle one style's numbers into it")
            return PlacementValue("metric", metric=name, source=name,
                                  evidence=tuple(value.evidence))
        raise SchemaError(
            f"{where}: {value.source!r} cannot be reflected -- its image would "
            f"need arithmetic the language does not have.  Mark the waypoint "
            f"'unpaired: true' if the path crosses it once, or state its image "
            f"in overrides: with its own evidence (§4.2)")

    def _flip(self, value: float | None, axis: str) -> float | None:
        centre = self.centres[axis]
        if value is None or centre is None:
            return value
        return 2.0 * centre - value


def _in_scope(alternate: Alternate, edge: Edge) -> Symmetry | None:
    return edge.symmetry if edge.symmetry is not None else alternate.symmetry


def _apply_override(placement: Mapping[str, PlacementValue],
                    h: PlacementValue, v: PlacementValue
                    ) -> tuple[PlacementValue, PlacementValue]:
    return (placement.get("h", h), placement.get("v", v))


def _overrides_for(symmetry: Symmetry, *names: str
                   ) -> Mapping[str, PlacementValue]:
    out: dict[str, PlacementValue] = {}
    for override in symmetry.overrides:
        if override.target in names:
            out.update(override.placement)
    return out


def _has_offset(alternate: Alternate) -> bool:
    for node in alternate.nodes.values():
        if node.at_h.kind == "offset" or node.at_v.kind == "offset":
            return True
    for edge in alternate.edges.values():
        for item in edge.through:
            if isinstance(item, Waypoint) and (item.h.kind == "offset"
                                               or item.v.kind == "offset"):
                return True
    return False


def _anchored(value: PlacementValue, anchor: float | None) -> PlacementValue:
    """One ``offset()`` with its anchor bound."""
    if value.kind != "offset" or anchor is None:
        return value
    form = value.form
    assert isinstance(form, Offset)
    if form.anchor is not None:
        return value
    return PlacementValue("offset", form=Offset(form.inner, form.toward, anchor),
                          source=value.source, evidence=tuple(value.evidence),
                          origin=value.origin)


def _bind_offsets(alternate: Alternate, *, where: str) -> Alternate:
    """Fill every ``offset()``'s anchor from the symmetry in scope.

    *The anchor is not an argument*.  It is the axis of the
    enclosing ``symmetry:`` block, on the axis that block reflects, and binding
    it here -- at load, alongside the work the generator already does -- is what
    keeps ``offset()`` from being a general signed-addition primitive: there is
    exactly one anchor in scope and the description cannot choose it.  The
    resolver then sees a complete form and needs to know nothing about
    symmetry at all, the same division of labour ``meets:``'s band uses.

    An unbindable anchor is left ``None`` on purpose; the three static rules of
    :mod:`phene_type.schema.validate_constructs` (``offset-without-symmetry``,
    ``offset-off-axis``, ``offset-on-a-frame-axis``) are what report it, so the
    reader gets a named finding rather than a load traceback.
    """
    if not _has_offset(alternate):
        return alternate
    landmarks = dict(alternate.landmarks)

    def centres(symmetry) -> Mapping[str, float | None]:
        if symmetry is None:
            return {"h": None, "v": None}
        return _Reflection(symmetry, where=f"{where}/symmetry",
                           landmarks=landmarks).centres

    alternate_centres = centres(alternate.symmetry)
    nodes = {node_id: replace(node,
                              at_h=_anchored(node.at_h, alternate_centres["h"]),
                              at_v=_anchored(node.at_v, alternate_centres["v"]))
             for node_id, node in alternate.nodes.items()}
    edges = {}
    for edge_id, edge in alternate.edges.items():
        if not any(isinstance(item, Waypoint)
                   and (item.h.kind == "offset" or item.v.kind == "offset")
                   for item in edge.through):
            edges[edge_id] = edge
            continue
        scope = centres(_in_scope(alternate, edge))
        edges[edge_id] = replace(edge, through=tuple(
            replace(item, h=_anchored(item.h, scope["h"]),
                    v=_anchored(item.v, scope["v"]))
            if isinstance(item, Waypoint) else item
            for item in edge.through))
    return replace(alternate, nodes=nodes, edges=edges)


def _expand_symmetry(alternate: Alternate, *, where: str) -> Alternate:
    """§4.2: generate the second half, from declarations."""
    scopes = [edge.symmetry for edge in alternate.edges.values()
              if edge.symmetry is not None]
    if alternate.symmetry is None and not scopes:
        return alternate
    alternate = _bind_offsets(alternate, where=where)
    nodes = dict(alternate.nodes)
    edges = dict(alternate.edges)
    terminals = dict(alternate.terminals)
    generated_at: list[str] = []

    # (1) mirror(<node>) as a placement value: this node IS that node's image.
    for node_id, node in sorted(alternate.nodes.items()):
        pair = []
        for axis, value in (("h", node.at_h), ("v", node.at_v)):
            if value.kind != "mirror":
                pair.append(value)
                continue
            symmetry = alternate.symmetry
            if symmetry is None:
                raise SchemaError(f"{where}/nodes/{node_id}: mirror(...) needs a "
                                  f"alternate-level symmetry (§4.2)")
            form = value.form
            assert isinstance(form, MirrorRef)
            source = alternate.nodes.get(form.target)
            if source is None:
                raise SchemaError(f"{where}/nodes/{node_id}: mirror("
                                  f"{form.target}) names no node of this alternate")
            reflection = _Reflection(symmetry, where=f"{where}/symmetry",
                                 landmarks=alternate.landmarks)
            pair.append(reflection.value(source.at_h if axis == "h"
                                         else source.at_v, axis,
                                         f"{where}/nodes/{node_id}/at/{axis}"))
            generated_at.append(f"nodes/{node_id}")
        at_h, at_v = _apply_override(
            _overrides_for(alternate.symmetry, node_id) if alternate.symmetry
            else {}, pair[0], pair[1])
        nodes[node_id] = replace(node, at_h=at_h, at_v=at_v)

    # (2) generates: -- whole nodes named as images of declared ones.
    if alternate.symmetry is not None and alternate.symmetry.generates:
        reflection = _Reflection(alternate.symmetry, where=f"{where}/symmetry",
                                 landmarks=alternate.landmarks)
        for image, source_id in sorted(alternate.symmetry.generates.items()):
            if image in alternate.nodes:
                raise SchemaError(
                    f"{where}/symmetry/generates: {image!r} is generated as the "
                    f"image of {source_id!r} and also declared outright; a "
                    f"generated element is stated once (§4.2)")
            source = nodes.get(source_id)
            if source is None:
                raise SchemaError(f"{where}/symmetry/generates: {source_id!r} "
                                  f"names no node of this alternate")
            at = f"{where}/symmetry/generates/{image}"
            at_h, at_v = _apply_override(
                _overrides_for(alternate.symmetry, image, f"mirror({source_id})"),
                reflection.value(source.at_h, "h", at),
                reflection.value(source.at_v, "v", at))
            nodes[image] = Node(id=image, at_h=at_h, at_v=at_v,
                                junction=source.junction, terminal=source.terminal)
            generated_at.append(f"nodes/{image}")
            # A mirror generates the WHOLE node, and a node's finish is
            # part of it.  Across an `h` axis every plane in FINISH_PLANES is
            # its own image -- a metric line reflected left-to-right is the
            # same line, and so are the body edge and the stroke's own square.
            # A `v` reflection is the case that is NOT invariant (cap_height
            # would become baseline), and no site needs it, so it is refused
            # by name rather than guessed at.
            spec = alternate.terminals.get(source_id)
            if spec is not None:
                if "v" in alternate.symmetry.about:
                    raise SchemaError(
                        f"{at}: {source_id!r} carries a terminals: entry and "
                        f"this symmetry reflects `v`, which exchanges the "
                        f"metric lines a finish: plane names; state the "
                        f"image's own entry instead")
                terminals[image] = spec

    # (3) the `mirrored` terminator: append the images of the waypoints before
    #     it, in reverse order, skipping the ones the path crosses once.  The
    #     two authoring rules live here rather than in the static pass, because
    #     the generator is what *consumes* the authored form: after expansion
    #     the marker is gone and there is nothing left to police.
    for edge_id, edge in sorted(alternate.edges.items()):
        markers = [index for index, item in enumerate(edge.through)
                   if isinstance(item, Mirrored)]
        if markers and markers[-1] != len(edge.through) - 1:
            raise SchemaError(
                f"{where}/edges/{edge_id}/through[{markers[0]}]: 'mirrored' "
                f"terminates a through list: it appends the images of every "
                f"preceding waypoint (§4.2)")
        if not markers:
            for index, item in enumerate(edge.through):
                if isinstance(item, Waypoint) and item.unpaired:
                    raise SchemaError(
                        f"{where}/edges/{edge_id}/through[{index}]: unpaired: "
                        f"marks a waypoint the 'mirrored' terminator must not "
                        f"reflect; without 'mirrored' it means nothing (§4.2)")
            continue
        symmetry = _in_scope(alternate, edge)
        if symmetry is None:
            raise SchemaError(f"{where}/edges/{edge_id}/through: 'mirrored' "
                              f"needs a symmetry: block (§4.2)")
        reflection = _Reflection(symmetry, where=f"{where}/symmetry",
                                 landmarks=alternate.landmarks)
        kept = [item for item in edge.through if not isinstance(item, Mirrored)]
        generated = []
        for index, item in reversed(list(enumerate(kept))):
            if not isinstance(item, Waypoint) or item.unpaired:
                continue
            at = f"{where}/edges/{edge_id}/through[{index}]"
            name = f"mirror({item.id})" if item.id else None
            placement = _overrides_for(symmetry, name) if name else {}
            # An axis the override restates is not reflected: its image is
            # never used, and a declaration with no image (an ink() claim off
            # a frame limit) may stand on a waypoint whose image is stated.
            h = (placement["h"] if "h" in placement
                 else reflection.value(item.h, "h", f"{at}/h"))
            v = (placement["v"] if "v" in placement
                 else reflection.value(item.v, "v", f"{at}/v"))
            tangent = item.tangent
            if tangent is not None and symmetry.kind != "point":
                raise SchemaError(
                    f"{at}/tangent: a mirror reverses a tangent's sense and the "
                    f"language cannot say the negation; mark the waypoint "
                    f"'unpaired: true' or state its image in overrides:")
            generated.append(Waypoint(h=h, v=v, tangent=tangent, id=name))
        generated_at.extend(
            f"edges/{edge_id}/through[{len(kept) + offset}]"
            for offset in range(len(generated)))
        edges[edge_id] = replace(edge, through=tuple(kept) + tuple(generated))

    return replace(alternate, nodes=nodes, edges=edges, terminals=terminals,
                   expanded=tuple(sorted(set(alternate.expanded) | {"symmetry"})),
                   generated=tuple(sorted(set(alternate.generated)
                                          | set(generated_at))))


def _expand_meets_band(alternate: Alternate, *, where: str) -> Alternate:
    """``meets: {at: band(<host>, inset:)}``, as the two branch nodes it means.

    Two node ids, two placements, and a merge into the host's ``through:``
    list, with the band read off ``meets.band``.
    """
    hosts = [(edge_id, edge) for edge_id, edge in sorted(alternate.edges.items())
             if any(block.band is not None for block in edge.meets)
             and edge.from_node is None and edge.to_node is None]
    if not hosts:
        return alternate

    nodes = dict(alternate.nodes)
    edges = dict(alternate.edges)
    generated_nodes: set[str] = set()
    for edge_id, edge in hosts:
        meets = edge.sole_meets
        assert meets is not None and meets.band is not None
        band_host = meets.band.host
        if band_host not in edges:
            continue                            # the static rule reports it
        top_id, foot_id = f"{edge_id}.top", f"{edge_id}.foot"
        for generated in (top_id, foot_id):
            if generated in nodes:
                raise SchemaError(
                    f"{where}/edges/{edge_id}/meets: the band generates node "
                    f"{generated!r}, which this alternate already declares")
        band = meets.band.inset
        nodes[top_id] = Node(id=top_id, at_h=_on(band_host),
                             at_v=_band(band, complement=True), junction="branch")
        nodes[foot_id] = Node(id=foot_id, at_h=_on(band_host),
                              at_v=_band(band, complement=False), junction="branch")
        generated_nodes.update({f"nodes/{top_id}", f"nodes/{foot_id}"})
        edges[edge_id] = replace(edge, from_node=top_id, to_node=foot_id)
        band_v = band.number if band.kind in ("number", "centre") else None
        host = edges[band_host]
        edges[band_host] = replace(host, through=_merge_through(
            alternate, host, host.through,
            ((top_id, None if band_v is None else 1.0 - band_v),
             (foot_id, band_v))))
    return replace(alternate, nodes=nodes, edges=edges,
                   expanded=tuple(sorted(set(alternate.expanded) | {"meets"})),
                   generated=tuple(sorted(set(alternate.generated) | generated_nodes)))


# ---------------------------------------------------------------------------
# §5.1 -- construction: whole-glyph derivation
# ---------------------------------------------------------------------------

#: §5.1's normative id-mapping table, per transform.  Names map too:
#: p's generated stem node at the descender is *named*
#: ``stem.foot``, so the round-trip prose stays English.  Applied to each
#: dot-separated component of a node, waypoint, edge or counter id.
_MIRROR_H_IDS = {"left": "right", "right": "left", "l": "r", "r": "l",
                 "nw": "ne", "ne": "nw", "sw": "se", "se": "sw"}
_MIRROR_V_IDS = {"top": "foot", "foot": "top", "up": "dn", "dn": "up",
                 "start": "end", "end": "start"}
TRANSFORM_IDS = {
    "mirror-h": _MIRROR_H_IDS,
    "mirror-v": _MIRROR_V_IDS,
    "rotate180": {**_MIRROR_H_IDS, **_MIRROR_V_IDS},
    "reframe(cap)": {},
    "reframe(x)": {},
}
#: Which axes each transform reflects.
TRANSFORM_AXES = {
    "mirror-h": ("h",),
    "mirror-v": ("v",),
    "rotate180": ("h", "v"),
    "reframe(cap)": (),
    "reframe(x)": (),
}
#: §5.1: symbolic refs map **by name**, never numerically -- ascender and
#: descender are both FREE, so a numeric flip would smuggle one style's
#: metrics into the transform.
_METRIC_IDS = {"ascender": "descender", "descender": "ascender"}
#: ``via``, ``faces`` and the compass words map through the same table.
_WORD_IDS_H = {"left": "right", "right": "left",
               "down-left": "down-right", "down-right": "down-left",
               "up-left": "up-right", "up-right": "up-left",
               "top-left": "top-right", "top-right": "top-left",
               "bottom-left": "bottom-right", "bottom-right": "bottom-left"}
_WORD_IDS_V = {"up": "down", "down": "up", "top": "bottom", "bottom": "top",
               "up-left": "down-left", "up-right": "down-right",
               "down-left": "up-left", "down-right": "up-right",
               "top-left": "bottom-left", "top-right": "bottom-right",
               "bottom-left": "top-left", "bottom-right": "top-right"}
#: The one ``$role.param`` measured from the **via-opposite** frame extreme
#: (DESCRIPTION-SPEC §3.2, ARCHITECTURE decision 18).  Its frame travels with
#: the arch's ``via``, which a vertical transform flips too, so the pair maps
#: consistently and the reference needs no arithmetic.  Every other role
#: parameter is a plain coordinate and has no expressible image.
_VIA_FRAMED_PARAMS = {("shoulder", "spring")}


class _Transform:
    """One ``construction:`` transform, as the map it puts on a description."""

    def __init__(self, name: str, *, rename: Mapping[str, str], where: str,
                 map_ids: bool = True) -> None:
        if name not in TRANSFORM_IDS:
            raise SchemaError(f"{where}: unknown transform {name!r}; §5.1 closes "
                              f"the set at {sorted(TRANSFORM_IDS)}")
        self.name = name
        self.where = where
        #: ``map_ids=False`` turns the VALUES and leaves every id alone.  That
        #: is what a welded device wants: ``as:``
        #: has already given the consumer its own names for the device's parts,
        #: and renaming them a second time here would rewrite a graph the
        #: author has just finished naming.
        self.ids = TRANSFORM_IDS[name] if map_ids else {}
        self.axes = TRANSFORM_AXES[name]
        self.rename = dict(rename)

    # -- names ------------------------------------------------------------
    def id(self, name: str | None) -> str | None:
        """The image of one node/edge/counter id, component by component."""
        if name is None:
            return None
        if name in self.rename:
            return self.rename[name]
        mapped = ".".join(self.ids.get(part, part) for part in name.split("."))
        return self.rename.get(mapped, mapped)

    def word(self, name: str | None) -> str | None:
        """The image of a ``via``/``faces``/compass word."""
        if name is None:
            return None
        out = name
        if "h" in self.axes:
            out = _WORD_IDS_H.get(out, out)
        if "v" in self.axes:
            out = _WORD_IDS_V.get(out, out)
        return out

    def reverses(self, edge) -> bool:
        """Whether the endpoints exchange names, so the path is rewritten.

        §5.1's table maps ``start``<->``end`` and ``top``<->``foot`` under a
        vertical transform: when a path's two endpoint names swap, the edge is
        written from the node that now carries the ``from`` name, and its
        waypoints run in the order that path visits them.  Without this the
        derived p would describe b's bowl backwards -- the same curve, walked
        the other way, which every downstream stage would then have to
        un-reverse.
        """
        if edge.from_node is None or edge.to_node is None:
            return False
        return self.id(edge.from_node) == edge.to_node \
            and self.id(edge.to_node) == edge.from_node

    # -- values -----------------------------------------------------------
    def value(self, value: PlacementValue | None, axis: str, where: str
              ) -> PlacementValue | None:
        """The image of one declaration under a whole-glyph `construction:`.

        The domain rides through, for the reason `_Reflection.value`
        gives -- `d` is `b` mirrored, and `b`'s ink-left is `d`'s ink-right.
        """
        if value is None:
            return None
        image = self._image(value, axis, where)
        return None if image is None else replace(image, domain=value.domain)

    def _image(self, value: PlacementValue | None, axis: str, where: str
               ) -> PlacementValue | None:
        kind = value.kind
        flip = axis in self.axes
        if kind == "number":
            assert value.number is not None
            return (_number(1.0 - float(value.number), value.evidence) if flip
                    else value)
        if kind == "centre":
            return value
        if kind == "landmark":
            # §4.5's landmarks are carried into the image under the SOURCE's
            # own names -- the id table is not applied to landmark keys -- and
            # each landmark's value is reflected once, where that table is
            # rebuilt.  So the image of a reference is the reference itself:
            # mapping it here as well would reflect one coordinate twice.
            return value
        if kind == "metric":
            name = _METRIC_IDS.get(value.metric or "", value.metric or "")
            if not flip or name == value.metric:
                return value if not flip else PlacementValue(
                    "metric", metric=name, source=name,
                    evidence=tuple(value.evidence))
            return PlacementValue("metric", metric=name, source=name,
                                  evidence=tuple(value.evidence))
        if kind == "param":
            ref = value.ref
            if not flip or (ref is not None
                            and (ref.role, ref.param) in _VIA_FRAMED_PARAMS):
                return value
            raise SchemaError(
                f"{where}: {value.source} is a coordinate in the source's own "
                f"frame and the transform reflects that axis; its image would "
                f"need arithmetic the language does not have.  State it in "
                f"overrides: with this glyph's own evidence (§5.1)")
        if kind == "on":
            form = value.form
            near = form.near
            if near is not None:
                near = NearHint(
                    compass=self.word(near.compass),
                    h=(1.0 - near.h if near.h is not None and "h" in self.axes
                       else near.h),
                    v=(1.0 - near.v if near.v is not None and "v" in self.axes
                       else near.v))
            edge = self.id(form.edge)
            source = f"on({edge}" + (f", near: {near})" if near else ")")
            return PlacementValue("on", form=OnEdge(edge, near, form.both_axes),
                                  source=source, evidence=tuple(value.evidence))
        if kind == "along":
            edge = self.id(value.form.edge)
            return PlacementValue("along", form=Along(edge),
                                  source=f"along({edge})",
                                  evidence=tuple(value.evidence))
        if kind == "offset":
            # The same token flip the reflection uses.
            # Because the value is a DISPLACEMENT and not a coordinate it is
            # invariant under edge reversal, so `_Transform.reverses` never has
            # to be consulted -- one interaction fewer than `angle:` has.  The
            # anchor rides through unchanged: it is the SOURCE alternate's
            # symmetry axis, which is what the transformed description is a
            # picture of.
            form = value.form
            assert isinstance(form, Offset)
            toward = TOWARD_FLIP[form.toward] if flip else form.toward
            anchor = form.anchor
            if flip and anchor is not None:
                anchor = 1.0 - anchor
            # The INNER value is untouched by either transform.  It is a
            # displacement -- a distance from the axis -- and a distance is
            # invariant under a reflection; only the side it is taken on moves.
            # (This is also why no arithmetic reaches the generator: the flip
            # is a name map on the token, as `on()`'s is on an edge id.)
            return PlacementValue(
                "offset", form=Offset(form.inner, toward, anchor),
                source=f"offset({form.inner.source}, toward: {toward})",
                evidence=tuple(value.evidence), origin=value.origin)
        if kind == "level":
            node = self.id(value.form.node)
            return PlacementValue("level", form=LevelRef(node),
                                  source=f"level({node})",
                                  evidence=tuple(value.evidence))
        if kind == "solve":
            return value
        if kind == "attach_band":
            # §4.4 keeps the ``1 - band`` arithmetic inside the construct, so a
            # reflection flips *which end of the band this node is*, never the
            # band itself: the inset from each end of the stem is one number
            # and the transform does not touch it.
            form = value.form
            return _band(form.band, complement=form.complement != flip)
        if kind == "step":
            form = value.form
            if form.operator in ("above", "below"):
                operator = form.operator if not flip else (
                    "below" if form.operator == "above" else "above")
                reference = self.value(form.reference, axis, f"{where}/reference")
                image = StepOffset(operator=operator, reference=reference)
                return PlacementValue("step", form=image,
                                      source=f"{operator}({reference.source})",
                                      evidence=tuple(value.evidence))
            if form.operator == "beside":
                # `beside(centre, away: <edge>)` is a SIGN, not a coordinate:
                # it steps away from the named edge wherever that edge lands, so
                # the image is the same sentence about the image edge.
                away = self.id(form.away)
                reference = self.value(form.reference, axis, f"{where}/reference")
                image = StepOffset(operator="beside", reference=reference,
                                   away=away)
                return PlacementValue(
                    "step", form=image,
                    source=f"beside({reference.source}, away: {away})",
                    evidence=tuple(value.evidence))
            if form.operator == "partway":
                # A share of the clear width between an edge and a waypoint:
                # the image is the same sentence about the image edge and the
                # image waypoint, by the SAME share, so the share is carried
                # unreflected.
                edge = self.id(form.away)
                target = self.id(form.target)
                share = form.reference
                return PlacementValue(
                    "step", form=StepOffset(operator="partway",
                                            reference=share, away=edge,
                                            target=target),
                    source=f"partway({edge}, {target}, {share.source})",
                    evidence=tuple(value.evidence))
            if form.operator == "inboard":
                limit = form.limit if not flip else (
                    "right" if form.limit == "left" else "left")
                return PlacementValue("step",
                                      form=StepOffset(operator="inboard",
                                                      limit=limit),
                                      source=f"inboard({limit})",
                                      evidence=tuple(value.evidence))
        if kind == "tunable":
            # The `construction:` half of the same closure.  A whole-glyph
            # transform reflects about the FRAME's centre -- `about: extent` is
            # this reflection plus `resolve._turn_about_extent`'s rigid
            # translation, so the declaration's centre is 0.5 either way, which
            # is the number `_image`'s own `1 - v` on a plain number already is.
            if not flip:
                return value
            return reflect_settable(value, 0.5, where)
        if kind == "ink":
            inner = self.value(value.form.inner, axis, f"{where}/ink")
            return PlacementValue("ink", form=InkValue(inner),
                                  source=f"ink({inner.source})",
                                  evidence=tuple(value.evidence))
        if kind == "ink_inset":
            form = value.form
            limit = form.limit if not flip else (
                "right" if form.limit == "left" else "left")
            reach = (f"$classtables.{form.table}" if form.reach is None
                     else form.reach.source)
            return PlacementValue(
                "ink_inset", form=InkInset(limit, form.table, form.reach),
                source=f"ink_inset({limit}, {reach})",
                evidence=tuple(value.evidence))
        if not flip:
            return value
        raise SchemaError(f"{where}: {value.source!r} has no image under "
                          f"{self.name} (§5.1)")


def _mapped_waypoint(transform: _Transform, item, where: str):
    if isinstance(item, NodeRef):
        return NodeRef(transform.id(item.node))
    if isinstance(item, Mirrored):
        return item
    return Waypoint(
        h=transform.value(item.h, "h", f"{where}/h"),
        v=transform.value(item.v, "v", f"{where}/v"),
        tangent=item.tangent,
        id=None if item.id is None else transform.id(item.id),
        unpaired=item.unpaired)


def _apply_overrides(alternate: Alternate, overrides, *, where: str) -> Alternate:
    """§5.1: re-place a named component, or re-evidence it where it stands."""
    nodes = dict(alternate.nodes)
    edges = dict(alternate.edges)
    waypoints = {}
    for edge_id, edge in edges.items():
        for index, item in enumerate(edge.through):
            if isinstance(item, Waypoint):
                # `<edge>#<index>` addresses a waypoint with no id of its own
                # (§8.7's l/tailed overrides); an `id:` names it as well.
                waypoints[f"{edge_id}#{index}"] = (edge_id, index)
                if item.id is not None:
                    waypoints[item.id] = (edge_id, index)
    for override in sorted(overrides.values(), key=lambda o: o.target):
        target = override.target
        if target in nodes:
            node = nodes[target]
            nodes[target] = replace(
                node,
                at_h=override.placement.get("h", node.at_h),
                at_v=override.placement.get("v", node.at_v))
        elif target in waypoints:
            edge_id, index = waypoints[target]
            through = list(edges[edge_id].through)
            item = through[index]
            through[index] = replace(
                item,
                h=override.placement.get("h", item.h),
                v=override.placement.get("v", item.v))
            edges[edge_id] = replace(edges[edge_id], through=tuple(through))
        else:
            raise SchemaError(
                f"{where}/overrides/{target}: names no node and no waypoint of "
                f"the expanded glyph; an override re-places a component that "
                f"exists (§5.1)")
    return replace(alternate, nodes=nodes, edges=edges)


# -- the per-field maps a construction puts on the constructs an edge carries
#
# Each carries the reading its own semantics force, and
# :data:`TRANSFORMED_FIELDS` below is the census that keeps a new field from
# being forgotten -- one missed here is latent until some source alternate
# declares it.

def _transform_angle(transform: "_Transform", angle, where: str):
    """``angle:`` -- a centreline DIRECTION, read modulo 180 degrees (§3.2).

    ``horizontal`` and ``vertical`` are the images of themselves under every
    transform in the set: the axes are what the transforms reflect about.  A
    numeric direction turns with the frame -- ``mirror-h`` maps ``theta`` to
    ``180 - theta`` and ``mirror-v`` to ``-theta``, which are the same
    statement about a line, so both single mirrors take ``(180 - theta) % 180``
    and ``rotate180`` (``theta + 180``) takes the angle unchanged.  That the
    consumer reads the direction as a line and not as a ray is a property of
    the resolver's own solve (``travel`` may be negative), asserted by F22m.

    A ``tunable`` angle is REFUSED under a single mirror, on the ground
    ``_Transform.value`` already refuses a ``$role.param`` on a reflected
    axis: the image would need ``180 - (neutral + delta)``, and the language
    can negate a genome's delta no more than it can negate a role parameter.
    The image under ``rotate180`` needs no arithmetic, so it is admitted.
    """
    if angle is None or not transform.axes:
        return angle
    if angle.kind in ("horizontal", "vertical"):
        return angle
    if len(transform.axes) == 2:
        return angle                    # rotate180: theta + 180 == theta (mod 180)
    if angle.kind == "tunable":
        raise SchemaError(
            f"{where}: turn-over-a-tunable-angle -- {angle.source!r} is a "
            f"direction a genome may move, and {transform.name} maps a "
            f"direction to '180 - it'; the image would need the negation of a "
            f"delta, which is arithmetic the language does not have.  State "
            f"the image's own angle in overrides: with this glyph's own "
            f"evidence (§5.1)")
    assert angle.degrees is not None
    degrees = (180.0 - float(angle.degrees)) % 180.0
    return replace(angle, degrees=degrees, source=f"{degrees:g}")


def _transform_node_tangent(transform: "_Transform", tangent, where: str):
    """§3.9's ``tangent:`` -- a DIRECTION, mapped exactly as ``angle:`` is.

    A terminal tangent and a line's ``angle:`` are the same kind of statement
    about the same kind of thing, so they take the same map and for the same
    reasons.  ``horizontal`` and ``vertical`` are the images of themselves
    (the axes are what the transforms reflect about); ``rotate180`` adds 180
    and a direction is read modulo 180, so it changes nothing; a single mirror
    takes ``(180 - theta) % 180``.

    The two forms a direction can take that a mirror cannot map -- a
    ``tunable`` and a ``$role.param`` -- are refused for the reason
    ``_transform_angle`` refuses the first and ``_Transform.value`` the
    second: the image would need the negation of a delta or of a role
    parameter, which is arithmetic the language does not have.  No shipped
    glyph reaches this (the one adopter is not a derivation source), and a
    refusal that says why is what the next one needs.
    """
    if tangent is None or not transform.axes:
        return tangent
    if tangent.kind == "onward":
        return tangent                  # a curve's own shape turns with it
    if tangent.kind == "number":
        assert tangent.number is not None
        if len(transform.axes) == 2:
            return tangent              # rotate180: theta + 180 == theta (180)
        degrees = (180.0 - float(tangent.number)) % 180.0
        for word, value in DIRECTION_WORDS.items():
            if abs(degrees - value) < 1e-9:
                return replace(tangent, number=value, source=word)
        return replace(tangent, number=degrees, source=f"{degrees:g}")
    if len(transform.axes) == 2:
        return tangent
    raise SchemaError(
        f"{where}: turn-over-a-tunable-tangent -- {tangent.source!r} is a "
        f"direction whose value a genome or a role parameter may move, and "
        f"{transform.name} maps a direction to '180 - it'; the image would "
        f"need the negation of that value, which is arithmetic the language "
        f"does not have.  State the image's own tangent in overrides: with "
        f"this glyph's own evidence (§5.1)")


def _transform_camber(transform: "_Transform", bow):
    """``camber:`` -- a SIGNED chord deviation, so a reflection turns it over.

    The axes are recorded and the sign is resolved where the chord's own
    orientation is known (``resolve._bow_reflects``): the canonical sign is
    stated against the chord directed from its lower endpoint to its upper
    one, so which reflection negates a bow depends on whether that chord is
    horizontal, and nothing at load time knows.  Composition is the symmetric
    difference, because reflecting one axis twice is the identity -- today
    unreachable (a construction may not name a derived form) and correct
    anyway.
    """
    if bow is None or not transform.axes:
        return bow
    reflected = tuple(sorted(set(bow.reflected) ^ set(transform.axes)))
    return replace(bow, reflected=reflected)


def _refuse_a_turned_stack(transform: "_Transform", alternate, where: str) -> None:
    """``turn-over-a-stack``, before any of the alternate is rewritten.

    The refusal runs FIRST because ``stack:`` is expanded at load time and its
    two generated nodes carry a ``tittle_stack`` placement, which the node loop
    would otherwise reject as "has no image under <transform>" -- true, and
    unhelpful: it names a generated node instead of the construct that wrote
    it, and it would not fire at all for a stack whose edge is still unexpanded.
    """
    if "v" not in transform.axes:
        return
    for edge_id, edge in sorted(alternate.edges.items()):
        if edge.stack is not None:
            raise SchemaError(
                f"{where}/edges/{edge_id}/stack: turn-over-a-stack -- stack: "
                f"adds its clear space and the dot's height UPWARD from "
                f"{edge.stack.over!r}, and {transform.name} reflects that "
                f"axis; a hanging stack is not something this construct can "
                f"say, and its gap and size are LENGTHS, which '1 - v' "
                f"corrupts rather than reflects (§6.4)")


def _transform_stack(transform: "_Transform", stack, where: str):
    """``stack:`` -- the vertical it stands on (§6.4, ledger 11).

    The v-reflecting case never reaches here: ``_refuse_a_turned_stack`` runs
    first, because the construct's arithmetic is internal and *upward* and a
    hanging stack is not something it can say.  What is left is a stack that
    stands unchanged with only its own vertical to map.

    ``over``, ``gap`` and ``size`` go through the ``v`` map for their NAMES
    alone, and that is exact precisely because of the refusal: ``gap`` and
    ``size`` are LENGTHS, and the one transform whose ``1 - v`` would corrupt
    them rather than reflect them is the one that is gone.
    """
    if stack is None:
        return None
    assert "v" not in transform.axes, "_refuse_a_turned_stack runs first"
    return replace(stack,
                   axis=transform.value(stack.axis, "h", f"{where}/axis"),
                   gap=transform.value(stack.gap, "v", f"{where}/gap"),
                   size=transform.value(stack.size, "v", f"{where}/size"))


#: Which metric line a ``reframe`` maps an authored ``finish:`` plane
#: to.  A reframe changes which metric span the frame's own ``top`` word names
#: -- ``w``'s corners sit at ``v: top`` in the ``x`` frame and ``W``'s at the
#: same word in the ``cap`` one -- so the LINE the plane lies on moves with the
#: frame while the node's placement does not move at all.  It is the same kind
#: of statement ``_METRIC_IDS`` makes for a vertical mirror, for the axis a
#: reframe is about instead.
_REFRAME_LINES: Mapping[str, Mapping[str, str]] = {
    "reframe(cap)": {"x_height": "cap_height"},
    "reframe(x)": {"cap_height": "x_height"},
}


def _transform_terminal(transform: "_Transform", spec, where: str):
    """One ``terminals:`` entry, as the transform's image of it.

    ``stop`` is invariant: *this stroke ends here* is true of the image of an
    end wherever the glyph is turned to.  The plane is invariant under every
    transform that does not move a metric line -- a body edge is a body edge,
    ``cross-stroke`` is a relation to the stroke, and ``auto`` is a deferral.
    ``on(<line>)`` is the one value with an image to compute, and it has one
    only under a ``reframe``; a transform that REFLECTS ``v`` exchanges
    cap_height with baseline and x_height with nothing at all, which is not a
    map this table can state, so it is refused by name.

    ``swell`` does not survive a ``reframe``: its row is measured on the
    glyph that declares it, over the lowercase stem, and a reframe redraws
    the device on another frame's stroke, whose end no row reads (C from c).
    The image's end is its own stroke's width until a row measures it.
    """
    if spec is None:
        return spec
    finish = spec.finish
    if finish is not None and finish.swell is not None \
            and transform.name in _REFRAME_LINES:
        finish = replace(finish, swell=None, swell_tunable=None, swell_source="")
        spec = replace(spec, finish=finish)
    if finish is None or finish.plane != "on":
        return spec
    if "v" in transform.axes:
        raise SchemaError(
            f"{where}: this end's finish: plane lies on {finish.source} and "
            f"{transform.name} reflects `v`, which exchanges the metric lines "
            f"a plane names; the image states its own plane")
    line = _REFRAME_LINES.get(transform.name, {}).get(finish.line, finish.line)
    return replace(spec, finish=replace(finish, line=line))


def _transform_meets(transform: "_Transform", meets):
    """``meets:`` -- a pure NAME MAP, which is what the block was shaped to be.

    ``at`` names a NODE and ``host`` an EDGE, both of which map through the
    rename table exactly as ``on()``'s edge id does -- §2.3 chose a node id
    over a ``from``/``to`` end for precisely this reason.
    The band's ``inset`` does not move: it is an inset from *each* end of the
    host, one number, symmetric by construction.  ``seat`` does not move: the
    four seats are each their own conjugate under a rigid map (an axis stays
    an axis, a rail stays a rail, "along the host member" is along it
    whichever way the glyph is turned, and a dot's middle stays its middle).  ``gap`` and ``angle`` do not move:
    both are magnitudes whose sense the resolver takes from geometry -- the
    walk runs away from the meeting and the rotation takes its sign from the
    member's own first interior constraint, and both turn with the glyph.  And
    there is no side token to flip on a ``rail`` seat, because the rail is
    chosen by which side this member's own far end lies on and the transform
    maps that far end with the glyph -- which is what makes M's two diagonals
    one statement and its mirror image, with nothing authored twice.
    """
    if isinstance(meets, tuple):
        # One block per end; the map is per block and the ORDER is the
        # author's, so an image edge lists its ends in the source's order.
        return tuple(_transform_meets(transform, block) for block in meets)
    if meets is None:
        return None
    if meets.around is not None and transform.axes:
        # `around:` is the ONE key of the block that is not a name map: an
        # angle round a ring reflects (mirror-h takes t to 180 - t, mirror-v to
        # -t, rotate180 to t + 180), so the image's NUMBER differs from the
        # source's and the transform would have to write a value no row
        # carries.  No corpus alternate derives one today; the refusal is
        # named so that the first one to try gets the reason rather than a
        # silently unreflected angle.
        raise SchemaError(
            f"a construction: may not transform a meets: around: -- the angle "
            f"reflects and the image would carry a number no ledger row "
            f"states (around-under-a-transform)")
    band = meets.band
    if band is not None:
        band = replace(band, host=transform.id(band.host))
    return replace(meets,
                   at=None if meets.at is None else transform.id(meets.at),
                   band=band,
                   host=None if meets.host is None
                   else transform.id(meets.host))


def _transform_taper(transform: "_Transform", taper):
    """``taper:`` -- one or two NODE ids, and a dimensionless ratio.

    ``at`` maps through the rename table, and it is a node id rather than a
    ``from``/``to`` end *precisely* so a transform can map it.  This is the map §3.5 depends on -- ``taper: {at: mark.tip}``
    under ``rotate180`` becomes ``at: mark.tip`` (no component of "tip" is in
    ``_MIRROR_V_IDS``) while the edge's own endpoints swap, so the turned quote
    comes out thick at the bottom with nothing authored.

    Everything else is invariant, and ``taper:`` is the one per-edge geometric
    statement with nothing for a reflection to get wrong: a ratio is
    dimensionless and sense-independent, so unlike ``angle:`` there is no
    direction for edge reversal to reverse and unlike ``camber:`` there is no sign
    for a reflection to flip.
    """
    if taper is None:
        return None
    return replace(taper, at=tuple(transform.id(node) for node in taper.at))


def _transform_same(transform: "_Transform", same):
    """``same:`` -- the edge it copies, and the edge it is anchored to (§4.3).

    ``anchor`` is either the word ``centred`` or an edge of this alternate;
    only the second is a name the transform owns.  ``transform`` -- the
    ``same:`` block's own ``mirror-h``/``scale``/``translate`` -- is
    invariant: every transform in §5.1's closed set is diagonal in the frame,
    and conjugating any of those three by a diagonal reflection returns it.
    """
    if same is None:
        return None
    anchor = same.anchor
    if anchor is not None and anchor not in SAME_ANCHORS:
        anchor = transform.id(anchor)
    return replace(same, as_edge=transform.id(same.as_edge), anchor=anchor)


def _transform_use(transform: "_Transform", use, where: str):
    """``use:`` -- a device instantiation, whose CONSUMER-side names move.

    §5.2's device is read, never edited, so nothing owner-side maps: the
    ``letter``/``device`` reference, the ``weld`` KEYS (the device's ports)
    and the ``as`` KEYS (the device's own ids) all name elements of a graph
    this transform is not applied to.  What moves is every name that belongs
    to *this* alternate -- the ``weld`` values (``l.yaml``'s ``{host: stem}``
    names an edge; ``j.yaml``'s ``{axis: axis}`` names a landmark, whose key
    the transform leaves alone by the same rule ``_Transform.value`` follows
    for a landmark reference), the ``as`` IMAGES, and the ``overrides``, which
    re-place a component of the instantiated graph and are therefore stated in
    the consumer's own ids and the consumer's own frame.

    This exists because a mark welded at ``mark.foot`` and turned has its
    host renamed to ``mark.top`` by the very map that carries the weld across,
    and the construction would otherwise raise on a name it wrote itself.
    """
    weld = {port: (host if port == "axis" else transform.id(host))
            for port, host in sorted(use.weld.items())}
    # The consumer's turn is recorded on the use so the device is
    # instantiated turned with the glyph that welds
    # it.  Composition is the symmetric difference, because reflecting one axis
    # twice is the identity -- today unreachable (a construction may not name a
    # derived form) and correct anyway, exactly as `camber:`'s is.
    turned = tuple(sorted(set(use.turned) ^ set(transform.axes)))
    renames = {source: transform.id(image)
               for source, image in sorted(use.renames.items())}
    overrides = {}
    for target, override in sorted(use.overrides.items()):
        image = _transform_override(transform, override,
                                    where=f"{where}/overrides/{target}")
        overrides[image.target] = image
    # a crossing's KEY is the consumer's own node and turns with it; its value
    # names a waypoint of the device's edge, which does not
    crossings = {transform.id(local): waypoint
                 for local, waypoint in sorted((use.crossings or {}).items())}
    return replace(use, weld=weld, renames=renames, overrides=overrides,
                   turned=turned, crossings=crossings)


def _transform_override(transform: "_Transform", override, where: str):
    """One ``use:`` override: a consumer-side target, in the consumer's frame.

    A ``construction:``'s own overrides are NOT mapped and must not be -- they
    are authored in the derived glyph, against the image (``_apply_overrides``
    runs after the transform).  A ``use:``'s overrides ride on the SOURCE
    alternate and are transformed with everything else it declares.
    """
    return replace(override, target=transform.id(override.target),
                   placement={axis: transform.value(value, axis,
                                                    f"{where}/{axis}")
                              for axis, value in sorted(
                                  override.placement.items())})


def transform_alternate(alternate: Alternate, construction: Construction, *,
                      where: str, transform_name: str | None = None) -> Alternate:
    """§5.1: one alternate, as another letter's alternate transformed.

    Expansion is a **reference, not a copy**: it reads the source as it stands,
    so editing b re-derives d, p and q on the next build (F3).  Numeric
    coordinates map numerically within the [0, 1] frame; symbolic refs map by
    name through the transform's fixed table; ids, ``via``, ``faces`` and the
    compass words map through the same table.
    """
    transform = _Transform(transform_name or construction.transform,
                           rename=construction.rename, where=where)
    _refuse_a_turned_stack(transform, alternate, where)
    nodes = {}
    for node_id, node in sorted(alternate.nodes.items()):
        image = transform.id(node_id)
        nodes[image] = Node(
            id=image,
            at_h=transform.value(node.at_h, "h", f"{where}/nodes/{node_id}/at/h"),
            at_v=transform.value(node.at_v, "v", f"{where}/nodes/{node_id}/at/v"),
            junction=node.junction, terminal=node.terminal,
            tangent=_transform_node_tangent(
                transform, node.tangent, f"{where}/nodes/{node_id}/tangent"))
    edges = {}
    for edge_id, edge in sorted(alternate.edges.items()):
        image = transform.id(edge_id)
        at = f"{where}/edges/{edge_id}"
        through = [_mapped_waypoint(transform, item, f"{at}/through[{index}]")
                   for index, item in enumerate(edge.through)]
        from_node, to_node = transform.id(edge.from_node), transform.id(edge.to_node)
        if transform.reverses(edge):
            from_node, to_node = to_node, from_node
            through.reverse()
        box = edge.box
        if box is not None:
            sides = {side: transform.value(getattr(box, side),
                                           "h" if side in ("left", "right") else "v",
                                           f"{at}/box/{side}")
                     for side in ("left", "right", "top", "bottom")}
            if "h" in transform.axes:
                sides["left"], sides["right"] = sides["right"], sides["left"]
            if "v" in transform.axes:
                sides["top"], sides["bottom"] = sides["bottom"], sides["top"]
            box = Box(**sides)
        meets = _transform_meets(transform, edge.meets)
        edges[image] = replace(
            edge, id=image, from_node=from_node, to_node=to_node,
            through=tuple(through), via=transform.word(edge.via), box=box,
            meets=meets, same=_transform_same(transform, edge.same),
            angle=_transform_angle(transform, edge.angle, f"{at}/angle"),
            camber=_transform_camber(transform, edge.camber),
            stack=_transform_stack(transform, edge.stack, f"{at}/stack"),
            taper=_transform_taper(transform, edge.taper))
    counters = {}
    for counter_id, counter in sorted(alternate.counters.items()):
        image = transform.id(counter_id)
        counters[image] = replace(
            counter, id=image,
            bounds=tuple(transform.id(name) for name in counter.bounds),
            opening=tuple(transform.id(name) for name in counter.opening),
            faces=transform.word(counter.faces))
    landmarks = {name: replace(landmark,
                               value=transform.value(landmark.value,
                                                     landmark.axis,
                                                     f"{where}/landmarks/{name}"))
                 for name, landmark in sorted(alternate.landmarks.items())}
    relations = tuple(
        replace(relation, of=transform.id(relation.of),
                to=transform.id(relation.to))
        for relation in alternate.relations)
    uses = tuple(_transform_use(transform, use, f"{where}/use[{index}]")
                 for index, use in enumerate(alternate.uses))
    terminals = {transform.id(node_id): _transform_terminal(
                     transform, spec, f"{where}/terminals/{node_id}")
                 for node_id, spec in sorted(alternate.terminals.items())}
    image = replace(alternate, nodes=nodes, edges=edges, counters=counters,
                    landmarks=landmarks, symmetry=None, relations=relations,
                    uses=uses, terminals=terminals,
                    expanded=tuple(sorted(set(alternate.expanded)
                                          | {"construction"})),
                    generated=("edges", "landmarks", "nodes"))
    return _apply_overrides(image, construction.overrides, where=where)


#: A completeness guard: every field of every record
#: :func:`transform_alternate` rebuilds, exactly once, as either the map the
#: transform puts on it or the reason it is transform-INVARIANT.
#:
#: The bug this exists to stop is not a wrong map -- it is a field nobody
#: remembered to map, which stays latent until some alternate declares it.
#: This is the list, and ``tests/test_transform_alternate.py`` fails the day a
#: field is added to one of these dataclasses and not written here, which
#: turns "we forgot the new field" from a latent defect into a red test.
#:
#: A value here is documentation, never behaviour: nothing reads it but the
#: guard, and a line that says "mapped" is checked against the transform's
#: actual output by the sweep beside it, not by this table.
TRANSFORMED_FIELDS: Mapping[type, Mapping[str, str]] = {
    Node: {
        "id": "mapped: transform.id()",
        "at_h": "mapped: transform.value(..., 'h')",
        "at_v": "mapped: transform.value(..., 'v')",
        "junction": "invariant: a junction KIND is a fact about the meeting, "
                    "not about its orientation -- a corner turned is a corner, "
                    "and _JUNCTION_DEGREE reads the image's own degree",
        "terminal": "invariant: a terminal STYLE is the same statement at "
                    "either end of a turned stroke; the CUT is resolved from "
                    "the stroke's own direction, downstream of this map",
        "tangent": "mapped: _transform_node_tangent -- a direction mod 180, "
                   "the same map angle: takes, and refused under a single "
                   "mirror where the value is a tunable or a role parameter; "
                   "'onward' is invariant, the curve's own shape turning with it",
    },
    Edge: {
        "id": "mapped: transform.id()",
        "role": "invariant: anatomy, not geometry -- a turned stem is a stem",
        "form": "invariant: the five forms are closed under a rigid map",
        "from_node": "mapped: transform.id(), swapped when reverses()",
        "to_node": "mapped: transform.id(), swapped when reverses()",
        "through": "mapped: _mapped_waypoint per entry, reversed with the path",
        "via": "mapped: transform.word()",
        "box": "mapped: values per axis, and the two sides exchange names",
        "angle": "mapped: _transform_angle -- a direction mod 180",
        "camber": "mapped: _transform_camber -- the reflected axes, sign at resolve",
        "meets": "mapped: _transform_meets -- at, host and the band's host",
        "same": "mapped: _transform_same -- as_edge and an edge-id anchor",
        "symmetry": "invariant: consumed at LOAD time (expand_alternate runs "
                    "before expand_corpus), so what survives is an inert "
                    "record the expansion gate reads; the alternate-level symmetry "
                    "is dropped because the image is not generated from a half",
        "stack": "mapped: _transform_stack -- refused on a vertical reflection",
        "taper": "mapped: _transform_taper -- the node id(s) at: names",
        "ends": "invariant: one word about BOTH free-end spans, which a "
                "transform maps onto each other",
        "evidence": "invariant: a citation is a claim about the source's own "
                    "measurement and rides into the image with it (§5.1's "
                    "strength: is/like is what governs the image's warrant)",
        "order": "invariant: the declaration index.  The image takes its "
                 "SOURCE edge's position, because a transform renames and may "
                 "reverse an edge but never adds or removes one -- so the "
                 "source file's order is total over the image's edges and is "
                 "the derived glyph's emission order",
    },
    CounterSpec: {
        "id": "mapped: transform.id()",
        "type": "invariant: closed / open is a topological fact, and a "
                "transform is a homeomorphism",
        "bounds": "mapped: transform.id() per name",
        "opening": "mapped: transform.id() per name",
        "faces": "mapped: transform.word()",
        "throat": "invariant: a declared FEATURE name (§14.5 item 5), keyed "
                  "into classtables.aperture_neutral -- not an id of this graph",
        "neutral": "invariant: a dimensionless aperture ratio, which a "
                   "rigid map does not change",
    },
    Alternate: {
        "name": "invariant: set by the caller to the derived alternate's name",
        "nodes": "mapped: every node, re-keyed by its image id",
        "edges": "mapped: every edge, re-keyed by its image id",
        "counters": "mapped: every counter, re-keyed by its image id",
        "tags": "invariant: authoring tags select alternates; they name no "
                "geometry",
        "width": "invariant: a width STATEMENT, and a transform in this set "
                 "maps the frame to itself",
        "width_root": "invariant: the root of the width statement, for the "
                      "same reason",
        "landmarks": "mapped: each value on its own declared axis.  The KEYS "
                     "are not mapped, deliberately and consistently with "
                     "_Transform.value's landmark reference: a landmark is "
                     "named once and reflected once",
        "symmetry": "dropped: an image is a whole form, not a half to be "
                    "generated; the source's half was generated at load",
        "construction": "invariant: the DERIVED alternate's own construction "
                        "block, restored by the caller -- never the source's",
        "relations": "mapped: of and to",
        "uses": "mapped: _transform_use -- weld values, as: images, overrides",
        "terminals": "mapped: _transform_terminal per entry, re-keyed by the "
                     "node's image id",
        "expanded": "mapped: the source's generators, plus 'construction'",
        "generated": "mapped: an image authors nothing, so the census counts "
                     "none of it (§8.0's counting rule)",
        "disabled": "invariant: the DERIVED alternate's own flag, restored by "
                    "the caller exactly as tags: is.  Parking says no house "
                    "may select THIS form; it is not geometry and it is not "
                    "inherited from the form the image was turned out of",
        "disabled_reason": "invariant: the prose that goes with the flag, "
                           "restored with it",
    },
    Box: {
        "left": "mapped: on 'h', and exchanged with right under a h-reflection",
        "right": "mapped: on 'h', and exchanged with left under a h-reflection",
        "top": "mapped: on 'v', and exchanged with bottom under a v-reflection",
        "bottom": "mapped: on 'v', and exchanged with top under a v-reflection",
    },
    Angle: {
        "kind": "invariant: horizontal/vertical/degrees/tunable survive; only "
                "the number moves",
        "degrees": "mapped: (180 - degrees) % 180 under a single mirror",
        "tunable": "refused under a single mirror (turn-over-a-tunable-angle); "
                   "invariant under rotate180, which needs no arithmetic",
        "evidence": "invariant: a citation is a claim about the source's "
                    "own measurement and rides into the image with it",
        "source": "mapped: regenerated where degrees moved, so the prose and "
                  "the diagnostics read the image's own number",
    },
    Tunable: {
        "name": "invariant: the FEATURE, and the image is the same freedom -- "
                "one genome dial with two readings; a second name would be a "
                "second dial",
        "default": "invariant: the population's neutral, joined from the "
                   "source's own ledger row; the reflection is applied to the "
                   "dialled SUM at resolve, never to the neutral here",
        "evidence": "invariant: a citation is a claim about the source's own "
                    "measurement and rides into the image with it",
        "origin": "invariant: the ledger row the neutral was joined from, "
                  "which is a fact about the source's own citation and not a "
                  "second row for the same freedom turned",
        "reflected": "mapped: reflect_settable -- the axis centre appended "
                     "(and cancelled against an equal one, a reflection being "
                     "an involution); resolve folds 2c - v once per centre",
    },
    Camber: {
        "ratio": "invariant: the AUTHORED magnitude, which the census, the "
                 "envelope gate and F5 read; the turn is a sense, not a "
                 "second number",
        "tunable": "invariant: the genome's delta is added to the magnitude "
                   "and the sense is applied to the sum (resolve)",
        "evidence": "invariant: a citation is a claim about the source's "
                    "own measurement and rides into the image with it",
        "source": "invariant: the authored text; the image declares no new one",
        "reflected": "mapped: symmetric difference with the transform's axes",
        "origin": "invariant: the LEDGER ROW the magnitude was joined from. "
                  "A row is a fact about the "
                  "SOURCE's measurement and rides into the image with the "
                  "number it joined, exactly as `evidence` does; there is no "
                  "second row for a drawing that states one fact turned",
    },
    MeetsBand: {
        "host": "mapped: transform.id()",
        "inset": "invariant: an inset from EACH end of the host, one number, "
                 "symmetric by construction",
    },
    Meets: {
        "at": "mapped: transform.id() -- a NODE id, which §2.3 chose over a "
              "from/to end precisely so a transform could map it",
        "band": "mapped: _transform_meets -- the band's own host id",
        "host": "mapped: transform.id()",
        "seat": "invariant: each of the four seats is its own conjugate "
                "under a rigid map -- an axis stays an axis, a rail stays a "
                "rail, 'along the host member' is along it whichever way "
                "the glyph is turned, and a dot's middle stays its middle",
        "gap": "invariant: a magnitude, in stem widths, whose direction the "
               "resolver takes from the meeting (the walk runs away from it)",
        "placed": "invariant: a word naming WHICH point the node's stated "
                  "height places, the node or the root the gap along the "
                  "host; the transform maps the height and the host alike, "
                  "and the seat is solved on either side of the node",
        "around": "refused: an angle round the host REFLECTS -- mirror-h "
                  "takes t to 180 - t, mirror-v to -t, rotate180 to t + 180 "
                  "-- so the image would carry a number no ledger row states. "
                  " No alternate derives one today and "
                  "`around-under-a-transform` says so by name rather than "
                  "mapping it wrongly",
        "share": "invariant: a ratio of two widths, with no sense to flip; "
                 "the side the seat stands on is read from the member's own "
                 "via: or far end, which the transform maps",
        "tangent": "invariant: a flag; which tangent it means is host:'s, "
                   "and host: is mapped",
        "angle": "invariant: a magnitude whose rotation takes its sense from "
                 "the member's own first interior constraint, which turns "
                 "with the glyph (resolve._departure_tangent)",
        "evidence": "invariant: a citation is a claim about the source's "
                    "own measurement and rides into the image with it",
    },
    TerminalSpec: {
        "finish": "mapped: _transform_terminal -- the plane's own image",
        "stop": "invariant: that a stroke ENDS at this node is true of the "
                "image of that end however the glyph is turned; a stop is a "
                "fact about the graph, not about an orientation",
    },
    Finish: {
        "plane": "invariant: the four plane words are each their own image -- "
                 "auto defers, a body edge stays a body edge, and a square to "
                 "the stroke turns with the stroke",
        "line": "mapped: _REFRAME_LINES under a reframe, which moves which "
                "metric span the frame's own top word names; refused under a "
                "transform that reflects v",
        "swell": "mapped: _transform_terminal drops it under a reframe, whose "
                 "stroke no swell row measures; under every other transform "
                 "how wide an end is at its widest is a length, the same in "
                 "every orientation of the glyph",
        "swell_tunable": "mapped: dropped with the swell under a reframe; "
                         "otherwise the degree of freedom the swell names is "
                         "one dial, whichever way the glyph is turned",
        "swell_source": "mapped: dropped with the swell under a reframe; "
                        "otherwise the authored text, quoted back",
    },
    Same: {
        "as_edge": "mapped: transform.id()",
        "transform": "invariant: mirror-h / scale / translate are each their "
                     "own conjugate by any transform in §5.1's diagonal set",
        "anchor": "mapped: transform.id() unless it is the word 'centred'",
        "ratio_value": "invariant: a dimensionless width ratio, which a "
                       "reflection preserves",
        "ratio_domain": "invariant: the domain the ratio claims, which "
                        "is a fact about the measurement",
        "ratio_evidence": "invariant: a citation of the source's own row",
        "ratio_origin": "invariant: the ledger row the ratio was joined "
                        "from",
    },
    Stack: {
        "over": "invariant under the transforms that survive _transform_stack: "
                "a vertical reflection is refused, and no other transform in "
                "the set moves a metric line",
        "gap": "mapped for its NAMES only -- it is a LENGTH, and the one "
               "transform that would flip it is refused",
        "size": "mapped for its NAMES only -- a LENGTH, as gap is",
        "axis": "mapped: transform.value(..., 'h') -- the vertical it stands on",
        "evidence": "invariant: a citation is a claim about the source's "
                    "own measurement and rides into the image with it",
    },
    Taper: {
        "at": "mapped: transform.id() per node -- the NODE ids §2.4 chose "
              "over from/to ends precisely so a transform could map them",
        "ratio": "invariant: a dimensionless width ratio, sense-independent, "
                 "so a rigid map has nothing here to reverse",
        "tunable": "invariant: the genome's delta is added to the magnitude "
                   "at resolve, and a ratio has no sense for a turn to flip",
        "evidence": "invariant: a citation is a claim about the source's "
                    "own measurement and rides into the image with it",
        "source": "invariant: the authored text; the image declares no new one",
        "origin": "invariant: the ledger row the magnitude was joined from, "
                  "which is a fact about the source's own citation",
    },
    DeviceUse: {
        "letter": "invariant: names the OWNER, whose graph this transform is "
                  "not applied to (§5.2: a device is read, never edited)",
        "device": "invariant: owner-side, naming a device of a graph "
                  "this transform does not touch",
        "weld": "mapped: the VALUES, which are this alternate's own ids -- "
                "except the 'axis' port's, which names a landmark, and "
                "landmark names do not map (see Alternate.landmarks)",
        "share": "invariant: full / structure is a sharing MODE",
        "strength": "invariant: is / like is a claim's strength",
        "overrides": "mapped: _transform_override -- consumer-side targets in "
                     "the consumer's own frame",
        "ports": "invariant: KEYS are the device's ports and values are "
                 "junction KINDS, which do not turn",
        "renames": "mapped: the IMAGES; the keys are the device's own ids",
        "turned": "mapped: symmetric difference with the transform's axes -- "
                  "the consumer's turn, carried to where the device is welded "
                  "so the instance turns with the glyph (§9 item 1, DECIDED)",
        "evidence": "invariant: a citation is a claim about the source's "
                    "own measurement and rides into the image with it",
        "crossings": "mapped: the KEYS, which are this alternate's own node "
                     "ids; the values name the device's waypoints, which are "
                     "the owner's and do not turn",
    },
}


def expand_corpus(letters: Mapping[str, "Character"], *,
                  transforms: Mapping[str, str] = (),
                  ) -> dict[str, "Character"]:
    """§5.1: expand every ``construction:``, at letter and at alternate scope.

    Chains are not expanded (a construction "names a written form", §5.1), so
    one pass over the sources as they stand is the whole resolution.
    ``transforms`` is the genome's per-letter transform *preference* -- the
    rotate-vs-mirror channel of §5.1: the corpus declares the neutral
    transform and a genome may select another from the closed set.  Selection,
    never editing (§5.3): the source, the strength and the overrides are the
    corpus's, and the expanded glyph still has to satisfy the letter's
    identity row.
    """
    preferences = dict(transforms)
    out = dict(letters)
    for name, letter in sorted(letters.items()):
        construction = letter.construction
        if construction is not None:
            source = _source_alternate(letters, construction, where=name)
            alternate_name = letter.default or construction.from_alternate
            alternate = transform_alternate(
                source, construction, where=f"{name}/construction",
                transform_name=preferences.get(name))
            out[name] = replace(
                letter, default=alternate_name,
                alternates={alternate_name: replace(alternate, name=alternate_name)})
            continue
        alternates = dict(letter.alternates)
        changed = False
        for alternate_name, alternate in sorted(letter.alternates.items()):
            if alternate.construction is None:
                continue
            source = _source_alternate(letters, alternate.construction,
                                     where=f"{name}/{alternate_name}")
            image = transform_alternate(
                source, alternate.construction,
                where=f"{name}/alternates/{alternate_name}/construction",
                transform_name=preferences.get(name))
            alternates[alternate_name] = replace(
                image, name=alternate_name,
                tags=alternate.tags,
                width=alternate.width,
                width_root=alternate.width_root,
                construction=alternate.construction,
                # Parking is a statement about THIS form's availability,
                # exactly as `tags:` is a statement about which genomes select
                # it, so the derived alternate's own declaration is restored
                # and the source's is never inherited.
                disabled=alternate.disabled,
                disabled_reason=alternate.disabled_reason)
            changed = True
        if changed:
            out[name] = replace(letter, alternates=alternates)
    # §5.2's devices come last: a device is welded into the graph a
    # construction may have written, never the other way round.
    for name, letter in sorted(out.items()):
        out[name] = _expand_uses(out, name, letter, where=name)
    return out


def _source_alternate(letters, construction, *, where: str) -> Alternate:
    source = letters.get(construction.from_letter)
    if source is None:
        raise SchemaError(f"{where}/construction/from: no letter "
                          f"{construction.from_letter!r} in the corpus")
    if source.construction is not None:
        raise SchemaError(
            f"{where}/construction/from: {construction.from_letter!r} is itself "
            f"derived; a construction names a written form, so chains are not "
            f"expanded (§5.1)")
    alternate = source.alternates.get(construction.from_alternate)
    if alternate is None:
        raise SchemaError(
            f"{where}/construction/from: {construction.from_letter} has no "
            f"alternate {construction.from_alternate!r} "
            f"(it has {sorted(source.alternates)})")
    return alternate


# ---------------------------------------------------------------------------
# §5.2 -- devices: export, weld, instantiate, and the two share modes
# ---------------------------------------------------------------------------

def _device_source(letters, use, *, where: str):
    """The owning letter's alternate, and the device it exports."""
    owner = letters.get(use.letter)
    if owner is None:
        raise SchemaError(f"{where}: no letter {use.letter!r} in the corpus")
    device = owner.devices.get(use.device)
    if device is None:
        raise SchemaError(
            f"{where}: {use.letter} exports no device {use.device!r} "
            f"(it exports {sorted(owner.devices)})")
    alternate = owner.alternates.get(owner.default) or next(
        iter(owner.alternates.values()))
    return device, alternate


def _check_renames(device, use, nodes, edges, *, where: str) -> None:
    """``as:`` -- every key is a device id, every image is free (§3.7)."""
    known = set(device.nodes) | set(device.edges)
    for source, target in sorted(use.renames.items()):
        if source not in known:
            raise SchemaError(
                f"{where}/as: use-rename-unknown-id -- {source!r} is neither a "
                f"node nor an edge of this device (it exports "
                f"{sorted(known)})")
        if target in nodes or target in edges:
            raise SchemaError(
                f"{where}/as: use-rename-collision -- {source!r} is renamed to "
                f"{target!r}, which this alternate already declares")


def _check_ports(device, use, *, where: str) -> None:
    """``ports:`` -- every key is a declared port of the device (§3.7).

    The kind itself is checked against the EXPANDED graph's degree by
    ``_check_graph``, with ``_JUNCTION_DEGREE`` unchanged.  That is the whole
    shape of the construct: it routes a true statement into the gate that was
    already there rather than adding an exemption beside it.
    """
    for port in sorted(use.ports):
        if port not in device.ports:
            raise SchemaError(
                f"{where}/ports: port-junction-unknown-port -- {port!r} is not "
                f"a port of this device (it declares {sorted(device.ports)})")


#: The transform name for each reflected-axis set a ``use:`` can carry.
_TURN_BY_AXES = {("h",): "mirror-h", ("v",): "mirror-v",
                 ("h", "v"): "rotate180"}


def _device_turn(axes: Sequence[str], *, where: str) -> "_Transform | None":
    """The map a welded device takes from the consumer's own turn (§9 item 1).

    Ids are NOT mapped (``map_ids=False``): ``as:`` has already named every
    part of this instance in the consumer's own vocabulary, and mapping the
    names again would rewrite a graph the author has just finished naming.
    What turns is the geometry -- where the parts sit and which way their
    strokes run.
    """
    if not axes:
        return None
    name = _TURN_BY_AXES.get(tuple(sorted(axes)))
    assert name is not None, axes
    return _Transform(name, rename={}, where=where, map_ids=False)


def _turn_device_node(turn: "_Transform", node: Node, *, where: str) -> Node:
    return replace(node,
                   at_h=turn.value(node.at_h, "h", f"{where}/at/h"),
                   at_v=turn.value(node.at_v, "v", f"{where}/at/v"))


def _turn_device_edge(turn: "_Transform", edge: Edge, *, where: str) -> Edge:
    """One instantiated device edge, turned with the consumer that welds it.

    Every map is the one ``transform_alternate`` puts on a consumer's own edge,
    which is the point: a welded device is drawn by the same rules as the graph
    it is welded into, or the derivation's evidence row is about a different
    picture.  The ids are left alone (see :func:`_device_turn`), so
    ``_Transform.reverses`` is False by construction and the path is written
    the way the owner wrote it, reflected.
    """
    if edge.stack is not None and "v" in turn.axes:
        raise SchemaError(
            f"{where}/stack: turn-over-a-stack -- the device grows its clear "
            f"space and the dot's height UPWARD from {edge.stack.over!r}, and "
            f"the consumer's construction reflects that axis; a hanging stack "
            f"is not something this construct can say, and its gap and size "
            f"are LENGTHS, which '1 - v' corrupts rather than reflects (§6.4)")
    through = [_mapped_waypoint(turn, item, f"{where}/through[{index}]")
               for index, item in enumerate(edge.through)]
    box = edge.box
    if box is not None:
        sides = {side: turn.value(getattr(box, side),
                                  "h" if side in ("left", "right") else "v",
                                  f"{where}/box/{side}")
                 for side in ("left", "right", "top", "bottom")}
        if "h" in turn.axes:
            sides["left"], sides["right"] = sides["right"], sides["left"]
        if "v" in turn.axes:
            sides["top"], sides["bottom"] = sides["bottom"], sides["top"]
        box = Box(**sides)
    return replace(edge, through=tuple(through), box=box,
                   via=turn.word(edge.via),
                   angle=_transform_angle(turn, edge.angle, f"{where}/angle"),
                   camber=_transform_camber(turn, edge.camber),
                   stack=_transform_stack(turn, edge.stack, f"{where}/stack"))


def _promote_crossings(edge, use, nodes, *, where: str):
    """``crossings:``: the device edge's named waypoints as the consumer's nodes.

    For each ``{<local node>: <waypoint id>}`` whose waypoint lies on THIS
    edge, the waypoint becomes a ``NodeRef`` to the local node, carrying the
    waypoint's tangent, and the local node -- declared with a junction kind
    and no ``at:`` -- takes the waypoint's placement.  The node is then a
    place two paths share: the device's, which ran through it all along, and
    whichever consumer edge lists it in its own ``through:``.  That is what
    lets the dollar sign's bar cross the s's spine at its crown, inflection
    and belly and close two counters there, with every number the s's.
    """
    crossings = dict(use.crossings or {})
    if not crossings:
        return edge, nodes, ()
    by_id = {item.id: index for index, item in enumerate(edge.through)
             if isinstance(item, Waypoint) and item.id}
    through = list(edge.through)
    promoted: list[str] = []
    for local, waypoint_id in sorted(crossings.items()):
        index = by_id.get(waypoint_id)
        if index is None:
            continue
        if local not in nodes:
            raise SchemaError(
                f"{where}/{local}: a crossing names a node this alternate "
                f"does not declare")
        node = nodes[local]
        if node.at_h.kind != "around":
            raise SchemaError(
                f"{where}/{local}: a crossing places the node; it may not "
                f"also state an at:")
        item = through[index]
        through[index] = NodeRef(local, tangent=item.tangent)
        nodes[local] = replace(node, at_h=item.h, at_v=item.v)
        promoted.append(local)
    return replace(edge, through=tuple(through)), nodes, tuple(promoted)


def _rename_edge_ids(edge, use, image_id: str):
    """Every id-bearing field of an instantiated device edge, mapped by ``as:``.

    Every field that carries a node or edge id is mapped, not just the edge's
    own id and its two endpoints: ``through:``'s node references, ``meets:``
    and ``taper:`` carry them too, and a device instantiated twice under
    ``as:`` would otherwise leave a taper naming a node that does not exist
    (`taper-unknown-node`).

    The map is written out field by field, so a new id-bearing field on
    ``Edge`` is a rename someone has to think about rather than one that
    silently does not happen.  ``camber:`` and ``angle:`` carry no ids and
    ``same:`` names an edge, which is mapped here too.
    """
    rename = use.rename
    taper = edge.taper
    if taper is not None:
        taper = replace(taper, at=tuple(rename(node) for node in taper.at))
    def _rename_meets(block):
        band = block.band
        if band is not None:
            band = replace(band, host=rename(band.host))
        return replace(block,
                       at=None if block.at is None else rename(block.at),
                       band=band,
                       host=None if block.host is None
                       else rename(block.host))

    meets = tuple(_rename_meets(block) for block in edge.meets)
    same = edge.same
    if same is not None and getattr(same, "edge", None) is not None:
        same = replace(same, edge=rename(same.edge))
    # A device edge arrives EXPANDED: the owner's `mirrored` terminator has
    # already generated the images its `unpaired:` marks were written for,
    # so the marks have nothing left to exempt and would only read, in the
    # consumer, as `unpaired-without-mirrored`.  The dollar sign's body is
    # the s's spine, whose inflection waypoint carries one.
    through = tuple(
        NodeRef(rename(item.node), tangent=item.tangent)
        if isinstance(item, NodeRef)
        else (replace(item, unpaired=False) if getattr(item, "unpaired", False)
              else item)
        for item in edge.through)
    return replace(
        edge, id=image_id,
        from_node=(rename(edge.from_node)
                   if edge.from_node is not None else None),
        to_node=(rename(edge.to_node) if edge.to_node is not None else None),
        through=through, taper=taper, meets=meets, same=same)


def _expand_uses(letters, name: str, letter, *, where: str):
    """§5.2: instantiate every ``use:``, in the mode it declares."""
    alternates = dict(letter.alternates)
    changed = False
    for alternate_name, alternate in sorted(letter.alternates.items()):
        if not alternate.uses:
            continue
        nodes = dict(alternate.nodes)
        edges = dict(alternate.edges)
        terminals = dict(alternate.terminals)
        # A welded device edge is DECLARED nowhere in this file, so it
        # takes its order after the host alternate's own edges -- in `use:`
        # order, and within one use in the device's own declaration order
        # (`device.edges` is a tuple, read in the order the device names them).
        # A glyph that declares no edge of its own (the en and em dashes) then
        # takes the device's order alone, from 0.
        next_order = max((edge.order for edge in edges.values()), default=-1) + 1
        generated: set[str] = set(alternate.generated)
        for use in alternate.uses:
            at = f"{where}/{alternate_name}/use/{use.letter}/{use.device}"
            device, source = _device_source(letters, use, where=at)
            # A welded device turns with the consumer that welds it.  The turn was recorded on this use by whichever
            # construction turned the consumer (`_transform_use`), and it is
            # applied HERE -- at the instance -- because §5.2's device is read,
            # never edited.
            turn = _device_turn(use.turned, where=at)
            _check_renames(device, use, nodes, edges, where=at)
            _check_ports(device, use, where=at)
            for port, host in sorted(use.weld.items()):
                if port not in device.ports and port != "axis":
                    raise SchemaError(
                        f"{at}/weld: {port!r} is not a port of this device "
                        f"(it declares {sorted(device.ports)})")
            axis = use.weld.get("axis")
            for edge_id in device.edges:
                edge = source.edges.get(edge_id)
                if edge is None:
                    raise SchemaError(f"{at}: the device names edge {edge_id!r}, "
                                      f"which {use.letter} does not declare")
                image_id = use.rename(edge_id)
                if image_id in edges:
                    raise SchemaError(
                        f"{at}: instantiating {image_id!r} would overwrite an "
                        f"edge this alternate already declares")
                edge = _rename_edge_ids(edge, use, image_id)
                edge, nodes, crossed = _promote_crossings(
                    edge, use, nodes, where=f"{at}/crossings")
                if use.share == "full":
                    generated.update(f"nodes/{node_id}" for node_id in crossed)
                edge = replace(edge, order=next_order)
                next_order += 1
                if turn is not None:
                    edge = _turn_device_edge(turn, edge,
                                             where=f"{at}/edges/{edge_id}")
                if edge.stack is not None and axis is not None:
                    # the weld stands the stack on the consumer's own vertical
                    stack = replace(edge.stack,
                                    axis=PlacementValue("landmark",
                                                        form=LandmarkRef(axis),
                                                        source=axis,
                                                        domain="derived"))
                    edges[image_id] = replace(edge, stack=stack, from_node=None,
                                              to_node=None)
                    if use.share == "full":
                        # §8.0's counting rule: under `full` the stack's two
                        # magnitudes are the OWNER's -- j authors the weld and
                        # its own axis landmark, never the gap or the dot's
                        # height -- so the instantiated edge is generated here
                        # exactly as every other full-share image is.  Without
                        # this the consumer would be charged for placements it
                        # did not author, and would cite the owner's rows from
                        # outside their subject (§6.2 rule 5).
                        generated.add(f"edges/{image_id}")
                    continue
                edges[image_id] = edge
            # §3.3: the junction kind each named port carries IN THIS GRAPH.
            # The device is read, never edited; the statement lives on the use.
            port_junctions = {device.ports[port]: kind
                              for port, kind in use.ports.items()}
            for node_id in device.nodes:
                node = source.nodes.get(node_id)
                if node is None:
                    raise SchemaError(f"{at}: the device names node {node_id!r}, "
                                      f"which {use.letter} does not declare")
                image_id = use.rename(node_id)
                if image_id in nodes:
                    raise SchemaError(
                        f"{at}: instantiating {image_id!r} would overwrite a node "
                        f"this alternate already declares")
                if any(edges.get(use.rename(edge_id)) is not None
                       and edges[use.rename(edge_id)].stack is not None
                       and edges[use.rename(edge_id)].from_node is None
                       for edge_id in device.edges):
                    continue          # the stack regenerates them on this axis
                node = replace(node, id=image_id)
                if turn is not None:
                    node = _turn_device_node(turn, node,
                                             where=f"{at}/nodes/{node_id}")
                if node_id in port_junctions:
                    node = replace(node, junction=port_junctions[node_id],
                                   terminal=None)
                nodes[image_id] = node
                if use.share == "full":
                    generated.add(f"nodes/{image_id}")
                    # The owner's finish of a device end travels with it under
                    # `full`, as its placement does: the semicolon's comma is
                    # cut as the comma is.  A consumer's own entry stands.
                    spec = source.terminals.get(node_id)
                    if spec is not None and node_id not in port_junctions:
                        terminals.setdefault(image_id, spec)
            if use.share == "full":
                # §8.0's counting rule: under `full` the numbers are the
                # owner's and this file is charged for none of them; under
                # `structure` every placement is authored here and counts.
                # The RENAMED ids are what must land in `generated`, or the
                # consumer is charged for placements it did not author -- a
                # census hole of exactly the A2 class.
                generated.update(f"edges/{use.rename(edge_id)}"
                                 for edge_id in device.edges
                                 if use.rename(edge_id) in edges
                                 and edges[use.rename(edge_id)].stack is None)
        # §8.0's counting rule, completed.  Under `share: full` the device's
        # placements are the OWNER's and the consumer is charged for none of
        # them -- except the ones it OVERRIDES, which are its own numbers,
        # written in this file, and must be censused here.  Without this the
        # colon's two raised-dot dials were invisible to F5, F6, F10 and the
        # genome's `tunable-undeclared` check at once: a genome could not
        # even address them.
        overridden = {target for use in alternate.uses for target in use.overrides}
        generated -= {f"nodes/{target}" for target in overridden}
        generated -= {f"edges/{target}" for target in overridden}
        image = replace(alternate, nodes=nodes, edges=edges, terminals=terminals,
                        expanded=tuple(sorted(set(alternate.expanded) | {"use"})),
                        generated=tuple(sorted(generated)))
        for use in alternate.uses:
            at = f"{where}/{alternate_name}/use/{use.letter}/{use.device}"
            image = _apply_overrides(image, use.overrides, where=at)
            if use.share == "structure":
                _check_structure_share(image, letters, use, where=at)
        alternates[alternate_name] = expand_alternate(image, where=f"{where}/"
                                                f"alternates/{alternate_name}")
        changed = True
    return replace(letter, alternates=alternates) if changed else letter


def _check_structure_share(alternate: Alternate, letters, use, *, where: str) -> None:
    """``share: structure``: every instantiated placement is the consumer's own.

    The l ← t sharing does not hold as metrics -- tailed-l tails are
    systematically shorter than the same face's t tail (FREE, mean -0.572
    lowercase stems) -- so this mode takes the device's graph, roles, forms and
    port and nothing else.  A number that arrived from the owner and was not
    re-authored here would be exactly the drift the mode exists to refuse.
    """
    device, source = _device_source(letters, use, where=where)
    overridden = set(use.overrides)
    for node_id in device.nodes:
        if use.rename(node_id) not in overridden:
            raise SchemaError(
                f"{where}/overrides: share: structure takes the device's graph "
                f"and authors its own placements; {use.rename(node_id)!r} still "
                f"carries {use.letter}'s numbers (§5.2)")
    for edge_id in device.edges:
        image = use.rename(edge_id)
        edge = alternate.edges.get(image)
        if edge is None:
            continue
        for index, item in enumerate(edge.through):
            if isinstance(item, Waypoint) and f"{image}#{index}" not in overridden:
                raise SchemaError(
                    f"{where}/overrides: share: structure leaves "
                    f"{image}#{index} carrying {use.letter}'s numbers (§5.2)")
