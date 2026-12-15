"""The resolver proper: corpus + genome -> ResolvedGlyph (ARCHITECTURE §6).

A pure function of ``(corpus, genome, seed)``.  Stages, in the document's
order:

1. load + validate (the caller passes loaded objects; validation runs here);
2. alternate selection from ``genome.alternates``, else the letter's default;
3. the parameter environment (the base genome ⊕ genome roles);
4. placement resolution to font units, including the spring via-frame rule;
5. centerline construction per form, with the ink-referenced frame insets;
6. edge splitting at through-nodes;
7. aperture adjustment;
8. feature assembly into a frozen :class:`ResolvedGlyph`.

**The frame inset is applied in two passes** (ARCHITECTURE §4): the ink extent
of a stroke in the direction of a frame limit is ``w/2 * |sin(tangent, limit)|``
— zero along a cut terminal's own stroke, a full half-weight across it — and
the tangent is a property of the constructed curve, so the resolver builds
once with the authored placements, measures the tangent at every placement
sitting on a limit, insets by the extent it implies, and rebuilds.  One
correction is enough: a half-stem shift changes the tangent by far less than
the tolerances any gate uses, and the alternative (guessing the tangent from
the kind of limit) puts n's stem foot half a stroke above the baseline.

Determinism: every mapping is iterated in sorted-key order, no ``set`` order
reaches an output, and all emitted coordinates are rounded to 1e-6.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import Callable, Iterable, Mapping, Sequence

from phene_type.model.description import (
    Corpus,
    Edge,
    ParamRegistry,
    Genome,
    Character,
    NodeRef,
    Alternate,
    Waypoint,
)
from phene_type.model.errors import (
    Diagnostic,
    PheneTypeError,
    ResolveError,
    UnimplementedConstruct,
)
from phene_type.model.constructs import taper_multiplier
from phene_type.model.frames import Frame, FrameLimit, FrameMap
from phene_type.model.placement import frame_limit, resolve_placement
from phene_type.model.placement_constructs import (
    AttachBand,
    Crossing,
    DERIVED_KINDS,
    InkInset,
    LandmarkRef,
    NormColumns,
    Offset,
    OnEdge,
    STEP_QUANTUM,
    ScaledRef,
    StepOffset,
    TOWARD_SIGN,
    TittleStack,
    Tunable,
    reflected_value,
)
from phene_type.model.resolved import (
    BoundarySpan,
    Counter,
    Cubic,
    Junction,
    JunctionMember,
    ParamValue,
    Point,
    ResolvedGlyph,
    Segment,
    StyleSlice,
    TaperProfile,
    Terminal,
)
from phene_type.model.weight import WeightLaw, role_squareness, squareness_exponent
from phene_type.resolver import curves, derive
from phene_type.resolver.aperture import (
    BoundaryPiece,
    measure_throat,
    solve_displacement,
)
from phene_type.resolver.geometry import (
    chord_length,
    point_at_arc_length,
    cross,
    cubic_point,
    cubic_tangent,
    direction_deg,
    distance,
    dot,
    intersect_cubics,
    nearest_on_cubics,
    normalize,
    polyline,
    sub,
    sub_path,
)
from phene_type.resolver import bridge
from phene_type.resolver.params import (build_environment,
                                        cap_terminal_role_overlays, role_style,
                                        terminal_role_overlays, weight_law)
from phene_type.resolver.split import split_path
from phene_type.schema.expand import TRANSFORM_AXES
from phene_type.schema.validate import effective_alternates, validate_or_raise
from phene_type.schema.validate_constructs import unimplemented_constructs

__all__ = ["ResolveResult", "resolve", "resolve_with_diagnostics"]

#: Loop through-node projection warning band, fraction of the frame span (§3.2).
LOOP_PROJECTION_WARNING = 0.08
#: The two ink-domain placement kinds; stage 4 leaves them open and §3.5's
#: pass seeds and then solves them.
_INK_KINDS = ("ink", "ink_inset")
#: Aperture convergence tolerance, fraction of x-height (§5.1.3).
APERTURE_TOLERANCE = 0.005
#: Aperture terminal travel clamp, fraction of the host edge's arc length (§5.1.4).
APERTURE_CLAMP = 0.20
#: Bisections finding where a terminal moved along its frame limit stops
#: standing on it: 12 take a 100-unit travel to 0.03 units.
_LIMIT_TRAVEL_BISECTIONS = 12
#: Inset-and-rebuild rounds placing a terminal moved along its frame limit.
_LIMIT_INSET_ITERATIONS = 3
#: Bisections of §3.3's stop parameter.  The gap falls monotonically along the
#: final quadrant, so this is a plain interval halving and 32 steps take the
#: bracket to 2e-10 of the quadrant -- far below the 0.5%-of-span tolerance.
_APERTURE_BISECTIONS = 32
#: Samples of the final quadrant used to bracket the stop parameter before
#: bisecting.  The gap has one step in it (the `auto` cut flip), so the
#: bracket is scanned, never assumed.
_APERTURE_SAMPLES = 64


@dataclass(frozen=True)
class ResolveResult:
    """Resolved glyphs plus every warning the run produced.

    ``advance_only`` lists metrics-only glyphs (DESCRIPTION-SPEC §3,
    ``advance_only: true`` — e.g. space) as ``name -> codepoint``; they have
    no structure to resolve and the build stage gives them an advance of
    ``genome.spacing.word_space × upm``.
    """

    glyphs: Mapping[str, ResolvedGlyph]
    diagnostics: tuple[Diagnostic, ...]
    advance_only: Mapping[str, int] = field(default_factory=dict)


@dataclass
class _Anchor:
    """An authored placement in font units and the frame limits it sits on.

    ``authored`` snapshots the pre-inset position so the inset pass can be
    iterated to a fixed point by always re-deriving from the authored value
    (a stroke whose angle crosses the 45° auto-cut boundary between passes
    flips its resolved cut plane, and a single correction is then not enough
    — k's arm).
    """

    position: Point
    limits: tuple[FrameLimit, ...] = ()
    authored: Point | None = None

    def __post_init__(self) -> None:
        if self.authored is None:
            self.authored = self.position


@dataclass
class _Glyph:
    """Mutable working state for one glyph while it is being resolved."""

    name: str
    letter: Character
    alternate: Alternate
    frame: Frame
    frame_map: FrameMap
    environment: Mapping[str, Mapping[str, ParamValue]]
    law: WeightLaw
    #: The genome's ``terminal_roles:`` overlay, keyed by
    #: the anatomy ROLE of the stroke a terminal ends.  Empty for a genome
    #: that declares none, which is what makes this addition byte-free
    #: everywhere it is not used.  Read only through ``bridge.terminal_policy``.
    terminal_roles: Mapping[str, Mapping[str, ParamValue]] = \
        field(default_factory=dict)
    #: the corpus registry and the genome's style class -- what §6.4's class
    #: tables are indexed by, and the only genome-wide data stage 4 reads.
    registry: ParamRegistry = None            # type: ignore[assignment]
    style_class: str = ""
    #: Whether a declared ``junction: tangent`` may bend this glyph's arcs (see
    #: :func:`_blend_tangents`).  Cleared and the glyph re-resolved when the
    #: blend drives ink out of the body box, which §2 ruling B forbids.
    blend: bool = True
    #: §14.3 -- the genome's FEATURE-name deltas, ``{<feature>: ±delta}``.
    #: Every glyph declaring ``tunable(<feature>, <neutral>)`` reads the same
    #: delta and adds it to its OWN neutral; a glyph declaring nothing reads
    #: nothing.  Feature-keyed: there is no glyph name on this path (F9).
    tunables: Mapping[str, float] = field(default_factory=dict)
    #: the LOWERCASE stem whatever this glyph's frame: what a terminal's
    #: ``swell:`` row is stated over (``*_terminal_swell_over_lc_stem``)
    lc_stem: float = 0.0
    #: ``(left, right)``: the font units of ink the genome's own renderer
    #: draws past this glyph's body (``Genome.reach``, read through
    #: ``bridge.ink_reach``).  What a class crown step converts by: its row
    #: is an offset over the ink width, from the ink centre (:func:`_step`).
    reach: tuple[float, float] = (0.0, 0.0)
    #: §4.5 -- resolved glyph-local named coordinates, description-frame.
    landmarks: dict[str, float] = field(default_factory=dict)
    #: Each landmark's DECLARED domain, which its references inherit.
    #: A landmark is a named coordinate, so it states a domain like any other
    #: (§4.5's block is flat, so the inheritance is one hop and cannot cycle).
    landmark_domains: dict[str, str] = field(default_factory=dict)
    #: Each edge's RESOLVED taper ratio (the ledger
    #: neutral plus the genome's delta), for the edges that declare one.
    #: Empty for every glyph in the shipped corpus.
    tapers: dict[str, float] = field(default_factory=dict)
    #: ``meets: seat: inside`` -- per seated edge, the multiplier on the
    #: weight law that makes the member ``share:`` of its host's width where
    #: it leaves, and ``(which end, that width in font units)``.
    seat_scales: dict[str, float] = field(default_factory=dict)
    seat_widths: dict[str, tuple[str, float]] = field(default_factory=dict)
    #: §3.4/§3.5/§3.6 -- ink-domain claims solved inside stage 5's fixed point.
    ink_targets: list["_InkTarget"] = field(default_factory=list)
    nodes: dict[str, _Anchor] = field(default_factory=dict)
    waypoints: dict[tuple[str, int], _Anchor] = field(default_factory=dict)
    tangents: dict[tuple[str, int], float] = field(default_factory=dict)
    #: Resolved terminal tangents, ``node id -> degrees``
    #: CCW from horizontal in the resolved coordinate space.  Written only for
    #: a degree-1 terminal of a curved edge that authors ``tangent:``; every
    #: other case is refused statically, so a key here is always readable by
    #: exactly one edge end.
    node_tangents: dict[str, float] = field(default_factory=dict)
    #: §3.1's ``tangent: onward`` ends: the curve runs on past them.
    onward_ends: set[str] = field(default_factory=set)
    #: The onward ends with one coordinate left to ``solve``, ``node id ->
    #: axis``: written at construction from the quadrant the end is cut from
    #: (:func:`_onward_solved_ends`).
    onward_solved: dict[str, str] = field(default_factory=dict)
    #: every ``level()`` placement, ``(dependent key, target key)``: a
    #: statement about the skeleton, so it holds after the ink pass moves its
    #: target (:func:`_follow_levels`).
    levels: list[tuple[object, object]] = field(default_factory=list)
    boxes: dict[str, dict[str, tuple[float, bool]]] = field(default_factory=dict)
    built: dict[str, curves.Construction] = field(default_factory=dict)
    diagnostics: list[Diagnostic] = field(default_factory=list)
    #: ``(node, code)`` pairs an authored cut plane has already been
    #: reported under.  The plane is resolved at three sites (the inset's
    #: contributions, the body-box check and terminal assembly) and they must
    #: agree, so they call one helper; a finding is the CLAIM's, not the call
    #: site's, and is made once.
    plane_findings: set[tuple[str, str]] = field(default_factory=set)
    #: :func:`_end_at_its_extreme`'s decision per edge, HELD while the
    #: aperture lever displaces a mouth terminal: ``edge id
    #: -> "top"|"bottom"|None``.  The decision belongs to where the
    #: description places the end; the lever's trial positions do not remake
    #: the stroke's form mid-solve.
    held_extremes: dict[str, str | None] = field(default_factory=dict)
    #: the same decision as last taken freely, which the lever holds
    extreme_decisions: dict[str, str | None] = field(default_factory=dict)
    #: :func:`_end_plane`'s cardinal per cut end, HELD while the aperture
    #: lever moves a mouth terminal: ``node id -> "horizontal"|"vertical"|
    #: "perpendicular"``.  The lever moves a stroke's end; it does not
    #: re-decide how the end is cut.
    held_planes: dict[str, str] = field(default_factory=dict)
    #: the same cardinal as last resolved freely, which the lever holds
    plane_decisions: dict[str, str] = field(default_factory=dict)
    #: ``node id -> the limit`` an ``ink_inset()`` stands the node a stated
    #: reach inside of: on that limit for the cut-plane chain (ARCHITECTURE
    #: §5.2), and the line the aperture lever moves the end along.
    inset_limits: dict[str, FrameLimit] = field(default_factory=dict)
    #: per-edge endpoint replacements, ``(edge id, "from"|"to") -> point`` —
    #: written only by an `along` seat.
    end_overrides: dict[tuple[str, str], Point] = field(default_factory=dict)
    #: endpoint re-labeling matching ``end_overrides``: the synthetic node id
    #: a re-rooted member now starts/ends at.
    end_rewrites: dict[tuple[str, str], str] = field(default_factory=dict)
    #: The ends the ``roots:`` pass owns,
    #: ``(edge id, "from"|"to") -> the node the member does NOT reach``.  Their
    #: positions live in :attr:`end_overrides` beside the `along` seat's;
    #: this map is what tells :func:`_contributions` that the member no longer
    #: stands at that node, so the node's frame inset is the host's alone.
    rail_roots: dict[tuple[str, str], str] = field(default_factory=dict)
    #: A band bowl's cut ends (:func:`_band_entry`): band node id -> where the
    #: bowl, crossing its stem's edge at the band, runs on to the stem's
    #: axis.  The node is moved there once every edge is final.
    band_entries: dict[str, Point] = field(default_factory=dict)
    #: synthetic junctions created by the offset policy, ``id -> kind``.
    synthetic_junctions: dict[str, str] = field(default_factory=dict)
    #: extra split points per edge (synthetic node ids lying ON that edge).
    extra_cuts: dict[str, list[str]] = field(default_factory=dict)
    #: §3.3 -- mouth terminals placed ``at: {derive: aperture}``: node id ->
    #: ``(host edge, is the edge's start)``.  Their host edge is constructed
    #: WITHOUT them and continued to the virtual extreme; where it is cut is
    #: :attr:`mouth_stops`, which stage 7 solves against the class table.
    derived_mouths: dict[str, tuple[str, bool]] = field(default_factory=dict)
    #: node id -> whole-path parameter on the *extended* chain where the
    #: derived mouth terminal sits.  Seeded at the last authored extreme so
    #: every earlier stage has a well-formed edge to work with.
    mouth_stops: dict[str, float] = field(default_factory=dict)
    #: the last extended chain built for each mouth edge, with the parameter
    #: of its last authored extreme -- stage 7 solves the stop on this.
    mouth_chains: dict[str, tuple["curves.Construction", bool, float]] = field(
        default_factory=dict)


# ---------------------------------------------------------------------------
# stage 4: placement resolution
# ---------------------------------------------------------------------------

@dataclass
class _Placement:
    """One anchor's description-frame components, derived ones still open.

    Stage 4 fills in every component the description states outright; stage
    4.5 fills in the derived ones — ``on``, ``solve``,
    ``level()`` — and only then is the anchor built.  Keeping the two halves
    in *description-frame* units means a solved component reports the frame
    limit it lands on by exactly the rule an authored one does.
    """

    desc: dict[str, float | None]
    metric: dict[str, bool]
    #: Whether this component may report a frame limit.  An ink-domain value
    #: (§3.4/§3.6) states the ink extreme itself, so the frame-limit inset --
    #: whose whole job is to turn a centreline placement into an ink one --
    #: must not also apply: doubling the conversion is the bug.
    limited: dict[str, bool] = field(default_factory=lambda: {"h": True,
                                                              "v": True})

    @property
    def complete(self) -> bool:
        return self.desc["h"] is not None and self.desc["v"] is not None


def _away_coordinate(glyph: _Glyph, edge_id: str, axis: str, where: str) -> float:
    """Where a ``beside()``'s ``away:`` edge sits, in description-frame units.

    The sign of a crown step is "away from the named edge's axis" (§2.7), so
    the construct needs one number for that edge -- the mean of its resolved
    anchors, or the centre of a ``loop``'s box.  It is a *sign*, not a
    position, so the mean is enough and no ordering question arises.
    """
    edge = glyph.alternate.edges.get(edge_id)
    if edge is None:
        raise ResolveError(f"{where}: beside(away: {edge_id}) names no edge")
    if edge.form == "ring" and edge_id in glyph.boxes:
        box = glyph.boxes[edge_id]
        low, high = (("left", "right") if axis == "h" else ("bottom", "top"))
        middle = 0.5 * (box[low][0] + box[high][0])
        return (glyph.frame_map.h_of(middle) if axis == "h"
                else glyph.frame_map.v_of(middle))
    coordinates: list[float] = []
    for key in derive.anchor_keys(edge):
        anchor = (glyph.nodes.get(key) if isinstance(key, str)
                  else glyph.waypoints.get(key))
        if anchor is None:
            continue
        coordinates.append(glyph.frame_map.h_of(anchor.position[0]) if axis == "h"
                           else glyph.frame_map.v_of(anchor.position[1]))
    if not coordinates:
        raise ResolveError(
            f"{where}: beside(away: {edge_id}) reads an edge none of whose "
            f"anchors is placed yet; the step's sign is undetermined (§2.7)")
    return sum(coordinates) / len(coordinates)


def _waypoint_h(glyph: _Glyph, target: str | None, where: str
                ) -> tuple[float, str]:
    """The h of the waypoint named *target*, in description-frame units, and
    the role of the edge it lies on.

    ``partway()`` reads it before any geometry is built, so the named
    waypoint's own h must be a placement that resolves on its own: a frame
    limit, a freedom, a class column -- not ``solve``, ``on()`` or another
    derived form, which would need the geometry this placement helps build.
    """
    found = role = None
    for edge in glyph.alternate.edges.values():
        for item in edge.through:
            if isinstance(item, Waypoint) and item.id == target:
                found, role = item, edge.role
    if found is None:
        raise ResolveError(f"{where}: partway(...) runs toward {target!r}, "
                           f"which names no waypoint id of this alternate")
    if found.h.kind in DERIVED_KINDS or found.h.domain == "derived":
        raise ResolveError(
            f"{where}: partway(...) runs toward {target!r}, whose h "
            f"({found.h.source}) is derived; the waypoint it reads must be "
            f"placed by its own description")
    return _describe(glyph, found.h, "h", f"{where}/{target}"), role


def _step(glyph: _Glyph, value, axis: str, where: str) -> float:
    """§2.7's lattice steps -- three frozen, one stepped by the class table."""
    form = value.form
    assert isinstance(form, StepOffset)
    if form.operator == "inboard":
        return STEP_QUANTUM if form.limit == "left" else 1.0 - STEP_QUANTUM
    if form.operator == "partway":
        # The clear width runs from the named edge's flank facing the waypoint
        # to the waypoint's own near flank, each half its stroke's weight off
        # its axis, the stroke standing upright there (both are where a bowl
        # meets its stem and where it turns down its side).
        share = _describe(glyph, form.reference, axis, f"{where}/partway")
        goal, role = _waypoint_h(glyph, form.target, f"{where}/partway")
        start = _away_coordinate(glyph, form.away, axis, f"{where}/partway")
        width = glyph.frame.body_right - glyph.frame.body_left
        sign = 1.0 if goal >= start else -1.0
        edge_role = glyph.alternate.edges[form.away].role
        near = start + sign * 0.5 * glyph.law.weight(edge_role, 90.0) / width
        far = goal - sign * 0.5 * glyph.law.weight(role, 90.0) / width
        return near + share * (far - near)
    reference = _describe(glyph, form.reference, axis, f"{where}/{form.operator}")
    if form.operator == "above":
        return reference + STEP_QUANTUM
    if form.operator == "below":
        return reference - STEP_QUANTUM
    # beside(centre, away: <edge>) -- the one stepped by class anatomy (§2.7).
    # The class table's row (b_crown_offset_over_ink_width) is an offset
    # from the INK centre over the INK width, and the ink is the body plus
    # whatever the genome's own renderer draws past it on each side (R7's
    # reach, Genome.reach).  So the step is placed where the drawn crown
    # reads the row: from the ink centre, by the row times the ink width,
    # both stated in the body frame.  A glyph drawn with no reach has its
    # ink centre on the body's and its ink width the body's, and reads
    # reference plus or minus the step exactly, as it always did.
    step = glyph.registry.class_value("crown_step", glyph.style_class)
    assert form.away is not None
    away = _away_coordinate(glyph, form.away, axis, where)
    sign = 1.0 if reference >= away else -1.0
    left, right = glyph.reach
    if axis != "h" or (left == 0.0 and right == 0.0):
        return reference + sign * step
    body = glyph.frame.body_right - glyph.frame.body_left
    centre = reference + 0.5 * (right - left) / body
    return centre + sign * step * (body + left + right) / body


def _describe(glyph: _Glyph, value, axis: str, where: str) -> float:
    """One placement in description-frame units.

    :func:`~phene_type.model.placement.resolve_placement` stays the pure
    frame/parameter reader; the forms that need *glyph* context -- a landmark
    table, a class table, another edge's axis -- resolve here, where that
    context exists.
    """
    kind = value.kind
    if kind == "scaled":
        form = value.form
        assert isinstance(form, ScaledRef)
        if axis != "v":
            raise ResolveError(f"{where}: a scaled metric ref is vertical")
        times = form.times
        if form.times_tunable is not None:
            # g's and j's tail depths are FREE-cited multipliers and
            # promote to declared DOFs.  Same rule as every other tunable --
            # the declared neutral plus the genome's delta for this FEATURE
            # name -- applied at the one style parameter that nests a scalar.
            times += glyph.tunables.get(form.times_tunable.name, 0.0)
        return glyph.frame_map.v_of_metric(form.ref) * times
    if kind == "landmark":
        form = value.form
        assert isinstance(form, LandmarkRef)
        if form.name not in glyph.landmarks:
            raise ResolveError(f"{where}: landmark {form.name!r} is not declared "
                               f"by this alternate (§4.5)")
        return glyph.landmarks[form.name]
    if kind == "norm":
        # A norm row is genome-indexed and resolves
        # HERE, where a class
        # table already resolves -- the same `glyph.style_class` lookup
        # `registry.class_value(...)` makes two branches down.  V2 §6.3's
        # error-not-silence: a class with no column refuses by name rather
        # than falling back to a grand mean the row deliberately does not
        # carry.  A genome may proceed only by setting the quantity in its own
        # overlay.
        form = value.form
        assert isinstance(form, NormColumns)
        column = form.columns.get(glyph.style_class)
        if column is None:
            raise ResolveError(
                f"{where}: norm-column-missing -- the ledger row "
                f"{form.key!r} is class-indexed and carries no column for "
                f"class {glyph.style_class!r} (it has "
                f"{sorted(form.columns)}); a genome-indexed value resolves "
                f"through the genome's own class:, and V2 §6.3 refuses "
                f"rather than falling back to a grand mean ("
                f"§1.4)")
        if form.dial is not None:
            # `correction: genome`: the genome's delta off its own class's
            # column, the arithmetic a terminal's class-indexed swell makes
            column += glyph.tunables.get(form.dial, 0.0)
        return column
    if kind == "step":
        return _step(glyph, value, axis, where)
    if kind == "attach_band":
        form = value.form
        assert isinstance(form, AttachBand)
        band = _describe(glyph, form.band, "v", f"{where}/band")
        return 1.0 - band if form.complement else band
    if kind == "tunable":
        # §2.9/§14.3: the declared neutral, plus the genome's delta for this
        # FEATURE name.  One branch, one arithmetic, no glyph identity and no
        # envelope datum anywhere on the path -- §13.0.1's rule is structural
        # here, not a discipline (F8), and §13.0.2's is too (F9).
        form = value.form
        assert isinstance(form, Tunable)
        dialled = form.default + glyph.tunables.get(form.name, 0.0)
        # `Tunable.reflected`: here, and nowhere else, is `2c - v`.
        # A settable coordinate that a `symmetry:` or a `construction:` took
        # the image of carries the centres it was reflected about; the delta
        # is added FIRST and the reflection applied to the sum, which is the
        # whole of what "the same dial, read from the other side" means.  For
        # an unreflected placement `reflected` is empty and this is the
        # identity, so §13.0.1's and §13.0.2's structural claims are untouched:
        # still no glyph identity and no envelope datum on the path.
        return reflected_value(dialled, form.reflected)
    if kind == "offset":
        # `anchor + sign(toward) * displacement`.  One
        # addition and one sign, both INSIDE the construct -- the same shape as
        # `attach:`'s `1 - band` -- and no arithmetic anywhere the description
        # can reach.  The resolver knows nothing about symmetry: the anchor was
        # bound at load, so this branch reads three fields and adds.
        form = value.form
        assert isinstance(form, Offset)
        if form.anchor is None:
            raise ResolveError(
                f"{where}: {value.source} has no anchor -- offset() displaces "
                f"from the enclosing symmetry's axis and there is no symmetry "
                f"in scope (offset-without-symmetry)")
        displacement = _describe(glyph, form.inner, axis, f"{where}/offset")
        if displacement < 0.0:
            # A4: this is the finding the coordinate reading cannot make.  A
            # negative displacement is not a moved vertex, it is a CROSSED one
            # -- w's two open counters interchanged -- and every other gate
            # would pass it.
            raise ResolveError(
                f"{where}: offset-crosses-axis -- {value.source} resolves to a "
                f"displacement of {displacement:.4f}, which is on the far side "
                f"of the axis it is measured from; the element has crossed the "
                f"symmetry, not moved along it")
        number = form.anchor + TOWARD_SIGN[form.toward] * displacement
        if axis in ("h", "v") and not (-1e-9 <= number <= 1.0 + 1e-9):
            # A4 again, and it is a DIFFERENT rule from the crossing one: the
            # frame rule bounds where the element may sit, the crossing rule
            # bounds which side of the axis it sits on.  Conflating them would
            # report the wrong one for any symmetry whose axis is not the ink
            # centre.
            raise ResolveError(
                f"{where}: offset-leaves-frame -- {value.source} resolves to "
                f"{number:.4f}, outside the ink frame [0, 1]")
        return number
    if kind == "tittle_stack":
        # §6.4: `over + gap` is the dot's foot, `+ size` its top.
        # The addition lives here, inside the construct, and nowhere in the
        # language: a tittle is a clear space and a height, said by name.
        form = value.form
        assert isinstance(form, TittleStack)
        height = (glyph.frame_map.v_of_metric(form.over)
                  + _describe(glyph, form.gap, "v", f"{where}/gap"))
        if form.size is not None:
            height += _describe(glyph, form.size, "v", f"{where}/size")
        return height
    return resolve_placement(value, axis=axis, frame=glyph.frame_map,
                             params=glyph.environment, where=where)


def _placement(glyph: _Glyph, h_value, v_value, where: str, *,
               mirror_v: bool = False) -> _Placement:
    """Resolve what stage 4 can; leave the derived components open."""
    desc: dict[str, float | None] = {}
    limited: dict[str, bool] = {}
    for axis, value in (("h", h_value), ("v", v_value)):
        limited[axis] = _in_ink_domain(glyph, value)
        if value.kind in DERIVED_KINDS or value.kind in _INK_KINDS:
            # §3.1's constraint pass and §3.5's ink pass fill these in; stage 4
            # only records that they are open.
            desc[axis] = None
            continue
        number = _describe(glyph, value, axis, where)
        if axis == "v" and mirror_v:
            number = 1.0 - number
        desc[axis] = number
    return _Placement(desc=desc,
                      metric={"h": h_value.kind == "metric",
                              "v": v_value.kind == "metric"},
                      limited=limited)


def _names_a_limit(axis: str, inner, target_desc: float) -> bool:
    """Does this ink value NAME a frame limit, or merely sit on one?

    The question that decides which of the ink domain's two solvers meets the
    claim (§4's inset, or §3.4/§3.5's measured pass).  The frame's limits have
    NAMES, so that a description can be numeral-free -- and so a frame word, a
    metric, or a freedom whose
    neutral lands on one is a claim about the *limit*, met where every other
    limit claim is met.

    An authored NUMERAL is not one of those names.  ``three``'s crown says so
    in its own comment: *the crown's ink top, measured 0.977-1.014 (mean
    0.999), IS v2 §3.4's ink(1.0)* -- a measured coordinate that happens to sit
    on the frame top, met by measurement.  The distinction is not academic: it
    is worth 0.0124 font units on that waypoint and one charstring of one draft
    build, which is the whole difference between the two solvers on the
    shipped corpus and the reason both exist.
    """
    if (inner.kind == "number" and inner.origin is None
            and inner.domain != "ink"):
        return False
    return frame_limit(axis, target_desc,
                       is_metric=inner.kind == "metric") is not None


def _in_ink_domain(glyph: _Glyph, value) -> bool:
    """May this coordinate report a frame limit?  The one domain question.

    *The* place the resolver asks which domain a coordinate is stated in, and
    it asks the DECLARATION, never the float.  Reading the float instead would
    fire the frame-limit rule on any value that happened to land on 0.0 or
    1.0, so a genome dial could change a placement's meaning -- ARCHITECTURE
    §13's k cliff.

    ``ink`` says yes; ``axis`` says no however the float resolves; ``derived``
    -- a locus, or a landmark reference -- inherits, because it states no
    coordinate of its own for a domain to be a property of.  A landmark
    inherits its declaration's; a locus inherits where stage 4.5 puts it, which
    is the resolved-value test.

    A value with NO domain cannot reach a coordinate -- the loader refuses one
    (`placement-without-domain`) and every generated placement states one -- so
    the fall-through here reads a domainless value as ink, deliberately: if
    some future generator forgets to carry a domain, the geometry it produces
    is the frame-limit reading rather than silently half a stroke off.
    """
    domain = value.domain
    if domain == "derived" and value.kind == "landmark":
        domain = glyph.landmark_domains.get(value.form.name, "axis")
    return domain != "axis"


def _anchor_of(glyph: _Glyph, placement: _Placement) -> _Anchor:
    h, v = placement.desc["h"], placement.desc["v"]
    assert h is not None and v is not None
    limits = [frame_limit("h", h, is_metric=placement.metric["h"])
              if placement.limited["h"] else None,
              frame_limit("v", v, is_metric=placement.metric["v"])
              if placement.limited["v"] else None]
    return _Anchor(position=(glyph.frame_map.x(h), glyph.frame_map.y(v)),
                   limits=tuple(limit for limit in limits if limit is not None))


def _point(glyph: _Glyph, h_value, v_value, where: str, *,
           mirror_v: bool = False) -> _Anchor:
    return _anchor_of(glyph, _placement(glyph, h_value, v_value, where,
                                        mirror_v=mirror_v))


#: The one parameter whose frame is via-opposite (ARCHITECTURE
#: decision 18, DESCRIPTION-SPEC §3.2).
_VIA_FRAMED = (("shoulder", "spring"),)


def _via_opposite_nodes(alternate: Alternate) -> frozenset[str]:
    """Nodes whose ``v`` is measured from the *top* of the frame, not the baseline.

    ``$shoulder.spring`` is a distance from the arch's **via-opposite** frame
    extreme: ``via: up`` measures from the baseline, so
    ``v = spring`` places n m h r's branch, and ``via: down`` measures from the
    frame top, so the *same* genome number places u's branch at ``1 − spring``.
    Without this the one-statement claim of ARCHITECTURE §2 is false and u's
    springing run is drawn from the wrong height: its arch spans 0.72 of the
    x-height instead of 0.28, collapsing its bottom into a V.

    This is a rule about the *parameter*, not about the letter: it fires for
    any node placed at a via-framed parameter on an arch whose ``via`` points
    down, and for nothing else.
    """
    out: set[str] = set()
    for edge in alternate.edges.values():
        if edge.form != "arch" or (edge.via or "up") != "down":
            continue
        attached = [edge.from_node, edge.to_node]
        attached += [item.node for item in edge.through
                     if isinstance(item, NodeRef)]
        for node_id in attached:
            if node_id is None:
                continue
            node = alternate.nodes.get(node_id)
            if node is None or node.at_v.kind != "param" or node.at_v.ref is None:
                continue
            if (node.at_v.ref.role, node.at_v.ref.param) in _VIA_FRAMED:
                out.add(node_id)
    return frozenset(out)


def _resolve_placements(glyph: _Glyph) -> dict[object, _Placement]:
    """Stage 4, plus the open components stage 4.5 will close."""
    alternate = glyph.alternate
    mirrored = _via_opposite_nodes(alternate)
    # §4.5: landmarks resolve at stage 4, before anything reads one.  The
    # block is a flat symbol table -- no landmark may reference another -- so
    # one pass in sorted order is the whole resolution.
    for name, landmark in sorted(alternate.landmarks.items()):
        glyph.landmarks[name] = _describe(
            glyph, landmark.value, landmark.axis,
            f"{glyph.name}/landmarks/{name}")
        glyph.landmark_domains[name] = landmark.value.domain
    open_placements: dict[object, _Placement] = {}
    for node_id, node in sorted(alternate.nodes.items()):
        if node.at_h.kind == "derive" or node.at_v.kind == "derive":
            # §3.3: the mouth terminal is not a placement at all -- it is the
            # point where the aperture cuts its own edge, and stage 7 finds
            # it.  Recording the host here is the whole of stage 4's part.
            edge_id, at_start = _terminal_edge(glyph, node_id)
            glyph.derived_mouths[node_id] = (edge_id, at_start)
            continue
        placement = _placement(glyph, node.at_h, node.at_v,
                               f"{glyph.name}/nodes/{node_id}",
                               mirror_v=node_id in mirrored)
        if node.tangent is not None and node.tangent.kind == "onward":
            glyph.onward_ends.add(node_id)
        elif node.tangent is not None:
            # §3.5: the terminal tangent is a DIRECTION, not a coordinate, so
            # it resolves here beside the placement and never enters the ink
            # fixed point -- a direction has no stroke half-width to correct.
            glyph.node_tangents[node_id] = _describe(
                glyph, node.tangent, "tangent",
                f"{glyph.name}/nodes/{node_id}/tangent")
        open_placements[node_id] = placement
        if placement.complete:
            glyph.nodes[node_id] = _anchor_of(glyph, placement)
    for edge_id, edge in sorted(alternate.edges.items()):
        for index, item in enumerate(edge.through):
            if isinstance(item, NodeRef) and item.tangent is not None:
                # a promoted crossing: the waypoint's tangent, on the node ref
                glyph.tangents[(edge_id, index)] = _describe(
                    glyph, item.tangent, "tangent",
                    f"{glyph.name}/edges/{edge_id}/through[{index}]/tangent")
            if isinstance(item, Waypoint):
                where = f"{glyph.name}/edges/{edge_id}/through[{index}]"
                placement = _placement(glyph, item.h, item.v, where)
                open_placements[(edge_id, index)] = placement
                if placement.complete:
                    glyph.waypoints[(edge_id, index)] = _anchor_of(glyph, placement)
                if item.tangent is not None:
                    glyph.tangents[(edge_id, index)] = _describe(
                        glyph, item.tangent, "tangent", f"{where}/tangent")
        if edge.box is not None:
            box: dict[str, tuple[float, bool]] = {}
            for side in ("left", "right", "top", "bottom"):
                value = getattr(edge.box, side)
                axis = "h" if side in ("left", "right") else "v"
                if value is None or value.kind in _INK_KINDS:
                    # §3.4: a side stated as an ink extreme is seeded and then
                    # solved by the ink pass; it is never a centreline value,
                    # and never a frame limit either (the limit rule exists to
                    # convert centreline to ink, and this side is already ink).
                    box[side] = (0.0, False)
                    continue
                number = _describe(glyph, value, axis,
                                   f"{glyph.name}/edges/{edge_id}/box/{side}")
                # A box side is a coordinate like any other, so whether
                # it sits on a frame limit is its DECLARED domain's answer.
                limit = (frame_limit(axis, number,
                                     is_metric=value.kind == "metric")
                         if _in_ink_domain(glyph, value) else None)
                coordinate = (glyph.frame_map.x(number) if axis == "h"
                              else glyph.frame_map.y(number))
                box[side] = (coordinate, limit is not None)
            glyph.boxes[edge_id] = box
    return open_placements


# ---------------------------------------------------------------------------
# stage 4.5: the on/solve/level constraint pass
# ---------------------------------------------------------------------------

def _solve_points(glyph: _Glyph, edge: Edge, exclude: frozenset
                  ) -> tuple[Cubic, ...]:
    """Construct an edge from its INDEPENDENT anchors (§3.1 step 2).

    Every anchor the edge is being asked to *determine* is left out: a's stem
    carries three riders all reading ``on(stem)``, and building the stem
    through them would be the three-way cycle §3.1 forbids rather than the
    one straight line the description states.  For a line this changes no
    geometry at all: a collinear interior point does not bend a polyline, so
    a tee's rider reproduces its authored coordinate exactly.
    """
    if edge.form == "ring":
        return _construct_edge(glyph, edge).cubics
    points: list[Point] = []
    keys: list[str] = []
    tangents: list[Point | None] = []
    if (edge.from_node is not None and edge.from_node not in exclude
            and edge.from_node not in glyph.derived_mouths):
        points.append(glyph.nodes[edge.from_node].position)
        keys.append("from")
        tangents.append(_terminal_tangent(glyph, edge.from_node))
    for index, item in enumerate(edge.through):
        if isinstance(item, NodeRef):
            if item.node in exclude:
                continue
            points.append(glyph.nodes[item.node].position)
            keys.append(f"through[{index}]")
            tangents.append(None)
        elif isinstance(item, Waypoint):
            key = (edge.id, index)
            if key in exclude:
                continue
            anchor = glyph.waypoints[key]
            points.append(anchor.position)
            keys.append(f"through[{index}]")
            if key in glyph.tangents:
                angle = math.radians(glyph.tangents[key])
                tangents.append((math.cos(angle), math.sin(angle)))
            else:
                axes = {limit.axis for limit in anchor.limits}
                tangents.append((0.0, 1.0) if "h" in axes
                                else (1.0, 0.0) if "v" in axes else None)
    if (edge.to_node is not None and edge.to_node not in exclude
            and edge.to_node not in glyph.derived_mouths):
        points.append(glyph.nodes[edge.to_node].position)
        keys.append("to")
        tangents.append(_terminal_tangent(glyph, edge.to_node))
    if len(points) < 2:
        raise ResolveError(
            f"{glyph.name}/edges/{edge.id}: on() asks this edge to determine "
            f"{sorted(map(repr, exclude))}, which leaves it fewer than two "
            f"independent anchors to be constructed from (§3.1)")
    exponent = _exponent(glyph, edge.role)
    if edge.form == "line":
        return curves.construct_line(points, keys,
                                     _effective_camber(glyph, edge, points)).cubics
    if edge.form == "arc":
        return curves.construct_arc(points, keys, exponent, via=edge.via).cubics
    if edge.form == "s_curve":
        tension = float(glyph.environment.get(edge.role, {}).get(
            "tension", glyph.environment["spine"]["tension"]))
        return curves.construct_scurve(points, keys, tangents, tension,
                                       _circular_ends(glyph, edge)).cubics
    raise ResolveError(f"{glyph.name}/edges/{edge.id}: on() cannot solve against "
                       f"form {edge.form!r} (§2.4)")


def _circular_ends(glyph: "_Glyph", edge: Edge) -> tuple[bool, bool]:
    """Which ends of an ``s_curve`` its ``ends: circular`` reaches: the free
    ones (degree 1), the start's and the end's (DESCRIPTION-SPEC §3.2)."""
    if edge.ends != "circular":
        return (False, False)
    return tuple(node is not None and glyph.alternate.degree(node) == 1
                 for node in (edge.from_node, edge.to_node))  # type: ignore[return-value]


def _loop_box_corner(glyph: _Glyph, edge_id: str) -> tuple[float, float,
                                                           float, float]:
    box = glyph.boxes[edge_id]
    return (box["left"][0], box["right"][0], box["bottom"][0], box["top"][0])


def _hint_position(glyph: _Glyph, constraint: derive.Constraint) -> Point:
    """Font-unit position of a ``near:`` hint (§2.4) — never geometry."""
    near = constraint.near
    assert near is not None
    if near.compass is None:
        assert near.h is not None and near.v is not None
        return (glyph.frame_map.x(near.h), glyph.frame_map.y(near.v))
    edge = glyph.alternate.edges[constraint.edge]      # type: ignore[index]
    if edge.form == "ring" and constraint.edge in glyph.boxes:
        left, right, bottom, top = _loop_box_corner(glyph, constraint.edge)
    else:
        cubics = _solve_points(glyph, edge, constraint.exclude)
        xs = [p[0] for cubic in cubics for p in cubic]
        ys = [p[1] for cubic in cubics for p in cubic]
        left, right, bottom, top = min(xs), max(xs), min(ys), max(ys)
    word = near.compass
    x = (left if "left" in word else right if "right" in word
         else 0.5 * (left + right))
    y = (top if "top" in word else bottom if "bottom" in word
         else 0.5 * (bottom + top))
    return (x, y)


#: Samples per cubic used to bracket the ray crossing on a ring, then
#: bisections per bracket.  The same shape and the same reasoning as
#: ``derive.iso_roots``: 200 bisections of a unit interval reach double
#: precision long before the last one, so the solved point agrees with a
#: closed form to ~1e-12 and the build is reproducible bit for bit.
_AROUND_SAMPLES = 64
_AROUND_BISECTIONS = 200


def _effective_around(glyph: _Glyph, constraint: derive.Constraint) -> float:
    """The declared ring angle in degrees, with the genome's delta folded in.

    A ``dof()`` carries its neutral from the ledger row its binding names and
    the genome moves it by a delta on the FEATURE name -- exactly as
    ``camber:`` and ``angle:`` do, and through the same ``tunables:`` channel,
    so no consumer of the angle knows a tunable was involved.
    """
    angle = constraint.around
    assert angle is not None
    form = angle.form
    if isinstance(form, Tunable):
        return float(form.default) + glyph.tunables.get(form.name, 0.0)
    assert angle.number is not None
    return float(angle.number)


def _around_point(glyph: _Glyph, edge: Edge, degrees: float, *,
                  where: str, cubics=None) -> Point:
    """The point of ``edge``'s constructed ring at ``degrees`` round it.

    The angle is measured in the ring's own **normalised frame** -- its box
    mapped to the unit square, origin at the box centre -- counter-clockwise
    from the box's right edge.  Normalised, because the description frame is
    anisotropic and the frame map is affine per axis: normalised coordinates
    are invariant under exactly that class of map, so one declared number
    means the same place on a ring of any proportion, at any upm.

    The crossing is found on the CONSTRUCTED centreline rather than on the
    ideal superellipse, so the node lands on the host's own path to double
    precision and not merely near it.

    Uniqueness is asserted, not assumed: a ring whose
    centreline the ray crosses more than once is a ``ResolveError`` naming the
    edge.  A nearest-crossing fallback would put back the tie-break that
    ``near:`` was, which is the whole thing this construct removed.
    """
    if edge.form != "ring":
        raise ResolveError(f"{where}: around: is an angle round a ring, and "
                           f"{edge.id!r} is a {edge.form!r}")
    _box, sides = _ring_sides(glyph, edge)
    centre = (0.5 * (sides["left"] + sides["right"]),
              0.5 * (sides["bottom"] + sides["top"]))
    half = (0.5 * (sides["right"] - sides["left"]),
            0.5 * (sides["top"] - sides["bottom"]))
    if abs(half[0]) < 1e-9 or abs(half[1]) < 1e-9:
        raise ResolveError(
            f"{where}: {edge.id!r}'s box is degenerate on one axis, so it has "
            f"no normalised frame and no angle round it (around-degenerate)")
    if cubics is None:
        cubics = curves.construct_ring(sides["left"], sides["right"],
                                       sides["top"], sides["bottom"],
                                       _exponent(glyph, edge.role)).cubics
    target = math.radians(degrees % 360.0)

    def residual(index: int, t: float) -> float:
        x, y = cubic_point(cubics[index], t)
        angle = math.atan2((y - centre[1]) / half[1], (x - centre[0]) / half[0])
        # Signed difference wrapped into (-pi, pi], so the root is the
        # crossing of the ray and not of its opposite.
        return (angle - target + math.pi) % (2.0 * math.pi) - math.pi

    roots: list[Point] = []
    for index in range(len(cubics)):
        previous_t = 0.0
        previous = residual(index, 0.0)
        for step in range(1, _AROUND_SAMPLES + 1):
            t = step / _AROUND_SAMPLES
            current = residual(index, t)
            if previous == 0.0:
                roots.append(cubic_point(cubics[index], previous_t))
            elif previous * current < 0.0 and abs(previous - current) < math.pi:
                low, high = previous_t, t
                low_value = previous
                for _ in range(_AROUND_BISECTIONS):
                    middle = 0.5 * (low + high)
                    value = residual(index, middle)
                    if low_value * value <= 0.0:
                        high = middle
                    else:
                        low, low_value = middle, value
                roots.append(cubic_point(cubics[index], 0.5 * (low + high)))
            previous_t, previous = t, current
    merged: list[Point] = []
    for point in roots:
        if not any(distance(point, other) < 1e-6 for other in merged):
            merged.append(point)
    if not merged:
        raise ResolveError(
            f"{where}: the ray at {degrees:.4f} degrees does not meet "
            f"{edge.id!r}'s centreline (around-no-crossing)")
    if len(merged) > 1:
        raise ResolveError(
            f"{where}: the ray at {degrees:.4f} degrees meets {edge.id!r}'s "
            f"centreline at {len(merged)} points, so the angle names no one "
            f"place on it; a re-entrant ring has no single crossing and this "
            f"construct will not pick one (around-not-unique)")
    return merged[0]


def _bow_reflects(reflected: Sequence[str], points: Sequence[Point]) -> bool:
    """Whether a ``construction:`` negated this bow.

    :class:`~phene_type.model.placement_constructs.Camber`'s sign is canonical:
    positive is the left-hand side of the chord *directed from its lower endpoint to its
    upper one*, ties broken left-to-right.  That rule fixes the deviation's
    physical direction whatever the slope -- ``curves.bow_normal`` returns
    ``(-dy, dx)/L`` with ``dy > 0`` on any chord that is not horizontal, so a
    positive bow always leaves the chord toward **-x**; on a horizontal chord
    ``dy`` is 0 and ``dx > 0``, so it always leaves toward **+y**.

    A reflection therefore negates the bow exactly when it reflects the axis
    the deviation lies along, and the transform's handedness and its reversal
    of the canonical direction fall out of that one statement:

    ==============  ================  ============
    transform       chord not horiz.  chord horiz.
    ==============  ================  ============
    ``mirror-h``    negated           unchanged
    ``mirror-v``    unchanged         negated
    ``rotate180``   negated           negated
    ``reframe(*)``  unchanged         unchanged
    ==============  ================  ============

    The horizontal test is ``bow_normal``'s own tie-break, character for
    character, so the parity and the normal can never disagree about which
    case a chord is in.
    """
    if not reflected:
        return False
    horizontal = points[0][1] == points[-1][1]
    return ("v" in reflected) if horizontal else ("h" in reflected)


def _effective_camber(glyph: _Glyph, edge: Edge, points: Sequence[Point]) -> float:
    """An edge's ``camber:`` with the genome's tunable delta folded in (§14.3).

    Zero -- the straight line -- for every edge that declares none, which is
    every edge in the corpus but one.  That is the whole point of putting the
    DOF on the declaration instead of on the ``arm``/``leg`` roles: the
    references draw v w x y z k A V W X Y Z N with ruler-straight limbs, and a
    role-grain dial would bow all of them to bend one seven.

    The genome's delta is added to the AUTHORED magnitude and the
    construction's reflection is applied to the sum, which is the only order
    that keeps a turned glyph the source's own picture: negating the neutral
    alone would leave the genome's delta bending the image the wrong way.
    """
    bow = edge.camber
    if bow is None:
        return 0.0
    ratio = float(bow.ratio)
    if bow.tunable is not None:
        ratio += glyph.tunables.get(bow.tunable.name, 0.0)
    if _bow_reflects(bow.reflected, points):
        ratio = -ratio
    return ratio


def _effective_angle(glyph: _Glyph, angle):
    """An ``angle:`` with the genome's tunable delta folded in (§3.2/§14.3).

    A ``tunable`` angle carries its declared neutral in ``degrees``; the
    genome's delta for that FEATURE name is added here, once, so every
    consumer of the angle sees one number and no consumer knows a tunable was
    involved.  Nothing else about the resolution changes.
    """
    if angle is None or angle.kind != "tunable" or angle.tunable is None:
        return angle
    delta = glyph.tunables.get(angle.tunable.name, 0.0)
    if not delta:
        return angle
    import dataclasses as _dc
    return _dc.replace(angle, degrees=float(angle.degrees or 0.0) + delta)


def _apply_constraint(glyph: _Glyph, placements: Mapping[object, _Placement],
                      constraint: derive.Constraint) -> None:
    """Solve one constraint and write its answer into the open placements."""
    alternate = glyph.alternate
    frame_map = glyph.frame_map

    def write(key: object, axis: str, coordinate: float) -> None:
        placement = placements[key]
        placement.desc[axis] = (frame_map.h_of(coordinate) if axis == "h"
                                else frame_map.v_of(coordinate))
        placement.metric[axis] = False

    if constraint.kind == "level":
        # §2.10: the v of the named node, BY REFERENCE -- the authored v, not
        # the inset one, because the ink inset is a later, ink-domain
        # correction and "level with" is a statement about the skeleton.
        (key, axis), = constraint.dofs
        (target, _), = constraint.needs
        height = placements[target].desc["v"]
        if height is None:
            raise ResolveError(f"{constraint.where}: {constraint.source} reads a "
                               f"height that is not resolved yet")
        placements[key].desc[axis] = height
        placements[key].metric[axis] = placements[target].metric["v"]
        glyph.levels.append((key, target))
        return

    if constraint.kind == "onward":
        # §3.1: the quadrant the end is cut from exists only once the arc's
        # anchors are inset, so the coordinate is written at construction
        # (`_onward_solved_ends`); until then it stands at its neighbouring
        # anchor's.
        (key, axis), = constraint.dofs
        edge = alternate.edges[constraint.edge]        # type: ignore[index]
        keys = derive.anchor_keys(edge)
        neighbour = keys[1] if keys[0] == key else keys[-2]
        placements[key].desc[axis] = placements[neighbour].desc[axis]
        placements[key].metric[axis] = False
        # The solved coordinate is where the curve reaches the stated one,
        # not a frame limit: borrowed from a neighbour on a limit, it would
        # stand the end on a limit it leaves, and the corner rule would cut
        # it on that line's plane (the slab r's arm, on the x-line it falls
        # away from at 34 degrees).
        placements[key].limited[axis] = False
        glyph.onward_solved[key] = axis
        return

    if constraint.kind == "along":
        # Solved in the DESCRIPTION frame, not in font
        # units: the description frame is anisotropic but the frame map is
        # AFFINE, so a collinearity carries into font units unchanged -- which
        # is exactly why along() is genome-independent where a frozen angle: is
        # genome-dependent (a collinearity is preserved by an affine map; a
        # direction is not).  Writing desc[] directly also keeps the solved
        # float free of a font-unit round trip, which is what the byte-identity
        # claim rests on.
        (key, axis), = constraint.dofs
        other_axis = "v" if axis == "h" else "h"
        edge = alternate.edges[constraint.edge]        # type: ignore[index]
        points: list[tuple[float, float]] = []
        for point_key in derive.carrier_keys(edge, key):
            placement = placements.get(point_key)
            if placement is None:
                continue
            h, v = placement.desc["h"], placement.desc["v"]
            if h is None or v is None:
                raise ResolveError(
                    f"{constraint.where}: {constraint.source} reads a carrier "
                    f"point that is not resolved yet")
            points.append((h, v))
        if len(points) < 2:
            raise ResolveError(
                f"{constraint.where}: {constraint.source} has fewer than two "
                f"other fixed points and determines no carrier "
                f"(along-underdetermined)")
        (x0, y0), (x1, y1) = points[0], points[1]
        index = 0 if axis == "h" else 1
        other_index = 1 - index
        carrier = ((x0, y0), (x1, y1))
        span = math.hypot(x1 - x0, y1 - y0)
        for extra in points[2:]:
            # The remaining fixed points must lie ON the carrier, or the edge
            # is not a line and the "continued" reading is false.  Same
            # constant and same computation as the static collinearity check.
            deviation = (abs((x1 - x0) * (y0 - extra[1])
                             - (x0 - extra[0]) * (y1 - y0)) / span
                         if span > 1e-12 else math.hypot(extra[0] - x0,
                                                         extra[1] - y0))
            if deviation > derive.CARRIER_TOLERANCE:
                raise ResolveError(
                    f"{constraint.where}: along-carrier-not-a-line -- a fixed "
                    f"point of edge {constraint.edge!r} lies {deviation:.3f} "
                    f"off the line through the other two (tolerance "
                    f"{derive.CARRIER_TOLERANCE}); {constraint.source} names a "
                    f"carrier that is not one")
        known = placements[key].desc[other_axis]
        assert known is not None
        denominator = carrier[1][other_index] - carrier[0][other_index]
        if abs(denominator) < 1e-12:
            raise ResolveError(
                f"{constraint.where}: along-degenerate -- the carrier of "
                f"{constraint.edge!r} runs parallel to the {other_axis!r} "
                f"level set, so {constraint.source} has no solution (or "
                f"infinitely many)")
        placements[key].desc[axis] = (
            carrier[0][index]
            + (known - carrier[0][other_index])
            * (carrier[1][index] - carrier[0][index]) / denominator)
        placements[key].metric[axis] = False
        return

    if constraint.kind == "angle":
        (node_id, axis), = constraint.dofs
        edge = alternate.edges[constraint.edge]        # type: ignore[index]
        direction = derive.direction_of(_effective_angle(glyph, edge.angle))
        if direction is None:
            raise ResolveError(f"{constraint.where}: angle {constraint.source!r} "
                               f"has no resolved direction")
        other = edge.to_node if node_id == edge.from_node else edge.from_node
        origin = glyph.nodes[other].position          # type: ignore[index]
        known_axis = "v" if axis == "h" else "h"
        known = placements[node_id].desc[known_axis]
        assert known is not None
        known_index = 0 if known_axis == "h" else 1
        target_index = 1 - known_index
        known_coordinate = (frame_map.x(known) if known_axis == "h"
                            else frame_map.y(known))
        if abs(direction[known_index]) < 1e-12:
            raise ResolveError(
                f"{constraint.where}: an edge at {constraint.source!r} runs "
                f"parallel to the {known_axis!r} iso-line, so it determines no "
                f"{axis!r} from it (§2.5 well-posedness)")
        travel = (known_coordinate - origin[known_index]) / direction[known_index]
        write(node_id, axis,
              origin[target_index] + travel * direction[target_index])
        return

    edge = alternate.edges[constraint.edge]            # type: ignore[index]

    if constraint.kind == "around":
        # `meets: {at: N, host: R, around: dof(f)}` -- WHERE ROUND the
        # ring the member leaves it, declared, not solved from a hint.
        key = constraint.dofs[0][0]
        position = _around_point(glyph, edge, _effective_around(glyph, constraint),
                                 where=constraint.where)
        write(key, "h", position[0])
        write(key, "v", position[1])
        return

    if constraint.kind == "on-both":
        key = constraint.dofs[0][0]
        position = _hint_position(glyph, constraint)
        if not constraint.deferred:
            position = derive.project(position,
                                      _solve_points(glyph, edge,
                                                    constraint.exclude))
        write(key, "h", position[0])
        write(key, "v", position[1])
        return

    (key, axis), = constraint.dofs
    other_axis = "v" if axis == "h" else "h"
    known = placements[key].desc[other_axis]
    assert known is not None
    known_coordinate = (frame_map.x(known) if other_axis == "h"
                        else frame_map.y(known))
    cubics = _solve_points(glyph, edge, constraint.exclude)
    roots = derive.iso_roots(cubics, 0 if other_axis == "h" else 1,
                             known_coordinate)
    if not roots:
        handover = _band_handover(glyph, key, edge, other_axis, known_coordinate)
        if handover is not None:
            write(key, "h", handover[0])
            write(key, "v", handover[1])
            return
        raise ResolveError(
            f"{constraint.where}: {constraint.source} has no solution — the "
            f"{other_axis} = {known:.4f} line does not meet edge "
            f"{constraint.edge!r} inside its own parameter range (§2.4 limits)")
    if len(roots) > 1:
        if constraint.near is None:
            raise ResolveError(
                f"{constraint.where}: {constraint.source} meets edge "
                f"{constraint.edge!r} at {len(roots)} points and no near: hint "
                f"says which; the derivation is not unique (§2.4, §2.0 item 13)")
        hint = _hint_position(glyph, constraint)
        roots = [min(roots, key=lambda root: distance(root[1], hint))]
    write(key, axis, roots[0][1][0 if axis == "h" else 1])


def _band_handover(glyph: _Glyph, key: object, host: Edge, axis: str,
                   level: float) -> Point | None:
    """Where a band node stands when its level falls past its host's end.

    **A band node stands on its host edge; where the band's level falls
    beyond the end at which the host runs on tangentially into another
    stroke, the node stands at that end.**  The stroke the host hands over
    to is not the host: a bowl attached by a band attaches to its stem, never
    to what the stem turns into (DESCRIPTION-SPEC §3.3).  Every population
    face that draws a stem turning into a tail below a band bowl enters the
    bowl above the turn, by 0.026-0.259 of the x-height, and the band's
    lowest entries (0.044-0.062) come from faces that draw no such stem.

    Returns the end's position, or ``None`` when ``key`` is not a node a band
    generated on ``host``, or the level does not lie beyond a tangent end
    (the caller then refuses as before).
    """
    alternate = glyph.alternate
    if not any(block.band is not None and block.band.host == host.id
               and key in (edge.from_node, edge.to_node)
               for edge in alternate.edges.values() for block in edge.meets):
        return None
    if host.from_node is None or host.to_node is None:
        return None
    index = 0 if axis == "h" else 1
    ends = [glyph.nodes[n].position for n in (host.from_node, host.to_node)]
    for node_id, here, there in ((host.from_node, ends[0], ends[1]),
                                 (host.to_node, ends[1], ends[0])):
        beyond = (level - here[index]) * (here[index] - there[index]) > 0.0
        if not beyond or alternate.nodes[node_id].junction != "tangent":
            continue
        onward = [edge_id for edge_id, edge in alternate.edges.items()
                  if edge_id != host.id
                  and node_id in (edge.from_node, edge.to_node)]
        if onward:
            return here
    return None


def _publish(glyph: _Glyph, placements: Mapping[object, _Placement]) -> None:
    """Turn every complete placement into the anchor the constructors read."""
    for key, placement in sorted(placements.items(), key=repr):
        if not placement.complete:
            continue
        anchor = _anchor_of(glyph, placement)
        if isinstance(key, str):
            glyph.nodes[key] = anchor
        else:
            glyph.waypoints[key] = anchor


def _solve_derived(glyph: _Glyph, placements: dict[object, _Placement]) -> None:
    """Stage 4.5: build the dependency graph, check it, solve it (§3.1)."""
    prefix = f"{glyph.name}/"
    constraints, problems = derive.collect(glyph.alternate, prefix=prefix)
    owned = derive.derived_dofs(glyph.alternate)
    sequence, cycle = derive.order(constraints, owned, prefix=prefix)
    problems = problems + cycle
    errors = [d for d in problems if d.severity == "error"]
    glyph.diagnostics.extend(problems)
    if errors:
        raise ResolveError(f"{errors[0].where}: {errors[0].message}")
    for constraint in sequence:
        _apply_constraint(glyph, placements, constraint)
        for key, _axis in constraint.dofs:
            placement = placements[key]
            if not placement.complete:
                continue
            anchor = _anchor_of(glyph, placement)
            if isinstance(key, str):
                glyph.nodes[key] = anchor
            else:
                glyph.waypoints[key] = anchor


# ---------------------------------------------------------------------------
# stage 4.5, second half: about: extent -- the turn's CENTRE
# ---------------------------------------------------------------------------

def _node_extent(glyph: _Glyph) -> dict[str, tuple[float, float]]:
    """The min and max of one alternate's resolved NODE positions, per axis.

    In the **description frame**, and over **centrelines, not ink**.
    That choice is the design's, and it is load-bearing
    rather than incidental: an ink-domain extent would make a turn's centre
    depend on the weight law and therefore on the genome's ``contrast``, and a
    ``taper:`` would move it -- so ``about: extent`` would move a mark between
    genomes whose structure did not change.  A centreline extent depends only
    on placements.

    The cost is computed rather than hidden: for a mark whose two ends carry
    different stroke widths -- which is every mark that declares a ``taper:``
    -- the centreline mid-extent is not the ink mid-extent, and the image's
    ink band is displaced from the source's by half the difference of the two
    end widths.  For the quote at r = 0.5392 and a tittle weight of 88 that is
    (88 - 47.5)/2 = **20.3 units**, and §4/B2 rules that it is to be
    **measured at adoption, not predicted**.
    """
    out: dict[str, tuple[float, float]] = {}
    if not glyph.nodes:
        return out
    xs = [anchor.position[0] for anchor in glyph.nodes.values()]
    ys = [anchor.position[1] for anchor in glyph.nodes.values()]
    out["h"] = (glyph.frame_map.h_of(min(xs)), glyph.frame_map.h_of(max(xs)))
    out["v"] = (glyph.frame_map.v_of(min(ys)), glyph.frame_map.v_of(max(ys)))
    return out


def _overridden(construction) -> set[str]:
    """Every component a construction re-places in the image's own frame.

    ``overrides:`` are applied at expansion, against the image, so they state
    an ABSOLUTE placement in the image's frame -- which is what §3.4 means by
    "overrides: are applied **after** the translation".  A translated override
    would read as a relative nudge, which is not what an author writes.
    """
    return {override.target
            for override in construction.overrides.values()}


def _turn_about_extent(glyph: _Glyph, construction, extent) -> None:
    """§3.4: the image, translated rigidly onto the source's own band.

    Expansion has already produced the ``frame``-centred image (a coordinate
    on a reflected axis went to ``1 - v``).  This adds the one displacement
    that puts the image's band back where the source's is::

        delta_axis = 2 * (c_source_axis - 0.5)      in frame units

    per reflected axis, once, applied to every node, waypoint and landmark of
    the image.

    **Why a rigid translation and not a per-node rewrite.**  A rigid
    translation is the *only* operation that leaves every relative statement in
    the image intact: ``on()``, ``along()``, ``level()``, ``offset()``,
    landmarks, ``same:`` ratios, counter bounds and ``taper:`` all travel with
    it untouched, because none of them is a frame absolute.  A per-node rewrite
    would have to decide what a translated ``on(edge)`` means, and the answer
    is "the same edge", which is what doing nothing already gives.

    **Why here and not at expansion.**  ``transform_alternate`` runs at corpus
    load, where no placement has resolved and no extent exists.  This is the
    **second** stage crossing a ``construction:`` performs -- a load-time
    renaming-and-reflection, and a resolve-time rigid translation whose
    magnitude is the source's own resolved extent -- and enumerating the two
    is the discipline (§4/B5).  Acyclicity is free: chains are refused, so the
    source is never itself derived and the dependency terminates in one step.
    """
    axes = TRANSFORM_AXES.get(construction.transform, ())
    skip = _overridden(construction)
    where = f"{glyph.name}/construction/about"
    frame_deltas: dict[str, float] = {}
    for axis in axes:
        band = extent.get(axis)
        if band is None:
            continue
        lo, hi = band
        if abs(hi - lo) <= 1e-9:
            glyph.diagnostics.append(Diagnostic(
                "error", "turn-about-a-degenerate-extent", where,
                f"the source's own extent along {axis!r} is "
                f"{abs(hi - lo):.2e} frame units -- every node on one line -- "
                f"so the centre is defined and the reflection is the "
                f"identity; an author writing about: extent here means "
                f"something else, most likely the INK extent, which §3.4 "
                f"refuses for a reason (§3.8)"))
            return
        frame_deltas[axis] = 2.0 * (0.5 * (lo + hi) - 0.5)
    if not frame_deltas:
        return
    dx = frame_deltas.get("h", 0.0) * _span_of(glyph, "h")
    dy = frame_deltas.get("v", 0.0) * _span_of(glyph, "v")

    def move(anchor: _Anchor) -> None:
        anchor.position = (anchor.position[0] + dx, anchor.position[1] + dy)
        if anchor.authored is not None:
            anchor.authored = (anchor.authored[0] + dx, anchor.authored[1] + dy)

    for node_id, anchor in sorted(glyph.nodes.items()):
        if node_id not in skip:
            move(anchor)
    overridden_waypoints = set()
    for edge_id, edge in sorted(glyph.alternate.edges.items()):
        for index, item in enumerate(edge.through):
            names = {f"{edge_id}#{index}"}
            item_id = getattr(item, "id", None)
            if item_id is not None:
                names.add(item_id)
            if names & skip:
                overridden_waypoints.add((edge_id, index))
    for key, anchor in sorted(glyph.waypoints.items()):
        if key not in overridden_waypoints:
            move(anchor)
    for name in sorted(glyph.landmarks):
        # A landmark is a single-axis description-frame coordinate; it travels
        # with the band it names, on its own axis only.
        axis = glyph.alternate.landmarks[name].axis
        if axis in frame_deltas:
            glyph.landmarks[name] += frame_deltas[axis]
    for target in glyph.ink_targets:
        if target.axis in frame_deltas:
            target.target += (dx if target.axis == "h" else dy)


def _span_of(glyph: _Glyph, axis: str) -> float:
    """Font units spanned by one description-frame unit on ``axis``."""
    if axis == "h":
        return glyph.frame.body_right - glyph.frame.body_left
    return glyph.frame_map.span



# ---------------------------------------------------------------------------
# stage 5: centerline construction
# ---------------------------------------------------------------------------

def _edge_points(glyph: _Glyph, edge: Edge) -> tuple[list[Point], list[str]]:
    points: list[Point] = []
    keys: list[str] = []
    if edge.from_node is not None and edge.from_node not in glyph.derived_mouths:
        override = glyph.end_overrides.get((edge.id, "from"))
        points.append(override if override is not None
                      else glyph.nodes[edge.from_node].position)
        keys.append("from")
    for index, item in enumerate(edge.through):
        if isinstance(item, NodeRef):
            points.append(glyph.nodes[item.node].position)
        else:
            points.append(glyph.waypoints[(edge.id, index)].position)
        keys.append(f"through[{index}]")
    if edge.to_node is not None and edge.to_node not in glyph.derived_mouths:
        override = glyph.end_overrides.get((edge.id, "to"))
        points.append(override if override is not None
                      else glyph.nodes[edge.to_node].position)
        keys.append("to")
    return points, keys


def _arc_limit_kinds(glyph: _Glyph, edge: Edge, keys: Sequence[str]
                     ) -> dict[int, str]:
    """The extreme kind an arc's interior point on the body box's side states.

    The body box's left and right edges are HARD limits: nominal ink never
    crosses them (DESCRIPTION-SPEC §2, ruling B; ``ink-outside-body-box`` is
    an error).  So a waypoint authored on exactly one of them, and on no
    horizontal line, is the arc's x-extreme against it and its tangent is
    vertical -- the reading :func:`_scurve_tangents` makes.  Left to the
    neighbour chord instead, the classification turned on the glyph's
    proportions: two's head, whose waypoint sits on the right edge above its
    shoulder, read as a y-extreme once the glyph was wide for its head's
    height (both serif drafts), took a horizontal tangent there, was inset by
    nothing and drew its ink half a stroke past the body box, where the
    renderer cut it flat.  A horizontal metric line is NOT such a limit -- a
    comma's tail runs through the baseline and on below it -- so a point on
    one stays the chord's, as does a point on two limits (a corner).
    """
    out: dict[int, str] = {}
    for index, key in enumerate(keys):
        if not key.startswith("through[") or index in (0, len(keys) - 1):
            continue
        position = int(key[len("through["):-1])
        item = edge.through[position]
        if isinstance(item, NodeRef):
            anchor = glyph.nodes.get(item.node)
        else:
            anchor = glyph.waypoints.get((edge.id, position))
        if anchor is None:
            continue
        axes = {limit.axis for limit in anchor.limits}
        if axes == {"h"}:
            out[index] = "x"
    return out


def _exponent(glyph: _Glyph, role: str) -> float:
    return squareness_exponent(role_squareness(role, glyph.environment))


def _scurve_tangents(glyph: _Glyph, edge: Edge, points: Sequence[Point]
                     ) -> list[Point | None]:
    """Authored tangents, frame-limit tangents, or ``None`` for chord-derived.

    A waypoint sitting on a frame limit *is* an ink extreme, so its tangent is
    perpendicular to that limit — this is what pins s's width to its
    width instead of letting tension decide it (§11.11).
    """
    tangents: list[Point | None] = []
    if edge.from_node is not None:
        tangents.append(_terminal_tangent(glyph, edge.from_node))
    for position, item in enumerate(edge.through):
        key = (edge.id, position)
        if isinstance(item, NodeRef) and key in glyph.tangents:
            angle = math.radians(glyph.tangents[key])   # a promoted crossing
            tangents.append((math.cos(angle), math.sin(angle)))
        elif isinstance(item, NodeRef) and item.tangent is None \
                and item.node in glyph.nodes:
            # a promoted crossing on a frame limit (the s's crown at `top`)
            # is the ink extreme the waypoint was, and keeps its tangent
            axes = {limit.axis for limit in glyph.nodes[item.node].limits}
            if "h" in axes:
                tangents.append((0.0, 1.0))
            elif "v" in axes:
                tangents.append((1.0, 0.0))
            else:
                tangents.append(None)
        elif isinstance(item, Waypoint):
            if key in glyph.tangents:
                angle = math.radians(glyph.tangents[key])
                tangents.append((math.cos(angle), math.sin(angle)))
            else:
                limits = glyph.waypoints[key].limits
                axes = {limit.axis for limit in limits}
                if "h" in axes:
                    tangents.append((0.0, 1.0))
                elif "v" in axes:
                    tangents.append((1.0, 0.0))
                else:
                    tangents.append(None)
        else:
            tangents.append(None)
    if edge.to_node is not None:
        tangents.append(_terminal_tangent(glyph, edge.to_node))
    return tangents


def _terminal_tangent(glyph: _Glyph, node_id: str) -> Point | None:
    """§3.9's authored terminal tangent as a unit vector, or ``None``.

    This is the whole of the construct's resolver seam.  ``construct_scurve``
    already resolves an authored tangent at *any* index of its chain -- the
    loop that builds ``resolved`` reads ``tangents[index]`` for every one --
    so the endpoints were reachable all along and only the door was missing.
    Where nothing is authored the ``None`` goes through and ``_end_tangent``
    derives the direction from the neighbouring chord, exactly as before.
    """
    degrees = glyph.node_tangents.get(node_id)
    if degrees is None:
        return None
    angle = math.radians(degrees)
    return (math.cos(angle), math.sin(angle))


def _through_stroke_tangent(glyph: _Glyph, node_id: str, toward: Point
                            ) -> Point | None:
    """Tangent of the stroke passing *through* ``node_id``, oriented at ``toward``."""
    for edge_id, edge in sorted(glyph.alternate.edges.items()):
        for index, item in enumerate(edge.through):
            if not isinstance(item, NodeRef) or item.node != node_id:
                continue
            construction = glyph.built.get(edge_id)
            if construction is None:
                continue
            parameter = construction.anchors.get(f"through[{index}]")
            if parameter is None:
                continue
            tangent = _tangent_at(construction.cubics, parameter)
            if tangent[0] * toward[0] + tangent[1] * toward[1] < 0.0:
                tangent = (-tangent[0], -tangent[1])
            return normalize(tangent)
    return None


#: A loop box side has to miss the body box by more than this many font units
#: before the clamp is worth a diagnostic (rounding, not a design statement).
_LOOP_BOX_SLACK = 0.5


def _warn_loop_box_clamped(glyph: _Glyph, edge: Edge,
                           box: Mapping[str, tuple[float, bool]],
                           sides: Mapping[str, float]) -> None:
    """Warn once when the frame, not the author, decides a loop box side.

    A ``loop`` is the one form whose extent is declared as a box rather than
    as nodes, and the §4 limit rule silently rewrites any side that sits on a
    frame limit (inset by half the local weight) — and silently *accepts* a
    side the author put past one, where the ink then lands outside the body
    box and the §7.3 frame obligation makes the renderer trim it back.  Either
    way the constructed loop is not the declared one and nothing said so.  One
    warning per edge, naming every side involved.
    """
    limits = {
        "left": (glyph.frame.body_left, -1.0),
        "right": (glyph.frame.body_right, 1.0),
        "bottom": (glyph.frame.descender, -1.0),
        "top": (glyph.frame.ascender, 1.0),
    }
    escaped: list[str] = []
    for side, (value, _is_limit) in sorted(box.items()):
        limit, outward = limits[side]
        if (value - limit) * outward > _LOOP_BOX_SLACK:
            escaped.append(f"{side} authored at {value:.1f} past the frame "
                           f"limit {limit:.1f}")
    if not escaped:
        return
    where = f"{glyph.name}/edges/{edge.id}"
    if any(d.code == "loop-box-clamped" and d.where == where
           for d in glyph.diagnostics):
        return          # construction is re-run by the inset fixed point; warn once
    glyph.diagnostics.append(Diagnostic(
        "warning", "loop-box-clamped", where,
        "loop box side(s) clamped by the frame: " + "; ".join(escaped)
        + f" — the constructed box is "
        f"[{sides['left']:.1f}, {sides['right']:.1f}] x "
        f"[{sides['bottom']:.1f}, {sides['top']:.1f}], not the declared one "
        f"(ARCHITECTURE §4 loop-box limit rule, §7.3 frame obligation)"))


def _ring_sides(glyph: _Glyph, edge: Edge) -> tuple[dict, dict]:
    """A ring's ``(box, inset sides)`` in font units -- what it is built from.

    Split out of :func:`_construct_edge` so that stage 4.5 can read it before
    any geometry exists.  **That is what makes ``meets: around:`` acyclic**: a
    ring's centreline is a function of its box and its role's exponent and of
    nothing else (:func:`curves.construct_ring` takes four numbers), so the
    angle a node is declared at can be solved against the host even where the
    host lists that very node in its ``through:``.
    """
    box = glyph.boxes.get(edge.id)
    if box is None:
        span = glyph.frame_map.span
        box = {"left": (glyph.frame.body_left, True),
               "right": (glyph.frame.body_right, True),
               "top": (glyph.frame.baseline + span, True),
               "bottom": (glyph.frame.baseline, True)}
    sides = {}
    for side, (value, is_limit) in box.items():
        inset = 0.0
        if is_limit:
            vertical = side in ("left", "right")
            weight = glyph.law.weight(edge.role, 90.0 if vertical else 0.0)
            inset = weight / 2.0
        sign = -1.0 if side in ("right", "top") else 1.0
        sides[side] = value + sign * inset
    return box, sides


def _construct_edge(glyph: _Glyph, edge: Edge) -> curves.Construction:
    role = edge.role
    exponent = _exponent(glyph, role)
    if edge.form == "ring":
        box, sides = _ring_sides(glyph, edge)
        _warn_loop_box_clamped(glyph, edge, box, sides)
        return curves.construct_ring(sides["left"], sides["right"], sides["top"],
                                     sides["bottom"], exponent)
    points, keys = _edge_points(glyph, edge)
    if edge.form == "line":
        return curves.construct_line(points, keys,
                                     _effective_camber(glyph, edge, points))
    if edge.form == "arc":
        mouth = _mouth_of(glyph, edge)
        if mouth is not None:
            _refuse_departure_on_a_mouth(glyph, edge)
            return _construct_open_arc(glyph, edge, mouth, points, keys, exponent)
        points = _crown_short_of_its_end(glyph, edge, points, keys)
        points = _onward_solved_ends(glyph, edge, points, keys, exponent)
        points, keys, via = _end_at_its_extreme(glyph, edge, points, keys)
        start_tangent, end_tangent = _blend_tangents(glyph, edge, points)
        # §3.5: an AUTHORED terminal tangent stands where the derived one
        # would.  The two can never collide -- a node carrying `tangent:` is
        # a degree-1 terminal by static rule and `_blend_tangents` fires only
        # at a degree-2 `junction: tangent` -- so this is a fill, not a fight.
        if edge.from_node is not None:
            start_tangent = (_terminal_tangent(glyph, edge.from_node)
                             or start_tangent)
        if edge.to_node is not None:
            end_tangent = _terminal_tangent(glyph, edge.to_node) or end_tangent
        onward = dict(start_onward=edge.from_node in glyph.onward_ends,
                      end_onward=edge.to_node in glyph.onward_ends,
                      limit_kinds=_arc_limit_kinds(glyph, edge, keys),
                      **_ring_reach(glyph, edge))
        entry = _band_entry(glyph, edge, points, onward["limit_kinds"])
        if entry is not None:
            return entry(exponent, via, onward)
        construction = curves.construct_arc(points, keys, exponent, via=via,
                                            start_tangent=start_tangent,
                                            end_tangent=end_tangent, **onward)
        imposed = _departure_tangent(glyph, edge, points, construction)
        if imposed is None:
            return construction
        at_start, travel = imposed
        return curves.construct_arc(
            points, keys, exponent, via=via,
            start_tangent=travel if at_start else start_tangent,
            end_tangent=end_tangent if at_start else travel, **onward)
    if edge.form == "s_curve":
        tension = float(glyph.environment.get(role, {}).get(
            "tension", glyph.environment["spine"]["tension"]))
        tangents = _scurve_tangents(glyph, edge, points)
        circular = _circular_ends(glyph, edge)
        construction = curves.construct_scurve(points, keys, tangents, tension,
                                               circular)
        imposed = _departure_tangent(glyph, edge, points, construction)
        if imposed is None:
            return construction
        at_start, travel = imposed
        tangents = list(tangents)
        tangents[0 if at_start else -1] = travel
        return curves.construct_scurve(points, keys, tangents, tension, circular)
    if edge.form == "arch":
        return _construct_arch(glyph, edge, points[0], points[-1], exponent)
    raise ResolveError(f"unknown form {edge.form!r}")


def _band_entry(glyph: _Glyph, edge: Edge, points: list[Point], limit_kinds):
    """A band bowl's ends as branches off its stem's edge, or ``None``.

    **A bowl that springs from a band on its stem crosses the stem's EDGE at
    the band, as a cut of the ring the stem stands in for, and runs on
    straight into the stem to its axis, where the junction is.**  The band's
    height is where the bowl's centreline crosses the edge -- the
    population's ``b_bowl_entry_v_over_x_height`` (a quarter of the x-height
    in the plain sans class, where the builds before this read 0.10) -- not where it
    meets the axis.  The cut: an end lying strictly between its neighbouring
    extreme and the level of the bowl's far extreme of the same kind (b's
    right side, at the band's middle) is not the bowl's own extreme; its
    quadrant runs on to an extreme standing at that level
    (:func:`curves._level_extreme`), so the bowl crosses the edge at the
    angle its own ring has there -- 56-63 degrees off the horizontal on the
    builds against the class's 62.  An end beyond that level (the
    double-storey a's foot, its bowl rising past its far side's level to
    the band) IS the bowl's extreme and keeps today's construction: it
    leaves the stem's axis along the stem.

    Returns a closure ``(exponent, via, onward) -> Construction`` so the
    caller's arc keywords pass through, or ``None`` when no end is cut.
    """
    band = next((block for block in edge.meets if block.band is not None), None)
    if band is None or len(points) < 4:
        return None
    host = glyph.alternate.edges.get(band.band.host)
    if host is None or host.from_node is None or host.to_node is None:
        return None
    top = glyph.nodes[host.from_node].position
    foot = glyph.nodes[host.to_node].position
    along = normalize((foot[0] - top[0], foot[1] - top[1]))
    if along == (0.0, 0.0):
        return None
    half = 0.5 * glyph.law.weight(host.role, direction_deg(along))
    normal = (-along[1], along[0])
    kinds = curves._extreme_tangents(points, limit_kinds)
    cut = list(points)
    levels: dict[str, float] = {}
    targets: dict[str, Point] = {}
    last = len(points) - 1
    ends = []
    for which, index, neighbour_index in (("from", 0, 1), ("to", last, last - 1)):
        axis = 0 if kinds[index] == "x" else 1
        far = [p for i, p in enumerate(points[1:-1], 1) if kinds[i] == kinds[index]]
        if far:
            level = max(far, key=lambda p: abs(p[axis] - points[index][axis]))
            ends.append((which, index, neighbour_index, 1 - axis, level[1 - axis]))
    # A band whose two ends have both reached the far level, each from its
    # own side, has closed: the bowl is its whole ring, standing on the
    # stem's edge at that level (_ring_shares).
    closed = (len(ends) == 2 and abs(ends[0][4] - ends[1][4]) <= 1e-6
              and all((points[index][other] - level)
                      * (points[neighbour][other] - level) <= 0.0
                      for _which, index, neighbour, other, level in ends))
    for which, index, neighbour_index, other, level in ends:
        end, neighbour = points[index], points[neighbour_index]
        if closed and abs(along[other]) > 1e-9:
            reach = (level - end[other]) / along[other]
            end = (end[0] + reach * along[0], end[1] + reach * along[1])
        else:
            low, high = sorted((neighbour[other], level))
            if not low < end[other] < high:
                continue
        side = 1.0 if ((neighbour[0] - end[0]) * normal[0]
                       + (neighbour[1] - end[1]) * normal[1]) > 0.0 else -1.0
        cut[index] = (end[0] + side * normal[0] * half,
                      end[1] + side * normal[1] * half)
        levels[which] = level
        if abs(along[other]) > 1e-9:
            reach = (level - top[other]) / along[other]
            targets[which] = (top[0] + reach * along[0], top[1] + reach * along[1])
    if not levels:
        return None

    def build(exponent: float, via, onward) -> curves.Construction:
        def construct(aimed: Mapping[str, Point],
                      extended: Mapping[str, Point] = {}) -> curves.Construction:
            # an end EXTENDED to its ring's extreme stands there, along the
            # extreme's own tangent (imposed, so that no virtual extreme is
            # sought past it)
            working = list(cut)
            aimed = dict(aimed)
            for which, extreme in extended.items():
                index, neighbour = (0, 1) if which == "from" else (last, last - 1)
                working[index] = extreme
                travel = sub(cut[neighbour], extreme)
                if which == "to":
                    travel = (-travel[0], -travel[1])
                aimed[which] = curves._tangent_for(cut_kinds[index], travel)
            return curves.construct_arc(
                working, [k for k in _edge_points(glyph, edge)[1]], exponent,
                via=via,
                start_level=None if "from" in aimed else levels.get("from"),
                end_level=None if "to" in aimed else levels.get("to"),
                start_tangent=aimed.get("from"), end_tangent=aimed.get("to"),
                **onward)
        cut_kinds = curves._extreme_tangents(cut, onward.get("limit_kinds"))
        construction = construct({})
        shares = _ring_shares(construction, targets, (top, along))
        aimed = {which: tangent for which, tangent in _aimed_inside(
                     construction, levels, (top, along),
                     (points[1], points[last - 1]), 2.0 * half).items()
                 if which not in shares}
        if aimed:
            construction = construct(aimed)
        rings: dict[str, tuple[float, tuple[Cubic, ...] | None]] = {}
        if shares:
            extremes = {}
            for which in shares:
                index, neighbour = (0, 1) if which == "from" else (last, last - 1)
                extreme = curves._level_extreme(cut, index, neighbour,
                                                cut_kinds[index], exponent,
                                                levels[which])
                if extreme is not None:
                    extremes[which] = extreme
            full = construct(aimed, extremes).cubics if extremes else None
            rings = {which: (share, full if which in extremes else None)
                     for which, share in shares.items()}
        return _run_on_to_axis(glyph, edge, construction, cut, levels,
                               (top, along), rings, targets)
    return build


def _ring_shares(construction: curves.Construction,
                 targets: Mapping[str, Point], axis: tuple[Point, Point]
                 ) -> dict[str, float]:
    """How much of each cut end's run-on follows its own ring.

    **A band end's run-on reaches the stem's axis no farther than the level
    of the bowl's far extreme** (b's right side, at the band's middle).  A
    cut end runs on straight along its tangent to the axis
    (:func:`_run_on_to_axis`), and the nearer the band comes to the far
    level the nearer that tangent turns to the stem's own direction: from an
    inset of about 0.28 on the neutral grotesque the two ends' runs cross
    the far level and each other, and the nearer the band comes to the
    level the farther past it they run, until at the level itself the end
    runs along the stem.  A ring does not do that: the ring an end is cut
    from (:func:`curves._level_extreme`) runs on past the edge to its own
    extreme AT the far level, and turns there.  So an end whose straight
    run would pass the far level runs on along its ring instead, and from
    there straight to the axis at the far level.  How far along the ring is
    the share of the straight run that lies past the far level: none where
    the run first reaches it, so the two constructions are one line there,
    and all of it as the band reaches the level, where the end crossing the
    edge IS the ring's extreme and the bowl is its whole ring standing on
    the stem's edge.  An end whose straight run stops short of the far
    level -- every shipped style's -- is left as it was.

    ``targets`` holds, per cut end, where the stem's axis crosses the far
    level.  Returns ``{"from"|"to": share}`` for the ends that run on along
    their ring; a closed band's ends (cut at the level itself) take a share
    of 1.
    """
    origin, along = axis
    normal = (-along[1], along[0])
    cubics = construction.cubics
    shares: dict[str, float] = {}
    for which in sorted(targets):
        at_end = which == "to"
        cubic = cubics[-1] if at_end else cubics[0]
        rail = cubic[3] if at_end else cubic[0]
        at_level = ((targets[which][0] - origin[0]) * along[0]
                    + (targets[which][1] - origin[1]) * along[1])
        start = ((rail[0] - origin[0]) * along[0]
                 + (rail[1] - origin[1]) * along[1])
        if abs(start - at_level) <= 1e-6:
            shares[which] = 1.0
            continue
        travel = normalize(cubic_tangent(cubic, 1.0 if at_end else 0.0))
        if not at_end:
            travel = (-travel[0], -travel[1])
        rate = travel[0] * normal[0] + travel[1] * normal[1]
        if abs(rate) < 1e-9:
            heading = travel[0] * along[0] + travel[1] * along[1]
            if (at_level - start) * heading > 0.0:
                shares[which] = 1.0
            continue
        reach = -((rail[0] - origin[0]) * normal[0]
                  + (rail[1] - origin[1]) * normal[1]) / rate
        landing = ((rail[0] + reach * travel[0] - origin[0]) * along[0]
                   + (rail[1] + reach * travel[1] - origin[1]) * along[1])
        if reach <= 0.0 or (landing - at_level) * (start - at_level) >= 0.0:
            continue
        shares[which] = (at_level - landing) / (start - landing)
    return shares


def _aimed_inside(construction: curves.Construction,
                  levels: Mapping[str, float], axis: tuple[Point, Point],
                  extremes: tuple[Point, Point], stem: float
                  ) -> dict[str, Point]:
    """The tangent each cut end takes so that its run-on lands inside its bowl.

    **A band end's run-on lands on the stem's axis at least one stem width
    inside the levels of the bowl's own extremes beside the stem** (b's top
    and bottom).  A cut end lies strictly between its neighbouring extreme
    and the level of the bowl's far extreme, and its quadrant runs on to an
    extreme standing AT that level
    (:func:`curves._level_extreme`), so the nearer the band comes to the
    level the nearer the end's tangent turns to the stem's own direction,
    and the straight run to the axis -- a half stem across over the tangent
    of the angle between them -- grows without bound.  Crossing the band's
    other end is harmless, since both runs lie inside the stem's ink; running
    past the bowl is not.  Beyond the bowl's own extreme the run's ink is
    covered by nothing but the stem, and its half weight leans out of the
    stem's edge; further on it reaches the stem's own end, where the
    junction re-splits the stem and draws it past its line with a slanted
    cut (b, d, p and q on the neutral grotesque from an inset of about
    0.38, refused by the frame check from about 0.43, until the band
    reaches the level at 0.5 and the end is the bowl's own extreme).  So
    an end whose own tangent would run on past a stem width short of the
    bowl's extreme it runs toward is instead AIMED at the axis there: the
    arc arrives at the edge along the line to that point and runs straight
    on to it.  At the limit the two are one line, so the drawing moves
    continuously with the dial; an end whose run stops short of the limit
    -- every shipped style's -- is not touched, and so is one that crosses
    the edge already beyond it (a band a sliver from the bowl's extreme,
    whose run heads away from it).  A bowl less than two stem widths tall
    has no inside to land in and is left as it is.

    Returns ``{"from"|"to": tangent}`` in the arc's travel, for the ends
    that need one.
    """
    origin, along = axis
    normal = (-along[1], along[0])
    spans = [(point[0] - origin[0]) * along[0] + (point[1] - origin[1]) * along[1]
             for point in extremes]
    low, high = min(spans) + stem, max(spans) - stem
    cubics = construction.cubics
    aimed: dict[str, Point] = {}
    if low >= high:
        return aimed
    for which in sorted(levels):
        at_end = which == "to"
        cubic = cubics[-1] if at_end else cubics[0]
        rail = cubic[3] if at_end else cubic[0]
        travel = normalize(cubic_tangent(cubic, 1.0 if at_end else 0.0))
        if not at_end:
            travel = (-travel[0], -travel[1])
        rate = travel[0] * normal[0] + travel[1] * normal[1]
        if abs(rate) < 1e-9:
            continue
        reach = -((rail[0] - origin[0]) * normal[0]
                  + (rail[1] - origin[1]) * normal[1]) / rate
        landing = ((rail[0] + reach * travel[0] - origin[0]) * along[0]
                   + (rail[1] + reach * travel[1] - origin[1]) * along[1])
        start = ((rail[0] - origin[0]) * along[0]
                 + (rail[1] - origin[1]) * along[1])
        if start < high < landing:
            stop = high
        elif landing < low < start:
            stop = low
        else:
            continue
        target = (origin[0] + stop * along[0], origin[1] + stop * along[1])
        aim = normalize((target[0] - rail[0], target[1] - rail[1]))
        aimed[which] = aim if at_end else (-aim[0], -aim[1])
    return aimed


def _run_on_to_axis(glyph: _Glyph, edge: Edge, construction: curves.Construction,
                    points: list[Point], levels: Mapping[str, float],
                    axis: tuple[Point, Point],
                    rings: Mapping[str, tuple[float, tuple[Cubic, ...] | None]] = {},
                    targets: Mapping[str, Point] = {}) -> curves.Construction:
    """Each cut end runs on, straight along its own tangent, to the stem's
    axis -- inside the stem's ink, so it adds no ink of its own outside it
    and carries the junction to the stem's centreline.  An end in ``rings``
    (:func:`_ring_shares`: its share, and the arc built on to its ring's
    extreme) runs on along its ring for that share of the way to the
    extreme, and from there straight to the axis where it crosses the far
    level (``targets``)."""
    origin, along = axis
    normal = (-along[1], along[0])
    cubics = list(construction.cubics)
    final = list(points)
    for which in sorted(levels):
        at_end = which == "to"
        cubic = cubics[-1] if at_end else cubics[0]
        rail = cubic[3] if at_end else cubic[0]
        if which in rings:
            share, full = rings[which]
            onto = targets[which]
            pieces = _ring_run_on(full, rail, at_end, share) if full else []
            pieces.append(curves_line(pieces[-1][3] if pieces else rail, onto))
        else:
            travel = normalize(cubic_tangent(cubic, 1.0 if at_end else 0.0))
            if not at_end:
                travel = (-travel[0], -travel[1])
            rate = travel[0] * normal[0] + travel[1] * normal[1]
            if abs(rate) < 1e-9:
                continue
            reach = -((rail[0] - origin[0]) * normal[0]
                      + (rail[1] - origin[1]) * normal[1]) / rate
            onto = (rail[0] + reach * travel[0], rail[1] + reach * travel[1])
            pieces = [curves_line(rail, onto)]
        node = edge.to_node if at_end else edge.from_node
        if at_end:
            cubics.extend(pieces)
            final[-1] = onto
        else:
            cubics[:0] = [(c[3], c[2], c[1], c[0]) for c in reversed(pieces)]
            final[0] = onto
        glyph.band_entries[node] = onto
    run = tuple(cubics)
    return curves.Construction(
        cubics=run, anchors=curves.anchors_for(run, final,
                                               _edge_points(glyph, edge)[1]))


def _ring_run_on(full: tuple[Cubic, ...], crossing: Point, at_end: bool,
                 share: float) -> list[Cubic]:
    """The stretch of ``full`` -- the arc built on past the edge to its
    ring's extreme -- from ``crossing`` that ``share`` of the way to the
    extreme, in travel away from the bowl, moved to start exactly at
    ``crossing`` (moved whole, so that a short stretch keeps its shape)."""
    # the crossing lies on the end's own quadrant: near the band's top the
    # ring's two extremes stand together, so the whole arc is not searched
    first = len(full) - 1 if at_end else 0
    _index, t, _ = nearest_on_cubics(full[first:first + 1], crossing)
    at = (first + t) / len(full)
    toward = 1.0 if at_end else 0.0
    if share <= 0.0 or abs(toward - at) <= 1e-9:
        return []
    piece = sub_path(full, at, at + share * (toward - at))
    if not piece or distance(piece[0][0], piece[-1][3]) <= 1e-3:
        return []
    delta = sub(crossing, piece[0][0])
    return [tuple((point[0] + delta[0], point[1] + delta[1]) for point in cubic)
            for cubic in piece]


def curves_line(p0: Point, p3: Point) -> Cubic:
    """A straight cubic, controls at the thirds."""
    return (p0, (p0[0] + (p3[0] - p0[0]) / 3.0, p0[1] + (p3[1] - p0[1]) / 3.0),
            (p0[0] + 2.0 * (p3[0] - p0[0]) / 3.0, p0[1] + 2.0 * (p3[1] - p0[1]) / 3.0),
            p3)


def _ring_reach(glyph: _Glyph, edge: Edge) -> dict:
    """How far a free end of an arc that leaves a ring tangentially may reach.

    An arc whose ``meets:`` leaves a ``ring`` host along the host's own
    tangent (the six's head, the nine's tail) continues the ring's stroke,
    and the ring's sides are where that stroke reaches.  A free end that
    stops short of them is CUT from a quadrant running on to the side --
    ``curves._virtual_extreme`` with the side as its limit -- not an extreme
    of its own: bounded by its own arc's points, of which it is the
    outermost, the end arrived vertical and the hook curled tight at its
    tip.  An end within half a stroke of the frame's top or bottom line is
    that line's extreme by :func:`_end_at_its_extreme`'s rule and is left
    to it.  Returns ``construct_arc``'s ``start_reach`` / ``end_reach``
    keywords, ``(left, right, bottom, top)`` in font units, for the free
    ends it applies to.
    """
    rings = [block.host for block in edge.meets
             if block.tangent and block.host is not None
             and glyph.alternate.edges.get(block.host) is not None
             and glyph.alternate.edges[block.host].form == "ring"]
    if not rings:
        return {}
    _box, sides = _ring_sides(glyph, glyph.alternate.edges[rings[0]])
    reach = (sides["left"], sides["right"], sides["bottom"], sides["top"])
    half = 0.5 * glyph.law.weight(edge.role, 0.0)
    lines = (glyph.frame.baseline + half,
             glyph.frame.baseline + glyph.frame_map.span - half)
    out = {}
    for keyword, node in (("start_reach", edge.from_node),
                          ("end_reach", edge.to_node)):
        spec = glyph.alternate.nodes.get(node) if node is not None else None
        if (spec is None or spec.junction is not None
                or node in glyph.derived_mouths or node not in glyph.nodes):
            continue
        y = glyph.nodes[node].position[1]
        if min(abs(y - line) for line in lines) <= half:
            continue
        out[keyword] = reach
    return out


#: The least run :func:`_crown_short_of_its_end` leaves between a waypoint and
#: the end beside it, in font units: one, the smallest an outline holds.  At
#: none the last quadrant has no width to turn in.
_LEAST_RUN = 1.0


def _crown_short_of_its_end(glyph: _Glyph, edge: Edge, points: list[Point],
                            keys: list[str]) -> list[Point]:
    """An arc's waypoint on the top or bottom line stands no farther along
    than the FREE end beside it.

    The waypoint states where the stroke turns at the line, and the end where
    the stroke stops after the turn.  The two columns are stated apart -- r's
    crown as a share of the width, its arm's end half a stroke inboard of the
    right limit -- so on a narrow enough glyph the crown's column passes the
    end's, and the last quadrant would have to run back on itself.  There is
    no such curve: the waypoint stands one unit short of the end's column
    then (``_LEAST_RUN``), and the stroke turns down (or up) to its end there.
    A waypoint farther short of the end than that, every shipped glyph at its
    own width, is left where it is stated.
    """
    if len(points) < 3:
        return points
    out = list(points)
    last = len(points) - 1
    for end_index, beside, behind in ((0, 1, 2), (last, last - 1, last - 2)):
        node = edge.from_node if end_index == 0 else edge.to_node
        spec = glyph.alternate.nodes.get(node) if node is not None else None
        if (spec is None or spec.junction is not None
                or node in glyph.derived_mouths or node not in glyph.nodes):
            continue
        key = keys[beside]
        if not key.startswith("through["):
            continue
        item = edge.through[int(key[len("through["):-1])]
        if not isinstance(item, Waypoint) or item.v.source not in ("top", "bottom"):
            continue
        end, crown, back = out[end_index], out[beside], out[behind]
        travel = end[0] - back[0]
        if travel == 0.0:
            continue
        toward = math.copysign(1.0, travel)
        nearest = end[0] - toward * _LEAST_RUN
        if (crown[0] - nearest) * toward > 0.0:
            out[beside] = (nearest, crown[1])
    return out


def _onward_solved_ends(glyph: _Glyph, edge: Edge, points: list[Point],
                        keys: list[str], exponent: float) -> list[Point]:
    """Write an onward end's solved coordinate (DESCRIPTION-SPEC §3.1).

    The end is cut where the quadrant beyond its neighbouring extreme,
    keeping the previous quadrant's two semi-axes, reaches the end's stated
    coordinate (:func:`curves.onward_solved_point`), on the arc's inset
    anchors.  The node moves with the end, so its terminal and the counter
    it bounds read the end where the stroke is cut.
    """
    ends = ((edge.from_node, True), (edge.to_node, False))
    if not any(node in glyph.onward_solved for node, _ in ends):
        return points
    points = list(points)
    for node, at_start in ends:
        axis = glyph.onward_solved.get(node) if node is not None else None
        if axis is None:
            continue
        solved = curves.onward_solved_point(
            points, at_start=at_start, axis=0 if axis == "h" else 1,
            exponent=exponent, limit_kinds=_arc_limit_kinds(glyph, edge, keys))
        if solved is None:
            raise ResolveError(
                f"{glyph.name}/nodes/{node}/at/{axis}: onward-beyond-its-"
                f"quadrant -- the end's stated coordinate lies outside the "
                f"quadrant beyond its neighbouring extreme, so 'solve' has "
                f"no answer (DESCRIPTION-SPEC §3.1)")
        points[0 if at_start else -1] = solved
        glyph.nodes[node] = replace(glyph.nodes[node], position=solved)
    return points


def _end_at_its_extreme(glyph: _Glyph, edge: Edge, points: list[Point],
                        keys: list[str]) -> tuple[list[Point], list[str], str | None]:
    """An arc's FREE end that reaches the line of its own extreme waypoint IS
    that extreme, and the waypoint is dropped.

    A ``through: {v: top}`` (or ``bottom``) waypoint states where the stroke
    turns at the frame's limit.  On an open digit the population ends the
    stroke there: the humanist and serif classes put the six's head end at
    0.93 of the cap height and the nine's tail end at 0.02-0.03
    (``tools/measure_terminal_end.py``), where the arc's crown stands.  Kept,
    the waypoint makes a stroke whose end sits on its line turn through the
    limit and come back to the end -- the six's head folds into a flag, the
    nine's tail buckles into an S with a foot.  So when a free end (a node
    with no junction, not a derived mouth, not ``tangent: onward``) lies within half the edge's
    nominal weight of the waypoint's line, the end takes the extreme's
    place: the waypoint is dropped and, where only the two ends
    remain, the arc bulges toward the dropped limit (``via``).  An end
    farther from the line keeps the waypoint and the construction it had:
    every sans six and nine of the plain class, whose ends stand well inside, and the
    comma's tail, whose tip hangs a descent BELOW its waypoint's line (the
    frame's bottom is the baseline there, not the stroke's turn).

    While the aperture lever moves a mouth terminal (``_adjust_apertures``)
    the decision taken at the described end is HELD (``glyph.held_extremes``):
    the lever slides the end along its stroke, and a trial position that
    crosses half a stroke from the line does not swap the stroke's form
    under the solver -- the double-storey a's hook, retracted toward its
    crown by ``openness`` 1.25, would otherwise turn its crown into an end.
    """
    via = edge.via
    alternate = glyph.alternate
    held = edge.id in glyph.held_extremes
    free: list[Point] = []
    for node in (edge.from_node, edge.to_node):
        spec = alternate.nodes.get(node) if node is not None else None
        if (spec is None or spec.junction is not None
                or node in glyph.derived_mouths or node not in glyph.nodes
                or node in glyph.onward_ends):
            # an onward end is cut from a curve that runs on past it, and is
            # never its arc's own extreme (§3.1)
            continue
        free.append(glyph.nodes[node].position)
    if not free and not held:
        return points, keys, via
    half = 0.5 * glyph.law.weight(edge.role, 0.0)
    kept_points: list[Point] = []
    kept_keys: list[str] = []
    dropped: str | None = None
    for point, key in zip(points, keys):
        if key.startswith("through["):
            item = edge.through[int(key[len("through["):-1])]
            limit = (item.v.source if isinstance(item, Waypoint) else "")
            if limit in ("top", "bottom") and (
                    glyph.held_extremes[edge.id] == limit if held
                    else any(abs(end[1] - point[1]) <= half for end in free)):
                dropped = limit
                continue
        kept_points.append(point)
        kept_keys.append(key)
    if not held:
        glyph.extreme_decisions[edge.id] = dropped
    if dropped is None:
        return points, keys, via
    if len(kept_points) == 2 and via is None:
        via = "up" if dropped == "top" else "down"
    return kept_points, kept_keys, via


#: Below this the sign of a departure is undefined and the resolver refuses
#: rather than picking one that would flip under a small genome change.
_DEPARTURE_EPSILON = 1e-6


def _departure_degrees(glyph: _Glyph, edge: Edge, block) -> float:
    """``angle:`` resolved to degrees; an absent one is zero.

    ``meets: {tangent: true}`` alone is a zero departure: pure continuation
    of the host's tangent, with no turn off it.
    """
    if block.angle is None:
        return 0.0
    role, param = block.angle[1:].split(".", 1)
    slice_ = glyph.environment.get(role)
    if slice_ is None or param not in slice_:
        raise ResolveError(
            f"{glyph.name}/edges/{edge.id}: by: names ${role}.{param}, which "
            f"this genome's registry does not carry")
    return float(slice_[param])


def _parent_tangent(glyph: _Glyph, edge: Edge, block, endpoint: Point,
                    outward: Point) -> Point:
    """The parent's own tangent at ``at:``, signed to agree with the member.

    Of the parent's two directions at the node, the one within 90 degrees of
    the member's chord toward its first interior constraint.  A member leaving
    its parent at a right angle has no *continuation* reading at all, and a
    silently chosen sign would flip under a small genome change, so the
    resolver refuses instead (§2.6, ``springs-ambiguous-sense``).
    """
    parent = glyph.built.get(block.host_edge)
    if parent is None or not parent.cubics:
        raise ResolveError(
            f"{glyph.name}/edges/{edge.id}: meets {block.host_edge!r} "
            f"tangentially, "
            f"whose centreline is not constructed at {block.at!r}")
    index, t, _ = nearest_on_cubics(parent.cubics, endpoint)
    tangent = normalize(cubic_tangent(parent.cubics[index], t))
    if tangent == (0.0, 0.0):
        raise ResolveError(
            f"{glyph.name}/edges/{edge.id}: springs-parent-has-no-tangent -- "
            f"{block.host_edge!r} is degenerate at {block.at!r}")
    alignment = dot(tangent, outward)
    if abs(alignment) < _DEPARTURE_EPSILON:
        raise ResolveError(
            f"{glyph.name}/edges/{edge.id}: springs-ambiguous-sense -- the "
            f"member's chord toward its first interior constraint is "
            f"perpendicular to {block.host_edge!r}'s tangent at {block.at!r}, "
            f"so neither parent direction continues it")
    return tangent if alignment > 0.0 else (-tangent[0], -tangent[1])


def _constructed_departure(construction: curves.Construction, at_start: bool
                           ) -> Point:
    """The direction this member's own form takes at that end, as built.

    For an ``arc`` this is a cardinal — ``construct_arc``'s endpoints are its
    own extremes — and that is the base ``departs:`` turns off.  Reading it off
    the finished chain rather than recomputing it is what keeps the base and
    the curve the same object.
    """
    cubic = construction.cubics[0 if at_start else -1]
    raw = (sub(cubic[1], cubic[0]) if at_start else sub(cubic[2], cubic[3]))
    if normalize(raw) == (0.0, 0.0):
        raw = (sub(cubic[3], cubic[0]) if at_start else sub(cubic[0], cubic[3]))
    return normalize(raw)


def _departure_block(edge: Edge):
    """The ``meets:`` block that states a DEPARTURE, or ``None``.

    A ``meets:`` block states a departure exactly when it carries ``tangent:``
    or ``angle:``; a block that only seats an end (M's rails, K's ``along``)
    imposes no direction.
    """
    for block in edge.meets:
        if block.tangent or block.angle is not None:
            return block
    return None


def _refuse_departure_on_a_mouth(glyph: _Glyph, edge: Edge) -> None:
    if _departure_block(edge) is not None:
        raise ResolveError(
            f"{glyph.name}/edges/{edge.id}: departure-on-a-mouth-edge -- this "
            f"edge's far end is placed by {{derive: aperture}}, so its chain is "
            f"built through a virtual extreme and cut by the throat solver; a "
            f"declared departure has no defined end to be imposed at")


def _departure_tangent(glyph: _Glyph, edge: Edge, points: Sequence[Point],
                       construction: curves.Construction
                       ) -> tuple[bool, Point] | None:
    """Execute ``meets: tangent:``/``angle:``: the direction, and where.

    Both fields state one thing -- the direction this member takes at one of
    its own ends -- and differ only in what the angle is measured from:
    ``tangent: true`` from the HOST member's tangent (a continuation across a
    junction the member does not own), a bare ``angle:`` from the direction
    the member's own form would otherwise take there (a corner, where by
    construction that direction is a cardinal extreme).  Everything after the
    base is shared: one construct with two readings, spelled as one key pair
    in one block.

    The turn is **away from the member's first interior constraint**: zero is
    exact continuation and a positive angle leaves the member outside its own
    chord.  That is the sense §2.4's computed table uses and the sense in which
    a positive departure reads as "springs wider".  §2.3's parenthetical
    borrows the arch's opposite words, and this sense is the one that holds.

    The imposed direction is returned as a **construction constraint**, not
    applied to a finished chain: the caller hands it to ``construct_arc`` /
    ``construct_scurve`` so the member is re-fitted G2 through its own
    constraints with the declared direction at its end.  The alternative --
    rotating the finished end handle in place -- is not cheaper in what
    matters (nine 8.52 against 8.78 turn-max, six 9.59 against 9.27) and it
    caps what the statement can say (five's bowl rise saturates at 0.0151
    against 0.0549).  A curve that honours a declared direction only in its last
    handle is not the curve the form promises.

    Keyed on the presence of the field and on member forms; never on a letter.
    """
    block = _departure_block(edge)
    if block is None or len(points) < 2 or not construction.cubics:
        return None
    at_start = edge.from_node == block.at
    if not at_start and edge.to_node != block.at:
        return None
    endpoint = points[0] if at_start else points[-1]
    interior = points[1] if at_start else points[-2]
    outward = normalize(sub(interior, endpoint))
    if outward == (0.0, 0.0):
        raise ResolveError(
            f"{glyph.name}/edges/{edge.id}: the member's chord toward its "
            f"first interior constraint is degenerate at {block.at!r}")
    base = (_parent_tangent(glyph, edge, block, endpoint, outward)
            if block.tangent
            else _constructed_departure(construction, at_start))
    delta = _departure_degrees(glyph, edge, block)
    turn = cross(base, outward)
    if abs(delta) > _DEPARTURE_EPSILON:
        if abs(turn) < _DEPARTURE_EPSILON:
            raise ResolveError(
                f"{glyph.name}/edges/{edge.id}: departure-ambiguous-sense -- "
                f"the base direction at {block.at!r} is parallel to the "
                f"member's own chord, so 'away from it' names no rotation")
        angle = math.radians(-delta * math.copysign(1.0, turn))
        base = (base[0] * math.cos(angle) - base[1] * math.sin(angle),
                base[0] * math.sin(angle) + base[1] * math.cos(angle))
    # ``base`` points into the member's interior; travel at a ``to`` end runs
    # the other way.
    return at_start, (base if at_start else (-base[0], -base[1]))


def _blend_tangents(glyph: _Glyph, edge: Edge, points: Sequence[Point]
                    ) -> tuple[Point | None, Point | None]:
    """Directions a declared ``junction: tangent`` imposes on this arc's ends.

    §5.1 gives ``tangent`` degree 2 and calls it "smooth continuation between
    two segments (G1 at least)".  Without a direction imposed, every member's
    departure comes from its own curve and the junction is drawn as a corner —
    five's shoulder 101.2° out of true, two's 43.8°, the top curve turning
    abruptly into the diagonal.

    The rule is: **at a degree-2 ``tangent`` junction the curved member takes
    the straight member's direction.**  A ``line`` edge has both endpoints
    authored and no freedom, so it is the one that dictates; the arc's end is
    what gives.  Where both members are curved, or both straight, nothing is
    imposed — the first has no unique answer and the second no freedom, and in
    neither case may this invent geometry.  Keyed on the junction kind and the
    member forms, never on a letter.
    """
    if edge.form != "arc" or not glyph.blend:
        return (None, None)
    out: list[Point | None] = [None, None]
    for index, node_id in ((0, edge.from_node), (1, edge.to_node)):
        if node_id is None:
            continue
        node = glyph.alternate.nodes.get(node_id)
        if node is None or node.junction != "tangent":
            continue
        if glyph.alternate.degree(node_id) != 2:
            continue
        partners = [other for other_id, other in sorted(glyph.alternate.edges.items())
                    if other_id != edge.id
                    and node_id in (other.from_node, other.to_node)]
        if len(partners) != 1 or partners[0].form != "line":
            continue
        partner = partners[0]
        if partner.to_node == node_id and index == 1:
            continue            # both members END here: no continuation
        if partner.from_node == node_id and index == 0:
            continue            # both members START here: no continuation
        # A straight partner's direction is its own chord, taken from the
        # anchors rather than from ``glyph.built``: the build walks edges in
        # id order, so an arc named before its partner would otherwise see no
        # partner on the first pass and blend on later ones only (five's bowl
        # sorts before its drop, two's head after its diag — the same
        # declaration would have been honoured in one letter and not the
        # other).  A chord is exact for ``line`` and order-independent.
        far = (partner.from_node if partner.to_node == node_id
               else partner.to_node)
        if far is None:
            continue
        here = glyph.end_overrides.get(
            (partner.id, "to" if partner.to_node == node_id else "from"),
            glyph.nodes[node_id].position)
        there = glyph.end_overrides.get(
            (partner.id, "from" if partner.to_node == node_id else "to"),
            glyph.nodes[far].position)
        # travel through the node, continuing the partner's own direction
        chord = ((here[0] - there[0], here[1] - there[1])
                 if partner.to_node == node_id
                 else (there[0] - here[0], there[1] - here[1]))
        tangent = normalize(chord)
        if tangent == (0.0, 0.0):
            continue
        out[index] = tangent
    return (out[0], out[1])


def _mouth_of(glyph: _Glyph, edge: Edge) -> str | None:
    """The derived mouth terminal this edge ends at, if it has one (§3.3)."""
    for node_id, (edge_id, _at_start) in sorted(glyph.derived_mouths.items()):
        if edge_id == edge.id:
            return node_id
    return None


def _construct_open_arc(glyph: _Glyph, edge: Edge, mouth: str,
                        points: Sequence[Point], keys: Sequence[str],
                        exponent: float) -> curves.Construction:
    """§3.3 step 1: the mouth edge, built WITHOUT its mouth endpoint.

    The chain runs through the edge's authored constraint points and on to the
    **virtual extreme** the arc reaches next (:func:`curves.continuation_
    extreme`) -- for e's bowl, its own right extreme, i.e. the ring closing on
    itself.  The mouth is then wherever the stop parameter cuts that final
    quadrant, and the curve the stop is sought on never depends on the stop,
    so the circularity does not arise.

    Until stage 7 solves it the stop sits at the last authored extreme, so
    every earlier stage sees an ordinary, well-formed edge.
    """
    at_start = edge.from_node == mouth
    extreme = curves.continuation_extreme(list(points), at_start=at_start)
    if extreme is None:
        raise ResolveError(
            f"{glyph.name}/edges/{edge.id}: {mouth!r} is placed by "
            f"{{derive: aperture}}, but this edge already reaches its own "
            f"extreme in the direction of travel, so there is no further "
            f"quadrant to cut the mouth on (§3.3)")
    if at_start:
        extended = [extreme] + list(points)
        extended_keys = ["mouth-extension"] + list(keys)
    else:
        extended = list(points) + [extreme]
        extended_keys = list(keys) + ["mouth-extension"]
    chain = curves.construct_arc(extended, extended_keys, exponent, via=edge.via)
    span = 1.0 / max(len(extended) - 1, 1)
    authored_stop = span if at_start else 1.0 - span
    stop = glyph.mouth_stops.setdefault(mouth, authored_stop)
    glyph.mouth_chains[edge.id] = (chain, at_start, authored_stop)
    cubics = (sub_path(chain.cubics, stop, 1.0) if at_start
              else sub_path(chain.cubics, 0.0, stop))
    position = _point_at(chain.cubics, stop)
    glyph.nodes[mouth] = _Anchor(position=position, authored=position)
    kept = ([mouth] + list(keys)) if at_start else (list(keys) + [mouth])
    kept_points = ([position] + list(points)) if at_start \
        else (list(points) + [position])
    key_names = [("from" if at_start else "to") if name == mouth else name
                 for name in kept]
    return curves.Construction(
        cubics=cubics,
        anchors=curves.anchors_for(cubics, kept_points, key_names))


def _construct_arch(glyph: _Glyph, edge: Edge, start: Point, end: Point,
                    exponent: float) -> curves.Construction:
    via = edge.via or "up"
    if via not in ("up", "down"):
        raise ResolveError(
            f"{glyph.name}/{edge.id}: only vertical via arches exist in v0, got "
            f"{via!r} (DESCRIPTION-SPEC §3.2)")
    apex_weight = glyph.law.weight(edge.role, 0.0)
    span = glyph.frame_map.span
    if via == "up":
        reference = (0.0, 1.0)
        apex_y = glyph.frame.baseline + span - apex_weight / 2.0
    else:
        reference = (0.0, -1.0)
        apex_y = glyph.frame.baseline + apex_weight / 2.0
    if edge.from_node is not None:
        measured = _through_stroke_tangent(glyph, edge.from_node, reference)
        if measured is not None:
            reference = measured
    sweep = math.copysign(1.0, end[0] - start[0]) or 1.0
    shoulder = glyph.environment["shoulder"]
    angle = math.radians(float(shoulder["entry_angle"]))
    entry = (reference[0] * math.cos(angle) + sweep * math.sin(angle),
             reference[1] * math.cos(angle))
    symmetric = _arch_exit_is_a_springing(glyph, edge)
    exit_angle = angle if symmetric else 0.0
    rising = math.copysign(1.0, apex_y - start[1]) or 1.0
    exit_tangent = (sweep * math.sin(exit_angle),
                    -rising * math.cos(exit_angle))
    # The springing quadrant's own exponent (``$shoulder.squareness``) and,
    # where the far end is NOT a second springing, the far quadrant's blend
    # height (``$shoulder.descent``, a via-opposite distance like
    # ``$shoulder.spring``).  An arch between two springings -- the cap U --
    # is symmetric: both quadrants are springing quadrants and the blend is
    # at the springing height.
    springing_exponent = squareness_exponent(float(shoulder["squareness"]))
    if symmetric:
        construction = curves.construct_arch(start, entry, apex_y, end,
                                             springing_exponent,
                                             exit_tangent=exit_tangent)
    else:
        descent = float(shoulder["descent"])
        if via == "up":
            blend_y = glyph.frame.baseline + span * descent
        else:
            blend_y = glyph.frame.baseline + span * (1.0 - descent)
        # an arch whose far end is not a springing crowns at the column the
        # population's does (``$shoulder.crown``), its springing quadrant
        # held on its stated superellipse and the crown G2
        construction = curves.construct_arch(start, entry, apex_y, end, exponent,
                                             exit_tangent=exit_tangent,
                                             springing_exponent=springing_exponent,
                                             blend_y=blend_y,
                                             crown=float(shoulder["crown"]))
    return _warn_arch_crown_cusp(construction, apex_weight)


def _warn_arch_crown_cusp(construction: curves.Construction, weight: float
                          ) -> curves.Construction:
    """Name a crown whose centreline radius is under half the stroke's weight.

    Not a chosen number: a stroke of weight ``w`` swept along a centreline
    whose radius of curvature is below ``w / 2`` has an inner offset that
    crosses itself -- the ink cusps -- so the bound is the offset's own.  It
    is the failure the 2026-09-27 entry-angle solve produced and nothing
    named: at 51 degrees the springing run was a straight line and the
    crown's whole turn sat in one cubic (a radius of 19 units under a stroke
    of 80 on the n; 8 under 80 on the cap U, which read as a V), while both
    tier gates rose.  A warning, not an error: the construction stands, and
    the eye and the gates get a name for it.
    """
    import dataclasses

    from phene_type.resolver.geometry import curvature_at_ends

    crown = max(abs(curvature_at_ends(construction.cubics[0])[1]),
                abs(curvature_at_ends(construction.cubics[1])[0]))
    if crown <= 0.0 or 1.0 / crown >= weight / 2.0:
        return construction
    return dataclasses.replace(construction, diagnostics=construction.diagnostics + (
        Diagnostic("warning", "arch-crown-cusp", "",
                   f"the arch's crown turns on a radius of {1.0 / crown:.1f} units "
                   f"under a stroke of {weight:.1f}: the inner offset cusps"),))


def _arch_exit_is_a_springing(glyph: _Glyph, edge: Edge) -> bool:
    """Whether an ``arch`` ENDS on a joint rather than on a free terminal.

    ``$shoulder.entry_angle`` is the obliquity with which a shoulder leaves the
    stroke it springs from, and :func:`_construct_arch` applies it at the
    arch's ``from`` end.  Where the far end is a free foot or a free top --
    n's, m's two, h's, r's, lowercase u's — there is no second springing to be
    oblique at, and the resulting asymmetry is a MEASURED property of the
    letter (``n_vs_u_mirror_ink_defect``, FREE, mean 0.0911, recorded in
    ``u.yaml``).

    An arch whose far end is a **springing too** — a degree-2 junction shared
    with a second stem, as the cap U's is — must leave it as obliquely as it
    entered its own, or the letter is not horizontally symmetrical: a
    one-sided obliquity puts the left springing 0.043 of the ink height below
    the right, max|L - (1 - R)| = 0.0439.  Measured on three references the
    cap U's outer edges satisfy it to 0.0056 at worst, and their two
    springings sit at the SAME height to three decimals.

    So the rule is structural, never a letter test: it asks whether the ``to``
    end is a joint, and nothing about which letter is being drawn.
    """
    node_id = edge.to_node
    if node_id is None:
        return False
    node = glyph.alternate.nodes.get(node_id)
    if node is None or node.junction is None:
        return False
    for other_id, other in glyph.alternate.edges.items():
        if other_id == edge.id:
            continue
        if other.from_node == node_id or other.to_node == node_id:
            return True
        if any(isinstance(item, NodeRef) and item.node == node_id
               for item in other.through):
            return True
    return False


def _tangent_at(cubics: tuple[Cubic, ...], parameter: float) -> Point:
    count = len(cubics)
    scaled = min(max(parameter, 0.0), 1.0) * count
    index = min(int(scaled), count - 1)
    return cubic_tangent(cubics[index], scaled - index)


def _point_at(cubics: tuple[Cubic, ...], parameter: float) -> Point:
    count = len(cubics)
    scaled = min(max(parameter, 0.0), 1.0) * count
    index = min(int(scaled), count - 1)
    return cubic_point(cubics[index], scaled - index)


def _arch_dependency(glyph: _Glyph, edge: Edge) -> str | None:
    """The edge an arch springs from, when that edge is itself an arch.

    m's second arch branches from the first arch's descent, so the first must
    be constructed before the second can read its tangent.
    """
    for other_id, other in sorted(glyph.alternate.edges.items()):
        if other.form != "arch" or other_id == edge.id:
            continue
        for item in other.through:
            if isinstance(item, NodeRef) and item.node == edge.from_node:
                return other_id
    return None


def _build_all(glyph: _Glyph, *, collect: bool = False) -> None:
    """Construct every edge; non-arch edges first, since arches read their tangent.

    A ``meets: {tangent: true}`` member reads its host's constructed tangent, which is the
    ``tangent(e, n)`` graph vertex of §2.3: its one dependency is
    ``geometry(parent)``.  So a springing member is built after its parent, by
    the same deferral the arches already use — and the loop a springing member
    usually springs from does **not** depend on the branch node, whose declared
    position is an ordering hint projected onto the constructed curve.  A
    circular pair is refused statically (``springs-cycle``), so the deferral
    here can only ever run out of work in an order the validator has passed.
    """
    glyph.built = {}
    # A band entry is where the construction being built now runs on to its
    # stem's axis; one left by an earlier pass is not (_band_entry).
    glyph.band_entries = {}
    ordered = sorted(glyph.alternate.edges.items())
    deferred = {edge_id for edge_id, edge in ordered
                if edge.form != "arch" and _tangent_host(edge) is not None}
    for edge_id, edge in ordered:
        if edge.form != "arch" and edge_id not in deferred:
            glyph.built[edge_id] = _construct_edge(glyph, edge)
    remaining = [(edge_id, edge) for edge_id, edge in ordered
                 if edge_id in deferred]
    while remaining:
        ready = [(edge_id, edge) for edge_id, edge in remaining
                 if _tangent_host(edge) in glyph.built]
        if not ready:
            ready = remaining[:1]
        for edge_id, edge in ready:
            glyph.built[edge_id] = _construct_edge(glyph, edge)
        remaining = [item for item in remaining if item not in ready]
    pending = [(edge_id, edge) for edge_id, edge in ordered if edge.form == "arch"]
    while pending:
        ready = [(edge_id, edge) for edge_id, edge in pending
                 if _arch_dependency(glyph, edge) in glyph.built
                 or _arch_dependency(glyph, edge) is None]
        if not ready:            # a cycle of arches springing from each other
            ready = pending[:1]
        for edge_id, edge in ready:
            glyph.built[edge_id] = _construct_edge(glyph, edge)
        pending = [item for item in pending if item not in ready]
    if collect:
        for edge_id, construction in sorted(glyph.built.items()):
            for diagnostic in construction.diagnostics:
                glyph.diagnostics.append(Diagnostic(
                    diagnostic.severity, diagnostic.code,
                    f"{glyph.name}/edges/{edge_id}", diagnostic.message))


# ---------------------------------------------------------------------------
# stage 5's ink domain
# ---------------------------------------------------------------------------

#: §3.4/§3.5's convergence contract: a third pass of the existing two-pass
#: inset machinery, monotone for the superellipse family, ≤3 iterations.
#: Failure to converge is a resolver error, never silence (§3.5).  The loop
#: stops at convergence, so the cap only decides how long a slow glyph may
#: take before it is refused: 8 since 2026-12-14, when the k's arm placed by
#: its inset at the heavy, narrow corners of the playground's knobs (weight
#: 1.4 with width 0.7 or 1.3) took 5 passes against the 4 the cap allowed.
_INK_ITERATIONS = 8
#: Measured ink extremes equal authored ink() values within this many frame
#: units.
_INK_TOLERANCE = 0.005


@dataclass
class _InkTarget:
    """One ink-domain claim: where the rendered outline has to reach.

    ``kind`` is ``"anchor"`` (a node or waypoint component), ``"box"`` (a loop
    box side) or ``"inset"`` (``ink_inset``, §3.6, whose target is measured at
    the node rather than at an edge extreme).  ``target`` is in **font units**
    and ``sign`` says which extreme of ``edge`` the claim is about: ``+1`` the
    maximum along ``axis``, ``-1`` the minimum.
    """

    kind: str
    key: object
    axis: str
    sign: int
    edge: str
    target: float
    where: str
    source: str
    #: §4.3/§4.1: the element this target is *computed from*, and the ratio it
    #: is computed by.  A ``same`` or ``relation`` target is not a number the
    #: file states -- it is another element's measured ink, re-read every pass.
    of_edge: str = ""
    ratio: float = 0.0


#: Below this the resolved ratio is read as exactly 1.0 and the taper is the
#: absence of a declaration (``taper-inert``); above 1 by more than this it
#: widens, which the construct refuses by name.
_TAPER_EPSILON = 1e-12


def _effective_taper(glyph: _Glyph, edge: Edge) -> float | None:
    """An edge's ``taper:`` ratio with the genome's delta folded in (§2.4).

    ``None`` for every edge that declares none, which is every edge in the
    shipped corpus.  The three resolve-time findings of §2.7 fire here,
    because a house may move a declared DOF and only the **resolved** ratio is
    the one the renderer draws:

    * ``taper-widens`` -- above 1.  The refusal is the construct's structural
      content, not a validation convenience: the population pins a *direction*
      and frees a *magnitude*, so the language makes the direction a different
      **description** (name the other end) and the magnitude a number.  Two
      spellings of one statement is the drift Rule Zero exists to make
      impossible, and it is also what keeps :func:`_check_body_box`
      conservative -- with ``ratio <= 1`` a tapered stroke is never wider than
      the untapered one the box check reads.
    * ``taper-nonpositive`` -- at or below 0.  A stroke of no width is not a
      narrow stroke.
    * ``taper-inert`` -- exactly 1, a **warning** on ``port-junction-inert``'s
      precedent.  An author who writes it is being explicit, which is not
      wrong, but the line is doing nothing and will silently stop being true
      if the neutral moves.  Four of 72 faces draw the exclamation bar
      with parallel sides; that is the *absence* of the declaration, not a
      declaration with a neutral value.  Because it fires on the resolved value, a house may
      reach it through a ``tunables:`` delta -- which is correct, and means
      the census's ``tapers`` column counts DECLARATIONS, not executions.

    A refused ratio is not drawn: the diagnostic is the answer, and the stroke
    keeps the weight law's own width rather than a wrong one.
    """
    taper = edge.taper
    if taper is None:
        return None
    ratio = float(taper.ratio)
    if taper.tunable is not None:
        ratio += glyph.tunables.get(taper.tunable.name, 0.0)
    where = f"{glyph.name}/edges/{edge.id}/taper"
    if ratio > 1.0 + _TAPER_EPSILON:
        glyph.diagnostics.append(Diagnostic(
            "error", "taper-widens", where,
            f"the resolved ratio is {ratio:.4f}, above 1: a taper says which "
            f"end is thin by NAMING it, so a stroke that widens toward "
            f"{taper.at[0]!r} is a different description -- name the other "
            f"end -- and not a different number (§2.4)"))
        return None
    if ratio <= 0.0:
        glyph.diagnostics.append(Diagnostic(
            "error", "taper-nonpositive", where,
            f"the resolved ratio is {ratio:.4f}: a stroke of no width is not "
            f"a narrow stroke (§2.7)"))
        return None
    if abs(ratio - 1.0) <= _TAPER_EPSILON:
        glyph.diagnostics.append(Diagnostic(
            "warning", "taper-inert", where,
            f"the resolved ratio is exactly 1.0, so the declaration draws the "
            f"stroke the weight law already draws.  A parallel-sided stroke "
            f"is the ABSENCE of a taper, and this line will stop being true "
            f"without saying so if the neutral moves (§2.7)"))
        return None
    return ratio


def _taper_profiles(glyph: _Glyph) -> dict[str, float]:
    """Every edge's resolved taper ratio, computed once per glyph."""
    out: dict[str, float] = {}
    for edge_id, edge in sorted(glyph.alternate.edges.items()):
        ratio = _effective_taper(glyph, edge)
        if ratio is not None:
            out[edge_id] = ratio
    return out


def _taper_at(glyph: _Glyph, edge_id: str, parameter: float) -> float:
    """``m`` at a whole-edge arc fraction -- the ink domain's own reading."""
    ratio = glyph.tapers.get(edge_id)
    if ratio is None:
        return 1.0
    taper = glyph.alternate.edges[edge_id].taper
    assert taper is not None
    return taper_multiplier(parameter, ratio, tent=taper.is_tent,
                            at_start=taper.at[0] ==
                            glyph.alternate.edges[edge_id].from_node)


def _axis_ink_extent(law: WeightLaw, role: str, tangent: Point, axis: str) -> float:
    """How far ink reaches past the centerline along one frame axis.

    The same law as :func:`_ink_extent`'s body case, read along a cardinal:
    a stroke running parallel to the axis has no ink beyond its centerline in
    that axis, one running across it has a full half-weight.
    """
    unit = normalize(tangent)
    if unit == (0.0, 0.0):
        return 0.0
    angle = direction_deg(unit)
    weight = law.weight(role, angle)
    across = abs(math.sin(math.radians(angle))) if axis == "h" \
        else abs(math.cos(math.radians(angle)))
    return 0.5 * weight * across


def _ink_extreme(glyph: _Glyph, edge_id: str, axis: str, sign: int,
                 stretch: tuple[float, float] | None = None) -> float:
    """The rendered ink extreme of one constructed edge, in font units.

    §3.5: *ink extents are computed, not assumed* -- from the constructed
    centerline plus the nominal local weight law.  The frame-limit clamp needs
    no special case here: a loop box side sitting on a frame limit is already
    inset by half a weight at construction, so sampling it and adding the
    local extent returns the frame value itself, which is what §3.5 requires
    of an ink-pinned side.

    ``stretch`` limits the reading to the part of the path between two
    whole-path parameters (:func:`_waypoint_stretch`); a free end's cut face
    counts only where that end bounds the stretch.
    """
    construction = glyph.built[edge_id]
    role = glyph.alternate.edges[edge_id].role
    index = 0 if axis == "h" else 1
    best: float | None = None
    count = len(construction.cubics)
    low, high = stretch if stretch is not None else (0.0, 1.0)
    for position, cubic in enumerate(construction.cubics):
        for step in range(33):
            t = step / 32.0
            if not low - 1e-9 <= (position + t) / count <= high + 1e-9:
                continue
            point = cubic_point(cubic, t)
            extent = _axis_ink_extent(_edge_law(glyph, edge_id), role,
                                      cubic_tangent(cubic, t), axis)
            # An ink(...) placement is solved against the stroke's own
            # edge, so a tapered stroke moves the fixed point, and the ink
            # pass must therefore read the MULTIPLIER and not the bare law.
            # No shipped glyph combines the two and none is
            # proposed; the dependency is real and this is where it lives.
            if edge_id in glyph.tapers:
                extent *= _taper_at(glyph, edge_id, (position + t) / count)
            reach = point[index] + sign * extent
            if best is None or sign * reach > sign * best:
                best = reach
    if best is None:
        raise ResolveError(f"{glyph.name}/edges/{edge_id}: no ink to measure")
    ends = tuple(at for at in (0.0, 1.0) if low - 1e-9 <= at <= high + 1e-9)
    for reach in _terminal_face_reaches(glyph, edge_id, axis, sign, ends):
        if sign * reach > sign * best:
            best = reach
    return best


def _waypoint_stretch(glyph: _Glyph, key: object
                      ) -> tuple[float, float] | None:
    """The part of its edge an ink claim on a through waypoint is about.

    **An ink claim on a waypoint is met by the ink between the waypoint's
    neighbouring anchors on its edge, not by the whole edge's.**  A waypoint
    names a place on the stroke, and the edge's extreme in the claim's
    direction can belong to another part of it: the s's upper side is the
    leftmost ink of the upper bowl, but the whole spine's leftmost ink is the
    lower terminal on the frame's left, which no move of the side can reach.
    Where the waypoint is its edge's extreme (a hook's crown, a bowl's
    bottom) the stretch holds that extreme and the reading is the edge's.

    ``None`` for a node, whose claim stays on the whole edge.
    """
    if isinstance(key, str):
        return None
    edge_id, index = key                                  # type: ignore[misc]
    anchors = glyph.built[edge_id].anchors
    own = anchors.get(f"through[{index}]")
    if own is None:
        return None
    others = [value for name, value in anchors.items()
              if name not in ("blend", f"through[{index}]")]
    low = max((value for value in others if value < own), default=0.0)
    high = min((value for value in others if value > own), default=1.0)
    return (low, high)


def _terminal_face_reaches(glyph: _Glyph, edge_id: str, axis: str, sign: int,
                           ends: tuple[float, ...] = (0.0, 1.0)) -> list[float]:
    """How far the cut face at each free end of ``edge_id`` reaches along ``axis``.

    The body loop above reads the stroke's rails, and on a diagonal stroke
    the rails are not where the ink stops: a cardinal cut plane through the
    end node makes a face whose corners sit ``(w/2) / |sin(plane, stroke)|``
    out along the plane (:func:`_ink_extent`'s cut case), and along a frame
    axis that reaches ``(w/2) |p.d| / |p x u|`` past the node where the rail
    reaches ``(w/2) |u x d|``.  Measured before this read the face: the
    less-than sign's arms, ``ink()``-anchored at their tips and cut vertical
    on the body edge, stopped 9 units (0.013 of cap) past their rows, and the
    circumflex's feet 60 units (0.086 of cap) past theirs.  Rounded and
    pointed ends fall through :func:`_ink_extent` to the reach the body loop
    already found, so only a cut face on a diagonal changes an answer.
    """
    edge = glyph.alternate.edges[edge_id]
    index = 0 if axis == "h" else 1
    axis_unit = (1.0, 0.0) if axis == "h" else (0.0, 1.0)
    contributions = None
    out: list[float] = []
    for node_id, at in ((edge.from_node, 0.0), (edge.to_node, 1.0)):
        if (node_id is None or at not in ends
                or glyph.alternate.degree(node_id) != 1):
            continue
        if contributions is None:
            contributions = _contributions(glyph)
        for role, tangent, style, plane, _outgoing, law in contributions.get(node_id, ()):
            if style is None or plane is None:
                continue
            extent = _ink_extent(law, role, tangent, axis_unit, style, plane)
            if edge_id in glyph.tapers:
                extent *= _taper_at(glyph, edge_id, at)
            out.append(glyph.nodes[node_id].position[index] + sign * extent)
    return out


def _node_ink_edge(glyph: _Glyph, node_id: str, axis: str, sign: int) -> float:
    """The ink edge at one node, in font units -- ``ink_inset``'s measurement.

    The node's own ink, not its edge's extreme: §3.6 states where *the stem's*
    ink edge sits, and the stem's ink edge at the node is the centerline plus
    the largest half-weight any stroke meeting there contributes.  **At a cut
    end the ink is the cut face's**: the face's corner reaches
    ``(w/2)·|p·x̂|/|p×u|`` along the axis (:func:`_ink_extent`), not the
    stroke's body half-weight, so a reach is measured to the end's INK with
    its face included (DESCRIPTION-SPEC §2).  A node that is no end (the a's
    stem top, a joint) has no face and reads the body as before.
    """
    contributions = _contributions(glyph).get(node_id, ())
    position = glyph.nodes[node_id].position
    index = 0 if axis == "h" else 1
    if not contributions:
        return position[index]
    direction = (float(sign), 0.0) if axis == "h" else (0.0, float(sign))
    extent = max(
        (_ink_extent(law, role, tangent, direction, style, plane)
         if plane is not None
         else _axis_ink_extent(law, role, tangent, axis))
        for role, tangent, style, plane, _out, law in contributions)
    return position[index] + sign * extent


def _collect_ink_targets(glyph: _Glyph, placements: Mapping[object, _Placement]
                         ) -> None:
    """Record every ink-domain claim, and seed its centerline control."""
    alternate = glyph.alternate
    frame_map = glyph.frame_map

    def to_font(axis: str, value: float) -> float:
        return frame_map.x(value) if axis == "h" else frame_map.y(value)

    def edge_of(key: object) -> str | None:
        if not isinstance(key, str):
            return key[0]
        for edge_id, edge in sorted(alternate.edges.items()):
            if key in (edge.from_node, edge.to_node):
                return edge_id
            if any(isinstance(item, NodeRef) and item.node == key
                   for item in edge.through):
                return edge_id
        return None

    def sign_of(edge_id: str, key: object, axis: str, value: float) -> int:
        """Which extreme the control governs: the one it is nearer to.

        An edge whose other anchors are all level with this one -- a
        horizontal arm anchored at its end, whose other end is ``solve`` or
        ``level()`` -- gives that question no answer, and the old fall-back
        (the maximum) put the square bracket's lower arm a stroke below its
        row.  The tie goes to the frame's own half: a claim in the lower
        half of the frame is about the minimum, one in the upper half about
        the maximum, which is what a level arm's ink claim means.
        """
        others: list[float] = []
        for other in derive.anchor_keys(alternate.edges[edge_id]):
            if other == key:
                continue
            anchor = (glyph.nodes.get(other) if isinstance(other, str)
                      else glyph.waypoints.get(other))
            if anchor is None:
                place = placements.get(other)
                if place is None or place.desc[axis] is None:
                    continue
                others.append(to_font(axis, place.desc[axis]))
            else:
                others.append(anchor.position[0 if axis == "h" else 1])
        if not others or all(abs(other - value) < 1e-6 for other in others):
            return 1 if value >= to_font(axis, 0.5) else -1
        return 1 if value >= sum(others) / len(others) else -1

    # Every ink anchor's first guess is seeded BEFORE any sign is chosen, so
    # that ``sign_of`` compares an anchor against its edge's other anchors
    # whether they sort before or after it.  Measured: the dollar sign's
    # broken bar has an upper stub whose both ends are ink anchors above the
    # frame's half; read in sorted order its foot saw no other, fell back to
    # the frame half, took the maximum and never converged (residual 0.14).
    for key, placement in sorted(placements.items(), key=repr):
        for axis in ("h", "v"):
            value = _authored_value(alternate, key, axis)
            if value is None or value.kind != "ink":
                continue
            inner = value.form.inner
            target_desc = _describe(glyph, inner, axis, f"{glyph.name}/{key}")
            if not _names_a_limit(axis, inner, target_desc) \
                    and placement.desc[axis] is None:
                placement.desc[axis] = target_desc
    for key, placement in sorted(placements.items(), key=repr):
        for axis in ("h", "v"):
            value = _authored_value(alternate, key, axis)
            if value is None:
                continue
            if value.kind == "ink":
                inner = value.form.inner
                target_desc = _describe(glyph, inner, axis, f"{glyph.name}/{key}")
                if _names_a_limit(axis, inner, target_desc):
                    # The ink domain has TWO solvers and the value picks
                    # which.  An ink claim on a value that NAMES a frame limit
                    # is §4's frame-limit inset -- the node comes in by its own
                    # measured half-width so its ink lands on the limit -- and
                    # an ink claim anywhere else is §3.4/§3.5's measured pass
                    # below.  It is what makes `left` and `ink(left)` one
                    # value: the frame words are the ink domain's sugar, so
                    # they must resolve through the door the long form does.
                    placement.desc[axis] = target_desc
                    placement.metric[axis] = inner.kind == "metric"
                    placement.limited[axis] = True
                    continue
                placement.desc[axis] = target_desc   # first guess: the ink value
                placement.metric[axis] = False
                placement.limited[axis] = False
                edge_id = edge_of(key)
                if edge_id is None:
                    raise ResolveError(f"{glyph.name}: ink(...) on {key!r}, which "
                                       f"belongs to no edge")
                glyph.ink_targets.append(_InkTarget(
                    kind="anchor", key=key, axis=axis,
                    sign=sign_of(edge_id, key, axis, to_font(axis, target_desc)),
                    edge=edge_id, target=to_font(axis, target_desc),
                    where=f"{glyph.name}/{key}/{axis}", source=value.source))
            elif value.kind == "ink_inset":
                form = value.form
                assert isinstance(form, InkInset)
                if form.reach is not None:
                    # a FREE reach: the freedom's neutral plus the genome's
                    # delta, like any freedom (DESCRIPTION-SPEC §2)
                    reach = _describe(glyph, form.reach, axis,
                                      f"{glyph.name}/{key}/{axis}")
                else:
                    reach = glyph.registry.class_value(form.table,
                                                       glyph.style_class)
                limit = 0.0 if form.limit == "left" else 1.0
                sign = -1 if form.limit == "left" else 1
                target_desc = limit - sign * reach
                if frame_limit(axis, target_desc) is not None:
                    # A reach of nothing stands the ink ON the limit, and an
                    # ink claim on the limit is §4's frame-limit inset, met
                    # where `right` is met -- the rule the `ink` branch above
                    # states for a value landing on a limit: the meaning is
                    # the value's, not the spelling's.
                    placement.desc[axis] = target_desc
                    placement.metric[axis] = False
                    placement.limited[axis] = True
                    continue
                # One first guess for both doors: where an end on the limit
                # stands after its inset, moved in by the reach -- the reach
                # less the end's own ink past its centreline.  A stem's ink is
                # a half stem, so the guess is 1 - reach - w/2, the closed
                # form §3.6 quotes, before any geometry; a cut end's ink is
                # its face's, so its guess is taken again once its plane is
                # decided on its limit (:func:`_decide_inset_planes`).
                half = 0.5 * glyph.law.stem / (glyph.frame.body_right
                                               - glyph.frame.body_left)
                placement.desc[axis] = target_desc - sign * half
                placement.metric[axis] = False
                placement.limited[axis] = False
                if isinstance(key, str):
                    glyph.inset_limits[key] = FrameLimit(axis, sign)
                glyph.ink_targets.append(_InkTarget(
                    kind="inset", key=key, axis=axis, sign=sign, edge="",
                    target=to_font(axis, target_desc),
                    where=f"{glyph.name}/nodes/{key}/at/{axis}",
                    source=value.source))
    for edge_id, edge in sorted(alternate.edges.items()):
        # §4.3: this edge IS that edge, scaled -- its own width is generated
        # from the other's *measured ink*, centred, every pass (§3.5).
        if edge.same is not None:
            same = edge.same
            if same.transform != "scale" or same.anchor != "centred":
                raise ResolveError(
                    f"{glyph.name}/edges/{edge_id}/same: the resolver builds "
                    f"the scale/centred form; {same.transform}/{same.anchor} has no "
                    f"consumer in the corpus and no resolver semantics yet")
            if same.ratio_value is None:
                raise ResolveError(f"{glyph.name}/edges/{edge_id}/same: a scale "
                                   f"needs its ratio (§4.3)")
            half = 0.5 * float(same.ratio_value)
            for side, sign in (("left", -1), ("right", 1)):
                if getattr(edge.box, side) is not None:
                    continue
                glyph.boxes[edge_id][side] = (to_font("h", 0.5 + sign * half),
                                              False)
                glyph.ink_targets.append(_InkTarget(
                    kind="same", key=(edge_id, side), axis="h", sign=sign,
                    edge=edge_id, target=to_font("h", 0.5 + sign * half),
                    where=f"{glyph.name}/edges/{edge_id}/same",
                    source=f"same({same.as_edge}, {same.ratio_value})",
                    of_edge=same.as_edge, ratio=float(same.ratio_value)))
        if edge.box is None:
            continue
        for side in ("left", "right", "top", "bottom"):
            value = getattr(edge.box, side)
            if value is None or value.kind != "ink":
                continue
            axis = "h" if side in ("left", "right") else "v"
            sign = 1 if side in ("right", "top") else -1
            target_desc = _describe(glyph, value.form.inner, axis,
                                    f"{glyph.name}/edges/{edge_id}/box/{side}")
            target = to_font(axis, target_desc)
            glyph.boxes[edge_id][side] = (target, False)
            glyph.ink_targets.append(_InkTarget(
                kind="box", key=(edge_id, side), axis=axis, sign=sign,
                edge=edge_id, target=target,
                where=f"{glyph.name}/edges/{edge_id}/box/{side}",
                source=value.source))


def _collect_relation_targets(glyph: _Glyph,
                              placements: Mapping[object, _Placement]) -> None:
    """§4.1: each relation's one solved DOF, as an ink-domain target (§3.5).

    ``width-ratio`` states one element's extent as a ratio of another's, in a
    stated domain; the DOF it solves is whichever anchor of its own element the
    file marked ``solve``.  ``widest-at`` states a v and solves nothing on its
    own -- its h is the paired width-ratio's (§4.1's table) -- so it enters as
    the ordinary authored value it is.
    """
    owned = derive.relation_dofs(glyph.alternate)
    for relation in glyph.alternate.relations:
        if relation.kind != "width-ratio":
            continue
        edge = glyph.alternate.edges.get(relation.of)
        source = glyph.alternate.edges.get(relation.to or "")
        if edge is None or source is None:
            raise ResolveError(
                f"{glyph.name}/relations: {relation.kind} names "
                f"{relation.of!r} and {relation.to!r}; one of them is not an "
                f"edge of this alternate (§4.1)")
        dofs = [dof for dof, owner in sorted(owned.items(), key=repr)
                if owner is relation]
        if len(dofs) != 1 or dofs[0][1] != "h":
            raise ResolveError(
                f"{glyph.name}/relations: a width-ratio solves exactly one "
                f"marked 'solve' h of {relation.of!r}; this one names "
                f"{len(dofs)} ({sorted(map(repr, dofs))}) (§4.1/§2.5)")
        key, axis = dofs[0]
        placement = placements[key]
        # first guess: the ratio applied to the frame, centred on the element's
        # own left; the fixed point takes it the rest of the way.
        placement.desc[axis] = float(relation.value or 0.0)
        placement.metric[axis] = False
        placement.limited[axis] = False
        glyph.ink_targets.append(_InkTarget(
            kind="relation", key=key, axis=axis, sign=1, edge=relation.of,
            target=glyph.frame_map.x(float(relation.value or 0.0)),
            where=f"{glyph.name}/relations/{relation.kind}",
            source=f"{relation.kind}({relation.of}/{relation.to} = "
                   f"{relation.value})",
            of_edge=relation.to or "", ratio=float(relation.value or 0.0)))


def _collect_root_targets(glyph: _Glyph,
                          placements: Mapping[object, _Placement]) -> None:
    """``placed: root`` (DESCRIPTION-SPEC §3.3): a stated height read at a root.

    At an ``along`` seat the member roots on its host's centreline the gap
    away from the ``at:`` node.  Where the block says ``placed: root``, the
    height the node's description states is the ROOT's -- where the member
    leaves its host, which is the quantity the eye reads as the knee and the
    population's row measures -- and the node stands the gap back along the
    host from there.  The claim joins stage 5's fixed point as an ink claim
    does: the node's stated height is its first guess, and each pass seats it
    under the root on the host as built (:func:`_seat_node_under_root`).
    """
    for edge_id, edge in sorted(glyph.alternate.edges.items()):
        for meets in edge.meets:
            if meets.seat != "along" or getattr(meets, "placed",
                                                "node") != "root":
                continue
            where = f"{glyph.name}/edges/{edge_id}/meets/placed"
            node_id = meets.at
            host_id = meets.host_edge
            host = glyph.alternate.edges.get(host_id or "")
            placement = placements.get(node_id)
            if host is None or placement is None or node_id is None:
                raise ResolveError(f"{where}: placed: root names no host or "
                                   f"no node to seat")
            if host.form != "line":
                raise ResolveError(
                    f"{where}: placed: root seats the node the gap back along "
                    f"a straight host; {host_id!r} is a {host.form} "
                    f"(meets-placed-root-off-a-line)")
            stated = placement.desc["v"]
            if stated is None or frame_limit("v", stated) is not None:
                raise ResolveError(
                    f"{where}: placed: root reads the height {node_id!r} "
                    f"states, and it states none off a frame limit "
                    f"(meets-placed-root-unstated)")
            glyph.ink_targets.append(_InkTarget(
                kind="root", key=node_id, axis="v", sign=1, edge=host_id,
                target=glyph.frame_map.y(stated), where=where,
                source="placed: root", of_edge=edge_id,
                ratio=_limb_gap(glyph, edge, meets)))


def _root_far_end(glyph: _Glyph, entry: _InkTarget) -> tuple[Point, Point]:
    """The seated node's position, and its host line's other end, as built."""
    node = glyph.nodes[entry.key].position                 # type: ignore[index]
    cubics = glyph.built[entry.edge].cubics
    ends = (cubics[0][0], cubics[-1][3])
    return node, max(ends, key=lambda end: distance(end, node))


def _root_height(glyph: _Glyph, entry: _InkTarget) -> float:
    """Where the member roots on its host now: the gap along the line, in y.

    Read on the line itself.  The along seat's own walk
    (:func:`_walk_from`) stops at the first of 64 samples a curve past the
    gap, so the root it draws stands up to one sample further along the host
    than the gap; the claim is the gap's, which converges, and the seat keeps
    the walk it has always taken.
    """
    node, far = _root_far_end(glyph, entry)
    length = math.hypot(far[0] - node[0], far[1] - node[1])
    return node[1] + entry.ratio * (far[1] - node[1]) / length


def _seat_node_under_root(glyph: _Glyph, entry: _InkTarget) -> None:
    """Stand the node so the root, the gap along its line host, is on target.

    The host is the straight line from the node to its far end, so the root's
    height is ``y + gap * (far_y - y) / |far - node|`` -- rising with ``y`` for
    any gap shorter than the host -- and the node's height that puts it on the
    target is found by bisection within one gap of the target, either side,
    since a root stands no further than the gap from its node, above it or
    (under a transform turning the glyph over) below.  The far
    end moves only by its own inset as the host's angle changes, which the
    next pass takes up.
    """
    node, far = _root_far_end(glyph, entry)
    gap, target = entry.ratio, entry.target

    def root_y(y: float) -> float:
        length = math.hypot(far[0] - node[0], far[1] - y)
        return y + gap * (far[1] - y) / length

    low, high = target - gap, target + gap
    for _ in range(60):
        middle = 0.5 * (low + high)
        if root_y(middle) < target:
            low = middle
        else:
            high = middle
    anchor = glyph.nodes[entry.key]                        # type: ignore[index]
    assert anchor.authored is not None
    height = 0.5 * (low + high)
    anchor.authored = (anchor.authored[0], height)
    anchor.position = anchor.authored


def _refresh_derived_targets(glyph: _Glyph) -> None:
    """Re-read the targets that are another element's ink, not a number (§3.5)."""
    for entry in glyph.ink_targets:
        if entry.kind not in ("same", "relation"):
            continue
        if entry.kind == "same":
            low = _ink_extreme(glyph, entry.of_edge, entry.axis, -1)
            high = _ink_extreme(glyph, entry.of_edge, entry.axis, +1)
            centre = 0.5 * (low + high)
            entry.target = centre + entry.sign * 0.5 * entry.ratio * (high - low)
            continue
        # §4.1's extent, and the domain question inside it.  Both elements of a
        # width-ratio are measured from ONE origin -- the frame's body limit on
        # the far side -- so the construct's own quantity is the cited row's
        # right-reach ratio wherever the two elements share that side, which is
        # the coincidence §8.5 makes the corpus declare in `note:`.  Measuring
        # each element's own bounding width instead would compare two spans
        # with different left edges and bind to no measured row.
        origin = (glyph.frame.body_left if entry.sign > 0
                  else glyph.frame.body_right)
        reach = _ink_extreme(glyph, entry.of_edge, entry.axis, entry.sign)
        entry.target = origin + entry.ratio * (reach - origin)


def _authored_value(alternate: Alternate, key: object, axis: str):
    if isinstance(key, str):
        node = alternate.nodes.get(key)
        return None if node is None else getattr(node, f"at_{axis}")
    edge_id, index = key
    edge = alternate.edges.get(edge_id)
    if edge is None or index >= len(edge.through):
        return None
    item = edge.through[index]
    return getattr(item, axis) if isinstance(item, Waypoint) else None


def _adjust_ink(glyph: _Glyph, *, apply: bool = True) -> float:
    """One ink-domain pass; returns the worst residual in frame units.

    §3.5's loop, in one function: construct all participating elements ->
    measure their ink extents -> adjust the solved DOF by the residual ->
    reconstruct (the caller rebuilds).  Monotone for the superellipse family,
    so the residual falls by roughly an order of magnitude per pass.

    With ``apply=False`` it only measures, which is how the caller decides to
    stop: a pass that moves nothing must not leave the *built* curves one
    correction behind the positions everything downstream reads.
    """
    worst = 0.0
    span = (glyph.frame.body_right - glyph.frame.body_left)
    _refresh_derived_targets(glyph)
    for entry in glyph.ink_targets:
        index = 0 if entry.axis == "h" else 1
        if entry.kind in ("box", "same"):
            achieved = _ink_extreme(glyph, entry.edge, entry.axis, entry.sign)
            edge_id, side = entry.key                       # type: ignore[misc]
            current, is_limit = glyph.boxes[edge_id][side]
            if apply:
                glyph.boxes[edge_id][side] = (current + entry.target - achieved,
                                              is_limit)
        elif entry.kind == "root":
            achieved = _root_height(glyph, entry)
            if apply:
                _seat_node_under_root(glyph, entry)
        else:
            if entry.kind == "inset":
                achieved = _node_ink_edge(
                    glyph, entry.key, entry.axis, entry.sign)  # type: ignore[arg-type]
            else:
                achieved = _ink_extreme(glyph, entry.edge, entry.axis, entry.sign,
                                        _waypoint_stretch(glyph, entry.key))
            anchor = (glyph.nodes[entry.key] if isinstance(entry.key, str)
                      else glyph.waypoints[entry.key])      # type: ignore[index]
            assert anchor.authored is not None
            if apply:
                moved = list(anchor.authored)
                moved[index] += entry.target - achieved
                anchor.authored = (moved[0], moved[1])
                anchor.position = anchor.authored
        reference = span if entry.axis == "h" else glyph.frame_map.span
        worst = max(worst, abs(entry.target - achieved) / reference)
    if apply:
        _follow_levels(glyph)
    return worst


def _follow_levels(glyph: _Glyph) -> None:
    """Carry every ``level()`` placement to its target's height again.

    ``level()`` is resolved in stage 4.5, before the ink domain, and copies
    the target's AUTHORED v (:func:`_apply_constraint`).  An ink claim
    moves an anchor's authored position, so a placement level with an ink
    anchor would otherwise keep the height its target had before the ink was
    solved, and the two would part by exactly the ink correction.  No
    ``level()`` target in the corpus carried an ink claim when this was
    written, so it moves nothing that was level before.
    """
    for key, target in glyph.levels:
        source = (glyph.nodes.get(target) if isinstance(target, str)
                  else glyph.waypoints.get(target))
        anchor = (glyph.nodes.get(key) if isinstance(key, str)
                  else glyph.waypoints.get(key))
        if source is None or anchor is None or source.authored is None:
            continue
        assert anchor.authored is not None
        height = source.authored[1]
        if abs(anchor.authored[1] - height) <= 1e-12:
            continue
        anchor.authored = (anchor.authored[0], height)
        anchor.position = (anchor.position[0], height)


# ---------------------------------------------------------------------------
# the ink-referenced frame inset
# ---------------------------------------------------------------------------

#: A cut plane closer than this to its own stroke would send the cap corners to
#: infinity; ``auto`` never picks one (it takes the cardinal nearer the
#: perpendicular, so the angle is at least 45°), and an authored plane or a
#: genome's fixed ``horizontal`` / ``vertical`` that would falls back to that
#: rule (:func:`_terminal_reference`, :func:`_shear_reference`): an
#: unbounded inset is never the right answer.
_MIN_CUT_PLANE_ANGLE_DEG = 30.0

#: How near a style's terminal angle may turn a cardinal cut toward its stroke
#: (:func:`_held_tilt`).  The chain never chooses nearer: ``auto`` takes the
#: cardinal nearer the perpendicular, so the plane it cuts on stands at least
#: 45 degrees off the stroke, and a tilt is a finish on that choice, not a
#: second choice of plane.  At the construction's own floor
#: (:data:`_MIN_CUT_PLANE_ANGLE_DEG`, 30) the face reaches a whole stroke
#: width either side of the node, and the e's tail at +30 ran its lower
#: corner back under the bowl as a spike.
_MIN_TILTED_CUT_DEG = 45.0

#: **An end the description stands on a metric line is cut on that line,
#: whatever angle its stroke leaves the line at** (rule, 2026-12-07).  The
#: claim ``finish: {plane: on(<line>)}`` says where the end stands, not how
#: steep its stroke is, and a dial that tilts the stroke (a shorter x-height
#: lays the k's arm down, a wider width lays the K's arm down) does not move
#: the end off its line: under the 30-degree floor the k's arm at x-height
#: 420 on serif-slab (27.6 degrees) was cut on the body box's right edge
#: instead, its node dropped 39 units under the x-height, and the serif
#: renderer turned its slab upright.  The face such a cut makes is
#: ``(w/2)/sin`` either side of the node -- 2.6 half-weights at the
#: x-height's lowest offered setting -- and :func:`_ink_extent` measures it
#: like any other.  Only a stroke lying along its own line has no face; this
#: sine, the cut construction's own (``geom._MIN_CUT_SINE``), is where the
#: arithmetic stops, not a rule about how a letter is drawn.
_MIN_LINE_CUT_SINE = 0.05


def _plane_separation(reference: str, direction: float) -> float:
    """How far a cardinal plane runs from the stroke it cuts, in degrees."""
    if reference == "perpendicular":
        return 90.0
    plane_deg = 0.0 if reference == "horizontal" else 90.0
    return abs(((direction - plane_deg + 90.0) % 180.0) - 90.0)


def _terminal_reference(glyph: "_Glyph", node_id: str, role: str,
                        policy_reference: str, *, direction: float,
                        position: Point, outward: Point, angle_deg: float,
                        limits: Sequence[FrameLimit] = ()) -> str:
    """The reference this end's cut plane is resolved from.

    **An authored plane is taken, and the two conditions §5.2's chain would
    CHOOSE with become findings instead.**  The population says the plane at
    the 24 corner terminals is structure, not style, and a structural fact
    stated by the corpus is not something a fit test against a body box gets
    to overrule silently.  So:

    * ``_face_fits`` **reports** instead of declining (``authored-plane-
      overflows``).  The lateral overflow inset stays and applies to the
      authored plane exactly as it does to a chosen one -- it is what closes
      the K sliver -- so the report is about the face that is
      still too wide for the box after the inset has done what it can.
    * :data:`_MIN_CUT_PLANE_ANGLE_DEG` stays a **floor**, and it is the one
      condition that still chooses.  It is not a taste rule: below it
      :func:`_ink_extent` does not use the cut-face formula at all (its own
      ``floor``), so the inset cannot absorb the overflow and the body-box
      check must then reject ink the description asked for.  A plane the frame
      law cannot even measure is not a plane this engine can draw, so the end
      falls back to the chain and says so (``authored-plane-near-parallel``).

    Where the plane is ``auto`` -- every free end in the corpus but the 24 --
    this returns the genome's own policy reference and nothing changes.
    """
    spec = glyph.alternate.terminals.get(node_id)
    finish = spec.finish if spec is not None else None
    where = f"{glyph.name}/terminals/{node_id}"

    def report(code: str, message: str) -> None:
        if (node_id, code) in glyph.plane_findings:
            return
        glyph.plane_findings.add((node_id, code))
        glyph.diagnostics.append(Diagnostic("warning", code, where, message))

    if finish is None or finish.reference == "auto":
        if policy_reference in ("horizontal", "vertical"):
            separation = _plane_separation(policy_reference, direction)
            if separation < _MIN_CUT_PLANE_ANGLE_DEG:
                report("shear-reference-near-parallel",
                       f"shear_reference {policy_reference!r} (the "
                       f"{role!r} role's, roles.terminal.shear_reference or "
                       f"terminal_roles.{role}.shear_reference) runs "
                       f"{separation:.2f} deg from this stroke, inside the "
                       f"{_MIN_CUT_PLANE_ANGLE_DEG:.0f} deg floor, so its face "
                       f"would be unbounded; this end is cut on the cardinal "
                       f"nearer square to it instead (ARCHITECTURE §5.2)")
        return policy_reference
    reference = finish.reference

    separation = _plane_separation(reference, direction)
    if _stands_on_its_line(finish, reference, direction):
        pass                            # cut on its line at any angle
    elif separation < _MIN_CUT_PLANE_ANGLE_DEG:
        report("authored-plane-near-parallel",
               f"the authored plane {finish.source} runs {separation:.2f} deg "
               f"from this {role!r} stroke, inside the "
               f"{_MIN_CUT_PLANE_ANGLE_DEG:.0f} deg floor the frame law itself "
               f"keeps (_ink_extent), so the face has no measurable extent and "
               f"the chain's plane is drawn instead (ARCHITECTURE §5.2)")
        return policy_reference
    fits = _face_fits(glyph, role, position, outward, angle_deg, limits)
    if not fits(reference):
        base = 0.0 if reference == "horizontal" else 90.0
        radians = math.radians(
            base + _held_tilt(reference, angle_deg, outward))
        plane = (math.cos(radians), math.sin(radians))
        sine = abs(cross(plane, outward))
        weight = glyph.law.weight(role, direction_deg(outward))
        half = (0.5 * weight * abs(plane[0]) / sine
                if sine > 1e-6 else 0.5 * weight)
        width = glyph.frame.body_right - glyph.frame.body_left
        report("authored-plane-overflows",
               f"the authored plane {finish.source} makes a face "
               f"{2 * half:.1f} units wide on a body box {width:.0f} units "
               f"wide, so it cannot be brought inside by the lateral overflow "
               f"inset; the plane is drawn as authored and this is the report "
               f"(_face_fits is a validator, not a chooser: ARCHITECTURE "
               f"§5.2)")
    return reference


def _stands_on_its_line(finish, reference: str, direction: float) -> bool:
    """Is this an end the description stands on a metric line, which is cut
    on that line's plane at any angle (:data:`_MIN_LINE_CUT_SINE`)?"""
    if finish is None or finish.plane != "on" or reference != "horizontal":
        return False
    return abs(math.sin(math.radians(direction))) >= _MIN_LINE_CUT_SINE


def _end_plane(glyph: _Glyph, node_id: str, role: str, policy, *,
               direction: float, position: Point, outward: Point) -> str:
    """The cardinal a cut end's plane resolves to (ARCHITECTURE §5.2).

    ``"horizontal"``, ``"vertical"`` or ``"perpendicular"``: the authored
    plane or the genome's reference (:func:`_terminal_reference`) resolved by
    §5.2's chain (:func:`_shear_reference`) where the end stands.  Every site
    that reads an end's plane -- the inset's contributions, the body-box
    check and terminal assembly -- reads it here, so they agree.

    **The aperture lever moves a stroke's end; it does not re-decide how the
    end is cut.**  The chain decides from where the end stands, and stage 5's
    insets place the end by the plane it chose (a vertical cut on the s's
    right limit stands on the edge, a horizontal one a face's half-width
    inboard of it).  While :func:`_adjust_apertures` moves a mouth terminal,
    the plane taken freely is held (``glyph.held_planes``): re-decided at a
    trial position, the chain flips between the two cardinals as the end's
    direction crosses a boundary, and an end placed for one plane is drawn
    under the other -- a face reaching out of the body box, or a terminal a
    tenth of the width inboard.  A held plane the end has turned to within
    :data:`_MIN_CUT_PLANE_ANGLE_DEG` of cannot cut it at all, and the chain
    decides there as it does everywhere else: a terminal moved along its
    frame limit never goes that far (:func:`_move_along_limit`), one moved
    along its stroke can.
    """
    held = glyph.held_planes.get(node_id)
    if held is not None and _plane_cuts(held, direction):
        return held
    limits = _plane_limits(glyph, node_id)
    reference = _terminal_reference(
        glyph, node_id, role, policy.shear_reference, direction=direction,
        position=position, outward=outward, angle_deg=policy.angle,
        limits=limits)
    spec = glyph.alternate.terminals.get(node_id)
    if _stands_on_its_line(spec.finish if spec is not None else None,
                           reference, direction):
        resolved = reference            # the line it stands on, at any angle
    else:
        resolved = _shear_reference(
            reference, direction, limits,
            _face_fits(glyph, role, position, outward, policy.angle, limits))
    glyph.plane_decisions[node_id] = resolved
    return resolved


def _plane_limits(glyph: _Glyph, node_id: str) -> tuple[FrameLimit, ...]:
    """The limits an end's cut plane is chosen against (ARCHITECTURE §5.2).

    The limits it stands on, and the limit an ``ink_inset()`` stands it a
    stated reach inside of: **an end standing a stated inset inside a limit
    is cut on that limit's plane, as an end on the limit is.**  The inset
    says where the ink stops short of the limit, not that the stroke has
    turned away from it.
    """
    limits = tuple(glyph.nodes[node_id].limits)
    inset = glyph.inset_limits.get(node_id)
    if inset is not None and inset not in limits:
        limits += (inset,)
    return limits


def _decide_inset_planes(glyph: _Glyph) -> None:
    """Decide each inset end's cut plane once, on its limit, and hold it.

    **An end an ``ink_inset()`` places is cut on the plane §5.2's chain gives
    an end standing on the limit its reach is measured from** -- decided
    ONCE, here, before the ink claim moves the end, and held through stage
    5's passes and the aperture lever (``glyph.held_planes``).  The end is
    stood on that limit and inset there exactly as an end authored on it is
    (:func:`_apply_insets`, the chain re-deciding freely as the inset moves
    it), every other node standing where the first inset loop has just put
    it, and the plane it settles on is the one it keeps: the reach says
    where the ink stops short of the limit, not how the stroke is cut there.
    The claim places the end by its face, and the face is the plane's:
    re-decided at every pass, the plane and the claim each moved the other,
    and an end could settle under either cardinal depending on where the
    solve began (the s's upper terminal under a vertical cut 14 units in, or
    a horizontal one 61 units in).

    **The end then takes its first guess by the seed rule both doors
    share** (:func:`_collect_ink_targets`): where it stood on its limit after
    its inset, moved in by the reach.  A stem's inset is a half stem
    whatever its plane, so the class-table door's end (the a's stem top, a
    joint) has that guess before any geometry, the closed form; a cut end's
    inset is its face's under its plane, known here.  Started a half stem in
    instead, the s's upper terminal turned within 30 degrees of its limit's
    plane, its held vertical cut could not cut it there, and the pass
    settled under the horizontal cut.
    """
    reseeded = False
    for entry in glyph.ink_targets:
        if entry.kind != "inset" or not isinstance(entry.key, str):
            continue
        node_id = entry.key
        if node_id in glyph.held_planes \
                or glyph.alternate.degree(node_id) != 1:
            continue
        edge_id, _at_start = _terminal_edge(glyph, node_id)
        edge = glyph.alternate.edges[edge_id]
        policy = bridge.terminal_policy(glyph.environment, glyph.terminal_roles,
                                        edge.role)
        style = glyph.alternate.nodes[node_id].terminal or policy.style
        if style not in _CUT_STYLES:
            continue
        limit = glyph.inset_limits[node_id]
        anchor = glyph.nodes[node_id]
        index = 0 if entry.axis == "h" else 1
        edge_at = (glyph.frame_map.x(0.0 if limit.outward < 0 else 1.0)
                   if index == 0
                   else glyph.frame_map.y(0.0 if limit.outward < 0 else 1.0))
        on_limit = list(anchor.position)
        on_limit[index] = edge_at
        anchor.authored = anchor.position = (on_limit[0], on_limit[1])
        anchor.limits = (limit,)
        del glyph.inset_limits[node_id]
        for _ in range(_LIMIT_INSET_ITERATIONS):
            _apply_insets(glyph, only=frozenset({node_id}))
            glyph.built[edge_id] = _construct_edge(glyph, edge)
        _contributions(glyph)          # the chain, where the end now stands
        glyph.held_planes[node_id] = glyph.plane_decisions[node_id]
        inset = anchor.position[index] - edge_at
        anchor.limits = ()
        glyph.inset_limits[node_id] = limit
        seed = list(anchor.position)
        seed[index] = entry.target + inset
        anchor.authored = anchor.position = (seed[0], seed[1])
        reseeded = True
    if reseeded:
        _build_all(glyph)


def _plane_cuts(resolved: str, direction: float) -> bool:
    """Whether a plane resolved to its cardinal can cut a stroke running at
    ``direction``: square to it always, a cardinal from
    :data:`_MIN_CUT_PLANE_ANGLE_DEG` off it."""
    return (resolved == "perpendicular"
            or _plane_separation(resolved, direction)
            >= _MIN_CUT_PLANE_ANGLE_DEG)


def _held_tilt(resolved: str, angle_deg: float, outward: Point) -> float:
    """**The style's terminal angle tilts a cut plane toward its stroke only
    as far as :data:`_MIN_TILTED_CUT_DEG` from it; a plane already nearer
    than that is not tilted toward it at all** (rule, 2026-12-07).

    The tilt is a style's finish on a plane the chain chose; it may not
    take the plane nearer the stroke than the chain itself ever cuts.
    Nearer, the face runs out along the stroke and the inset pulls the end
    back by ``(w/2)/sin``: at +30 the K's and the k's arms, cut on the cap
    line and the x-height, came within 8 degrees of their stroke and their
    ends were pulled back onto the junction on every style that cuts them
    there (neutral grotesque, both test styles, the slab), and the e's tail
    ran its face's corner back under the bowl.  So the tilt is held, per
    end, at the angle that leaves the plane on the floor (or, for an end
    already inside it -- one cut on its line at any angle -- at none toward
    the stroke).  A tilt away from the stroke, or one that keeps the plane
    at least the floor from it, is the style's own, and a square cut is
    never within 60 degrees of its stroke under the slider's +-30.  No end
    at any style's own settings tilts a cardinal cut, so none of them
    moves.
    """
    if resolved not in ("horizontal", "vertical") or angle_deg == 0.0:
        return angle_deg
    base = 0.0 if resolved == "horizontal" else 90.0
    direction = direction_deg(outward)
    untilted = _plane_separation(resolved, direction)
    floor = min(untilted, _MIN_TILTED_CUT_DEG)
    tilted = abs(((direction - base - angle_deg + 90.0) % 180.0) - 90.0)
    if tilted >= floor - 1e-9:
        return angle_deg
    return math.copysign(max(0.0, untilted - floor), angle_deg)


def _plane_vector(resolved: str, angle_deg: float, outward: Point) -> Point:
    """Unit vector *along* a plane already resolved to its cardinal, turned
    by the policy's ``angle_deg``, held off the stroke
    (:func:`_held_tilt`; ARCHITECTURE §5.2)."""
    angle_deg = _held_tilt(resolved, angle_deg, outward)
    if resolved == "horizontal":
        base = 0.0
    elif resolved == "vertical":
        base = 90.0
    else:                                    # perpendicular to the stroke
        base = direction_deg(outward) + 90.0
    radians = math.radians(base + angle_deg)
    return (math.cos(radians), math.sin(radians))


def _ink_extent(law: WeightLaw, role: str, tangent: Point, outward: Point,
                terminal_style: str | None,
                shear_plane: Point | None = None) -> float:
    """How far ink reaches past the centerline in direction ``outward``.

    For the **body** of a stroke the ink reaches
    ``w/2 * |sin(angle between the stroke and the direction)|``.

    A ``cut`` terminal is *not* that: its plane
    passes through the node, so the cap is the chord where the plane crosses
    the two rails, and the cap's corners sit
    ``(w/2) / |sin(angle between the stroke and the plane)|`` out along the
    plane — not ``w/2`` out along the stroke's own normal.  With ``p`` the unit
    plane direction and ``u`` the unit stroke direction that is

        extent(d) = (w/2) * |p·d| / |p × u|

    which reduces to the body formula whenever the plane is perpendicular to
    the stroke, and to exactly the same numbers as before on every axis-aligned
    stroke (a vertical stem cut horizontally: zero along the cut, ``w/2``
    across it).  It differs — and the old formula was wrong — precisely on a
    **diagonal** stroke given a cardinal cut, which is what ``auto`` gives v w
    x y k: those terminals were being pulled a half-weight *off* the metric
    line they should touch (x's ink stopped 28u below the x-height) while
    spilling ``(w/2)/sin`` past the body edge they should touch (v, 8u left of
    the body box, the failing body-box test).

    A ``rounded`` cap reaches ``w/2`` in every direction (§5.2).  ``pointed``
    is treated as ``cut`` here: its taper is a renderer obligation beyond the
    node and the frame law is stated for nominal ink.
    """
    unit = normalize(tangent)
    if unit == (0.0, 0.0):
        return 0.0
    weight = law.weight(role, direction_deg(unit))
    if terminal_style == "rounded":
        return weight / 2.0
    if terminal_style is not None and shear_plane is not None:
        # every plane that reaches here cuts its stroke: the chain keeps
        # its own choices 30 degrees off the stroke, and an end standing on
        # its line is cut there at any angle (_MIN_LINE_CUT_SINE)
        sine = abs(cross(shear_plane, unit))
        if sine >= _MIN_LINE_CUT_SINE:
            return 0.5 * weight * abs(shear_plane[0] * normalize(outward)[0]
                                      + shear_plane[1] * normalize(outward)[1]) / sine
    return 0.5 * weight * abs(cross(normalize(outward), unit))


#: ``(role, tangent along the edge, terminal style, cut plane, outgoing unit,
#: law)`` -- the law is the glyph's, scaled for a member seated inside its
#: host (:func:`_edge_law`).
_Incident = tuple


def _edge_law(glyph: "_Glyph", edge_id: str) -> WeightLaw:
    """The weight law one edge is drawn by: the glyph's, times the edge's
    seat scale where it leaves a dot from inside (``meets: seat: inside``)."""
    scale = glyph.seat_scales.get(edge_id)
    if scale is None:
        return glyph.law
    return replace(glyph.law, stem=glyph.law.stem * scale)

def _contributions(glyph: _Glyph
                   ) -> dict[object, list[_Incident]]:
    """Every ``(role, tangent, terminal style, cut plane, outgoing)`` per point.

    The cut plane is resolved here, not at assembly time, because the frame
    inset depends on it (see :func:`_ink_extent`); ``auto`` reads the outward
    direction, which is the tangent pointed out of the glyph.

    The policy is read **per edge**, scoped by that edge's anatomy role:
    a genome may cut its stem feet square and its aperture
    terminals oblique, and the inset that follows from the plane has to follow
    the same scope or the two would disagree about where the ink ends.
    """
    out: dict[object, list[_Incident]] = {}
    for edge_id, edge in sorted(glyph.alternate.edges.items()):
        policy = bridge.terminal_policy(glyph.environment, glyph.terminal_roles,
                                        edge.role)
        default_terminal = policy.style
        cut_angle = policy.angle
        construction = glyph.built[edge_id]
        for key, parameter in sorted(construction.anchors.items()):
            if key == "blend":
                continue
            tangent = _tangent_at(construction.cubics, parameter)
            if key == "from":
                target: object = edge.from_node
            elif key == "to":
                target = edge.to_node
            else:
                index = int(key[len("through["):-1])
                item = edge.through[index]
                target = (item.node if isinstance(item, NodeRef)
                          else (edge_id, index))
            if target is None:
                continue
            if key in ("from", "to") and (edge_id, key) in glyph.rail_roots:
                # `meets: seat: rail`: this end does not stand at that node any
                # more -- it stands on the host's rail -- so it neither reads
                # nor writes the node's frame inset.  Without this the node
                # would still be pulled inboard by an extent belonging to a
                # member that has left it -- the -18.4 units measured on M's
                # cap line.
                continue
            # the JunctionMember convention: away from the node along the
            # member.  A terminal's out-of-glyph direction is its negation.
            outgoing = normalize((-tangent[0], -tangent[1]) if key == "to"
                                 else tangent)
            style = None
            plane: Point | None = None
            if isinstance(target, str):
                node = glyph.alternate.nodes[target]
                if glyph.alternate.degree(target) == 1:
                    style = node.terminal or default_terminal
                    if style in _CUT_STYLES:
                        away = (-outgoing[0], -outgoing[1])
                        plane = _plane_vector(
                            _end_plane(glyph, target, edge.role, policy,
                                       direction=direction_deg(away),
                                       position=glyph.nodes[target].position,
                                       outward=away),
                            cut_angle, away)
            out.setdefault(target, []).append(
                (edge.role, tangent, style, plane, outgoing,
                 _edge_law(glyph, edge_id)))
    return out


def _through_owners(glyph: _Glyph) -> dict[str, set[str]]:
    """Nodes that lie *on* a stroke, and the edges that pass through them.

    A branch attaches to the through-stroke's centerline, so at such a node the
    through-stroke alone decides the frame inset: otherwise a's bowl (drawn
    1.03 stems heavy) would pull its two attachment nodes 1.3 units off the
    stem it sits on and kink a straight stem.
    """
    owners: dict[str, set[str]] = {}
    for edge_id, edge in sorted(glyph.alternate.edges.items()):
        for item in edge.through:
            if isinstance(item, NodeRef):
                owners.setdefault(item.node, set()).add(edge_id)
    return owners


def seat_on_carrier(carrier: tuple[Point, Point], point: Point,
                    on_h: bool, on_v: bool) -> Point | None:
    """``point`` put back on ``carrier``, moving only the derived axis.

    ``on_h``/``on_v`` say which axes were declared ``on(<this edge>)``.  With
    one of them the other coordinate is authored and is held, so the seat is
    the carrier's point at that coordinate; with both there is nothing to hold
    and the seat is the nearest point of the carrier.  ``None`` where the
    carrier cannot fix the derived axis from the held one — a horizontal line
    says nothing about ``h`` given ``v`` — which leaves the node alone rather
    than inventing a position for it.
    """
    (x0, y0), (x1, y1) = carrier
    x, y = point
    if on_h and on_v:
        dx, dy = x1 - x0, y1 - y0
        length = dx * dx + dy * dy
        if length < 1e-18:
            return None
        t = ((x - x0) * dx + (y - y0) * dy) / length
        return (x0 + dx * t, y0 + dy * t)
    if on_h:
        if abs(y1 - y0) < 1e-9:
            return None
        return (x0 + (x1 - x0) * (y - y0) / (y1 - y0), y)
    if on_v:
        if abs(x1 - x0) < 1e-9:
            return None
        return (x, y0 + (y1 - y0) * (x - x0) / (x1 - x0))
    return None


def _line_carrier(glyph: _Glyph, edge: Edge) -> tuple[Point, Point] | None:
    """The two ends a straight edge runs between, after every displacement.

    A ``line`` edge's geometry is the segment between its ends; its through
    nodes are cuts along that segment, not corners in it.  Returns ``None``
    where an end is missing or the two ends coincide.
    """
    ends: list[Point] = []
    for key, node_id in (("from", edge.from_node), ("to", edge.to_node)):
        if node_id is None or node_id in glyph.derived_mouths:
            return None
        override = glyph.end_overrides.get((edge.id, key))
        ends.append(override if override is not None
                    else glyph.nodes[node_id].position)
    if math.dist(ends[0], ends[1]) < 1e-9:
        return None
    return (ends[0], ends[1])


def _reseat_line_through_nodes(glyph: _Glyph) -> float:
    """Put a straight edge's ``on()`` through-nodes back on the straight edge.

    ``on(e)`` says the node lies on ``e``.  Stage 4.5 solves it against the
    edge as **authored**, and the frame-inset pass then moves the edge's ends
    inward by their measured ink extent (§4) — by different amounts at the two
    ends, since the extent is measured per end.  The node does not move with
    them, so a declaration that said "on the line" ends up describing a point
    beside it, and the edge that ``form: line`` says is straight is emitted as
    a polyline with a corner at every through node: on A that leaves the arm's
    two halves 10.797° apart at the crossbar tee, the "side angles differ
    above/below the crossbar" defect exactly.

    So after each inset pass the node is put back on the carrier its own
    declaration names.  **The declaration decides which axis moves**: the axis
    written ``on(e)`` is the derived one and is re-solved; the other axis was
    authored (A's crossbar height is a genome tunable) and is held, because a
    perpendicular projection would move a quantity the description states.
    Where ``at:`` is ``on(e)`` on both axes there is nothing to hold and the
    node takes the nearest point of the carrier.

    This is keyed on the declaration and the form: any ``line`` edge with an
    ``on()`` through node is reseated, and nothing else is touched.  Returns
    the largest movement, so the inset loop's fixed point covers it.
    """
    moved = 0.0
    for edge_id, edge in sorted(glyph.alternate.edges.items()):
        if edge.form != "line":
            continue
        carrier = None
        for item in edge.through:
            if not isinstance(item, NodeRef):
                continue
            node = glyph.alternate.nodes.get(item.node)
            if node is None:
                continue
            form_h = getattr(node.at_h, "form", None)
            form_v = getattr(node.at_v, "form", None)
            on_h = isinstance(form_h, OnEdge) and form_h.edge == edge_id
            on_v = isinstance(form_v, OnEdge) and form_v.edge == edge_id
            if not (on_h or on_v):
                continue
            if carrier is None:
                carrier = _line_carrier(glyph, edge)
                if carrier is None:
                    break
            anchor = glyph.nodes[item.node]
            seated = seat_on_carrier(carrier, anchor.position, on_h, on_v)
            if seated is None:
                continue
            moved = max(moved, math.dist(seated, anchor.position))
            anchor.position = seated
    return moved


def _apply_insets(glyph: _Glyph, only: frozenset[str] | None = None) -> None:
    """Inset frame-limit anchors by their measured ink extent (ARCH §4).

    With ``only`` given, just those node anchors are processed, after being
    RESET to their authored placements — used to re-inset the far ends of
    edges an `along` seat re-rooted, whose directions (and therefore extents)
    changed after the main inset pass.
    """
    contributions = _contributions(glyph)
    owners = _through_owners(glyph)
    moved = 0.0
    for key in sorted(contributions, key=repr):
        if only is not None and key not in only:
            continue
        anchor = (glyph.nodes[key] if isinstance(key, str)
                  else glyph.waypoints[key])  # type: ignore[index]
        incident = contributions[key]
        faces = [entry for entry in incident if entry[3] is not None]
        if not anchor.limits and not faces:
            continue
        # always derive from the authored position: iterating the pass then
        # converges instead of accumulating shifts.  ``before`` is the previous
        # iteration's result, for the convergence measure.
        assert anchor.authored is not None
        before = anchor.position
        anchor.position = anchor.authored
        if isinstance(key, str) and key in owners:
            through_roles = {glyph.alternate.edges[edge_id].role
                             for edge_id in owners[key]}
            incident = [entry for entry in incident if entry[0] in through_roles] \
                or incident
        shift = [0.0, 0.0]
        for limit in anchor.limits:
            outward = limit.direction
            amount = max(_ink_extent(law, role, tangent, outward, style,
                                     plane)
                         for role, tangent, style, plane, _out, law in incident)
            axis = 0 if limit.axis == "h" else 1
            shift[axis] -= limit.outward * amount
        if (faces and not any(limit.axis == "h" for limit in anchor.limits)
                and key not in glyph.inset_limits):
            # the lateral overflow inset:
            # a cut face reaches (w/2)/|sin(plane, stroke)| sideways along a
            # cardinal plane, and on a shallow diagonal that is further than
            # the node's own clearance from the body edge.  Nominal ink stays
            # inside the body box by construction (ARCHITECTURE §5.2), so
            # the node comes inboard by the overflow -- the same inset a node
            # authored ON the edge gets, applied where the face, not the
            # node, meets the edge.
            # It is the FACE's reach that is answered here, not the stroke's
            # body: a stroke whose own body crosses the edge (a tittle
            # heavier than its box) is the description's defect and the
            # validator reports it; a face whose reach exceeds the body's is
            # the cut plane's, and it is what this inset absorbs.
            # An end an ink_inset() places is not inset here: its ink claim
            # stands its face's corner at the reach, inside the limit, and
            # the two would pull it two ways at once.
            x = anchor.position[0] + shift[0]
            for sign, edge in ((1, glyph.frame.body_right),
                               (-1, glyph.frame.body_left)):
                side = (float(sign), 0.0)
                reach = max(_ink_extent(law, role, tangent, side,
                                        style, plane)
                            for role, tangent, style, plane, _out, law in faces)
                body = max(_ink_extent(law, role, tangent, side,
                                       None, None)
                           for role, tangent, style, plane, _out, law in faces)
                if reach <= body + 1e-6:
                    continue
                overflow = sign * (x - edge) + reach
                if overflow > 0:
                    shift[0] -= sign * overflow
        anchor.position = (anchor.position[0] + shift[0],
                           anchor.position[1] + shift[1])
        moved = max(moved, abs(anchor.position[0] - before[0]),
                    abs(anchor.position[1] - before[1]))
    return moved


#: The inset fixed-point loop: max iterations and the convergence bound
#: (largest anchor movement between successive passes, font units).
_INSET_ITERATIONS = 3
_INSET_CONVERGED = 0.5


# ---------------------------------------------------------------------------
# stage 7: aperture adjustment
# ---------------------------------------------------------------------------

def _edge_pieces(glyph: _Glyph, edge_ids: Iterable[str]) -> list[BoundaryPiece]:
    return [BoundaryPiece(id=edge_id, cubics=glyph.built[edge_id].cubics,
                          parent_edge=edge_id)
            for edge_id in sorted(edge_ids)]


def _terminal_edge(glyph: _Glyph, node_id: str) -> tuple[str, bool]:
    """The edge owning a terminal node and whether the node is its start."""
    for edge_id, edge in sorted(glyph.alternate.edges.items()):
        if edge.from_node == node_id:
            return (edge_id, True)
        if edge.to_node == node_id:
            return (edge_id, False)
    raise ResolveError(f"{glyph.name}: terminal {node_id!r} belongs to no edge")


def _ink_throat(glyph: _Glyph, counter, mouth: str, host: str,
                at_start: bool) -> float | None:
    """The rendered white gap across one aperture, in font units (§3.5).

    SPEC §5.1's throat is a **centreline** distance, and §3.3 inherits that
    word; the wide corpus's ``aperture_*`` rows measure the white gap between
    the two ink boundaries (``space: ink`` in ``domains.json``).  §3.5's rule
    settles which one a derivation solves against: *ink extents are computed,
    not assumed* -- so the gap is the centreline distance less what each side
    puts into it under the nominal local weight law, the mouth's own cut cap
    included.  This is §3.6's spur-reach lesson in its second instance: the
    naive centreline reading of an ink row is a domain error, not a
    disagreement.
    """
    pieces = _edge_pieces(glyph, counter.bounds)
    length = chord_length(glyph.built[host].cubics)
    position = glyph.nodes[mouth].position
    throat = measure_throat(position, pieces, host, length,
                            0.0 if at_start else length)
    if throat is None:
        return None
    direction = normalize(sub(throat.point, position))
    if direction == (0.0, 0.0):
        return 0.0
    away = (-direction[0], -direction[1])
    gap = throat.distance
    incident = _contributions(glyph).get(mouth, ())
    for role, tangent, style, plane, _outgoing, law in incident:
        gap -= _ink_extent(law, role, tangent, direction, style, plane)
    facing = glyph.alternate.edges.get(throat.piece)
    if facing is not None:
        gap -= _ink_extent(glyph.law, facing.role,
                           _tangent_at(glyph.built[throat.piece].cubics,
                                       throat.parameter),
                           away, None, None)
    return gap


def _aperture_neutral(glyph: _Glyph, counter_id: str, counter) -> float:
    """The counter's declared neutral throat, with the genome's delta (§2.9/§14.3).

    The declaration is per counter and its name is a FEATURE (§13.0.2): every
    aperture declaring the same feature answers the same genome dial, each
    from its own neutral, and no genome ever names a glyph.  A counter that
    derives its mouth and declares no neutral is an error by name -- §6.3's
    error-not-silence rule, moved with the quantity.
    """
    declared = counter.neutral
    if declared is None:
        raise ResolveError(
            f"{glyph.name}/{counter_id}: this aperture derives its mouth but "
            f"declares no `neutral:`; the neutral throat is a "
            f"tunable on the counter (§2.9/§3.3), not a class-table column -- "
            f"there is no default to fall back to (§6.3)")
    return float(declared.default) + glyph.tunables.get(declared.name, 0.0)


def _derive_mouth(glyph: _Glyph, counter_id: str, counter, mouth: str,
                  openness: float) -> None:
    """§3.3 step 2: cut the mouth where the aperture is as open as the class is.

    The stop parameter runs along the final quadrant the edge was continued
    onto -- from the last authored extreme (the most open the letter can be)
    to the virtual extreme that closes it -- and the gap across the mouth
    falls monotonically along it, so one bisection finds the cut.  The target
    is ``openness x neutral`` in frame spans, where ``neutral`` is the
    aperture counter's own declared style DOF (§2.9) plus the genome's delta
    for that FEATURE name (§14.3).

    The neutral is a tunable and not a class-table column because
    ``e_aperture_over_x_height`` reads FREE over the population: class does
    not predict the mouth, and a FREE row is exactly §2.9's admission gate for
    a declared DOF, with the row's population range as its §13.1 envelope.
    Style multiplies the family's neutral, and that neutral is a genome dial,
    never this letter file's literal -- the file declares the DOF and seeds
    it, the genome sets it.
    """
    edge_id, at_start = glyph.derived_mouths[mouth]
    edge = glyph.alternate.edges[edge_id]
    _chain, _at_start, authored_stop = glyph.mouth_chains[edge_id]
    neutral = _aperture_neutral(glyph, counter_id, counter)
    span = glyph.frame_map.span
    target = openness * neutral * span
    tolerance = APERTURE_TOLERANCE * span

    def gap_at(stop: float) -> float:
        glyph.mouth_stops[mouth] = stop
        glyph.built[edge_id] = _construct_edge(glyph, edge)
        gap = _ink_throat(glyph, counter, mouth, edge_id, at_start)
        return float("inf") if gap is None else gap

    # The gap falls along the quadrant, but not monotonically: `auto` cut
    # geometry flips the terminal's cap from vertical to horizontal as the
    # stroke passes 45 degrees (the same boundary the inset fixed point
    # iterates over for k's arm), and a cap that stops intruding into the
    # mouth re-opens it by a half weight.  So the bracket is *scanned* rather
    # than assumed, and the LAST crossing is the answer: past it the mouth is
    # closer than the genome wants everywhere, which is what "cut where the
    # mouth is as open as the genome wants" means when the function has a step
    # in it.
    scan = [authored_stop + (1.0 - authored_stop) * index / _APERTURE_SAMPLES
            for index in range(_APERTURE_SAMPLES + 1)]
    gaps = [gap_at(stop) for stop in scan]
    if gaps[0] == float("inf"):
        gap_at(scan[0])
        glyph.diagnostics.append(Diagnostic(
            "warning", "aperture-no-throat", f"{glyph.name}/{counter_id}",
            "no boundary point outside the self-exclusion neighbourhood; the "
            "throat is undefined and the mouth is cut at its widest"))
        return
    bracket = None
    for index in range(len(scan) - 1):
        if gaps[index] >= target > gaps[index + 1]:
            bracket = index
    if bracket is None:
        stop = scan[0] if target >= gaps[0] else scan[-1]
        gap_at(stop)
        glyph.diagnostics.append(Diagnostic(
            "warning", "aperture-clamp", f"{glyph.name}/{counter_id}",
            f"a mouth of {target / span:.4f} frame spans is outside the "
            f"{min(gaps) / span:.4f}-{max(gaps) / span:.4f} this edge's final "
            f"quadrant can cut; best effort applied"))
        return
    low, high = scan[bracket], scan[bracket + 1]
    for _ in range(_APERTURE_BISECTIONS):
        middle = 0.5 * (low + high)
        gap = gap_at(middle)
        if abs(gap - target) <= tolerance:
            return
        if gap > target:
            low = middle
        else:
            high = middle
    gap_at(0.5 * (low + high))


def _adjust_apertures(glyph: _Glyph) -> None:
    openness = float(glyph.environment["aperture"]["openness"])
    tolerance = APERTURE_TOLERANCE * glyph.frame_map.span
    for counter_id, counter in sorted(glyph.alternate.counters.items()):
        if counter.type != "aperture":
            continue
        mouth = counter.opening[0]
        if mouth in glyph.derived_mouths:
            # §3.3: nothing to adjust -- the terminal IS the derivation.
            _derive_mouth(glyph, counter_id, counter, mouth, openness)
            continue
        host, at_start = _terminal_edge(glyph, mouth)
        host_length = chord_length(glyph.built[host].cubics)
        pieces = _edge_pieces(glyph, counter.bounds)
        neutral = measure_throat(glyph.nodes[mouth].position, pieces, host,
                                 host_length, 0.0 if at_start else host_length)
        if neutral is None:
            glyph.diagnostics.append(Diagnostic(
                "warning", "aperture-no-throat", f"{glyph.name}/{counter_id}",
                "no boundary point outside the self-exclusion neighbourhood; "
                "the throat is undefined and the aperture is left as authored"))
            continue
        if abs(openness - 1.0) < 1e-12:
            continue
        authored = glyph.nodes[mouth].position
        outward = normalize(_terminal_direction(glyph, host, at_start))
        original = glyph.built[host].cubics
        if host in glyph.extreme_decisions:
            glyph.held_extremes[host] = glyph.extreme_decisions[host]
        if mouth in glyph.plane_decisions:
            # an inset end's plane is already held, from its reach
            glyph.held_planes.setdefault(mouth, glyph.plane_decisions[mouth])
        travel = _limit_travel(glyph, mouth, outward, host)
        if travel is not None:
            _move_along_limit(glyph, counter_id, counter, mouth, host, at_start,
                              neutral.distance, openness, tolerance, travel,
                              APERTURE_CLAMP * host_length)
            continue

        def moved(displacement: float) -> Point:
            """The mouth terminal displaced by an arc distance along its stroke.

            Negative retracts *along the authored centerline* (which opens the
            mouth and keeps the terminal on the letter); positive extends past
            the end along the outward tangent, where the curve does not reach.
            DESCRIPTION-SPEC §5.1.3 then re-solves the edge with this endpoint —
            the terminal is not slid along a frozen curve, but it is placed
            using one.
            """
            if displacement >= 0.0:
                return (authored[0] + outward[0] * displacement,
                        authored[1] + outward[1] * displacement)
            return point_at_arc_length(original, -displacement, from_end=not at_start)

        def throat_of(displacement: float) -> float:
            glyph.nodes[mouth].position = moved(displacement)
            glyph.built[host] = _construct_edge(glyph, glyph.alternate.edges[host])
            walked = _edge_pieces(glyph, counter.bounds)
            length = chord_length(glyph.built[host].cubics)
            result = measure_throat(glyph.nodes[mouth].position, walked, host,
                                    length, 0.0 if at_start else length)
            return result.distance if result is not None else float("inf")

        arc_clamp = APERTURE_CLAMP * host_length
        extend_clamp = min(arc_clamp,
                           _ray_box_distance(authored, outward,
                                             glyph.frame.body_left,
                                             glyph.frame.body_right,
                                             glyph.frame.descender,
                                             glyph.frame.ascender))
        displacement, converged, clamped = solve_displacement(
            throat_of, neutral.distance, openness,
            (arc_clamp, extend_clamp), tolerance)
        throat_of(displacement)
        final = glyph.nodes[mouth].position
        if not (glyph.frame.body_left - 1e-6 <= final[0]
                <= glyph.frame.body_right + 1e-6):
            # §5.1.4 gives the frame precedence over the arc-length clamp; with
            # the extend side capped by _ray_box_distance this should never
            # fire — it remains as a safety check.
            glyph.diagnostics.append(Diagnostic(
                "warning", "aperture-outside-frame", f"{glyph.name}/{counter_id}",
                f"mouth terminal at x={final[0]:.1f} escaped the body box "
                f"[{glyph.frame.body_left:.0f}, {glyph.frame.body_right:.0f}] "
                f"despite the frame-containment clamp (ARCHITECTURE §7.3)"))
        if clamped or not converged:
            glyph.diagnostics.append(Diagnostic(
                "warning", "aperture-clamp", f"{glyph.name}/{counter_id}",
                f"aperture did not reach {openness:g} x its neutral throat within "
                f"the 20% travel clamp; best effort applied"))


def _limit_travel(glyph: _Glyph, mouth: str, outward: Point, host: str
                  ) -> tuple[int, float, float, float, FrameLimit] | None:
    """How a mouth terminal on a frame limit moves along it, or ``None``.

    A terminal an ``ink_inset()`` stands a stated reach inside a limit moves
    along that limit too: the reach is where its ink stands against the
    limit, and the lever keeps it there as it keeps an end on the limit.

    ``(axis, sense, room back, room on, limit)``: the axis that runs ALONG the limit
    (``1``, the height, for a terminal on the body box's left or right; ``0``
    for one on a metric line), the sense along it that goes back into the
    stroke (the way the stroke leaves the end), and the room the frame leaves
    each way, a half stroke inside its metric limits.  ``None`` for a
    terminal on no limit or on two (a corner, where no line runs along
    both), and for a stroke that meets its limit square, which has no
    sense along it.
    """
    anchor = glyph.nodes[mouth]
    limits = _plane_limits(glyph, mouth)
    if len(limits) != 1:
        return None
    limit = limits[0]
    axis = 1 if limit.axis == "h" else 0
    if abs(outward[axis]) < 1e-6:
        return None
    sense = -math.copysign(1.0, outward[axis])
    half = 0.5 * glyph.law.weight(glyph.alternate.edges[host].role, 0.0)
    if axis == 1:
        low = glyph.frame_map.y(0.0) + half
        high = glyph.frame_map.y(1.0) - half
    else:
        low = glyph.frame.body_left + half
        high = glyph.frame.body_right - half
    here = anchor.position[axis]
    back = (high - here) if sense > 0 else (here - low)
    on = (here - low) if sense > 0 else (high - here)
    return (axis, sense, max(0.0, back), max(0.0, on), limit)


def _tangent_with_its_span(glyph: _Glyph, mouth: str,
                           cubics: Sequence[Cubic], at_start: bool
                           ) -> Callable[[Point], float] | None:
    """For an end whose tangent the description states, the tangent it
    takes when the aperture lever moves it to another point, or ``None``.

    **An end moved by the lever keeps the shape of the span it closes.**
    The last span runs from its waypoint, whose tangent the waypoint sets
    (an extreme, level at the bottom of a bowl), to the end, whose tangent
    the description states; between the two the curve turns, and the chord
    from the waypoint to the end divides that turn between the span's two
    ends.  Held fixed while the end moves along its limit, the stated
    tangent takes the whole change of the chord on the waypoint's side: the
    long-tailed e's end climbing its right limit as the mouth closes turned
    the span's start 35.5 degrees off its chord against 15.5 at the end
    (serif-slab at openness 0.7; 23.9 against 27.1 at its own place), and
    the bowl's underside closed into a point at the baseline with a nearly
    straight run up to the end (curvature 15.2 against 9.4 across the
    waypoint, per thousand units).  So the end's tangent turns with the
    chord: the span keeps the share of its turn each end takes against the
    chord, as the description draws it at the end's own place.  A function
    of the end's new point, returning degrees as ``node_tangents`` holds
    them; at the end's own point it returns the stated tangent.
    """
    stated = glyph.node_tangents.get(mouth)
    if stated is None:
        return None
    spans = [cubic for cubic in cubics if math.dist(cubic[0], cubic[3]) > 1e-9]
    if not spans:
        return None
    last = spans[0][::-1] if at_start else spans[-1]   # waypoint -> end
    waypoint, own_end = last[0], last[3]

    def heading(a: Point, b: Point) -> float:
        return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))

    def turn(a: float, b: float) -> float:
        return (b - a + 180.0) % 360.0 - 180.0

    if math.dist(last[1], waypoint) < 1e-9 or math.dist(last[2], own_end) < 1e-9:
        return None
    leave = heading(waypoint, last[1])          # the waypoint's own tangent
    arrive = heading(last[2], own_end)          # the end's, along the travel
    chord = turn(leave, heading(waypoint, own_end))
    if abs(chord) < 1e-6:
        return None
    share = turn(leave, arrive) / chord          # the whole turn over the chord's
    offset = turn(arrive, stated)                # 0, or 180 against the travel

    def tangent(point: Point) -> float:
        if math.dist(point, waypoint) < 1e-9:
            return stated
        moved = turn(leave, heading(waypoint, point))
        return leave + share * moved + offset

    return tangent


