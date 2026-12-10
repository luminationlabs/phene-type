"""Reader for ``observations/bindings.yaml`` -- the binding table.

A description that named a **ledger row** at every value it did not author
would make the corpus depend on the ledger's *namespace*: a replacement ledger
would have to reproduce the key set the corpus cited, which is exactly what
``docs/BOUNDARIES.md`` §2.2 forbids.  The dependency is cut in two:

* at a placement the corpus says ``dof(<feature>)`` and nothing else -- *there
  is a freedom here and it is called X*, which is structure;
* this file says, per feature, **where the number comes from and how it
  binds**, which is provenance, and it sits beside the ledger it
  routes into.

THE FORMS.  Exactly one per entry:

``from: row(M)``
    a DECLARED DOF: neutral from ledger row *M*, and a genome's
    ``tunables: {<feature>: ±delta}`` moves it.
``seed: row(M)`` / ``control: row(M)``
    an unmeasured coarse choice / the authored value that renders a measured
    fact.  A plain number, no genome dial.
``control: row(M)`` with ``correction: <expr>``
    a CORRECTED CONTROL.  The ledger row states the
    POPULATION's number; ``correction:`` says what THIS GENOME's value is, as
    an expression over ``row(<measure>)`` and ``genome(<dial path>)``.  The
    generator evaluates it per genome and states the difference as this
    feature's ``tunables:`` delta (rule R6), so the control reaches the
    ordinary dial channel and nothing else changes.  A correction cannot be
    a ``derive:``, which resolves before any genome exists and must produce
    ONE number.
``measured: row(M)`` (optionally ``by: class``)
    a population fact read straight; with ``by: class`` the row is
    ``kind: norm`` and the genome's own class picks the column.
``measured: row(M)``, ``by: class``, ``correction: genome``
    a class-indexed fact a genome may hold off its own class's column: the
    column is the neutral and the genome's ``tunables: {<feature>: ±delta}``
    moves it, set only by an R5 override in the genome's source spec (a
    subclass reading the class column pools away).  The bare word alone: no
    arithmetic states a subclass, and the column is per class already.

``claim:``, ``domain:`` and ``note:`` carry the citation's own qualifiers,
which is what F5 checks.

SHARED FREEDOMS.  Two glyphs citing the same ``dof(name)``
*is* the statement that they share a freedom -- a structural relation between
letters, like ``alternate-conflicts.yaml``, and therefore corpus.  The binding binds
the name **once**, and where the sharers read different rows it carries a row
per sharer::

    mid_arm_reach: {shared_by: [E, F],
                    from: {E: row(E_mid_arm_reach_over_ink_width),
                           F: row(F_mid_arm_reach_over_ink_width)}}

One dial stays one dial: the genome key is the feature name and its delta
reaches every sharer, off that sharer's own neutral.  ``shared_by:`` never
CREATES the sharing; it is the LINT.  A per-glyph map whose keys are not
exactly ``shared_by:`` is a load ERROR here; the softer mismatches -- a
``shared_by:`` list that does not match the citing glyphs, or a feature two
glyphs cite with no ``shared_by:`` at all -- are findings
:mod:`phene_type.schema.lint` reports, because they need the whole corpus.

CLAIMS.  The audit-only ``evidence:`` keys steer no geometry -- they are the
corpus's *claims* about the population, which F5 checks and nothing reads --
so they live here rather than in the corpus.  ``claims:`` holds each one
verbatim against the YAML path it belongs at, and :func:`inject` puts it back
before the file parses, so every consumer downstream sees the tags as though
the file had written them.  ``asserts:`` is
the one block-level claim that stays in the corpus (S, one line): it names a
population measure rather than a ledger row, it is the only place a
description states a fact it does not itself draw, and BOUNDARIES §2 rule 1
puts that claim in the corpus.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from phene_type.model.errors import SchemaError
from phene_type.model.expr import Call, Name, parse_expr

__all__ = ["BINDINGS_FILENAME", "BindingTable", "FeatureBinding",
           "check_correction", "correction_order", "inject", "ledger_refs",
           "load_bindings"]

#: The table's name beside the ledger.
BINDINGS_FILENAME = "bindings.yaml"

#: The four forms, and whether each one's value is genome-settable.
FORMS = ("from", "seed", "control", "measured")
#: Which ledger kinds each form may draw from.
FORM_KINDS: Mapping[str, tuple[str, ...]] = {
    "from": ("neutral",),
    "seed": ("seed",),
    "control": ("control",),
    "measured": ("universal", "norm"),
}
#: The admission heads a ``from:`` binding may record.
CLAIMS = ("free", "provisional")


@dataclass(frozen=True)
class FeatureBinding:
    """One feature: how it binds, and which row (or row per sharer)."""

    feature: str
    form: str
    #: glyph -> row key.  The empty key is the row every glyph reads.
    rows: Mapping[str, str] = field(default_factory=dict)
    by_class: bool = False
    claim: str | None = None
    domain: str | None = None
    note: str | None = None
    shared_by: tuple[str, ...] = ()
    #: A CORRECTED CONTROL's recipe (generator rule R6): an expression over
    #: ``row(<measure>)``, ``genome(<dial path>)``, arithmetic and literals,
    #: held verbatim and evaluated ONLY by ``tools/generate_genomes.py``, where a genome is in hand.  Never
    #: evaluated at load: a ledger value is one number and this one is not.
    correction: str | None = None

    @property
    def is_dof(self) -> bool:
        """Does a genome's ``tunables:`` channel reach this feature?

        A ``from:`` binding, always -- and a ``control:`` binding that carries
        a ``correction:``, because that is exactly the statement that this
        house's value for the control differs from the population's by
        something the genome knows (§3.F1).  Every other control is a plain
        number with no dial, as it was.
        """
        return self.form == "from" or (self.form == "control"
                                       and self.correction is not None)

    def row_for(self, glyph: str | None, *, where: str) -> str:
        """The ledger row this feature reads, for the glyph citing it."""
        if "" in self.rows:
            return self.rows[""]
        if glyph is not None and glyph in self.rows:
            return self.rows[glyph]
        raise SchemaError(
            f"{where}: dof({self.feature}) is bound per sharer "
            f"({', '.join(sorted(self.rows))}) and {glyph!r} is not one of "
            f"them -- a shared freedom's binding names every glyph that "
            f"shares it")


@dataclass(frozen=True)
class BindingTable:
    """The whole table: the features, and the audit-only claims."""

    features: Mapping[str, FeatureBinding] = field(default_factory=dict)
    claims: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    source: str = ""
    #: feature -> the glyphs that actually cited it, filled in as the corpus
    #: parses.  The ``shared_by:`` lint is this against the declaration, and
    #: it is recorded rather than derived because *the citations are the
    #: sharing* -- the list can only ever be checked against them.
    uses: dict[str, set[str]] = field(default_factory=dict)

    def get(self, feature: str) -> FeatureBinding | None:
        return self.features.get(feature)

    def record_use(self, feature: str, glyph: str | None) -> None:
        """Note that *glyph* cited *feature* (the ledger's ``record_use``'s twin)."""
        if glyph is not None:
            self.uses.setdefault(feature, set()).add(glyph)


# ---------------------------------------------------------------------------
# parsing
# ---------------------------------------------------------------------------

def _row_call(text: object, where: str) -> str:
    """``row(<measure>)`` -- the one leaf a binding's source may be."""
    if not isinstance(text, str):
        raise SchemaError(f"{where}: a binding source is row(<measure>), got "
                          f"{text!r}")
    expr = parse_expr(text.strip(), where=where)
    if not isinstance(expr, Call) or expr.head != "row" or expr.keywords \
            or len(expr.positional) != 1 \
            or not isinstance(expr.positional[0], Name):
        raise SchemaError(f"{where}: a binding source is row(<measure>), got "
                          f"{text!r}")
    return expr.positional[0].text


