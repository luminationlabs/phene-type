"""The §10.7 coarse-vocabulary linter (F4).

DESCRIPTION-SPEC §10.7: "literals use a coarse vocabulary -- multiples of
0.05, symbolic refs, and $role.params.  A finer literal is legal only when it
records a measured structural fact of the letterform CLASS ... stated in a
comment".

Two rules, because v1 and v2 disagree about comments -- deliberately, and the
linter reports under both:

``rule="spec-10.7"`` (the default)
    a comment that records the measurement or the derivation makes a fine
    literal legal, exactly as §10.7 says.
``rule="v2"``
    evidence in a YAML **comment** is not a tag and counts for nothing: only
    an ``evidence:`` tag justifies a fine literal.

``gate=True`` makes every finding an error; both rules are report-only
otherwise.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, Mapping, Sequence

import yaml

from phene_type.model.description import Corpus, Character, Alternate
from phene_type.model.errors import Diagnostic
from phene_type.model.placement import DIRECTION_WORDS, PlacementValue
from phene_type.schema.validate_constructs import walk_placements

__all__ = [
    "COARSE_STEP",
    "DOCUMENTATION_MARKERS",
    "LintReport",
    "attached_comment",
    "documents_a_fact",
    "lint",
    "locate_scalars",
    "on_grid",
]

#: §10.7's coarse vocabulary: multiples of 0.05.
COARSE_STEP = 0.05
#: All-caps tokens by which a v1 comment claims to record a measurement or a
#: derivation.  §10.7 admits the *fact*, not any particular word, so the set is
#: the corpus's own vocabulary; ``rule="v2"`` ignores comments entirely.
DOCUMENTATION_MARKERS = ("BANDED", "DERIVED", "FACT", "FREE", "INVARIANT",
                         "MEASURED", "NORM")
#: An in-comment derivation: "h = 0.5*v, forced", "DERIVED: h = 0.50 - v/2".
_EQUATION = re.compile(r"\b[hv]\s*=")
#: Frame-structural numbers: the ink limits and the centre line.
_FRAME_NUMBERS = (0.0, 0.5, 1.0)
#: A source text that is arithmetic rather than a name (v2.1.1): the token
#: pass leaves frame positions legal only when addressed by token.
_NUMERAL = re.compile(r"^-?[0-9.]+$")
#: The token that names each (axis, frame number), for the finding's hint.
_FRAME_TOKEN_FOR = {("h", 0.0): "left", ("h", 1.0): "right",
                    ("v", 0.0): "bottom", ("v", 1.0): "top",
                    ("left", 0.0): "left", ("left", 1.0): "right",
                    ("right", 0.0): "left", ("right", 1.0): "right",
                    ("top", 0.0): "bottom", ("top", 1.0): "top",
                    ("bottom", 0.0): "bottom", ("bottom", 1.0): "top"}


def on_grid(value: float, step: float = COARSE_STEP, tolerance: float = 1e-9) -> bool:
    """Is this literal on the coarse lattice?"""
    return abs(value / step - round(value / step)) <= tolerance


# ---------------------------------------------------------------------------
# source locations and comments
# ---------------------------------------------------------------------------

def locate_scalars(text: str) -> dict[tuple, int]:
    """Map each YAML path to the 0-based source line of its value.

    The linter needs a line number to quote and, under ``rule="spec-10.7"``,
    to find the comment attached to a literal.  ``yaml.compose`` keeps the
    marks the loader throws away.
    """
    out: dict[tuple, int] = {}

    def walk(node: yaml.Node, path: tuple) -> None:
        if isinstance(node, yaml.MappingNode):
            for key_node, value_node in node.value:
                child = path + (key_node.value,)
                out[child] = value_node.start_mark.line
                walk(value_node, child)
        elif isinstance(node, yaml.SequenceNode):
            for index, item in enumerate(node.value):
                child = path + (index,)
                out[child] = item.start_mark.line
                walk(item, child)

    root = yaml.compose(text, Loader=yaml.SafeLoader)
    if root is not None:
        walk(root, ())
    return out


def attached_comment(lines: Sequence[str], index: int) -> str:
    """The comment attached to one source line: trailing plus continuations.

    A continuation is a comment-only line indented past the commented line's
    own indent -- the corpus's own convention (y's crotch, j's tail).  Comment
    lines *above* a value are deliberately not attached: file headers would
    then justify every literal beneath them, which is precisely the state
    §10.7 exists to end.
    """
    if not 0 <= index < len(lines):
        return ""
    line = lines[index]
    if "#" not in line:
        return ""
    code, _, comment = line.partition("#")
    if _quoted(code):
        return ""
    indent = len(line) - len(line.lstrip(" "))
    parts = [comment]
    for follower in lines[index + 1:]:
        stripped = follower.strip()
        if not stripped.startswith("#"):
            break
        if len(follower) - len(follower.lstrip(" ")) <= indent:
            break
        parts.append(stripped[1:])
    return " ".join(parts)


def _quoted(text: str) -> bool:
    """Is the ``#`` inside a quoted scalar rather than starting a comment?"""
    return text.count('"') % 2 == 1 or text.count("'") % 2 == 1


def documents_a_fact(comment: str) -> bool:
    """§10.7's exception: does this comment record a measurement or derivation?"""
    if not comment:
        return False
    if any(marker in comment for marker in DOCUMENTATION_MARKERS):
        return True
    return bool(_EQUATION.search(comment))


