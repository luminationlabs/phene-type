"""Placement values: plain numbers, symbolic vertical refs and ``$role.param``.

DESCRIPTION-SPEC §2 fixes three kinds of placement value, and §5 fixes the
reference syntax:

``0.72``
    a plain number in description-frame units (§2).
``descender``
    a symbolic vertical reference, resolved through the genome metrics; legal
    on ``v`` only, because the horizontal axis has no metric lines.
``$shoulder.spring``
    a reference into the parameter environment (registry defaults overlaid by
    the genome), legal on ``h``, ``v`` and ``tangent``.

v2 adds ten more forms, typed in
:mod:`phene_type.model.placement_constructs` and parsed here so that every
placement in the corpus is still one :class:`PlacementValue` with one ``kind``.  They are
additive: the v1 corpus contains none of them, and each raises
:class:`~phene_type.model.errors.UnimplementedConstruct` from
:func:`resolve_placement` until its migration batch lands.

Parsing is separated from resolution so the validator can report an unknown
role/param without a genome, and so the resolver can resolve the same parsed
value under different genomes.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import Iterator, Mapping

from phene_type.model.errors import (
    ResolveError,
    SchemaError,
    UnimplementedConstruct,
)
from phene_type.model.evidence import Evidence
from phene_type.model.observations import (
    MEASURED_KINDS,
    Ledger,
    Observation,
    Origin,
)
from phene_type.model.expr import (
    Call,
    MapExpr,
    Name,
    Number,
    Text,
    is_construct,
    parse_expr,
)
from phene_type.model.frames import METRIC_NAMES, FrameLimit, FrameMap
from phene_type.model.placement_constructs import (
    COMPASS_WORDS,
    DERIVED_KINDS,
    Along,
    Derive,
    InkInset,
    InkValue,
    LandmarkRef,
    LevelRef,
    MirrorRef,
    NearHint,
    NormColumns,
    Offset,
    Crossing,
    OnEdge,
    STEP_OPERATORS,
    ScaledRef,
    StepOffset,
    TOWARD_SIGN,
    Tunable,
    V2_BATCH,
)

__all__ = [
    "DOMAINS",
    "DOMAIN_HEADS",
    "PlacementValue",
    "ParamRef",
    "REFERENCE_HEADS",
    "require_domain",
    "RESERVED_NAMES",
    "active_ledger",
    "derive_placement",
    "joining",
    "parse_placement",
    "frame_limit",
    "resolve_placement",
    "with_evidence",
]

#: The description-side reference forms.  Each names a ledger
#: row and carries no number of its own.  None of them is written at a
#: placement -- the corpus writes :data:`DOF_HEAD` there and the row is the
#: binding table's -- but the tuple is the shape of the join underneath
#: ``dof(...)``, and a corpus that spells one of them out is refused by name
#: rather than by "unknown construct".
REFERENCE_HEADS = ("control", "observed", "seed")
#: The corpus's ONE citation form.  *There is a freedom here and it is
#: called X*; ``observations/bindings.yaml`` says where X's number comes from.
DOF_HEAD = "dof"

#: The domains a coordinate can be stated in.
#:
#: ``ink``
#:     *the stroke's outer edge reaches this value* -- ARCHITECTURE §3.4.  Met
#:     by §4's frame-limit inset where the value IS a frame limit and by
#:     §3.4/§3.5's measured pass where it is not, read both ways round.
#: ``axis``
#:     *the skeleton passes through this value* -- a centreline position.
#: ``derived``
#:     not a coordinate at all: a LOCUS (``on()``, ``along()``, ``level()``,
#:     ``solve``, ``mirror()``, ``{derive: aperture}``) or a landmark
#:     reference, which inherits the domain its declaration states.  Stage 4.5
#:     finds the point, and where it lands answers the domain question that the
#:     derivation itself leaves open.
DOMAINS = ("ink", "axis", "derived")
#: The two heads that state a domain and nothing else.  They are two arms of
#: one parser branch: ``ink`` is not a construct with semantics of its own,
#: it is one of these two words.
DOMAIN_HEADS = ("axis", "ink")

# ---------------------------------------------------------------------------
# the parse-time join
# ---------------------------------------------------------------------------
#
# The genome-independent kinds join **at parse time**, before ``expand_corpus``:
# each reference resolves to its row and the value is inlined into the same
# ``PlacementValue``/``Tunable`` objects the resolver consumes today, with an
# ``Origin`` kept for lint, F5, F10 and prose.  Threading a ledger through
# every loader signature would touch two dozen functions for a value only the
# leaf parser wants, so the join context is a stack the corpus reader pushes
# once per letter -- explicit, nestable, and impossible to leave set.

_JOIN: list[tuple[Ledger, str, object]] = []


@contextmanager
def joining(ledger: Ledger | None, subject: str, bindings: object = None
            ) -> Iterator[None]:
    """Parse the enclosed block with ``ledger`` joined, on behalf of ``subject``.

    *bindings* is the binding table
    (:class:`~phene_type.schema.bindings.BindingTable`).  It rides the same
    stack as the ledger because it answers the same question one step earlier:
    the ledger says what a row holds, the table says which row a ``dof(...)``
    reads -- and, for a shared freedom, *subject* is what picks the sharer's
    row, which is why the glyph was already on this stack.
    """
    if ledger is None:
        yield
        return
    _JOIN.append((ledger, subject, bindings))
    try:
        yield
    finally:
        _JOIN.pop()


def active_ledger() -> tuple[Ledger, str, object] | None:
    """The ledger and binding table the parse joins against, and the glyph."""
    return _JOIN[-1] if _JOIN else None


def join_row(key: str, *, head: str, kinds: tuple[str, ...], where: str
             ) -> Observation:
    """Resolve one ``head(<key>)`` reference to its row, recording the use."""
    context = active_ledger()
    if context is None:
        raise SchemaError(
            f"{where}: {head}({key}) references the observation ledger, which "
            f"is loaded with the corpus; parse this file through load_corpus "
            f"")
    ledger, subject, _table = context
    row = ledger.get(key)
    if row is None:
        raise SchemaError(
            f"{where}: unknown-observation -- {head}({key}) resolves to no row "
            f"of {ledger.source or 'observed.yaml'} (§1.2)")
    if row.kind not in kinds:
        raise SchemaError(
            f"{where}: {head}(...) draws from a {' | '.join(kinds)} row; "
            f"{key} is kind {row.kind!r}.  The reference forms are distinct on "
            f"purpose -- a reader should see which claim is being made without "
            f"opening the ledger (§1.3)")
    ledger.record_use(key, f"{subject}/{where}")
    return row

#: v2.1.1 frame tokens: the frame's own limits, named.  Each is a
#: word for exactly one frame position on exactly one axis, so a description
#: can be free of numerals altogether -- `{h: left, v: top}` is the corner
#: `{h: 0.0, v: 1.0}` addressed, with `centre` (either axis) completing the
#: five-word vocabulary.  A token parses to the same "number" placement the
#: numeral did, so the drawing cannot change; only the reading does.
FRAME_TOKENS: Mapping[str, tuple[str, float]] = {
    "left": ("h", 0.0), "right": ("h", 1.0),
    "bottom": ("v", 0.0), "top": ("v", 1.0),
}

#: The same idea one axis over: the two CARDINAL DIRECTIONS, named, legal on
#: the ``tangent`` axis alone.  ``angle:`` has taken the words ``horizontal``
#: and ``vertical`` for a line's direction since v2; a curved edge's terminal
#: ``tangent:`` says the same two things about a curve and
#: says them with the same words, so a description reads "ending tangent to
#: the vertical" rather than "ending at 90".  Degrees are CCW from horizontal
#: in the resolved coordinate space, which is the convention
#: ``$spine.slope`` already carries.
DIRECTION_WORDS: Mapping[str, float] = {"horizontal": 0.0, "vertical": 90.0}

#: The one tangent that is not a direction: ``onward`` says the end is CUT
#: from a curve that runs on past it, so the curve's own shape gives the
#: direction (:func:`phene_type.resolver.curves._onward_extreme`).  Legal on
#: an arc's free end alone, where nothing else would make that end an extreme.
ONWARD = "onward"

#: Names a landmark may not take: they already mean something as a placement.
#: The two domain heads are reserved too -- a landmark called ``ink`` or
#: ``axis`` would shadow the word that says which reading a coordinate is in.
RESERVED_NAMES = tuple(sorted(set(METRIC_NAMES) | set(FRAME_TOKENS)
                              | set(DIRECTION_WORDS) | set(DOMAIN_HEADS)
                              | {ONWARD}
                              | {"centre", "solve", "mirrored"}))


@dataclass(frozen=True)
class ParamRef:
    """A ``$role.param`` reference."""

    role: str
    param: str

    def __str__(self) -> str:
        return f"${self.role}.{self.param}"


@dataclass(frozen=True)
class PlacementValue:
    """A parsed placement value.

    For the v1 kinds exactly one of ``number``, ``metric`` and ``ref`` is set;
    for the v2 kinds the payload is ``form``.  ``kind`` says which, and
    ``source`` is the value as authored, kept for error messages.
    """

    kind: str  # v1: "number" | "metric" | "param"; v2: placement_constructs.V2_KINDS
    number: float | None = None
    metric: str | None = None
    ref: ParamRef | None = None
    source: str = ""
    #: v2 payload for the construct forms (``None`` for the three v1 kinds).
    form: object | None = None
    #: sibling ``evidence:`` tags for this component (§2.1); () when untagged.
    evidence: tuple[Evidence, ...] = ()
    #: The ledger row this value was joined from, when it
    #: was written as a reference rather than authored as a number.  ``None``
    #: means the number is in the description file, which is legal only for
    #: a frame value or a cardinality (F10).
    origin: Origin | None = None
    #: The DOMAIN this coordinate is stated in.
    #: One of :data:`DOMAINS`.  ``""`` is a **bare quantity**: a number, a
    #: ``dof()``, a ``$role.param`` or a scaled metric ref, which says how much
    #: but not of what, and which a coordinate may not be written as.
    #:
    #: It is a property of the DESCRIPTION rather than of the resolved
    #: number -- reading "ink extreme" off a float coincidence with 0.0 or 1.0
    #: would let a genome dial change a placement's meaning (§3.1).
    domain: str = ""

    def __str__(self) -> str:
        return self.source

    @property
    def is_v2(self) -> bool:
        return self.kind in V2_BATCH


def parse_placement(value: object, *, axis: str, where: str,
                    landmarks: frozenset[str] = frozenset(),
                    evidence: tuple[Evidence, ...] = ()) -> PlacementValue:
    """Parse one authored placement value.

    ``axis`` is ``"h"``, ``"v"`` or ``"tangent"``; symbolic metric references
    are legal on ``"v"`` only.  Booleans are rejected: YAML makes ``yes`` a
    bool, and a bool placement is always an authoring mistake.

    ``landmarks`` is the set of names declared by the alternate's ``landmarks:``
    block (§4.5).  It is a *parse-time context* on purpose: without it a bare
    name has no meaning, so v1's "unknown placement value" error survives
    unchanged for a file that declares no landmarks, and a typo can never be
    silently swallowed as a landmark reference.

    ``evidence`` is the sibling tag set for this component (§2.1), attached to
    the value so the linter and F5 have one place to look.
    """
    if isinstance(value, bool):
        raise SchemaError(f"{where}: placement value must be a number, "
                          f"a metric name or $role.param, not a boolean")
    if isinstance(value, (int, float)):
        return PlacementValue("number", number=float(value), source=repr(value),
                              evidence=evidence)
    if isinstance(value, dict):
        return _scaled_ref(value, axis=axis, where=where, evidence=evidence)
    if isinstance(value, str):
        text = value.strip()
        if text.startswith("$"):
            body = text[1:]
            if body.count(".") != 1 or not all(part for part in body.split(".")):
                raise SchemaError(f"{where}: malformed parameter reference {text!r}; "
                                  f"expected $role.param")
            role, param = body.split(".")
            return PlacementValue("param", ref=ParamRef(role, param), source=text,
                                  evidence=evidence)
        if text in METRIC_NAMES:
            if axis != "v":
                raise SchemaError(f"{where}: symbolic metric {text!r} is a vertical "
                                  f"reference and cannot be used on {axis!r}")
            # A metric NAMES one of the frame's own ink limits, so it
            # is the ink domain said in one word (the sugar of §3.4).
            return PlacementValue("metric", metric=text, source=text,
                                  evidence=evidence, domain="ink")
        if text == ONWARD:
            if axis != "tangent":
                raise SchemaError(
                    f"{where}: {text!r} says how a curve's end is cut and is "
                    f"legal on the tangent axis only, not on {axis!r}")
            return PlacementValue(ONWARD, source=text, evidence=evidence)
        if text in DIRECTION_WORDS:
            if axis != "tangent":
                raise SchemaError(
                    f"{where}: {text!r} names a DIRECTION and is legal on the "
                    f"tangent axis only, not on {axis!r}")
            return PlacementValue("number", number=DIRECTION_WORDS[text],
                                  source=text, evidence=evidence)
        if text in FRAME_TOKENS:
            token_axis, number = FRAME_TOKENS[text]
            if axis != token_axis:
                raise SchemaError(
                    f"{where}: frame token {text!r} names a position on the "
                    f"{token_axis!r} axis and cannot be used on {axis!r}")
            # The four frame words name the frame's own ink limits and are
            # the ink domain's sugar -- `left` IS `ink(left)`.
            return PlacementValue("number", number=number, source=text,
                                  evidence=evidence, domain="ink")
        if text == "centre":
            return PlacementValue("centre", number=0.5, source=text,
                                  evidence=evidence, domain="axis")
        if text == "solve":
            return PlacementValue("solve", source=text, evidence=evidence,
                                  domain="derived")
        if is_construct(text):
            return _construct(text, axis=axis, where=where, landmarks=landmarks,
                              evidence=evidence)
        if text in landmarks:
            # A landmark reference states no domain of its own; it
            # INHERITS the one its declaration states (§4.5's block is a flat
            # symbol table, so the inheritance is one hop and cannot cycle).
            return PlacementValue("landmark", form=LandmarkRef(text), source=text,
                                  evidence=evidence, domain="derived")
        raise SchemaError(f"{where}: unknown placement value {text!r}; expected a "
                          f"number, one of {METRIC_NAMES}, $role.param, a v2 "
                          f"construct or a declared landmark")
    raise SchemaError(f"{where}: unsupported placement value of type "
                      f"{type(value).__name__}")


#: The bare-quantity forms refused at a coordinate, with the reading each
#: one needs so the error can say what to write instead.
_BARE_ADVICE: Mapping[str, str] = {
    "number": "a numeral says how much, not of what",
    "param": "a role parameter says how much, not of what",
    "scaled": "a fraction of a metric line says how much, not of what",
    "tunable": "a declared freedom says how much, not of what",
    "norm": "a class column says how much, not of what",
}


def require_domain(value: PlacementValue, *, where: str) -> PlacementValue:
    """Refuse a coordinate that does not say which domain it is stated in.

    Inferring the domain from the resolved float -- exactly 0.0 or 1.0
    meaning *ink extreme* -- would let a genome dial change what a placement
    MEANT, so a coordinate says which it is in:
    the nine frame-limit names and ``ink_inset()`` are the ink domain's sugar,
    ``centre``, the four step operators and ``offset()`` the axis domain's, the
    derivations state a locus, and everything else is a bare quantity that must
    be wrapped in ``ink(...)`` or ``axis(...)``.
    """
    if value.domain:
        return value
    advice = _BARE_ADVICE.get(value.kind, "this value says how much, not of what")
    raise SchemaError(
        f"{where}: placement-without-domain -- {value.source!r} states no "
        f"domain, and {advice}.  Write ink({value.source}) if the stroke's "
        f"outer edge reaches it, axis({value.source}) if the skeleton passes "
        f"through it (DSL-REVIEW §8 item 3a)")


def with_evidence(value: PlacementValue, evidence: tuple[Evidence, ...]
                  ) -> PlacementValue:
    """The same placement carrying ``evidence`` (the loader attaches siblings)."""
    if not evidence:
        return value
    return PlacementValue(kind=value.kind, number=value.number, metric=value.metric,
                          ref=value.ref, source=value.source, form=value.form,
                          evidence=tuple(value.evidence) + tuple(evidence),
                          origin=value.origin, domain=value.domain)


def derive_placement(what: str, *, where: str) -> PlacementValue:
    """``at: {derive: aperture}`` -- both axes solve from openness (§3.3)."""
    if what != "aperture":
        raise SchemaError(f"{where}: the only derivation is 'aperture', got "
                          f"{what!r}")
    return PlacementValue("derive", form=Derive("aperture"),
                          source="{derive: aperture}", domain="derived")


def _scaled_ref(body: Mapping[str, object], *, axis: str, where: str,
                evidence: tuple[Evidence, ...]) -> PlacementValue:
    """``{ref: descender, times: 0.25}`` -- §2.6, one named operation."""
    unknown = sorted(set(body) - {"ref", "times"})
    if unknown:
        raise SchemaError(f"{where}: a scaled metric ref takes only 'ref' and "
                          f"'times', got extra {unknown}")
    missing = sorted({"ref", "times"} - set(body))
    if missing:
        raise SchemaError(f"{where}: a scaled metric ref is missing {missing}")
    ref = body["ref"]
    times = body["times"]
    if not isinstance(ref, str) or ref not in METRIC_NAMES:
        raise SchemaError(f"{where}: a scaled ref scales a symbolic metric, got "
                          f"{ref!r}; allowed are {METRIC_NAMES}")
    if axis != "v":
        raise SchemaError(f"{where}: a scaled metric ref is a vertical reference "
                          f"and cannot be used on {axis!r}")
    times_origin = times_tunable = None
    authored = times
    if isinstance(times, str):
        # §1.3/§7.2: a scaled ref's multiplier is a value, so it may be a
        # ledger reference -- or, where the quantity it names is FREE, a
        # declared DOF like any other.
        scale = parse_placement(times, axis="tangent", where=f"{where}/times")
        if scale.kind == "tunable":
            times_tunable = scale.form
            times = float(times_tunable.default)
            times_origin = times_tunable.origin
            evidence = tuple(evidence) + tuple(scale.evidence)
        elif scale.kind == "number" and scale.number is not None:
            times, times_origin = scale.number, scale.origin
        else:
            raise SchemaError(f"{where}: 'times' must be a number, a ledger "
                              f"reference or a tunable, got {times!r}")
    elif isinstance(times, bool) or not isinstance(times, (int, float)):
        raise SchemaError(f"{where}: 'times' must be a number, got {times!r}")
    return PlacementValue("scaled",
                          form=ScaledRef(ref, float(times), times_origin,
                                         times_tunable),
                          source="{ref: %s, times: %s}" % (ref, authored),
                          evidence=evidence)


def _name_arg(expr: object, *, head: str, where: str) -> str:
    if isinstance(expr, Name):
        return expr.text
    raise SchemaError(f"{where}: {head}(...) expects a name, got {expr}")


def _near(expr: object, *, where: str) -> NearHint:
    if isinstance(expr, Name):
        if expr.text not in COMPASS_WORDS:
            raise SchemaError(f"{where}: unknown compass word {expr.text!r}; "
                              f"allowed are {list(COMPASS_WORDS)}")
        return NearHint(compass=expr.text)
    if isinstance(expr, MapExpr):
        unknown = sorted(set(expr.items) - {"h", "v"})
        if unknown or sorted(expr.items) != ["h", "v"]:
            raise SchemaError(f"{where}: a near: pair takes exactly h and v, got "
                              f"{sorted(expr.items)}")
        pair: list[float] = []
        origins: list[object | None] = []
        for axis in ("h", "v"):
            item = expr.items[axis]
            if isinstance(item, Number):
                pair.append(item.value)
                origins.append(None)
                continue
            # Three of six hints place ink, so a hint
            # component is a value like any other -- a frame value or a ledger
            # reference, never a bare magnitude.
            component = parse_placement(_step_reference(item, where=where),
                                        axis=axis, where=f"{where}/{axis}")
            if component.kind != "number" or component.number is None:
                raise SchemaError(f"{where}: near: {axis} must be a number or a "
                                  f"ledger reference, got {item}")
            pair.append(component.number)
            origins.append(component.origin)
        return NearHint(h=pair[0], v=pair[1],
                        h_origin=origins[0], v_origin=origins[1])
    raise SchemaError(f"{where}: near: takes a compass word or a coarse pair, got "
                      f"{expr}")


def _construct(text: str, *, axis: str, where: str, landmarks: frozenset[str],
               evidence: tuple[Evidence, ...]) -> PlacementValue:
    """Parse one v2 construct scalar into a :class:`PlacementValue`."""
    from phene_type.model.evidence import parse_evidence   # local: import cycle

    expr = parse_expr(text, where=where)
    if not isinstance(expr, Call):
        raise SchemaError(f"{where}: unknown placement value {text!r}")
    head = expr.head
    args = expr.positional
    keys = expr.keywords

    if head == "on":
        if len(args) != 1:
            raise SchemaError(f"{where}: on(...) names exactly one edge")
        unknown = sorted(set(keys) - {"near"})
        if unknown:
            raise SchemaError(f"{where}: on(...) has unknown argument(s) {unknown}")
        near = _near(keys["near"], where=f"{where}/near") if "near" in keys else None
        return PlacementValue("on", form=OnEdge(_name_arg(args[0], head=head,
                                                          where=where), near),
                              source=text, evidence=evidence,
                              domain="derived")
    if head == "crossing":
        if len(args) != 2 or keys:
            raise SchemaError(f"{where}: crossing(<edge>, <edge>) names exactly "
                              f"the two members that cross")
        first = _name_arg(args[0], head=head, where=where)
        second = _name_arg(args[1], head=head, where=where)
        if first == second:
            raise SchemaError(f"{where}: crossing({first}, {second}) names one "
                              f"edge twice; a member crossing ITSELF is a "
                              f"different construct and the language has none")
        # Both axes at once, always: an intersection is a POINT, and letting
        # one axis of it be stated elsewhere would be a second claim on a
        # coordinate the geometry already fixes.
        return PlacementValue("crossing", form=Crossing(first, second),
                              source=text, evidence=evidence,
                              domain="derived")
    if head == "partway":
        # `partway(<edge>, <waypoint id>, dof(<feature>))`: a share of the
        # clear width between an edge and a waypoint -- from the edge's flank
        # that faces the waypoint to the waypoint's own near flank -- the share
        # a declared freedom.  The description names the place and carries no
        # number.
        if len(args) != 3 or keys:
            raise SchemaError(f"{where}: partway(<edge>, <waypoint id>, "
                              f"dof(<feature>)) takes the edge it starts "
                              f"from, the waypoint it runs toward and the "
                              f"share")
        if axis != "h":
            raise SchemaError(f"{where}: partway(...) is a horizontal placement "
                              f"and cannot be used on {axis!r}")
        edge = _name_arg(args[0], head=head, where=where)
        target = _name_arg(args[1], head=head, where=where)
        if not (isinstance(args[2], Call) and args[2].head == DOF_HEAD):
            raise SchemaError(f"{where}: partway(...)'s share is a dof() -- a "
                              f"declared freedom whose value the genome "
                              f"carries -- not {args[2]}")
        share = parse_placement(_step_reference(args[2], where=where),
                                axis=axis, where=f"{where}/{head}",
                                landmarks=landmarks)
        if share.kind != "tunable":
            raise SchemaError(
                f"{where}: partway(...)'s share must be a declared freedom (a "
                f"`from:` binding on a FREE row); {share.source!r} binds as "
                f"{share.kind!r}")
        return PlacementValue("step",
                              form=StepOffset("partway", reference=share,
                                              away=edge, target=target),
                              source=text, evidence=evidence, domain="axis")
    if head in STEP_OPERATORS:
        if head == "inboard":
            if len(args) != 1 or keys:
                raise SchemaError(f"{where}: inboard(<left|right>) takes exactly "
                                  f"one frame limit")
            limit = _name_arg(args[0], head=head, where=where)
            if limit not in ("left", "right"):
                raise SchemaError(f"{where}: inboard(...) takes 'left' or 'right' "
                                  f"(the h-axis ink limits), got {limit!r}")
            if axis != "h":
                raise SchemaError(f"{where}: inboard(...) is a horizontal step and "
                                  f"cannot be used on {axis!r}")
            # `inboard()` is one frozen lattice step OFF a limit, so it
            # is by construction never AT one -- the axis domain, not the ink
            # one it shares a word with (`ink_inset`).
            return PlacementValue("step", form=StepOffset("inboard", limit=limit),
                                  source=text, evidence=evidence,
                                  domain="axis")
        if len(args) != 1:
            raise SchemaError(f"{where}: {head}(...) takes exactly one reference")
        allowed = {"away"} if head == "beside" else set()
        unknown = sorted(set(keys) - allowed)
        if unknown:
            raise SchemaError(f"{where}: {head}(...) has unknown argument(s) "
                              f"{unknown}")
        if head == "beside" and "away" not in keys:
            raise SchemaError(f"{where}: beside(...) must state 'away:' -- the sign "
                              f"of the step is the edge it points away from")
        if head in ("above", "below") and axis != "v":
            raise SchemaError(f"{where}: {head}(...) is a vertical step and cannot "
                              f"be used on {axis!r}")
        if head == "beside" and axis != "h":
            raise SchemaError(f"{where}: beside(...) is a horizontal step and "
                              f"cannot be used on {axis!r}")
        reference = parse_placement(_step_reference(args[0], where=where), axis=axis,
                                    where=f"{where}/{head}", landmarks=landmarks)
        if reference.kind not in ("number", "metric", "param", "centre", "landmark"):
            raise SchemaError(f"{where}: {head}(...) steps off a fixed reference "
                              f"(a number, a metric, $role.param, centre or a "
                              f"landmark), not {reference.kind!r}")
        away = (_name_arg(keys["away"], head=head, where=where)
                if "away" in keys else None)
        return PlacementValue("step", form=StepOffset(head, reference, away),
                              source=text, evidence=evidence, domain="axis")
    if head == "mirror":
        if len(args) != 1 or keys:
            raise SchemaError(f"{where}: mirror(...) names exactly one node or "
                              f"waypoint id")
        return PlacementValue("mirror",
                              form=MirrorRef(_name_arg(args[0], head=head,
                                                       where=where)),
                              source=text, evidence=evidence,
                              domain="derived")
    if head == "offset":
        return _offset(expr, text=text, axis=axis, where=where,
                       landmarks=landmarks, evidence=evidence)
    if head == "along":
        if len(args) != 1 or keys:
            raise SchemaError(f"{where}: along(...) names exactly one edge -- "
                              f"the line whose carrier this endpoint lies on")
        return PlacementValue("along",
                              form=Along(_name_arg(args[0], head=head,
                                                   where=where)),
                              source=text, evidence=evidence,
                              domain="derived")
    if head == "level":
        if len(args) != 1 or keys:
            raise SchemaError(f"{where}: level(...) names exactly one node")
        if axis != "v":
            raise SchemaError(f"{where}: level(...) means same height and is legal "
                              f"on v only, not {axis!r}")
        return PlacementValue("level",
                              form=LevelRef(_name_arg(args[0], head=head,
                                                      where=where)),
                              source=text, evidence=evidence,
                              domain="derived")
    if head in DOMAIN_HEADS:
        return _domain(head, expr, text=text, axis=axis, where=where,
                       landmarks=landmarks, evidence=evidence)
    if head == "ink_inset":
        if len(args) != 2 or keys:
            raise SchemaError(f"{where}: ink_inset(<left|right>, "
                              f"$classtables.<table> | dof(<feature>)) takes a "
                              f"frame limit and a reach (§3.6)")
        limit = _name_arg(args[0], head=head, where=where)
        if limit not in ("left", "right"):
            raise SchemaError(f"{where}: ink_inset(...) insets from 'left' or "
                              f"'right' -- the h-axis ink limits -- got {limit!r}")
        if axis != "h":
            raise SchemaError(f"{where}: ink_inset(...) is a horizontal inset and "
                              f"cannot be used on {axis!r}")
        if isinstance(args[1], Call) and args[1].head == DOF_HEAD:
            # a FREE reach: a freedom like any other, whose value the genome
            # carries (DESCRIPTION-SPEC §2)
            reach = parse_placement(_step_reference(args[1], where=where),
                                    axis=axis,
                                    where=f"{where}/{head}",
                                    landmarks=landmarks)
            if reach.kind != "tunable":
                raise SchemaError(
                    f"{where}: ink_inset(...)'s dof() reach must be a declared "
                    f"freedom (a `from:` binding on a FREE row), so that the "
                    f"genome carries its value; {reach.source!r} binds as "
                    f"{reach.kind!r}")
            return PlacementValue("ink_inset", form=InkInset(limit, "", reach),
                                  source=text, evidence=evidence,
                                  domain="ink")
        reference = _name_arg(args[1], head=head, where=where)
        if not reference.startswith("$classtables."):
            raise SchemaError(
                f"{where}: ink_inset(...) reads a CLASS table (a BANDED "
                f"reach: §6.4's table is the only door a banded value comes "
                f"through) or a dof() (a FREE reach); got {reference!r}")
        table = reference[len("$classtables."):]
        if not table or "." in table:
            raise SchemaError(f"{where}: malformed class-table reference "
                              f"{reference!r}")
        # `ink_inset` is the ink domain with an offset kept inside the
        # construct -- `ink(<limit> -/+ <reach>)` written in one word (§3.6).
        return PlacementValue("ink_inset", form=InkInset(limit, table),
                              source=text, evidence=evidence, domain="ink")
    if head == DOF_HEAD:
        if len(args) != 1 or keys:
            raise SchemaError(f"{where}: dof(<feature>) names the freedom and "
                              f"nothing else; where its value comes from is "
                              f"observations/bindings.yaml's")
        return _dof(_name_arg(args[0], head=head, where=where), text=text,
                    where=where, evidence=evidence)
    if head in REFERENCE_HEADS:
        return _reference(head, expr, text=text, where=where, evidence=evidence)
    if head == "tunable":
        if len(args) not in (1, 2):
            raise SchemaError(f"{where}: tunable(<name>) names the DOF and cites "
                              f"its admission; the neutral default lives on the "
                              f"ledger row that citation keys (§1.3)")
        unknown = sorted(set(keys) - {"evidence"})
        if unknown:
            raise SchemaError(f"{where}: tunable(...) has unknown argument(s) "
                              f"{unknown}")
        name = _name_arg(args[0], head=head, where=where)
        inline: tuple[Evidence, ...] = ()
        if "evidence" in keys:
            inline = parse_evidence(str(keys["evidence"]), where=f"{where}/evidence")
        tags = tuple(inline) + tuple(evidence)
        if len(args) == 2:
            # The migration window (§10): the two-argument form parses while
            # a neutral may still be written inline rather than on a row.
            default = args[1]
            if not isinstance(default, Number):
                raise SchemaError(f"{where}: tunable(...)'s default must be a "
                                  f"number, got {default}")
            return PlacementValue("tunable",
                                  form=Tunable(name, default.value, tags),
                                  source=text, evidence=tags)
        key = _admission_key(tags, where=where, name=name)
        row = join_row(key, head="tunable", kinds=("neutral",), where=where)
        assert row.value is not None
        origin = Origin(key=key, kind=row.kind, source=text)
        return PlacementValue("tunable",
                              form=Tunable(name, row.value, tags, origin),
                              source=text, evidence=tags, origin=origin)
    raise SchemaError(f"{where}: unknown v2 construct {head!r} in {text!r}")


def _domain(head: str, expr: "Call", *, text: str, axis: str, where: str,
            landmarks: frozenset[str], evidence: tuple[Evidence, ...]
            ) -> PlacementValue:
    """``ink(<value>)`` / ``axis(<value>)`` -- the two domain wrappers.

    One branch for both, because neither head carries semantics of its own: a
    wrapper says which of ARCHITECTURE §3.4's two readings the value it wraps
    is stated in, and nothing else.

    A wrapper over one of the domain-bearing SUGAR spellings is legal and
    re-stamps it: ``axis(cap_height)`` is *the skeleton passes through the cap
    line*.  A wrapper over a wrapper is not.

    ``axis(...)`` therefore returns the wrapped value **itself**, re-stamped
    with its domain: naming the centreline domain adds no mechanism, so an
    ``axis(dof(f))`` resolves through exactly the code path a bare ``dof(f)``
    does.  ``ink(...)`` keeps its own kind, because the ink domain DOES add
    a mechanism -- the value is a claim about the outline that §3.4/§3.5's pass
    solves, or, where the value is a frame limit, §4's inset.

    A domain may not wrap a domain: ``ink(axis(x))`` is not a reading, it is a
    contradiction, and ``ink(ink(x))`` is a typo.  A domain may not wrap a
    derivation either -- ``ink(on(stem))`` would state a coordinate's domain
    about a locus, and where the locus lands is stage 4.5's answer, not the
    author's.
    """
    args, keys = expr.positional, expr.keywords
    if len(args) != 1 or keys:
        raise SchemaError(f"{where}: {head}(...) wraps exactly one value")
    if isinstance(args[0], Call) and args[0].head in DOMAIN_HEADS:
        raise SchemaError(
            f"{where}: domain-over-domain -- {text!r} states two domains for "
            f"one coordinate; a value is in one reading or the other")
    inner = parse_placement(_step_reference(args[0], where=where), axis=axis,
                            where=f"{where}/{head}", landmarks=landmarks)
    if inner.domain == "derived":
        raise SchemaError(
            f"{where}: domain-over-derivation -- {head}({inner.source}) states "
            f"a domain about a LOCUS.  {inner.source} does not name a "
            f"coordinate; stage 4.5 finds the point, and where it lands is "
            f"what answers the domain question")
    if inner.domain == head:
        raise SchemaError(
            f"{where}: domain-longhand -- {text!r} restates the reading "
            f"{inner.source!r} already carries, and a wrapper that changes no "
            f"reading is noise.  Write {inner.source} (the frame's "
            f"limits and its centre have names, and one spelling per name is "
            f"the rule)")
    if head == "axis":
        return PlacementValue(kind=inner.kind, number=inner.number,
                              metric=inner.metric, ref=inner.ref, source=text,
                              form=inner.form,
                              evidence=tuple(evidence) + tuple(inner.evidence),
                              origin=inner.origin, domain="axis")
    return PlacementValue("ink", form=InkValue(inner), source=text,
                          evidence=evidence, domain="ink")


def _offset(expr: "Call", *, text: str, axis: str, where: str,
            landmarks: frozenset[str], evidence: tuple[Evidence, ...]
            ) -> PlacementValue:
    """``offset(<value>, toward: <frame-token>)``.

    Four of the construct's ten failure modes are decidable here, from the text
    alone: the direction must be a direction (``offset-toward-centre``), on this
    placement's own axis (``offset-toward-wrong-axis``); the displacement must
    be a *reference* and not a magnitude or a role parameter
    (``offset-value-not-a-reference``); and it may not nest
    (``offset-nested``).  The three that need the enclosing block --
    ``offset-without-symmetry``, ``offset-off-axis``,
    ``offset-on-a-frame-axis`` -- are static rules in
    :mod:`phene_type.schema.validate_constructs`, and the two that need the genome --
    ``offset-crosses-axis``, ``offset-leaves-frame`` -- fire at resolve.
    """
    args, keys = expr.positional, expr.keywords
    if len(args) != 1:
        raise SchemaError(f"{where}: offset(<value>, toward: <left|right|"
                          f"bottom|top>) takes exactly one displacement")
    unknown = sorted(set(keys) - {"toward"})
    if unknown:
        raise SchemaError(f"{where}: offset(...) has unknown argument(s) "
                          f"{unknown}")
    if "toward" not in keys:
        raise SchemaError(
            f"{where}: offset(...) must state 'toward:' -- the displacement is "
            f"from the symmetry's axis and the SIDE is what makes the "
            f"declaration a claim rather than a coordinate")
    toward = _name_arg(keys["toward"], head="offset", where=where)
    if toward == "centre":
        raise SchemaError(
            f"{where}: offset-toward-centre -- 'centre' names the anchor, not a "
            f"direction, and a direction of zero is not a direction")
    if toward not in TOWARD_SIGN:
        raise SchemaError(
            f"{where}: offset-toward-wrong-axis -- toward: takes a frame token "
            f"({sorted(TOWARD_SIGN)}), got {toward!r}")
    token_axis, _position = FRAME_TOKENS[toward]
    if axis != token_axis:
        raise SchemaError(
            f"{where}: offset-toward-wrong-axis -- toward: {toward} points "
            f"along the {token_axis!r} axis and cannot be used on {axis!r}")
    inner = parse_placement(_step_reference(args[0], where=where), axis=axis,
                            where=f"{where}/offset", landmarks=landmarks)
    if inner.kind == "offset":
        raise SchemaError(f"{where}: offset-nested -- offset(offset(...)) is "
                          f"not a displacement, it is a typo")
    if inner.kind == "param":
        raise SchemaError(
            f"{where}: offset-value-not-a-reference -- {inner.source} is a "
            f"genome-settable role parameter, and a registry quantity inside a "
            f"reflected value is the smuggling B1 closed for about:; the "
            f"displacement may be style, but it says so as a tunable")
    if inner.kind == "tunable":
        pass
    elif inner.kind == "number" and inner.origin is not None:
        pass                      # seed() / observed() / control(), joined
    else:
        raise SchemaError(
            f"{where}: offset-value-not-a-reference -- offset(...) displaces by "
            f"a NAMED quantity: tunable(...), seed(...), observed(...) or "
            f"control(...); {inner.source!r} is none of those (F10 forbids the "
            f"bare number anyway)")
    # A displacement FROM the enclosing symmetry's axis is a centreline
    # statement -- the axis domain, and the one construct whose domain is
    # visible in its own name.
    return PlacementValue("offset", form=Offset(inner, toward),
                          source=text,
                          evidence=tuple(evidence) + tuple(inner.evidence),
                          origin=inner.origin, domain="axis")


def _admission_key(tags: tuple[Evidence, ...], *, where: str, name: str) -> str:
    """The ledger key a neutral-less ``tunable(...)`` reads its neutral from.

    §1.3 item 1: the declaration carries its admission citation and the
    neutral is the row keyed by that citation -- ``free(<measure>)`` for a
    probed DOF, ``provisional(<measure-key>, "...")`` for one of the three
    counted unprobed doors (§1.5).
    """
    for tag in tags:
        if tag.kind in ("free", "provisional") and tag.measure:
            return tag.measure
    raise SchemaError(
        f"{where}: tunable({name}) states no neutral, so its admission "
        f"citation is what keys the ledger row carrying one; write "
        f"evidence: free(<measure>) or provisional(<measure>, \"...\") "
        f"")


def _reference(head: str, expr: "Call", *, text: str, where: str,
               evidence: tuple[Evidence, ...]) -> PlacementValue:
    """``observed(...)`` / ``control(...)`` / ``seed(...)`` -- §1.3 items 2-4."""
    from phene_type.model.evidence import Evidence as _Evidence   # local: cycle

    args, keys = expr.positional, expr.keywords
    if len(args) != 1:
        raise SchemaError(f"{where}: {head}(<key>) names exactly one ledger row")
    key = _name_arg(args[0], head=head, where=where)
    allowed = ("domain", "note") if head == "observed" else ()
    unknown = sorted(set(keys) - set(allowed))
    if unknown:
        raise SchemaError(f"{where}: {head}(...) has unknown argument(s) "
                          f"{unknown}; allowed are {sorted(allowed)}")
    kinds = MEASURED_KINDS if head == "observed" else (head,)
    row = join_row(key, head=head, kinds=kinds, where=where)
    if row.kind == "norm":
        # §1.4: the one GENOME-INDEXED kind.  The join has no
        # genome -- ``load_corpus`` takes none -- so what it inlines is the
        # row's columns, and the resolver reads the genome's ``class:`` where
        # it already reads a class table's (``registry.class_value``).  The
        # tag is value-free for the same reason: which number this citation
        # claims is not decided until a genome is in hand.
        if not row.columns:
            raise SchemaError(f"{where}: {head}({key}) is a norm row with no "
                              f"columns; a class-indexed value with no class "
                              f"is not a value (§1.2)")
        tags = tuple(evidence) + (
            _Evidence(kind="norm", measure=key,
                      domain=(str(keys["domain"]) if "domain" in keys else None),
                      note=(keys["note"].value if isinstance(keys.get("note"), Text)
                            else str(keys["note"]) if "note" in keys else None),
                      source=f"norm({key})", joined=True),)
        origin = Origin(key=key, kind=row.kind, source=text)
        return PlacementValue("norm",
                              form=NormColumns(key, dict(row.columns)),
                              source=text, evidence=tags, origin=origin)
    if row.value is None:
        raise SchemaError(f"{where}: {head}({key}) draws a scalar, but {key} "
                          f"carries none (§1.2)")
    tags = tuple(evidence)
    if head == "observed":
        # The domain claim is a property of the USE, so the citation --
        # domain, coincidence note and all -- lives here and F5 checks it here.
        domain = (str(keys["domain"]) if "domain" in keys else None)
        note = None
        if "note" in keys:
            item = keys["note"]
            note = item.value if isinstance(item, Text) else str(item)
        tags += (_Evidence(kind=row.kind, measure=key, value=row.value,
                           domain=domain, note=note,
                           source=f"{row.kind}({key})", joined=True),)
    origin = Origin(key=key, kind=row.kind, source=text)
    return PlacementValue("number", number=row.value, source=text,
                          evidence=tags, origin=origin)


def _dof(name: str, *, text: str, where: str,
         evidence: tuple[Evidence, ...]) -> PlacementValue:
    """``dof(<feature>)`` -- the corpus's one citation form.

    The corpus states that a freedom exists and what it is called.  Which
    ledger row carries its number, and how that number binds, is
    ``observations/bindings.yaml``'s to say -- so this function is a lookup and
    then **exactly** the code path a direct reference head takes, so that
    nothing downstream can tell the difference.

    The **subject** on the join stack is what makes a shared freedom work.  Two
    glyphs citing ``dof(mid_arm_reach)`` share one dial -- the genome key is
    the feature name -- and the binding gives each sharer its own row, so each
    keeps the neutral its own population row measured.
    """
    from phene_type.model.evidence import parse_evidence            # local: cycle
    from phene_type.schema.bindings import FORM_KINDS               # local: cycle

    context = active_ledger()
    if context is None:
        raise SchemaError(
            f"{where}: dof({name}) reads the binding table, which is loaded "
            f"with the corpus; parse this file through load_corpus")
    _ledger, subject, table = context
    binding = None if table is None else table.get(name)
    if binding is None:
        raise SchemaError(
            f"{where}: unbound-freedom -- dof({name}) names no entry of "
            f"{getattr(table, 'source', None) or 'observations/bindings.yaml'}. "
            f"A description may declare any freedom it likes; a freedom with "
            f"no binding has no value, and the corpus cannot supply one")
    key = binding.row_for(subject, where=where)
    table.record_use(name, subject)

    if binding.is_dof:
        # The declared DOF -- and a CORRECTED CONTROL, whose binding carries a
        # `correction:` saying that this genome's value for it differs from
        # the population's by something the
        # genome knows.  Both reach the same `tunables:` channel off the same
        # neutral; what differs is only which kind of row the neutral is, and
        # FORM_KINDS checks that.  The admission tag is rebuilt verbatim so F5
        # checks precisely the claim the citation makes.
        inline: tuple[Evidence, ...] = ()
        # A corrected control's ledger row is a CONTROL key, not a population
        # measure, so the admission must cite the population row the row's own
        # `derive:` reads -- otherwise §13.1 has no envelope to judge the dial
        # against and reports the feature unprobed.
        claim_key = key
        if binding.form == "control":
            claim_key = _derived_measure(_ledger, key) or key
        if binding.claim == "free":
            inline = parse_evidence(f"free({claim_key})",
                                    where=f"{where}/claim")
        elif binding.claim == "provisional":
            if not binding.note:
                raise SchemaError(
                    f"{where}: dof({name}) is admitted provisionally, so its "
                    f"binding says what the probe would settle -- write it in "
                    f"note: (§1.5)")
            inline = parse_evidence(
                'provisional(%s, "%s")' % (key, binding.note.replace('"', "'")),
                where=f"{where}/claim")
        tags = tuple(inline) + tuple(evidence)
        row = join_row(key, head=DOF_HEAD, kinds=FORM_KINDS[binding.form],
                       where=where)
        assert row.value is not None
        origin = Origin(key=key, kind=row.kind, source=text)
        return PlacementValue("tunable",
                              form=Tunable(name, row.value, tags, origin),
                              source=text, evidence=tags, origin=origin)

    row = join_row(key, head=DOF_HEAD, kinds=FORM_KINDS[binding.form],
                   where=where)
    value = _bound_value(row, key, text=text, where=where, evidence=evidence,
                         claims_use=(binding.form == "measured"),
                         domain=binding.domain, note=binding.note)
    if (binding.form == "measured" and binding.correction is not None
            and isinstance(value.form, NormColumns)):
        # a class-indexed row a genome may hold off its column: the dial is
        # the feature's own name, as every other genome dial's is
        value = replace(value, form=replace(value.form, dial=name))
    return value


def _derived_measure(ledger, key: str) -> str | None:
    """The population measure a control row's ``derive:`` reads, if just one.

    ``derive: row(<m>)`` gives ``<m>``, and so does any arithmetic over ONE
    ``row()`` -- a DOMAIN STEP, which is what a control most often is: the
    population states a width ratio and the node wants a body fraction.
    Anything with more than one ``row()`` in it gives ``None``, because a dial
    judged against one of several rows would be judged against a range that is
    not its own.

    This deliberately looks through the expression rather than requiring the
    bare form.  A derived control whose ``derive:`` takes a step over its
    single row would otherwise read *unprobed* -- §13.1 would have no envelope
    for it, and every delta on it would be an unmarked excursion.  Naming the
    measure lets :func:`phene_type.schema.envelopes.envelope_of` push the
    row's ``[min, max]`` through the same expression, so the dial is judged
    in its OWN domain rather than not at all.
    """
    from phene_type.model.expr import (
        Attr as _Attr, Binary as _Binary, Call as _Call, Name as _Name,
        Number as _Number, Unary as _Unary, parse_arith)

    row = None if ledger is None else ledger.get(key)
    text = getattr(row, "derive", None)
    if not text:
        return None
    try:
        node = parse_arith(text, where=f"observed.yaml/{key}/derive")
    except Exception:                                         # noqa: BLE001
        return None

    found: list[str] = []

    def walk(item) -> bool:
        """False as soon as the expression holds something not pushable."""
        if isinstance(item, _Number):
            return True
        if isinstance(item, _Unary):
            return walk(item.operand)
        if isinstance(item, _Binary):
            return walk(item.left) and walk(item.right)
        if isinstance(item, _Call) and item.head == "row" \
                and len(item.positional) == 1 \
                and isinstance(item.positional[0], _Name):
            found.append(item.positional[0].text)
            return True
        # ``.class(<style>)`` reads one column rather than the row, so its
        # band is not the row's band; it keeps the old answer, which is None.
        if isinstance(item, _Attr):
            return False
        return False

    if not walk(node) or len(found) != 1:
        return None
    return found[0]


def _bound_value(row: Observation, key: str, *, text: str, where: str,
                 evidence: tuple[Evidence, ...], claims_use: bool,
                 domain: str | None, note: str | None) -> PlacementValue:
    """The value a joined row inlines -- the second half of ``_reference``.

    Shared by the reference heads and by ``dof(...)`` so that the two cannot
    drift: a spelling that built a *different* ``PlacementValue`` would move
    ink.
    """
    from phene_type.model.evidence import Evidence as _Evidence     # local: cycle

    if row.kind == "norm":
        if not row.columns:
            raise SchemaError(f"{where}: {key} is a norm row with no columns; "
                              f"a class-indexed value with no class is not a "
                              f"value (§1.2)")
        tags = tuple(evidence) + (
            _Evidence(kind="norm", measure=key, domain=domain, note=note,
                      source=f"norm({key})", joined=True),)
        return PlacementValue("norm", form=NormColumns(key, dict(row.columns)),
                              source=text, evidence=tags,
                              origin=Origin(key=key, kind=row.kind, source=text))
    if row.value is None:
        raise SchemaError(f"{where}: {key} draws a scalar, but carries none "
                          f"(§1.2)")
    tags = tuple(evidence)
    if claims_use:
        # The domain claim is a property of the USE.  It rides the binding,
        # and F5 checks it at the use either way.
        tags += (_Evidence(kind=row.kind, measure=key, value=row.value,
                           domain=domain, note=note,
                           source=f"{row.kind}({key})", joined=True),)
    return PlacementValue("number", number=row.value, source=text,
                          evidence=tags,
                          origin=Origin(key=key, kind=row.kind, source=text))


def _step_reference(expr: object, *, where: str) -> object:
    """A construct argument, handed back in the shape parse_placement wants."""
    if isinstance(expr, Number):
        return expr.value
    if isinstance(expr, Name):
        return expr.text
    if isinstance(expr, Call):
        return str(expr)
    if isinstance(expr, MapExpr):
        # `axis({ref: descender, times: dof(d)})` -- a scaled metric ref is
        # a MAP where every other placement value is a scalar.  The map's own
        # leaves go back through this function, so the wrapper adds no
        # grammar: `_scaled_ref` receives an ordinary dict.
        return {key: _step_reference(item, where=f"{where}/{key}")
                for key, item in expr.items.items()}
    raise SchemaError(f"{where}: {expr} is not a placement value")


def resolve_placement(
    value: PlacementValue,
    *,
    axis: str,
    frame: FrameMap,
    params: Mapping[str, Mapping[str, float | str]],
    where: str,
) -> float:
    """Resolve a placement to a description-frame number (not font units).

    Metric references become the ``v`` at which that metric line sits.  The
    caller converts to font units with :class:`~phene_type.model.frames.FrameMap`.

    A v2 construct whose migration batch has not landed raises
    :class:`UnimplementedConstruct` naming that batch: a half-resolved
    construct would be worse than an error.  The **derived** kinds (§3.1's
    ``on`` / ``solve`` / ``level``) never resolve here at all -- their value is
    produced by the resolver's constraint pass, which writes the answer into
    the anchor table directly -- so reaching this function with one is an
    engine bug, and says so.
    """
    if value.kind in DERIVED_KINDS:
        raise ResolveError(f"{where}: {value.source or value.kind} is a derived "
                           f"placement and is produced by the constraint pass "
                           f"(§3.1), never resolved in place")
    if value.kind == "centre":
        assert value.number is not None
        return value.number            # §2.2: the named structural centre
    if value.kind in V2_BATCH:
        raise UnimplementedConstruct(value.source or value.kind,
                                     V2_BATCH[value.kind], where)
    if value.kind == "number":
        assert value.number is not None
        return value.number
    if value.kind == "metric":
        assert value.metric is not None
        if axis != "v":
            raise SchemaError(f"{where}: metric reference on axis {axis!r}")
        return frame.v_of_metric(value.metric)
    assert value.ref is not None
    role, param = value.ref.role, value.ref.param
    if role not in params or param not in params[role]:
        raise SchemaError(f"{where}: unknown parameter {value.ref}")
    resolved = params[role][param]
    if not isinstance(resolved, (int, float)) or isinstance(resolved, bool):
        raise SchemaError(f"{where}: parameter {value.ref} is enum-valued "
                          f"({resolved!r}) and cannot be used as a placement")
    return float(resolved)


def frame_limit(axis: str, description_value: float, *, is_metric: bool = False,
                tolerance: float = 1e-9) -> FrameLimit | None:
    """The frame limit a resolved description-frame value sits on, if any.

    ``v`` = 0 is the baseline limit (ink bottom), ``v`` = 1 the frame top,
    ``h`` = 0 the left ink extreme and ``h`` = 1 the right.  A symbolic metric
    reference (``is_metric``) always names an ink limit: ``descender`` and
    ``baseline`` are bottom limits, ``x_height``/``cap_height``/``ascender`` top
    ones.  Everything else is a literal centerline position and reports
    ``None`` (DESCRIPTION-SPEC §2).

    A ``$role.param`` that happens to resolve to exactly 0 or 1 is treated as
    a limit, like the equivalent literal: the frame is ink-referenced, so the
    meaning is a property of the value, not of how it was written.
    """
    if axis not in ("h", "v"):
        return None
    if is_metric:
        if axis != "v":
            return None
        return FrameLimit("v", -1 if description_value <= tolerance else +1)
    if abs(description_value) <= tolerance:
        return FrameLimit(axis, -1)
    if abs(description_value - 1.0) <= tolerance:
        return FrameLimit(axis, +1)
    return None