#: The THREE call heads a ``correction:`` may use.  ``row`` reaches the bound
#: population, exactly as ``derive:`` does; ``genome`` reaches ONE dial of the
#: genome being generated, by its dotted path; ``ledger`` reaches ANOTHER
#: CONTROL ROW's value FOR THIS GENOME -- that row's neutral plus whatever R6
#: or R5 does to it here -- and nothing else.
#: ``ledger`` is the ONE head that makes a correction
#: depend on another correction, so the generator evaluates the corrections in
#: dependency order and a cycle is a load error.
CORRECTION_HEADS = ("row", "genome", "ledger")

#: ``ledger(<row>)``'s own head, kept by name where the ordering code needs it.
LEDGER_HEAD = "ledger"

#: The two n-ary heads a ``correction:`` may use besides the leaves.  A frame
#: LIMIT is a cap and not a replacement -- §7.3 says the ink may not pass the
#: ascender plus overshoot, not that it must reach it -- and a cap cannot be
#: written with ``+ - * /`` alone.  Two heads, each over two expressions.
CORRECTION_FOLDS = ("min", "max")

#: ``correction: genome`` -- the bare word, for a control whose house value is
#: a genome dial that no arithmetic over the population states.  The dial is
#: then set by R5 (a measurement holds a value), naming the row it would have
#: read and the measurement that holds it.
HELD = "genome"


