"""The corpus cites ``dof(name)``, and the binding is the ledger's.

The corpus does not depend on the ledger's namespace: a description says
*there is a freedom here and it is called X* and nothing else, and
``observations/bindings.yaml`` says where X's number comes from.
These are the tests that keep it true.

The RATCHET is the first one: no ledger row key and no population measure name
may appear anywhere in a glyph file.  It is a whole-vocabulary sweep
rather than a spot check, because the failure mode it closes is a *single*
citation creeping back and re-coupling the two tiers.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml

from phene_type.model.errors import SchemaError
from phene_type.schema import loader
from phene_type.schema.bindings import BindingTable, load_bindings

REPO = Path(__file__).resolve().parents[1]
CORPUS = REPO / "corpus"
LEDGER = REPO / "observations" / "observed.yaml"
BINDINGS = REPO / "observations" / "bindings.yaml"
DOMAINS = REPO / "refdata" / "wide" / "domains.json"

#: ``asserts:`` is the one block-level claim the corpus keeps.  It names a
#: POPULATION measure, never a ledger row, and BOUNDARIES §2 rule 1 puts that
#: claim in the corpus -- so the ratchet reads round it.
CLAIM_BLOCK = "asserts"
#: The citation heads that are retired from a placement.
RETIRED = ("control", "free", "norm", "observed", "provisional", "sample",
           "seed", "tunable")


def _glyph_files() -> list[Path]:
    return sorted(p for p in CORPUS.rglob("*.yaml") if p.parent != CORPUS)


def _scalars(node, path="", skip=CLAIM_BLOCK):
    """Every string in a parsed corpus file, with its YAML path."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key == skip:
                continue
            yield from _scalars(value, f"{path}/{key}", skip)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _scalars(value, f"{path}/{index}", skip)
    elif isinstance(node, str):
        yield path, node


#: A name is written where it stands as a whole run of these characters: the
#: sweeps below read a name as cited only where neither neighbour extends it.
_NAME_RUN = re.compile(r"[A-Za-z0-9_@]+")


def _names_cited(vocabulary: set[str]) -> list[str]:
    """Every ``file/path: name`` where a name of ``vocabulary`` is written.

    Every name is itself one run of ``_NAME_RUN``'s characters, so a name
    bounded on both sides by a character outside the run is exactly a whole
    run: one tokenisation per scalar and a set intersection read what a
    bounded search per name per scalar read, at one pass instead of one per
    name.
    """
    unrunnable = sorted(n for n in vocabulary if not _NAME_RUN.fullmatch(n))
    assert unrunnable == [], (
        "a name holds a character the run excludes, so the sweep cannot "
        f"read it as one run: {unrunnable}")
    offences: list[str] = []
    for path in _glyph_files():
        body = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for where, text in _scalars(body):
            for key in sorted(vocabulary.intersection(_NAME_RUN.findall(text))):
                offences.append(f"{path.name}{where}: {key}")
    return offences


@pytest.fixture(scope="module")
def row_keys() -> set[str]:
    ledger = yaml.safe_load(LEDGER.read_text(encoding="utf-8"))
    return set(ledger["observations"])


@pytest.fixture(scope="module")
def measures() -> set[str]:
    return set(json.loads(DOMAINS.read_text(encoding="utf-8"))["measures"])


@pytest.fixture(scope="module")
def table() -> BindingTable:
    return load_bindings(BINDINGS)


# ---------------------------------------------------------------------------
# the ratchet
# ---------------------------------------------------------------------------

def test_no_ledger_row_name_in_a_glyph_file(row_keys):
    """THE RATCHET.  Not one ledger key is written in corpus/.

    This is BOUNDARIES §2.2's goal made mechanical.  The corpus names no key
    at all, so a replacement ledger has no key set to reproduce and the
    residue that rule tracks is zero **by construction** rather than by a
    shrinking count.
    """
    offences = _names_cited(row_keys)
    assert offences == [], (
        "a ledger row name is written in the corpus again -- GR-2 moved every "
        "citation to observations/bindings.yaml so that the corpus does not "
        "depend on the ledger's namespace:\n  " + "\n  ".join(offences))