def _move_along_limit(glyph: _Glyph, counter_id: str, counter, mouth: str,
                      host: str, at_start: bool, neutral: float,
                      openness: float, tolerance: float,
                      travel: tuple[int, float, float, float, FrameLimit],
                      arc_clamp: float) -> None:
    """The aperture lever on a mouth terminal that stands on a frame limit.

    **A terminal standing on a frame limit opens and closes along that
    limit, not along its stroke.**  The limit is where the description puts
    the terminal's ink, so the letter's extents stay where they are and the
    mouth opens by the terminal's height (or, on a horizontal limit, by its
    horizontal position).  The population opens an s's mouth so: over its
    72 faces the aperture spans 0.10-0.31 of the x-height while the halves'
    offset (``s_halves_offset_over_ink_width``) moves by about 0.01 of the
    width across that whole span.  Retracted along its stroke instead, each
    terminal comes inboard of the opposite bowl's extreme and the letter
    leans back: the neutral grotesque's s read -16 class sd from openness
    1.1.

    At each trial the end is placed on the limit at its new height and
    inset as stage 5 insets it (:func:`_apply_insets`), under the cut plane
    stage 5 chose (``glyph.held_planes``), so its cut face stands on the
    limit wherever it goes.  An end moved along its limit turns, and
    **travel ends where the end stops standing on the limit**: where the
    stroke there turns parallel to the limit, past which the end is no
    longer the stroke's reach toward it (an S's upper terminal closed down
    its right limit past the bowl's widest point draws the bowl bulging and
    coming back in to it), or where its held plane runs within
    :data:`_MIN_CUT_PLANE_ANGLE_DEG` of the stroke, past which the face has
    no measurable extent (:func:`_ink_extent`) and the end cannot be placed
    on the limit by it.  Within that, travel is
    ``travel``'s room each way, a half stroke inside the frame's metric
    limits, and the 20% arc-length clamp; the solve is
    :func:`aperture.solve_displacement`'s, which stops where the throat
    turns.
    """
    axis, sense, room_back, room_on, limit = travel
    anchor = glyph.nodes[mouth]
    assert anchor.authored is not None
    authored = anchor.authored
    start = anchor.position[axis]
    edge = glyph.alternate.edges[host]
    original = glyph.built[host]
    held = glyph.held_planes.get(mouth)
    spec = glyph.alternate.nodes[mouth]
    policy = bridge.terminal_policy(glyph.environment, glyph.terminal_roles,
                                    edge.role)
    cut = (spec.terminal or policy.style) in _CUT_STYLES
    toward = limit.direction
    # an end placed a stated reach inside its limit: its ink claim, re-solved
    # at every trial under the held plane, so its ink stays at the reach
    # (DESCRIPTION-SPEC §2)
    claim = next((entry for entry in glyph.ink_targets
                  if entry.kind == "inset" and entry.key == mouth), None)
    turned = _tangent_with_its_span(glyph, mouth, original.cubics, at_start)

    def place(displacement: float) -> None:
        """The end on its limit, ``displacement`` along it (negative goes
        back into the stroke, which opens), inset and its stroke rebuilt."""
        free = start - sense * displacement
        anchor.authored = ((free, authored[1]) if axis == 0
                           else (authored[0], free))
        if turned is not None:
            glyph.node_tangents[mouth] = turned(anchor.authored)
        # the inset reads the end's direction off the built stroke, so each
        # trial starts from the stroke stage 5 built: a trial does not
        # depend on the one before it
        glyph.built[host] = original
        for _ in range(_LIMIT_INSET_ITERATIONS):
            _apply_insets(glyph, only=frozenset({mouth}))
            glyph.built[host] = _construct_edge(glyph, edge)
            if claim is not None:
                index = 0 if claim.axis == "h" else 1
                achieved = _node_ink_edge(glyph, mouth, claim.axis, claim.sign)
                moved = list(anchor.authored)
                moved[index] += claim.target - achieved
                anchor.authored = (moved[0], moved[1])
                anchor.position = anchor.authored
                glyph.built[host] = _construct_edge(glyph, edge)

    def standing(displacement: float) -> bool:
        """Whether the end placed there still runs into its limit and its
        held plane still cuts it."""
        place(displacement)
        heading = normalize(_terminal_direction(glyph, host, at_start))
        if heading[0] * toward[0] + heading[1] * toward[1] <= 0.0:
            return False
        return (not cut or held is None
                or _plane_cuts(held, direction_deg(heading)))

    def room(reach: float, side: float) -> float:
        """How far, up to ``reach``, the end still stands on ``side``
        (``-1`` back into the stroke, ``+1`` on)."""
        if reach <= 1e-9 or standing(side * reach):
            return reach
        good, bad = 0.0, reach
        for _ in range(_LIMIT_TRAVEL_BISECTIONS):
            middle = 0.5 * (good + bad)
            if standing(side * middle):
                good = middle
            else:
                bad = middle
        return good

    def throat_of(displacement: float) -> float:
        place(displacement)
        walked = _edge_pieces(glyph, counter.bounds)
        length = chord_length(glyph.built[host].cubics)
        result = measure_throat(anchor.position, walked, host,
                                length, 0.0 if at_start else length)
        return result.distance if result is not None else float("inf")

    # (back, on): the solve walks one side only, the side the target is on
    if openness > 1.0:
        limits = (room(min(arc_clamp, room_back), -1.0), 0.0)
    else:
        limits = (0.0, room(min(arc_clamp, room_on), 1.0))
    displacement, converged, clamped = solve_displacement(
        throat_of, neutral, openness, limits, tolerance)
    throat_of(displacement)
    anchor.authored = authored
    if clamped or not converged:
        glyph.diagnostics.append(Diagnostic(
            "warning", "aperture-clamp", f"{glyph.name}/{counter_id}",
            f"aperture did not reach {openness:g} x its neutral throat "
            f"moving its terminal along its frame limit; best effort "
            f"applied"))