def check_correction(text: object, *, where: str) -> str:
    """Validate a ``correction:`` expression's SHAPE and hand it back verbatim.

    The grammar is ``derive:``'s plus two call heads::

        row(<measure>) | genome(<dial path>) | ledger(<ledger row>)
        | + - * / | ( ) | <number>  | min(a, b) | max(a, b)

    and it is parsed by the very same scanner
    (:func:`phene_type.model.expr.parse_arith`).  ``model/expr.py`` needed no
    change at all: ``.`` and ``$`` are already name characters, so
    ``genome(metrics.ascender)`` and ``genome($junction.limb_gap)`` already
    parsed -- only an evaluator willing to see the head was missing, and that
    evaluator is ``tools/generate_genomes.py``'s, where a genome is in hand.

    Nothing here evaluates: a ledger value is one number and a corrected
    control's is one number PER GENOME, which is precisely why it belongs to
    the generator and not to :func:`resolve_values`.
    """
    from phene_type.model.expr import (                  # local: import cycle
        Attr, Binary, Number, Unary, parse_arith)

    if not isinstance(text, str) or not text.strip():
        raise SchemaError(f"{where}: a correction is an expression over "
                          f"row(...), genome(...) and ledger(...), got "
                          f"{text!r}")
    if text.strip() == HELD:
        # The bare word: "this house's value for the control is a GENOME dial,
        # and what sets it is not arithmetic over the population".  R5 -- a
        # measurement holds a value -- is the generator's rule for those, and
        # the genome carries the row it would have read and the measurement
        # that holds it.  The ledger row still reads the population, which is
        # the whole point: rule 7 is satisfied on the ledger's side either way.
        return HELD
    node = parse_arith(text.strip(), where=where)

    def walk(item: object) -> None:
        if isinstance(item, Number):
            return
        if isinstance(item, Unary):
            return walk(item.operand)
        if isinstance(item, Binary):
            walk(item.left)
            return walk(item.right)
        if isinstance(item, Attr):
            raise SchemaError(
                f"{where}: .{item.name}(...) is not a correction: postfix -- "
                f"a correction is evaluated against ONE genome, so a class "
                f"column would be asking the population a question the genome "
                f"has already answered")
        if isinstance(item, Call) and item.head in CORRECTION_FOLDS:
            if item.keywords or len(item.positional) != 2:
                raise SchemaError(f"{where}: {item.head}(...) takes exactly "
                                  f"two expressions")
            for argument in item.positional:
                walk(argument)
            return
        if not isinstance(item, Call) or item.head not in CORRECTION_HEADS:
            raise SchemaError(
                f"{where}: a correction's leaf is "
                f"{' or '.join(f'{h}(<name>)' for h in CORRECTION_HEADS)}, "
                f"folded by {' or '.join(CORRECTION_FOLDS)}; got {item!r}")
        if item.keywords or len(item.positional) != 1 \
                or not isinstance(item.positional[0], Name):
            raise SchemaError(f"{where}: {item.head}(...) takes exactly one "
                              f"name")

    walk(node)
    return text.strip()


