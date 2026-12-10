"""The composition-claim rule: a composition IS a claim (BOUNDARIES §2.1).

The rule applies to F5's REPORT-ONLY reverse direction only.  Its
argument is BOUNDARIES §2.1's: "the identity claim is the relation's existence
in the description".  colon's two ``use: period/dot`` blocks already say
*colon's dots are period's dot, and each other's*, so listing
``colon_lower_over_period_height_ratio`` as "claimed by no corpus assertion"
asked the file to restate in a tag what it had already stated in structure.

These tests pin the rule against the SHIPPED corpus and wide artifact --
this one is a statement about the real descriptions, and the ten rows that
survive are the real backlog -- and then pin the RULE itself against
hand-made rows, so a pass here cannot come from a table of nine names.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from phene_type.schema.evidence_check import (
    WideCorpus,
    check_evidence,
    composition_claims,
    load_wide,
    unclaimed_invariants,
)
from phene_type.schema.loader import corpus_root, load_corpus

#: A release check, not a per-change one: this file reads the docs, the
#: provenance record or the runner's own identity, none of which a change to
#: a letter or a renderer can move.  `-m release` runs it.
pytestmark = pytest.mark.release

#: The backlog after the rule: rows a probe measured and no description --
#: in structure or in a tag -- yet claims.  Each is a real gap, not ceremony.
#: `comma_left_edge_second_riser_over_ink_width` is INVARIANT (exactly 0.0000
#: on all 72 faces -- no comma in the population has a second step in its left
#: edge) and NO description cites it, because the comma fix was REFUSED on
#: measurement: no description lever moved the artifact and every one of them
#: cost §a, so the row is the renderer's and the reverse report is right to
#: keep it open.
UNCLAIMED = (
    "B_counter_attach_lo_over_cap_height",
    "B_counter_counter_bottom_over_cap_height",
    "B_upper_foot_over_ink_height",
    # INVARIANT (tools/measure_junction_ink.py, second amendment 2026-12-05):
    # the T's, E's, F's and H's strokes meet square -- this row and the
    # other four `_tee_angle_deg` rows.  The angle is the tee's as drawn,
    # which the description already states (a vertical stem, a horizontal
    # bar or arm); the reverse report keeps the rows open.
    "E_tee_angle_deg",
    # INVARIANT (tools/measure_junction_ink.py, 2026-12-04): a stroke's
    # width over its own plain run where it meets another -- this row and
    # the other 20 `_width_ratio` rows in this tuple.  A stroke's width
    # at a junction is the renderer's relief, not a shape a description
    # could state, so the rows stay open here.
    "E_tee_through_least_width_ratio",
    "F_tee_angle_deg",
    "F_tee_through_least_width_ratio",
    # INVARIANT (tools/measure_join_nick.py): the population draws no nick
    # in an outline an eighth of a stem long or shorter.  A nick is a
    # renderer's union artefact, not a shape a description could state, so
    # the twelve rows stay open here and are gated on the builds instead.
    "G_outline_nick_over_lc_stem",
    "H_tee_left_angle_deg",
    "H_tee_left_attaching_least_width_ratio",
    "H_tee_left_through_least_width_ratio",
    "H_tee_right_angle_deg",
    "H_tee_right_attaching_least_width_ratio",
    "H_tee_right_through_least_width_ratio",
    "I_stem_least_width_ratio",
    # INVARIANT (tools/measure_two_stroke_junctions.py, 2026-12-02): section
    # b's junction density at the J's turn and the U's springs under the
    # heavier and straight reference rules.  A density ratio is a reading of
    # the evaluator's window, evidence for section b's bands, not a shape a
    # description could state, so the five rows stay open here.
    "J_turn_density_ratio_heavier",
    "J_turn_density_ratio_straight",
    "K_branch_through_least_width_ratio",
    "K_outline_nick_over_lc_stem",
    "P_bowl_widest_reach_over_ink_width",
    "Q_outline_nick_over_lc_stem",
    "R_outline_nick_over_lc_stem",
    "S_skeleton_mirror_mismatch",
    "T_tee_angle_deg",
    "T_tee_attaching_least_width_ratio",
    "U_spring_left_density_ratio_heavier",
    "U_spring_left_density_ratio_straight",
    "U_spring_right_density_ratio_straight",
    "X_cross_down_edge_width_ratio",
    "X_cross_down_least_width_ratio",
    # These two are spelled `a@single_storey_vs_b_*`, and `@` sorts before a
    # letter, which is why they sit here in this SORTED tuple.
    "a@single_storey_vs_b_bowl_ceiling_delta",
    "a@single_storey_vs_b_bowl_floor_delta",
    "a_outline_nick_over_lc_stem",
    # INVARIANT (exactly 1 on all 72 faces): the at sign's mouth chord crosses
    # ONE white run.  It is evidence of the chord's shape beside the gap the
    # description does bind (`at_mouth_gap_over_cap_height`, the `ring`
    # aperture's neutral, 2026-09-25); a count of runs is a claim a description
    # has no field for, and none should, so the reverse report keeps it open.
    "at_mouth_runs",
    "at_outline_nick_over_lc_stem",
    "b_outline_nick_over_lc_stem",
    "comma_left_edge_second_riser_over_ink_width",
    "d_outline_nick_over_lc_stem",
    # INVARIANT (tools/measure_junction_ink.py, amended 2026-12-04): the
    # 4's and the plus's strokes cross square.  The angle is the crossing's
    # as drawn, which the description already states (a vertical stem, a
    # horizontal bar); the reverse report keeps the rows open.
    "four_cross_angle_deg",
    "four_cross_bar_edge_width_ratio",
    "four_cross_stem_edge_width_ratio",
    "four_cross_stem_least_width_ratio",
    "g_counter_ink_top_over_x_height",
    "g_loop_left_over_ink_width",
    "g_outline_nick_over_lc_stem",
    # INVARIANT (tools/measure_tail_weight.py, 2026-12-03): the single-storey
    # g's tail where its outer edge runs at 45 degrees, over the stem.  A
    # stroke's thickness is the weight law's, which reads it over the round
    # (`g_tail_weight_bottom_over_o_bottom`), not a shape a description could
    # state, so the row stays open here.
    "g_tail_weight_45_over_lc_stem",
    "h_branch_through_least_width_ratio",
    "k_branch_through_least_width_ratio",
    "l_stem_least_width_ratio",
    "p_outline_nick_over_lc_stem",
    "plus_cross_angle_deg",
    "plus_cross_bar_edge_width_ratio",
    "plus_cross_bar_least_width_ratio",
    "plus_cross_stem_edge_width_ratio",
    "plus_cross_stem_least_width_ratio",
    "q_outline_nick_over_lc_stem",
    "s_skeleton_mirror_mismatch",
    # An INVARIANT row from `tools/measure_samples.py`: every face in the
    # population ends 7's bar at its own ink-right, range 0.006 over 72 faces.
    # No corpus file asserts it -- the ledger states it as
    # `seven_bar_ink_reach`, a `sample` row, and promoting that row to a claim
    # is a separate decision.
    "seven_bar_reach_over_ink_width",
    "y_outline_nick_over_lc_stem",
)

#: measure -> the glyph whose composition claims it.  Six are CROSS congruences
#: (the denominator names the source the glyph is built from) and three are
#: SELF congruences (a glyph that welds one device twice, comparing its own two
#: instances -- the case ``as:`` exists to make expressible).
CLAIMED = {
    "colon_lower_over_period_height_ratio": "colon",
    "colon_lower_over_period_width_ratio": "colon",
    "colon_upper_over_lower_dot_height_ratio": "colon",
    "colon_upper_over_lower_dot_width_ratio": "colon",
    "parenright_over_parenleft_span_ratio": "parenright",
    "question_over_period_dot_height_ratio": "question",
    "quotedblright_mark_width_over_single_ratio": "quotedblright",
    "quoteleft_over_quoteright_height_ratio": "quoteleft",
    "semicolon_lower_over_comma_height_ratio": "semicolon",
}


@pytest.fixture(scope="module")
def shipped():
    return load_corpus(corpus_root()), load_wide()


# ---------------------------------------------------------------------------
# the shipped corpus
# ---------------------------------------------------------------------------

def test_the_reverse_direction_reports_exactly_the_open_rows(shipped):
    corpus, wide = shipped
    assert unclaimed_invariants(corpus, wide) == UNCLAIMED


def test_each_congruence_row_names_the_glyph_that_composes_it(shipped):
    corpus, wide = shipped
    claims = composition_claims(corpus, wide)
    assert {m: sites for m, sites in claims.items() if m in CLAIMED} == {
        measure: (glyph,) for measure, glyph in CLAIMED.items()}


def test_the_nine_leave_the_report_and_the_rest_stay(shipped):
    corpus, wide = shipped
    unclaimed = set(unclaimed_invariants(corpus, wide))
    assert not (unclaimed & set(CLAIMED))
    assert not (unclaimed & set(composition_claims(corpus, wide)))


@pytest.mark.parametrize("measure, why", [
    # i composes nothing.  j welds i's tittle, so j could claim a row about
    # j -- but this row's subject is i, and inheriting the claim upward is
    # exactly the direction the rule refuses.
    ("i_tittle_over_period_height_ratio", "i composes nothing"),
    ("i_tittle_over_period_width_ratio", "i composes nothing"),
    # The corpus REFUSES to build apostrophe out of quoteright; a refusal is
    # not a claim, and the row stays open for whoever wants to make one.
    ("apostrophe_over_quoteright_height_ratio", "the composition is refused"),
    ("apostrophe_over_quoteright_width_ratio", "the composition is refused"),
    # emdash welds hyphen's dash, and so does endash.  A shared source is not
    # a derivation: neither dash is built out of the other.
    ("emdash_over_endash_ink_width_ratio", "a shared source is not a source"),
    # ARCHITECTURE §9 gives spacing to the engine.  Welding period's dot into
    # colon says nothing about how much room colon takes, so the advance ratio
    # keeps needing its own warrant -- even though its denominator IS a source.
    ("colon_over_period_advance_ratio", "an advance is a spacing fact"),
    ("semicolon_over_comma_advance_ratio", "an advance is a spacing fact"),
])
def test_the_deliberate_non_claims(shipped, measure, why):
    corpus, wide = shipped
    assert measure in wide.rows, f"{measure} must exist for the test to mean it"
    assert measure not in composition_claims(corpus, wide), why


def test_no_advance_row_is_ever_claimed(shipped):
    corpus, wide = shipped
    assert not [m for m in composition_claims(corpus, wide) if "advance" in m]


def test_the_forward_direction_is_untouched(shipped):
    """The rule is report-only: F5's five dimensions never consult it."""
    corpus, _ = shipped
    diagnostics = check_evidence(corpus)
    assert [d for d in diagnostics if d.severity == "error"] == []


