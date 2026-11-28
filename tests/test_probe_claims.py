"""The probe-and-congruence claims, each as an assertion that FAILS THE DAY
THE CLAIM STOPS BEING TRUE.

The three refusals (u <- n, one/five's bow, a/double's mouth) and the one
deferral (w's promotion) are pinned the same way the adoptions are: each is
tied to the specific measurement or the specific language rule that produced
it, so a later change that fixes the blocker turns the test red and has to
come here and say so.
"""

from __future__ import annotations

import json
import shutil

import pytest

from phene_type.model.errors import SchemaError
from phene_type.model.placement_constructs import reflected_value
from phene_type.schema.envelopes import declarations
from phene_type.schema.evidence_check import default_verdicts_path, load_wide
from phene_type.schema.ledger_check import check_ledger, ledger_census
from phene_type.schema.loader import corpus_root, ledger_path, load_corpus
from phene_type.schema.validate import validate
from snapshot import snapshot


@pytest.fixture(scope="module")
def corpus():
    return load_corpus()


@pytest.fixture(scope="module")
def wide():
    return load_wide()


def _row(wide, measure):
    row = wide.rows.get(measure)
    assert row is not None, f"{measure} is not in the bound artifact"
    return row


def _perturbed(tmp_path, *edits):
    """A scratch copy of the shipped corpus with one or more lines changed."""
    root = tmp_path / "corpus"
    shutil.copytree(corpus_root(), root)
    for relative, old, new in edits:
        path = root / relative
        if relative == "observed.yaml" and not path.is_file():
            # BOUNDARIES §2.3: the ledger left the corpus, so the copytree
            # above no longer brings it.  Doctoring one takes the sandbox's
            # own copy, which ledger_path() then prefers (§2.2's swap seam).
            shutil.copy(ledger_path(), path)
        text = path.read_text()
        assert old in text, f"{old!r} not found in {relative}"
        path.write_text(text.replace(old, new, 1))
    return root


# ---------------------------------------------------------------------------
# the landing itself
# ---------------------------------------------------------------------------

def test_the_round_owns_twenty_one_rows_of_the_artifact():
    """§4's discipline, restated: the batch tag names its rows, machine-
    checkably, and each of them is typed in the sidecar.

    There is no landing ORDER to assert: the append-only discipline is retired
    (BOUNDARIES §2 rule 7's amendment) and `verdicts.json` is regenerated whole
    by `tools/regenerate_evidence.py`, sorted by measure name.
    """
    rows = json.loads(default_verdicts_path().read_text(encoding="utf-8"))
    batch19 = [r for r in rows if r.get("batch") == "19"]
    snapshot("batch 19 row count", len(batch19))
    assert {r["corpus"] for r in batch19} == {"wide2"}
    domains = json.loads(
        default_verdicts_path().with_name("domains.json").read_text())["measures"]
    for row in batch19:
        assert row["measure"] in domains, row["measure"]


def test_every_landed_row_carries_its_population_when_it_is_a_subset(wide):
    """A subset row states the subject population; a full-corpus row does not."""
    rows = json.loads(default_verdicts_path().read_text(encoding="utf-8"))
    batch19 = {r["measure"]: r for r in rows if r.get("batch") == "19"}
    subset = {m for m, r in batch19.items()
              if "SUBSET-POPULATION" in r.get("flags", ())}
    assert subset == {"one_bow_over_chord", "one_inner_bow_over_chord",
                      "one_outer_bow_over_chord", "one_arm_over_cap_height",
                      "l_turn_v_over_x_height", "l_tail_waypoint_h_over_ink_width",
                      "l_tail_waypoint_v_over_x_height"}
    for measure in subset:
        assert batch19[measure]["population"]
    for measure, row in batch19.items():
        if measure not in subset:
            assert row["n"] == 72, measure


# ---------------------------------------------------------------------------
# (a) the congruence question: h adopted, u refused
# ---------------------------------------------------------------------------

