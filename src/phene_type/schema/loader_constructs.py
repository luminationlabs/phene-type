"""Loaders for the v2 block constructs (§§3-6).

Split out of :mod:`phene_type.schema.loader` so the v1 reader stays readable;
the strictness rules are the same three (unknown key, duplicate key, missing
required field, all errors) and the helpers come from the v1 loader.

Surface-syntax rule, fixed here because the design document leaves it
implicit: a construct with an argument list is a **string scalar** parsed by
:mod:`phene_type.model.expr`, quoted where YAML would otherwise choke on ``,``
or ``": "``.  Blocks are ordinary YAML mappings.
"""

from __future__ import annotations

import math
import re
from typing import Any, Mapping, Sequence

from phene_type.model.constructs import (
    Assert,
    Construction,
    Device,
    DeviceUse,
    Landmark,
    Override,
    RELATION_KINDS,
    Relation,
    SAME_TRANSFORMS,
    SHARE_MODES,
    STRENGTHS,
    MEETS_PLACED,
    MEETS_SEATS,
    Meets,
    MeetsBand,
    Same,
    Stack,
    Symmetry,
    SymmetryOverride,
    TRANSFORMS,
    TURN_CENTRES,
    Taper,
)
from phene_type.model.errors import SchemaError
from phene_type.model.evidence import Evidence, parse_evidence
from phene_type.model.placement import (
    METRIC_NAMES,
    RESERVED_NAMES,
    parse_placement,
)
from phene_type.model.placement_constructs import Angle, Camber, Tunable

__all__ = [
    "load_angle",
    "load_asserts",
    "load_camber",
    "load_construction",
    "load_devices",
    "load_landmarks",
    "load_placement_map",
    "load_relations",
    "load_meets",
    "load_meets_blocks",
    "load_same",
    "load_stack",
    "load_symmetry",
    "load_taper",
    "load_uses",
]


# ---------------------------------------------------------------------------
# shared helpers (kept local to avoid importing the v1 loader, which imports us)
# ---------------------------------------------------------------------------

def _mapping(value: object, where: str) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise SchemaError(f"{where}: expected a mapping, got {type(value).__name__}")
    for key in value:
        if not isinstance(key, str):
            raise SchemaError(f"{where}: mapping keys must be strings, got {key!r}")
    return value


def _sequence(value: object, where: str) -> Sequence[Any]:
    if not isinstance(value, list):
        raise SchemaError(f"{where}: expected a list, got {type(value).__name__}")
    return value


def _keys(data: Mapping[str, Any], *, allowed: Sequence[str],
          required: Sequence[str] = (), where: str) -> None:
    unknown = sorted(set(data) - set(allowed))
    if unknown:
        raise SchemaError(f"{where}: unknown key(s) {unknown}; allowed keys are "
                          f"{sorted(allowed)}")
    missing = sorted(set(required) - set(data))
    if missing:
        raise SchemaError(f"{where}: missing required key(s) {missing}")


def _string(value: object, where: str) -> str:
    if not isinstance(value, str):
        raise SchemaError(f"{where}: expected a string, got {value!r}")
    return value