# ---------------------------------------------------------------------------
# the rule, against hand-made rows -- generic, not a table of nine names
# ---------------------------------------------------------------------------

CONGRUENCE = "the second named quantity, in the same face"


def _wide(measure: str, *, domain: str = "length-ratio",
          reference: str = CONGRUENCE) -> WideCorpus:
    """One INVARIANT row, so a claim is the only thing under test."""
    return WideCorpus(rows={measure: {"measure": measure,
                                      "verdict": "INVARIANT"}},
                      domains={measure: domain}, subjects={},
                      references={measure: reference})


@pytest.mark.parametrize("measure, glyph", [
    ("parenright_over_parenleft_span_ratio", "parenright"),   # construction:
    ("semicolon_lower_over_comma_height_ratio", "semicolon"),  # use:
])
def test_a_congruence_with_a_real_source_is_claimed(shipped, measure, glyph):
    corpus, _ = shipped
    assert composition_claims(corpus, _wide(measure)) == {measure: (glyph,)}


@pytest.mark.parametrize("measure", [
    # the denominator names a glyph parenright is NOT built from
    "parenright_over_period_span_ratio",
    # ... and one that is no glyph at all, from a glyph that welds no device
    # twice: the SELF congruence needs the repeat, not just an unfamiliar name
    "question_upper_over_lower_dot_height_ratio",
    # a self-taper: one shape's own proportion, which no composition asserts
    "parenright_taper_ratio",
])
def test_a_row_no_composition_supports_is_not_claimed(shipped, measure):
    corpus, _ = shipped
    assert composition_claims(corpus, _wide(measure)) == {}