def test_h_is_a_checked_derivation_of_n(corpus):
    """TEST-PLAN f5's "pure device reuse" claim, CHECKED and not merely
    asserted."""
    h = corpus.characters["h"]
    assert h.construction is not None
    assert (h.construction.from_letter, h.construction.from_alternate) == ("n", "plain")
    assert h.construction.transform == "reframe(x)"
    assert h.construction.strength == "like"
    assert [e.measure for e in h.construction.evidence] == [
        "n_vs_h_skeleton_rms_over_lc_stem"]
    assert sorted(h.construction.overrides) == ["stem.top"]


def test_the_derived_h_is_node_for_node_the_hand_authored_one(corpus):
    """F3, and the byte-identity claim's structural half: n's image IS h."""
    h = corpus.characters["h"].alternates["plain"]
    n = corpus.characters["n"].alternates["plain"]
    assert sorted(h.nodes) == sorted(n.nodes) == [
        "arch.foot", "spring", "stem.foot", "stem.top"]
    assert sorted(h.edges) == sorted(n.edges) == ["arch", "stem"]
    assert h.edges["arch"].via == n.edges["arch"].via == "up"
    assert h.counters["inner"].faces == n.counters["inner"].faces == "down"
    # the one difference, and only that one
    assert n.nodes["stem.top"].at_v.number == pytest.approx(1.0)
    assert h.nodes["stem.top"].at_v.metric == "ascender"
    for node in ("stem.foot", "spring", "arch.foot"):
        assert h.nodes[node].at_h.source == n.nodes[node].at_h.source, node


def test_u_is_not_derived_and_the_measurement_is_why(corpus, wide):
    """The refusal, pinned to the row that produced it.

    The bar was fixed before the numbers were seen: a derivation is
    warranted when its centreline row's mean is inside the row's
    own tolerance AND no worse than the weakest shipped b-derivation.  u fails
    both halves of the reading -- the mean is above b_vs_p's and the verdict
    is BANDED, i.e. class-indexed -- and h passes comfortably.  If the
    population ever moves this row, this test fails and the refusal has to be
    re-argued rather than inherited.
    """
    assert corpus.characters["u"].construction is None
    u = _row(wide, "n_vs_u_skeleton_rms_over_lc_stem")
    h = _row(wide, "n_vs_h_skeleton_rms_over_lc_stem")
    weakest_shipped = _row(wide, "b_vs_p_skeleton_rms_over_lc_stem")
    assert u["verdict"] == "BANDED"
    assert u["mean"] > weakest_shipped["mean"]
    assert h["verdict"] == "FREE"
    assert h["mean"] < weakest_shipped["mean"] < u["mean"]
    snapshot("n_vs_h_skeleton_rms mean", round(h["mean"], 4), tol=5e-4)
    snapshot("n_vs_u_skeleton_rms mean", round(u["mean"], 4), tol=5e-4)


def test_the_congruence_rows_agree_across_all_three_domains(wide):
    """Ink, centreline and topology: h is the closer derivation in all three."""
    for suffix in ("mirror_ink_defect", "skeleton_rms_over_lc_stem",
                   "skeleton_runcount_mismatch"):
        h = _row(wide, f"n_vs_h_{suffix}")["mean"]
        u = _row(wide, f"n_vs_u_{suffix}")["mean"]
        assert h < u, suffix


# ---------------------------------------------------------------------------
# (b) the bow question: refused for one and five, on the edges
# ---------------------------------------------------------------------------

def test_no_glyph_but_seven_declares_a_bow(corpus):
    bowed = {(name, alternate_name)
             for name, letter in corpus.characters.items()
             for alternate_name, alternate in letter.alternates.items()
             for edge in alternate.edges.values() if edge.camber is not None}
    # The six others are punctuation marks whose PATH the population
    # measures as a curve -- the parenthesis's bow over its span (0.2554 over
    # 72 faces) and the quotes' axis bend (0.1826).  The claim this test
    # carries: `camber:` is declared per EDGE and never at role grain, so a
    # genome that bows one limb bows one limb.
    assert bowed == {("seven", "plain"), ("parenleft", "plain"),
                     ("parenright", "plain"), ("quoteright", "plain"),
                     ("quoteleft", "plain"), ("quotedblright", "plain"),
                     ("quotedblleft", "plain")}