def _host_parameter(glyph: _Glyph, host: Edge, node_id: str) -> float | None:
    """Where on ``host``'s constructed path the node ``node_id`` sits."""
    construction = glyph.built.get(host.id)
    if construction is None:
        return None
    if host.from_node == node_id and "from" in construction.anchors:
        return construction.anchors["from"]
    if host.to_node == node_id and "to" in construction.anchors:
        return construction.anchors["to"]
    for index, item in enumerate(host.through):
        if isinstance(item, NodeRef) and item.node == node_id:
            parameter = construction.anchors.get(f"through[{index}]")
            if parameter is not None:
                return parameter
    cubic_index, t, _gap = nearest_on_cubics(construction.cubics,
                                             glyph.nodes[node_id].position)
    return (cubic_index + t) / len(construction.cubics)


#: The registry parameter ``gap:`` falls back to.  Role-scoped like every
#: other house quantity, so one genome word moves every limb cluster at once.
_DEFAULT_LIMB_GAP = ("junction", "limb_gap")


def _tangent_host(edge: Edge) -> str | None:
    """The edge whose tangent this member leaves along, or ``None``."""
    for block in edge.meets:
        if block.tangent:
            return block.host_edge
    return None


def _meets_at(edge: Edge, meets) -> str | None:
    """``at:``, as one of this edge's own ends -- or ``None`` if it is not one.

    ``at`` names a NODE and never a ``from``/``to`` end, on the ground §2.3
    fixed and ``roots:`` followed: a mirror reverses an edge's sense, and a
    node id maps through the rename table where an end key would have to be
    flipped.  The resolver reads back which end it is, here, once.
    """
    if meets.at is None:
        return None
    if edge.from_node == meets.at:
        return "from"
    if edge.to_node == meets.at:
        return "to"
    return None


