"""YAML -> typed description, strictly (DESCRIPTION-SPEC §0.5, §10.1).

Strict means three things, all of them errors and none of them warnings:

* **unknown keys** anywhere in a corpus or genome file;
* **duplicate keys** in any mapping — pyyaml silently keeps the last value, so
  :class:`_StrictLoader` overrides mapping construction to reject them;
* **missing required fields**, with the field named in the message.

Nothing here evaluates a placement or applies a default that depends on the
genome; that is the resolver's job.  Form defaults *do* get filled in, because
they depend only on the role table in DESCRIPTION-SPEC §3.2.
"""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import yaml

from phene_type.model.constructs import (
    TRANSFORMS,
    Finish,
    Mirrored,
    TerminalSpec,
    Width,
)
from phene_type.model.description import (
    DEFAULT_FORM_BY_ROLE,
    AxisSetting,
    Box,
    ClassTable,
    Constraint,
    Corpus,
    CounterSpec,
    Edge,
    Envelope,
    Genome,
    IdentityRow,
    Character,
    Node,
    NodeRef,
    ParamRegistry,
    ParamSpec,
    SANS_STYLES,
    SERIF_STYLES,
    STYLES,
    STYLE_CLASSES,
    Through,
    TunableSetting,
    Alternate,
    Waypoint,
    stem_width,
)
from phene_type.model.errors import SchemaError
from phene_type.model.evidence import parse_evidence
from phene_type.model.expr import single_row_name
from phene_type.model.frames import VERTICAL_FRAMES
from phene_type.model.weight import ROLES
from phene_type.model.placement import (
    METRIC_NAMES,
    PlacementValue,
    derive_placement,
    joining,
    parse_placement,
    require_domain,
)
from phene_type.model.observations import Ledger
from phene_type.schema import axes as _axes
from phene_type.schema.expand import expand_corpus, expand_alternate
from phene_type.schema.bindings import (
    BINDINGS_FILENAME,
    BindingTable,
    correction_order,
    inject,
    load_bindings,
)
from phene_type.schema.observed import LEDGER_FILENAME, load_observations

#: Stratum 2's third file, beside the ledger and the binding table.
ENVELOPES_FILENAME = "envelopes.yaml"
#: The floor every house genome inherits (``genomes/base.yaml``).
BASE_GENOME_FILENAME = "base.yaml"
from phene_type.schema.loader_constructs import (
    load_angle,
    load_camber,
    load_asserts,
    load_construction,
    load_devices,
    load_landmarks,
    load_placement_map,
    load_relations,
    load_same,
    load_meets,
    load_meets_blocks,
    load_taper,
    load_swell,
    load_stack,
    load_symmetry,
    load_uses,
)

__all__ = [
    "COUNTER_TYPES",
    "EDGE_ENDS",
    "FACES",
    "FORMS",
    "JUNCTION_KINDS",
    "TERMINAL_STYLES",
    "VIA_DIRECTIONS",
    "corpus_root",
    "genome_file",
    "genome_root",
    "genome_sources_root",
    "bindings_path",
    "ledger_path",
    "load_corpus",
    "load_alternate_conflicts",
    "load_genome",
    "load_letter",
    "load_yaml",
    "observations_root",
    "refdata_root",
]

#: There is no ``confluence`` kind: a kind has to say what the meeting IS, and
#: how each member seats is stated by the member (``meets: seat:``).  A stroke
#: springing from a continuing stroke is ``branch`` (§5.1), which the renderer
#: treats identically (``TAPERED_JUNCTIONS`` and ``FILLETED_JUNCTIONS`` both
#: list both).
JUNCTION_KINDS = ("apex", "branch", "cross", "joint", "star", "tangent",
                  "tee", "vertex")
TERMINAL_STYLES = ("ball", "flared", "pointed", "rounded", "serif",
                   "sheared", "teardrop")
FORMS = ("arc", "arch", "line", "ring", "s_curve")
COUNTER_TYPES = ("aperture", "closed", "open")
FACES = ("down", "down-left", "down-right", "left", "right", "up", "up-left",
         "up-right")
VIA_DIRECTIONS = ("down", "left", "right", "up")
#: ``ends:`` on an ``s_curve`` edge: how the spans to its free ends are
#: drawn (DESCRIPTION-SPEC §3.2).  One word; its absence is the default.
EDGE_ENDS = ("circular",)

_PACKAGE = Path(__file__).resolve().parent.parent

#: Where a data tier that sits BESIDE the package may be found, in priority
#: order.  Under the src layout the package's parent is ``src/``, which holds
#: code and nothing else, so the repository root one level further up is the
#: first place to look.  An installed wheel has no ``src/`` above it, so that
#: candidate is not offered at all -- which keeps a stray directory next to
#: ``site-packages`` from ever being mistaken for a checkout.
_CANDIDATE_ROOTS: tuple[Path, ...] = (
    (_PACKAGE.parent.parent, _PACKAGE.parent) if _PACKAGE.parent.name == "src"
    else (_PACKAGE.parent,)
)


def _stratum_root(repo_dirname: str, installed_name: str) -> Path:
    """Resolve a data tier that lives beside the package, never inside it.

    BOUNDARIES §2.2/§2.3: a tier that is separable is stored separably.
    Two shapes have to resolve to the same place:

    1. **a checkout** -- ``<repo>/<repo_dirname>``, the plain directory name,
       which is what an editable install and this tree both see;
    2. **a built wheel** -- ``<package parent>/<installed_name>``, the
       namespaced sibling ``[tool.setuptools.package-dir]`` installs it as.
       The name is namespaced so a wheel cannot squat a generic import name
       like ``corpus`` or ``observations``.

    Neither present: the first candidate is returned unchanged, so the caller
    gets the same "no such file" it always got, naming the place to look.
    """
    for root in _CANDIDATE_ROOTS:
        candidate = root / repo_dirname
        if candidate.is_dir():
            return candidate
    installed = _PACKAGE.parent / installed_name
    return installed if installed.is_dir() else _CANDIDATE_ROOTS[0] / repo_dirname


def corpus_root() -> Path:
    """Directory holding the shipped corpus.

    Top-level ``corpus/``, a sibling of the package rather than package data.
    BOUNDARIES §1 calls the corpus "the crown jewel" and says the tiers exist
    so a later split is mechanical; keeping the corpus beside the engine --
    the way §2.3 already placed the ledger -- is that split made visible.  It
    is also where the licence boundary falls: ``corpus/`` is CC BY-SA 4.0
    with the output exception, everything else Apache-2.0 (LICENSING.md).
    :func:`_stratum_root` states the resolution order.
    """
    return _stratum_root("corpus", "phene_type_corpus")


def observations_root() -> Path:
    """Directory holding the shipped observation ledger.

    BOUNDARIES §2.3: the ledger is not part of the corpus.
    It is not the corpus and not package data -- it is a separable, swappable
    factual database that sits beside the package, not inside it (§2.2).
    :func:`_stratum_root` states the resolution order.
    """
    return _stratum_root("observations", "phene_type_observations")


def refdata_root() -> Path:
    """Directory holding the two BOUND aggregate artifacts.

    ``verdicts.json`` and ``domains.json`` only.  BOUNDARIES §3 publishes
    aggregates and provenance, never per-face raw values, and those two are
    the aggregate half the engine binds citations to -- the rest of
    ``refdata/wide/`` is never installed.  :func:`_stratum_root` states the
    resolution order; the installed name is namespaced so a wheel cannot
    squat the generic top-level name ``refdata``.
    """
    return _stratum_root("refdata/wide", "phene_type_refdata")


def fonts_root() -> Path:
    """Directory holding the population manifest, ``fonts.yaml``.

    ``refdata/`` in a checkout.  The manifest is the ONE tracked file that
    names a face, it is provenance rather
    than measurement, and the ledger's own ``ledger-names-a-face`` gate reads
    its alphabet from it -- so it installs, namespaced ``phene_type_fonts``,
    and a wheel carries the same gate as the checkout.  Nothing else in this
    directory ships: no font binary, no per-face table.
    """
    return _stratum_root("refdata", "phene_type_fonts")


def ledger_path(root: Path | None = None) -> Path:
    """Where the ledger for the corpus at *root* lives.

    Two rules, in order:

    1. A corpus directory that carries its own ``observed.yaml`` wins.  That
       is BOUNDARIES §2.2's swap seam made mechanical -- a self-contained
       bundle brings its own ledger -- and it is what the test sandboxes
       use to doctor rows without touching the shipped ledger.
    2. Otherwise the shipped ledger under :func:`observations_root`.

    The shipped ``corpus/`` carries no ledger, which is the whole
    point of the extraction; rule 1 never fires for it.
    """
    base = corpus_root() if root is None else Path(root)
    local = base / LEDGER_FILENAME
    return local if local.is_file() else observations_root() / LEDGER_FILENAME


def bindings_path(root: Path | None = None) -> Path:
    """Where the binding table for the corpus at *root* lives.

    The ledger's own two rules, for the same reason: the table and the ledger
    are one tier and are swapped together (BOUNDARIES §2.2), so a bundle
    that brings its own ``observed.yaml`` brings its own ``bindings.yaml``
    beside it, and a corpus that brings neither reads the shipped pair.
    """
    base = corpus_root() if root is None else Path(root)
    local = base / BINDINGS_FILENAME
    return local if local.is_file() else observations_root() / BINDINGS_FILENAME


def envelopes_path(root: Path | None = None) -> Path:
    """Where the envelope table for the corpus at *root* lives.

    The ledger's own two rules again, for the third time and the same reason:
    ``observed.yaml``, ``bindings.yaml`` and ``envelopes.yaml`` are ONE
    tier and are swapped together (BOUNDARIES §2.2).
    """
    base = corpus_root() if root is None else Path(root)
    local = base / ENVELOPES_FILENAME
    return local if local.is_file() else observations_root() / ENVELOPES_FILENAME


def base_genome_path() -> Path:
    """Where the base genome -- the floor every house inherits -- lives.

    ``genomes/base.yaml``, deliberately beside ``shipped/`` and not in it: it
    is not a house, ``api.shipped_genomes()`` does not return it and no font
    is built from it.  This is where a role parameter's value is stated when
    no genome states one.
    """
    for root in _CANDIDATE_ROOTS:
        candidate = root / "genomes" / BASE_GENOME_FILENAME
        if candidate.is_file():
            return candidate
    # A wheel installs it as its own namespaced package, never inside
    # `phene_type_genomes`, where `api.shipped_genomes()` would list it.
    installed = _PACKAGE.parent / "phene_type_genome_base" / BASE_GENOME_FILENAME
    if installed.is_file():
        return installed
    return _CANDIDATE_ROOTS[0] / "genomes" / BASE_GENOME_FILENAME


def genome_root() -> Path:
    """Directory holding the shipped genomes.

    ``genomes/shipped/`` -- the six that :func:`api.shipped_genomes` returns
    and ``phene-type eval`` iterates.  Its sibling ``genomes/draft/`` holds
    genomes that are deliberately NOT shipped; they are
    loaded by explicit path, the same door a third party's own genome comes
    through, except the ones named in :data:`PREVIEW_GENOMES`, which
    :func:`preview_root` also reaches by name.  The split is a directory
    rather than a convention so that what ships is legible, and promoting a
    genome is a file move.  :func:`_stratum_root` states the resolution order.
    """
    return _stratum_root("genomes/shipped", "phene_type_genomes")