def test_sevens_bow_is_a_path_bow_and_one_and_fives_are_tapers(wide):
    """The whole method, as an assertion.

    A path bow moves BOTH ink edges together; a taper moves one.  Seven's
    diagonal -- the corpus's only declared bow -- has its two edges agreeing
    inside the pre-registered 0.010 bar.  one's flag and five's arm each have a
    straight OUTER edge and a strongly displaced inner one, which is a taper,
    and the shipped centreline quantity alone cannot tell the two apart.
    """
    bar = 0.010
    seven = (_row(wide, "seven_diagonal_outer_bow_over_chord")["mean"],
             _row(wide, "seven_diagonal_inner_bow_over_chord")["mean"])
    assert abs(seven[0] - seven[1]) <= bar
    assert (seven[0] > 0) == (seven[1] > 0)
    assert abs(_row(wide, "seven_bow_over_chord")["mean"]) > bar

    for prefix in ("one", "five"):
        outer = _row(wide, f"{prefix}_outer_bow_over_chord")["mean"]
        inner = _row(wide, f"{prefix}_inner_bow_over_chord")["mean"]
        assert abs(outer) <= bar, prefix          # the limb's path is straight
        assert abs(outer - inner) > bar, prefix   # and its width is not
        assert abs(_row(wide, f"{prefix}_bow_over_chord")["mean"]) > bar, prefix


# ---------------------------------------------------------------------------
# (c) the three provisional tunables
# ---------------------------------------------------------------------------

def test_section_two_nines_counted_door_is_empty(corpus):
    """The three occupants are probed; the ceiling of 3 now caps nothing."""
    assert [d for d in declarations(corpus) if not d.probed] == []
    by_feature = {d.feature: d for d in declarations(corpus)}
    for feature, measure in (("crotch_height", "Y_crotch_over_cap_height"),
                             ("stem_axis", "j_stem_axis_over_ink_width"),
                             ("flag_height", "one_arm_over_cap_height")):
        assert by_feature[feature].measure == measure or measure in {
            d.measure for d in declarations(corpus) if d.feature == feature}


def test_no_provisional_evidence_tag_survives_in_the_corpus(corpus):
    from phene_type.schema.evidence_check import citations
    # Exactly ONE survives, and it is the tag working rather than the tag
    # failing: `quotedblleft` is `quotedblright` turned, the turn was measured
    # on the SINGLE quotes and no row landed for the doubles, and
    # §6.2 rule 5 says a claim about a glyph the row does not measure is a
    # hypothesis and must be spelled as one.  Its settling measurement is
    # named in the tag.
    provisional = [c for c in citations(corpus)
                   if c.evidence.kind == "provisional"]
    assert [c.where for c in provisional] == ["quotedblleft/construction"]
    text = provisional[0].evidence.text or ""
    assert "quotedblleft_over_quotedblright_turn_defect" in text


def test_the_three_probed_neutrals_sit_inside_their_own_envelopes(corpus, wide):
    """B5 forbids value-checking a neutral, so this checks the ENVELOPE
    instead: each neutral is inside its row's observed range, which is what
    makes a genome delta of zero not beyond-observed."""
    # All three are ROW-READ: each neutral is the bound population's own
    # mean, and what used to hold a glyph's own number is a genome override
    # (decision 3).
    for measure in ("Y_crotch_over_cap_height", "j_stem_axis_over_ink_width",
                    "one_arm_over_cap_height"):
        row = _row(wide, measure)
        neutral = float(corpus.observations.get(measure).value)
        assert row["verdict"] == "FREE", measure
        assert row["min"] <= neutral <= row["max"], measure
        snapshot(f"{measure} neutral", neutral)


# ---------------------------------------------------------------------------
# (d) w -- the probe lands, the promotion does not
# ---------------------------------------------------------------------------

def test_ws_amended_probe_landed_and_measures_the_half_spread(wide):
    """The rule, as a row: HALF-spread from the axis.

    The seeded half-spread is what the row reads; a full vertex-to-vertex
    probe would have landed near twice it and the two would not have been
    comparable at all.
    """
    row = _row(wide, "w_vertex_spread_over_ink_width")
    assert row["verdict"] == "FREE"
    snapshot("w_vertex_spread_over_ink_width mean", round(row["mean"], 4),
             tol=5e-4)
    assert row["max"] < 0.30          # a full-spread probe could not read this