def ledger_refs(text: str, *, where: str = "correction") -> tuple[str, ...]:
    """Every ``ledger(<row>)`` key a correction reaches, in source order.

    The reader the ORDERING uses: a correction that names another control's
    row cannot be evaluated before that row's own correction is.  A bare
    ``correction: genome`` reaches nothing.
    """
    from phene_type.model.expr import (                  # local: import cycle
        Binary, Number, Unary, parse_arith)

    if not isinstance(text, str) or text.strip() in ("", HELD):
        return ()
    out: list[str] = []

    def walk(item: object) -> None:
        if isinstance(item, Number):
            return
        if isinstance(item, Unary):
            return walk(item.operand)
        if isinstance(item, Binary):
            walk(item.left)
            return walk(item.right)
        if isinstance(item, Call):
            if item.head == LEDGER_HEAD and len(item.positional) == 1 \
                    and isinstance(item.positional[0], Name):
                out.append(item.positional[0].text)
                return
            for argument in item.positional:
                walk(argument)
        return

    walk(parse_arith(text.strip(), where=where))
    return tuple(out)


def correction_order(table: "BindingTable", ledger) -> tuple[str, ...]:
    """The features carrying a ``correction:``, in DEPENDENCY order.

    ``ledger(<row>)`` is the only term that makes one correction depend on
    another, so this is a topological sort over those references and nothing
    else.  It is also where the two load errors the head can raise live:

    * a ``ledger(<row>)`` naming a row that is not a ``kind: control`` -- a
      seed, a neutral, a measured row.  Those rows have no house value to
      reach: their number is the population's, which is what ``row(<key>)``
      already says, and the message says so;
    * a CYCLE.  A ledger row whose value depends on its own is not a value,
      and the offending rows are named rather than iterated to a fixed point.

    A reference to a control row with NO correction is legal and is a leaf:
    that row's genome value simply IS its ledger value, plus whatever R5
    holds for it in the genome being generated.
    """
    features = {name: entry for name, entry in
                getattr(table, "features", {}).items()
                if entry.form == "control" and entry.correction}
    # row key -> the control feature bound to it, for every control binding.
    by_row: dict[str, str] = {}
    for name, entry in sorted(getattr(table, "features", {}).items()):
        if entry.form == "control" and "" in entry.rows:
            by_row.setdefault(entry.rows[""], name)

    edges: dict[str, tuple[str, ...]] = {}
    for name, entry in sorted(features.items()):
        where = f"{getattr(table, 'source', BINDINGS_FILENAME)}/{name}/correction"
        deps: list[str] = []
        for key in ledger_refs(entry.correction, where=where):
            row = None if ledger is None else ledger.get(key)
            if row is None:
                raise SchemaError(
                    f"{where}: ledger({key}) names no ledger row")
            if row.kind != "control":
                raise SchemaError(
                    f"{where}: ledger({key}) names a {row.kind} row, and only "
                    f"a control has a house value to reach.  A {row.kind}'s "
                    f"number is the POPULATION's, which is what row({key}) "
                    f"already says -- write row({key})")
            if key == entry.rows.get(""):
                raise SchemaError(
                    f"{where}: ledger({key}) is this row's own key; a value "
                    f"that depends on itself is not a value")
            dependency = by_row.get(key)
            if dependency is not None and dependency in features:
                deps.append(dependency)
        edges[name] = tuple(deps)

    order: list[str] = []
    state: dict[str, int] = {}

    def visit(name: str, stack: tuple[str, ...]) -> None:
        mark = state.get(name, 0)
        if mark == 2:
            return
        if mark == 1:
            loop = list(stack[stack.index(name):]) + [name]
            raise SchemaError(
                f"{getattr(table, 'source', BINDINGS_FILENAME)}: the "
                f"correction: expressions cycle through ledger(): "
                f"{' -> '.join(loop)}.  A ledger row whose value depends on "
                f"its own has no value, and the generator evaluates the "
                f"corrections in dependency order or not at all")
        state[name] = 1
        for dependency in edges[name]:
            visit(dependency, stack + (name,))
        state[name] = 2
        order.append(name)

    for name in sorted(edges):
        visit(name, ())
    return tuple(order)