# ---------------------------------------------------------------------------
# the census
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class LintReport:
    """What one lint run found, in two metrics kept distinct."""

    findings: tuple[Diagnostic, ...] = ()
    #: F6 column 1 -- *marked* placements: a bare number with no frame meaning,
    #: no derivation, no relation and no evidence tag.  Target 0.
    marks: int = 0
    #: F6 column 2 -- the audit's unit: non-frame numbers, however dressed.
    non_frame: int = 0
    #: v2.1.1: frame positions written as numerals instead of frame tokens
    #: (`left`/`right`/`bottom`/`top`/`centre`).  Target 0: after the token
    #: pass a description contains no numerals at all.
    numeric_frame: int = 0
    off_grid: int = 0
    undocumented: int = 0
    seeds: int = 0
    tunables: int = 0
    unprobed_tunables: int = 0
    provisionals: int = 0
    #: The ledger's own columns (§8).  ``unmeasured`` is the marks debt,
    #: conserved and honest; ``controls`` is reported with its ``aims_at``
    #: coverage, never gated.
    ledger_rows: int = 0
    unmeasured: int = 0
    #: Alternates marked ``disabled: true`` -- described forms no
    #: genome may select -- and the seed rows that only they read.  Its own
    #: column, because a parked row is neither a debt (it left ``unmeasured``)
    #: nor a closure (it is still a guess, still in the ledger, still carrying
    #: the ``refused:`` line that turned it back).  It is the number further
    #: population work is meant to make fall.
    disabled_alternates: int = 0
    parked_rows: int = 0
    controls: int = 0
    controls_live: int = 0
    #: How many of the ledger's
    #: numbers the ledger COMPUTES rather than states.  ``derived_controls``
    #: carry a ``derive:`` expression over population rows; ``row_read``
    #: neutrals carry no value at all and read their own row's mean at the
    #: ledger's precision.  Both are must-not-fall columns in spirit -- the
    #: direction of travel is toward the ledger stating nothing it can compute
    #: -- but neither is gated, because what is computable is a fact about the
    #: population and not a debt of the corpus.
    row_read: int = 0
    derived_controls: int = 0
    #: The other side of the same question: how many of the
    #: ledger's numbers an AGENT chose -- every ``seed``, and every ``control``
    #: with no ``derive:`` -- and, of those, how many carry a recorded
    #: ``refused:`` against how many have never been put to the population at
    #: all.  ``authored`` falls when a probe lands; ``untried`` is the honest
    #: remainder, and a rising ``untried`` means a number was added without
    #: trying to measure it.  Report-only, like the two columns above it.
    authored_ledger: int = 0
    authored_refused: int = 0
    authored_untried: int = 0
    #: Rows still stating a number with the probe that would close them named
    #: in ``pending:`` -- the audit's *prose-derived-pending* column.  It is a
    #: COUNTDOWN: every probe that lands takes one off it, and nothing but a
    #: new row shape may put one on.
    pending_rows: int = 0
    #: Rows a probe can never close, because the difference is a genome dial
    #: or a frame limit.  Decision 3's class (c): they leave the ledger by
    #: becoming genome overrides, not by being measured.
    genome_owed: int = 0
    #: F6's ``unobserved-envelope`` column (§13.1): the
    #: style carriers -- registry role parameters, positions and classtable
    #: entries -- that declare ``envelope: unobserved``.  It exposes which
    #: style knobs are observation-grounded and which are constructor-fitted.
    #: **Must not grow**; it shrinks as the probe wishlist is worked.
    unobserved_envelopes: int = 0
    #: How many of those carriers bind a PROXY row rather than the quantity
    #: itself (§4.3).  Reported beside the column it qualifies, because a
    #: proxy-bound envelope is weaker evidence than an observed one and the
    #: count would otherwise read as if all bindings were equal.
    proxy_envelopes: int = 0

    #: Numbers found in ``corpus/params.yaml``.  The registry is corpus data,
    #: which BOUNDARIES §1 calls number-free, and this column is the ratchet
    #: that says so on every run.  It must be 0.
    registry_magnitudes: int = 0
    #: ``meets:``, one column set.  The columns exist because every census
    #: must see all declaration sites or it is a census of a subset -- a
    #: generator's sites included.  The split is by SEAT, because a seat is
    #: the fact the block adds; the two tangent columns are the two readings
    #: of one statement.  **Report-only**, all of them.
    meets_axis: int = 0
    meets_rail: int = 0
    meets_along: int = 0
    meets_inside: int = 0
    meets_tangent: int = 0
    meets_angle: int = 0
    #: Blocks that state WHERE ROUND the host the member leaves it.
    #: Its own column and not folded into ``meets_axis``, because ``around:``
    #: is the one key of the block that PLACES the node -- a census that
    #: counted it as a seat would say six nodes are seated and not say that
    #: six positions are declared.
    meets_around: int = 0
    #: ``terminals:``.  Two columns because the block states two facts, and a
    #: census must see every declaration site of each.  ``authored_planes``
    #: counts
    #: the ends whose plane the corpus states as structure (an ``auto`` end is
    #: not counted: it states nothing); ``stops`` counts the ends that say a
    #: stroke stops at a meeting.  Both read the AUTHORED body, like every
    #: other column, so ``w``'s mirrored ``ne`` and ``W``'s whole derived pair
    #: are counted once, in ``w``.
    authored_planes: int = 0
    stops: int = 0
    #: ``width:``.  Three columns, one per form the grammar allows, and
    #: together they are the whole of the corpus's width statements.
    #: ``widths_like`` counts
    #: relations (they cost the genome nothing), ``widths_cluster`` the
    #: members of a group the population isolates, ``widths_dof`` the per-glyph
    #: width freedoms.  Read off the AUTHORED body like every other column, so
    #: an alternate that states its own width is counted beside its letter's.
    widths_like: int = 0
    widths_cluster: int = 0
    widths_dof: int = 0
    #: Report-only: ends whose plane the corpus authors
    #: as structure and whose genome ALSO names a plane for that stroke's
    #: role.  The corpus wins; this is how many times a genome's word was
    #: overruled.  Per genome, like ``genome overrides``.
    terminal_conflicts: Mapping[str, int] = field(default_factory=dict)
    ports: int = 0
    identity_citations: int = 0
    #: ``taper:`` is an ``Edge`` field and ``about:`` a ``construction:``
    #: field, and both would be invisible to the census unless the walk were
    #: extended.  Both **report-only** at 0: a new column earns its gate by
    #: being read, not by being armed.  ``tapers`` counts DECLARATIONS, not
    #: executions -- a
    #: house may set a taper DOF to 1.0 through a ``tunables:`` delta and draw
    #: a parallel-sided stroke with only a ``taper-inert`` warning, which is
    #: correct (four of 72 faces draw the exclamation's bar that way) and
    #: means the count is read as "how many descriptions state a taper".
    tapers: int = 0
    turns_in_place: int = 0
    #: ``tangent:`` is a ``Node`` field and would be
    #: invisible to the census unless the walk were extended.
    #: **Report-only**: a new column earns its gate by being read, not by
    #: being armed.  It counts
    #: DECLARATIONS -- how many descriptions state where a curve's terminal
    #: points -- and a description that leaves the direction to the chord
    #: rule, which is every other one, is counted nowhere.
    terminal_tangents: int = 0
    #: ``ends: circular`` is an ``Edge`` field and would be invisible to the
    #: census unless the walk were extended.  **Report-only**, like the two
    #: columns above: it counts the s-curves whose free-end spans the
    #: description states are drawn as circular arcs.
    circular_ends: int = 0
    #: F6's per-genome ``beyond-observed`` column (§13.1): how many declarers
    #: a genome's tunable deltas land outside their own observed envelope.
    #: **Reported, never gated** -- an excursion is a fact about a genome, not
    #: a debt of the corpus, so it has no baseline to grow past.
    beyond_observed: Mapping[str, int] = field(default_factory=dict)
    #: The per-genome OVERRIDE column: a
    #: shipped genome is generated from the population, and an override is
    #: legal only while it names the row it would have read and the
    #: measurement that holds it.  The count is the length of that genome's
    #: source spec's ``overrides:`` block (``genomes/sources/<name>.yaml``,
    #: with its ``extends:`` chain merged), which is the file the generator
    #: reads -- not a re-parse of the generated genome, because two readers of
    #: the same fact are two places for it to disagree.
    #:
    #: **Reported, never gated**, and for a sharper reason than
    #: ``beyond-observed``'s: the number that ought to fall is not this one
    #: but the number of *no-row* overrides, and that falls when a probe lands
    #: rather than when anyone edits a genome.  Arming a ratchet here would
    #: reward moving an override's reason rather than closing it.  Empty when
    #: no source spec exists, which is what a third party's own genome looks
    #: like.
    genome_overrides: Mapping[str, int] = field(default_factory=dict)
    by_file: Mapping[str, int] = field(default_factory=dict)
    marks_by_file: Mapping[str, int] = field(default_factory=dict)

    def summary(self) -> str:
        return (f"{self.undocumented} undocumented off-grid literal(s) of "
                f"{self.off_grid} off-grid; {self.non_frame} non-frame values; "
                f"{self.numeric_frame} numeric frame reference(s); "
                f"{self.marks} unexplained marks; {self.seeds} default seeds, "
                f"{self.tunables} tunables ({self.unprobed_tunables} unprobed), "
                f"{self.provisionals} provisionals; "
                f"ledger {self.ledger_rows} row(s), {self.unmeasured} unmeasured, "
                f"{self.disabled_alternates} disabled alternate(s) "
                f"({self.parked_rows} seed(s) parked), "
                f"{self.controls} control(s) ({self.controls_live} aiming at a "
                f"live measure, {self.derived_controls} derived), "
                f"{self.row_read} row-read neutral(s), "
                f"authored {self.authored_ledger} "
                f"(refused {self.authored_refused}, "
                f"untried {self.authored_untried}), "
                f"{self.pending_rows} pending, {self.genome_owed} genome-owed; "
                f"{self.unobserved_envelopes} unobserved "
                f"envelope(s), {self.proxy_envelopes} proxy-bound; "
                f"registry walked, {self.registry_magnitudes} magnitude(s); "
                f"{self.meets_axis + self.meets_rail + self.meets_along + self.meets_inside} "
                f"meets ({self.meets_axis} axis, {self.meets_rail} rail, "
                f"{self.meets_along} along, {self.meets_inside} inside), "
                f"{self.meets_tangent} tangent(s), "
                f"{self.meets_angle} angle(s), "
                f"{self.meets_around} around, "
                f"{self.authored_planes} authored plane(s), "
                f"{self.stops} stop(s), "
                f"{self.widths_like + self.widths_cluster + self.widths_dof} "
                f"width(s) ({self.widths_like} like, "
                f"{self.widths_cluster} cluster, {self.widths_dof} dof), "
                f"{self.ports} port-junction(s), "
                f"{self.identity_citations} identity citation(s); "
                f"{self.tapers} taper(s), "
                f"{self.turns_in_place} turn(s) in place, "
                f"{self.terminal_tangents} terminal tangent(s), "
                f"{self.circular_ends} circular end(s)"
                + ("; beyond-observed "
                   + ", ".join(f"{name} {count}" for name, count
                               in sorted(self.beyond_observed.items()))
                   if self.beyond_observed else "")
                + ("; terminal conflicts "
                   + ", ".join(f"{name} {count}" for name, count
                               in sorted(self.terminal_conflicts.items()))
                   if self.terminal_conflicts else "")
                + ("; genome overrides "
                   + ", ".join(f"{name} {count}" for name, count
                               in sorted(self.genome_overrides.items()))
                   if self.genome_overrides else ""))