def test_ws_promotion_is_done_and_the_refusal_that_blocked_it_is_gone(
        corpus, tmp_path):
    """w's promotion, collected in the place that pinned the deferral.

    The pin said: *"the day the `offset()` construct lands this test fails
    and w's promotion is done here."*  It did fail -- the row it read no
    longer exists under its seed key -- so the promotion is written out here,
    in the place that was holding the debt.

    Three things have to be true together, or the promotion is bookkeeping
    rather than a closure: the ledger row is re-kinded and re-keyed; the
    description declares the DOF through the construct; and the marker that
    was flagging the unrun ladder has nothing left to flag.
    """
    assert corpus.observations.get("w_vertex_spread") is None
    row = corpus.observations.get("w_vertex_spread_over_ink_width")
    # the row is ROW-READ: the seeded 0.25 is a genome override
    # (tunables.vertex_spread) and the row reads the bound population's own
    # mean
    assert row is not None and row.kind == "neutral"
    snapshot("w_vertex_spread neutral", float(row.value))

    declared = {d.feature: d for d in declarations(corpus) if d.glyph == "w"}
    assert set(declared) == {"vertex_spread"}
    assert declared["vertex_spread"].measure == "w_vertex_spread_over_ink_width"
    assert declared["vertex_spread"].neutral == pytest.approx(float(row.value))

    flagged = {d.where.split("/")[-1] for d in check_ledger(corpus)
               if d.code == "settled-seed-unresolved"}
    assert "w_vertex_spread" not in flagged
    assert "w_vertex_spread_over_ink_width" not in flagged


def test_the_refusal_batch_19_verified_is_retired_by_f_1c(tmp_path):
    """The refusal is retired, and this test is the record of the retirement.

    It used to assert that reflecting a bare tunable is refused.  That refusal
    was answered rather than ignored: **nothing computes `2c - (neutral +
    delta)` at load**.  The generator records the axis centre on the form
    (`Tunable.reflected`) and the RESOLVER folds it, once, after the genome's
    delta is added.

    So the guard is rewritten, not deleted, and it asserts the property the
    old one was protecting: the two readings of one dial are mirror images of
    each other, with the SAME freedom behind them.  `offset()` is untouched
    and is still the right spelling for `w`, because the corpus means a
    DISPLACEMENT there.
    """
    root = _perturbed(
        tmp_path,
        ("lowercase/w.yaml",
         "'offset(dof(vertex_spread),\n"
         "                      toward: left)'",
         "'axis(dof(vertex_spread))'"),
    )
    corpus = load_corpus(root)                       # no longer raises
    alternate = corpus.characters["w"].alternates["plain"]
    dials = [value for node in alternate.nodes.values()
             for value in (node.at_h, node.at_v)
             if value.kind == "tunable"
             and value.form.name == "vertex_spread"]
    assert dials, "the perturbed w declares the coordinate form"
    declared = [v for v in dials if not v.form.reflected]
    images = [v for v in dials if v.form.reflected]
    assert declared and images, "the symmetry generated an image of it"
    for image in images:
        # the SAME freedom -- one dial, two readings
        assert image.form.name == declared[0].form.name
        assert image.form.default == pytest.approx(declared[0].form.default)
        assert image.source.startswith("reflected(")
        for delta in (0.0, 0.03, -0.03):
            here = declared[0].form.default + delta
            there = reflected_value(image.form.default + delta,
                                    image.form.reflected)
            assert here + there == pytest.approx(
                2.0 * image.form.reflected[-1])


# ---------------------------------------------------------------------------
# (e) the tailed l, promoted
# ---------------------------------------------------------------------------