#: The draft genomes presented as a PREVIEW: installed with the package and
#: loadable by name through ``api.load_genome(name, preview=True)``, but not
#: shipped -- not in ``api.shipped_genomes()``, not in the specimen sign-off
#: set, not in the tier gates' record.  A preview has not met the bar its own
#: round set; it is offered so it can be tried, labelled as what it is.
#: Empty since 2026-12-07, when ``serif-slab``, the one preview, met the 0.75
#: serif bar (docs/TEST-PLAN.md) and shipped; ``serif-transitional`` stays a
#: draft in the source tree only and is not offered.  pyproject.toml installs
#: exactly these files, under ``phene_type_preview_genomes``, and no such
#: package while the list is empty.
PREVIEW_GENOMES: tuple[str, ...] = ()


def preview_root() -> Path:
    """Directory holding the preview genomes.

    ``genomes/draft/`` in a checkout (which also holds drafts that are not
    previews; :data:`PREVIEW_GENOMES` is the list), and the namespaced
    ``phene_type_preview_genomes`` sibling in an installed wheel, which carries
    the preview files and nothing else.  :func:`_stratum_root` states the
    resolution order.
    """
    return _stratum_root("genomes/draft", "phene_type_preview_genomes")


def genome_file(name: str) -> Path:
    """A genome's file, by name, in whichever directory holds it.

    :func:`genome_root` first, then :func:`preview_root` (the drafts'
    directory in a checkout).  A tool or test that reads one particular
    genome asks for it here, so it reads the same file before and after the
    genome is promoted, which is a file move between the two.
    """
    for root in (genome_root(), preview_root()):
        path = root / f"{name}.yaml"
        if path.is_file():
            return path
    raise FileNotFoundError(f"no genome {name!r} under {genome_root()} or "
                            f"{preview_root()}")


def genome_sources_root() -> Path:
    """Directory holding the genome SOURCE SPECS.

    ``genomes/sources/`` -- one file per generated genome, stating its style
    class, its renderer, the alternate tags it asserts and its overrides.  The
    genome files beside it are that spec expanded against the population by
    ``tools/generate_genomes.py``; this is the input the expansion is checked
    against.

    Nothing in ``src/`` loads a source spec to BUILD anything -- generation is
    a tool, because it reads the reference measurements -- and the one
    reader here is lint's
    report-only override column, which is why this returns a path that may not
    exist rather than raising.  A third party's hand-written genome has no
    source spec and is not less legitimate for it.
    """
    return genome_root().parent / "sources"


class _StrictLoader(yaml.SafeLoader):
    """SafeLoader that rejects duplicate mapping keys instead of overwriting."""


def _construct_mapping(loader: _StrictLoader, node: yaml.MappingNode,
                       deep: bool = False) -> dict[Any, Any]:
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if not isinstance(key, (str, int, float, bool, type(None))):
            mark = key_node.start_mark
            raise SchemaError(
                f"mapping key must be a scalar, got {type(key).__name__} at line "
                f"{mark.line + 1}, column {mark.column + 1} of {mark.name}")
        if key in mapping:
            mark = key_node.start_mark
            raise SchemaError(
                f"duplicate key {key!r} in mapping at line {mark.line + 1}, "
                f"column {mark.column + 1} of {mark.name}")
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_StrictLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    lambda loader, node: _construct_mapping(loader, node, deep=False),
)


def load_yaml(path: Path) -> Any:
    """Parse one YAML file with duplicate-key rejection."""
    try:
        with path.open("r", encoding="utf-8") as handle:
            return yaml.load(handle, Loader=_StrictLoader)
    except yaml.YAMLError as exc:  # pragma: no cover - message passthrough
        raise SchemaError(f"{path}: {exc}") from exc


# ---------------------------------------------------------------------------
# small strictness helpers
# ---------------------------------------------------------------------------

def _mapping(value: object, where: str) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise SchemaError(f"{where}: expected a mapping, got "
                          f"{type(value).__name__}")
    for key in value:
        if not isinstance(key, str):
            raise SchemaError(f"{where}: mapping keys must be strings, got {key!r}")
    return value


def _sequence(value: object, where: str) -> Sequence[Any]:
    if not isinstance(value, list):
        raise SchemaError(f"{where}: expected a list, got {type(value).__name__}")
    return value


def _keys(data: Mapping[str, Any], *, allowed: Iterable[str],
          required: Iterable[str] = (), where: str) -> None:
    allowed_set = set(allowed)
    unknown = sorted(set(data) - allowed_set)
    if unknown:
        raise SchemaError(f"{where}: unknown key(s) {unknown}; allowed keys are "
                          f"{sorted(allowed_set)}")
    missing = sorted(set(required) - set(data))
    if missing:
        raise SchemaError(f"{where}: missing required key(s) {missing}")


def _enum(value: object, options: Sequence[str], where: str) -> str:
    if not isinstance(value, str) or value not in options:
        raise SchemaError(f"{where}: expected one of {list(options)}, got {value!r}")
    return value


def _bool(value: object, where: str) -> bool:
    if not isinstance(value, bool):
        raise SchemaError(f"{where}: expected true or false, got {value!r}")
    return value


