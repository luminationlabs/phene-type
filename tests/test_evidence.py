"""The F5 evidence checker: all five dimensions (§6.2).

A checker that compares a *verdict string* validates nothing, and there were
three live holes: no value test, no subject test, no domain test.  So each
dimension here gets a passing and a failing case against
a fixture verdicts/domains pair -- fixtures, not ``refdata/wide``, so the
tests state the rule rather than the current measurements, and so a wide-corpus
re-run cannot make them flaky.
"""

from __future__ import annotations

import json
import textwrap
from pathlib import Path

import pytest

from phene_type.model.description import Corpus, ParamRegistry
from phene_type.model.errors import SchemaError
from phene_type.schema.evidence_check import (
    WideCorpus,
    check_evidence,
    citations,
    load_wide,
    subject_of,
    unclaimed_invariants,
)
from phene_type.schema.loader import corpus_root, load_corpus, load_letter

VERDICTS = [
    {"measure": "B_upper_widest_v_over_ink_height", "verdict": "INVARIANT",
     "mean": 0.75, "tol": 0.03,
     "classes": {"sans/grotesque": {"mean": 0.74}, "serif": {"mean": 0.76}}},
    {"measure": "B_lower_widest_v_over_ink_height", "verdict": "INVARIANT",
     "mean": 0.2812, "tol": 0.03, "classes": {}},
    {"measure": "B_upper_over_lower", "verdict": "INVARIANT",
     "mean": 0.9399, "tol": 0.10, "classes": {}},
    {"measure": "E_mid_arm_reach_over_ink_width", "verdict": "BANDED",
     "mean": 0.86, "tol": 0.05,
     "classes": {"sans/grotesque": {"mean": 0.89}, "serif": {"mean": 0.77}}},
    {"measure": "A_bar_centre_over_cap_height", "verdict": "FREE",
     "mean": 0.35, "tol": 0.05, "classes": {}},
    {"measure": "font_lc_stem_pm", "verdict": "INVARIANT", "mean": 88.0, "tol": 2.0,
     "classes": {}},
]
DOMAINS = {
    "B_upper_widest_v_over_ink_height": "cap-fraction",
    "B_lower_widest_v_over_ink_height": "cap-fraction",
    "B_upper_over_lower": "right-reach",
    "E_mid_arm_reach_over_ink_width": "ink-width",
    "A_bar_centre_over_cap_height": "cap-fraction",
    "font_lc_stem_pm": "per-mille",
}


@pytest.fixture()
def wide(tmp_path: Path) -> WideCorpus:
    verdicts = tmp_path / "verdicts.json"
    domains = tmp_path / "domains.json"
    verdicts.write_text(json.dumps(VERDICTS))
    domains.write_text(json.dumps(DOMAINS))
    return load_wide(verdicts, domains)


@pytest.fixture()
def wide_without_domains(tmp_path: Path) -> WideCorpus:
    verdicts = tmp_path / "verdicts-only.json"
    verdicts.write_text(json.dumps(VERDICTS))
    return load_wide(verdicts, tmp_path / "absent.json")


def _glyph(tmp_path: Path, name: str, node_body: str, extra: str = "") -> object:
    """One letter file whose single node carries the citation under test."""
    path = tmp_path / f"{name}.yaml"
    path.write_text(extra + textwrap.dedent(f"""\
        letter: {name}
        codepoint: 0x42
        frame: {{vertical: cap}}
        width: {{cluster: cap_upright}}
        default: plain
        alternates:
          plain:
            nodes:
              top:  {{at: {{h: left, v: top}}}}
              mark: {{at: {node_body}}}
            edges:
              stem: {{role: stem, form: line, from: top, to: mark}}
            counters: {{}}
        """))
    return load_letter(path)


def _corpus(*letters) -> Corpus:
    return Corpus(characters={letter.letter: letter for letter in letters},
                  registry=ParamRegistry(params={}), identity={})


def _codes(diagnostics) -> set[str]:
    return {d.code for d in diagnostics}


def _cite(tmp_path, wide, name, tag, *, extra: str = "", relation: str = ""):
    node = "{h: left, v: axis(0.75), evidence: '%s'}" % tag
    letter = _glyph(tmp_path, name, node, extra)
    return check_evidence(_corpus(letter), wide)