def test_no_population_measure_name_in_a_glyph_file(measures):
    """The same sweep over every population measure, ``asserts:`` aside."""
    offences = _names_cited(measures)
    assert offences == [], (
        "a population measure is named at a placement:\n  "
        + "\n  ".join(offences))


def test_asserts_is_the_one_claim_the_corpus_keeps():
    """S's ``asserts:`` line survives, and it is the only one of its kind."""
    keeps = {path.stem: (yaml.safe_load(path.read_text(encoding="utf-8")) or {})
             for path in _glyph_files()}
    with_asserts = {name: body[CLAIM_BLOCK] for name, body in keeps.items()
                    if CLAIM_BLOCK in body}
    assert sorted(with_asserts) == ["S"]
    assert with_asserts["S"] == ["universal(S_base_over_crown)"]


def test_no_retired_citation_head_at_a_placement():
    """None of the eight retired heads is written in the corpus."""
    offences: list[str] = []
    for path in _glyph_files() + [CORPUS / "params.yaml"]:
        body = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for where, text in _scalars(body):
            for head in RETIRED:
                if re.search(rf"\b{head}\(", text):
                    offences.append(f"{path.name}{where}: {head}(")
    assert offences == [], "\n  ".join(offences)


def test_no_yaml_evidence_key_left_in_the_corpus():
    """Ruling 2: the 40 audit-only warrants moved to the binding table."""
    offences = []
    for path in sorted(CORPUS.rglob("*.yaml")):
        body = yaml.safe_load(path.read_text(encoding="utf-8")) or {}

        def walk(node, at=""):
            if isinstance(node, dict):
                for key, value in node.items():
                    if key == "evidence":
                        offences.append(f"{path.name}{at}/evidence")
                    walk(value, f"{at}/{key}")
            elif isinstance(node, list):
                for index, value in enumerate(node):
                    walk(value, f"{at}/{index}")

        walk(body)
    assert offences == []


# ---------------------------------------------------------------------------
# the table itself
# ---------------------------------------------------------------------------

def test_every_binding_is_cited_and_every_dof_is_bound(table):
    """The table and the corpus name exactly the same features."""
    corpus = loader.load_corpus()
    cited = set(corpus.bindings.uses)
    assert cited == set(table.features), (
        f"bound but never cited: {sorted(set(table.features) - cited)}; "
        f"cited but unbound would have failed the load")


def test_shared_by_matches_the_citing_glyphs(table):
    """The list is the LINT of the citations, and they agree."""
    corpus = loader.load_corpus()
    for feature, binding in table.features.items():
        if binding.shared_by:
            assert set(binding.shared_by) == corpus.bindings.uses[feature]


def test_the_five_shared_freedoms_are_declared(table):
    """The five shared freedoms, bound once each.

    Four carry a row PER SHARER, because each sharer reads its own glyph's
    measurement of the same quantity.  The fifth, `math_axis`, carries ONE
    row for both sharers, which is the stronger statement and the one
    Phase 8 batch 3 set out to make: the plus sign and the less-than sign
    are drawn about a single measured line, not about two parallel ones.
    The tilde does not cite it: its wave crosses half-way between its own
    crest and trough (2026-12-10).
    """
    shared = {name: sorted(entry.shared_by)
              for name, entry in table.features.items() if entry.shared_by}
    assert shared == {
        "dot_stack_gap": ["colon", "semicolon"],
        "dot_stack_top": ["colon", "semicolon"],
        "dot_top": ["exclam", "question"],
        # Phase 8 batch 3: the equals sign is drawn ABOUT the axis rather
        # than ON it -- its two bars sit half a measured gap either side --
        # so it reads the axis through the ledger's two derived controls and
        # does not cite the freedom.
        "math_axis": ["less", "plus"],
        "mid_arm_reach": ["E", "F"],
    }
    one_row = {"math_axis"}
    for name, entry in table.features.items():
        if not entry.shared_by:
            continue
        if name in one_row:
            assert list(entry.rows) == [""], name
        else:
            assert sorted(entry.rows) == sorted(entry.shared_by)