def _shared_freedoms(corpus) -> list[Diagnostic]:
    """The ``shared_by:`` lint.

    *Two glyphs citing the same* ``dof(name)`` *is* the statement that they
    share a freedom -- so the citations are the authority and ``shared_by:`` is
    the declaration checked against them, never the other way round.  Two
    findings, both report-only:

    ``undeclared-sharing``
        a feature more than one glyph cites, whose binding declares no
        sharers.  It works -- one row, both glyphs -- but the sharing is a
        structural claim about the two letters and nothing says it out loud.
    ``shared-by-mismatch``
        the declared sharers and the citing glyphs are different sets.  The
        stronger half of the rule -- a per-sharer ``from:`` map whose keys are
        not exactly ``shared_by:`` -- is a load ERROR in
        :mod:`phene_type.schema.bindings`, because a row that addresses nobody
        cannot be resolved at all.
    """
    table = getattr(corpus, "bindings", None)
    if table is None:
        return []
    # A binding can only be checked against the glyphs this corpus LOADED.  A
    # test sandbox, or any partial corpus, holds a handful of letters, and a
    # sharer that is simply not present said nothing to disagree with.
    loaded = {Path(letter.source_path).stem
              for letter in corpus.characters.values() if letter.source_path}
    out: list[Diagnostic] = []
    for feature, glyphs in sorted(getattr(table, "uses", {}).items()):
        binding = table.get(feature)
        if binding is None:
            continue
        declared = set(binding.shared_by) & (loaded or set(binding.shared_by))
        if not declared:
            if len(glyphs) > 1:
                out.append(Diagnostic(
                    "info", "undeclared-sharing",
                    f"bindings.yaml/{feature}",
                    f"{len(glyphs)} glyphs cite dof({feature}) "
                    f"({', '.join(sorted(glyphs))}) and the binding declares no "
                    f"shared_by:.  The citations ARE the sharing; the list is "
                    f"what says so where a reader can see it"))
            continue
        if declared != set(glyphs):
            out.append(Diagnostic(
                "info", "shared-by-mismatch",
                f"bindings.yaml/{feature}",
                f"shared_by: says {sorted(declared)} and the corpus cites "
                f"dof({feature}) from {sorted(glyphs)}.  The corpus is the "
                f"authority: the list is a lint of it"))
    return out