# ---------------------------------------------------------------------------
# dimension 1 -- existence
# ---------------------------------------------------------------------------

def test_existence_passes_for_a_measured_row(tmp_path, wide):
    assert _cite(tmp_path, wide, "B",
                 "universal(B_upper_widest_v_over_ink_height, value: 0.75)") == ()


def test_existence_fails_for_a_measure_no_probe_has_taken(tmp_path, wide):
    """B3(b)'s P/R case: no ``P_*`` row exists, so the claim is illegal today."""
    diagnostics = _cite(tmp_path, wide, "P",
                        "universal(P_bowl_widest_v_over_ink_height, value: 0.74)")
    assert "evidence-unknown-measure" in _codes(diagnostics)
    assert any("provisional" in d.message for d in diagnostics)


# ---------------------------------------------------------------------------
# dimension 2 -- verdict
# ---------------------------------------------------------------------------

def test_verdict_passes_when_the_kind_matches(tmp_path, wide):
    assert _cite(tmp_path, wide, "E",
                 "norm(E_mid_arm_reach_over_ink_width, class: serif, value: 0.77)") \
        == ()


def test_verdict_fails_when_a_free_row_is_claimed_universal(tmp_path, wide):
    """§3.3: the triage class says what KIND of finding this is.

    A verdict mismatch is a STEERING finding -- what claim the corpus may make
    about this quantity has changed -- never an identity one, and the message
    carries the demotion protocol so the signature requirement is stated where
    the failure happens.
    """
    from phene_type.schema.evidence_check import DEMOTION_PROTOCOL

    diagnostics = _cite(tmp_path, wide, "A",
                        "universal(A_bar_centre_over_cap_height, value: 0.35)")
    assert "steering-update" in _codes(diagnostics)
    assert any(DEMOTION_PROTOCOL in d.message for d in diagnostics)


def test_a_banded_row_claimed_invariant_is_pointed_at_the_class_table(tmp_path,
                                                                      wide):
    diagnostics = _cite(tmp_path, wide, "E",
                        "universal(E_mid_arm_reach_over_ink_width, value: 0.89)")
    assert any("class value" in d.message for d in diagnostics)


# ---------------------------------------------------------------------------
# dimension 3 -- value within the row's own tolerance
# ---------------------------------------------------------------------------

def test_value_passes_inside_the_rows_tolerance(tmp_path, wide):
    """B's widest-at 0.30 vs mean 0.2812, tol 0.03 -- the review's own case."""
    assert _cite(tmp_path, wide, "B",
                 "universal(B_lower_widest_v_over_ink_height, value: 0.30)") == ()


def test_value_fails_outside_it(tmp_path, wide):
    diagnostics = _cite(tmp_path, wide, "B",
                        "universal(B_lower_widest_v_over_ink_height, value: 0.40)")
    assert "evidence-value-out-of-tolerance" in _codes(diagnostics)
    assert any("0.2812" in d.message for d in diagnostics)


def test_a_norm_is_measured_against_its_own_class_row(tmp_path, wide):
    """0.89 is the grotesque mean; as a serif claim it is out of tolerance."""
    assert _cite(tmp_path, wide, "E",
                 "norm(E_mid_arm_reach_over_ink_width, class: sans/grotesque, "
                 "value: 0.89)") == ()
    diagnostics = _cite(tmp_path, wide, "E",
                        "norm(E_mid_arm_reach_over_ink_width, class: serif, "
                        "value: 0.89)")
    assert "evidence-value-out-of-tolerance" in _codes(diagnostics)


# ---------------------------------------------------------------------------
# dimension 4 -- domain
# ---------------------------------------------------------------------------

def test_domain_passes_when_the_tag_states_the_measures_own_domain(tmp_path, wide):
    assert _cite(tmp_path, wide, "B",
                 "universal(B_upper_widest_v_over_ink_height, value: 0.75, "
                 "domain: cap-fraction)") == ()