def test_each_sharer_keeps_its_own_neutral(table):
    """E and F share one dial and read different rows -- which is the point.

    A binding that bound the name to ONE row would move one of the two
    letters' ink by 0.031 of its own width.  This is the assertion that says
    the rule was implemented and not approximated.
    """
    entry = table.features["mid_arm_reach"]
    assert entry.rows["E"] == "E_mid_arm_reach_over_ink_width"
    assert entry.rows["F"] == "F_mid_arm_reach_over_ink_width"
    ledger = loader.load_corpus().observations
    assert ledger.get(entry.rows["E"]).value != ledger.get(entry.rows["F"]).value


def test_one_dial_stays_one_dial():
    """A genome's ``tunables:`` key reaches every sharer, off its own neutral."""
    corpus = loader.load_corpus()
    seen: dict[str, set[float]] = {}
    for name, letter in corpus.characters.items():
        for value in _tunables(letter):
            seen.setdefault(value.name, set()).add(round(value.default, 6))
    assert len(seen["mid_arm_reach"]) == 2, (
        "E and F cite one feature name and must keep two neutrals")


def _tunables(obj, memo=None):
    from phene_type.model.placement_constructs import Tunable

    memo = set() if memo is None else memo
    if id(obj) in memo:
        return
    memo.add(id(obj))
    if isinstance(obj, Tunable):
        yield obj
    if isinstance(obj, (list, tuple)):
        for item in obj:
            yield from _tunables(item, memo)
        return
    if isinstance(obj, dict):
        for item in obj.values():
            yield from _tunables(item, memo)
        return
    for slot in getattr(obj, "__dataclass_fields__", {}):
        yield from _tunables(getattr(obj, slot), memo)


# ---------------------------------------------------------------------------
# the loader's own rules
# ---------------------------------------------------------------------------

def _table(body: str) -> BindingTable:
    import io
    from phene_type.schema import bindings as module

    path = Path(REPO / "observations" / "bindings.yaml")
    raw = yaml.safe_load(body)
    features = {name: module._feature(name, entry, where=f"t/{name}")
                for name, entry in (raw.get("bindings") or {}).items()}
    return BindingTable(features=features, claims=raw.get("claims") or {},
                        source=str(path))


def test_a_binding_states_exactly_one_form():
    with pytest.raises(SchemaError, match="exactly one of"):
        _table("bindings: {x: {from: row(a), seed: row(b)}}")
    with pytest.raises(SchemaError, match="exactly one of"):
        _table("bindings: {x: {claim: free}}")


def test_a_per_sharer_map_must_match_shared_by():
    with pytest.raises(SchemaError, match="the LINT of the map"):
        _table("bindings: {x: {shared_by: [a], "
               "from: {a: row(p), b: row(q)}}}")
    ok = _table("bindings: {x: {shared_by: [a, b], "
                "from: {a: row(p), b: row(q)}}}")
    assert ok.features["x"].rows == {"a": "row(p)".replace("row(", "")
                                     .rstrip(")"), "b": "q"}


def test_by_class_is_only_for_a_measured_binding():
    with pytest.raises(SchemaError, match="measured: binding"):
        _table("bindings: {x: {from: row(a), by: class}}")