def _number(value: object, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SchemaError(f"{where}: expected a number, got {value!r}")
    return float(value)


def _int(value: object, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise SchemaError(f"{where}: expected an integer, got {value!r}")
    return value


def _string(value: object, where: str) -> str:
    if not isinstance(value, str):
        raise SchemaError(f"{where}: expected a string, got {value!r}")
    return value


# ---------------------------------------------------------------------------
# letter files
# ---------------------------------------------------------------------------

def _load_at(data: object, where: str, landmarks: frozenset[str]
             ) -> tuple[object, object]:
    """One ``at:`` value -> the node's (h, v) placements.

    Three shapes are legal.  ``{h: ..., v: ...}`` is v1's, extended with the
    sibling ``evidence:`` of §2.1.  A **scalar** construct places both axes at
    once (``at: solve``, ``at: on(eye, near: top-right)``, ``at: mirror(start)``
    -- §2.4/§2.5/§2.8).  ``{derive: aperture}`` is §3.3's opening derivation.
    """
    if isinstance(data, dict) and "derive" in data:
        _keys(data, allowed=("derive",), required=("derive",), where=where)
        value = derive_placement(_string(data["derive"], f"{where}/derive"),
                                 where=where)
        return value, value
    if isinstance(data, str):
        return (require_domain(parse_placement(data, axis="h", where=where,
                                               landmarks=landmarks), where=where),
                require_domain(parse_placement(data, axis="v", where=where,
                                               landmarks=landmarks), where=where))
    body = _mapping(data, where)
    placements = load_placement_map(body, where=where, landmarks=landmarks,
                                    required=("h", "v"))
    return placements["h"], placements["v"]


def _load_node_tangent(value: object, where: str,
                       landmarks: frozenset[str]) -> PlacementValue:
    """``tangent:`` on a node -- a direction, with evidence.

    Two shapes, and they are the two ``angle:`` already has.  A **scalar** is
    the direction itself: ``vertical``, ``horizontal``, a number of degrees,
    ``$role.param``, or any ledger reference.  The **mapping**
    ``{direction: ..., evidence: ...}`` lets the §2.1 sibling citation ride
    beside it, exactly as ``{degrees: ..., evidence: ...}`` does for a line.
    """
    if isinstance(value, dict):
        _keys(value, allowed=("direction", "evidence"), required=("direction",),
              where=where)
        inner = _load_node_tangent(value["direction"], f"{where}/direction",
                                   landmarks)
        tags = ()
        if "evidence" in value:
            tags = parse_evidence(value["evidence"], where=f"{where}/evidence")
        return replace(inner, evidence=tuple(inner.evidence) + tuple(tags))
    return parse_placement(value, axis="tangent", where=where,
                           landmarks=landmarks)


def _load_node(node_id: str, data: object, where: str,
               landmarks: frozenset[str] = frozenset()) -> Node:
    body = _mapping(data, where)
    _keys(body, allowed=("junction", "terminal", "at", "tangent"),
          required=(), where=where)
    if "at" in body:
        at_h, at_v = _load_at(body["at"], f"{where}/at", landmarks)
    else:
        # A node may omit `at:` exactly when a member's `meets:`
        # block states where round its host this node sits (`around:`), or
        # when a `use:`'s `crossings:` makes it a named waypoint of the
        # device's edge (`_expand_uses` writes that placement back).  The
        # position is then the MEMBER's statement, which is where the
        # whole meeting, and `_expand_meets_around` writes it back onto the
        # node so that every later stage sees an ordinary placement.  A node
        # that omits `at:` and that no block places is
        # `around-node-unplaced`, reported by the validator with the node
        # named -- not raised here, because the loader sees one node at a time
        # and the block that would place it is on an edge.
        pending = PlacementValue("around", source="meets: around:",
                                 domain="derived")
        at_h, at_v = pending, pending
    junction = (_enum(body["junction"], JUNCTION_KINDS, f"{where}/junction")
                if "junction" in body else None)
    terminal = (_enum(body["terminal"], TERMINAL_STYLES, f"{where}/terminal")
                if "terminal" in body else None)
    tangent = (_load_node_tangent(body["tangent"], f"{where}/tangent", landmarks)
               if "tangent" in body else None)
    return Node(
        id=node_id,
        at_h=at_h,
        at_v=at_v,
        junction=junction,
        terminal=terminal,
        tangent=tangent,
    )


def _load_through(entry: object, where: str,
                  landmarks: frozenset[str] = frozenset()) -> Through:
    if isinstance(entry, str):
        if entry.strip() != "mirrored":
            raise SchemaError(f"{where}: the only bare through entry is 'mirrored' "
                              f"(§4.2), got {entry!r}")
        return Mirrored()
    body = _mapping(entry, where)
    if "node" in body:
        _keys(body, allowed=("node",), required=("node",), where=where)
        return NodeRef(_string(body["node"], f"{where}/node"))
    _keys(body, allowed=("h", "v", "tangent", "id", "unpaired", "evidence"),
          required=("h", "v"), where=where)
    placement_body = {key: value for key, value in body.items()
                      if key in ("h", "v", "tangent", "evidence")}
    placements = load_placement_map(placement_body, where=where,
                                    landmarks=landmarks,
                                    axes=("h", "v", "tangent"),
                                    required=("h", "v"))
    unpaired = body.get("unpaired", False)
    if not isinstance(unpaired, bool):
        raise SchemaError(f"{where}/unpaired: expected true or false, got "
                          f"{unpaired!r}")
    return Waypoint(
        h=placements["h"],
        v=placements["v"],
        tangent=placements.get("tangent"),
        id=_string(body["id"], f"{where}/id") if "id" in body else None,
        unpaired=unpaired,
    )


def _load_box_side(value: object, axis: str, where: str,
                   landmarks: frozenset[str]):
    """One loop ``box`` side: a placement, or a placement with its evidence."""
    if isinstance(value, dict):
        placements = load_placement_map(_mapping(value, where), where=where,
                                        landmarks=landmarks, axes=(axis,),
                                        required=(axis,))
        return placements[axis]
    return require_domain(parse_placement(value, axis=axis, where=where,
                                          landmarks=landmarks), where=where)


#: The four edge blocks `meets:` replaces, and the one sentence each needs to
#: become the current spelling.  They are refused BY NAME rather than falling
#: out of `_keys`'s "unknown key", because a corpus written in the older
#: grammar is not making a typo, and the error that greets it should say where
#: the fact went.
_RETIRED_EDGE_BLOCKS = {
    "attach": "`attach: {to: <host>, band: <dof>}` is now "
              "`meets: {at: band(<host>, inset: <dof>)}`.",
    "springs": "`springs: {at: <node>, from: <host>, by: tangent}` is now "
               "`meets: {at: <node>, host: <host>, tangent: true}`; a "
               "role-param `by:` becomes `angle:` beside it.",
    "departs": "`departs: {at: <node>, by: $<role>.<param>}` is now "
               "`meets: {at: <node>, host: <host>, angle: $<role>.<param>}`.",
    "roots": "`roots: {at: <node>, from: <host>}` is now "
             "`meets: {at: <node>, host: <host>, seat: rail}`.",
}


#: The two plane words the vocabulary does NOT take, with the sentence that
#: says what to write instead.  A corpus that writes one of them is not making
#: a typo -- it is naming the plane by its DIRECTION where the language asks
#: for the thing the plane lies on.
_REFUSED_PLANES = {
    "horizontal": "a horizontal plane is some metric line's; say which -- "
                  "`on(baseline)`, `on(x_height)`, `on(cap_height)`, "
                  "`on(ascender)` or `on(descender)` -- so the claim can be "
                  "checked against the node's own placement.",
    "perpendicular": "square to the stroke is `cross-stroke`, which says it "
                     "is a relation to the stroke and not a fact about the "
                     "frame.",
}

#: ``v:`` frame words, per ``frame.vertical``, and the metric line each names.
#: This is the table an authored ``on(<line>)`` is checked against: the node
#: says where it sits, and the plane says which line it lies on, and a corpus
#: may not have those two disagree.
_LINE_OF_FRAME_WORD: Mapping[str, Mapping[str, str]] = {
    "cap": {"top": "cap_height", "bottom": "baseline"},
    "x": {"top": "x_height", "bottom": "baseline"},
}


def _load_finish(data: object, where: str) -> Finish:
    """``finish: {plane: ..., swell: ...}`` -- one free end's cut plane, and
    how wide the end swells (both optional, at least one stated)."""
    body = _mapping(data, where)
    _keys(body, allowed=("plane", "swell"), where=where)
    if not body:
        raise SchemaError(f"{where}: an empty finish states nothing; omit it")
    swell = swell_tunable = None
    swell_source = ""
    if "swell" in body:
        swell, swell_tunable, swell_source = load_swell(body["swell"],
                                                        where=f"{where}/swell")
    finish = _load_plane(body["plane"], where) if "plane" in body else Finish()
    if swell is None:
        return finish
    return Finish(plane=finish.plane, line=finish.line, swell=swell,
                  swell_tunable=swell_tunable, swell_source=swell_source)


def _load_plane(value: object, where: str) -> Finish:
    """``plane:`` alone, as a :class:`Finish`."""
    text = _string(value, f"{where}/plane").strip()
    if text in _REFUSED_PLANES:
        raise SchemaError(
            f"{where}/plane: {text!r} is not a plane this language names "
            f"(DSL-REVIEW §3.3(b)).  {_REFUSED_PLANES[text]}")
    if text in ("auto", "vertical", "cross-stroke"):
        return Finish(plane=text)
    match = re.fullmatch(r"on\(\s*([a-z_]+)\s*\)", text)
    if match is None:
        raise SchemaError(
            f"{where}/plane: unknown plane {text!r}; the vocabulary is "
            f"auto | on(<metric line>) | vertical | cross-stroke")
    line = match.group(1)
    if line not in METRIC_NAMES:
        raise SchemaError(
            f"{where}/plane: on({line}) names no metric line; the frame's "
            f"lines are {sorted(METRIC_NAMES)}")
    return Finish(plane="on", line=line)


#: ``dof(<name>)`` / ``like(<glyph>)`` as a ``width:`` states them.
_WIDTH_CALL = re.compile(r"^(?P<head>like|dof)\(\s*(?P<arg>[^()\s]+)\s*\)$")


def _load_width(data: object, where: str) -> Width:
    """The ``width:`` statement -- one of three forms.

    ``like(<glyph>)``, ``{cluster: <name>}`` or ``dof(<name>)``, and nothing
    else.  A bare string that is not a call is refused by name rather than as
    an unknown shape, because that is what a file written against the retired
    ordinal tiers (``body_01``..``cap_body_11``) says.
    """
    if isinstance(data, dict):
        body = _mapping(data, where)
        _keys(body, allowed=("cluster",), required=("cluster",), where=where)
        return Width(kind="cluster",
                     name=_string(body["cluster"], f"{where}/cluster"))
    text = _string(data, where).strip()
    call = _WIDTH_CALL.match(text)
    if call is None:
        raise SchemaError(
            f"{where}: a width is `like(<glyph>)`, `{{cluster: <name>}}` or "
            f"`dof(<name>)` -- not {text!r}.  The 30 ordinal tiers are "
            f"retired: a rank is one genome's number wearing a class's name "
            f"(DSL-REVIEW §4.3)")
    return Width(kind=call.group("head"), name=call.group("arg"))


def _check_width_graph(letters: "dict[str, Character]") -> None:
    """Every ``like()`` resolves, terminates and does not cycle.

    Checked once, over the whole corpus, because a relation is between two
    LETTERS and no single file can see it.  Three refusals:
    ``unknown-width-referent`` (the glyph is not in the corpus),
    ``width-cycle`` (the chain returns to a glyph it has visited), and --
    structurally the same as a cycle -- a chain with no root, which cannot
    happen once the first two hold because the corpus is finite.
    """
    for name in sorted(letters):
        letter = letters[name]
        alts = list(getattr(letter, "alternates", {}) or {}) or [letter.default]
        for alt in alts:
            seen, at, cursor = [], alt, name
            while True:
                width = letters[cursor].width_of(at or letters[cursor].default)
                if width.kind != "like":
                    break
                if width.name not in letters:
                    raise SchemaError(
                        f"{cursor}.yaml/width: like({width.name}) names no "
                        f"letter of this corpus")
                if width.name in seen or width.name == name:
                    chain = " -> ".join(seen + [cursor, width.name])
                    raise SchemaError(
                        f"{name}.yaml/width: like() cycles -- {chain}.  A "
                        f"relation chain must end at a `{{cluster:}}` or a "
                        f"`dof()`")
                seen.append(cursor)
                cursor, at = width.name, ""


def _resolve_width_roots(letters: "dict[str, Character]") -> "dict[str, Character]":
    """Fill in every ``width_root`` once the whole corpus is expanded.

    A ``like()`` is a relation between two letters and a chain may be any
    length, so the root is walked here -- once, at load -- and everything
    downstream reads ``Character.width_key_of`` instead of walking it again.
    The authored ``width`` is left exactly as written, because that is what
    the census counts and what ``describe`` prints.
    """
    def root(glyph: str, alternate: str) -> Width:
        name, alt = glyph, alternate
        while True:
            width = letters[name].width_of(alt or letters[name].default)
            if width.kind != "like":
                return width
            name, alt = width.name, ""

    out: dict[str, Character] = {}
    for name, letter in letters.items():
        alternates = {}
        for alt_name, alternate in (letter.alternates or {}).items():
            if alternate.width is not None and alternate.width.kind == "like":
                alternates[alt_name] = replace(
                    alternate, width_root=root(name, alt_name))
            else:
                alternates[alt_name] = alternate
        letter = replace(letter, alternates=alternates,
                         width_root=(root(name, letter.default)
                                     if letter.width.kind == "like"
                                     else letter.width))
        out[name] = letter
    return out


def _load_terminals(data: object, where: str) -> dict[str, TerminalSpec]:
    """The ``terminals:`` block, keyed by node.

    Two orthogonal facts about one END of a stroke: the plane a free end is
    cut on, and that a stroke STOPS at a node another stroke also uses.  The
    graph rules -- which nodes exist, which are free -- are checked by the
    caller, which has the expanded alternate; this reads the shape.
    """
    body = _mapping(data, where)
    out: dict[str, TerminalSpec] = {}
    for node_id, value in body.items():
        at = f"{where}/{node_id}"
        entry = _mapping(value, at)
        _keys(entry, allowed=("finish", "stop"), where=at)
        if not entry:
            raise SchemaError(
                f"{at}: an empty entry states nothing; omit it -- an absent "
                f"entry IS `finish: {{plane: auto}}` and no stop")
        finish = (_load_finish(entry["finish"], f"{at}/finish")
                  if "finish" in entry else None)
        stop = entry.get("stop", False)
        if "stop" in entry and stop is not True:
            raise SchemaError(
                f"{at}/stop: `stop:` is the word `true` or it is not written; "
                f"`false` is the absence of the statement, not a second "
                f"spelling of it")
        out[node_id] = TerminalSpec(finish=finish, stop=bool(stop))
    return out


def _check_terminals(alternate: Alternate, vertical: str, where: str) -> None:
    """The four graph rules an authored ``terminals:`` entry must satisfy.

    Read against the EXPANDED alternate, because a generated node is a node:
    ``w``'s ``ne`` is the image of ``nw`` and carries the image of its entry.
    """
    for node_id, spec in sorted(alternate.terminals.items()):
        at = f"{where}/{node_id}"
        if node_id not in alternate.nodes:
            raise SchemaError(
                f"{at}: names no node of this alternate "
                f"({sorted(alternate.nodes)})")
        degree = alternate.degree(node_id)
        if spec.stop and degree == 1:
            raise SchemaError(
                f"{at}/stop: {node_id!r} is a FREE end (degree 1), and a free "
                f"end is already a Terminal -- `stop:` names the fact that a "
                f"stroke ends where another stroke also is (DSL-REVIEW §6.3)")
        if spec.finish is not None and degree != 1 and not spec.stop:
            raise SchemaError(
                f"{at}/finish: {node_id!r} has degree {degree}, so this end is "
                f"a junction member; a plane here belongs to the device that "
                f"sits at a stop, so say `stop: true` beside it")
        finish = spec.finish
        if finish is None or finish.plane != "on":
            continue
        node = alternate.nodes[node_id]
        word = node.at_v.source
        expected = _LINE_OF_FRAME_WORD.get(vertical, {}).get(word)
        if node.at_v.kind == "metric":
            expected = node.at_v.metric
        if expected != finish.line:
            raise SchemaError(
                f"{at}/finish: the plane claims this end lies on "
                f"{finish.source}, but the node is placed at v: {word!r} in "
                f"the {vertical!r} frame, which is "
                f"{expected or 'no metric line'}")


def _load_edge(edge_id: str, data: object, where: str,
               landmarks: frozenset[str] = frozenset(),
               order: int = 0) -> Edge:
    body = _mapping(data, where)
    for retired, how in _RETIRED_EDGE_BLOCKS.items():
        if retired in body:
            raise SchemaError(
                f"{where}/{retired}: `{retired}:` is retired (GR-5, "
                f"DSL-REVIEW §2.2/§8 item 2).  Meeting is one block now: "
                f"`meets:` on the member's own end.  {how}")
    _keys(body, allowed=("role", "form", "from", "to", "through", "via", "box",
                         "angle", "camber", "meets", "same", "stack",
                         "taper", "symmetry", "ends", "evidence"),
          required=("role",), where=where)
    role = _string(body["role"], f"{where}/role")
    if role not in DEFAULT_FORM_BY_ROLE:
        raise SchemaError(f"{where}/role: unknown role {role!r}; allowed roles are "
                          f"{sorted(DEFAULT_FORM_BY_ROLE)}")
    form = (_enum(body["form"], FORMS, f"{where}/form") if "form" in body
            else DEFAULT_FORM_BY_ROLE[role])
    through = tuple(_load_through(item, f"{where}/through[{index}]", landmarks)
                    for index, item in enumerate(
                        _sequence(body.get("through", []), f"{where}/through")))
    box = None
    if "box" in body:
        box_body = _mapping(body["box"], f"{where}/box")
        # §4.3: an edge that IS another edge, transformed, authors only its own
        # frame span; the ratio supplies the other axis.
        spans = ("top", "bottom") if "same" in body \
            else ("left", "right", "top", "bottom")
        _keys(box_body, allowed=("left", "right", "top", "bottom"),
              required=spans, where=f"{where}/box")
        box = Box(
            left=_load_box_side(box_body["left"], "h", f"{where}/box/left", landmarks)
            if "left" in box_body else None,
            right=_load_box_side(box_body["right"], "h", f"{where}/box/right",
                                 landmarks) if "right" in box_body else None,
            top=_load_box_side(box_body["top"], "v", f"{where}/box/top", landmarks),
            bottom=_load_box_side(box_body["bottom"], "v", f"{where}/box/bottom",
                                  landmarks),
        )
    return Edge(
        id=edge_id,
        role=role,
        form=form,
        from_node=_string(body["from"], f"{where}/from") if "from" in body else None,
        to_node=_string(body["to"], f"{where}/to") if "to" in body else None,
        through=through,
        via=_enum(body["via"], VIA_DIRECTIONS, f"{where}/via") if "via" in body else None,
        box=box,
        angle=load_angle(body["angle"], where=f"{where}/angle")
        if "angle" in body else None,
        camber=load_camber(body["camber"], where=f"{where}/camber")
        if "camber" in body else None,
        meets=load_meets_blocks(body["meets"], where=f"{where}/meets",
                                landmarks=landmarks) if "meets" in body else (),
        same=load_same(body["same"], where=f"{where}/same") if "same" in body else None,
        stack=load_stack(body["stack"], where=f"{where}/stack",
                         landmarks=landmarks) if "stack" in body else None,
        taper=load_taper(body["taper"], where=f"{where}/taper")
        if "taper" in body else None,
        symmetry=load_symmetry(body["symmetry"], where=f"{where}/symmetry",
                               landmarks=landmarks) if "symmetry" in body else None,
        ends=_enum(body["ends"], EDGE_ENDS, f"{where}/ends") if "ends" in body else None,
        evidence=parse_evidence(body["evidence"], where=f"{where}/evidence")
        if "evidence" in body else (),
        # Declaration order, taken here and nowhere else.  The strict
        # loader's mapping constructor builds the `edges:` dict in the order
        # the file writes it (and refuses a duplicate key), so the index of
        # this call IS the authored position.
        order=order,
    )


def _load_counter(counter_id: str, data: object, where: str) -> CounterSpec:
    body = _mapping(data, where)
    _keys(body, allowed=("type", "bounds", "opening", "faces", "throat",
                         "neutral"),
          required=("type", "bounds"), where=where)
    bounds = tuple(_string(item, f"{where}/bounds[{i}]")
                   for i, item in enumerate(_sequence(body["bounds"], f"{where}/bounds")))
    opening = tuple(_string(item, f"{where}/opening[{i}]")
                  for i, item in enumerate(_sequence(body.get("opening", []),
                                                     f"{where}/opening")))
    faces = _enum(body["faces"], FACES, f"{where}/faces") if "faces" in body else None
    throat = _string(body["throat"], f"{where}/throat") \
        if "throat" in body else None
    if throat is not None and body["type"] != "aperture":
        raise SchemaError(f"{where}/throat: only an aperture counter has a "
                          f"throat to name (§3.3/§14.5)")
    neutral = _load_counter_neutral(body.get("neutral"), body["type"],
                                    f"{where}/neutral") \
        if "neutral" in body else None
    return CounterSpec(
        id=counter_id,
        type=_enum(body["type"], COUNTER_TYPES, f"{where}/type"),
        bounds=bounds,
        opening=opening,
        faces=faces,
        throat=throat,
        neutral=neutral,
    )


def _load_counter_neutral(value: object, counter_type: object, where: str):
    """``neutral:`` on an aperture counter -- the §3.3 target, as a tunable.

    The neutral throat is a **declared style DOF on the counter that owns
    it** -- one declaration, one feature name, one implied §13.1 envelope (the
    cited FREE row's population range).  Only ``tunable(...)`` is accepted: a
    bare literal here would be an unwarranted class default wearing a corpus
    coordinate.
    """
    from phene_type.model.placement import parse_placement
    from phene_type.model.placement_constructs import Tunable
    if counter_type != "aperture":
        raise SchemaError(f"{where}: only an aperture counter has a neutral "
                          f"throat (§3.3)")
    complaint = (f"{where}: an aperture's neutral throat is a declared style "
                 f"DOF -- tunable(<feature>, <neutral>) with its §2.9 evidence "
                 f"gate, not ")
    if not isinstance(value, str):
        raise SchemaError(complaint + repr(value))
    text = value.strip()
    try:
        parsed = parse_placement(text, axis="tangent", where=where)
    except SchemaError:
        raise SchemaError(complaint + repr(text)) from None
    if parsed.kind != "tunable" or not isinstance(parsed.form, Tunable):
        raise SchemaError(complaint + repr(text))
    return parsed.form


def _load_alternate(name: str, data: object, where: str,
                    vertical: str = "cap") -> Alternate:
    body = _mapping(data, where)
    derived = "construction" in body
    if "proportion" in body:
        raise SchemaError(
            f"{where}/proportion: `proportion:` is retired; an alternate "
            f"that states its own width says `width: like(<glyph>)`, "
            f"`width: {{cluster: <name>}}` or `width: dof(<name>)`")
    _keys(body, allowed=("tags", "width", "nodes", "edges", "counters",
                         "landmarks", "symmetry", "relations", "use",
                         "terminals", "construction", "disabled", "reason"),
          required=() if derived else ("edges", "counters"), where=where)
    # `disabled: true` + `reason:`.  The pair is checked together
    # -- a disabled form with no reason is a number-free guess wearing a flag,
    # and a reason with nothing disabled is a comment in the wrong key.
    disabled = _bool(body["disabled"], f"{where}/disabled") \
        if "disabled" in body else False
    reason = _string(body["reason"], f"{where}/reason") \
        if "reason" in body else None
    if disabled and not reason:
        raise SchemaError(
            f"{where}/disabled: an alternate marked `disabled: true` states "
            f"`reason:` -- why no house may select this form.  The flag parks "
            f"a described form; the reason is what makes the parking auditable")
    if reason is not None and not disabled:
        raise SchemaError(
            f"{where}/reason: `reason:` belongs to `disabled: true` and says "
            f"why the form is parked; an alternate that any genome may select "
            f"needs no excuse")
    if derived and ("nodes" in body or "edges" in body or "counters" in body
                    or "terminals" in body):
        raise SchemaError(
            f"{where}: a alternate states its own graph *or* derives one "
            f"(§5.1/§8.4); this one does both")
    tags = tuple(_string(tag, f"{where}/tags[{i}]")
                 for i, tag in enumerate(_sequence(body.get("tags", []),
                                                   f"{where}/tags")))
    # §4.5: landmarks are read first, because their names are the parse-time
    # context in which a bare name elsewhere in the alternate means anything.
    landmarks = (load_landmarks(body["landmarks"], where=f"{where}/landmarks")
                 if "landmarks" in body else {})
    names = frozenset(landmarks)
    nodes_body = _mapping(body.get("nodes", {}), f"{where}/nodes")
    edges_body = _mapping(body.get("edges", {}), f"{where}/edges")
    counters_body = _mapping(body.get("counters", {}), f"{where}/counters")
    welds = _sequence(body.get("use", []), f"{where}/use")
    if not edges_body and not derived and not welds:
        # A alternate states its own graph, DERIVES one (§5.1), or WELDS one:
        # the en and em dashes are the hyphen's `dash` device in a wider body
        # and declare no edge of their own, which is the whole of §7.6's "one
        # device, three lengths".  `welds` is counted here because a alternate
        # whose every edge is instantiated draws plenty, and `_expand_uses`
        # has put them there by the time anything downstream looks.  A
        # alternate with neither edges nor a device nor a construction draws
        # nothing, and is refused.
        raise SchemaError(f"{where}/edges: a alternate needs at least one edge, "
                          f"a construction: to derive one, or a use: to weld "
                          f"one in")
    alternate = Alternate(
        name=name,
        nodes={node_id: _load_node(node_id, value, f"{where}/nodes/{node_id}", names)
               for node_id, value in nodes_body.items()},
        edges={edge_id: _load_edge(edge_id, value, f"{where}/edges/{edge_id}",
                                   names, order)
               for order, (edge_id, value) in enumerate(edges_body.items())},
        counters={cid: _load_counter(cid, value, f"{where}/counters/{cid}")
                  for cid, value in counters_body.items()},
        tags=tags,
        width=(_load_width(body["width"], f"{where}/width")
               if "width" in body else None),
        landmarks=landmarks,
        symmetry=(load_symmetry(body["symmetry"], where=f"{where}/symmetry",
                                landmarks=names) if "symmetry" in body else None),
        relations=(load_relations(body["relations"], where=f"{where}/relations",
                                  landmarks=names) if "relations" in body else ()),
        uses=(load_uses(body["use"], where=f"{where}/use", landmarks=names)
              if "use" in body else ()),
        terminals=(_load_terminals(body["terminals"], f"{where}/terminals")
                   if "terminals" in body else {}),
        construction=(load_construction(body["construction"],
                                        where=f"{where}/construction")
                      if derived else None),
        disabled=disabled,
        disabled_reason=reason,
    )
    if derived:
        return alternate                     # the corpus load expands it (§5.1)
    # §4.4: the generators run "before validation and stage 4.5", so the graph
    # every later stage sees is an ordinary one.  The budget still counts the
    # authored body, which is read from the source text and never from here.
    expanded = expand_alternate(alternate, where=where)
    # The four graph rules, read against the EXPANDED graph -- a
    # generated node is a node, and `w`'s mirrored `ne` carries the image of
    # `nw`'s entry by the time this runs.
    _check_terminals(expanded, vertical, f"{where}/terminals")
    return expanded


def load_letter(path: Path, ledger: "Ledger | None" = None,
                bindings: "BindingTable | None" = None,
                relative: str | None = None) -> Character:
    """Load one letter file with the ledger and the binding table joined. for the ledger.  The table is what a ``dof(...)`` reads,
    and it carries the audit-only warrants.
    *relative* is the file's path under ``corpus/``, the
    key the ``claims:`` section uses; it defaults to the bare file name so a
    caller loading a single letter out of a flat directory still finds its
    warrants.
    """
    if relative is None:
        relative = Path(path).name
    with joining(ledger, Path(path).stem, bindings):
        return _load_letter(path, bindings, relative)


def _load_letter(path: Path, bindings: "BindingTable | None" = None,
                 relative: str = "") -> Character:
    """Load one letter file (layers 1-4), or a metrics-only glyph.

    A file with ``advance_only: true`` (DESCRIPTION-SPEC §3)
    carries no structure: frame, width, default and alternates are
    forbidden; its advance comes from ``genome.spacing.word_space`` at build
    time and it has no identity row.

    ``ledger`` is the observation ledger.  Every
    ``dof(...)`` joins to its row **as the file parses**, before
    ``expand_corpus``, so a generated alternate inherits values and never keys
    (§1.4).

    The audit-only warrants go back into the raw body FIRST, at the YAML
    paths the binding table records.  Relocating them rather than teaching six
    modules about the table is deliberate: every consumer downstream -- the
    validator, F5, the F6 census, F10, the prose renderer -- sees exactly the
    tags it would have seen had they been written in the file.
    """
    raw = load_yaml(path)
    where = path.name
    body = _mapping(raw, where)
    if bindings is not None:
        inject(body, bindings, relative)
    if body.get("advance_only") is True:
        _keys(body, allowed=("letter", "codepoint", "advance_only"),
              required=("letter", "codepoint", "advance_only"), where=where)
        return Character(
            letter=_string(body["letter"], f"{where}/letter"),
            codepoint=_int(body["codepoint"], f"{where}/codepoint"),
            vertical="x",
            # The space has no ink, so its body is a placeholder, and the
            # honest placeholder is a relation rather than a rank: the space
            # is as wide as n.
            width=Width(kind="like", name="n"),
            default="",
            alternates={},
            advance_only=True,
            source_path=str(path),
            source_text=path.read_text(encoding="utf-8"),
        )
    derived = "construction" in body
    if "proportion" in body:
        raise SchemaError(
            f"{where}/proportion: GR-7 retired `proportion:` and the 30 "
            f"ordinal tiers with it.  A letter states `width:`: "
            f"`like(<glyph>)`, `{{cluster: <name>}}` or `dof(<name>)` "
            f"(DSL-REVIEW \u00a78 item 6)")
    _keys(body, allowed=("letter", "codepoint", "frame", "width", "default",
                         "alternates", "construction", "devices", "asserts"),
          required=("letter", "codepoint") if derived else
                   ("letter", "codepoint", "frame", "width", "default",
                    "alternates"),
          where=where)
    if derived and "alternates" in body:
        raise SchemaError(f"{where}: a letter states its own alternates *or* derives "
                          f"them with construction:, never both -- an override "
                          f"belongs in construction/overrides (§5.1)")
    frame = (_mapping(body["frame"], f"{where}/frame") if "frame" in body
             else {"vertical": "x"})
    _keys(frame, allowed=("vertical",), required=("vertical",), where=f"{where}/frame")
    letter = _string(body["letter"], f"{where}/letter")
    alternates: dict[str, Alternate] = {}
    default = ""
    if not derived:
        alternates_body = _mapping(body["alternates"], f"{where}/alternates")
        if not alternates_body:
            raise SchemaError(f"{where}/alternates: at least one alternate is required")
        alternates = {name: _load_alternate(name, value,
                                            f"{where}/alternates/{name}",
                                            frame["vertical"])
                    for name, value in alternates_body.items()}
        default = _string(body["default"], f"{where}/default")
        if default not in alternates:
            raise SchemaError(f"{where}/default: {default!r} is not a declared "
                              f"alternate ({sorted(alternates)})")
        if alternates[default].disabled:
            # A disabled default is a letter no genome can draw at all: the
            # flag's whole meaning is "nothing selects this", and `default:`
            # is what every genome selects when no tag matches.
            raise SchemaError(
                f"{where}/default: {default!r} is marked `disabled: true`, and "
                f"a letter's default is the form every house falls back to")
    elif "default" in body:
        default = _string(body["default"], f"{where}/default")
    return Character(
        letter=letter,
        codepoint=_int(body["codepoint"], f"{where}/codepoint"),
        vertical=_enum(frame["vertical"], VERTICAL_FRAMES, f"{where}/frame/vertical"),
        width=(_load_width(body["width"], f"{where}/width")
               if "width" in body else Width(kind="dof", name="")),
        default=default,
        alternates=alternates,
        source_path=str(path),
        source_text=path.read_text(encoding="utf-8"),
        construction=(load_construction(body["construction"],
                                        where=f"{where}/construction")
                      if derived else None),
        devices=(load_devices(body["devices"], where=f"{where}/devices")
                 if "devices" in body else {}),
        asserts=(load_asserts(body["asserts"], where=f"{where}/asserts")
                 if "asserts" in body else ()),
    )


# ---------------------------------------------------------------------------
# registries
# ---------------------------------------------------------------------------

def _load_classtables(data: object, where: str,
                      ledger: Ledger | None = None,
                      bindings: "BindingTable | None" = None
                      ) -> dict[str, ClassTable]:
    """``classtables:`` -- class-indexed scalar tables.

    The style parameter BANDED values ride: each entry is a row per wide-corpus
    CLASS, indexed at resolve time by ``genome.style_class`` -- the key the
    genome's two axes derive (``sans/grotesque`` … ``serif``).  A class with
    no row is an error there, never a grand-mean substitution (§6.3's
    fallback rule), so an entry may legitimately ship with fewer than four
    rows.

    The registry declares the table and the LEDGER carries the columns.
    An entry writes no ``rows:``; its name is a feature of
    ``observations/bindings.yaml``, bound ``measured: row(M), by: class``, and
    the ``kind: norm`` row that names is joined here as the file loads.  A
    table the binding table does not bind is a load error, for the same reason
    an unbound ``dof(...)`` is: the corpus may declare any freedom it likes,
    and a freedom with no binding has no number.  ``rows:`` still parses --
    the shape is the mechanism's, and the tests that exercise the
    ``[class][FEATURE]`` keying build one directly -- but no shipped table
    writes it.
    """
    out: dict[str, ClassTable] = {}
    for name, entry in _mapping(data, where).items():
        entry_where = f"{where}/{name}"
        body = _mapping(entry, entry_where)
        _keys(body, allowed=("rows", "doc", "evidence", "stage", "bridge"),
              required=("stage",), where=entry_where)
        if "rows" not in body:
            body = dict(body)
            body["rows"] = _bound_class_columns(name, entry_where, ledger,
                                                bindings)
        rows_body = _mapping(body["rows"], f"{entry_where}/rows")
        unknown = sorted(set(rows_body) - set(STYLE_CLASSES))
        if unknown:
            raise SchemaError(f"{entry_where}/rows: unknown style class(es) "
                              f"{unknown}; allowed are {list(STYLE_CLASSES)}")
        if not rows_body:
            raise SchemaError(f"{entry_where}/rows: a class table with no rows "
                              f"resolves for no genome")
        # §14.5 item 5: a row may be a mapping keyed by a DECLARED FEATURE
        # (``aperture_neutral[class][throat]``).  The second key is a feature
        # name a description declares, never a glyph -- which is the whole
        # content of the correction that removed "per host" from §6.4.
        def _row(value, at: str):
            if isinstance(value, dict):
                inner = _mapping(value, at)
                if not inner:
                    raise SchemaError(f"{at}: a feature-keyed row with no "
                                      f"features resolves for no consumer")
                return {feature: _number(item, f"{at}/{feature}")
                        for feature, item in inner.items()}
            return _number(value, at)

        out[name] = ClassTable(
            name=name,
            stage=_stage(body, entry_where),
            bridge=_bridge(body, entry_where),
            rows={k: _row(v, f"{entry_where}/rows/{k}")
                  for k, v in rows_body.items()},
            doc=str(body.get("doc", "")),
            evidence=(parse_evidence(body["evidence"],
                                     where=f"{entry_where}/evidence")
                      if "evidence" in body else ()),
        )
    return out


def _bound_class_columns(name: str, where: str, ledger: Ledger | None,
                         bindings: "BindingTable | None"
                         ) -> dict[str, float]:
    """The ledger ``norm`` row a class table's declaration binds to.

    The table's name is a feature of ``observations/bindings.yaml``, bound
    ``measured: row(<M>), by: class`` -- the same binding the corpus's own
    ``observed(<norm row>)`` citations carry.  The warrant IS the binding, and
    the columns are the row's.
    """
    binding = None if bindings is None else bindings.get(name)
    if binding is None:
        raise SchemaError(
            f"{where}: the class table {name!r} states no rows: and names no "
            f"entry of "
            f"{getattr(bindings, 'source', None) or 'observations/bindings.yaml'}. "
            f"A registry may declare any class-indexed freedom it likes; a "
            f"freedom with no binding has no number")
    if binding.form != "measured" or not binding.by_class:
        raise SchemaError(
            f"{where}: {name!r} is bound {binding.form}: and a class table "
            f"reads a class-indexed row -- write "
            f"`measured: row(<measure>), by: class`")
    key = binding.row_for(None, where=where)
    if ledger is None:
        raise SchemaError(f"{where}: {name!r} binds row({key}) and no ledger "
                          f"is loaded")
    row = ledger.get(key)
    if row is None:
        raise SchemaError(f"{where}: unknown-observation -- row({key}) "
                          f"resolves to no row of "
                          f"{ledger.source or 'observed.yaml'} (§1.2)")
    if row.kind != "norm":
        raise SchemaError(f"{where}: {name!r} binds `by: class`, which reads a "
                          f"norm row; {key} is kind {row.kind!r} (§1.4)")
    if not row.columns:
        raise SchemaError(f"{where}: {key} is a norm row with no columns; a "
                          f"class-indexed value with no class is not a value "
                          f"(§1.2)")
    ledger.record_use(key, f"params.yaml/classtables/{name}")
    if bindings is not None:
        bindings.uses.setdefault(name, set()).add(f"classtables.{name}")
    return {klass: float(value) for klass, value in row.columns.items()}


#: A parameter's primary locus.  ``validation`` is the
#: review's own verify answer for ``counters.*`` -- no resolver read exists,
#: so it is config and sits outside F12's scope entirely.
STAGES = ("shape", "presentation", "validation")
#: §5.2's two declared crossings, and nothing else.
BRIDGES = ("nominal-ink", "terminal-shear")


def _stage(body: Mapping[str, Any], where: str) -> str:
    return _enum(body["stage"], STAGES, f"{where}/stage")


def _bridge(body: Mapping[str, Any], where: str) -> str | None:
    if "bridge" not in body:
        return None
    return _enum(body["bridge"], BRIDGES, f"{where}/bridge")


def load_envelopes(path: Path | str) -> dict[str, Envelope]:
    """Load ``observations/envelopes.yaml`` -- the envelope table.

    The ``envelope:`` declarations, keyed by the style parameter each belongs
    to and living in the tier a population statement belongs to.  Two
    forms, exactly one per entry:

    * ``{measure: <row>}`` -- optionally ``proxy: true`` (the closest
      published correlate rather than the quantity itself) and ``as:``
      (the conversion, where the row measures the style parameter's
      complement);
    * ``{unobserved: "<probe>"}`` -- no observation exists, and the string is
      the measurement that would give it one (§4.2's wishlist).  An entry with
      no wish is a shrug wearing the column's clothes, and the loader says so.

    The RANGES are not here and are not anywhere: they are the bound row's own
    ``[min, max]`` and per-class bands, read at the point of use by
    :func:`phene_type.schema.envelopes.carrier_ranges`.  Writing them out
    beside the declaration would put a copy of the row's own numbers in
    the corpus, read by nothing but the check that they equalled it.

    A missing file is an empty table, not an error: that is the honest reading
    for a corpus bundle that declares no envelope at all, and it is what lets
    a third party swap the ledger for one that makes no population claims.
    """
    path = Path(path)
    if not path.is_file():
        return {}
    raw = load_yaml(path)
    if raw is None:
        return {}
    body = _mapping(raw, path.name)
    _keys(body, allowed=("envelopes",), required=("envelopes",), where=path.name)
    out: dict[str, Envelope] = {}
    for carrier, entry in _mapping(body["envelopes"],
                                   f"{path.name}/envelopes").items():
        where = f"{path.name}/envelopes/{carrier}"
        item = _mapping(entry, where)
        _keys(item, allowed=("measure", "proxy", "unobserved", "as"), where=where)
        if "unobserved" in item:
            if set(item) - {"unobserved"}:
                raise SchemaError(
                    f"{where}: an unobserved envelope states the probe that "
                    f"would give it one, and nothing else (§13.1)")
            out[str(carrier)] = Envelope(
                wants=_string(item["unobserved"], f"{where}/unobserved"),
                source="unobserved")
            continue
        if "measure" not in item:
            raise SchemaError(f"{where}: an envelope names the wide-corpus row "
                              f"it is derived from, or says 'unobserved' "
                              f"(§13.1)")
        measure = _string(item["measure"], f"{where}/measure")
        as_ = str(item.get("as", "")).strip()
        if as_:
            named = single_row_name(as_, where=f"{where}/as")
            if named is None:
                raise SchemaError(
                    f"{where}: `as:` is the CONVERSION from the row's numbers "
                    f"to the style parameter's, written as arithmetic over "
                    f"exactly one `row(<measure>)` -- the same surface "
                    f"`derive:` takes -- so the band can be READ in the style "
                    f"parameter's own units; "
                    f"{as_!r} is not")
            if named != measure:
                raise SchemaError(
                    f"{where}: `as:` converts the row this envelope BINDS, so "
                    f"it may read only row({measure}); it reads row({named})")
        out[str(carrier)] = Envelope(
            measure=measure,
            proxy=bool(item.get("proxy", False)),
            as_=as_,
            source="declared")
    return out


def load_base_params(path: Path | str,
                     registry: ParamRegistry | None = None
                     ) -> dict[str, dict[str, float | str]]:
    """Load ``genomes/base.yaml`` -- the value every house inherits.

    ``roles: {<role>: {<param>: <value>}}`` and nothing else.  Checked against
    the registry when one is supplied, in both directions: a name the registry
    does not declare is an error (the registry is the closed set, exactly as
    it is for a genome), and a registry parameter this file does not state is
    an error too -- there is no registry-side default to fall back to, so a
    parameter with no base value has no value at all.
    """
    path = Path(path)
    raw = _mapping(load_yaml(path), path.name)
    _keys(raw, allowed=("roles",), required=("roles",), where=path.name)
    out: dict[str, dict[str, float | str]] = {}
    for role, entries in _mapping(raw["roles"], f"{path.name}/roles").items():
        body = _mapping(entries, f"{path.name}/roles/{role}")
        out[str(role)] = {}
        for name, value in body.items():
            where = f"{path.name}/roles/{role}/{name}"
            if registry is not None and not registry.has(str(role), str(name)):
                raise SchemaError(
                    f"{where}: ${role}.{name} is not in the parameter "
                    f"registry; corpus/params.yaml is the closed set of names "
                    f"and the base genome states a value for each of them")
            spec = (registry.params[str(role)][str(name)]
                    if registry is not None else None)
            if spec is not None and spec.type == "enum":
                out[str(role)][str(name)] = _enum(value, spec.values, where)
            elif isinstance(value, str):
                out[str(role)][str(name)] = _string(value, where)
            else:
                out[str(role)][str(name)] = _number(value, where)
    if registry is not None:
        missing = sorted(f"{role}.{name}"
                         for role, entries in registry.params.items()
                         for name in entries
                         if name not in out.get(role, {}))
        if missing:
            raise SchemaError(
                f"{path.name}: the registry declares {missing} and this file "
                f"states no value for them.  The registry has no "
                f"default; a parameter the base genome does not state cannot "
                f"be resolved at all")
    return out


def load_registry(path: Path,
                  bindings: "BindingTable | None" = None,
                  ledger: Ledger | None = None) -> ParamRegistry:
    """Load ``corpus/params.yaml``: ``$role.param`` names plus ``classtables:``.

    **The registry states no number.**  The ``default:`` values live in
    ``genomes/base.yaml`` (style), the ``envelope:`` declarations in
    ``observations/envelopes.yaml`` (a population statement) and the two class
    tables' rows in ``observations/observed.yaml`` as ``kind: norm`` rows,
    bound through the binding table.  What an entry declares is its NAME, its
    TYPE, its STAGE, its BRIDGE and -- for an enum -- the closed set of words
    it may take, which is BOUNDARIES §1's own account of the corpus.

    The registry's audit-only warrants -- ``bowl.attach_inset``'s ``default``
    and ``positions``' two ``universal`` citations and its ``sample`` one --
    are relocated exactly as the letters' are, and put back here before the
    entries parse.  For the two class tables, the binding is the warrant.
    """
    raw = _mapping(load_yaml(path), path.name)
    if bindings is not None:
        inject(raw, bindings, path.name)
    classtables = _load_classtables(raw["classtables"],
                                    f"{path.name}/classtables",
                                    ledger, bindings) \
        if "classtables" in raw else {}
    params: dict[str, dict[str, ParamSpec]] = {}
    for role, entries in raw.items():
        if role == "classtables":
            continue
        role_body = _mapping(entries, f"{path.name}/{role}")
        specs: dict[str, ParamSpec] = {}
        for name, spec in role_body.items():
            where = f"{path.name}/{role}/{name}"
            spec_body = _mapping(spec, where)
            # Every registry entry carries a `stage:`, and
            # the loader refuses one with none.  The tag is what makes F12's
            # grep half mechanical instead of a reading exercise.
            _keys(spec_body, allowed=("type", "values", "doc",
                                      "evidence", "stage", "bridge"),
                  required=("type", "stage"), where=where)
            kind = _string(spec_body["type"], f"{where}/type")
            values = tuple(_string(v, f"{where}/values")
                           for v in _sequence(spec_body.get("values", []),
                                              f"{where}/values"))
            specs[name] = ParamSpec(role=role, name=name, type=kind,
                                    values=values,
                                    stage=_stage(spec_body, where),
                                    bridge=_bridge(spec_body, where),
                                    doc=str(spec_body.get("doc", "")),
                                    evidence=(parse_evidence(
                                        spec_body["evidence"],
                                        where=f"{where}/evidence")
                                        if "evidence" in spec_body else ()))
        params[role] = specs
    return ParamRegistry(params=params, classtables=classtables)


def load_identity(path: Path) -> dict[str, dict[str, IdentityRow]]:
    """Load ``corpus/identity.yaml`` (DESCRIPTION-SPEC §7)."""
    raw = _mapping(load_yaml(path), path.name)
    table: dict[str, dict[str, IdentityRow]] = {}
    for letter, rows in raw.items():
        rows_body = _mapping(rows, f"{path.name}/{letter}")
        table[letter] = {}
        for alternate, row in rows_body.items():
            where = f"{path.name}/{letter}/{alternate}"
            row_body = _mapping(row, where)
            _keys(row_body,
                  allowed=("closed", "open", "aperture", "terminals", "inflections",
                           "roles", "reaches"),
                  required=("closed", "open", "aperture", "terminals", "inflections",
                            "roles"),
                  where=where)
            reaches = tuple(
                _string(r, f"{where}/reaches")
                for r in _sequence(row_body.get("reaches", []), f"{where}/reaches"))
            for metric in reaches:
                if metric not in METRIC_NAMES:
                    raise SchemaError(
                        f"{where}/reaches: identity-reach-unknown-metric -- "
                        f"{metric!r} is not a frame metric; allowed are "
                        f"{list(METRIC_NAMES)}")
            table[letter][alternate] = IdentityRow(
                closed=_int(row_body["closed"], f"{where}/closed"),
                open=_int(row_body["open"], f"{where}/open"),
                aperture=_int(row_body["aperture"], f"{where}/aperture"),
                terminals=_int(row_body["terminals"], f"{where}/terminals"),
                inflections=_int(row_body["inflections"], f"{where}/inflections"),
                roles=tuple(_string(r, f"{where}/roles")
                            for r in _sequence(row_body["roles"], f"{where}/roles")),
                reaches=reaches,
            )
    return table


def load_alternate_conflicts(path: Path) -> tuple[Constraint, ...]:
    """Load ``corpus/alternate-conflicts.yaml`` (DESCRIPTION-SPEC §8).

    The file lists alternate TAGS that conflict -- a house asserting both is
    mixing idioms -- so it is named for what it holds.  It was
    ``covariation.yaml``, which promised correlations it never carried.
    """
    raw = _mapping(load_yaml(path), path.name)
    _keys(raw, allowed=("constraints",), required=("constraints",), where=path.name)
    constraints = []
    for index, item in enumerate(_sequence(raw["constraints"],
                                           f"{path.name}/constraints")):
        where = f"{path.name}/constraints[{index}]"
        body = _mapping(item, where)
        _keys(body, allowed=("id", "when", "warns-against", "strength"),
              required=("id", "when", "warns-against", "strength"), where=where)
        constraints.append(Constraint(
            id=_string(body["id"], f"{where}/id"),
            when=tuple(_string(v, f"{where}/when[{i}]") for i, v in
                       enumerate(_sequence(body["when"], f"{where}/when"))),
            warns_against=tuple(
                _string(v, f"{where}/warns-against[{i}]") for i, v in
                enumerate(_sequence(body["warns-against"],
                                    f"{where}/warns-against"))),
            strength=_enum(body["strength"], ("strong", "weak"), f"{where}/strength"),
        ))
    return tuple(constraints)


def load_corpus(root: Path | None = None, *,
                ledger: Path | None = None,
                bindings: Path | None = None,
                envelopes: Path | None = None) -> Corpus:
    """Load a whole corpus directory: letters plus the three registries.

    *ledger* names the observation ledger explicitly; it defaults to whatever
    :func:`ledger_path` resolves for *root*.  BOUNDARIES §2.3 put the ledger
    outside the corpus, so the two are separate inputs now -- the parameter
    is the seam a caller swaps a population through (§2.2).

    *bindings* is the other half of that seam: the table that says which
    row each ``dof(...)`` reads.  Swapping the ledger wholesale means swapping
    both, and it is exactly the two of them -- BOUNDARIES §2.2's third party
    now replaces two files and changes the corpus by not one character.
    """
    base = corpus_root() if root is None else Path(root)
    #: The ledger loads FIRST and joins as each letter
    #: parses -- before ``expand_corpus``, which is what lets a construction
    #: inherit its source's joined *values* rather than its keys.
    ledger = load_observations(ledger_path(base) if ledger is None
                               else Path(ledger))
    #: And the binding table beside it, which says which row each
    #: ``dof(...)`` reads.  It resolves the same way and is swapped with the
    #: ledger, because the two are one tier.
    table = load_bindings(bindings if bindings is not None
                          else bindings_path(base))
    #: ``correction:``'s third call head, ``ledger(<row>)``, is the one
    #: term that makes one control's house value depend on another's, so the
    #: two files are checked together the moment both are in hand: every
    #: reference names a CONTROL row, and the graph is acyclic.  Both failures
    #: are load errors naming the offending rows.
    correction_order(table, ledger)
    #: And the envelope table, the third of the three.  It states where
    #: each style parameter has been observed; it carries no number, and
    #: nothing
    #: in the letters reads it, so it loads beside the other two rather than
    #: through them.
    envelope_table = load_envelopes(envelopes if envelopes is not None
                                    else envelopes_path(base))
    letters: dict[str, Character] = {}
    for path in sorted(base.rglob("*.yaml")):
        if path.parent == base:
            continue  # the registries live at the top level
        letter = load_letter(path, ledger, table,
                             str(path.relative_to(base)))
        if letter.letter in letters:
            raise SchemaError(f"{path}: letter {letter.letter!r} already defined by "
                              f"{letters[letter.letter].source_path}")
        letters[letter.letter] = letter
    #: A `width: like()` is a relation between two LETTERS, so it can
    #: only be checked with the whole corpus in hand -- here, once, before
    #: anything downstream asks a glyph how wide it is.
    _check_width_graph(letters)
    return Corpus(
        characters=_resolve_width_roots(expand_corpus(letters)),
        registry=load_registry(base / "params.yaml", table, ledger),
        identity=load_identity(base / "identity.yaml"),
        constraints=load_alternate_conflicts(base / "alternate-conflicts.yaml"),
        observations=ledger,
        bindings=table,
        envelopes=envelope_table,
        #: The axis registry beside ``params.yaml``.  Optional: a third
        #: party's corpus that names no axis simply has none, and every
        #: genome then behaves exactly as it did before axes existed.
        axes=(_axes.load_axes(base / "axes.yaml")
              if (base / "axes.yaml").exists() else _axes.AxisRegistry()),
    )


#: The base genome, parsed once per process.  It is style-tier data with
#: no per-corpus variant -- ``build_environment`` and F14d's static numeric
#: read both want the same floor -- so it is cached here beside the corpus
#: rather than threaded through every caller.
_BASE_PARAMS: dict[str, dict[str, float | str]] | None = None


def base_params() -> dict[str, dict[str, float | str]]:
    """``genomes/base.yaml``, cached: the value a genome overlays.

    Read WITHOUT a registry: the coverage check belongs where a registry is
    actually in hand, which is :func:`phene_type.resolver.params.
    build_environment` and ``validate``'s genome pass, and a sandbox corpus
    with its own ``params.yaml`` must be checked against ITS registry rather
    than against the shipped one.
    """
    global _BASE_PARAMS
    if _BASE_PARAMS is None:
        _BASE_PARAMS = load_base_params(base_genome_path())
    return {role: dict(entries) for role, entries in _BASE_PARAMS.items()}


# ---------------------------------------------------------------------------
# genomes
# ---------------------------------------------------------------------------

_METRIC_KEYS = ("upm", "x_height", "cap_height", "ascender", "descender", "overshoot")


#: The transform TYPES a genome may prefer.  Not
#: transform *names*: a preference says "rotation" or "mirror", and the
#: description says which rotation or which mirror yields this letter.
DERIVATION_PREFERENCES = ("as-declared", "mirror", "rotation")
#: Which type each member of the closed transform set belongs to.
TRANSFORM_TYPE = {"mirror-h": "mirror", "mirror-v": "mirror",
                  "rotate180": "rotation",
                  "reframe(cap)": "reframe", "reframe(x)": "reframe"}


def _load_alternate_tags(data: object, where: str) -> tuple[str, ...]:
    """``alternates: [double_storey, tailed]`` -- a SET of asserted style tags.

    v1 §8 reserved tag-based constraints and this redeems the reservation.
    The letter-keyed map is gone -- with it the last place a
    genome could name a glyph (§13.0.2, F9c) -- and a per-letter exception, if
    one is ever needed, is *a declared tag on that alternate*, which keeps the
    mechanism uniform.
    """
    if isinstance(data, dict):
        raise SchemaError(
            f"{where}: alternates: is a LIST of style tags, not a letter-keyed "
            f"map.  'a: double_storey' is replaced by "
            f"'[double_storey]': a genome asserts what kind of house it is and "
            f"every letter answers with the alternate that carries the tag; it "
            f"names no glyph (§13.0.2)")
    tags: list[str] = []
    for index, item in enumerate(_sequence(data, where)):
        tag = _string(item, f"{where}[{index}]")
        if tag in tags:
            raise SchemaError(f"{where}[{index}]: tag {tag!r} is asserted twice")
        tags.append(tag)
    return tuple(tags)


def _load_derivations(data: object, where: str) -> str:
    """``derivations: {prefer: rotation | mirror | as-declared}`` -- §14.2.

    Type-keyed, and that is the whole correction: the channel it replaces was
    ``glyphs.<letter>.transform``, which named a glyph AND was geometrically
    incoherent for the family that motivated it (mirror-v then rotate180 IS
    mirror-h, so preferring ``rotate180`` for d produced q's geometry under
    d's name, and b/d/p/q share one identity row so the guard could never
    catch it).  A type-keyed preference selects only among the alternates the
    description itself declares for that same target, so it cannot change
    which letter results.
    """
    body = _mapping(data, where)
    _keys(body, allowed=("prefer",), required=("prefer",), where=where)
    return _enum(body["prefer"], DERIVATION_PREFERENCES, f"{where}/prefer")


#: The envelope marker, the ONLY enforcement §13.0.1 permits: a genome
#: value outside the observed envelope is legal, but never silent.
_BEYOND_OBSERVED = re.compile(r"^beyond-observed\(\s*([^()]*?)\s*\)$")


def _load_tunable_channel(data: object, where: str
                          ) -> dict[str, TunableSetting]:
    """``genome.tunables: {<feature>: ±delta}``.

    The key is a **feature name** the corpus declares (`tunable(waist, 0.50)`),
    never a glyph; the value is a signed delta from each declaration's own
    neutral, in that value's own units, optionally wrapped in §13.1's
    ``beyond-observed(...)`` marker.  Every glyph declaring the feature
    responds -- which is what makes the channel family-wide styling rather
    than a per-letter patch.
    """
    out: dict[str, TunableSetting] = {}
    for name, value in _mapping(data, where).items():
        key = str(name)
        at = f"{where}/{key}"
        if isinstance(value, dict):
            raise SchemaError(
                f"{at}: a tunable delta is a signed number, not a mapping.  "
                f"'tunables: {{{key}: {{...}}}}' is the identity-keyed "
                f"spelling this replaces: a genome addresses the "
                f"FEATURE name, so every glyph declaring it responds, and it "
                f"names no glyph anywhere (§13.0.2)")
        if isinstance(value, str):
            match = _BEYOND_OBSERVED.match(value.strip())
            if match is None:
                raise SchemaError(
                    f"{at}: a tunable delta is a signed number, optionally "
                    f"written 'beyond-observed(<delta>)'; "
                    f"got {value!r}")
            try:
                delta = float(match.group(1))
            except ValueError:
                raise SchemaError(
                    f"{at}: beyond-observed(...) takes a signed number, got "
                    f"{match.group(1)!r}") from None
            out[key] = TunableSetting(delta=delta, beyond_observed=True,
                                      source=value.strip())
            continue
        out[key] = TunableSetting(delta=_number(value, at),
                                  beyond_observed=False, source=str(value))
    return out


def _load_terminal_roles(data: object, where: str
                         ) -> dict[str, dict[str, float | str]]:
    """``terminal_roles:`` -- the ``$terminal`` block scoped by STROKE ROLE.

    A sibling of ``cap_roles:``, one axis over: ``cap_roles`` scopes a role
    block by FRAME, this scopes the *terminal* block by the anatomy role of
    the stroke the terminal
    ends.  It exists because one dial for a whole face is the wrong shape for
    a measured fact -- the population cuts a stem's foot and a bar's end
    square to the frame and leaves the free end of a curve unmeasured -- and
    ``roles: {terminal: ...}`` cannot say two things at once.

    Two closed sets guard it, so a typo is a hard error rather than a silent
    no-op.  **Here**: the keys are the 13 anatomy roles of
    ``model.weight.ROLES`` (DESCRIPTION-SPEC §3.2), which is the same set a
    segment's ``role:`` is drawn from -- a role name that no stroke can carry
    would overlay nothing.  **At resolve time**
    (``resolver/params.terminal_role_overlays``): the parameter names are the
    ``terminal`` block's own entries in ``corpus/params.yaml``, so the
    registry stays the closed set and this file does not restate it.
    """
    out: dict[str, dict[str, float | str]] = {}
    for role, entries in _mapping(data, where).items():
        key = str(role)
        if key not in ROLES:
            raise SchemaError(
                f"{where}/{key}: unknown stroke role.  'terminal_roles:' is "
                f"keyed by the anatomy role of the stroke a terminal ends "
                f"(DESCRIPTION-SPEC §3.2); the roles are {list(ROLES)}")
        entry_body = _mapping(entries, f"{where}/{key}")
        out[key] = {}
        for name, value in entry_body.items():
            at = f"{where}/{key}/{name}"
            out[key][str(name)] = (value if isinstance(value, str)
                                   else _number(value, at))
    return out


def _load_axis_settings(data: object, where: str) -> dict[str, AxisSetting]:
    """``genome.axes: {<axis>: t}`` -- the shared knobs this house turns.

    The key is an axis the registry (``corpus/axes.yaml``) names; the value is
    a coordinate, ``0`` at the 5th percentile of that factor's score over the
    study population and ``1`` at the 95th.  A coordinate outside ``[0, 1]``
    is legal and takes §13.1's marker -- ``"beyond-observed(1.3)"`` -- for the
    same reason a tunable delta outside its envelope does: an excursion is a
    choice, and a choice nobody can see is not one.
    """
    out: dict[str, AxisSetting] = {}
    for name, value in _mapping(data, where).items():
        key = str(name)
        at = f"{where}/{key}"
        if isinstance(value, str):
            match = _BEYOND_OBSERVED.match(value.strip())
            if match is None:
                raise SchemaError(
                    f"{at}: an axis coordinate is a number in [0, 1], "
                    f"optionally written 'beyond-observed(<t>)' outside it; "
                    f"got {value!r}")
            try:
                t = float(match.group(1))
            except ValueError:
                raise SchemaError(
                    f"{at}: beyond-observed(...) takes a number, got "
                    f"{match.group(1)!r}") from None
            if 0.0 <= t <= 1.0:
                raise SchemaError(
                    f"{at}: t = {t} is inside the observed envelope [0, 1], "
                    f"so 'beyond-observed(...)' claims an excursion this "
                    f"genome does not make -- no crying wolf")
            out[key] = AxisSetting(t=t, beyond_observed=True,
                                   source=value.strip())
            continue
        t = _number(value, at)
        if not 0.0 <= t <= 1.0:
            raise SchemaError(
                f"{at}: t = {t} is outside the observed envelope [0, 1].  "
                f"That is legal and never silent: write "
                f"'{key}: \"beyond-observed({t:g})\"'")
        out[key] = AxisSetting(t=t, beyond_observed=False, source=str(value))
    return out


#: A width stated in lowercase stems: ``stems(<k>)``.
_STEMS = re.compile(r"^stems\(\s*([^()]*?)\s*\)$")


def _stem_multiple(value: str, at: str) -> float:
    """The ``k`` of a ``stems(<k>)`` width, refusing any other string."""
    match = _STEMS.match(value.strip())
    if match is None:
        raise SchemaError(
            f"{at}: a width is a number of ems, or a multiple of the "
            f"lowercase stem written 'stems(<k>)'; got {value!r}")
    try:
        k = float(match.group(1))
    except ValueError:
        raise SchemaError(
            f"{at}: stems(...) takes a positive number, got "
            f"{match.group(1)!r}") from None
    if not 0 < k < float("inf"):
        raise SchemaError(f"{at}: stems(...) takes a positive number, got {k:g}")
    return k


def _load_reach(data: object, where: str) -> dict[str, tuple[float, float]]:
    """``reach:`` -- ``{glyph: [left, right]}``, R7's reading of the ink the
    genome's own renderer draws past each glyph's body, in font units
    (``Genome.reach``).  Generated, never authored: two non-negative numbers
    per glyph."""
    body = _mapping(data, where)
    out: dict[str, tuple[float, float]] = {}
    for name, sides in body.items():
        if not isinstance(sides, list) or len(sides) != 2:
            raise SchemaError(f"{where}/{name}: a reach is [left, right] in "
                              f"font units; got {sides!r}")
        left, right = (_number(v, f"{where}/{name}") for v in sides)
        if left < 0 or right < 0:
            raise SchemaError(f"{where}/{name}: a reach is ink drawn past the "
                              f"body and is never negative; got {sides!r}")
        out[str(name)] = (left, right)
    return out


def load_genome(path: Path) -> Genome:
    """Load one genome file (DESCRIPTION-SPEC §6)."""
    where = path.name
    body = _mapping(load_yaml(path), where)
    if "proportions" in body:
        raise SchemaError(
            f"{where}/proportions: the ordinal proportion tiers are retired; "
            f"a genome's width table is `widths:`, keyed by the name the "
            f"corpus states -- a cluster the population isolates or a "
            f"per-glyph width dof (DSL-REVIEW \u00a78 item 6)")
    _keys(body, allowed=("name", "version", "seed", "renderer", "serif",
                         "style", "axes", "metrics",
                         "weights", "widths", "roles", "cap_roles",
                         "terminal_roles", "cap_terminal_roles", "alternates",
                         "counters", "spacing", "kerning", "renderer_params",
                         "derivations", "tunables", "reach"),
          required=("name", "version", "serif", "style", "metrics", "weights",
                    "widths"),
          where=where)
    # THE TWO AXES.  They are
    # independent fields but not independent VALUES: a style word belongs to
    # one side of the serif axis, and a house that claims a serif style
    # without serifs is a taxonomy error, not a style.  The house's CLASS is
    # derived from the pair by ``Genome.style_class`` and declared nowhere.
    serif = _bool(body["serif"], f"{where}/serif")
    style = _enum(body["style"], STYLES, f"{where}/style")
    side = SERIF_STYLES if serif else SANS_STYLES
    if style not in side:
        raise SchemaError(
            f"{where}/style: {style!r} is not a style of a "
            f"{'serif' if serif else 'sans'}; with serif: "
            f"{str(serif).lower()} the styles are {list(side)}")
    metrics_body = _mapping(body["metrics"], f"{where}/metrics")
    _keys(metrics_body, allowed=_METRIC_KEYS, required=_METRIC_KEYS,
          where=f"{where}/metrics")
    weights_body = _mapping(body["weights"], f"{where}/weights")
    #: ``contrast`` is required AFTER the axes are geared: under an axis that
    #: drives ``weights.contrast`` the genome states it as a comment, or pins
    #: it ``off-axis(...)``, exactly as it does a geared role parameter.
    #: ``stress`` is optional: the round's axis tilt in degrees
    #: (``model/weight.py``), and a genome that states none draws the
    #: vertical axis, the identity (``resolver.bridge.stress``).
    _keys(weights_body, allowed=("stem", "contrast", "cap_stem", "stress"),
          required=("stem",),
          where=f"{where}/weights")
    weights: dict[str, float | str] = dict(weights_body)
    widths_body = dict(_mapping(body["widths"], f"{where}/widths"))
    #: ``widths: {scale: 1.1}`` is not a width: it scales the WHITE of every
    #: width, and the resolver applies it (``resolve.drawn_widths``), because
    #: what a width's strokes are is read off the resolved glyphs.  The table
    #: below is the one the file states.  1.0 is the identity, exactly.
    width_scale = _number(widths_body.pop("scale", 1.0), f"{where}/widths/scale")
    if width_scale <= 0:
        raise SchemaError(f"{where}/widths/scale: a width scale is positive; "
                          f"got {width_scale}")
    #: ``i@width: stems(1.175)`` -- a width that is a MULTIPLE OF THE STEM is
    #: stated as one, so that it stays one when the stem moves and
    #: ``widths.scale`` leaves it alone.  Its em value is computed here, from
    #: this file's own ``weights.stem`` and ``metrics.upm``.
    stem_widths = {key: _stem_multiple(value, f"{where}/widths/{key}")
                   for key, value in widths_body.items()
                   if isinstance(value, str)}
    if stem_widths:
        stem = _number(weights.get("stem"), f"{where}/weights/stem")
        upm = _number(metrics_body["upm"], f"{where}/metrics/upm")
        widths_body.update({key: stem_width(k, stem, upm)
                            for key, k in stem_widths.items()})
    roles_body = _mapping(body.get("roles", {}), f"{where}/roles")
    roles: dict[str, dict[str, float | str]] = {}
    for role, entries in roles_body.items():
        entry_body = _mapping(entries, f"{where}/roles/{role}")
        roles[role] = {}
        for name, value in entry_body.items():
            if isinstance(value, str):
                roles[role][name] = value
            else:
                roles[role][name] = _number(value, f"{where}/roles/{role}/{name}")
    cap_roles_body = _mapping(body.get("cap_roles", {}), f"{where}/cap_roles")
    cap_roles: dict[str, dict[str, float | str]] = {}
    for role, entries in cap_roles_body.items():
        entry_body = _mapping(entries, f"{where}/cap_roles/{role}")
        cap_roles[role] = {}
        for name, value in entry_body.items():
            if isinstance(value, str):
                cap_roles[role][name] = value
            else:
                cap_roles[role][name] = _number(value, f"{where}/cap_roles/{role}/{name}")
    #: THE SHARED KNOBS.  The axes are geared HERE, between parsing the role
    #: blocks and building the genome, so that a geared genome is an ordinary
    #: genome: the resolver, the renderers and every test downstream see the
    #: effective number and never learn an axis wrote it.
    axis_settings = _load_axis_settings(body.get("axes", {}), f"{where}/axes")
    axis_driven, axis_pinned = _axes.gear_roles(axis_settings, roles, where,
                                                weights=weights)
    _axes.check_unclaimed_pins(roles, axis_pinned, where)
    _axes.check_unclaimed_pins({"weights": weights}, axis_pinned, where)
    if "contrast" not in weights:
        raise SchemaError(f"{where}/weights: missing required key(s) "
                          f"['contrast'], and no axis this genome sets "
                          f"drives weights.contrast")
    _axes.check_unclaimed_pins(cap_roles, (), f"{where}/cap")
    terminal_roles = _load_terminal_roles(body.get("terminal_roles", {}),
                                          f"{where}/terminal_roles")
    cap_terminal_roles = _load_terminal_roles(
        body.get("cap_terminal_roles", {}), f"{where}/cap_terminal_roles")
    counters_body = _mapping(body.get("counters", {}), f"{where}/counters")
    _keys(counters_body, allowed=("area", "tolerance"), where=f"{where}/counters")
    spacing_body = _mapping(body.get("spacing", {}), f"{where}/spacing")
    _keys(spacing_body, allowed=("method", "area", "depth", "band", "word_space",
                                 # the spacing table: one absolute multiplier per
                                 # frame and side class (ARCHITECTURE section 9)
                                 "x_flat", "x_round", "x_diagonal", "x_open",
                                 "cap_flat", "cap_round", "cap_diagonal", "cap_open",
                                 # a spanning side's (sidebearings.spans_frame)
                                 "spanning"),
          where=f"{where}/spacing")
    kerning_body = _mapping(body.get("kerning", {}), f"{where}/kerning")
    _keys(kerning_body, allowed=("model", "max"), where=f"{where}/kerning")
    renderer_params_body = _mapping(body.get("renderer_params", {}),
                                    f"{where}/renderer_params")
    return Genome(
        name=_string(body["name"], f"{where}/name"),
        version=_int(body["version"], f"{where}/version"),
        metrics={key: _number(metrics_body[key], f"{where}/metrics/{key}")
                 for key in _METRIC_KEYS},
        weights={key: _number(weights[key], f"{where}/weights/{key}")
                 for key in ("stem", "contrast", "cap_stem", "stress")
                 if key in weights},
        widths={key: _number(value, f"{where}/widths/{key}")
                for key, value in widths_body.items()},
        width_scale=width_scale,
        stem_widths=stem_widths,
        axes=axis_settings,
        axis_driven=axis_driven,
        axis_pinned=axis_pinned,
        roles=roles,
        cap_roles=cap_roles,
        terminal_roles=terminal_roles,
        cap_terminal_roles=cap_terminal_roles,
        alternates=_load_alternate_tags(body.get("alternates", ()),
                                    f"{where}/alternates"),
        tunables=_load_tunable_channel(body.get("tunables", {}),
                                       f"{where}/tunables"),
        derivations=_load_derivations(body["derivations"], f"{where}/derivations")
        if "derivations" in body else "as-declared",
        counters={k: _number(v, f"{where}/counters/{k}")
                  for k, v in counters_body.items()},
        spacing=dict(spacing_body),
        kerning=dict(kerning_body),
        renderer_params={k: dict(_mapping(v, f"{where}/renderer_params/{k}"))
                         for k, v in renderer_params_body.items()},
        reach=_load_reach(body.get("reach", {}), f"{where}/reach"),
        seed=_int(body.get("seed", 0), f"{where}/seed"),
        renderer=_string(body.get("renderer", "monoline"), f"{where}/renderer"),
        # THE TWO AXES.  The house's CLASS is derived from them by
        # ``Genome.style_class`` and is declared nowhere, so the crossing of
        # the two happens in one function.
        serif=serif,
        style=style,
    )