def _feature(name: str, body: object, *, where: str) -> FeatureBinding:
    if not isinstance(body, dict):
        raise SchemaError(f"{where}: a binding is a mapping, got "
                          f"{type(body).__name__}")
    allowed = set(FORMS) | {"by", "claim", "correction", "domain", "note",
                            "shared_by"}
    unknown = sorted(set(body) - allowed)
    if unknown:
        raise SchemaError(f"{where}: unknown key(s) {unknown}; allowed are "
                          f"{sorted(allowed)}")
    forms = [form for form in FORMS if form in body]
    if len(forms) != 1:
        raise SchemaError(f"{where}: a binding states exactly one of "
                          f"{list(FORMS)}, got {forms or 'none'}")
    form = forms[0]
    source = body[form]
    if isinstance(source, dict):
        if not source:
            raise SchemaError(f"{where}/{form}: an empty per-sharer map binds "
                              f"nothing")
        rows = {str(glyph): _row_call(value, f"{where}/{form}/{glyph}")
                for glyph, value in source.items()}
    else:
        rows = {"": _row_call(source, f"{where}/{form}")}

    shared_by = body.get("shared_by", ())
    if shared_by and (not isinstance(shared_by, list)
                      or not all(isinstance(item, str) for item in shared_by)):
        raise SchemaError(f"{where}/shared_by: a list of glyph names")
    shared_by = tuple(str(item) for item in shared_by)
    if "" not in rows and sorted(rows) != sorted(shared_by):
        raise SchemaError(
            f"{where}: a per-sharer binding names {sorted(rows)} and "
            f"shared_by: says {sorted(shared_by)}.  The list is the LINT of "
            f"the map, so the two say the same glyphs or the binding is "
            f"wrong")

    by_class = False
    if "by" in body:
        if body["by"] != "class":
            raise SchemaError(f"{where}/by: the only grain is 'class', got "
                              f"{body['by']!r}")
        if form != "measured":
            raise SchemaError(f"{where}/by: 'by: class' says the ROW is "
                              f"class-indexed, which only a measured: binding "
                              f"reads")
        by_class = True
    claim = body.get("claim")
    if claim is not None:
        if claim not in CLAIMS:
            raise SchemaError(f"{where}/claim: unknown admission {claim!r}; "
                              f"allowed are {list(CLAIMS)}")
        if form != "from" and not (form == "control"
                                   and body.get("correction")):
            raise SchemaError(f"{where}/claim: an admission citation belongs to "
                              f"a declared DOF -- a from: binding, or a "
                              f"control: binding with "
                              f"a correction:, which reaches the same dial "
                              f"channel and so passes the same §2.9 gate")
    for key in ("domain", "note"):
        if key in body and not isinstance(body[key], str):
            raise SchemaError(f"{where}/{key}: expected a string")
    correction = body.get("correction")
    if correction is not None and form == "measured":
        if not by_class or correction != HELD or "" not in rows:
            raise SchemaError(
                f"{where}/correction: on a measured: binding a correction: is "
                f"the bare word 'genome' on a by: class row read by every "
                f"glyph alike -- a genome holding its own class's column off "
                f"by a delta its source spec states; got {correction!r}")
        return FeatureBinding(feature=name, form=form, rows=rows,
                              by_class=by_class, claim=claim,
                              domain=body.get("domain"), note=body.get("note"),
                              shared_by=shared_by, correction=correction)
    if correction is not None:
        if form != "control":
            raise SchemaError(
                f"{where}/correction: a correction: says how THIS GENOME's "
                f"value for a control differs from the population's, so it "
                f"belongs to a control: binding and to nothing else")
        if "" not in rows:
            raise SchemaError(
                f"{where}/correction: a per-sharer control has one dial and "
                f"several rows, so its correction has no single neutral to "
                f"stand against")
        correction = check_correction(correction, where=f"{where}/correction")
    return FeatureBinding(feature=name, form=form, rows=rows,
                          by_class=by_class, claim=claim,
                          domain=body.get("domain"), note=body.get("note"),
                          shared_by=shared_by, correction=correction)