def _number(value: object, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SchemaError(f"{where}: expected a number, got {value!r}")
    return float(value)


def _ratio(value: object, *, where: str
           ) -> tuple[float, object | None, tuple[Evidence, ...]]:
    """A relation's or a ``same:``'s scalar -- a number, or a ledger reference.

    A v2 relation carried its number; a v2.1 relation
    declares existence, participants, domain and solve target, and the value
    is a ledger reference whose per-use ``domain:``/``note:`` claim stays at
    the site.  The citation the reference carries IS the construct's
    evidence, so a referenced value needs no sibling tag.
    """
    if isinstance(value, str):
        parsed = parse_placement(value, axis="tangent", where=where)
        if parsed.kind != "number" or parsed.number is None:
            raise SchemaError(f"{where}: expected a number or a ledger "
                              f"reference, got {value!r}")
        return parsed.number, parsed.origin, tuple(parsed.evidence)
    return _number(value, where), None, ()


def _enum(value: object, options: Sequence[str], where: str) -> str:
    if not isinstance(value, str) or value not in options:
        raise SchemaError(f"{where}: expected one of {list(options)}, got {value!r}")
    return value


def _evidence(body: Mapping[str, Any], where: str) -> tuple[Evidence, ...]:
    if "evidence" not in body:
        return ()
    return parse_evidence(body["evidence"], where=f"{where}/evidence")


def load_placement_map(body: Mapping[str, Any], *, where: str,
                       landmarks: frozenset[str],
                       axes: Sequence[str] = ("h", "v"),
                       required: Sequence[str] = (),
                       coordinate: bool = True) -> dict[str, Any]:
    """Parse a ``{h: ..., v: ..., evidence: ...}`` block into placements.

    The ``evidence:`` sibling is distributed per axis (§2.1): a map keyed by
    the axes is the per-axis form, anything else covers every axis present.

    ``coordinate`` is the domain gate: an ``h``/``v`` that names a POSITION must
    say which domain it is stated in, and one that names a QUANTITY -- a
    tittle's clear space, a bowl's attachment band -- must not, because a
    distance has no domain to be in.  The default is the position reading,
    since every block but those two is one.
    """
    from phene_type.model.evidence import parse_evidence_field
    from phene_type.model.placement import require_domain

    _keys(body, allowed=tuple(axes) + ("evidence",), required=required, where=where)
    present = tuple(axis for axis in axes if axis in body)
    tags: Mapping[str, tuple[Evidence, ...]] = {}
    if "evidence" in body:
        tags = parse_evidence_field(body["evidence"], axes=present,
                                    where=f"{where}/evidence")
    out: dict[str, Any] = {}
    for axis in present:
        value = parse_placement(body[axis], axis=axis, where=f"{where}/{axis}",
                                landmarks=landmarks,
                                evidence=tuple(tags.get(axis, ())))
        if coordinate and axis in ("h", "v"):
            value = require_domain(value, where=f"{where}/{axis}")
        out[axis] = value
    return out


# ---------------------------------------------------------------------------
# §4.5 landmarks
# ---------------------------------------------------------------------------

def load_landmarks(data: object, *, where: str) -> dict[str, Landmark]:
    """``landmarks:`` -- glyph-local named coordinates (§4.5).

    A landmark's own value may not reference another landmark: the block is a
    flat symbol table, not a dependency graph, and one glyph's shared fact is
    exactly one value.
    """
    body = _mapping(data, where)
    out: dict[str, Landmark] = {}
    for name, entry in body.items():
        entry_where = f"{where}/{name}"
        if name in RESERVED_NAMES:
            raise SchemaError(f"{entry_where}: {name!r} already names a placement "
                              f"value and cannot be a landmark")
        entry_body = _mapping(entry, entry_where)
        placements = load_placement_map(entry_body, where=entry_where,
                                        landmarks=frozenset())
        if len(placements) != 1:
            raise SchemaError(f"{entry_where}: a landmark is a named *single-axis* "
                              f"coordinate; declare exactly one of h/v, got "
                              f"{sorted(placements) or 'none'}")
        axis, value = next(iter(placements.items()))
        out[name] = Landmark(name=name, axis=axis, value=value,
                             evidence=tuple(value.evidence))
    return out


# ---------------------------------------------------------------------------
# §3.2 angle
# ---------------------------------------------------------------------------

def load_camber(value: object, *, where: str) -> Camber:
    """``camber:`` on a ``form: line`` edge -- a signed chord-deviation ratio.

    Accepts a number, a ``tunable(<feature>, <neutral>)`` string, or the
    mapping form ``{ratio: ..., evidence: ...}`` that lets the §2.9 gate ride
    as a sibling.  Symmetric with :func:`load_angle`, deliberately: the two are
    the same kind of statement about a line -- where it points, and how far it
    leaves its own chord.
    """
    if isinstance(value, dict):
        _keys(value, allowed=("ratio", "evidence"), required=("ratio",),
              where=where)
        inner = load_camber(value["ratio"], where=f"{where}/ratio")
        return Camber(ratio=inner.ratio, tunable=inner.tunable,
                   evidence=tuple(inner.evidence) + _evidence(value, where),
                   source=inner.source, origin=inner.origin)
    if isinstance(value, bool):
        raise SchemaError(f"{where}: bow must be a number or tunable(...), "
                          f"not a boolean")
    if isinstance(value, (int, float)):
        return Camber(ratio=float(value), source=repr(value))
    text = _string(value, where).strip()
    parsed = parse_placement(text, axis="tangent", where=where)
    if parsed.kind == "tunable":
        tunable = parsed.form
        assert isinstance(tunable, Tunable)
        return Camber(ratio=float(tunable.default), tunable=tunable,
                   evidence=tuple(parsed.evidence), source=text)
    if parsed.kind == "number" and parsed.origin is not None:
        # ``observed(...)`` / ``control(...)`` / ``seed(...)``, the joined
        # ledger forms, taken here exactly as ``load_taper`` takes them: a bow
        # whose amount is a CONTROL is the honest form for a curvature the
        # population measures in the ink domain, where the centreline
        # deviation is the ink reach less a stroke width.  A bare number is
        # admitted and F10 refuses it.
        assert parsed.number is not None
        return Camber(ratio=float(parsed.number), evidence=tuple(parsed.evidence),
                   source=text, origin=parsed.origin)
    raise SchemaError(f"{where}: bow must be a chord-deviation ratio, "
                      f"tunable(<name>, <ratio>) or a ledger reference "
                      f"(observed/control/seed), got {text!r}")


def load_angle(value: object, *, where: str) -> Angle:
    """``angle:`` on a ``form: line`` edge -- a centreline direction (§3.2)."""
    if isinstance(value, dict):
        _keys(value, allowed=("degrees", "evidence"), required=("degrees",),
              where=where)
        inner = load_angle(value["degrees"], where=f"{where}/degrees")
        return Angle(kind=inner.kind, degrees=inner.degrees, tunable=inner.tunable,
                     evidence=tuple(inner.evidence) + _evidence(value, where),
                     source=inner.source)
    if isinstance(value, bool):
        raise SchemaError(f"{where}: angle must be horizontal, vertical, a number "
                          f"of degrees or tunable(...), not a boolean")
    if isinstance(value, (int, float)):
        return Angle(kind="degrees", degrees=float(value), source=repr(value))
    text = _string(value, where).strip()
    if text in ("horizontal", "vertical"):
        return Angle(kind=text, source=text)
    parsed = parse_placement(text, axis="tangent", where=where)
    if parsed.kind == "tunable":
        tunable = parsed.form
        assert isinstance(tunable, Tunable)
        return Angle(kind="tunable", degrees=tunable.default, tunable=tunable,
                     evidence=tuple(parsed.evidence), source=text)
    raise SchemaError(f"{where}: angle must be horizontal, vertical, a number of "
                      f"degrees or tunable(<name>, <degrees>), got {text!r}")




# ---------------------------------------------------------------------------
# §4.2 symmetry
# ---------------------------------------------------------------------------

def load_symmetry(data: object, *, where: str, landmarks: frozenset[str]) -> Symmetry:
    """``symmetry:`` -- the within-glyph generator (§4.2)."""
    body = _mapping(data, where)
    _keys(body, allowed=("kind", "about", "axis", "maps", "generates", "overrides",
                         "evidence"),
          required=("kind",), where=where)
    kind = _enum(body["kind"], ("mirror", "point"), f"{where}/kind")
    if kind == "point":
        if "about" not in body or "axis" in body:
            raise SchemaError(f"{where}: a point symmetry takes 'about:' (both "
                              f"axes of the centre), never 'axis:'")
        about = load_placement_map(_mapping(body["about"], f"{where}/about"),
                                   where=f"{where}/about", landmarks=landmarks,
                                   required=("h", "v"))
    else:
        if "axis" not in body or "about" in body:
            raise SchemaError(f"{where}: a mirror symmetry takes 'axis:' (the one "
                              f"axis it reflects across), never 'about:'")
        about = load_placement_map(_mapping(body["axis"], f"{where}/axis"),
                                   where=f"{where}/axis", landmarks=landmarks)
        if len(about) != 1:
            raise SchemaError(f"{where}/axis: a mirror reflects across exactly one "
                              f"axis, got {sorted(about)}")
    maps = {k: _string(v, f"{where}/maps/{k}")
            for k, v in _mapping(body.get("maps", {}), f"{where}/maps").items()}
    generates = {k: _string(v, f"{where}/generates/{k}") for k, v in
                 _mapping(body.get("generates", {}), f"{where}/generates").items()}
    overrides = []
    for target, entry in _mapping(body.get("overrides", {}),
                                  f"{where}/overrides").items():
        entry_where = f"{where}/overrides/{target}"
        entry_body = _mapping(entry, entry_where)
        placement = load_placement_map(entry_body, where=entry_where,
                                       landmarks=landmarks)
        evidence = _evidence(entry_body, entry_where)
        if not evidence:
            evidence = tuple(tag for value in placement.values()
                             for tag in value.evidence)
        overrides.append(SymmetryOverride(target=target, placement=placement,
                                          evidence=evidence))
    return Symmetry(kind=kind, about=about, maps=maps, generates=generates,
                    overrides=tuple(overrides), evidence=_evidence(body, where))


# ---------------------------------------------------------------------------
# §4.1 relations
# ---------------------------------------------------------------------------

def load_relations(data: object, *, where: str, landmarks: frozenset[str]
                   ) -> tuple[Relation, ...]:
    """``relations:`` -- the two closed relation kinds (§4.1)."""
    out: list[Relation] = []
    for index, entry in enumerate(_sequence(data, where)):
        entry_where = f"{where}[{index}]"
        body = _mapping(entry, entry_where)
        _keys(body, allowed=("kind", "of", "to", "value", "v", "domain", "evidence"),
              required=("kind", "of"), where=entry_where)
        kind = _enum(body["kind"], RELATION_KINDS, f"{entry_where}/kind")
        # §4: a ledger reference carries its own citation, so the sibling
        # ``evidence:`` is required only where the value is still a literal.
        cites = isinstance(body.get("value"), str)
        if kind == "width-ratio":
            _keys(body, allowed=("kind", "of", "to", "value", "domain", "evidence"),
                  required=("kind", "of", "to", "value")
                           + (() if cites else ("evidence",)),
                  where=entry_where)
        else:
            _keys(body, allowed=("kind", "of", "v", "domain", "evidence"),
                  required=("kind", "of", "v", "evidence"), where=entry_where)
        value = value_origin = None
        cited: tuple[Evidence, ...] = ()
        if "value" in body:
            value, value_origin, cited = _ratio(body["value"],
                                                where=f"{entry_where}/value")
        out.append(Relation(
            kind=kind,
            of=_string(body["of"], f"{entry_where}/of"),
            to=_string(body["to"], f"{entry_where}/to") if "to" in body else None,
            value=value, value_origin=value_origin,
            v=parse_placement(body["v"], axis="v", where=f"{entry_where}/v",
                              landmarks=landmarks) if "v" in body else None,
            domain=_string(body["domain"], f"{entry_where}/domain")
            if "domain" in body else None,
            evidence=_evidence(body, entry_where) + cited,
        ))
    return tuple(out)


# ---------------------------------------------------------------------------
# §4.3 same
# ---------------------------------------------------------------------------

def load_same(data: object, *, where: str) -> Same:
    """``same:`` -- this edge is that edge, transformed (§4.3)."""
    body = _mapping(data, where)
    _keys(body, allowed=("as", "transform", "anchor", "ratio"),
          required=("as", "transform"), where=where)
    ratio_value = ratio_domain = ratio_origin = None
    ratio_evidence: tuple[Evidence, ...] = ()
    if "ratio" in body:
        ratio = _mapping(body["ratio"], f"{where}/ratio")
        _keys(ratio, allowed=("value", "domain", "evidence"),
              required=("value",) + (() if isinstance(ratio.get("value"), str)
                                     else ("evidence",)),
              where=f"{where}/ratio")
        ratio_value, ratio_origin, cited = _ratio(ratio["value"],
                                                  where=f"{where}/ratio/value")
        ratio_domain = (_string(ratio["domain"], f"{where}/ratio/domain")
                        if "domain" in ratio else None)
        ratio_evidence = _evidence(ratio, f"{where}/ratio") + cited
    return Same(
        as_edge=_string(body["as"], f"{where}/as"),
        transform=_enum(body["transform"], SAME_TRANSFORMS, f"{where}/transform"),
        anchor=(_string(body["anchor"], f"{where}/anchor") if "anchor" in body
                else None),
        ratio_value=ratio_value, ratio_domain=ratio_domain,
        ratio_evidence=ratio_evidence, ratio_origin=ratio_origin,
    )


# ---------------------------------------------------------------------------
# §5.1 construction
# ---------------------------------------------------------------------------

def _load_overrides(data: object, *, where: str, landmarks: frozenset[str]
                    ) -> dict[str, Override]:
    out: dict[str, Override] = {}
    for target, entry in _mapping(data, where).items():
        entry_where = f"{where}/{target}"
        body = _mapping(entry, entry_where)
        identity = None
        if "identity" in body:
            body = {k: v for k, v in body.items() if k != "identity"}
            identity = _string(_mapping(entry, entry_where)["identity"],
                               f"{entry_where}/identity")
        placement = load_placement_map(body, where=entry_where, landmarks=landmarks)
        evidence = _evidence(body, entry_where)
        if not evidence:
            evidence = tuple(tag for value in placement.values()
                             for tag in value.evidence)
        if identity is not None and evidence:
            raise SchemaError(
                f"{entry_where}: identity-and-evidence -- one warrant per "
                f"statement; an override cites the structural layer OR carries "
                f"an evidence tag, never both (§4.6)")
        out[target] = Override(target=target, placement=placement,
                               evidence=evidence, identity=identity)
    return out


def _alternates(body: Mapping[str, Any], *, where: str) -> tuple[str, ...]:
    """``alternates:`` -- other transforms of the same source that also yield
    this letter (§14.2).

    Each is a member of the closed set, may not repeat the neutral, and is
    validated exactly as the neutral is.  Where a letter admits no alternate
    the key is absent, and no genome preference can touch it: b -> d has only
    a mirror-h, nine <- six only a rotate180, and a preference that could
    change *which letter* results would be the b-rotated-is-q hazard again.
    """
    neutral = body.get("transform")
    out: list[str] = []
    for index, item in enumerate(_sequence(body.get("alternates", []),
                                           f"{where}/alternates")):
        at = f"{where}/alternates[{index}]"
        name = _enum(item, TRANSFORMS, at)
        if name == neutral:
            raise SchemaError(f"{at}: {name!r} is this construction's neutral "
                              f"transform; an alternate is ANOTHER transform "
                              f"of the same source that also yields this "
                              f"letter (§14.2)")
        if name in out:
            raise SchemaError(f"{at}: {name!r} is listed twice")
        out.append(name)
    return tuple(out)


def _turn_centre(body: Mapping[str, Any], *, where: str) -> str:
    """``about: {frame | extent}`` -- ``turn-about-unknown-word`` by name."""
    if "about" not in body:
        return "frame"
    value = body["about"]
    text = _string(value, f"{where}/about").strip()
    if text not in TURN_CENTRES:
        raise SchemaError(
            f"{where}/about: turn-about-unknown-word -- a turn's centre is "
            f"{' or '.join(repr(word) for word in TURN_CENTRES)}, got "
            f"{text!r}.  'frame' reflects a coordinate to '1 - it' in frame "
            f"units (the shipped behaviour); 'extent' reflects about the "
            f"midpoint of the SOURCE alternate's own resolved centreline extent "
            f"on that axis.  An arbitrary placement is refused because the "
            f"symmetry centre is structural (§3.3 (C))")
    return text


def load_construction(data: object, *, where: str) -> Construction:
    """``construction:`` -- whole-glyph derivation by reference (§5.1)."""
    body = _mapping(data, where)
    _keys(body, allowed=("from", "transform", "strength", "alternates",
                         "about", "evidence", "overrides", "rename"),
          required=("from", "transform", "strength"), where=where)
    source = _string(body["from"], f"{where}/from")
    if source.count("/") != 1 or not all(part for part in source.split("/")):
        raise SchemaError(f"{where}/from: a construction names <letter>/<alternate> "
                          f"-- a derivation is from a *form*, not from whatever a "
                          f"genome selects; got {source!r}")
    letter, alternate = source.split("/")
    return Construction(
        from_letter=letter,
        from_alternate=alternate,
        transform=_enum(body["transform"], TRANSFORMS, f"{where}/transform"),
        strength=_enum(body["strength"], STRENGTHS, f"{where}/strength"),
        alternates=_alternates(body, where=where),
        # The turn's CENTRE, closed at two words and DEFAULTING to the
        # frame-centre reading, so a construction that states none is
        # unaffected.  The error names the finding
        # (``turn-about-unknown-word``) rather than only the enum.
        about=_turn_centre(body, where=where),
        evidence=_evidence(body, where),
        overrides=_load_overrides(body.get("overrides", {}),
                                  where=f"{where}/overrides",
                                  landmarks=frozenset()),
        rename={k: _string(v, f"{where}/rename/{k}") for k, v in
                _mapping(body.get("rename", {}), f"{where}/rename").items()},
    )


# ---------------------------------------------------------------------------
# §5.2 devices
# ---------------------------------------------------------------------------

def load_stack(data: object, *, where: str, landmarks: frozenset[str]) -> Stack:
    """``stack:`` -- the tittle's clear space and height (§6.4)."""
    body = _mapping(data, where)
    _keys(body, allowed=("over", "gap", "size", "axis", "evidence"),
          required=("over", "gap", "size", "axis"), where=where)
    over = _string(body["over"], f"{where}/over")
    if over not in METRIC_NAMES:
        raise SchemaError(f"{where}/over: the clear space is measured from a "
                          f"metric line, got {over!r}; allowed are "
                          f"{list(METRIC_NAMES)}")
    # A clear space and a height are DISTANCES, not coordinates, so
    # they state no domain -- the addition that turns them into one is
    # internal to the construct (§6.4).
    values = load_placement_map(
        {"v": body["gap"]}, where=f"{where}/gap", landmarks=landmarks,
        axes=("v",), required=("v",), coordinate=False)
    sizes = load_placement_map(
        {"v": body["size"]}, where=f"{where}/size", landmarks=landmarks,
        axes=("v",), required=("v",), coordinate=False)
    axes = load_placement_map(
        {"h": body["axis"]}, where=f"{where}/axis", landmarks=landmarks,
        axes=("h",), required=("h",))
    return Stack(over=over, gap=values["v"], size=sizes["v"], axis=axes["h"],
                 evidence=_evidence(body, where))


#: v2.3 §2.3 -- the two forms ``springs: by:`` admits.  Anything else is
#: refused by name so the field cannot quietly become a door for magnitudes.
_TANGENT_WORD = "tangent"


def _load_departure_by(value: object, *, where: str, field: str,
                       words: tuple[str, ...]) -> str:
    """``by:`` -- one of ``words``, or a ``$role.param`` reference (§2.3).

    A bare number and a ``tunable(...)`` are refused by name.  F10 forbids the
    first anyway; the refusals are written out so the field cannot become the
    door a magnitude walks through, and so the reason is in the error rather
    than in a document.
    """
    if isinstance(value, bool) or isinstance(value, (int, float)):
        raise SchemaError(
            f"{where}: a departure angle is a HOUSE quantity many glyphs "
            f"share, so it is named in the registry and never written here; "
            f"got the magnitude {value!r} "
            f"({field}-by-a-magnitude)")
    text = _string(value, where).strip()
    if text in words:
        return text
    if text.startswith("tunable(") or text.startswith("'tunable("):
        raise SchemaError(
            f"{where}: a departure angle may not be a per-glyph tunable -- two "
            f"glyphs drawing the same joint would be free to disagree with "
            f"nothing saying that they do; use a $role.param "
            f"({field}-by-a-tunable)")
    if not text.startswith("$"):
        raise SchemaError(
            f"{where}: expected {' or '.join(repr(w) for w in words)} or a "
            f"registry reference $<role>.<param>, got {text!r}")
    body = text[1:]
    if body.count(".") != 1 or not all(part for part in body.split(".")):
        raise SchemaError(
            f"{where}: a registry reference is $<role>.<param>, got {text!r}")
    return text


#: ``at: band(<host>, inset: <dof>)`` -- the band form of ``meets: at:``.
_BAND_FORM = re.compile(r"^band\(\s*([A-Za-z0-9_.]+)\s*,\s*inset:\s*(.+?)\s*\)$",
                        re.DOTALL)


def _load_meets_at(value: object, *, where: str, landmarks: frozenset[str]
                   ) -> tuple[str | None, MeetsBand | None]:
    """``at:`` -- a node id, or ``band(<host>, inset: <dof>)``.

    Two forms and no third.  A locus form -- ``on(<host>, near: {...})`` --
    is deliberately absent: every locus a node takes on a host is a NAMED node
    (``Q.root``, ``six.joint``, ``g.link.top``), named because the host lists
    it in ``through:`` and a counter's ``bounds`` walk it, and a locus form
    has no name to give a node it generates.  The band form gets away with
    generating two because it names them by rule (``<edge>.top`` /
    ``<edge>.foot``) and nothing else refers to them.
    """
    text = _string(value, where).strip()
    match = _BAND_FORM.match(text)
    if match is None:
        if text.startswith("band("):
            raise SchemaError(
                f"{where}: the band form of at: is "
                f"band(<host edge>, inset: <placement>), got {text!r} "
                f"(meets-at-malformed-band)")
        if text.startswith("on("):
            raise SchemaError(
                f"{where}: at: names a NODE or a band(...); a locus on the "
                f"host is written on the node itself, because the node has a "
                f"name the host's through: list and the counters use "
                f"(meets-at-is-not-a-locus)")
        return text, None
    host = match.group(1)
    written = match.group(2)
    # `at:` is one scalar, so the inset arrives as TEXT even where it is a bare
    # number; hand `parse_placement` the number it would have got from a
    # mapping-valued key, so a band means the same thing in either spelling.
    try:
        argument: object = float(written)
    except ValueError:
        argument = written
    inset = parse_placement(argument, axis="v",
                            where=f"{where}/inset", landmarks=landmarks)
    return None, MeetsBand(host=host, inset=inset)


def load_meets_blocks(data: object, *, where: str, landmarks: frozenset[str]
                      ) -> tuple[Meets, ...]:
    """``meets:`` on an edge -- one block per END, keyed by ``at:``.

    A mapping is one block, which is what every corpus file but g's ``link``
    writes.  A sequence is the case a single block cannot express: an edge
    that meets a host at BOTH ends.

    Two refusals, and each names itself:

    * ``meets-blocks-not-keyed`` -- two blocks naming the same ``at:``.  A
      block is one END's statement; two statements about one end is the
      duplication this form exists to remove, and a band block (which names no
      node at all) may not share the list with anything.
    * ``meets-blocks-empty`` -- an empty sequence.  "This member states no
      meeting" is written by omitting the key, not by writing nothing under
      it.
    """
    if isinstance(data, (list, tuple)):
        if not data:
            raise SchemaError(
                f"{where}: meets: is a block per END; a member that states no "
                f"meeting omits the key rather than writing an empty list "
                f"(meets-blocks-empty)")
        blocks = tuple(load_meets(item, where=f"{where}[{index}]",
                                  landmarks=landmarks)
                       for index, item in enumerate(data))
    else:
        blocks = (load_meets(data, where=where, landmarks=landmarks),)
    seen: set[str | None] = set()
    for block in blocks:
        key = block.at            # None for the band form, which places two
        if key in seen:
            raise SchemaError(
                f"{where}: two meets: blocks state the end at "
                f"{key!r} -- a block is one END's statement, and the list is "
                f"keyed by at: (meets-blocks-not-keyed)")
        seen.add(key)
    if len(blocks) > 1 and any(block.band is not None for block in blocks):
        raise SchemaError(
            f"{where}: the band form of at: places BOTH of this member's ends "
            f"itself, so it cannot share the list with a block about one of "
            f"them (meets-blocks-not-keyed)")
    return blocks


def load_meets(data: object, *, where: str, landmarks: frozenset[str]) -> Meets:
    """``meets:`` on an edge -- the ONE block for one member's end.

    ``{at:, host:, seat:, gap:, tangent:, angle:}``.  One block says how a
    member meets: a band (``at: band(...)``), a rail seat (``seat: rail``), a
    tangential arrival (``tangent: true``, plus ``angle:`` for a non-zero
    one), a plain departure angle (``angle:`` alone), and a seat along the
    host's centreline (``seat: along``), which the corpus states rather than
    the genome.

    The refusals are the construct's teeth and each names itself:

    * ``meets-band-names-its-own-host`` -- the band form carries its host, so
      a second ``host:`` is a second statement of one fact.
    * ``meets-seat-needs-a-host`` -- a ``rail`` or ``along`` seat is a
      position ON another edge; without a host it names no surface.
    * ``meets-gap-off-a-seat`` -- ``gap:`` is the distance along the host
      member, which only an ``along`` seat travels.
    * ``meets-placed-off-along`` -- ``placed: root`` reads the node's stated
      height at the member's root along its host, which only an ``along``
      seat has.
    * ``meets-tangent-needs-a-host`` -- "leaves along the host's tangent" with
      no host named.
    """
    body = _mapping(data, where)
    _keys(body, allowed=("at", "host", "seat", "gap", "tangent", "angle",
                         "around", "share", "placed", "evidence"),
          required=("at",), where=where)
    at, band = _load_meets_at(body["at"], where=f"{where}/at",
                              landmarks=landmarks)
    host = _string(body["host"], f"{where}/host") if "host" in body else None
    if band is not None and host is not None:
        raise SchemaError(
            f"{where}/host: at: band({band.host}, ...) already names the host "
            f"this member abuts; writing it twice is the duplication one "
            f"block exists to remove (meets-band-names-its-own-host)")
    seat = _enum(body["seat"], MEETS_SEATS, f"{where}/seat") \
        if "seat" in body else "axis"
    if seat in ("rail", "along", "inside") and band is None and host is None:
        raise SchemaError(
            f"{where}: seat: {seat} places this end ON another edge, so the "
            f"block must name it with host: (meets-seat-needs-a-host)")
    gap = None
    if "gap" in body:
        if seat != "along":
            raise SchemaError(
                f"{where}/gap: gap: is how far ALONG the host member this end "
                f"roots, which only seat: along travels; this block says "
                f"seat: {seat} (meets-gap-off-a-seat)")
        gap = _load_registry_reference(body["gap"], where=f"{where}/gap",
                                       field="gap")
    placed = "node"
    if "placed" in body:
        placed = _enum(body["placed"], MEETS_PLACED, f"{where}/placed")
        if placed != "node" and seat != "along":
            raise SchemaError(
                f"{where}/placed: placed: root says the at: node's stated "
                f"height is where this member roots ALONG its host, which "
                f"only seat: along travels; this block says seat: {seat} "
                f"(meets-placed-off-along)")
    tangent = body.get("tangent", False)
    if not isinstance(tangent, bool):
        raise SchemaError(
            f"{where}/tangent: tangent: is true or absent -- it says this "
            f"member leaves along host:'s own tangent, and an AMOUNT off that "
            f"tangent is angle:; got {tangent!r} (meets-tangent-not-a-flag)")
    if tangent and band is None and host is None:
        raise SchemaError(
            f"{where}: tangent: true says this member leaves along the host's "
            f"own tangent, and no host: is named "
            f"(meets-tangent-needs-a-host)")
    angle = None
    if "angle" in body:
        angle = _load_departure_by(body["angle"], where=f"{where}/angle",
                                   field="meets", words=())
    around = None
    if "around" in body:
        if band is not None:
            raise SchemaError(
                f"{where}/around: around: states where round the host ONE end "
                f"sits, and the band form places two ends by rule; the two "
                f"are different constructs (meets-around-on-a-band)")
        if host is None:
            raise SchemaError(
                f"{where}: around: is an angle round host:'s own ring, and no "
                f"host: is named (meets-around-needs-a-host)")
        if seat != "axis":
            raise SchemaError(
                f"{where}/around: around: places this end ON the host's "
                f"centreline, which is seat: axis; this block says "
                f"seat: {seat} (meets-around-off-the-axis)")
        written = str(body["around"]).strip()
        if not written.startswith("dof("):
            raise SchemaError(
                f"{where}/around: around: is a QUANTITY the population states "
                f"-- write dof(<feature>) and let observations/bindings.yaml "
                f"say where the number comes from and whether a genome may "
                f"move it; got {written!r} (meets-around-not-a-dof)")
        around = parse_placement(body["around"], axis="v",
                                 where=f"{where}/around", landmarks=landmarks)
    share = None
    if seat == "inside" and "share" not in body:
        raise SchemaError(
            f"{where}: seat: inside says this member leaves from inside its "
            f"host at a share of the host's width, and no share: is written "
            f"(meets-inside-without-a-share)")
    if "share" in body:
        if seat != "inside":
            raise SchemaError(
                f"{where}/share: share: is how wide a member is where it "
                f"leaves from INSIDE its host, which only seat: inside says; "
                f"this block says seat: {seat} (meets-share-off-inside)")
        if band is not None:
            raise SchemaError(
                f"{where}/share: the band form places two ends by rule, and "
                f"share: is about one end leaving from inside its host "
                f"(meets-share-on-a-band)")
        written = str(body["share"]).strip()
        if not written.startswith("dof("):
            raise SchemaError(
                f"{where}/share: share: is a QUANTITY the population states "
                f"-- write dof(<feature>) and let observations/bindings.yaml "
                f"say where the number comes from; got {written!r} "
                f"(meets-share-not-a-dof)")
        share = parse_placement(body["share"], axis="v",
                                where=f"{where}/share", landmarks=landmarks)
    return Meets(at=at, band=band, host=host, seat=seat, gap=gap,
                 tangent=tangent, angle=angle, around=around, share=share,
                 placed=placed, evidence=_evidence(body, where))


def _load_registry_reference(value: object, *, where: str, field: str) -> str:
    """A ``$<role>.<param>`` and nothing else.

    Same discipline as :func:`_load_departure_by` and for the same reason: a
    gap between two limbs is a HOUSE quantity that every limb cluster shares,
    which is what a role parameter is for.  A bare number is the literal the
    construct exists to retire.
    """
    if isinstance(value, bool) or isinstance(value, (int, float)):
        raise SchemaError(
            f"{where}: a limb gap is a HOUSE quantity many glyphs share, so "
            f"it is named in the registry and never written here; got the "
            f"magnitude {value!r} ({field}-by-a-magnitude)")
    text = _string(value, where).strip()
    if not text.startswith("$"):
        raise SchemaError(
            f"{where}: expected a registry reference $<role>.<param>, got "
            f"{text!r}")
    body = text[1:]
    if body.count(".") != 1 or not all(part for part in body.split(".")):
        raise SchemaError(
            f"{where}: a registry reference is $<role>.<param>, got {text!r}")
    return text


def load_taper(value: object, *, where: str) -> Taper:
    """``taper: {at:, ratio:}`` on an edge.

    ``at:`` is one node id or a list of two -- the end(s) this member is
    NARROWEST at.  ``ratio:`` is a **reference form** and never anything else:
    a bare number is refused by name (``taper-by-a-magnitude``, and F10
    forbids it anyway) and a ``$role.param`` is refused by name
    (``taper-by-a-role-param``).

    The second refusal is the one that earns its keep.  A role parameter is a
    *house* quantity shared by every glyph of that role, and the population has
    no such shared quantity: ``exclam_bar_taper_ratio`` 0.6064, the quote's
    0.5392 and ``parenleft_terminal_over_waist_thickness_ratio`` 0.7685 are
    three different facts about three marks.  A ``tunable(...)`` is the right
    form and a ``seed(...)`` is the honest one before a probe.

    Symmetric with :func:`load_camber` and :func:`load_angle` deliberately: the
    three are the per-edge geometric statements a description may make about
    one member -- where its centreline points, how far it leaves its own
    chord, and how its width runs along it.
    """
    body = _mapping(value, where)
    _keys(body, allowed=("at", "ratio", "evidence"), required=("at", "ratio"),
          where=where)
    raw = body["at"]
    if isinstance(raw, (list, tuple)):
        at = tuple(_string(item, f"{where}/at[{index}]")
                   for index, item in enumerate(raw))
        if len(at) > 2:
            raise SchemaError(
                f"{where}/at: taper-three-nodes -- an edge has two ends, and "
                f"at: names {len(at)}; one node is the wedge and two is the "
                f"tent (§2.4)")
        if len(at) < 1:
            raise SchemaError(
                f"{where}/at: taper-no-node -- a taper narrows TOWARD "
                f"something; name the end it is thinnest at")
    else:
        at = (_string(raw, f"{where}/at"),)
    ratio = _taper_ratio(body["ratio"], where=f"{where}/ratio")
    return Taper(at=at, ratio=ratio.ratio, tunable=ratio.tunable,
                 evidence=tuple(ratio.evidence) + _evidence(body, where),
                 source=ratio.source, origin=ratio.origin)


def _taper_ratio(value: object, *, where: str) -> Taper:
    """``ratio:``'s admitted forms, and the two refusals stated by name."""
    if isinstance(value, bool) or isinstance(value, (int, float)):
        raise SchemaError(
            f"{where}: taper-by-a-magnitude -- a taper's magnitude is a "
            f"declared degree of freedom whose neutral lives on a ledger row, "
            f"never a number written in a description; got {value!r}.  Say it "
            f"as tunable(<feature>, evidence: free(<row>)), or seed(<row>) "
            f"before the probe exists (§2.4)")
    text = _string(value, where).strip()
    if text.startswith("$"):
        raise SchemaError(
            f"{where}: taper-by-a-role-param -- {text!r} is a HOUSE quantity "
            f"shared by every glyph of that role, and the population has no "
            f"shared taper: the exclamation's 0.606, the quote's 0.539 and "
            f"the paren's 0.769 are three facts about three marks.  A taper "
            f"is a per-declaration DOF (§2.4)")
    parsed = parse_placement(text, axis="tangent", where=where)
    if parsed.kind == "tunable":
        tunable = parsed.form
        assert isinstance(tunable, Tunable)
        return Taper(at=(), ratio=float(tunable.default), tunable=tunable,
                     evidence=tuple(parsed.evidence), source=text,
                     origin=parsed.origin)
    if parsed.kind == "number" and parsed.origin is not None:
        # observed(...) / control(...) / seed(...): a joined ledger row, which
        # is a reference form even though it resolves to a scalar here.
        assert parsed.number is not None
        return Taper(at=(), ratio=float(parsed.number),
                     evidence=tuple(parsed.evidence), source=text,
                     origin=parsed.origin)
    raise SchemaError(
        f"{where}: taper-by-a-magnitude -- a ratio must be tunable(<name>), "
        f"observed(<row>), control(<row>) or seed(<row>); got {text!r} "
        f"({parsed.kind})")


def load_swell(value: object, *, where: str) -> tuple[float, object | None, str]:
    """``finish: {swell: ...}``'s admitted forms: ``(neutral, tunable, text)``.

    The same reference forms a taper's ``ratio:`` admits and the same two
    refusals: a bare number is a magnitude a description may not carry, and a
    ``$role.param`` is a house quantity where the population draws a terminal's
    swell per site (the c's upper end 1.03 stems on the serif class, its lower
    end 0.58).
    """
    if isinstance(value, bool) or isinstance(value, (int, float)):
        raise SchemaError(
            f"{where}: swell-by-a-magnitude -- a terminal's swell is a declared "
            f"degree of freedom whose neutral lives on a ledger row, never a "
            f"number written in a description; got {value!r}")
    text = _string(value, where).strip()
    if text.startswith("$"):
        raise SchemaError(
            f"{where}: swell-by-a-role-param -- {text!r} is a HOUSE quantity, "
            f"and the population draws a terminal's swell per site")
    parsed = parse_placement(text, axis="tangent", where=where)
    if parsed.kind == "tunable":
        tunable = parsed.form
        assert isinstance(tunable, Tunable)
        return float(tunable.default), tunable, text
    if parsed.kind == "number" and parsed.origin is not None:
        assert parsed.number is not None
        return float(parsed.number), None, text
    if parsed.kind == "norm":
        # a class-indexed row (the c's and e's lower ends: the serif class
        # thins them, every sans class does not): the genome's own class
        # picks the column at resolve time, as for a norm placement
        return math.nan, parsed.form, text
    raise SchemaError(
        f"{where}: swell-by-a-magnitude -- a swell must be dof(<name>), "
        f"tunable(<name>), observed(<row>) or seed(<row>); got {text!r}")


def load_devices(data: object, *, where: str) -> dict[str, Device]:
    """``devices:`` -- named sub-assemblies this letter exports (§5.2)."""
    out: dict[str, Device] = {}
    for name, entry in _mapping(data, where).items():
        entry_where = f"{where}/{name}"
        body = _mapping(entry, entry_where)
        _keys(body, allowed=("nodes", "edges", "ports"),
              required=("nodes", "edges", "ports"), where=entry_where)
        ports = {k: _string(v, f"{entry_where}/ports/{k}") for k, v in
                 _mapping(body["ports"], f"{entry_where}/ports").items()}
        if not ports:
            raise SchemaError(f"{entry_where}/ports: a device is nodes + edges + "
                              f"ports; with no port nothing can weld to it")
        out[name] = Device(
            name=name,
            nodes=tuple(_string(v, f"{entry_where}/nodes[{i}]") for i, v in
                        enumerate(_sequence(body["nodes"], f"{entry_where}/nodes"))),
            edges=tuple(_string(v, f"{entry_where}/edges[{i}]") for i, v in
                        enumerate(_sequence(body["edges"], f"{entry_where}/edges"))),
            ports=ports,
        )
    return out


def _load_ports(data: object, *, where: str) -> dict[str, str]:
    """``ports: {<port>: {junction: <kind>}}`` -- v2.3 §3.3.

    ``junction:`` is the only key.  The symmetric ``terminal:`` form is
    deliberately absent and its absence is a ruling, not an omission (§6/B4):
    ``_expand_uses`` instantiates EVERY edge of a device, so a port's degree in
    a consumer is its degree in the owner plus whatever the consumer adds --
    monotone non-decreasing.  A port that is a junction in the owner is a
    junction in every consumer, so a ``terminal:`` form could never fire.  A
    test asserts the monotonicity so the claim is not left as an argument.
    """
    from phene_type.schema.loader import JUNCTION_KINDS

    out: dict[str, str] = {}
    for port, entry in _mapping(data, where).items():
        entry_where = f"{where}/{port}"
        body = _mapping(entry, entry_where)
        _keys(body, allowed=("junction",), required=("junction",),
              where=entry_where)
        kind = _string(body["junction"], f"{entry_where}/junction")
        if kind not in JUNCTION_KINDS:
            raise SchemaError(
                f"{entry_where}/junction: port-junction-unknown-kind -- "
                f"{kind!r} is not a junction kind; allowed are "
                f"{list(JUNCTION_KINDS)}")
        out[port] = kind
    return out


def _load_renames(data: object, *, where: str) -> dict[str, str]:
    """``as: {<owner id>: <consumer id>}`` -- v2.3 §3.3, the rename map."""
    out: dict[str, str] = {}
    for source, target in _mapping(data, where).items():
        name = _string(target, f"{where}/{source}")
        if name in out.values():
            raise SchemaError(
                f"{where}/{source}: use-rename-collision -- two device ids are "
                f"renamed to {name!r} in one use")
        out[source] = name
    return out


def load_uses(data: object, *, where: str, landmarks: frozenset[str]
              ) -> tuple[DeviceUse, ...]:
    """``use:`` -- device instantiation into this alternate's graph (§5.2)."""
    out: list[DeviceUse] = []
    for index, entry in enumerate(_sequence(data, where)):
        entry_where = f"{where}[{index}]"
        body = _mapping(entry, entry_where)
        _keys(body, allowed=("device", "weld", "share", "strength", "overrides",
                             "ports", "as", "evidence", "crossings"),
              required=("device", "weld"), where=entry_where)
        reference = _string(body["device"], f"{entry_where}/device")
        if reference.count("/") != 1 or not all(part for part in
                                                reference.split("/")):
            raise SchemaError(f"{entry_where}/device: a device is named "
                              f"<letter>/<device>, got {reference!r}")
        letter, device = reference.split("/")
        weld = {k: _string(v, f"{entry_where}/weld/{k}") for k, v in
                _mapping(body["weld"], f"{entry_where}/weld").items()}
        if not weld:
            raise SchemaError(f"{entry_where}/weld: a use must bind the device's "
                              f"port into this graph")
        out.append(DeviceUse(
            letter=letter, device=device, weld=weld,
            share=(_enum(body["share"], SHARE_MODES, f"{entry_where}/share")
                   if "share" in body else "full"),
            strength=(_enum(body["strength"], STRENGTHS, f"{entry_where}/strength")
                      if "strength" in body else "like"),
            overrides=_load_overrides(body.get("overrides", {}),
                                      where=f"{entry_where}/overrides",
                                      landmarks=landmarks),
            ports=_load_ports(body.get("ports", {}),
                              where=f"{entry_where}/ports"),
            crossings={k: _string(v, f"{entry_where}/crossings/{k}")
                       for k, v in _mapping(body.get("crossings", {}),
                                            f"{entry_where}/crossings").items()},
            renames=_load_renames(body.get("as", {}),
                                  where=f"{entry_where}/as"),
            evidence=_evidence(body, entry_where),
        ))
    return tuple(out)


# ---------------------------------------------------------------------------
# §6.2 asserts
# ---------------------------------------------------------------------------

def load_asserts(data: object, *, where: str) -> tuple[Assert, ...]:
    """``asserts:`` -- evidence-only claims, steering no geometry."""
    out: list[Assert] = []
    for index, entry in enumerate(_sequence(data, where)):
        for tag in parse_evidence(entry, where=f"{where}[{index}]"):
            out.append(Assert(evidence=tag))
    return tuple(out)