@pytest.mark.parametrize("kwargs", [
    {"reference": "cap height"},          # a frame-relative ratio, not a congruence
    {"reference": "the second named quantity"},   # near-miss: matched exactly
    {"domain": "ink-width"},              # not a length-ratio at all
])
def test_the_row_must_declare_itself_a_congruence(shipped, kwargs):
    corpus, _ = shipped
    measure = "parenright_over_parenleft_span_ratio"
    assert composition_claims(corpus, _wide(measure, **kwargs)) == {}


def test_a_sidecar_with_no_references_claims_nothing(shipped):
    """Absent metadata costs a claim; it never invents one."""
    corpus, _ = shipped
    measure = "parenright_over_parenleft_span_ratio"
    wide = WideCorpus(rows={measure: {"measure": measure, "verdict": "INVARIANT"}},
                      domains={measure: "length-ratio"}, subjects={})
    assert wide.references == {}
    assert composition_claims(corpus, wide) == {}


# ---------------------------------------------------------------------------
# the loader extension
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("payload, expected", [
    ({"measures": {"m": {"domain": "length-ratio", "reference": CONGRUENCE}}},
     {"m": CONGRUENCE}),
    ([{"measure": "m", "domain": "length-ratio", "reference": CONGRUENCE}],
     {"m": CONGRUENCE}),
    ({"domains": {"m": {"domain": "length-ratio"}}}, {}),   # no reference stated
    ({"m": "length-ratio"}, {}),                            # the flat shape
])
def test_the_reference_reader_accepts_the_sidecars_shapes(tmp_path, payload,
                                                          expected):
    verdicts = tmp_path / "verdicts.json"
    domains = tmp_path / "domains.json"
    verdicts.write_text(json.dumps([{"measure": "m", "verdict": "INVARIANT"}]))
    domains.write_text(json.dumps(payload))
    wide = load_wide(verdicts, domains)
    assert wide.references == expected
    assert wide.domains == {"m": "length-ratio"}     # unchanged behaviour


def test_a_missing_sidecar_leaves_the_references_empty(tmp_path: Path):
    verdicts = tmp_path / "verdicts.json"
    verdicts.write_text(json.dumps([{"measure": "m", "verdict": "INVARIANT"}]))
    wide = load_wide(verdicts, tmp_path / "absent.json")
    assert wide.references == {} and wide.domains is None