def test_domain_fails_when_the_tag_claims_another(tmp_path, wide):
    diagnostics = _cite(tmp_path, wide, "B",
                        "universal(B_upper_widest_v_over_ink_height, value: 0.75, "
                        "domain: ink-width)")
    assert "evidence-domain-mismatch" in _codes(diagnostics)


def _relation_corpus(tmp_path, evidence: str):
    path = tmp_path / "B.yaml"
    path.write_text(textwrap.dedent(f"""\
        letter: B
        codepoint: 0x42
        frame: {{vertical: cap}}
        width: {{cluster: cap_upright}}
        default: plain
        alternates:
          plain:
            nodes:
              top:  {{at: {{h: left, v: top}}}}
              heel: {{at: {{h: left, v: bottom}}}}
            edges:
              stem:  {{role: stem, form: line, from: top, to: heel}}
              upper: {{role: bowl, form: arc, via: right, from: top, to: heel}}
            relations:
              - {{kind: width-ratio, of: upper, to: stem, value: 0.94,
                 domain: ink, evidence: '{evidence}'}}
            counters: {{}}
        """))
    return _corpus(load_letter(path))


def test_a_constructs_domain_must_match_or_declare_the_coincidence(tmp_path, wide):
    """B3(c): right-reach IS width for B, and the file has to *say* so."""
    undeclared = check_evidence(_relation_corpus(
        tmp_path,
        "universal(B_upper_over_lower, value: 0.94, domain: right-reach)"), wide)
    assert "evidence-domain-mismatch" in _codes(undeclared)

    declared = check_evidence(_relation_corpus(
        tmp_path,
        'universal(B_upper_over_lower, value: 0.94, domain: right-reach, '
        'note: "right-reach = width for B: both bowls share ink-left")'), wide)
    assert declared == ()


def test_without_the_sidecar_the_domain_test_is_skipped_not_passed(
        tmp_path, wide_without_domains):
    diagnostics = _cite(tmp_path, wide_without_domains, "B",
                        "universal(B_upper_widest_v_over_ink_height, value: 0.75, "
                        "domain: nonsense)")
    assert "evidence-domains-missing" in _codes(diagnostics)
    assert "evidence-domain-mismatch" not in _codes(diagnostics)
    assert all(d.severity == "warning" for d in diagnostics)


@pytest.mark.parametrize("payload", [
    {"B_upper_widest_v_over_ink_height": "cap-fraction"},
    {"domains": {"B_upper_widest_v_over_ink_height": "cap-fraction"}},
    {"measures": {"B_upper_widest_v_over_ink_height": {"domain": "cap-fraction"}}},
    [{"measure": "B_upper_widest_v_over_ink_height", "domain": "cap-fraction"}],
])
def test_the_domain_sidecar_reader_accepts_every_specced_shape(payload, tmp_path):
    """domains.json's *content* is specified; its envelope is not."""
    verdicts = tmp_path / "v.json"
    domains = tmp_path / "d.json"
    verdicts.write_text(json.dumps(VERDICTS))
    domains.write_text(json.dumps(payload))
    loaded = load_wide(verdicts, domains)
    assert loaded.has_domains
    assert loaded.domains["B_upper_widest_v_over_ink_height"] == "cap-fraction"


def test_a_malformed_sidecar_is_an_error(tmp_path):
    verdicts = tmp_path / "v.json"
    domains = tmp_path / "d.json"
    verdicts.write_text(json.dumps(VERDICTS))
    domains.write_text(json.dumps({"B_upper_widest_v_over_ink_height": 17}))
    with pytest.raises(SchemaError, match="expected a domain string"):
        load_wide(verdicts, domains)


# ---------------------------------------------------------------------------
# dimension 5 -- subject binding
# ---------------------------------------------------------------------------

def test_subject_passes_when_the_glyph_is_the_measures_subject(tmp_path, wide):
    assert _cite(tmp_path, wide, "B",
                 "universal(B_upper_widest_v_over_ink_height, value: 0.75)") == ()


def test_subject_fails_when_one_glyph_cites_anothers_measurement(tmp_path, wide):
    """B3(b): a claim about P's bowl validated by a measurement of B's."""
    letters = (_glyph(tmp_path, "B", "{h: left, v: bottom}"),
               _glyph(tmp_path, "P",
                      "{h: left, v: axis(0.75), evidence: "
                      "'universal(B_upper_widest_v_over_ink_height, value: 0.75)'}"))
    diagnostics = check_evidence(_corpus(*letters), wide)
    assert "evidence-subject-mismatch" in _codes(diagnostics)
    assert any("provisional" in d.message for d in diagnostics)