def load_bindings(path: Path | str) -> BindingTable:
    """Load the binding table.  A missing file is an empty table, not an error.

    Empty is the honest reading for a corpus that cites no ``dof(...)``, and
    it is what lets the generator run against a tree that has no table yet.
    """
    from phene_type.schema.loader import load_yaml       # local: import cycle

    path = Path(path)
    if not path.exists():
        return BindingTable(source=str(path))
    raw = load_yaml(path)
    where = path.name
    if raw is None:
        return BindingTable(source=str(path))
    if not isinstance(raw, dict):
        raise SchemaError(f"{where}: expected a mapping, got "
                          f"{type(raw).__name__}")
    unknown = sorted(set(raw) - {"bindings", "claims"})
    if unknown:
        raise SchemaError(f"{where}: unknown top-level key(s) {unknown}; the "
                          f"table is 'bindings:' and 'claims:'")
    body = raw.get("bindings") or {}
    if not isinstance(body, dict):
        raise SchemaError(f"{where}/bindings: expected a mapping")
    features = {str(name): _feature(str(name), entry,
                                    where=f"{where}/bindings/{name}")
                for name, entry in body.items()}
    claims = raw.get("claims") or {}
    if not isinstance(claims, dict):
        raise SchemaError(f"{where}/claims: expected a mapping of corpus file "
                          f"-> YAML path -> the evidence value")
    for file, entries in claims.items():
        if not isinstance(entries, dict):
            raise SchemaError(f"{where}/claims/{file}: expected a mapping of "
                              f"YAML path -> the evidence value")
    return BindingTable(features=features, claims=claims, source=str(path))


# ---------------------------------------------------------------------------
# putting the audit-only claims back
# ---------------------------------------------------------------------------

def inject(body: object, table: BindingTable, relative: str) -> object:
    """Write this file's audit-only ``evidence:`` values back into *body*.

    The warrants live in the table rather than in the corpus; every consumer
    downstream -- the loader, F5, the F6 census, F10 -- wants to see them at
    their own sites, and putting them back before anything parses is what
    keeps this a *relocation* rather than a rewrite of six modules.  The path
    is the YAML path the key belongs at, so a claim that addresses nothing is
    an error rather than a silently dropped warrant.
    """
    entries = table.claims.get(relative)
    if not entries:
        return body
    for path, value in entries.items():
        node: Any = body
        steps = str(path).split("/")
        if steps[-1] != "evidence":
            raise SchemaError(f"{table.source}/claims/{relative}/{path}: a "
                              f"claim addresses an 'evidence' key")
        for step in steps[:-1]:
            if isinstance(node, list):
                try:
                    node = node[int(step)]
                except (ValueError, IndexError):
                    node = None
            elif isinstance(node, dict):
                node = node.get(step)
            else:
                node = None
            if node is None:
                raise SchemaError(
                    f"{table.source}/claims/{relative}: the path {path!r} "
                    f"addresses nothing in {relative} -- a warrant whose site "
                    f"is gone warrants nothing")
        if not isinstance(node, dict):
            raise SchemaError(f"{table.source}/claims/{relative}/{path}: the "
                              f"site is not a mapping")
        if "evidence" in node:
            raise SchemaError(
                f"{relative}: {path} already carries an evidence: key.  After "
                f"the corpus holds no audit-only warrant any more, so this "
                f"is the older spelling meeting its own relocation")
        node["evidence"] = value
    return body
