"""Punctuation, measured: 158 verdict rows and nothing authored.

Twelve marks were measured against the two the corpus already draws (period,
comma) and against the dot the tittle registry owns (i's), landing 158 verdict
rows over the bound population and **authoring no glyph and no ledger row**.

What each block below pins:

* the rows are owned and typed -- every row carrying
  ``batch: punctuation`` is one of the probe's own ``LANDED`` measures, and
  every one of them has a ``domains.json`` entry;
* the central findings, as assertions rather than prose: the colon's
  lower dot IS the period, the semicolon's lower element IS the comma, the
  semicolon's upper dot sits at the colon's, and -- the negative results --
  i's tittle is NOT the period's dot, the apostrophe is NOT the right single
  quote, and the comma's head is usually not the period either;
* the probe module still reproduces the readings it published on the
  replication set, which is the half cheap enough to stand in the suite and
  the half that pins the METHOD;
* **nothing moved**: the measurement left the ledger at the same 145 rows and
  put no punctuation glyph into the corpus -- the construction sketches were
  reviewed before anything was authored.

The sketches were authored afterwards against these rows
(`tests/test_dot_family.py`), so the "the ledger is unchanged" assertions
below are stated as *145 plus exactly the four rows that authoring added*,
which is the same claim.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from conftest import requires_proprietary_refs
from phene_type.schema.evidence_check import default_verdicts_path, load_wide
from phene_type.schema.loader import load_corpus
from snapshot import snapshot

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"

#: the tag nothing else carries.  How many rows carry it is a
#: snapshot, not a constant.
BATCH = "punctuation"


@pytest.fixture(scope="module")
def wide():
    return load_wide()


@pytest.fixture(scope="module")
def corpus():
    return load_corpus()


@pytest.fixture(scope="module")
def probe():
    """The probe module itself, imported the way the tools import each other."""
    sys.path.insert(0, str(TOOLS))
    import measure_punctuation  # noqa: E402

    return measure_punctuation


@pytest.fixture(scope="module")
def artifact():
    path = ROOT / "refdata" / "wide" / "punctuation.json"
    if not path.is_file():
        # Per-face raw artifact, not version-controlled (BOUNDARIES §3);
        # a clean clone regenerates it with tools/measure_punctuation.py.
        pytest.skip("refdata/wide/punctuation.json not present (per-face raw "
                    "artifact -- regenerate with tools/measure_punctuation.py)")
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# the landing
# ---------------------------------------------------------------------------

def test_pu_the_batch_owns_its_rows(probe):
    """The rows tagged `punctuation` are exactly the probe's ``LANDED`` set.

    There is no landing ORDER to assert: the append-only discipline is retired
    (BOUNDARIES §2 rule 7's amendment) and `verdicts.json` is regenerated whole
    by `tools/regenerate_evidence.py`, sorted by measure name.  What is
    load-bearing is that the tag selects exactly the probe's own ``LANDED``
    list.
    """
    rows = json.loads(default_verdicts_path().read_text(encoding="utf-8"))
    landed = [r for r in rows if r.get("batch") == BATCH]
    snapshot("landed row count", len(landed))
    assert {r["measure"] for r in landed} == set(probe.LANDED)
    assert {r["corpus"] for r in landed} == {"wide2"}


def test_pu_every_landed_row_is_typed_in_the_sidecar():
    """A row with no domain entry cannot be cited: §6.2 rule 4 needs one."""
    rows = json.loads(default_verdicts_path().read_text(encoding="utf-8"))
    domains = json.loads(
        default_verdicts_path().with_name("domains.json")
        .read_text(encoding="utf-8"))["measures"]
    for row in (r for r in rows if r.get("batch") == BATCH):
        entry = domains[row["measure"]]
        assert entry["note"], row["measure"]
        assert entry["space"] in ("ink", "centreline"), row["measure"]
        assert entry["axis"] in ("h", "v", "none"), row["measure"]


def test_pu_every_row_is_over_the_whole_bound_population(wide, probe):
    """No SUBSET-POPULATION row: every mark is drawn by all 72 faces.

    Four rows read on fewer than 72 and each one is a *feature* census rather
    than a missing glyph -- the question mark's arch is not cut by a
    horizontal line on five faces, and two faces draw their double quote as
    one connected mark.
    """
    partial = {}
    for measure in probe.LANDED:
        row = wide.rows[measure]
        assert "SUBSET-POPULATION" not in row.get("flags", ()), measure
        if row["n"] != 72:
            partial[measure] = row["n"]
    assert partial == {
        "question_arch_left_terminal_v_over_cap_height": 67,
        "question_arch_split_v_over_cap_height": 67,
        "quotedblright_gap_over_lc_stem": 70,
        "quotedblright_mark_width_over_single_ratio": 70,
    }


# ---------------------------------------------------------------------------
# the findings, as assertions
# ---------------------------------------------------------------------------

def test_pu_the_colon_is_the_period_drawn_twice(wide, artifact):
    """The congruence a `use: {device: period/dot}` composition would claim.

    Both size ratios read INVARIANT at 1.00, and the two dots of the colon
    are the same size as each other on 71 of 72 faces.  The *placement* half
    is weaker than the size half, and that is the finding: seven faces raise
    the lower dot off the baseline the period sits on.
    """
    for measure in ("colon_lower_over_period_width_ratio",
                    "colon_lower_over_period_height_ratio",
                    "colon_upper_over_lower_dot_width_ratio",
                    "colon_upper_over_lower_dot_height_ratio"):
        row = wide.rows[measure]
        assert row["verdict"] == "INVARIANT", measure
        assert abs(row["mean"] - 1.0) < 0.01, measure
    census = artifact["census"]
    snapshot("colon_dots_same_size", census["colon_dots_same_size"])
    snapshot("colon_lower_is_period", census["colon_lower_is_period"])


def test_pu_the_semicolon_is_the_colons_dot_over_the_comma(wide, artifact):
    """The composition, measured rather than assumed."""
    assert wide.rows["semicolon_lower_over_comma_height_ratio"]["verdict"] \
        == "INVARIANT"
    delta = wide.rows["semicolon_over_colon_upper_dot_top_delta"]
    assert abs(delta["mean"]) < 0.002          # x-heights: the same height
    assert delta["sd"] < 0.01
    census = artifact["census"]
    snapshot("semicolon_lower_is_comma", census["semicolon_lower_is_comma"])
    snapshot("semicolon_upper_at_colon_upper",
             census["semicolon_upper_at_colon_upper"])


def test_pu_the_tittle_is_not_the_periods_dot(wide, artifact):
    """A NEGATIVE result, and the most consequential one here.

    `params.yaml`'s tittle registry gives period, comma, i and j one
    `$tittle.size`.  The population does not: i's dot is smaller than the
    period's on the great majority of faces, and only 13 of 72 draw them the
    same size.
    """
    for measure in ("i_tittle_over_period_width_ratio",
                    "i_tittle_over_period_height_ratio"):
        row = wide.rows[measure]
        assert row["verdict"] == "FREE", measure
        assert row["mean"] < 0.95, measure     # the tittle is the smaller dot
    snapshot("i_tittle_size_is_period",
             artifact["census"]["i_tittle_size_is_period"])


def test_pu_the_apostrophe_is_not_the_right_single_quote(wide, artifact):
    """Measured, not assumed.

    Not one face of the bound population maps U+0027 and U+2019 to the same
    glyph, the apostrophe is a straight-axis mark on 64 faces while the right
    quote is comma-derived on 60, and it is the narrower mark besides.
    """
    census = artifact["census"]
    assert census["apostrophe_is_quoteright_glyph"] == 0   # not one face
    snapshot("apostrophe_straight_axis", census["apostrophe_straight_axis"])
    snapshot("quoteright_straight_axis", census["quoteright_straight_axis"])
    assert wide.rows["apostrophe_over_quoteright_width_ratio"]["mean"] < 0.8


def test_pu_the_period_dot_form_is_bimodal(wide, artifact):
    """The dot family's alternate-existence fact.

    Fill ratio is ink area over ink-box area: a circle reads pi/4 = 0.785 and
    a rectangle 1.0.  54 faces draw a round period, 17 a square one, and one
    (a lozenge) is neither -- so the corpus's square dot is a *alternate*, and a
    minority one.
    """
    census = artifact["census"]
    snapshot("period_dot_round", census["period_dot_round"])
    snapshot("period_dot_square", census["period_dot_square"])
    # a lozenge face is neither; the census counts it rather than naming it,
    # because nothing outside the manifest may name a population face
    snapshot("period_dot_other", len(census["period_dot_other"]))
    # the three add up to the whole population, which is the rule
    assert census["period_dot_round"] + census["period_dot_square"] \
        + len(census["period_dot_other"]) == 72
    assert wide.rows["period_dot_fill_ratio"]["verdict"] == "FREE"


def test_pu_the_exclamation_bar_narrows_downward(wide, artifact):
    """Nearly every face; the exceptions draw it monoline, none inverts it."""
    row = wide.rows["exclam_bar_taper_ratio"]
    assert row["mean"] < 0.7                    # foot over top
    assert row["max"] <= 1.0                    # nobody widens it downward
    snapshot("exclam_bar_narrows_downward",
             artifact["census"]["exclam_bar_narrows_downward"])


def test_pu_the_dash_folklore_is_only_roughly_true(wide):
    """en = n's advance, em = m's advance, em = one em: all three FREE.

    Each holds near 1 on average and none holds face by face -- the point of
    testing folklore rather than repeating it.
    """
    for measure, lo, hi in (("endash_advance_over_n_advance_ratio", 0.9, 1.05),
                            ("emdash_advance_over_m_advance_ratio", 0.95, 1.1),
                            ("emdash_advance_over_em", 0.85, 1.0)):
        row = wide.rows[measure]
        assert row["verdict"] == "FREE", measure
        assert lo <= row["mean"] <= hi, measure
        assert row["range"] > 0.3, measure       # nowhere near an identity


def test_pu_the_parens_are_one_mirrored_form(wide, artifact):
    """Span ratio INVARIANT at 1.000, and the ink mirrors on 66 of 72."""
    row = wide.rows["parenright_over_parenleft_span_ratio"]
    assert row["verdict"] == "INVARIANT"
    assert abs(row["mean"] - 1.0) < 0.001
    assert artifact["census"]["parenright_is_mirrored_parenleft"] == 66
    # ascender-to-below-descender, not cap-to-baseline
    assert wide.rows["parenleft_span_over_cap_height"]["mean"] > 1.3
    assert abs(wide.rows["parenleft_top_over_ascender_ratio"]["mean"] - 1) < 0.05


# ---------------------------------------------------------------------------
# the reproduction guard
# ---------------------------------------------------------------------------

@pytest.mark.slow
@requires_proprietary_refs
def test_pu_the_probe_reproduces_its_published_reference_readings(probe):
    """`python tools/measure_punctuation.py --check` runs exactly this.

    The replication set is the guard's whole population: cheap
    enough for the suite, and the half that pins the METHOD.
    """
    faces = {label: probe.measure_face(profile)
             for label, profile in probe.replication_set()}
    from phene_type.evaluate import subsets
    roles = {role for role, *_ in subsets.reference_roles(
        refdata=Path(__file__).resolve().parents[1] / "refdata")}
    assert set(faces) == roles
    for measure, expected in probe.EXPECTED.items():
        for face, value in expected.items():
            assert round(float(faces[face][measure]), 4) == value, \
                (measure, face)


def test_pu_every_pre_registered_census_is_recorded(probe, artifact):
    """The official run asserts these; this pins that it did, in the artifact.

    One key is read through a fallback: nothing outside the manifest may name
    a population face.  The pre-registration used to name the one face whose
    period is neither round nor square, and it counts it instead -- a tool may
    not spell a population face.  The ARTIFACT may, and the artifact that
    ships predates that rule, so a missing ``*_n`` key is satisfied by the
    length of the list it counts.  The next official run writes both.
    """
    census = artifact["census"]
    for key, expected in probe.CENSUS.items():
        if key not in census and key.endswith("_n") and key[:-2] in census:
            assert len(census[key[:-2]]) == expected, key
            continue
        assert census[key] == expected, key


def test_pu_the_method_documents_every_probe_family(probe):
    """A pre-registration that omits a probe is not one."""
    for key in ("conventions", "bands", "size ratios", "placement deltas",
                "ink defects", "fill ratio", "exclam bar taper",
                "question arch", "question tail", "quote form",
                "paren thickness", "spacing"):
        assert key in probe.METHOD and len(probe.METHOD[key]) > 80, key


# ---------------------------------------------------------------------------
# nothing moved
# ---------------------------------------------------------------------------

def test_pu_the_round_authored_no_glyph(corpus):
    """The measurement landed verdict rows and nothing else.

    Every mark the §7 construction sketches covered is now in the corpus: the
    twelve sketched marks arrived with the descriptions that cite them,
    afterwards -- which is the order §9.4 says the ledger law requires.  So
    the assertion is inverted rather than deleted: every sketched mark is
    HERE, and two more the sketches named in passing (the two double quotes)
    are with them.
    """
    for name in ("colon", "semicolon", "question", "exclam", "hyphen",
                 "endash", "emdash", "quoteleft", "quoteright", "apostrophe",
                 "parenleft", "parenright", "quotedblleft", "quotedblright"):
        assert name in corpus.characters, name
    assert len(corpus.characters) == 101      # the 101 characters, stated once


#: The four rows the measurement pre-registered and did not land, and the
#: authoring of the dot family did -- one per feature dial.  They are named
#: here so this module's "no ledger row was added" claim stays exact rather
#: than approximate: everything on the ledger that this module's probe
#: measures arrived with the descriptions that cite it, afterwards, which is
#: the order the ledger law requires (§9.4).
AUTHORED_LATER = {
    "period_dot_ink_height_over_x_height",
    "comma_ink_top_over_x_height",
    "i_tittle_ink_height_over_x_height",
    "i_tittle_gap_over_x_height",
}


def test_pu_the_round_added_no_ledger_row(corpus):
    """An uncited ledger row is an `orphan-observation`, and the measurement
    cites nothing.

    The ledger has MOVED since -- the marks were authored later, against these
    rows -- so the claim is checked the only way it can still be checked:
    everything on the ledger that this module's probe measures is exactly the
    four rows of ``AUTHORED_LATER``, and none of the rows the authoring added
    is a SEED, so the debt the measurement refused to take on is still not
    taken on.
    """
    rows = set(corpus.observations.rows)
    snapshot("ledger rows", len(rows))
    assert rows & AUTHORED_LATER == AUTHORED_LATER
    # every other row on the ledger comes from elsewhere; this probe
    # authored none of them
    # 251 -> 266 with batch 6's at sign, whose probe landed fifteen of them
    # 266 -> 267 when that at sign's ring was rewound counter-clockwise and
    # its tail re-placed from the skeleton instrument: two of its rows are
    # withdrawn and two land, and only one of the withdrawn pair was ever on
    # the ledger, so the count moves by the net -- one.
    # 267 -> 279 with batch 6's ampersand: twelve ledger rows, the crossing
    # the first landing measured by reference now found by the resolver
    # 279 -> 282 with the at sign's inner a re-placed: six rows in (two
    # skeleton attachments, four bowl extremes), three centre-line rows out
    # 282 -> 296 with the teardrop terminal: fourteen swell rows, twelve
    # neutrals and two class-indexed norms; 296 -> 292 when the four ends the
    # serif class thins withdrew theirs; 292 -> 293 with the bar-less G's
    # jaw top (`G_jaw_top_over_cap_height`); 293 -> 294 with the 2's
    # shoulder reach (`two_shoulder_reach_control`, batch 5); 294 -> 295 with
    # the six's side extreme (`six_outer_extreme_v_over_ink_height`); 295 ->
    # 297 with the nine's side extreme and bottom column
    # (`nine_outer_extreme_v_over_ink_height`, `nine_arc_bottom_over_ink_width`);
    # 297 -> 298 with the double-storey g's loop top
    # (`g_loop_ink_top_over_x_height`); 298 -> 296 when the a's spur left the
    # stem's foot: its height control (`a_spur_control`) and the apex row it
    # aimed at (`a_spur_apex_v_over_ink_height`) both went; 296 -> 295 when
    # the j's tail end came to stand level with its own bottom and its
    # height row (`j_tail_terminal_over_descender`) left the ledger; 295 ->
    # 293 when the f's hook end came to stand level with its crown: its end
    # control (`f_hook_end_control`) and the ink row it aimed at
    # (`f_hook_terminal_ink_bottom_over_x_height`) both went; 293 -> 292
    # when the s's upper side came to stand on its ink row: the control
    # that derived its centreline (`s_side_control`) went; 292 -> 290
    # when the three's two free ends came to stand on their terminal-end
    # rows: two hand controls and the two ink rows they aimed at went, and
    # the two end-height rows came in; 290 -> 289 when the r's arm end came
    # to be cut where its crown's quadrant, continued, meets the right limit
    # and its height seed (`r_arm_height`) left with its last consumer;
    # 289 -> 290 with the single-storey g's tail turn
    # (`g_tail_turn_over_descender`); 290 -> 291 when the s's upper
    # terminal came to stand its reach inside the right limit
    # (`s_upper_terminal_inset_over_ink_width`)
    assert len(rows - AUTHORED_LATER) == 291
    seeds = [k for k, r in corpus.observations.rows.items()
             if r.kind == "seed"]
    # the unmeasured column is a CEILING: the measurement grew no debt, and
    # three of its refused seeds (`comma_tip_depth`, `comma_tip_reach`,
    # `comma_fullness`) have since closed on the rows that measured them.
    # Four more came off without measuring anything: ten crossing seeds
    # spelled six meeting positions, and the four spare numbers were never
    # degrees of freedom.  Two more closed on 2026-11-23, the six's and the
    # nine's end heights, on the rows that read where each stroke ends.  One
    # left with its last consumer on 2026-12-02: the r's arm end height.
    assert len(seeds) == 11


def test_pu_the_comma_seeds_are_recorded_as_refused_not_settled(probe):
    """The five-corner lesson, applied before it could be repeated.

    `comma_tip_depth` pre-registers `comma_tip_v_over_x_height`, a SKELETON
    quantity.  The probe measures the comma's INK bottom and deliberately
    does NOT name its row after that probe: the two differ by half a stroke
    width, which is exactly the domain error the corner diagnosis found.
    """
    refused = {seed for seed, _probe, _why in probe.SETTLING_REFUSED}
    assert refused == {"comma_tip_depth", "comma_tip_reach", "comma_fullness"}
    landed = set(probe.LANDED)
    for _seed, name, _why in probe.SETTLING_REFUSED:
        assert name not in landed, name
    assert "comma_ink_depth_over_x_height" in landed


def test_pu_the_settling_register_still_names_its_own_measures(probe):
    """The register names only measures the probe itself lands or refuses.

    The half of this that checked the text of an archived record is retired
    rather than re-pointed: that document is not in a clone.

    What is kept needs no document at all -- it is a property of the probe,
    which is what a cloner runs: every entry of ``SETTLING_REGISTER`` names a
    measure the probe actually landed or actually refused, and no entry is a
    dangling name.  The probe stays self-describing.
    """
    landed = set(probe.LANDED)
    refused = {name for _seed, name, _why in probe.SETTLING_REFUSED}
    for where, _what, measure, _value, _detail in probe.SETTLING_REGISTER:
        assert measure in landed or measure in refused, (
            f"{measure} ({where}) is in SETTLING_REGISTER but the probe "
            f"neither lands nor refuses it")
        assert where and where.split()[-1], where