def _literals(letter: Character) -> Iterator[tuple[str, str, tuple, PlacementValue]]:
    """Every authored placement with the YAML path that located it."""
    for alternate_name, alternate in sorted(letter.alternates.items()):
        assert isinstance(alternate, Alternate)
        for where, value in walk_placements(alternate, nested=False):
            # §8.0's counting rule: the census reads the AUTHORED body.  A
            # generated element restates its source's number and carries its
            # source's evidence; counting it would charge one fact twice.
            if any(where.startswith(generated)
                   for generated in alternate.generated):
                continue
            yield alternate_name, where, _yaml_path(alternate_name, where), value


def _block_evidence(letter: Character) -> Iterator[object]:
    """Authored evidence that rides a *block* rather than a placement.

    F6 counts authored tags, and a tag on an ``attach:`` band, a ``same:``
    ratio, a ``relations:`` entry, a generator or an ``asserts:`` line is as
    authored as one on a coordinate -- a's own attachment band carries one the
    census would otherwise never see.
    """
    for claim in letter.asserts:
        yield claim.evidence
    if letter.construction is not None:
        yield from letter.construction.evidence
        for override in sorted(letter.construction.overrides.values(),
                               key=lambda o: o.target):
            yield from override.evidence
    for _name, alternate in sorted(letter.alternates.items()):
        for _edge_id, edge in sorted(alternate.edges.items()):
            yield from edge.evidence
            for block in edge.meets:
                yield from block.evidence
            if edge.same is not None:
                yield from edge.same.ratio_evidence
            if edge.symmetry is not None:
                yield from edge.symmetry.evidence
                for override in edge.symmetry.overrides:
                    yield from override.evidence
        if alternate.symmetry is not None:
            yield from alternate.symmetry.evidence
            for override in alternate.symmetry.overrides:
                yield from override.evidence
        for relation in alternate.relations:
            yield from relation.evidence
        for use in alternate.uses:
            yield from use.evidence
            for override in sorted(use.overrides.values(), key=lambda o: o.target):
                yield from override.evidence


def _all_overrides(letter: Character):
    """Every ``overrides:`` entry of a letter, from all four declaration sites."""
    if letter.construction is not None:
        yield from letter.construction.overrides.values()
    for _name, alternate in sorted(letter.alternates.items()):
        if alternate.construction is not None:
            yield from alternate.construction.overrides.values()
        for use in alternate.uses:
            yield from use.overrides.values()


def _yaml_path(alternate_name: str, where: str) -> tuple:
    """Turn a model ``where`` into the YAML path :func:`locate_scalars` keys by."""
    parts: list[object] = ["alternates", alternate_name]
    for token in where.split("/"):
        if token.endswith("]") and "[" in token:
            head, _, index = token[:-1].partition("[")
            parts.append(head)
            parts.append(int(index))
        else:
            parts.append(token)
    return tuple(parts)