def _limb_gap(glyph: _Glyph, edge: Edge, meets) -> float:
    """``gap:`` in font units: stem widths off the registry, times the stem."""
    if meets.gap is None:
        role, param = _DEFAULT_LIMB_GAP
    else:
        role, param = meets.gap[1:].split(".", 1)
    slice_ = glyph.environment.get(role)
    if slice_ is None or param not in slice_:
        raise ResolveError(
            f"{glyph.name}/edges/{edge.id}: meets: gap: names ${role}.{param}, "
            f"which this genome's registry does not carry")
    return float(slice_[param]) * glyph.law.stem


def _apply_meets(glyph: _Glyph, *, seats: tuple[str, ...] = ("along", "rail")
                 ) -> float:
    """``meets:`` -- every seated end, in one pass.

    One mechanism with two seats: an along seat roots a member ALONG the
    previous member's centreline, a rail seat roots it ACROSS the host's.
    ``seat:`` is a member's own word, so two members of one meeting may seat
    differently.

    **The along seat** (ARCHITECTURE §5.1).  The member does not converge at
    the node: it
    roots on ``host:``'s centreline, ``gap:`` stem widths of arc from the
    meeting, and runs straight from that root to its authored far endpoint.
    The chain is DECLARED, one ``host:`` at a time, rather than computed by
    ranking the attached members by the height of their far endpoints: K's leg
    says it roots on K's arm instead of leaving a reader to re-derive that
    from two y coordinates.  The member's end is rewritten to a synthetic
    ``branch`` junction on the host, which is split there, so the invariant
    that every junction sits at segment ends survives.

    **The rail seat**.
    Three quantities, none of them authored: HOW FAR is half the host's own
    resolved weight at that node (the weight law's, times the host's taper
    profile), so the member's centreline starts exactly where the host's ink
    stops; WHICH SIDE is the side this member's own far end lies on, read off
    the host's normal, and a far end on the host's own line is refused
    (``rail-side-ambiguous``) rather than silently signed; HOW FAR BACK FROM
    THE LIMIT is ARCHITECTURE §4's frame inset, taken in the member's own
    right on each limit the node stands on whose plane the lateral
    displacement runs ALONG -- a limit it runs ACROSS is the host's to answer,
    since the rail already stands where the host's ink does.

    Applied in the resolver so both renderers see the same skeleton, and the
    rail branch re-applied inside the inset fixed point because the member's
    own angle -- and therefore its reach at the limit -- changes as its root
    moves.  Returns the largest movement so that loop's convergence test
    covers it.  ``seats`` narrows the pass to the branch the inset loop needs.
    """
    if "along" in seats:
        # idempotent: called twice (pre-inset for directions, post-inset for
        # final root positions); clear own state before recomputing.
        glyph.end_overrides.clear()
        glyph.end_rewrites.clear()
        glyph.synthetic_junctions.clear()
        glyph.extra_cuts.clear()
        for edge_id, edge in sorted(glyph.alternate.edges.items()):
            meets = next((b for b in edge.meets if b.seat == "along"), None)
            if meets is None:
                continue
            host_id = meets.host_edge
            which = _meets_at(edge, meets)
            if which is None or host_id not in glyph.built:
                continue                 # statically refused, or no geometry yet
            far_node = edge.to_node if which == "from" else edge.from_node
            if far_node is None:
                continue
            node_at = glyph.nodes[meets.at].position
            root = _walk_from(glyph.built[host_id].cubics, node_at,
                              _limb_gap(glyph, edge, meets))
            root_id = f"{edge_id}.root"
            glyph.nodes[root_id] = _Anchor(position=root)
            glyph.end_overrides[(edge_id, which)] = root
            glyph.end_rewrites[(edge_id, which)] = root_id
            glyph.synthetic_junctions[root_id] = "branch"
            glyph.extra_cuts.setdefault(host_id, []).append(root_id)
    if "rail" not in seats:
        return 0.0
    moved = 0.0
    before: dict[tuple[str, str], Point] = {}
    for key in sorted(glyph.rail_roots):
        seat = glyph.end_overrides.pop(key, None)
        if seat is not None:
            before[key] = seat
    glyph.rail_roots.clear()
    for edge_id, edge in sorted(glyph.alternate.edges.items()):
        inside = next((b for b in edge.meets if b.seat == "inside"), None)
        if inside is not None:
            seated = _inside_seat(glyph, edge_id, edge, inside)
            if seated is None:
                continue
            which, root = seated
            previous = before.get((edge_id, which))
            moved = max(moved, math.dist(root, previous if previous is not None
                                         else glyph.nodes[inside.at].position))
            glyph.end_overrides[(edge_id, which)] = root
            glyph.rail_roots[(edge_id, which)] = inside.at
            continue
        meets = next((b for b in edge.meets if b.seat == "rail"), None)
        if meets is None:
            continue
        host = glyph.alternate.edges.get(meets.host_edge)
        which = _meets_at(edge, meets)
        if host is None or which is None:
            continue                     # statically refused; nothing to do
        construction = glyph.built.get(edge_id)
        parameter = _host_parameter(glyph, host, meets.at)
        if construction is None or parameter is None:
            continue                     # first pass, before any geometry
        anchor = glyph.nodes[meets.at]
        node = anchor.position
        host_tangent = normalize(_tangent_at(glyph.built[host.id].cubics,
                                             parameter))
        if host_tangent == (0.0, 0.0):
            glyph.diagnostics.append(Diagnostic(
                "warning", "rail-host-has-no-tangent",
                f"{glyph.name}/edges/{edge_id}",
                f"{meets.host_edge!r}'s centreline is degenerate at "
                f"{meets.at!r}, so it has no rail there; the member is left "
                f"on the node"))
            continue
        half = 0.5 * _taper_at(glyph, host.id, parameter) \
            * glyph.law.weight(host.role, direction_deg(host_tangent))
        normal = (-host_tangent[1], host_tangent[0])
        far = (_point_at(construction.cubics, 1.0) if which == "from"
               else _point_at(construction.cubics, 0.0))
        reach = (far[0] - node[0]) * normal[0] + (far[1] - node[1]) * normal[1]
        if abs(reach) < 1e-6:
            glyph.diagnostics.append(Diagnostic(
                "warning", "rail-side-ambiguous",
                f"{glyph.name}/edges/{edge_id}",
                f"{edge_id!r}'s far end lies on {meets.host_edge!r}'s own "
                f"line at {meets.at!r}, so neither rail is the one it leaves "
                f"from; the member is left on the node"))
            continue
        sign = 1.0 if reach > 0.0 else -1.0
        root = [node[0] + sign * normal[0] * half,
                node[1] + sign * normal[1] * half]
        member_tangent = _tangent_at(construction.cubics,
                                     0.0 if which == "from" else 1.0)
        assert anchor.authored is not None
        for limit in anchor.limits:
            if abs(normal[0] * limit.direction[0]
                   + normal[1] * limit.direction[1]) >= 0.5:
                continue                 # the displacement crosses this plane
            axis = 0 if limit.axis == "h" else 1
            extent = _ink_extent(glyph.law, edge.role, member_tangent,
                                 limit.direction, None, None)
            root[axis] = anchor.authored[axis] - limit.outward * extent
        seated = (root[0], root[1])
        previous = before.get((edge_id, which))
        if previous is not None:
            moved = max(moved, math.dist(seated, previous))
        else:
            moved = max(moved, math.dist(seated, node))
        glyph.end_overrides[(edge_id, which)] = seated
        glyph.rail_roots[(edge_id, which)] = meets.at
    return moved