def test_a_cross_subject_hypothesis_is_legal_as_a_provisional(tmp_path, wide):
    assert _cite(tmp_path, wide, "P",
                 'provisional("does P bowl-widest co-vary with B? -- 0b")') \
        == ()


def test_a_measure_with_no_glyph_subject_reports_rather_than_binds(tmp_path, wide):
    diagnostics = _cite(tmp_path, wide, "B", "universal(font_lc_stem_pm, value: 88.0)")
    assert "evidence-subject-unbound" in _codes(diagnostics)
    assert all(d.severity == "warning" for d in diagnostics)


@pytest.mark.parametrize("measure,expected", [
    ("B_upper_widest_v_over_ink_height", "B"),
    ("b_foot_spur_over_lc_stem", "b"),
    ("eight_upper_over_lower", "eight"),
    # a FONT-level row names no glyph and is not subject-checked here
    ("font_lc_stem_pm", None),
    # the subject comes first in all 668 names, so this row binds to e;
    # spelled `aperture_e_over_x_height` it would bind to nothing and raise
    # `evidence-subject-unbound`.
    ("e_aperture_over_x_height", "e"),
    # §8.2 rule 4: the glyph is the part before the alternate qualifier
    ("a@double_storey_vs_b_bowl_left_delta", "a"),
    # ... and a prefix that is not a glyph of the corpus still binds to nothing
    ("z_no_such_glyph_over_cap_height", None),
])
def test_subject_extraction_is_case_sensitive_and_glyph_bound(measure, expected):
    glyphs = ["B", "b", "eight", "e", "P", "a"]
    assert subject_of(measure, glyphs) == expected


# ---------------------------------------------------------------------------
# the shipped corpus, and the reverse direction
# ---------------------------------------------------------------------------

def test_every_citation_the_shipped_corpus_makes_passes_all_five_dimensions():
    """F5 over the real corpus: the migration's tags are checked, not decorative."""
    corpus = load_corpus(corpus_root())
    tags = citations(corpus)
    assert tags, "the migrated corpus cites its evidence; v1 kept it in comments"
    kinds = {tag.evidence.kind for tag in tags}
    # §3.2: the CLAIM CLASS renames.  ``universal(...)`` is the
    # numeric norm every observed face draws, distinct from number-free
    # IDENTITY, which the structural layer carries and which needs no citation
    # at all.  The bound artifact's verdict vocabulary (INVARIANT / BANDED /
    # FREE) is untouched: those are population statistics.
    assert kinds <= {"default", "sample", "free", "universal", "norm",
                     "provisional"}
    # the registry states its own reasons, and they are checked like any other
    assert any(tag.where.startswith("params.yaml/") for tag in tags)
    diagnostics = check_evidence(corpus)
    assert all(d.severity == "warning" for d in diagnostics), diagnostics


def test_the_reverse_direction_lists_unclaimed_invariants(tmp_path, wide):
    letter = _glyph(tmp_path, "B",
                    "{h: left, v: axis(0.75), evidence: "
                    "'universal(B_upper_widest_v_over_ink_height, value: 0.75)'}")
    unclaimed = unclaimed_invariants(_corpus(letter), wide)
    assert "B_upper_widest_v_over_ink_height" not in unclaimed
    assert "B_lower_widest_v_over_ink_height" in unclaimed and "font_lc_stem_pm" in unclaimed


def test_asserts_claim_an_invariant_the_geometry_only_implies(tmp_path, wide):
    """An identity fact that is a consequence still gets watched."""
    letter = _glyph(tmp_path, "B", "{h: left, v: bottom}",
                    extra="asserts: ['universal(B_lower_widest_v_over_ink_height, value: 0.28)']\n")
    assert check_evidence(_corpus(letter), wide) == ()
    assert "B_lower_widest_v_over_ink_height" not in unclaimed_invariants(_corpus(letter), wide)