def genome_override_count(name: str) -> int | None:
    """How many dials one genome's source spec OVERRIDES, or ``None``.

    Reads ``genomes/sources/<name>.yaml`` and follows
    its ``extends:`` chain, because a spec that inherits another's overrides
    carries them: `test-double-storey` is `neutral-grotesque` plus one tag, and
    its override count is `neutral-grotesque`'s.  An entry whose body is
    ``null`` DROPS an inherited override and is not counted.

    ``None`` -- not 0 -- when there is no spec, so lint can tell a genome
    nobody generates from a genome that overrides nothing.
    """
    from phene_type.schema.loader import genome_sources_root, load_yaml

    root = genome_sources_root()
    seen: set[str] = set()
    merged: dict[str, object] = {}
    chain: list[str] = [name]
    while chain:
        current = chain.pop()
        if current in seen:
            break                                  # a cycle is not our error
        seen.add(current)
        path = root / f"{current}.yaml"
        if not path.is_file():
            return None if current == name else _merged_count(merged)
        body = load_yaml(path) or {}
        parent = body.get("extends")
        if parent:
            chain.append(str(parent))
            pending = [(current, body)]
            # walk to the root first, then apply children over parents
            while chain:
                nxt = chain.pop()
                if nxt in seen:
                    break
                seen.add(nxt)
                npath = root / f"{nxt}.yaml"
                if not npath.is_file():
                    break
                nbody = load_yaml(npath) or {}
                pending.append((nxt, nbody))
                if nbody.get("extends"):
                    chain.append(str(nbody["extends"]))
            for _label, layer in reversed(pending):
                _apply(merged, layer)
            return _merged_count(merged)
        _apply(merged, body)
        return _merged_count(merged)
    return _merged_count(merged)


def _apply(merged: dict, body: dict) -> None:
    for dial, entry in (body.get("overrides") or {}).items():
        if entry is None:
            merged.pop(dial, None)
        else:
            merged[dial] = entry


def _merged_count(merged: dict) -> int:
    return len(merged)