def _effective_share(glyph: _Glyph, meets) -> float:
    """An inside seat's ``share:``, with the genome's delta folded in, as
    :func:`_effective_around` reads ``around:``."""
    form = meets.share.form
    if isinstance(form, Tunable):
        return float(form.default) + glyph.tunables.get(form.name, 0.0)
    assert meets.share.number is not None
    return float(meets.share.number)


def _inside_seat(glyph: _Glyph, edge_id: str, edge: Edge, meets
                 ) -> tuple[str, Point] | None:
    """``meets: seat: inside`` -- where a member leaving a dot from inside
    it stands, and how wide it is there (DESCRIPTION-SPEC §3.3).

    The member leaves from the host's MIDDLE, the point halfway along the
    dot's line, where a round dot is widest and a square one is its full
    width.  It is ``share:`` of the host's width there, and it stands
    across the host so that its rail on the side it bulges toward (its
    ``via:``; a member stating none, the side its far end lies on) runs on
    the host's own rail on that side: the member's centreline is the host's
    displaced by the difference of the two half-widths.  Its weight is the
    law's times the scale that makes it that wide where it leaves
    (:attr:`_Glyph.seat_scales`), so its own frame insets, cut faces and
    body check read the stroke it is.
    """
    host = glyph.alternate.edges.get(meets.host_edge)
    which = _meets_at(edge, meets)
    if host is None or which is None:
        return None
    host_built = glyph.built.get(host.id)
    construction = glyph.built.get(edge_id)
    if host_built is None or construction is None:
        return None
    middle = _point_at(host_built.cubics, 0.5)
    host_tangent = normalize(_tangent_at(host_built.cubics, 0.5))
    if host_tangent == (0.0, 0.0):
        return None
    direction = direction_deg(host_tangent)
    host_half = 0.5 * _nominal_width(glyph, host.id, host_built, host.role,
                                     direction)
    width = _effective_share(glyph, meets) * 2.0 * host_half
    normal = (-host_tangent[1], host_tangent[0])
    bulge = {"left": (-1.0, 0.0), "right": (1.0, 0.0),
             "up": (0.0, 1.0), "down": (0.0, -1.0)}.get(edge.via or "")
    if bulge is None:
        far = (_point_at(construction.cubics, 1.0) if which == "from"
               else _point_at(construction.cubics, 0.0))
        bulge = (far[0] - middle[0], far[1] - middle[1])
    reach = bulge[0] * normal[0] + bulge[1] * normal[1]
    if abs(reach) < 1e-9:
        return None
    sign = 1.0 if reach > 0.0 else -1.0
    offset = sign * (host_half - 0.5 * width)
    root = (middle[0] + normal[0] * offset, middle[1] + normal[1] * offset)
    law_width = glyph.law.weight(edge.role, direction)
    glyph.seat_scales[edge_id] = width / law_width if law_width > 0 else 1.0
    glyph.seat_widths[edge_id] = (which, width)
    return which, root