def test_a_class_indexed_row_takes_a_genome_dial_by_the_bare_word():
    """``correction: genome`` on a ``measured: ... by: class`` binding lets a
    genome hold its own class's column off by a delta its source spec
    states (2026-12-09); any other spelling of it there is refused."""
    entry = _table("bindings: {x: {measured: row(a), by: class, "
                   "correction: genome}}").features["x"]
    assert entry.form == "measured" and entry.by_class
    assert entry.correction == "genome" and not entry.is_dof
    with pytest.raises(SchemaError, match="the bare word 'genome'"):
        _table("bindings: {x: {measured: row(a), correction: genome}}")
    with pytest.raises(SchemaError, match="the bare word 'genome'"):
        _table("bindings: {x: {measured: row(a), by: class, "
               "correction: 'row(a) * 2'}}")


def test_a_claim_belongs_to_a_declared_dof():
    with pytest.raises(SchemaError, match="a from: binding"):
        _table("bindings: {x: {seed: row(a), claim: free}}")


def test_a_sharer_that_is_not_in_the_map_is_an_error():
    entry = _table("bindings: {x: {shared_by: [a, b], "
                   "from: {a: row(p), b: row(q)}}}").features["x"]
    with pytest.raises(SchemaError, match="is not one of"):
        entry.row_for("c", where="t")


def test_an_unbound_dof_is_refused(tmp_path):
    """A freedom with no binding has no value, and says so."""
    from phene_type.model.placement import joining, parse_placement

    ledger = loader.load_corpus().observations
    with joining(ledger, "x", BindingTable(source="t")):
        with pytest.raises(SchemaError, match="unbound-freedom"):
            parse_placement("dof(nothing_binds_this)", axis="v", where="t")


def test_a_claim_whose_site_is_gone_is_refused():
    from phene_type.schema.bindings import inject

    table = BindingTable(claims={"x.yaml": {"nowhere/evidence": "default"}},
                         source="t")
    with pytest.raises(SchemaError, match="addresses nothing"):
        inject({"here": {}}, table, "x.yaml")


def test_the_shared_by_lint_fires_on_a_mismatch():
    """The soft half of the rule: the corpus is the authority, lint says so."""
    from dataclasses import replace

    from phene_type.schema.lint import _shared_freedoms

    corpus = loader.load_corpus()
    table = corpus.bindings
    entry = table.features["mid_arm_reach"]
    doctored = dict(table.features)
    doctored["mid_arm_reach"] = replace(entry, shared_by=("E", "F", "H"))
    findings = _shared_freedoms(
        replace(corpus, bindings=replace(table, features=doctored)))
    assert [f.code for f in findings] == ["shared-by-mismatch"]


def test_the_shipped_table_is_quiet():
    from phene_type.schema.lint import _shared_freedoms

    assert _shared_freedoms(loader.load_corpus()) == []


# ---------------------------------------------------------------------------
# `ledger(<row>)`, the correction's third call head
# ---------------------------------------------------------------------------
#
# The rule: a control's `correction:` may reach ANOTHER control row's
# genome-corrected value, evaluated in the generator only, in dependency
# order, and a cycle is a load error.  These are the rules that come with
# the head.

def test_the_ledger_head_parses_beside_row_and_genome():
    from phene_type.schema.bindings import check_correction, ledger_refs

    text = check_correction(
        "(1 - genome(widths.a@width)) + ledger(G_spur_control) * row(x_row)",
        where="t")
    assert ledger_refs(text, where="t") == ("G_spur_control",)


def test_a_correction_with_no_ledger_term_reaches_nothing():
    from phene_type.schema.bindings import ledger_refs

    assert ledger_refs("min(row(a), genome(b))", where="t") == ()
    assert ledger_refs("genome", where="t") == ()


def test_the_corpus_surface_never_sees_the_head():
    """A placement is every corpus scalar's door, and `ledger()` is not one.

    The head lives in ``bindings.yaml``'s ``correction:`` and nowhere else: a
    description that wrote it would be citing a ledger row by name, which is
    the whole coupling the binding table exists to prevent.
    """
    from phene_type.model.placement import joining, parse_placement

    ledger = loader.load_corpus().observations
    with joining(ledger, "x", BindingTable(source="t")):
        with pytest.raises(SchemaError):
            parse_placement("ledger(G_spur_control)", axis="v", where="t")