def lint(corpus: Corpus, *, gate: bool = False, rule: str = "spec-10.7",
         genomes: "Sequence[object]" = ()) -> LintReport:
    """Run the coarse-vocabulary linter over a corpus.

    ``gate`` promotes every finding from warning to error.  ``rule`` selects
    §10.7's comment exception (``"spec-10.7"``) or v2's tags-only reading
    (``"v2"``).
    ``genomes`` fills F6's per-genome ``beyond-observed`` column (§13.1): it is
    reported and never gated, because a creative excursion is legal, visible
    and a property of the genome rather than a debt of the corpus.
    """
    if rule not in ("spec-10.7", "v2"):
        raise ValueError(f"unknown lint rule {rule!r}")
    severity = "error" if gate else "warning"
    findings: list[Diagnostic] = []
    marks = non_frame = off_grid = undocumented = numeric_frame = 0
    seeds = tunables = unprobed = provisionals = 0
    ports = identity_citations = 0
    meets_by_seat = {"axis": 0, "rail": 0, "along": 0, "inside": 0}
    meets_tangent = meets_angle = meets_around = 0
    authored_planes = stops = 0
    widths_by_kind = {"like": 0, "cluster": 0, "dof": 0}
    tapers = turns_in_place = terminal_tangents = circular_ends = 0
    by_file: dict[str, int] = {}
    marks_by_file: dict[str, int] = {}

    for name, letter in sorted(corpus.characters.items()):
        if letter.advance_only:
            continue
        # The letter's own width, plus any alternate that states one of
        # its own (the tailed l, `like(j)`).  The space is skipped with the
        # rest of the advance-only glyphs above: it draws no ink and its width
        # is the loader's placeholder, not a statement the corpus makes.
        widths_by_kind[letter.width.kind] += 1
        for _vname, _alternate in sorted(letter.alternates.items()):
            if _alternate.width is not None:
                widths_by_kind[_alternate.width.kind] += 1
        lines = letter.source_text.splitlines()
        locations = locate_scalars(letter.source_text) if letter.source_text else {}
        # Declaration sites an unextended walk would not see.  Read off the
        # AUTHORED body, exactly as every
        # other column is: a alternate whose edges are GENERATED restates its
        # source's declarations and carries its source's evidence, so counting
        # it would charge one fact twice (§8.0's counting rule, the same rule
        # `_literals` applies placement by placement).
        for _vname, _alternate in sorted(letter.alternates.items()):
            if "edges" in _alternate.generated:
                continue
            for _nid, _node in sorted(_alternate.nodes.items()):
                if _node.tangent is not None:
                    terminal_tangents += 1
            for _nid, _spec in sorted(_alternate.terminals.items()):
                if f"nodes/{_nid}" in _alternate.generated:
                    continue            # a mirror's image, counted at its source
                if _spec.finish is not None \
                        and _spec.finish.reference != "auto":
                    authored_planes += 1
                if _spec.stop:
                    stops += 1
            for _eid, _edge in sorted(_alternate.edges.items()):
                for _block in _edge.meets:
                    meets_by_seat[_block.seat] += 1
                    if _block.tangent:
                        meets_tangent += 1
                    if _block.angle is not None:
                        meets_angle += 1
                    if _block.around is not None:
                        meets_around += 1
                if _edge.taper is not None:
                    tapers += 1
                if _edge.ends is not None:
                    circular_ends += 1
            for _use in _alternate.uses:
                ports += len(_use.ports)
            if _alternate.construction is not None \
                    and _alternate.construction.about == "extent":
                turns_in_place += 1
        if letter.construction is not None \
                and letter.construction.about == "extent":
            turns_in_place += 1
        identity_citations += sum(
            1 for _o in _all_overrides(letter) if _o.identity is not None)
        counted: set[int] = set()
        for tag in _block_evidence(letter):
            if id(tag) in counted:
                continue
            counted.add(id(tag))
            if tag.kind == "default":
                seeds += 1
            elif tag.kind == "provisional":
                provisionals += 1
        for alternate_name, where, path, value in _literals(letter):
            at = f"{name}/{alternate_name}/{where}"
            for tag in value.evidence:
                # A sibling ``evidence:`` covers every axis of one placement
                # (§2.1), so the same tag object reaches h and v; the census
                # counts *authored tags*, not the components they justify.
                if id(tag) in counted:
                    continue
                counted.add(id(tag))
                if tag.kind == "default":
                    seeds += 1
                elif tag.kind == "provisional":
                    provisionals += 1
            if value.kind == "tunable":
                tunables += 1
                if not any(tag.kind == "free" for tag in value.evidence):
                    unprobed += 1
            if value.kind == "norm" and getattr(value.form, "dial",
                                                None) is not None:
                # a class-indexed placement whose binding gives the genome a
                # dial off its column: a declared DOF probed by its own row,
                # counted as the class-indexed swell is
                tunables += 1
            if value.kind == "scaled" and getattr(value.form, "times_tunable",
                                                  None) is not None:
                # §7.2: g's and j's tail depths are declared DOFs written on a
                # scaled ref's multiplier.  F6 counts every declared DOF
                # wherever it is written -- the same rule counter neutrals,
                # `camber:` and `angle:` follow, applied to the one style
                # parameter that nests a scalar.
                tunables += 1
                if not any(getattr(tag, "kind", None) == "free"
                           for tag in value.form.times_tunable.evidence):
                    unprobed += 1
            if value.kind == "ink":
                # And inside an `ink(...)`, for exactly the reason the two
                # branches above give.  The question mark's crest is
                # `ink(tunable(hook_top, ...))` -- an ink target whose height
                # is a house choice -- and a census that stopped at the outer
                # head would have missed it.
                inner = getattr(value.form, "inner", None)
                if inner is not None and inner.kind == "tunable":
                    tunables += 1
                    if not any(getattr(tag, "kind", None) == "free"
                               for tag in inner.evidence):
                        unprobed += 1
                # ... and a scaled ref's multiplier inside an `ink(...)`: the
                # plus sign's upright and the circumflex's apex and feet are
                # `ink({ref: cap_height, times: dof(...)})`, the same declared
                # DOF as the scaled branch above wrapped in an ink claim.
                elif inner is not None and inner.kind == "scaled" and getattr(
                        inner.form, "times_tunable", None) is not None:
                    tunables += 1
                    if not any(getattr(tag, "kind", None) == "free"
                               for tag in inner.form.times_tunable.evidence):
                        unprobed += 1
            if value.kind == "step" and getattr(value.form, "operator",
                                                None) == "partway":
                # A share is a declared DOF inside partway(), the same rule
                # again (R's, P's and D's `round_bowl`).
                share = getattr(value.form, "reference", None)
                if share is not None and share.kind == "tunable":
                    tunables += 1
                    if not any(getattr(tag, "kind", None) == "free"
                               for tag in share.evidence):
                        unprobed += 1
            if value.kind == "ink_inset":
                # A FREE reach is a declared DOF inside ink_inset(), the same
                # rule again (the s's upper terminal).
                reach = getattr(value.form, "reach", None)
                if reach is not None and reach.kind == "tunable":
                    tunables += 1
                    if not any(getattr(tag, "kind", None) == "free"
                               for tag in reach.evidence):
                        unprobed += 1
            if value.kind == "offset":
                # w's vertex spread is declared INSIDE an offset(), and F6
                # counts every declared DOF wherever it is written -- the same
                # rule the scaled-ref multiplier above follows.  A census that
                # stopped at the outer head would be a census of a subset.
                inner = getattr(value.form, "inner", None)
                if inner is not None and inner.kind == "tunable":
                    tunables += 1
                    if not any(getattr(tag, "kind", None) == "free"
                               for tag in inner.evidence):
                        unprobed += 1
            if value.kind != "number":
                continue
            if (value.source or "") in DIRECTION_WORDS:
                # §3.9: `vertical` is a frame DIRECTION addressed by name, the
                # same kind of thing `left` and `top` are one axis over, so it
                # is neither an off-grid literal nor a numeric frame reference.
                continue
            if value.origin is not None:
                # A joined value is a ledger row read
                # through a reference, not a number the description authors.
                # The census counts AUTHORED magnitudes, and F10 owns the
                # gate; the relocated number is counted in the ledger census.
                continue
            number = value.number
            assert number is not None
            if number in _FRAME_NUMBERS:
                if _NUMERAL.match(value.source or ""):
                    # v2.1.1: the position is frame-structural, but it is
                    # written as arithmetic rather than addressed by name.
                    # The five-word vocabulary (`left`/`right`/`bottom`/`top`/
                    # `centre`) says the same thing without a numeral, so a
                    # numeral here is a finding: after the token pass the
                    # descriptions carry no digits at all.
                    #
                    # This is UNREACHABLE from a corpus file and the column
                    # is zero by construction, which is the stronger form of
                    # the same rule: a bare numeral at a
                    # coordinate states no domain and does not load at all
                    # (`placement-without-domain`).  `left` and `axis(0.0)`
                    # are two different claims, and the one numeral could not
                    # choose between them.  The branch stays because the
                    # census column does, and because a generated value can
                    # still arrive here carrying a numeral for a source.
                    numeric_frame += 1
                    line = locations.get(path)
                    location = (f"{at} (line {line + 1})" if line is not None
                                else at)
                    token = _FRAME_TOKEN_FOR.get(
                        (where.rsplit("/", 1)[-1], number),
                        "centre" if number == 0.5 else None)
                    hint = f"; write {token!r}" if token else ""
                    findings.append(Diagnostic(
                        severity, "numeric-frame-reference", location,
                        f"{value.source} is a frame position written as a "
                        f"numeral; frame references are addressed by token"
                        f"{hint} (v2.1.1)"))
                continue
            non_frame += 1
            by_file[name] = by_file.get(name, 0) + 1
            if not value.evidence:
                marks += 1
                marks_by_file[name] = marks_by_file.get(name, 0) + 1
            if on_grid(number):
                continue
            off_grid += 1
            line = locations.get(path)
            comment = attached_comment(lines, line) if line is not None else ""
            tagged = any(tag.justifies_off_grid for tag in value.evidence)
            records_a_fact = documents_a_fact(comment)
            if tagged or (rule == "spec-10.7" and records_a_fact):
                continue
            undocumented += 1
            source = letter.source_path or name
            location = f"{at} (line {line + 1})" if line is not None else at
            if records_a_fact and rule == "v2":
                findings.append(Diagnostic(
                    severity, "evidence-in-comment", location,
                    f"{number} is off the 0.05 grid and its only justification "
                    f"is a comment; evidence in a YAML comment is not a tag and "
                    f"counts for nothing -- state it as evidence:"))
            else:
                findings.append(Diagnostic(
                    severity, "coarse-literal", location,
                    f"{number} is off the 0.05 grid with no evidence tag"
                    + ("" if rule == "v2" else " and no comment recording a "
                       "measurement or a derivation")
                    + f" (§10.7; {source})"))
        for alternate_name, alternate in sorted(letter.alternates.items()):
            for counter_id, counter in sorted(alternate.counters.items()):
                # An aperture's `neutral:` is a declared DOF too, and
                # F6 counts every declared DOF wherever it is written.
                neutral = counter.neutral
                if neutral is None:
                    continue
                tunables += 1
                if not any(getattr(tag, "kind", None) == "free"
                           for tag in getattr(neutral, "evidence", ())):
                    unprobed += 1
            for node_id, spec in sorted(alternate.terminals.items()):
                # A free end's `finish: {swell:}` is a declared DOF too (a
                # class-indexed norm row is a column, not a DOF, and is not
                # -- unless its binding gives the genome a dial off that
                # column, which is a DOF probed by its own row)
                finish = spec.finish
                swell = getattr(finish, "swell_tunable", None)
                if getattr(swell, "dial", None) is not None:
                    tunables += 1
                    continue
                if swell is None or not hasattr(swell, "evidence"):
                    continue
                tunables += 1
                if not any(getattr(tag, "kind", None) == "free"
                           for tag in swell.evidence):
                    unprobed += 1
            for edge_id, edge in sorted(alternate.edges.items()):
                if any(f"edges/{edge_id}".startswith(g)
                       for g in alternate.generated):
                    # §8.0's counting rule (ledger 19), which the placement
                    # walk above already applies and this loop did not:
                    # parenright's taper is parenleft's, restated by a
                    # `construction:`, and counting it would name one
                    # declaration twice.
                    continue
                if edge.taper is not None and edge.taper.tunable is not None:
                    # And so is a member's `taper:`.
                    tunables += 1
                    if not any(getattr(tag, "kind", None) == "free"
                               for tag in edge.taper.tunable.evidence):
                        unprobed += 1
                if edge.camber is not None:
                    if edge.camber.tunable is not None:
                        # So is a limb's `camber:`.
                        tunables += 1
                        if not any(getattr(tag, "kind", None) == "free"
                                   for tag in edge.camber.tunable.evidence):
                            unprobed += 1
                    # ...and the ratio is an authored number, so §10.7's
                    # coarse-vocabulary rule binds it exactly as it binds a
                    # placement: a fine value needs a tag that RECORDS A
                    # MEASUREMENT.  `free()` alone does not -- it admits the
                    # DOF, it does not measure it -- which is why seven's bow
                    # carries its measured row as well.
                    ratio = float(edge.camber.ratio)
                    tags = tuple(edge.camber.evidence) + tuple(
                        getattr(edge.camber.tunable, "evidence", ())
                        if edge.camber.tunable is not None else ())
                    # Once the neutral lives on a ledger
                    # row, the row owns the vocabulary question -- a MEASURED
                    # row carries what it measures, and F11 checks the kind.
                    # §10.7's coarse-literal rule binds authored numerals,
                    # and there is none here.
                    # A bow written as a LEDGER REFERENCE
                    # (`control(...)`, `observed(...)`, `seed(...)`) is joined
                    # exactly as a value-free `tunable(...)` is -- the numeral
                    # in the description is a row's name, and the row owns the
                    # vocabulary question.  The parenthesis is one such: its
                    # bow is a control, because the population's own bow row is
                    # an INK reach and `camber:` deviates a centreline.
                    joined = ((edge.camber.tunable is not None
                               and getattr(edge.camber.tunable, "origin", None)
                               is not None)
                              or getattr(edge.camber, "origin", None) is not None)
                    if ratio and not joined and not on_grid(ratio) and not any(
                            tag.justifies_off_grid for tag in tags):
                        findings.append(Diagnostic(
                            severity, "coarse-bow",
                            f"{name}/{alternate_name}/edges/{edge_id}/camber",
                            f"{ratio} is off the 0.05 grid and carries no tag "
                            f"recording a measurement (§10.7)"))
                if edge.angle is not None and edge.angle.tunable is not None:
                    # §3.2's angle carries a tunable too, and F6 counts every
                    # declared DOF -- k's arm angle is as much a style knob as
                    # a placement is (§2.9).
                    tunables += 1
                    if not any(tag.kind == "free"
                               for tag in edge.angle.tunable.evidence):
                        unprobed += 1
                if edge.angle is None or edge.angle.degrees is None:
                    continue
                degrees = edge.angle.degrees
                if abs(degrees - round(degrees)) <= 1e-9:
                    continue
                if (edge.angle.tunable is not None
                        and getattr(edge.angle.tunable, "origin", None)
                        is not None):
                    continue        # §1.1: the ledger row owns the vocabulary
                if any(tag.justifies_off_grid or tag.kind == "free"
                       for tag in edge.angle.evidence):
                    continue
                findings.append(Diagnostic(
                    severity, "coarse-angle",
                    f"{name}/{alternate_name}/edges/{edge_id}/angle",
                    f"{degrees} is not a whole number of degrees and carries no "
                    f"evidence (§3.2)"))
    findings.extend(_shared_freedoms(corpus))
    ledger = getattr(corpus, "observations", None)
    ledger_rows = unmeasured = controls = controls_live = 0
    row_read = derived_controls = pending_count = genome_owed = 0
    authored_ledger = authored_refused = authored_untried = 0
    from phene_type.schema.ledger_check import (disabled_alternates as _disabled,
                                                parked_rows as _parked)

    disabled_count = len(_disabled(corpus))
    parked = frozenset(_parked(corpus))
    parked_count = len(parked)
    if ledger is not None:
        from phene_type.schema.evidence_check import load_wide

        counts = ledger.by_kind()
        ledger_rows = len(ledger)
        unmeasured = sum(1 for key, row in ledger.rows.items()
                         if row.kind == "seed" and key not in parked)
        controls = counts.get("control", 0)
        row_read = len(ledger.row_read_neutrals())
        derived_controls = len(ledger.derived_controls())
        pending_count = len(ledger.pending_rows())
        authored_ledger = len(ledger.authored_rows())
        authored_refused = len(ledger.refused_rows())
        authored_untried = len(ledger.untried_rows())
        genome_owed = sum(1 for row in ledger.rows.values()
                          if row.reason and not row.pending)
        try:
            wide = load_wide()
        except Exception:                # pragma: no cover - artifact missing
            wide = None
        if wide is not None:
            controls_live = sum(1 for row in ledger.rows.values()
                                if row.kind == "control"
                                and wide.row(row.aims_at or "") is not None)
    excursions: dict[str, int] = {}
    if genomes:
        from phene_type.schema.envelopes import beyond_observed_count
        from phene_type.schema.evidence_check import load_wide

        try:
            wide = load_wide()
        except Exception:                # pragma: no cover - artifact missing
            wide = None
        for genome in genomes:
            excursions[genome.name] = beyond_observed_count(corpus, genome, wide)
    # The conflict column, on the same per-genome footing as `beyond-observed`.
    conflicts: dict[str, int] = {}
    if genomes:
        from phene_type.schema.validate_constructs import terminal_policy_conflicts

        conflicts = {genome.name: len(terminal_policy_conflicts(corpus, genome))
                     for genome in genomes}
    overrides: dict[str, int] = {}
    if genomes:
        overrides = {genome.name: count
                     for genome in genomes
                     for count in [genome_override_count(genome.name)]
                     if count is not None}
    # §13.1's other census column: which style carriers are observation-
    # grounded and which are constructor-fitted.  Registry-side, so it is read
    # from the registry rather than counted over the descriptions.
    from phene_type.schema.envelopes import registry_carriers

    carriers = registry_carriers(corpus)
    unobserved_envelopes = sum(1 for c in carriers if c.envelope.unobserved)
    proxy_envelopes = sum(1 for c in carriers if c.envelope.proxy)
    # And the registry itself, walked for numbers.  Reported rather than
    # gated here -- `phene-type ledger --gate` and `validate` own the gate --
    # but reported on every run, because "number-free" is a claim and a claim
    # nobody counts is a claim nobody keeps.
    from phene_type.schema.loader import corpus_root
    from phene_type.schema.magnitudes import registry_magnitudes as _registry_mag

    registry_mag = len(_registry_mag(corpus_root() / "params.yaml"))
    return LintReport(findings=tuple(findings), beyond_observed=excursions,
                      genome_overrides=overrides,
                      ledger_rows=ledger_rows, unmeasured=unmeasured,
                      disabled_alternates=disabled_count,
                      parked_rows=parked_count,
                      controls=controls, controls_live=controls_live,
                      row_read=row_read, derived_controls=derived_controls,
                      authored_ledger=authored_ledger,
                      authored_refused=authored_refused,
                      authored_untried=authored_untried,
                      pending_rows=pending_count, genome_owed=genome_owed,
                      unobserved_envelopes=unobserved_envelopes,
                      proxy_envelopes=proxy_envelopes,
                      registry_magnitudes=registry_mag,
                      marks=marks, non_frame=non_frame,
                      numeric_frame=numeric_frame,
                      meets_axis=meets_by_seat["axis"],
                      meets_rail=meets_by_seat["rail"],
                      meets_along=meets_by_seat["along"],
                      meets_inside=meets_by_seat["inside"],
                      meets_tangent=meets_tangent, meets_angle=meets_angle,
                      meets_around=meets_around,
                      authored_planes=authored_planes, stops=stops,
                      widths_like=widths_by_kind["like"],
                      widths_cluster=widths_by_kind["cluster"],
                      widths_dof=widths_by_kind["dof"],
                      terminal_conflicts=conflicts,
                      ports=ports,
                      identity_citations=identity_citations,
                      tapers=tapers, turns_in_place=turns_in_place,
                      terminal_tangents=terminal_tangents,
                      circular_ends=circular_ends,
                      off_grid=off_grid, undocumented=undocumented, seeds=seeds,
                      tunables=tunables, unprobed_tunables=unprobed,
                      provisionals=provisionals,
                      by_file=dict(sorted(by_file.items())),
                      marks_by_file=dict(sorted(marks_by_file.items())))