def _walk_from(cubics: Sequence[Cubic], origin: Point, offset: float,
               samples_per_curve: int = 64) -> Point:
    """The point ``offset`` of arc along a path from its nearest point to
    ``origin``, walking AWAY from whichever path end the nearest point sits
    closer to (an `along`-seated member may meet its host at either end of the
    host's path: k's arm starts at the knee, R's bowl ends there).
    Beyond the path returns the last reachable endpoint."""
    samples: list[tuple[float, Point]] = []
    total = 0.0
    previous: Point | None = None
    for index, cubic in enumerate(cubics):
        for step in range(samples_per_curve + 1):
            if index and step == 0:
                continue
            point = cubic_point(cubic, step / samples_per_curve)
            if previous is not None:
                total += distance(previous, point)
            previous = point
            samples.append((total, point))
    base = min(samples, key=lambda entry: distance(entry[1], origin))[0]
    if base > 0.5 * total:
        target = base - offset
        for arc, point in reversed(samples):
            if arc <= target:
                return point
        return samples[0][1]
    target = base + offset
    for arc, point in samples:
        if arc >= target:
            return point
    return samples[-1][1]


#: Tolerance for the ruling-B body-box check, font units.  3.0 absorbs the
#: two-pass inset residual (~2u on a's sloped spur) and the attachment bulge
#: where a bowl rides a frame-touching stem (~1.3u on g) — an order of
#: magnitude below the 10–21u interior-placement defect class the rule exists
#: to catch.
_BODY_BOX_SLACK = 3.0


def _dot_body_room(glyph: _Glyph, built) -> float:
    """``$dot.width``'s second clause, read where the BODY BOX is checked.

    A dot is drawn at ``$dot.width`` of the stem *or* as wide as its
    own body leaves room for, whichever is less -- and this check is the one
    place that must agree with the renderer about which, because it is the
    check the rule exists to satisfy.  Without it i's tittle, j's and the
    exclamation mark's all report ``ink-outside-body-box`` for ink no renderer
    ever draws: the dot device is shared by marks whose bodies are four
    different width classes, and three of them cap it.
    """
    xs = [point[0] for cubic in built.cubics for point in cubic]
    room = min(min(xs) - float(glyph.frame.body_left),
               float(glyph.frame.body_right) - max(xs))
    return max(2.0 * room, 0.0)


def _nominal_width(glyph: _Glyph, edge_id: str, built, role: str,
                   direction: float) -> float:
    """The weight law's width, with the dot device's body rule applied, for
    a member seated inside a dot at the width its seat states
    (:func:`_edge_law`)."""
    weight = _edge_law(glyph, edge_id).weight(role, direction)
    if role != "tittle":
        return weight
    return min(weight, _dot_body_room(glyph, built))


def _check_body_box(glyph: _Glyph) -> None:
    """Ruling B (DESCRIPTION-SPEC §2, ARCH decision 38): nominal ink stays in
    the body box.

    Resolver centerlines carry no overshoot (that is renderer-side), so at
    this stage every stroke's nominal ink is centerline ± half the local role
    weight, and any interior placement whose stroke would leave
    ``[body_left, body_right]`` is a corpus error — the defect class that put
    a's hook ink at x = −10.
    """
    for edge_id, built in sorted(glyph.built.items()):
        role = glyph.alternate.edges[edge_id].role
        weight = _nominal_width(glyph, edge_id, built, role, 90.0)
        # Cut-terminal ends (ARCH §5.2): the cut plane
        # passes through the node — ink ends exactly there, so samples within
        # one weight of arc length of such an end are excluded from the
        # lateral model and the face itself is checked instead.
        total_arc = chord_length(built.cubics)
        end_zones: list[tuple[float, float]] = []
        edge = glyph.alternate.edges[edge_id]
        for which, node_id in (("from", edge.from_node), ("to", edge.to_node)):
            if node_id is None:
                continue
            node = glyph.alternate.nodes.get(node_id)
            if node is None or glyph.alternate.degree(node_id) != 1:
                continue
            zone = (0.0, min(weight, total_arc)) if which == "from" \
                else (max(0.0, total_arc - weight), total_arc)
            end_zones.append(zone)
            # the face: a cut plane passes through the node but EXTENDS along
            # the plane — its x half-extent is (w/2)·|p·x̂|/|p×u| (the same
            # law as _ink_extent), which is large for a cardinal cut on a
            # diagonal stroke (k's arm: ±55.8).  rounded/pointed reach at
            # most half the local weight in any direction.
            # the same per-role scope the plane itself is resolved under: a
            # check that read the face-level block would measure a face the
            # resolver does not draw.
            policy = bridge.terminal_policy(glyph.environment,
                                            glyph.terminal_roles, role)
            style = node.terminal or policy.style
            cubics = built.cubics
            t_end = 0.0 if which == "from" else 1.0
            end_cubic = cubics[0] if which == "from" else cubics[-1]
            tangent = cubic_tangent(end_cubic, t_end)
            unit = normalize(tangent)
            anchor = glyph.end_overrides.get((edge_id, which))
            position = anchor if anchor is not None \
                else glyph.nodes[node_id].position
            if style in _CUT_STYLES and unit != (0.0, 0.0):
                w_local = _nominal_width(glyph, edge_id, built, role,
                                         direction_deg(unit))
                plane = _plane_vector(
                    _end_plane(glyph, node_id, role, policy,
                               direction=direction_deg(unit),
                               position=position, outward=unit),
                    policy.angle, unit)
                sine = abs(cross(plane, unit))
                face_half = (0.5 * w_local * abs(plane[0]) / sine
                             if sine > 1e-6 else 0.5 * w_local)
            else:
                face_half = 0.5 * weight
            for x in (position[0] - face_half, position[0] + face_half):
                if not (glyph.frame.body_left - _BODY_BOX_SLACK <= x
                        <= glyph.frame.body_right + _BODY_BOX_SLACK):
                    glyph.diagnostics.append(Diagnostic(
                        "error", "ink-outside-body-box",
                        f"{glyph.name}/edges/{edge_id}",
                        f"terminal face of role {role!r} reaches x = {x:.1f}, "
                        f"outside the body box "
                        f"[{glyph.frame.body_left:.0f}, "
                        f"{glyph.frame.body_right:.0f}] (DESCRIPTION-SPEC §2)"))
                    break
        worst: float | None = None
        arc = 0.0
        previous: Point | None = None
        for cubic in built.cubics:
            for step in range(9):
                t = step / 8.0
                point = cubic_point(cubic, t)
                if previous is not None:
                    arc += distance(previous, point)
                previous = point
                if any(z0 - 1e-6 <= arc <= z1 + 1e-6 for z0, z1 in end_zones):
                    continue
                tangent = cubic_tangent(cubic, t)
                angle = math.degrees(math.atan2(tangent[1], tangent[0]))
                # lateral ink extent in x: half the local weight times the
                # tangent's vertical fraction (a stroke running parallel to
                # the frame edge has no ink beyond its centerline in x).
                # ``_nominal_width`` and not ``glyph.law.weight``: this is the
                # same edge whose end faces were measured above, and the two
                # readings have to be one reading.  A dot's two cut ends
                # leave no sample in the middle for this loop to take, so the
                # two agree by coincidence there; it is stated rather than
                # left to the coincidence.
                lateral = 0.5 * _nominal_width(glyph, edge_id, built, role,
                                               angle) \
                    * abs(math.sin(math.radians(angle)))
                for x in (point[0] - lateral, point[0] + lateral):
                    if not (glyph.frame.body_left - _BODY_BOX_SLACK <= x
                            <= glyph.frame.body_right + _BODY_BOX_SLACK):
                        if worst is None or abs(x) > abs(worst):
                            worst = x
        if worst is not None:
            glyph.diagnostics.append(Diagnostic(
                "error", "ink-outside-body-box",
                f"{glyph.name}/edges/{edge_id}",
                f"nominal ink of role {role!r} reaches x = {worst:.1f}, "
                f"outside the body box [{glyph.frame.body_left:.0f}, "
                f"{glyph.frame.body_right:.0f}] (DESCRIPTION-SPEC §2, "
                f"ruling B)"))