def _corrected_table(**features):
    from phene_type.schema.bindings import FeatureBinding

    return BindingTable(features={
        name: FeatureBinding(feature=name, form="control",
                             rows={"": row}, correction=correction,
                             claim="free")
        for name, (row, correction) in features.items()}, source="t")


def test_ledger_of_a_non_control_row_is_a_load_error_naming_row():
    """A seed or a neutral has no HOUSE value: its number is the population's."""
    from phene_type.schema.bindings import correction_order

    ledger = loader.load_corpus().observations
    neutral = next(key for key, row in sorted(ledger.rows.items())
                   if row.kind == "neutral")
    table = _corrected_table(f=("G_spur_control", f"ledger({neutral})"))
    with pytest.raises(SchemaError, match=rf"write row\({neutral}\)"):
        correction_order(table, ledger)


def test_ledger_of_an_unknown_row_is_a_load_error():
    from phene_type.schema.bindings import correction_order

    ledger = loader.load_corpus().observations
    table = _corrected_table(f=("G_spur_control", "ledger(no_such_row)"))
    with pytest.raises(SchemaError, match="names no ledger row"):
        correction_order(table, ledger)


def test_a_correction_may_not_reach_its_own_row():
    from phene_type.schema.bindings import correction_order

    ledger = loader.load_corpus().observations
    table = _corrected_table(f=("G_spur_control", "ledger(G_spur_control)"))
    with pytest.raises(SchemaError, match="depends on itself"):
        correction_order(table, ledger)


def test_a_cycle_through_ledger_is_a_load_error_naming_the_rows():
    from phene_type.schema.bindings import correction_order

    ledger = loader.load_corpus().observations
    table = _corrected_table(
        a=("G_spur_control", "ledger(G_bowl_tangency_control)"),
        b=("G_bowl_tangency_control", "ledger(G_spur_control)"))
    with pytest.raises(SchemaError, match="cycle through ledger"):
        correction_order(table, ledger)


def test_the_order_is_topological_and_the_shipped_table_is_acyclic():
    from phene_type.schema.bindings import correction_order

    corpus = loader.load_corpus()
    ledger = corpus.observations
    table = _corrected_table(
        a=("G_spur_control", "ledger(G_bowl_tangency_control)"),
        b=("G_bowl_tangency_control", "1 + row(x)"))
    order = correction_order(table, ledger)
    assert order.index("b") < order.index("a")
    # And the table as it ships: every corrected control, no edges at all.
    shipped = correction_order(corpus.bindings, ledger)
    assert set(shipped) == {name for name, entry
                            in corpus.bindings.features.items()
                            if entry.form == "control" and entry.correction}


def test_the_generator_reads_a_ledger_term_as_that_row_s_house_value():
    """R6's own reading: neutral + this genome's R5 hold, for a held control."""
    import importlib.util

    import sys

    spec = importlib.util.spec_from_file_location(
        "generate_genomes_f1b", REPO / "tools" / "generate_genomes.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    ledger = loader.load_corpus().observations
    source = next(s for s in module.sources() if s.name == "humanist")
    generator = module.Generator(source, module.population(),
                                 module.width_members())
    generator.run(module.declared_tunables(), module.corrected_controls(),
                  ledger, module.control_rows(),
                  module.correction_sequence(ledger))
    # `G_spur_control` reads 0.448 in the ledger and humanist holds +0.002
    # under R5, so its genome value is 0.450 and `ledger()` says so.
    assert generator.ledger_value("G_spur_control", where="t") == \
        pytest.approx(0.450, abs=5e-4)
    # An uncorrected, unheld control is its ledger value and nothing else.
    assert generator.ledger_value("quoteright_top_h_control", where="t") == \
        pytest.approx(ledger.get("quoteright_top_h_control").value)