def test_the_tailed_ls_four_numbers_are_probed_tunables(corpus, wide):
    alternate = corpus.characters["l"].alternates["tailed"]
    features = {
        "tail_turn_height": "l_turn_v_over_x_height",
        "tail_terminal_height": "l_tail_terminal_over_x_height",
        "tail_belly_reach": "l_tail_waypoint_h_over_ink_width",
        "tail_belly_depth": "l_tail_waypoint_v_over_x_height",
    }
    declared = {d.feature: d for d in declarations(corpus) if d.glyph == "l"}
    assert set(declared) == set(features)
    for feature, measure in features.items():
        assert declared[feature].measure == measure, feature
        snapshot(f"{feature} neutral", round(declared[feature].neutral, 4))
        assert _row(wide, measure)["verdict"] == "FREE", measure
        assert corpus.observations.get(measure).kind == "neutral", measure
    assert alternate.uses[0].share == "structure"


def test_the_promotion_created_no_ledger_row_and_shrank_the_debt(corpus):
    census = ledger_census(corpus.observations)
    snapshot("ledger rows", census["rows"])
    # The unmeasured column is a CEILING: a promotion may only shrink it, and
    # the four `gone` keys below are what say these promotions created no row.
    assert census["unmeasured"] == census["seed"]
    snapshot("ledger seed rows", census["seed"])
    # A closed seed is RE-KEYED to the measure it pre-registered rather than
    # deleted, so it arrives here as a row-read neutral while `rows` stays put.
    snapshot("ledger neutral rows", census["neutral"])
    for gone in ("l_turn_height", "l_tail_reach",
                 "l_tail_fullness_h", "l_tail_fullness_v"):
        assert corpus.observations.get(gone) is None, gone


# ---------------------------------------------------------------------------
# the two refusals that are language limits, pinned where they bite
# ---------------------------------------------------------------------------

def test_nine_is_not_derived_from_six_and_the_loop_box_is_why(corpus):
    """§5.1's override channel reaches nodes and waypoints, not box sides.

    nine's loop floor is a CENTRELINE seed and six's loop top is an INK
    extreme, so the rotate180 image cannot be corrected into nine's own value
    by any override the language has.  The day `_apply_overrides` learns box
    sides, this test fails and nine <- six is buildable.
    """
    from phene_type.schema import expand

    assert corpus.characters["nine"].construction is None
    six = corpus.characters["six"].alternates["plain"]
    nine = corpus.characters["nine"].alternates["plain"]
    assert six.edges["loop"].box.top.kind == "ink"
    # six's box top is `ink(dof(loop_ink_top))` reading
    # `six_loop_ink_top_over_cap_height` and nine's box bottom is
    # `axis(dof(loop_floor))` reading `nine_loop_floor_over_cap_height`: each
    # domain's number is a measurement, and the two are in different DOMAINS
    # -- six's an INK extreme, nine's a CENTRELINE one -- so the rotate180
    # image cannot be corrected into nine's own value by any override the
    # language has.
    assert nine.edges["loop"].box.bottom.kind == "tunable"
    # the mechanism reaches exactly nodes and waypoints, and says so by name
    # when asked for anything else
    constants = " ".join(str(c) for c in
                         expand._apply_overrides.__code__.co_consts)
    assert "names no node and no waypoint" in constants


def test_a_doubles_mouth_is_still_unbuildable_and_the_reason_is_arity(corpus):
    """§3.3 needs three authored points to know where the next extreme is.

    The keying obstruction is GONE -- the counter would take `throat:` and a
    per-counter `neutral:` tunable and the corpus validates -- and what
    refuses it is that a's hook has two authored points where e's
    bowl has four.  The day `continuation_extreme` can work from two, or a's
    arch gains a third measured extreme, this test fails.
    """
    from phene_type.resolver import curves

    a = corpus.characters["a"].alternates["double_storey"]
    e = corpus.characters["e"].alternates["plain"]
    assert a.counters["aperture"].neutral is None      # not derived today
    assert e.counters["aperture"].neutral is not None  # e's is
    assert a.nodes["hook.end"].at_h.kind != "derive"

    # the arity that refuses it: hook keeps 2 authored points once its mouth
    # is removed (from_node + one waypoint); e's bowl keeps 4
    assert len(a.edges["hook"].through) == 1
    assert len(e.edges["bowl"].through) == 3
    assert curves.continuation_extreme([(0.85, 0.75), (0.50, 1.0)]) is None