def _ray_box_distance(origin: Point, direction: Point, left: float, right: float,
                      bottom: float, top: float) -> float:
    """Distance from ``origin`` along unit ``direction`` to the box boundary.

    Slab method; returns +inf when the ray never exits (degenerate direction)
    and 0.0 when the origin already sits outside the box in the ray direction.
    Used to cap aperture terminal extension so ink stays inside the frame
    (DESCRIPTION-SPEC §5.1.4: the frame wins over the arc-length clamp).
    """
    best = float("inf")
    for component, low, high, position in (
            (direction[0], left, right, origin[0]),
            (direction[1], bottom, top, origin[1])):
        if abs(component) < 1e-12:
            continue
        limit = (high - position) / component if component > 0 else \
                (low - position) / component
        best = min(best, max(limit, 0.0))
    return best


def _terminal_direction(glyph: _Glyph, edge_id: str, at_start: bool) -> Point:
    cubics = glyph.built[edge_id].cubics
    if at_start:
        tangent = cubic_tangent(cubics[0], 0.0)
        return (-tangent[0], -tangent[1])
    return cubic_tangent(cubics[-1], 1.0)


# ---------------------------------------------------------------------------
# stage 6: splitting, and stage 8: feature assembly
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _Piece:
    segment: Segment
    cubics: tuple[Cubic, ...]
    parent_edge: str
    arc_offset: float
    arc_length: float


def _around_nodes(glyph: _Glyph) -> dict:
    """``{node id: (host edge id, degrees)}`` for every ``meets: around:``.

    Read off the graph rather than remembered from stage 4.5, so the angle a
    node is finally placed at is the one the corpus declares and the genome
    moved, with no second copy of it anywhere.
    """
    out: dict = {}
    for edge in glyph.alternate.edges.values():
        for block in edge.meets:
            if block.around is None or block.at is None or block.host is None:
                continue
            form = getattr(block.around, "form", None)
            degrees = (float(form.default) + glyph.tunables.get(form.name, 0.0)
                       if isinstance(form, Tunable)
                       else float(block.around.number or 0.0))
            out[block.at] = (block.host, degrees)
    return out


def _project_attachments(glyph: _Glyph) -> None:
    """Move through-nodes that are attachments onto their host centerline.

    Two forms attach rather than constrain (DESCRIPTION-SPEC §3.2): a ``ring``
    projects its through-nodes onto the constructed curve, their declared
    positions being ordering and locating hints; an ``arch`` takes a
    through-node as an attachment on its post-blend straight run only, which is
    an error before the blend point and is otherwise projected — an
    author cannot know the half-weight inset that positions the descent.  Both
    warn when the correction exceeds 0.08 of the frame span.

    This runs before the edges that *spring* from those nodes are rebuilt, so a
    link, an ear or a second arch starts exactly where its junction is.
    """
    declared = _around_nodes(glyph)
    for edge_id, edge in sorted(glyph.alternate.edges.items()):
        if edge.form not in ("ring", "arch"):
            continue
        construction = glyph.built[edge_id]
        blend = construction.anchors.get("blend", 0.0)
        for index, item in enumerate(edge.through):
            if not isinstance(item, NodeRef):
                continue
            where = f"{glyph.name}/edges/{edge_id}/through[{index}]"
            # a node whose position a member DECLARED, as an angle round
            # this very ring, is not projected -- it is placed, here, where it
            # says it is.  This is the pass that does it rather than stage 4.5,
            # and for the same reason the hint it replaced was deferred to this
            # pass: two of the six hosts state a box side in the INK domain,
            # which §3.5's fixed point solves after stage 4.5 has run.  A
            # nearest-point projection of an already-declared node would make
            # the declaration approximate, which is the whole defect.
            angle = declared.get(item.node)
            if angle is not None and angle[0] == edge_id:
                glyph.nodes[item.node].position = _around_point(
                    glyph, edge, angle[1], where=where,
                    cubics=construction.cubics)
                continue
            target = glyph.nodes[item.node].position
            cubic_index, t, gap = nearest_on_cubics(construction.cubics, target)
            parameter = (cubic_index + t) / len(construction.cubics)
            if edge.form == "arch" and parameter < blend - 1e-9:
                raise ResolveError(
                    f"{where}: through-node {item.node!r} sits before the computed "
                    f"blend point; an arch through-node is an attachment on the "
                    f"straight run only (DESCRIPTION-SPEC §3.2)")
            if gap > LOOP_PROJECTION_WARNING * glyph.frame_map.span:
                code = ("loop-projection" if edge.form == "ring"
                        else "arch-attachment")
                glyph.diagnostics.append(Diagnostic(
                    "warning", code, where,
                    f"node {item.node!r} projects {gap:.1f} font units onto its "
                    f"{edge.form}, beyond {LOOP_PROJECTION_WARNING:g} of the frame "
                    f"span ({LOOP_PROJECTION_WARNING * glyph.frame_map.span:.1f} "
                    f"units)"))
            glyph.nodes[item.node].position = _point_at(construction.cubics,
                                                        parameter)


def _seat_band_entries(glyph: _Glyph) -> None:
    """Move each band node to where its bowl reaches the stem's axis
    (:func:`_band_entry`) and rebuild the edges that pass through it -- a
    stem is a line through its nodes, so only its split points move."""
    if not glyph.band_entries:
        return
    for node_id, onto in sorted(glyph.band_entries.items()):
        glyph.nodes[node_id].position = onto
    for edge_id, edge in sorted(glyph.alternate.edges.items()):
        if any(isinstance(item, NodeRef) and item.node in glyph.band_entries
               for item in edge.through):
            glyph.built[edge_id] = _construct_edge(glyph, edge)


#: How far past its straight edge's end a through-node may stand, in font
#: units: rounding, nothing more.
_SPAN_TOLERANCE = 0.5


def _check_through_spans(glyph: _Glyph) -> None:
    """Refuse a node a straight edge passes through that stands beyond the
    edge's own ends.

    **A through-node on a ``line`` edge lies within the stretch between the
    edge's two ends** -- ``through:`` cuts the edge there, and a cut can only
    fall on the edge.  A node that projects past an end is not a cut but an
    extension: the edge is drawn on through it and past its own end, and the
    split hands the overhang to a segment the description never stated.
    Both checks that follow look at the drawing that results and not at
    this: the body box spans the descender, and the frame check's box grows
    by the glyph's own centrelines, so a skeleton that is itself wrong
    vouches for its ink.  A band entry's run-on that landed past its stem's
    end (``$bowl.attach_inset`` from about 0.38, before the run-on was
    stopped short of the bowl's extreme) drew the d's stem to y = -187 and
    passed both.  So the skeleton is checked where it is made, and refused
    by name.
    """
    for edge_id, edge in sorted(glyph.alternate.edges.items()):
        if edge.form != "line":
            continue
        carrier = _line_carrier(glyph, edge)
        if carrier is None:
            continue
        (x0, y0), (x1, y1) = carrier
        length = math.dist((x0, y0), (x1, y1))
        for item in edge.through:
            if not isinstance(item, NodeRef):
                continue
            x, y = glyph.nodes[item.node].position
            along = ((x - x0) * (x1 - x0) + (y - y0) * (y1 - y0)) / length
            beyond = max(-along, along - length)
            if beyond <= _SPAN_TOLERANCE:
                continue
            end = edge.from_node if along < 0.0 else edge.to_node
            band = " (a band entry)" if item.node in glyph.band_entries else ""
            raise ResolveError(
                f"{glyph.name}/nodes/{item.node}: through-node-outside-span -- "
                f"the node{band} stands {beyond:.1f} font units past "
                f"{end!r}, the end of the straight edge {edge_id!r} it is "
                f"declared on; a through-node cuts its edge and cannot extend "
                f"it (ARCHITECTURE §5.1)")


def _place_crossings(glyph: _Glyph) -> None:
    """Stage 6a: put every ``crossing(a, b)`` node where its two edges cross.

    This is the one placement that cannot be derived any earlier.  Stage 4.5
    solves a node against an edge built from its INDEPENDENT anchors, which
    works because the node is a constraint on that edge and the pass knows to
    leave it out; a crossing is a constraint on NEITHER edge, so there is
    nothing to leave out and nothing to solve -- the answer is simply where
    the two finished centrelines happen to meet, and that is not known until
    the last construction has run.

    So the node is placed here, after it, in the same breath as the split:

    * both edges' constructed centrelines are intersected;
    * the node takes the intersection point;
    * **both** edges are cut there (:attr:`_Glyph.extra_cuts`), which is what
      lets a closed counter bounded by the two of them find a boundary cycle
      through the node.  A crossing that cut only one edge would leave the
      walk with no way across, and the counter would be refused as having no
      cycle -- the failure the construct exists to prevent.

    Cutting is not constraining: :func:`_cuts_for` reads ``extra_cuts`` after
    the curve is built, so the members keep exactly the shape they were
    fitted to.  That is the whole of why a letter can cross itself here
    without the crossing deforming the stroke that makes it.

    Uniqueness is the rule §2.0 item 13 sets for every other derivation and
    is not relaxed for this one: no crossing and more than one crossing are
    both errors, never a silent pick.
    """
    for node_id, (first, second) in sorted(_crossing_nodes(glyph).items()):
        where = f"{glyph.name}/nodes/{node_id}"
        missing = [e for e in (first, second) if e not in glyph.built]
        if missing:
            continue                    # statically refused; nothing to place
        hits = intersect_cubics(glyph.built[first].cubics,
                                glyph.built[second].cubics)
        if not hits:
            raise ResolveError(
                f"{where}: crossing({first}, {second}) has no solution -- the "
                f"two members do not cross inside their own parameter ranges. "
                f"Members that MEET at a shared end touch there and do not "
                f"cross; that is a node both of them name, not this")
        if len(hits) > 1:
            places = ", ".join(f"({x:.1f}, {y:.1f})" for _a, _b, (x, y) in hits)
            raise ResolveError(
                f"{where}: crossing({first}, {second}) is not unique -- the two "
                f"members cross at {len(hits)} places ({places}) and nothing "
                f"says which is meant (§2.0 item 13)")
        _parameter_a, _parameter_b, point = hits[0]
        glyph.nodes[node_id] = _Anchor(position=_rounded(point))
        glyph.synthetic_junctions.setdefault(node_id, "cross")
        for edge_id in (first, second):
            glyph.extra_cuts.setdefault(edge_id, []).append(node_id)


def _crossing_nodes(glyph: _Glyph) -> dict[str, tuple[str, str]]:
    """``{node id: (edge, edge)}`` for every node placed at a crossing."""
    out: dict[str, tuple[str, str]] = {}
    for node_id, node in sorted(glyph.alternate.nodes.items()):
        form = getattr(node.at_h, "form", None)
        if isinstance(form, Crossing):
            out[node_id] = (form.first, form.second)
    return out


def _cuts_for(glyph: _Glyph, edge: Edge) -> list[tuple[float, str]]:
    """Where an edge is cut: the path parameter of each of its through-nodes."""
    construction = glyph.built[edge.id]
    cuts: list[tuple[float, str]] = []
    for index, item in enumerate(edge.through):
        if not isinstance(item, NodeRef):
            continue
        parameter = construction.anchors.get(f"through[{index}]")
        if parameter is None:
            cubic_index, t, _gap = nearest_on_cubics(
                construction.cubics, glyph.nodes[item.node].position)
            parameter = (cubic_index + t) / len(construction.cubics)
        cuts.append((parameter, item.node))
    for node_id in glyph.extra_cuts.get(edge.id, ()):
        cubic_index, t, _gap = nearest_on_cubics(
            construction.cubics, glyph.nodes[node_id].position)
        cuts.append(((cubic_index + t) / len(construction.cubics), node_id))
    cuts.sort(key=lambda cut: cut[0])
    return cuts


def _split_edges(glyph: _Glyph) -> list[_Piece]:
    """Every edge cut at its through-nodes, one ``_Piece`` per resulting run.

    The walk stays in **sorted edge-id order** deliberately: this list is what
    :func:`_assemble_junctions`, :func:`_assemble_terminals` and the counter
    boundary walks consume, and those are order-sensitive in places, so this
    walk leaves their input in that order.  Declaration order is carried on the
    pieces instead (:func:`_emission_order`) and applied once, where the
    contract is built.
    """
    pieces: list[_Piece] = []
    for edge_id, edge in sorted(glyph.alternate.edges.items()):
        construction = glyph.built[edge_id]
        cuts = _cuts_for(glyph, edge)
        from_id = glyph.end_rewrites.get((edge_id, "from"), edge.from_node)
        to_id = glyph.end_rewrites.get((edge_id, "to"), edge.to_node)
        parts = split_path(construction.cubics, cuts, from_id, to_id,
                           closed=edge.form == "ring")
        style = role_style(edge.role, glyph.environment)
        if edge.role == "tittle":
            # The dot device's width is RESOLVED here, and the style slice
            # carries the answer
            # rather than the question.  `$dot.width` is a number of LOWERCASE
            # stems, so the ratio a consumer needs -- against the stem of the
            # glyph that is holding the mark, which in a cap-framed host is
            # `weights.cap_stem` -- is not `$dot.width` itself.  Stating it
            # once, on the segment, is what keeps the three consumers that
            # measure this ink (the renderer, the body-box check and the
            # skeleton evaluator) from each deriving it and disagreeing.
            style = {**style,
                     "width": (glyph.law.reference_weight("tittle")
                               / glyph.law.stem)}
        # The taper belongs to the whole parent path, so
        # its arc-length parameter is measured over the JOINED pieces and each
        # piece carries its own slice.  Per-piece profiles would let two
        # pieces of one stroke disagree about the width at the node they
        # share, which is the defect the overshoot runs are re-joined to avoid.
        lengths = [chord_length(part.cubics) for part in parts]
        total = sum(lengths)
        ratio = glyph.tapers.get(edge_id)
        at_start = (ratio is not None and edge.taper is not None
                    and edge.taper.at[0] == edge.from_node)
        offset = 0.0
        seat_end = glyph.seat_widths.get(edge_id)
        for number, (part, length) in enumerate(zip(parts, lengths)):
            name = (f"{glyph.name}.{edge_id}" if not cuts
                    else f"{glyph.name}.{edge_id}#{part.index}")
            seat = None
            if seat_end is not None:
                which, width = seat_end
                if (which == "from" and number == 0) \
                        or (which == "to" and number == len(parts) - 1):
                    seat = (which == "from", width)
            centerline = tuple(_round_cubic(c) for c in part.cubics)
            taper = None
            if ratio is not None and total > 0.0:
                assert edge.taper is not None
                taper = TaperProfile(ratio=ratio, tent=edge.taper.is_tent,
                                     at_start=at_start, s0=offset / total,
                                     s1=(offset + length) / total)
            pieces.append(_Piece(
                segment=Segment(id=name, parent_edge=edge_id, role=edge.role,
                                form=edge.form, centerline=centerline,
                                start=part.start, end=part.end, style=style,
                                taper=taper, seat=seat),
                cubics=part.cubics, parent_edge=edge_id, arc_offset=offset,
                arc_length=length))
            offset += length
    return pieces


def _emission_order(glyph: _Glyph, pieces: Sequence[_Piece]) -> tuple[Segment, ...]:
    """The segments in the order the corpus file DECLARES its edges.

    The sort key is ``(edge.order, edge id, piece index)``.  ``edge.order`` is
    the authored position of the edge in its alternate's ``edges:`` mapping
    (:attr:`phene_type.model.description.Edge.order`), which a
    ``construction:`` image inherits from its source and a ``use:``-welded
    device edge takes after the host's own.  The edge id is a **tie-break only**
    -- no two edges of a loaded alternate share an order, and
    ``tests/test_resolver.py`` asserts that over the whole corpus -- and it is
    there so a graph assembled by hand in a test still resolves deterministically.
    The piece index keeps a split edge's runs adjacent and in path order.

    Sorting on ``segment.id`` instead would make contour order -- and
    therefore contour start points -- a function of how an edge was SPELLED:
    renaming six's ``sweep`` edge to ``arc`` rotates a start point in a build
    whose curves have not moved at all.
    """
    import dataclasses as _dc
    order = {edge_id: (edge.order, edge_id)
             for edge_id, edge in glyph.alternate.edges.items()}
    ordered = sorted(
        enumerate(pieces),
        key=lambda item: (order.get(item[1].parent_edge,
                                    (len(order), item[1].parent_edge)),
                          item[0]))
    return tuple(_dc.replace(piece.segment, order=index)
                 for index, (_original, piece) in enumerate(ordered))


def _round_cubic(cubic: Cubic) -> Cubic:
    return tuple((round(x, 6), round(y, 6)) for x, y in cubic)  # type: ignore[return-value]


def _is_point(cubic: Cubic) -> bool:
    """A cubic whose four points coincide: it draws nothing and has no
    direction to read."""
    return all(math.dist(cubic[0], point) <= 1e-9 for point in cubic[1:])


def _outgoing(piece: _Piece, which_end: str) -> float:
    """Direction pointing away from the node at ``which_end``, degrees.

    Read off the first cubic at the start and the last at the end, PAST any
    cubic shrunk to a point: a point cubic's tangent is the zero vector, and
    its "direction" was whatever ``atan2`` makes of two signed zeros (the U's
    arch end read -180 where the stroke arrives at -90; the dollar's body
    opens with one where the bar crosses it).  A piece that is nothing but
    point cubics has no direction, and keeps the old reading.
    """
    drawn = [cubic for cubic in piece.cubics if not _is_point(cubic)]
    cubics = drawn or piece.cubics
    if which_end == "start":
        return direction_deg(cubic_tangent(cubics[0], 0.0))
    tangent = cubic_tangent(cubics[-1], 1.0)
    return direction_deg((-tangent[0], -tangent[1]))


def _mark_stops(glyph: _Glyph, node_id: str,
                members: Sequence[JunctionMember],
                pieces: Sequence[_Piece]) -> tuple[JunctionMember, ...]:
    """Flag the members whose own stroke ENDS at this node.

    The corpus states the fact about the NODE -- ``terminals: {<node>: {stop:
    true}}``, *the strokes that meet here stop; none flows through* -- and
    resolution puts it where a renderer reads a stroke end.  A parent edge that
    contributes TWO ends at the node is passing through it and does not stop,
    which is the reading ``through:`` has everywhere else in the language.

    WHICH device belongs at a stop is the device's business and stays there: a
    serif face slabs a stem head and leaves a bowl's spring alone, and that is
    an anatomical choice about serifs, not a fact about the graph.
    """
    spec = glyph.alternate.terminals.get(node_id)
    if spec is None or not spec.stop:
        return tuple(members)
    parents = {piece.segment.id: piece.parent_edge for piece in pieces}
    ends: dict[str, int] = {}
    for member in members:
        edge_id = parents.get(member.segment, member.segment)
        ends[edge_id] = ends.get(edge_id, 0) + 1
    return tuple(
        replace(member,
                stop=ends.get(parents.get(member.segment, member.segment),
                              0) < 2)
        for member in members)


def _assemble_junctions(glyph: _Glyph, pieces: Sequence[_Piece]) -> tuple[Junction, ...]:
    style = dict(sorted(glyph.environment["junction"].items()))
    junctions: list[Junction] = []
    for root_id, kind in sorted(glyph.synthetic_junctions.items()):
        members: list[JunctionMember] = []
        for piece in pieces:
            if piece.segment.start == root_id:
                members.append(JunctionMember(piece.segment.id, "start",
                                              round(_outgoing(piece, "start"), 6)))
            if piece.segment.end == root_id:
                members.append(JunctionMember(piece.segment.id, "end",
                                              round(_outgoing(piece, "end"), 6)))
        members.sort(key=lambda m: (m.segment, m.which_end))
        position = glyph.nodes[root_id].position
        junctions.append(Junction(id=root_id, kind=kind,
                                  position=(round(position[0], 6),
                                            round(position[1], 6)),
                                  members=tuple(members), style=style))
    bowl = glyph.environment.get("bowl", {})
    band_nodes = {node for edge in glyph.alternate.edges.values()
                  if any(block.band is not None for block in edge.meets)
                  for node in (edge.from_node, edge.to_node) if node is not None}
    for node_id, node in sorted(glyph.alternate.nodes.items()):
        if node.junction is None:
            continue
        node_style = style
        if node_id in band_nodes and "entry_weight" in bowl:
            node_style = dict(style, entry_weight=bowl["entry_weight"],
                              entry_reach=bowl["entry_reach"])
        members: list[JunctionMember] = []
        for piece in pieces:
            if piece.segment.start == node_id:
                members.append(JunctionMember(piece.segment.id, "start",
                                              round(_outgoing(piece, "start"), 6)))
            if piece.segment.end == node_id:
                members.append(JunctionMember(piece.segment.id, "end",
                                              round(_outgoing(piece, "end"), 6)))
        members.sort(key=lambda m: (m.segment, m.which_end))
        position = glyph.nodes[node_id].position
        junctions.append(Junction(id=node_id, kind=node.junction,
                                  position=(round(position[0], 6),
                                            round(position[1], 6)),
                                  members=_mark_stops(glyph, node_id, members,
                                                      pieces),
                                  style=node_style))
    return tuple(junctions)


def _shear_reference(reference: str, direction: float,
                   limits: Sequence[FrameLimit] = (),
                   fits: Callable[[str], bool] | None = None) -> str:
    """Resolve ``auto`` to a cardinal plane (ARCHITECTURE §5.2).

    Two rules, in order.

    **The frame-limit rule**.  A cut
    terminal authored on **exactly one** frame limit is cut on that limit's own
    plane: horizontal on the baseline / x-line / cap / ascender / descender,
    vertical on a body-box edge.  That is what the references draw, and it is
    the only rule that produces a *face* rather than a sliver where a shallow
    diagonal ends on a horizontal limit — K's arm leaves the knee at 32.5°, so
    the perpendicular rule below picks vertical and the tip comes to a 0.01
    x-height sliver, where all three fit faces cut it flat on the cap line,
    0.25 x-height wide.  It is stated about the *limit*, not the
    letter: the same rule leaves E's and F's arms alone (they end on the
    body's right edge, a vertical limit, and take a vertical cut), and
    agrees with the perpendicular rule everywhere the two both
    apply — v w x y A V W X Y's tips on the cap and x-lines, every stem foot,
    z and Z's ends on the body edges.  It is also the same geometry §5.2
    already canonizes for the *retraction* of a cardinal cut on a frame limit.

    **The corner rule**.  A node on **two** limits sits in a corner of the
    frame and has two candidate planes; the **metric line supplies it**,
    because a metric line is one the design draws against while the body box
    is where the ADVANCE ends.  The corner-orientation probe
    (``tools/measure_corner_orientation.py``, 24
    ``<glyph>_<terminal>_cut_plane_deg`` rows over the 72-face population,
    ``docs/research/EVALUATION-POPULATION.md`` §4.4) reads every diagonal
    terminal the corpus authors on a corner as HORIZONTAL on every face --
    1,716 readings, none vertical, none square to the stroke -- where the
    fall-through resolves R's leg and K's arm vertical.  The fit condition is
    what makes the corner case safe: with an h limit the node is inset by the
    face's own half-width so its outer corner lands on the body edge (below),
    and with none it is brought inboard the same way
    (:func:`_apply_insets`'s lateral overflow inset).

    A limit whose plane runs within :data:`_MIN_CUT_PLANE_ANGLE_DEG` of the
    stroke itself also falls through — a plane nearly parallel to its own
    stroke is an unbounded face, never the answer.

    **The perpendicular rule** (§5.2 as written): the cardinal nearer the
    perpendicular.

    **A fixed cardinal reference falls through the same floor.**  A genome
    that says ``horizontal`` or ``vertical`` for a role says how that role's
    ends are cut where they CAN be cut so; on a stroke running within
    :data:`_MIN_CUT_PLANE_ANGLE_DEG` of the plane (M's stems under
    ``vertical``, the apostrophe's and the bar's under it, an underscore
    under ``horizontal``) the plane meets the stroke's rails nowhere near its
    end -- the cap's corners lie a half weight over the sine of the angle
    out along it, without bound -- and :func:`_ink_extent` already declines
    to measure such a face.  That end takes the perpendicular rule instead,
    the cardinal nearer square to it, exactly as ``auto``'s limit plane does
    under the same floor; :func:`_terminal_reference` reports it
    (``shear-reference-near-parallel``).  An end the plane meets at 30
    degrees or more is cut as the genome says.
    """
    if reference in ("horizontal", "vertical"):
        if _plane_separation(reference, direction) >= _MIN_CUT_PLANE_ANGLE_DEG:
            return reference
        reference = "auto"
        limits = ()
    if reference != "auto":
        return reference
    metric = [limit for limit in limits if limit.axis == "v"]
    chosen: FrameLimit | None
    if len(limits) == 1:
        chosen = limits[0]
    elif len(limits) == 2 and len(metric) == 1:
        chosen = metric[0]                  # the corner rule: the metric line
    else:
        chosen = None
    if chosen is not None:
        plane_deg = 90.0 if chosen.axis == "h" else 0.0
        separation = abs(((direction - plane_deg + 90.0) % 180.0) - 90.0)
        plane = "vertical" if chosen.axis == "h" else "horizontal"
        if separation >= _MIN_CUT_PLANE_ANGLE_DEG \
                and (fits is None or fits(plane)):
            return plane
    plane = (direction + 90.0) % 180.0
    to_horizontal = min(plane, 180.0 - plane)
    to_vertical = abs(plane - 90.0)
    return "horizontal" if to_horizontal <= to_vertical else "vertical"


def _face_fits(glyph: _Glyph, role: str, node: Point, outward: Point,
               angle_deg: float,
               limits: Sequence[FrameLimit] = ()) -> Callable[[str], bool]:
    """Whether a cardinal cut plane's FACE stays inside the body box.

    §5.2's frame-limit rule may not create ink the corpus validator then has to
    reject: a cardinal cut on a diagonal stroke makes a face whose half-extent
    along the plane is ``(w/2)/|sin(plane, stroke)|``, which for a shallow limb
    reaches far sideways — K's arm at 36.5 deg on the cap plane reaches 1.68
    half-weights, 45 units past ink-right on a 560-unit body.  DESCRIPTION-SPEC
    §2 (ruling B) forbids exactly that, so the rule declines the limit plane
    whenever it would not fit and falls back to the perpendicular rule.

    **The fit is tested where the plane would PUT the node, not where the node
    is now.**  A node on
    a body-box edge is inset by the ink extent the chosen plane implies
    (:func:`_ink_extent`), and that extent is the face's own half-width; so a
    face that reaches ``half`` sideways from a node authored ON the edge does
    not overhang by ``half`` — it is moved ``half`` inboard first and its outer
    corner lands exactly ON the edge, which is what "ink lives inside the
    frame" asks for.  Testing it at the authored position instead rejects
    every horizontal cut on a shallow limb ending at a bottom corner, and R's
    leg then dies into the right edge in a vertical face instead of being
    shaved flat by the baseline.  With no h limit the same anticipation
    applies: a cut face that would cross a body edge is brought inboard by
    :func:`_apply_insets`'s lateral overflow inset until its outer corner
    lands on the edge, so the test asks only whether the face fits the box at
    all.  Tested where it stands instead, a node authored just inboard of the
    edge -- K's arm at ``inboard(right)`` -- declines the cap plane and takes
    a vertical sliver, against a population that draws it flat on every face.
    """
    h_limits = [limit for limit in limits if limit.axis == "h"]

    def fits(plane_name: str) -> bool:
        base = 0.0 if plane_name == "horizontal" else 90.0
        radians = math.radians(
            base + _held_tilt(plane_name, angle_deg, outward))
        plane = (math.cos(radians), math.sin(radians))
        sine = abs(cross(plane, outward))
        weight = glyph.law.weight(role, direction_deg(outward))
        half = (0.5 * weight * abs(plane[0]) / sine
                if sine > 1e-6 else 0.5 * weight)
        if h_limits:
            limit = h_limits[0]
            edge = (glyph.frame.body_right if limit.outward > 0
                    else glyph.frame.body_left)
            centre = edge - limit.outward * half
        else:
            # the lateral overflow inset: a face that
            # would cross a body edge is brought inboard until its corner
            # lands on it, exactly as a node ON the edge is
            centre = min(max(node[0], glyph.frame.body_left + half),
                         glyph.frame.body_right - half)
        return (glyph.frame.body_left - _BODY_BOX_SLACK
                <= centre - half
                and centre + half
                <= glyph.frame.body_right + _BODY_BOX_SLACK)
    return fits


#: The terminal styles whose end is a CUT: a ``teardrop`` is drawn flush with
#: its cut and IS the cut where its ball is not drawn, so every placement and
#: ink reading a cut end takes, a teardrop end takes too -- a style a genome
#: picks may change how an end is FINISHED, never where it is.
_CUT_STYLES = ("sheared", "teardrop")


def _assemble_terminals(glyph: _Glyph, pieces: Sequence[_Piece]
                        ) -> tuple[Terminal, ...]:
    """Every degree-1 node's terminal, each under its own stroke's policy.

    The policy is resolved **per terminal** from the role of the segment it
    ends: ``genome.terminal_roles`` overlays the face-level
    ``terminal`` block for the roles it names, and a genome that names none
    resolves exactly what it resolved before.  The scope is the anatomy role
    and nothing else -- no letter name reaches here (§13.0.2, F9).
    """
    terminals: list[Terminal] = []
    for node_id, node in sorted(glyph.alternate.nodes.items()):
        if glyph.alternate.degree(node_id) != 1:
            continue
        for piece in pieces:
            for which_end in ("start", "end"):
                if getattr(piece.segment, which_end) != node_id:
                    continue
                role = piece.segment.role
                policy = bridge.terminal_policy(glyph.environment,
                                                glyph.terminal_roles, role)
                angle = policy.angle
                # a terminal points *out* of the glyph: the opposite of the
                # away-from-the-node convention junction members use
                outward = (_outgoing(piece, which_end) + 360.0) % 360.0 - 180.0
                style = node.terminal or policy.style
                position = glyph.nodes[node_id].position
                unit = (math.cos(math.radians(outward)),
                        math.sin(math.radians(outward)))
                plane = _end_plane(glyph, node_id, role, policy,
                                   direction=outward, position=position,
                                   outward=unit)
                spec = glyph.alternate.terminals.get(node_id)
                finish = spec.finish if spec is not None else None
                swell = None
                if finish is not None and finish.swell is not None:
                    columns = getattr(finish.swell_tunable, "columns", None)
                    if columns is not None:
                        # a norm row: the genome's own class column, and
                        # where its binding carries `correction: genome`, the
                        # genome's delta off that column
                        value = float(columns[glyph.style_class])
                        dial = getattr(finish.swell_tunable, "dial", None)
                        if dial is not None:
                            value += glyph.tunables.get(dial, 0.0)
                    else:
                        value = float(finish.swell)
                        if finish.swell_tunable is not None:
                            value += glyph.tunables.get(
                                finish.swell_tunable.name, 0.0)
                    # the row is over the LOWERCASE stem, whatever the frame
                    swell = round(value * glyph.lc_stem, 6)
                terminals.append(Terminal(
                    id=node_id, style=style, swell=swell,
                    position=(round(position[0], 6), round(position[1], 6)),
                    direction_deg=round(outward, 6),
                    shear_reference=plane,
                    shear_angle_deg=_held_tilt(plane, angle, unit),
                    segment=piece.segment.id,
                    which_end=which_end))
    terminals.sort(key=lambda t: t.id)
    return tuple(terminals)


def _walk(pieces: Sequence[_Piece], bounds: Sequence[str], start: str,
          target: str | None, stop_nodes: frozenset[str]
          ) -> list[tuple[_Piece, bool]] | None:
    """Depth-first walk of a counter's boundary from ``start``.

    Deterministic: candidates are tried in segment-id order.  ``target`` is the
    node the walk must end at (``None`` = walk until a stop node or a dead end).
    """
    available = [piece for piece in pieces if piece.parent_edge in bounds]
    available.sort(key=lambda piece: piece.segment.id)

    def step(node: str, used: frozenset[str]) -> list[tuple[_Piece, bool]] | None:
        if target is None and (node in stop_nodes and used):
            return []
        if target is not None and node == target and used:
            return []
        best: list[tuple[_Piece, bool]] | None = None
        for piece in available:
            if piece.segment.id in used:
                continue
            for forward, entry, exit_node in (
                    (True, piece.segment.start, piece.segment.end),
                    (False, piece.segment.end, piece.segment.start)):
                if entry != node or exit_node is None:
                    continue
                rest = step(exit_node, used | {piece.segment.id})
                if rest is None:
                    continue
                candidate = [(piece, forward)] + rest
                if target is not None:
                    return candidate
                if best is None or len(candidate) > len(best):
                    best = candidate
        if target is None:
            return best if best is not None else []
        return None

    return step(start, frozenset())


def _side_of(piece: _Piece, t0: float, t1: float, inside: Point) -> str:
    """Which offset side of the segment faces the counter, in its own direction."""
    middle = 0.5 * (t0 + t1)
    point = _point_at(piece.cubics, middle)
    tangent = _tangent_at(piece.cubics, middle)
    return "left" if cross(tangent, sub(inside, point)) > 0.0 else "right"


def _centroid(points: Sequence[Point]) -> Point:
    if not points:
        return (0.0, 0.0)
    return (sum(p[0] for p in points) / len(points),
            sum(p[1] for p in points) / len(points))


def _assemble_counters(glyph: _Glyph, pieces: Sequence[_Piece]
                       ) -> tuple[Counter, ...]:
    out: list[Counter] = []
    for counter_id, counter in sorted(glyph.alternate.counters.items()):
        where = f"{glyph.name}/counters/{counter_id}"
        bounds = tuple(sorted(counter.bounds))
        spans, chord = _boundary(glyph, pieces, counter, bounds, where)
        out.append(Counter(id=counter_id, type=counter.type, boundary=spans,
                           opening=tuple(counter.opening), opening_chord=chord,
                           faces=counter.faces))
    return tuple(out)


def _cycle(pieces: Sequence[_Piece], bounds: Sequence[str]
           ) -> list[tuple[_Piece, bool]]:
    """The closed boundary walk of a closed counter."""
    candidates = sorted((piece for piece in pieces if piece.parent_edge in bounds),
                        key=lambda piece: piece.segment.id)
    for piece in candidates:
        if piece.segment.start is None and piece.segment.end is None:
            return [(piece, True)]
        if piece.segment.start is not None and piece.segment.start == piece.segment.end:
            return [(piece, True)]   # a loop split at a single through-node
    # A closed counter is the region its bounds enclose TOGETHER: the walk
    # runs along every edge the declaration names, so where two of them share
    # a stretch (B's upper bowl landing on the lower bowl's waist) the cycle
    # that closes on fewer edges -- the neighbouring counter -- is not this
    # one.  Same depth-first order as `_walk`, the first covering cycle wins.
    available = sorted((p for p in pieces if p.parent_edge in bounds),
                       key=lambda p: p.segment.id)
    wanted = frozenset(bounds)

    def close(node: str, target: str, used: frozenset[str],
              edges: frozenset[str]) -> list[tuple[_Piece, bool]] | None:
        if node == target and used:
            return [] if edges >= wanted else None
        for piece in available:
            if piece.segment.id in used:
                continue
            for forward, entry, exit_node in (
                    (True, piece.segment.start, piece.segment.end),
                    (False, piece.segment.end, piece.segment.start)):
                if entry != node or exit_node is None:
                    continue
                rest = close(exit_node, target, used | {piece.segment.id},
                             edges | {piece.parent_edge})
                if rest is not None:
                    return [(piece, forward)] + rest
        return None

    for piece in candidates:
        if piece.segment.start is None or piece.segment.end is None:
            continue
        rest = close(piece.segment.end, piece.segment.start,
                     frozenset({piece.segment.id}),
                     frozenset({piece.parent_edge}))
        if rest is not None:
            return [(piece, True)] + rest
    raise ResolveError("closed counter has no boundary cycle")


def _boundary(glyph: _Glyph, pieces: Sequence[_Piece], counter, bounds,
              where: str) -> tuple[tuple[BoundarySpan, ...],
                                   tuple[Point, Point] | None]:
    walk: list[tuple[_Piece, bool]]
    truncate_at: float | None = None
    #: a one-mouth open counter's last span, when it follows an outside stroke
    #: only as far as that stroke's nearest approach to the mouth
    open_last_span: tuple[float, float] | None = None
    chord: tuple[Point, Point] | None = None
    if counter.type == "closed":
        walk = _cycle(pieces, bounds)
    elif counter.type == "open" and len(counter.opening) == 2:
        first, second = counter.opening
        found = _walk(pieces, bounds, first, second, frozenset())
        if found is None:
            raise ResolveError(f"{where}: no boundary path between the mouth "
                               f"terminals {first!r} and {second!r}")
        walk = found
        chord = (_rounded(glyph.nodes[second].position),
                 _rounded(glyph.nodes[first].position))
    elif counter.type == "open":
        mouth = counter.opening[0]
        outside = frozenset(_nodes_touching_other_edges(glyph, bounds))
        found = _walk(pieces, bounds, mouth, None, outside)
        if not found:
            raise ResolveError(f"{where}: no boundary walk from mouth {mouth!r}")
        walk = found
        last = walk[-1][0]
        end_node = last.segment.end if walk[-1][1] else last.segment.start
        far = (glyph.nodes[end_node].position if end_node
               else _point_at(last.cubics, 1.0))
        mouth_at = glyph.nodes[mouth].position
        # The walk stopped where a stroke OUTSIDE the counter's bounds arrives.
        # If that stroke then runs on past the node and comes NEARER the mouth
        # than the node is, it is bounding the region, and the mouth is the
        # gap between the terminal and that stroke -- not between the terminal
        # and the node.  A chord to the node would cut across white that
        # belongs to this counter (g's tail, once its bowl attaches high on
        # the stem: the bowl's underside is the region's ceiling and the chord
        # to the attachment leaves a crescent of the same counter above it).
        # So the boundary follows that stroke, on the piece adjacent to the
        # node, up to its nearest approach to the mouth, and the chord runs
        # from there.  Past the next node the stroke belongs to another
        # region, which is why the adjacent piece bounds the reach.
        if end_node in outside:
            nearest = None
            for piece in pieces:
                if piece.parent_edge in bounds:
                    continue
                if end_node == piece.segment.start:
                    forward, base = True, 0.0
                elif end_node == piece.segment.end:
                    forward, base = False, 1.0
                else:
                    continue
                index, t, gap = nearest_on_cubics(piece.cubics, mouth_at)
                parameter = (index + t) / len(piece.cubics)
                if gap < distance(far, mouth_at) and (
                        nearest is None or gap < nearest[0]):
                    nearest = (gap, piece, forward, base, parameter)
            if nearest is not None:
                _gap, piece, forward, base, parameter = nearest
                walk = walk + [(piece, forward)]
                open_last_span = (base, parameter)
                far = _point_at(piece.cubics, parameter)
        chord = (_rounded(far), _rounded(mouth_at))
    else:
        walk, truncate_at, chord = _aperture_boundary(glyph, pieces, counter,
                                                      bounds, where)
    samples: list[Point] = []
    for index, (piece, forward) in enumerate(walk):
        if open_last_span is not None and index == len(walk) - 1:
            # only the part of the outside stroke that lines this counter:
            # the whole piece would drag the centroid into the region it
            # bounds on its other side and mislabel every span's facing
            lo, hi = sorted(open_last_span)
            samples.extend(polyline(sub_path(piece.cubics, lo, hi), per_curve=16))
        else:
            samples.extend(polyline(piece.cubics, per_curve=16))
    inside = _centroid(samples)
    spans: list[BoundarySpan] = []
    for index, (piece, forward) in enumerate(walk):
        t0, t1 = (0.0, 1.0) if forward else (1.0, 0.0)
        if truncate_at is not None and index == len(walk) - 1:
            t1 = truncate_at
        if open_last_span is not None and index == len(walk) - 1:
            t0, t1 = open_last_span
        spans.append(BoundarySpan(segment=piece.segment.id, t0=round(t0, 6),
                                  t1=round(t1, 6),
                                  side=_side_of(piece, t0, t1, inside)))
    return (tuple(spans), chord)


def _rounded(point: Point) -> Point:
    return (round(point[0], 6), round(point[1], 6))


def _nodes_touching_other_edges(glyph: _Glyph, bounds: Sequence[str]) -> set[str]:
    """Nodes where a stroke outside the counter's bounds arrives.

    A one-mouth ``open`` counter (g's tail) has no second terminal to close
    against; the region ends where another stroke bounds it, so the walk stops
    at the first such node.  The mouth chord runs back to that node -- unless
    the arriving stroke runs on past it and comes nearer the mouth than the
    node is, in which case the stroke is the region's ceiling and the boundary
    follows it to its nearest approach (see :func:`_boundary`).
    """
    out: set[str] = set()
    for edge_id, edge in sorted(glyph.alternate.edges.items()):
        if edge_id in bounds:
            continue
        for node_id in (edge.from_node, edge.to_node):
            if node_id is not None:
                out.add(node_id)
        for item in edge.through:
            if isinstance(item, NodeRef):
                out.add(item.node)
    return out


def target_is_host(pieces: Sequence[_Piece], piece_id: str, host: str) -> bool:
    """Whether a boundary piece belongs to the mouth terminal's own edge."""
    return any(piece.segment.id == piece_id and piece.parent_edge == host
               for piece in pieces)


def _aperture_boundary(glyph: _Glyph, pieces: Sequence[_Piece], counter, bounds,
                       where: str):
    mouth = counter.opening[0]
    host, at_start = _terminal_edge(glyph, mouth)
    host_pieces = [piece for piece in pieces if piece.parent_edge == host]
    host_length = sum(piece.arc_length for piece in host_pieces)
    boundary = [BoundaryPiece(id=piece.segment.id, cubics=piece.cubics,
                              parent_edge=piece.parent_edge,
                              arc_offset=piece.arc_offset)
                for piece in pieces if piece.parent_edge in bounds]
    throat = measure_throat(glyph.nodes[mouth].position, boundary, host,
                            host_length, 0.0 if at_start else host_length)
    if throat is None:
        raise ResolveError(f"{where}: aperture has no throat point")
    if target_is_host(pieces, throat.piece, host) and len(bounds) > 1:
        glyph.diagnostics.append(Diagnostic(
            "warning", "aperture-self-throat", where,
            f"the nearest boundary point outside the 25% self-exclusion "
            f"neighbourhood lies on the mouth's own edge {host!r} even though "
            f"the counter is bounded by {list(bounds)}; the measured throat is "
            f"the edge's own curl, not the gap to the facing stroke "
            f"(ARCHITECTURE §13)"))
    target_piece = next(piece for piece in pieces
                        if piece.segment.id == throat.piece)
    others = [piece for piece in pieces
              if piece.segment.id != target_piece.segment.id]
    found: list[tuple[_Piece, bool]] | None = None
    for entry, forward in ((target_piece.segment.start, True),
                           (target_piece.segment.end, False)):
        if entry is None:
            continue
        if entry == mouth:
            found = [(target_piece, forward)]
            break
        path = _walk(others, bounds, mouth, entry, frozenset())
        if path:
            found = path + [(target_piece, forward)]
            break
    if found is None:
        found = [(target_piece, True)]
    truncate = throat.parameter
    chord = (_rounded(throat.point), _rounded(glyph.nodes[mouth].position))
    return (found, truncate, chord)


# ---------------------------------------------------------------------------
# entry points
# ---------------------------------------------------------------------------

def _make_frame(genome: Genome, letter: Character, alternate: Alternate) -> Frame:
    metrics = genome.metrics
    # The corpus states a width NAME -- a cluster the population
    # isolates, this glyph's own width dof, or a relation to another letter
    # that resolves to one of those -- and the genome answers the name.
    # A genome's own `<glyph>@width` comes first: a member its class does not
    # draw alike with the rest of its group takes its own reading
    # (tools/generate_genomes.py, R8), and the corpus's group stays the same.
    key = letter.width_key_of(alternate.name)
    own = f"{letter.letter}@width"
    width = genome.widths[own if own in genome.widths else key] * metrics["upm"]
    return Frame(upm=int(metrics["upm"]), baseline=0.0, x_height=metrics["x_height"],
                 cap_height=metrics["cap_height"], ascender=metrics["ascender"],
                 descender=metrics["descender"],
                 overshoot=bridge.overshoot(genome),
                 body_left=0.0, body_right=width)


def _check_v2_batches(name: str, letter: Character, alternate: Alternate) -> None:
    """Refuse a glyph whose v2 constructs have no resolver stage yet.

    The v2 grammar, the typed model and the static rules run ahead of the
    geometry, so a file that *uses* a construct the resolver cannot build must
    say so, loudly, naming the batch that owns it -- resolving it
    approximately is the one failure mode this check exists to prevent.
    """
    if letter.construction is not None and "construction" not in alternate.expanded:
        raise UnimplementedConstruct("construction:", 6,
                                     f"{name}/construction")
    pending = unimplemented_constructs(letter, alternate)
    if pending:
        construct, batch, where = pending[0]
        raise UnimplementedConstruct(construct, batch, f"{name}/{alternate.name}/{where}")


def _resolve_glyph(name: str, letter: Character, alternate: Alternate, genome: Genome,
                   environment: Mapping[str, Mapping[str, ParamValue]],
                   law: WeightLaw, registry: ParamRegistry | None = None,
                   *, blend: bool = True,
                   source_extent: Mapping[str, tuple[float, float]] | None = None,
                   extent_sink: dict | None = None,
                   terminal_roles: Mapping[str, Mapping[str, ParamValue]]
                   | None = None
                   ) -> tuple[ResolvedGlyph, list[Diagnostic]]:
    _check_v2_batches(name, letter, alternate)
    frame = _make_frame(genome, letter, alternate)
    # The caller passes the overlay already checked against the registry; a
    # direct caller that does not takes the genome's own, which is the same
    # mapping minus the check.
    overlay = (terminal_roles if terminal_roles is not None
               else {role: dict(entries) for role, entries
                     in sorted(genome.terminal_roles.items())})
    if letter.vertical == "cap" and genome.cap_terminal_roles:
        # Frame-scoped, as `cap_roles` is: a cap-frame glyph's ends take
        # `cap_terminal_roles` over `terminal_roles`, by the frame the glyph
        # is drawn in (a terminal is ink, the presentation stage).
        overlay = {role: dict(entries) for role, entries in overlay.items()}
        for role, entries in sorted(genome.cap_terminal_roles.items()):
            overlay.setdefault(role, {}).update(entries)
    # Cap-frame glyphs carry their own stem weight when the genome provides
    # one (measured: cap stems 94.7pm against lowercase 87.9pm -- cap weight
    # compensation).  Role ratios scale with it.
    #
    # ``dot_stem`` is deliberately NOT replaced.  Role ratios scale with the
    # frame's own stem because they are ratios of the strokes THIS glyph is
    # drawn with; the dot device is not one of those.  It is one mark
    # instantiated in several hosts, its width is stated in LOWERCASE stems
    # (`period_dot_width_over_lc_stem`), and the population reads the
    # cap-framed exclamation mark's dot as the baseline-framed period's
    # (`exclam_over_period_dot_width_ratio` 0.9894, n 72, median 1.0000).
    lc_stem = float(law.stem)
    cap_stem = bridge.cap_stem_weight(genome)
    if letter.vertical == "cap" and cap_stem is not None:
        import dataclasses as _dc
        law = _dc.replace(law, stem=cap_stem)
    glyph = _Glyph(name=name, letter=letter, alternate=alternate, frame=frame,
                   frame_map=FrameMap(frame, letter.vertical),
                   environment=environment, law=law,
                   registry=registry if registry is not None
                   else ParamRegistry(params={}),
                   style_class=genome.style_class, blend=blend,
                   terminal_roles=overlay,
                   tunables={name: setting.delta
                             for name, setting in sorted(genome.tunables.items())},
                   lc_stem=lc_stem,
                   reach=bridge.ink_reach(genome, name))
    # The three resolve-time findings, and the ratio every later stage
    # reads.  Computed once, before any geometry, because a genome
    # may move a declared DOF and the ratio the renderer draws is the resolved
    # one.
    glyph.tapers = _taper_profiles(glyph)
    open_placements = _resolve_placements(glyph)
    # §3.5's claims are seeded BEFORE the constraint pass: an ink value is a
    # placement like any other once it has a first guess, and a's stem riders
    # solve on() a stem whose top is an ink_inset.
    _collect_ink_targets(glyph, open_placements)   # §3.4/§3.5/§3.6
    _collect_root_targets(glyph, open_placements)  # §3.3, placed: root
    _collect_relation_targets(glyph, open_placements)          # §4.1
    _publish(glyph, open_placements)
    _solve_derived(glyph, open_placements)   # stage 4.5
    if extent_sink is not None:
        # The `extent(letter, axis)` derived vertex, read
        # off the source's resolved node positions with nothing downstream of
        # stage 4.5 in it.  Its dependencies are placements alone, which is
        # what makes the turn's centre genome-structural rather than
        # ink-domain.
        extent_sink.update(_node_extent(glyph))
        return (None, glyph.diagnostics)      # type: ignore[return-value]
    if source_extent is not None:
        construction = letter.construction or alternate.construction
        assert construction is not None
        _turn_about_extent(glyph, construction, source_extent)
    # Stage 5's construction fixed point, with the ink domain interleaved.
    # The inset loop is the inner one: an
    # ink claim is a claim about the OUTLINE, so it has to be measured against
    # centerlines that already carry their frame insets, and its correction
    # then re-enters the inset loop through the authored positions it moves.
    for ink_pass in range(_INK_ITERATIONS):
        _build_all(glyph)      # pass A: authored placements, no insets
        _apply_meets(glyph)               # pass 1: every seated end exists
        _build_all(glyph)                 # so the inset pass measures them
        # inset fixed-point loop: a stroke whose angle crosses the 45° auto-cut
        # boundary between passes flips its resolved cut plane, so one correction
        # is not always enough (k's arm).  Converges in <= 3 iterations.
        for _ in range(_INSET_ITERATIONS):
            moved = _apply_insets(glyph)
            # A rail seat is measured off the host's INSET centreline
            # and carries its own limit inset, so it re-seats here and its
            # movement joins the loop's convergence test.  Only the rail
            # branch: an `along` seat walks the host's ARC and does not read
            # the frame, so re-walking it here would be work with no answer.
            moved = max(moved, _apply_meets(glyph, seats=("rail",)))
            # the insets have just moved the ends of every frame-touching
            # edge; a straight edge's on() through nodes follow them, so the
            # line stays a line (see _reseat_line_through_nodes).
            moved = max(moved, _reseat_line_through_nodes(glyph))
            _build_all(glyph)      # pass B: the inset centerlines
            if moved <= _INSET_CONVERGED:
                break
        if not glyph.ink_targets:
            break
        if ink_pass == 0:
            # every other node now stands inset: each inset end's cut plane
            # is decided on its limit, once, before its claim moves it
            _decide_inset_planes(glyph)
        residual = _adjust_ink(glyph, apply=False)
        if residual <= _INK_TOLERANCE:
            break              # converged, and the built curves match it
        _adjust_ink(glyph)
    else:
        if glyph.ink_targets:
            raise ResolveError(
                f"{name}: the ink domain did not converge in {_INK_ITERATIONS} "
                f"passes (worst residual {residual:.4f} frame units against "
                f"{_INK_TOLERANCE}); §3.5 makes that an error, never silence")
    _project_attachments(glyph)
    _apply_meets(glyph)               # pass 2: final seated positions
    if glyph.end_overrides:
        _build_all(glyph)             # final re-rooted directions...
        far_ends = frozenset(
            node_id
            for (edge_id, which), _root in sorted(glyph.end_rewrites.items())
            for node_id in ((glyph.alternate.edges[edge_id].to_node,)
                            if which == "from"
                            else (glyph.alternate.edges[edge_id].from_node,))
            if node_id is not None)
        _apply_insets(glyph, only=far_ends)   # ...then re-inset their far ends
    _build_all(glyph, collect=True)   # attachments now start on their loops
    _adjust_apertures(glyph)
    _place_crossings(glyph)           # both edges final: read where they cross
    _seat_band_entries(glyph)
    _check_through_spans(glyph)
    _check_body_box(glyph)
    pieces = _split_edges(glyph)
    style = StyleSlice(
        stem_width=law.stem,
        dot_stem=law.dot_stem,
        contrast=bridge.contrast(genome),
        stress=law.stress,
        params={role: dict(sorted(values.items()))
                for role, values in sorted(environment.items())},
        counters=dict(sorted(genome.counters.items())),
        renderer_params={},
    )
    resolved = ResolvedGlyph(
        name=name,
        codepoint=letter.codepoint,
        frame=frame,
        segments=_emission_order(glyph, pieces),
        junctions=_assemble_junctions(glyph, pieces),
        terminals=_assemble_terminals(glyph, pieces),
        counters=_assemble_counters(glyph, pieces),
        style=style,
    )
    return (resolved, glyph.diagnostics)


def class_step_glyphs(corpus: Corpus, genome: Genome) -> tuple[str, ...]:
    """The characters whose drawn alternate places a node by a class crown
    step (``beside()``), under ``genome``'s tags and transforms, sorted.

    These are the glyphs whose step :func:`_step` converts by their reach,
    and so the ones ``tools/generate_genomes.py`` writes ``Genome.reach``
    for.  A structural reading of the descriptions: no glyph is named.
    """
    import dataclasses                                  # noqa: PLC0415

    corpus = with_genome_transforms(corpus, genome)
    chosen = effective_alternates(corpus, genome)

    def steps(item: object, seen: set[int]) -> bool:
        if id(item) in seen:
            return False
        seen.add(id(item))
        if isinstance(item, StepOffset):
            return item.operator == "beside"
        if dataclasses.is_dataclass(item) and not isinstance(item, type):
            return any(steps(getattr(item, f.name), seen)
                       for f in dataclasses.fields(item))
        if isinstance(item, Mapping):
            return any(steps(value, seen) for value in item.values())
        if isinstance(item, (list, tuple)):
            return any(steps(value, seen) for value in item)
        return False

    return tuple(sorted(
        name for name, letter in corpus.characters.items()
        if not letter.advance_only
        and steps(letter.alternates[chosen[name]], set())))


def with_genome_transforms(corpus: Corpus, genome: Genome) -> Corpus:
    """§14.2's TYPE-keyed derivation preference: re-expand what a house prefers.

    The corpus declares each construction's *neutral* transform and, where a
    chirality freedom really exists, the ``alternates:`` that also yield the
    same letter.  A genome says only which **type** it prefers -- ``rotation``
    or ``mirror`` -- and for every construction whose declared set contains a
    transform of that type, that one is used.  Constructions declaring no
    alternate are untouched, so the preference can never change *which letter*
    results, only which of the letter's own declared derivations draws it.

    That is the whole of the §14.2 correction.  The channel this replaces was
    ``glyphs.<letter>.transform``: identity-keyed, and geometrically incoherent
    besides -- mirror-v then rotate180 IS mirror-h, so preferring rotate180
    for d produced **q's geometry under d's name**, and because b/d/p/q share
    one identity row the §5.1 guard could never catch it.  Under this design
    the hazard disappears structurally: a preference cannot name a glyph, and
    it selects only among transforms the description declares for that target.
    """
    if genome.derivations == "as-declared":
        return corpus
    from phene_type.schema.loader import TRANSFORM_TYPE

    def preferred(construction) -> str | None:
        if construction is None:
            return None
        for name in (construction.transform,) + tuple(construction.alternates):
            if TRANSFORM_TYPE.get(name) == genome.derivations:
                return name if name != construction.transform else None
        return None

    preferences = {}
    for name, letter in sorted(corpus.characters.items()):
        choice = preferred(letter.construction)
        if choice is None:
            for alternate in letter.alternates.values():
                choice = preferred(alternate.construction)
                if choice is not None:
                    break
        if choice is not None:
            preferences[name] = choice
    if not preferences:
        return corpus
    import dataclasses as _dc
    from pathlib import Path

    from phene_type.schema.expand import expand_corpus
    from phene_type.schema.loader import load_letter

    sources = {name: (load_letter(Path(letter.source_path))
                      if letter.source_path else letter)
               for name, letter in sorted(corpus.characters.items())}
    return _dc.replace(corpus,
                       characters=expand_corpus(sources, transforms=preferences))


def _declared_frame_environment(corpus: Corpus, letter: Character,
                                alternate: Alternate,
                                env: Mapping[str, Mapping[str, ParamValue]],
                                frame_envs: Mapping[str, Mapping[str, Mapping[str, ParamValue]]],
                                ) -> Mapping[str, Mapping[str, ParamValue]]:
    """``env`` with a borrowed stroke's SHAPE-stage style read where it was declared.

    The rule: a stroke drawn from another glyph's declaration -- every stroke
    of a ``construction:`` (S from s, ``reframe(cap)``), and the strokes a
    ``share: full`` device brings (the dollar's body, ``s/spine``) -- IS that
    glyph's skeleton, placed in this glyph's frame.  So the shape-stage
    parameters of its roles are read in the frame the stroke was declared in,
    and only the presentation-stage ones (weights, terminals: the ink) in the
    frame it is drawn in.  It is the §5.3 stage split applied to a frame
    overlay: ``cap_roles`` styles a natively cap-frame stroke whole, and a
    borrowed one only where the ink is concerned.  The measurement behind it:
    the population draws S's and s's bowls equally full (the crown and base
    quadrants' superellipse exponent, S - s paired over 71 faces, -0.05 +/-
    0.20), where a cap-frame ``spine.tension`` gave the S the corner-filled
    bowls the s does not have.  A ``share: structure`` device authors its own
    placements in this frame and is not borrowed.  Returns ``env`` itself when
    nothing is borrowed across a frame.
    """
    sources: dict[str, set[str]] = {}            # source frame -> roles
    construction = letter.construction or alternate.construction
    if construction is not None:
        source = corpus.characters[construction.from_letter]
        if source.vertical != letter.vertical:
            sources.setdefault(source.vertical, set()).update(
                edge.role for edge in alternate.edges.values())
    for use in alternate.uses:
        if use.share != "full":
            continue
        host = corpus.characters[use.letter]
        if host.vertical == letter.vertical:
            continue
        device = host.devices[use.device]
        host_edges = host.alternates[host.default].edges
        sources.setdefault(host.vertical, set()).update(
            host_edges[edge_id].role for edge_id in device.edges)
    if not sources:
        return env
    registry = corpus.registry
    out = {role: dict(entries) for role, entries in env.items()}
    for vertical, roles in sources.items():
        declared = frame_envs[vertical]
        for role in roles:
            for param, spec in registry.params.get(role, {}).items():
                if spec.stage == "shape" and param in declared.get(role, {}):
                    out[role][param] = declared[role][param]
    return out


def _wanted_names(corpus: Corpus, glyphs: "Iterable[str] | None"
                  ) -> tuple[str, ...]:
    """The character names one run should resolve, checked against the corpus.

    An unknown name is an error rather than a silent omission: a caller who
    misspells ``"question"`` should hear about it instead of receiving a font
    with one glyph fewer than they asked for.
    """
    if glyphs is None:
        return tuple(sorted(corpus.characters))
    wanted = tuple(dict.fromkeys(glyphs))
    unknown = [name for name in wanted if name not in corpus.characters]
    if unknown:
        raise ResolveError(
            f"glyphs= names {len(unknown)} character(s) the corpus does not "
            f"describe: {', '.join(sorted(unknown))}")
    return tuple(sorted(wanted))


#: The heights, as fractions of a glyph's own frame height, at which its
#: strokes are counted: off the half, the third and the two-thirds, where
#: nodes and bars sit, so a cut never runs along a horizontal or through a
#: joint.
STROKE_COUNT_HEIGHTS = (0.33, 0.45, 0.57)


def stroke_count(glyph: ResolvedGlyph, height: float) -> int:
    """How many centrelines a horizontal cut across ``glyph``'s body crosses.

    The fewest over :data:`STROKE_COUNT_HEIGHTS` of ``height``: n and o read
    2, m 3, r f t 1, a period 0.  Read off the resolved centrelines, so it is
    the glyph's structure that answers, never its name.
    """
    fewest = None
    for frac in STROKE_COUNT_HEIGHTS:
        y = height * frac
        crossings = 0
        for segment in glyph.segments:
            ys = []
            for p0, c1, c2, p3 in segment.centerline:
                for i in range(16):
                    t = i / 16
                    u = 1.0 - t
                    ys.append(u * u * u * p0[1] + 3 * u * u * t * c1[1]
                              + 3 * u * t * t * c2[1] + t * t * t * p3[1])
            if segment.centerline:
                ys.append(segment.centerline[-1][3][1])
            crossings += sum(1 for a, b in zip(ys, ys[1:]) if (a < y) != (b < y))
        fewest = crossings if fewest is None else min(fewest, crossings)
    return fewest or 0


def drawn_widths(corpus: Corpus, genome: Genome,
                 seed: int = 0) -> dict[str, float]:
    """The width table a build draws: ``widths.scale`` applied to the white.

    A width name's strokes keep their weight and only what is left scales:
    ``w' = k * stem + scale * (w - k * stem)``, with ``w`` the stated width,
    ``stem`` the stem weight over upm (``weights.cap_stem`` where most of the
    name's members are capitals) and ``k`` the low median, over the name's
    members resolved at scale 1, of :func:`stroke_count`.  The strokes kept
    never exceed the width.  A width stated in stems (``stems(<k>)``) is a
    weight, not a width, and is not scaled; a name no glyph resolves under
    takes the plain product.  At scale 1 the table is the stated one.
    """
    scale = genome.width_scale
    if scale == 1.0:
        return dict(genome.widths)
    strokes = _strokes_kept(corpus, replace(genome, width_scale=1.0), seed)
    upm = float(genome.metrics["upm"])
    out: dict[str, float] = {}
    for key, stated in genome.widths.items():
        if key in genome.stem_widths:
            out[key] = stated
            continue
        if key not in strokes:
            out[key] = stated * scale
            continue
        count, capital = strokes[key]
        cap_stem = bridge.cap_stem_weight(genome)
        stem = (cap_stem if capital and cap_stem is not None
                else bridge.stem_weight(genome))
        kept = min(count * stem / upm, stated)
        out[key] = kept + scale * (stated - kept)
    return out


#: :func:`_strokes_kept`'s last answers, newest last: ``(corpus, genome at
#: scale 1, seed, answer)``.  Reading the counts resolves the whole corpus,
#: and a caller that builds one glyph at a time (the web playground draws a
#: line that way) would otherwise pay that once per glyph; the counts depend
#: on nothing but these three, so moving ``widths.scale`` alone reuses them.
_STROKES_KEPT: list[tuple[Corpus, Genome, int, dict[str, tuple[int, bool]]]] = []
_STROKES_KEPT_HELD = 4


def _strokes_kept(corpus: Corpus, unit: Genome, seed: int
                  ) -> dict[str, tuple[int, bool]]:
    """Per width name, the strokes :func:`drawn_widths` keeps -- the low
    median of :func:`stroke_count` over the name's members resolved under
    ``unit`` (a genome at scale 1) -- and whether most of those members are
    capitals.  A name no glyph resolves under is absent."""
    import statistics

    for held_corpus, held_unit, held_seed, answer in _STROKES_KEPT:
        if held_corpus is corpus and held_seed == seed and held_unit == unit:
            return answer
    chosen = effective_alternates(corpus, unit)
    members: dict[str, list[str]] = {}
    for name, letter in corpus.characters.items():
        own = f"{letter.letter}@width"
        key = (own if own in unit.widths
               else letter.width_key_of(chosen[name]))
        members.setdefault(key, []).append(name)
    try:
        resolved = resolve_with_diagnostics(
            corpus, unit, seed, validate="none").glyphs
    except PheneTypeError:
        #: One glyph at a time, so a member that does not resolve at this
        #: genome (the real build would fail on it too, and say so there)
        #: only drops out of its name's count.
        resolved = {}
        for name in sorted(corpus.characters):
            try:
                resolved.update(resolve_with_diagnostics(
                    corpus, unit, seed, validate="none", glyphs=[name]).glyphs)
            except PheneTypeError:
                continue
    out: dict[str, tuple[int, bool]] = {}
    for key in unit.widths:
        names = [name for name in members.get(key, ()) if name in resolved]
        if not names:
            continue
        counts, caps = [], 0
        for name in names:
            cap = corpus.characters[name].vertical == "cap"
            caps += cap
            frame = resolved[name].frame
            counts.append(stroke_count(resolved[name],
                                       frame.cap_height if cap else frame.x_height))
        out[key] = (statistics.median_low(sorted(counts)), caps * 2 > len(names))
    _STROKES_KEPT.append((corpus, unit, seed, out))
    del _STROKES_KEPT[:-_STROKES_KEPT_HELD]
    return out


def drawn_genome(corpus: Corpus, genome: Genome, seed: int = 0) -> Genome:
    """``genome`` with ``widths.scale`` folded into its table: the widths
    :func:`drawn_widths` draws, at scale 1.  Every stage of a build reads
    this one table; at scale 1 it is ``genome`` itself."""
    if genome.width_scale == 1.0:
        return genome
    return replace(genome, widths=drawn_widths(corpus, genome, seed),
                   width_scale=1.0)


def resolve_with_diagnostics(corpus: Corpus, genome: Genome, seed: int = 0, *,
                             validate: str = "full",
                             glyphs: Iterable[str] | None = None
                             ) -> ResolveResult:
    """Resolve every character of the corpus under one genome.

    ``seed`` is threaded for future stochastic style jitter; v0 has none, so
    two runs with different seeds are byte-identical (TEST-PLAN §e.3).

    ``validate`` selects the static rule set run before resolving -- one of
    :data:`~phene_type.schema.validate.VALIDATION_LEVELS`.  ``"structural"``
    keeps the well-formedness rules and drops this project's authorship
    discipline; ``"none"`` skips the static pass entirely, and the resolver
    still raises on input it cannot resolve.

    ``glyphs`` restricts the result to the named characters -- corpus names,
    so ``"a"``, ``"five"``, ``"question"``.  ``None`` (the default) resolves
    all of them.  A character a restricted run derives from (a ``construction:``
    source, a device host) is still read; it simply does not appear in the
    result.  Validation is unaffected: the whole corpus is checked either way,
    because a rule set run over a subset is a different rule set.

    A genome with ``widths.scale`` other than 1 is drawn at
    :func:`drawn_genome`'s table.
    """
    genome = drawn_genome(corpus, genome, seed)
    corpus = with_genome_transforms(corpus, genome)     # §5.1's transform channel
    wanted = _wanted_names(corpus, glyphs)
    diagnostics = list(validate_or_raise(corpus, genome, level=validate))
    environment = build_environment(corpus.registry, genome)
    law = weight_law(environment, genome)
    # Frame-scoped style: ``genome.cap_roles`` overlays ``roles`` for
    # cap-frame glyphs only -- the same principle as ``weights.cap_stem``
    # (caps are styled differently in real fonts; measured need: one $spine
    # parameter set cannot serve both s and S).  Built through the same
    # validating path so unknown params stay hard errors.
    cap_environment, cap_law = environment, law
    if genome.cap_roles:
        import dataclasses as _dc
        merged = {role: dict(entries) for role, entries in genome.roles.items()}
        for role, entries in genome.cap_roles.items():
            merged.setdefault(role, {}).update(entries)
        cap_genome = _dc.replace(genome, roles=merged)
        cap_environment = build_environment(corpus.registry, cap_genome)
        cap_law = weight_law(cap_environment, cap_genome)
    # Role-scoped style: ``genome.terminal_roles`` overlays
    # the resolved ``terminal`` block per STROKE ROLE -- one axis over from
    # ``cap_roles``, which scopes by frame.  Checked once here against the
    # registry, then carried on the glyph and read only through the bridge.
    # It composes with the cap overlay rather than competing with it: a cap
    # glyph's face-level block is ``cap_environment``'s, and this overlays
    # that; ``genome.cap_terminal_roles`` then overlays this, for a cap-frame
    # glyph only.
    terminal_roles = terminal_role_overlays(corpus.registry, genome)
    # checked here once; `_resolve_glyph` lays it over `terminal_roles` for
    # each cap-frame glyph
    cap_terminal_role_overlays(corpus.registry, genome)
    chosen = effective_alternates(corpus, genome)
    glyphs: dict[str, ResolvedGlyph] = {}
    advance_only: dict[str, int] = {}
    #: The `extent(letter, axis)` vertex, memoised.  A
    #: construction may not name a derived form, so a source is never itself
    #: derived and this recursion terminates in one step -- which is the whole
    #: of the acyclicity argument.
    extents: dict[tuple[str, str], Mapping[str, tuple[float, float]]] = {}

    def extent_of(letter_name: str, alternate_name: str):
        key = (letter_name, alternate_name)
        if key not in extents:
            source = corpus.characters[letter_name]
            sink: dict = {}
            _resolve_glyph(
                letter_name, source, source.alternates[alternate_name], genome,
                cap_environment if source.vertical == "cap" else environment,
                cap_law if source.vertical == "cap" else law, corpus.registry,
                extent_sink=sink, terminal_roles=terminal_roles)
            extents[key] = sink
        return extents[key]

    for name in wanted:
        letter = corpus.characters[name]
        if letter.advance_only:
            advance_only[name] = letter.codepoint
            continue
        alternate = letter.alternates[chosen[name]]
        env = cap_environment if letter.vertical == "cap" else environment
        frame_law = cap_law if letter.vertical == "cap" else law
        env = _declared_frame_environment(
            corpus, letter, alternate, env,
            {"cap": cap_environment, "x": environment})
        construction = letter.construction or alternate.construction
        source_extent = (
            extent_of(construction.from_letter, construction.from_alternate)
            if construction is not None and construction.about == "extent"
            else None)
        resolved, warnings = _resolve_glyph(name, letter, alternate, genome,
                                            env, frame_law, corpus.registry,
                                            source_extent=source_extent,
                                            terminal_roles=terminal_roles)
        if any(d.code == "ink-outside-body-box" for d in warnings):
            # DESCRIPTION-SPEC §2 ruling B is a hard rule and the tangent blend
            # is an option, so the option yields: a declared `tangent` may bend
            # an arc only where the bent arc still lives inside the body box.
            # two's head is the corpus's case — its shoulder and the waypoint
            # before it are BOTH authored on the right limit, so bending the
            # end tangent moves which of the two is the arc's x-extreme, the
            # inset pass then insets the wrong one, and the ink leaves the box
            # by half a stem.  Re-resolved without the blend the glyph is
            # exactly what it was, and the declaration it could not carry is
            # reported here rather than drawn wrong.
            plain, plain_warnings = _resolve_glyph(
                name, letter, alternate, genome, env, frame_law, corpus.registry,
                blend=False, source_extent=source_extent,
                terminal_roles=terminal_roles)
            if not any(d.code == "ink-outside-body-box" for d in plain_warnings):
                resolved = plain
                warnings = list(plain_warnings)
                warnings.append(Diagnostic(
                    "info", "tangent-blend-declined", f"{name}",
                    "a declared junction: tangent was not executed: bending "
                    "the arc to meet it puts nominal ink outside the body box "
                    "(DESCRIPTION-SPEC §2 ruling B), so the arc keeps its own "
                    "extreme tangents and the joint stays a corner"))
        glyphs[name] = resolved
        diagnostics.extend(warnings)
        diagnostics.extend(_check_reaches(name, resolved, corpus, chosen[name]))
    return ResolveResult(glyphs=glyphs, diagnostics=tuple(diagnostics),
                         advance_only=advance_only)


#: A reach is met when some point of the resolved SKELETON lies within the
#: frame's own overshoot of the metric.  The overshoot is what the round
#: letters already use, so a curved reach is not held to a straight one's
#: precision.
_REACH_SLACK = 2.0


def _check_reaches(name: str, resolved: ResolvedGlyph, corpus: Corpus,
                   alternate_name: str) -> list[Diagnostic]:
    """v2.3 §4.4: every metric an identity row NAMES is one the skeleton touches.

    The claim is falsifiable, which is the point: a row recording topology
    alone -- cardinalities, role multisets, inflection counts -- cannot be
    wrong about h's height, because h ≠ n is a vertical EXTENT and the row
    says nothing about it.  An identity claim that cannot fail is not an
    identity claim.
    """
    rows = corpus.identity.get(name) or {}
    row = rows.get(alternate_name)
    if row is None or not getattr(row, "reaches", ()):
        return []
    frame = resolved.frame
    overshoot = getattr(frame, "overshoot", 0.0) or 0.0
    tolerance = overshoot + _REACH_SLACK
    ys = [point[1] for segment in resolved.segments
          for cubic in segment.centerline for point in polyline((cubic,))]
    out: list[Diagnostic] = []
    for metric in row.reaches:
        target = getattr(frame, metric, None)
        if target is None:
            continue
        if not ys or min(abs(y - target) for y in ys) > tolerance:
            out.append(Diagnostic(
                "error", "identity-reach-unmet", f"{name}/{alternate_name}",
                f"identity.yaml says {name}'s skeleton reaches {metric!r} "
                f"({target:.1f}), and no point of the resolved skeleton comes "
                f"within {tolerance:.1f} of it"))
    return out


def resolve(corpus: Corpus, genome: Genome, seed: int = 0, *,
            validate: str = "full") -> dict[str, ResolvedGlyph]:
    """The resolver of ARCHITECTURE §6: pure, deterministic, renderer-blind."""
    return dict(resolve_with_diagnostics(corpus, genome, seed,
                                         validate=validate).glyphs)
