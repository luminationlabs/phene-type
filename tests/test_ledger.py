"""The observation ledger and its checks.

Two kinds of test, as elsewhere in this suite.  **Mechanism tests** exercise
the ledger schema, the parse-time join and the F10/F11/F13 checkers on small
hand-built fixtures.  **Corpus tests** assert the properties the
shipped corpus holds: the census, the row counts by kind, and the
byte-identity everything else rests on (that one lives in
``tests/test_constructs_on_letters.py``).
"""

from __future__ import annotations

import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest

from phene_type.model.errors import SchemaError
from phene_type.model.observations import on_seed_grid, references
from phene_type.schema.ledger_check import check_ledger, ledger_census
from phene_type.schema.loader import (
    bindings_path,
    corpus_root,
    ledger_path,
    load_corpus,
    observations_root,
)
from phene_type.schema.magnitudes import grep_magnitudes, magnitudes
from phene_type.schema.observed import load_observations
from snapshot import snapshot

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def corpus():
    return load_corpus()


def _ledger(tmp_path: Path, body: str):
    path = tmp_path / "observed.yaml"
    path.write_text("observations:\n" + textwrap.indent(textwrap.dedent(body),
                                                        "  "))
    return load_observations(path)


# ---------------------------------------------------------------------------
# §1.2 -- the row schema
# ---------------------------------------------------------------------------

def test_all_five_kinds_parse(tmp_path):
    """§1.2's closed set, one row each.

    Six until FACT3-RETIREMENT §7.3 deleted ``sample``: §4 said
    the kind goes when its last row is replaced, and §7.4 replaced them all.
    """
    ledger = _ledger(tmp_path, """\
        B_upper_over_lower: {kind: universal, value: 0.94}
        X_banded: {kind: norm, columns: {sans/grotesque: 0.9, sans/humanist: 0.8}}
        R_bowl_widest_control: {kind: control, value: 0.75,
                                aims_at: R_bowl_widest_v_over_ink_height,
                                reason: "an arc peaks below its control, and
                                  the peak-to-control step is no row's"}
        B_upper_widest_v_over_ink_height: {kind: neutral, value: 0.75,
                            reason: "a house choice off its row's mean"}
        l_turn_height: {kind: seed, value: 0.25,
                        settles: l_turn_over_x_height}
        """)
    assert ledger.by_kind() == {"universal": 1, "norm": 1, "control": 1,
                                "neutral": 1, "seed": 1}


def test_the_sample_kind_is_refused(tmp_path):
    """The retirement, as a load error (FACT3-RETIREMENT §7.3)."""
    with pytest.raises(SchemaError, match="unknown observation kind 'sample'"):
        _ledger(tmp_path, """\
            s_terminal_face_centre: {kind: sample, n: 3, value: 0.75,
                                     readings: [0.736, 0.752, 0.778],
                                     record: "terminal face centre 0.736-0.778"}
            """)


def test_a_duplicate_key_is_a_load_error(tmp_path):
    """The same guard ``load_letter`` applies to letters."""
    path = tmp_path / "observed.yaml"
    path.write_text("observations:\n"
                    "  l_turn_height: {kind: seed, value: 0.25, settles: probe}\n"
                    "  l_turn_height: {kind: seed, value: 0.30, settles: probe}\n")
    with pytest.raises(SchemaError, match="duplicate key"):
        load_observations(path)


def test_a_seed_must_pre_register_its_probe(tmp_path):
    with pytest.raises(SchemaError, match=r"must state \['settles'\]"):
        _ledger(tmp_path, "l_turn_height: {kind: seed, value: 0.25}\n")


def test_a_seed_value_is_on_the_coarse_grid(tmp_path):
    """§1.1: §10.7's rule survives as the ledger's seed-vocabulary rule."""
    with pytest.raises(SchemaError, match="off the 0.05 grid"):
        _ledger(tmp_path,
                "l_turn_height: {kind: seed, value: 0.27, settles: probe}\n")


def test_no_row_of_any_kind_may_name_a_face(tmp_path):
    """``ledger-names-a-face``, the gate that OUTLIVED the kind it was on.

    It was ``sample-names-a-face``, because a sample row was the one place a
    face name used to be normal; the ``sample`` kind is gone and the gate was
    generalised rather than deleted with it.  The alphabet is
    every face of the POPULATION, read from the manifest, and the manifest is
    the one file allowed to spell one.  So this test draws its offending
    names from the same place the gate does instead of spelling any -- both
    ends of the alphabet, because it is matched longest-name-first and a
    short name must not be shadowed by a long one it prefixes.
    An ERROR and not a lint finding -- a finding that only warns keeps nothing
    -- and it fires on every kind, over every text a reader sees.
    """
    alphabet = references()
    assert len(alphabet) > 3, "no population manifest installed"
    for face in (alphabet[0], alphabet[-1]):
        for row in ('{kind: neutral, value: 0.7,'
                    f' reason: "measured on {face}"}}',
                    '{kind: universal, value: 0.94,'
                    f' reason: "{face} reads 0.94"}}',
                    '{kind: control, value: 0.75, aims_at: s_widest,'
                    f' reason: "aimed at what {face} draws"}}',
                    # the gate reaches the structured refusal's own words
                    # exactly as it reaches any other prose a reader sees.
                    '{kind: seed, value: 0.25, settles: s_probe,'
                    ' refused: {row: none, read: none,'
                    f' reason: "a guess, taken next to {face}"}}}}'):
            with pytest.raises(SchemaError, match="ledger-names-a-face"):
                _ledger(tmp_path, f"s_row: {row}\n")


def test_a_control_must_name_the_measurement_it_renders(tmp_path):
    with pytest.raises(SchemaError, match=r"must state \['aims_at'\]"):
        _ledger(tmp_path, "R_c: {kind: control, value: 0.75}\n")


def test_an_unknown_kind_is_refused(tmp_path):
    with pytest.raises(SchemaError, match="unknown observation kind"):
        _ledger(tmp_path, "x: {kind: guess, value: 0.5}\n")


# ---------------------------------------------------------------------------
# §1.3/§1.4 -- the reference forms and the parse-time join
# ---------------------------------------------------------------------------

@pytest.fixture
def sandbox(tmp_path):
    root = tmp_path / "corpus"
    shutil.copytree(corpus_root(), root)
    return root


def _sandbox_ledger(root: Path) -> Path:
    """Materialise the sandbox's own copy of the ledger, once.

    BOUNDARIES §2.3 moved the ledger out of the corpus, so ``copytree`` of
    ``corpus_root()`` no longer brings it along.  Doctoring one takes a copy
    into the corpus root, which ``ledger_path`` then prefers -- §2.2's swap
    seam, used here to keep the shipped ledger untouched.
    """
    path = root / "observed.yaml"
    if not path.is_file():
        shutil.copy(ledger_path(), path)
    return path


def _rows(root: Path, body: str) -> None:
    """Append rows to the sandbox's shipped ledger (never replace it)."""
    path = _sandbox_ledger(root)
    path.write_text(path.read_text().rstrip("\n") + "\n\n"
                    + textwrap.indent(textwrap.dedent(body), "  ") + "\n")


def _swap(root: Path, letter: str, old: str, new: str):
    path = next(p for p in sorted(root.rglob(f"{letter}.yaml")) if p.stem == letter)
    text = path.read_text()
    assert old in text, old
    path.write_text(text.replace(old, new))


def _sandbox_bindings(root: Path) -> Path:
    """Materialise the sandbox's own copy of the BINDING TABLE, once.

    The twin of :func:`_sandbox_ledger`: the table and the ledger are one
    tier and ``bindings_path`` prefers a corpus-local copy exactly as
    ``ledger_path`` does, so doctoring a binding is the same gesture as
    doctoring a row -- and it is the gesture that doctors a CITATION, because
    the corpus holds none.
    """
    path = root / "bindings.yaml"
    if not path.is_file():
        shutil.copy(bindings_path(), path)
    return path


def _bindings_swap(root: Path, old: str, new: str):
    path = _sandbox_bindings(root)
    text = path.read_text()
    assert text.count(old) == 1, old
    path.write_text(text.replace(old, new))


def _ledger_swap(root: Path, old: str, new: str):
    path = _sandbox_ledger(root)
    text = path.read_text()
    assert text.count(old) == 1, old
    path.write_text(text.replace(old, new))


def test_a_reference_joins_its_row_and_keeps_its_provenance(corpus):
    """R is the type specimen (§1.6).

    The row does not TYPE a number: it `derive:`s a CENTRELINE row,
    `R_bowl_skeleton_widest_v_over_ink_height` -- BANDED, n 72, sd 0.0188,
    inside its own tolerance -- so the specimen reads the population's 0.722
    where a house 0.75 used to stand.  Everything else about the join is
    what it always was.
    """
    value = corpus.characters["R"].alternates["plain"].edges["bowl"].through[1].v
    assert value.kind == "number" and value.number == 0.722
    assert value.origin.key == "R_bowl_widest_control"
    assert value.origin.kind == "control"
    # the SOURCE is what the corpus authored, and the corpus authors the
    # freedom's name.  The row is still on the Origin, which is where every
    # consumer reads it (`generate_genomes.declared_tunables` learned that the
    # hard way).
    # and the corpus states the DOMAIN the freedom is read in, which
    # is part of what it authored, so it is part of the source too.
    assert value.source == "axis(dof(bowl_widest_control))"
    assert corpus.bindings.get("bowl_widest_control").form == "control"


def test_a_reference_to_no_row_is_a_load_error(sandbox):
    """The reference lives in the binding, so that is what this doctors."""
    _bindings_swap(sandbox, "control: row(R_bowl_widest_control)",
                   "control: row(R_nowhere)")
    with pytest.raises(SchemaError, match="unknown-observation"):
        load_corpus(sandbox)


def test_each_binding_form_draws_from_its_own_kinds(sandbox):
    """§1.3's rule, now stated by the binding: a form draws from its kinds.

    The heads were distinct so a reader could see which claim was being made
    without opening the ledger; the distinction is kept and lives one file
    over, where a reader sees all of them at once.
    """
    _bindings_swap(sandbox, "control: row(R_bowl_widest_control)",
                   "seed: row(R_bowl_widest_control)")
    with pytest.raises(SchemaError, match="is kind 'control'"):
        load_corpus(sandbox)


def test_an_unbound_freedom_is_a_load_error(sandbox):
    """A freedom the table does not bind has no value, and says which."""
    _bindings_swap(sandbox, "  bowl_widest_control: {control:",
                   "  bowl_widest_control_renamed: {control:")
    with pytest.raises(SchemaError, match="unbound-freedom"):
        load_corpus(sandbox)


def test_the_join_runs_before_expansion_so_derivations_inherit_values(corpus):
    """S has no ``alternates:`` at all and inherits s's joined body.

    The consumer list names s and only s, which is what makes F11's subject
    rule correct: the value reached S through expansion, not through a second
    reference, so S is not charged with reading s's row.
    """
    generated = corpus.characters["S"].alternates["plain"].edges["spine"]
    waypoint = next(w for w in generated.through
                    if getattr(w, "id", None) == "side")
    # The side's INK stands in from the ink left by the measured ink row
    # (0.0326, n 72, sd 0.0211), so the waypoint's ink claim reads 0.033.
    # The JOIN is what this test is about.
    inner = waypoint.h.form.inner
    assert waypoint.h.kind == "ink"
    assert inner.form.default == 0.033 and inner.form.origin.kind == "neutral"
    assert all(site.startswith("s/") for site in corpus.observations.consumers[
        "s_upper_bowl_inboard_over_ink_width"])


def test_a_neutral_less_tunable_reads_its_admission_citation(corpus):
    tunable = corpus.characters["P"].alternates["plain"].nodes["bowl.foot"].at_v.form
    # `P_bowl_foot_over_ink_height` is ROW-READ: the per-genome part is an
    # override (tunables.bowl_foot) and the row resolves the bound
    # population's own mean.
    assert tunable.name == "bowl_foot" and tunable.default == 0.491
    assert tunable.origin.key == "P_bowl_foot_over_ink_height"
    assert tunable.origin.kind == "neutral"


def test_the_near_hint_is_gone_and_its_numbers_are_a_measured_angle(corpus):
    """A hint COMPONENT is a value, and the ``near:`` hint is retired.

    ``near:`` hints are not "numbers that assert nothing": the deletion test
    falsifies that, so the components are ledger references.  The construct
    itself is gone -- the pair was one degree of freedom spelled twice, and
    what a population face states is where round the host the branch leaves
    it.  Q's node is placed by its tail's own ``meets: around:``, off a
    measured FREE row, and no corpus node carries a hint at all.
    """
    node = corpus.characters["Q"].alternates["plain"].nodes["root"]
    assert node.at_h.kind == "around"
    around = node.at_h.form
    assert around.host == "bowl"
    assert around.angle.origin.key == "Q_tail_joint_angle"
    assert corpus.observations.rows["Q_tail_joint_angle"].kind == "seed"
    for letter in corpus.characters.values():
        for alternate in letter.alternates.values():
            for other in alternate.nodes.values():
                for value in (other.at_h, other.at_v):
                    form = getattr(value, "form", None)
                    assert getattr(form, "near", None) is None


def test_the_off_grid_exemption_is_the_six_ring_angles(corpus):
    """§1.1's grid rule has one narrow, marked exemption, and this is why.

    It was Q's ``near:`` pair: a coordinate on another edge's CURVE, whose
    precision is the curve's rather than the author's, and whose coarsening to
    the 0.05 grid was measured to move the resolved skeleton under every
    genome.  Six RING ANGLES replace those ten hint numbers and the exemption
    carries those six: the argument is the same one in a different unit, since
    the grid step for an angle is 0.05 of a degree.
    """
    for key in ("Q_tail_joint_angle", "g_ear_root_angle", "g_link_foot_angle",
                "g_link_top_angle", "nine_joint_angle", "six_joint_angle"):
        row = corpus.observations.get(key)
        assert row.kind == "seed" and row.projection is True, key
        assert not on_seed_grid(row.value), key


def test_a_scaled_refs_multiplier_may_be_a_declared_dof(corpus):
    """§7.2/§7.3: g's and j's tail depths are FREE-cited and promote."""
    form = corpus.characters["g"].alternates["single_storey"].nodes["tail.end"].at_v.form
    # The row is signed downward and the tunable is a positive
    # times-of-descender multiplier, so the neutral is
    # `derive: -row(g_tail_terminal_over_descender)` -- a frame convention
    # expressed over the row instead of a number retyped beside it.
    assert form.ref == "descender" and form.times == 0.322
    assert form.times_tunable.name == "tail_depth"
    assert form.times_tunable.origin.key == "g_tail_terminal_over_descender"


# ---------------------------------------------------------------------------
# §1.4 -- the norm join: the one GENOME-INDEXED kind
#
# A norm row resolves where a class table resolves, through the genome's own
# `class:`.
# f's stem centre is the shipped case -- BANDED over 72 faces, eta-squared
# 0.61, where one number 0.45 would otherwise stand for every genome.
# ---------------------------------------------------------------------------

#: The row f cites, and its four columns, read off the ledger rather than
#: retyped: the assertion is that the RESOLVER picks the genome's own one.
_NORM_ROW = "f_stem_centre_over_ink_width"


def _f_foot_h(corpus, genome):
    """f's foot node, in description-frame h, under one genome."""
    from phene_type.resolver.resolve import resolve_with_diagnostics

    glyph = resolve_with_diagnostics(corpus, genome, genome.seed).glyphs["f"]
    frame = glyph.frame
    x = dict(glyph.anchors)["foot"][0] if hasattr(glyph, "anchors") else None
    if x is None:                       # read it off the resolved segment
        segment = next(s for s in glyph.segments if s.parent_edge == "stem")
        x = segment.centerline[-1][-1][0]
    return (x - frame.body_left) / (frame.body_right - frame.body_left)


# `reference-fit` is retired; it
# read ("reference-fit", "grotesque").
@pytest.mark.parametrize("name,style_class", [
    ("neutral-grotesque", "sans/grotesque"),
    ("test-double-storey", "sans/grotesque"),
    ("test-single-storey", "sans/grotesque"),
    ("humanist", "sans/humanist"),
])
def test_a_norm_row_resolves_through_the_genomes_own_class(corpus, name,
                                                           style_class):
    """One test per shipped genome, and so per shipped class (§1.4).

    The number f's foot lands on is the row's column for the CLASS the
    genome's two axes derive and no other: 0.437 under the three grotesque
    genomes, 0.373 under the humanist.  Read as a fraction of the body box,
    which is
    the frame f's `{h: ...}` is stated in.
    """
    from phene_type.schema.loader import genome_root, load_genome

    genome = load_genome(genome_root() / f"{name}.yaml")
    assert genome.style_class == style_class
    column = corpus.observations.rows[_NORM_ROW].columns[style_class]
    assert _f_foot_h(corpus, genome) == pytest.approx(column, abs=1e-6)


def test_the_two_classes_no_shipped_genome_declares_are_carried_too(corpus):
    """The geometric and serif columns exist and differ, so the kind is real.

    No shipped genome declares either class -- the two serif genomes are
    drafts (`genomes/draft/`) -- so the four columns are asserted here as the
    row's own content, which is what a genome of that class would read.
    """
    columns = corpus.observations.rows[_NORM_ROW].columns
    assert sorted(columns) == ["sans/geometric", "sans/grotesque",
                               "sans/humanist", "serif"]
    assert len({round(v, 3) for v in columns.values()}) == 4


def test_a_draft_serif_genome_reads_the_serif_column(corpus):
    """The resolver path, exercised on a class no shipped genome declares."""
    from phene_type.schema.loader import load_genome

    genome = load_genome(REPO / "genomes" / "draft" / "serif-transitional.yaml")
    assert genome.style_class == "serif"
    column = corpus.observations.rows[_NORM_ROW].columns["serif"]
    assert _f_foot_h(corpus, genome) == pytest.approx(column, abs=1e-6)


def test_a_class_with_no_column_is_an_error_naming_the_row_and_the_class(sandbox):
    """V2 §6.3's error-not-silence, the reference §1.4 left dangling.

    A norm row with no column for the genome's class refuses BY NAME rather
    than falling back to a grand mean the row deliberately does not carry: a
    BANDED quantity is exactly one whose classes disagree, so a grand mean
    would be the one number the kind exists to refuse.
    """
    from phene_type.model.errors import ResolveError
    from phene_type.schema.loader import genome_root, load_genome
    from phene_type.resolver.resolve import resolve_with_diagnostics

    _ledger_swap(sandbox, "      sans/grotesque: 0.437\n", "")
    doctored = load_corpus(sandbox)
    genome = load_genome(genome_root() / "neutral-grotesque.yaml")
    with pytest.raises(ResolveError) as excinfo:
        resolve_with_diagnostics(doctored, genome, genome.seed)
    message = str(excinfo.value)
    assert "norm-column-missing" in message
    assert _NORM_ROW in message and "sans/grotesque" in message


# ---------------------------------------------------------------------------
# F10 -- the no-magnitudes gate
# ---------------------------------------------------------------------------

#: One deliberate violation of each carrier kind, put back into a sandbox --
#: F10's fixture corpus (§9).  Each entry undoes exactly one relocation.
_VIOLATIONS = (
    # placement: a's bowl left extreme, back as a literal
    # The row is FREE over the population, so the citation is a declared
    # DOF; the violation puts the same literal back.
    ("a", "v: 'axis(dof(bowl_left_height))'", "v: axis(0.25)"),
    # tunable-neutral: P's bowl foot, back in the two-argument form.  The
    # corpus writes `dof(bowl_foot)` and the two-argument `tunable()` is
    # the pre-v2.1 spelling this violation resurrects, so the fixture writes
    # the whole head back rather than inserting a number into one.
    ("P", "v: 'axis(dof(bowl_foot))'", "v: 'axis(tunable(bowl_foot, 0.47))'"),
    # scaled-times: j's turn depth, back as a bare multiplier.  (The
    # carrier under test is the POSITION, not the head that fills it.  The
    # fixture used the tail's terminal, the letter's other
    # `{ref: descender, times: ...}` site, until that end came to stand
    # level with the tail's own bottom and lost its multiplier.)
    ("j", "times: dof(turn_depth)", "times: 0.60"),
    # (Q's `near:` pair was the `near-hint` carrier and is RETIRED with
    # the construct.  Its successor, `meets: around:`, cannot be violated the
    # same way: a bare number there is refused BY THE LOADER
    # (`meets-around-not-a-dof`, tests/test_meets_around.py) rather than
    # admitted and caught by F10, which is the stronger guard of the two.)
    # relation-value: B's width ratio, back as a number beside its warrant.
    # the `evidence:` key lives elsewhere, so the violation re-authors it:
    # the carrier under test is the RELATION VALUE, and a number there is what
    # F10 must see.
    ("B", 'value: "dof(B@upper_over_lower)"',
     'value: 0.94, evidence: "universal(B_upper_over_lower,\n'
     '                 domain: right-reach-ratio)"'),
    # same-ratio: eight's scale, back as a number
    # A `same:` ratio is a number at load, so the population's answer
    # reaches eight through a control instead of a dial.
    ("eight", 'value: "dof(upper_scale_control)"', 'value: 0.894'),
)

#: F10's ``evidence-value`` carrier.  Its one site in the corpus is eight's
#: co-cited universal, which lives in the binding table's ``claims:`` -- so
#: the violation is authored THERE, and the fixture below doctors the table
#: rather than the letter.
_CLAIM_VIOLATION = ("universal(eight_upper_over_lower,",
                    "universal(eight_upper_over_lower, value: 0.95,")



@pytest.fixture
def violated(sandbox):
    """The sandbox with one authored magnitude of each carrier kind."""
    for letter, old, new in _VIOLATIONS:
        if old != new:
            _swap(sandbox, letter, old, new)
    _bindings_swap(sandbox, *_CLAIM_VIOLATION)
    return sandbox


def test_f10_sees_every_carrier_kind(violated):
    """The fixture corpus carries one deliberate violation of each carrier."""
    carriers = {item.carrier for item in magnitudes(load_corpus(violated))}
    assert carriers == {"placement", "tunable-neutral",
                        "scaled-times", "relation-value", "same-ratio",
                        "evidence-value"}


def test_f10_walks_the_registry_and_it_holds_no_number(sandbox):
    """The ratchet: `corpus/params.yaml` is corpus and states no value.

    BOUNDARIES §1 calls the corpus tier "the essence layer; number-free
    (F10)", and a registry holding numbers F10's walk never looked at would
    make that true of the descriptions and false of the registry.  Both halves of
    `registry_magnitudes` -- the parsed body, and a text sweep with comments
    AND quoted strings masked -- must read zero, and a number put back into
    any of the three places they left from must be found by both.
    """
    from phene_type.schema.loader import corpus_root
    from phene_type.schema.magnitudes import registry_magnitudes

    shipped = corpus_root() / "params.yaml"
    assert registry_magnitudes(shipped) == ()

    path = sandbox / "params.yaml"
    text = path.read_text()
    # one of each kind that left: a default, an envelope bound, a class cell
    path.write_text(text
                    .replace("  spring:      {stage: shape,",
                             "  spring:      {default: 0.72, stage: shape,", 1)
                    .replace("  crown_step:\n    stage: shape",
                             "  crown_step:\n    stage: shape\n"
                             "    rows: {serif: 0.11}", 1))
    found = registry_magnitudes(path)
    assert {item.carrier for item in found} == {"registry", "registry-grep"}
    parsed = sorted(item.value for item in found if item.carrier == "registry")
    assert parsed == [0.11, 0.72]
    # the grep half is independent code and must agree on the count
    assert len([i for i in found if i.carrier == "registry-grep"]) == 2
    # ...and a digit inside a doc STRING is prose, not a magnitude: a sentence
    # is not a scalar, which is the same exemption a `#` comment has.
    # `spine.tension`'s doc names the circular control-leg ratio.
    assert "0.5523" in text and 0.5523 not in parsed


def test_f10_exempts_the_frame_but_not_a_neutral_that_looks_like_one(sandbox):
    """§0.1: a placement ``v: 0.5`` IS the centre; a neutral of 0.5 is not."""
    _swap(sandbox, "B", "dof(stem_waist)", "tunable(stem_waist, 0.50)")
    _swap(sandbox, "M", "dof(vertex_depth)", "tunable(vertex_depth, 0.0)")
    found = {(item.where, item.value)
             for item in magnitudes(load_corpus(sandbox))}
    assert ("B/plain/landmarks/waist/v/neutral", 0.5) in found
    assert ("M/plain/nodes/mid/at/v/neutral", 0.0) in found
    assert not any(where.endswith("/at/h") and value in (0.0, 0.5, 1.0)
                   for where, value in found)


# ---------------------------------------------------------------------------
# F11 -- ledger integrity
# ---------------------------------------------------------------------------

def test_f11_reports_a_row_no_description_consumes(sandbox):
    _rows(sandbox, """\
        U_foot_unused: {kind: seed, value: 0.25, settles: probe}
        """)
    codes = {d.code for d in check_ledger(load_corpus(sandbox), baseline=None)}
    assert "orphan-observation" in codes


def test_f11_refuses_cross_subject_consumption(sandbox):
    """§1.2: one row, one quantity, one subject -- E/F stay two rows."""
    # Ruling 1: E and F share ONE feature name with a row per
    # sharer, so pointing F's half at E's row is a binding edit -- and it
    # is exactly the edit the ruling exists to make refusable by measurement.
    _bindings_swap(sandbox, "F: row(F_mid_arm_reach_over_ink_width)",
                   "F: row(E_mid_arm_reach_over_ink_width)")
    codes = {d.code for d in check_ledger(load_corpus(sandbox))}
    assert "observation-subject-mismatch" in codes


def test_f11_never_value_checks_a_neutral(sandbox):
    """B5: a FREE quantity's neutral is a house choice, not a measurement."""
    # The row this doctors carries no inline `value:` at all --
    # `P_bowl_foot_over_ink_height` is ROW-READ -- so the fixture adds one
    # (with the `reason:` rule 7 requires of any row that states a number)
    # instead of editing one in place.
    _ledger_swap(sandbox,
                 '  P_bowl_foot_over_ink_height:\n    kind: neutral\n',
                 '  P_bowl_foot_over_ink_height:\n    kind: neutral\n'
                 '    value: 0.99\n'
                 '    reason: "doctored by test_f11_never_value_checks_a_'
                 'neutral"\n')
    findings = check_ledger(load_corpus(sandbox))
    assert not [d for d in findings if "tolerance" in d.code]


def test_f11_never_couples_a_control_to_its_target(corpus):
    """B1: a control's value is system-calibration, legitimately different."""
    row = corpus.observations.get("R_bowl_widest_control")
    assert row.value != 0.72                     # the measured row's value
    findings = [d for d in check_ledger(corpus)
                if d.where.endswith("R_bowl_widest_control")]
    assert findings == []


def test_f11_requires_a_controls_target_to_be_real(sandbox):
    _ledger_swap(sandbox, "    aims_at: R_bowl_widest_v_over_ink_height", "    aims_at: nowhere")
    codes = {d.code for d in check_ledger(load_corpus(sandbox))}
    assert "observation-control-target" in codes


def test_f11_flags_a_settled_seed_report_only(corpus):
    """A to-do marker, never a failure."""
    flagged = [d for d in check_ledger(corpus)
               if d.code == "settled-seed-unresolved"]
    assert flagged and all(d.severity == "info" for d in flagged)


# ---------------------------------------------------------------------------
# §1.1 REVERSED -- the ledger is NOT a corpus file
# ---------------------------------------------------------------------------

def test_the_corpus_freeze_hash_excludes_the_ledger_which_still_joins(corpus):
    """The ledger is not a corpus file, and still joins.

    ``docs/BOUNDARIES.md`` §2.3: the corpus freeze hash does NOT cover the
    ledger, because the ledger is "a set of opinions based on a small
    sampling of existing fonts ... never really considered part of a
    character's 'DNA'".

    That is only half a rule, and half a rule is a regression waiting to
    happen, so both halves are asserted here:

    1. **Out.** No ``observed.yaml`` under ``corpus/``, so the freeze command
       (``CORPUS_FREEZE``; the same ``find`` run below) cannot see it.
       Swapping the observations must not move the corpus digest
       (BOUNDARIES §2.2).
    2. **Still joined.** The relocation is a move, not a divorce: the loader
       resolves the new location and the letters' ``observed()`` references
       still resolve through it.  R's bowl control is the type specimen
       (§1.6) and it must arrive with its ledger origin attached.
    """
    listing = subprocess.run(
        ["/bin/sh", "-c", "find corpus -type f | sort"],
        cwd=REPO, check=True, capture_output=True, text=True).stdout.split()

    # 1. out of the corpus, and out of the freeze the corpus glob defines
    assert "corpus/observed.yaml" not in listing
    assert not any(name.endswith("observed.yaml") for name in listing)
    assert not (corpus_root() / "observed.yaml").exists()

    # ...and where it lives instead: the observations tier, top level,
    # beside its README
    assert observations_root() == REPO / "observations"
    assert ledger_path() == REPO / "observations" / "observed.yaml"
    assert ledger_path().is_file()
    assert (REPO / "observations" / "README.md").is_file()

    # 2. the loader still finds it -- from the new location, with no corpus
    #    copy anywhere to fall back on -- and the join still happens
    assert Path(corpus.observations.source) == ledger_path()
    snapshot("ledger rows", len(corpus.observations.rows))
    value = corpus.characters["R"].alternates["plain"].edges["bowl"].through[1].v
    # R's control reads the population's centreline row.
    assert value.kind == "number"
    snapshot("R_bowl_widest_control", value.number)
    assert value.origin.key == "R_bowl_widest_control"


def test_a_corpus_bundle_may_carry_its_own_ledger(sandbox):
    """BOUNDARIES §2.2's swap seam, which makes the observations separable.

    ``ledger_path`` prefers a ledger sitting inside the corpus root it is
    given.  That does not put the ledger back in the corpus: the SHIPPED
    corpus has no such file (asserted above), and the preference exists so a
    third party can
    hand ``load_corpus`` a self-contained bundle with their own population's
    numbers in it.  The test sandboxes use the same seam.
    """
    assert ledger_path(sandbox) == ledger_path()      # sandbox carries none...
    shutil.copy(ledger_path(), sandbox / "observed.yaml")
    assert ledger_path(sandbox) == sandbox / "observed.yaml"   # ...until it does
    snapshot("ledger rows", len(load_corpus(sandbox).observations.rows))


def test_the_ledger_may_be_named_outright(sandbox, tmp_path):
    """The explicit parameter: the ledger as an argument, not a convention."""
    swapped = tmp_path / "elsewhere" / "observed.yaml"
    swapped.parent.mkdir()
    shutil.copy(ledger_path(), swapped)
    corpus = load_corpus(sandbox, ledger=swapped)
    assert Path(corpus.observations.source) == swapped
    snapshot("ledger rows", len(corpus.observations.rows))


def test_the_shipped_ledger_is_clean(corpus):
    errors = [d for d in check_ledger(corpus) if d.severity == "error"]
    assert errors == []


def test_every_seed_row_is_on_the_grid_and_names_its_probe(corpus):
    """§1.1's ledger vocabulary rule, with its one marked exemption."""
    exempt = set()
    for key, row in sorted(corpus.observations.rows.items()):
        if row.kind != "seed":
            continue
        assert row.settles, key
        if row.projection:
            exempt.add(key)
            continue
        assert on_seed_grid(row.value), (key, row.value)
    # The exemption is narrow and marked row by row.
    assert exempt == {"Q_tail_joint_angle", "g_ear_root_angle",
                      "g_link_foot_angle", "g_link_top_angle",
                      "nine_joint_angle", "six_joint_angle"}


def test_the_unmeasured_column_is_committed_and_may_not_grow(corpus):
    """§8: the marks debt, conserved and honest.

    The 66 unexplained marks did not evaporate -- they became named ``seed``
    rows, each pre-registering the probe that would settle it.  That column is
    a ceiling: anything that added an unmeasured number would fail here, which
    is what stops "no magnitudes" from becoming a shell game.
    """
    from phene_type.schema.ledger_check import UNMEASURED_BASELINE, unmeasured_rows

    rows = unmeasured_rows(corpus.observations, corpus)
    # The column may only FALL.  A seed closes when a row STATES its quantity
    # (rule 7: a FREE row need not ISOLATE it), which is why a seed refused
    # only on the population's spread closes on the row that measured it.
    # What stays carries the number that refused it -- `y_tail_terminal_depth`
    # a FRAME (the row is over the descender and the corpus node is in
    # x-heights).  `r_arm_height`, the POPULATION GATE, left on 2026-12-02
    # with its last consumer: the r's arm end is cut where its crown's
    # quadrant, continued, reaches the right limit, and has no height of its
    # own to state.
    # `six_aperture_height` and `nine_terminal_height` closed on 2026-11-23,
    # on the rows that read where each free stroke ENDS (the cut's middle,
    # `measure_terminal_end`): the six's locator had read bimodally and the
    # nine's class mean had malformed the serif drafts' tail, and both were
    # the same flaw -- the end placed under a waypoint that forced the
    # stroke through the frame's limit and back.
    # The column's third exit: a seed only a
    # `disabled: true` alternate reads is PARKED, not closed -- the row keeps
    # its value and its provenance, and the debt stops being the corpus's,
    # because the form is one no face of the reference population draws.
    from phene_type.schema.ledger_check import parked_rows

    assert len(rows) == UNMEASURED_BASELINE
    snapshot("unmeasured baseline", UNMEASURED_BASELINE)
    assert all(corpus.observations.get(key).settles for key in rows)
    parked = parked_rows(corpus)
    assert parked == ("four_prong_top_over_cap_height", "seven_crossbar_height",
                      "seven_crossbar_reach")
    # parked is not deleted: every one is still a `seed` row carrying the
    # refusal that parked it ("no face draws this form", 0 of 68), and the
    # ledger alone -- the observations, which cannot see the corpus flag --
    # still counts every one of them.
    for key in parked:
        row = corpus.observations.get(key)
        assert row is not None and row.kind == "seed"
        assert row.refused is not None and row.refused.row is None
        assert "no face draws this form" in row.refused.reason, key
    assert len(unmeasured_rows(corpus.observations)) == 11


def test_f10_gates_and_the_corpus_passes_both_halves(corpus):
    """The headline, as an assertion: 86 census + 10 uncounted -> 0, gated."""
    from phene_type.schema.magnitudes import grep_magnitudes
    from phene_type.schema.validate import MAGNITUDE_GATE_ENABLED

    assert MAGNITUDE_GATE_ENABLED is True
    assert magnitudes(corpus) == ()
    paths = [path for folder in ("uppercase", "lowercase", "digits")
             for path in (corpus_root() / folder).glob("*.yaml")]
    assert grep_magnitudes(paths) == ()


def test_the_two_pre_settled_seeds_land_flagged_and_report_only(corpus):
    """The marker fires by construction, and none of them gates.

    It means *a probe exists for this seed; run the ladder*.  Running the
    ladder either CLOSES the seed -- the row states the quantity and the seed
    is re-keyed to it -- or REFUSES it, and a refusal is recorded with the
    number that refused it rather than by clearing the mark.  A seed refused
    only on the population's SPREAD closes under rule 7 (a FREE row need only
    STATE a quantity, not isolate it).  What stays is every seed whose ladder
    ran, found a number, and was stopped by something that is NOT the spread:

    * ``y_tail_terminal_depth`` -- a FRAME.  Its row is over the descender
      and y.yaml reads the node in x-heights; the ledger can convert with a
      ``derive:`` and the generator's R0/R3 cannot.

    ``r_arm_height`` stood here as the POPULATION GATE -- closed with its
    shoulder twin it took humanist/grotesque's tier-2 median inside-envelope
    0.7593 -> 0.7562 and was reverted -- until 2026-12-02, when the r's arm
    end came to be cut where the crown's quadrant, continued with the same
    semi-axes, reaches the right limit, and the seed left with its last
    consumer.

    ``nine_terminal_height`` stood here as a MALFORMED GLYPH -- at the serif
    class mean of 0.027 cap heights the tail ran back against the loop and
    both serif drafts failed hygiene -- until 2026-11-23, when the nine's end
    was placed by the row that reads where its tail ends
    (``nine_tail_end_v_over_cap_height``) and an end on its own extreme
    waypoint's line became that extreme: the tail no longer turns through the
    baseline and back, and both drafts build clean at their class's end.

    The GRAMMAR refusal that stood beside them is gone.  ``s_side_height``
    and ``z_top_corner_inboard`` are on point-symmetric letters with mirrored
    waypoints, so a genome-settable coordinate there would need
    ``2c - (neutral + delta)`` at load; ``Tunable.reflected`` does not do that
    arithmetic at load either -- it records the axis centre and folds once at
    RESOLVE, where the genome's delta exists -- so both close on their own
    rows (0.70 -> 0.734, 0.90 -> 0.901) and leave the set.

    The marker is report-only, permanently, and the second assertion below is
    the half that matters.
    """
    flagged = {d.where.split("/")[-1] for d in check_ledger(corpus)
               if d.code == "settled-seed-unresolved"}
    assert flagged == {"y_tail_terminal_depth"}
    assert all(d.severity == "info" for d in check_ledger(corpus)
               if d.code == "settled-seed-unresolved")


# ---------------------------------------------------------------------------
# the identity / universal split (§3), F13, and the prose
# ---------------------------------------------------------------------------

def test_identity_is_not_an_evidence_class_and_carries_no_numbers(corpus):
    """F13(a): identity is structural, and the structural layer is number-free.

    §3.1's empirical observation, mechanised: every true identity claim in the
    corpus is ALREADY number-free -- identity.yaml's rows are cardinalities and
    role multisets -- so the split cost nothing to make.  There was never
    anything to move between the classes, only a name to correct.
    """
    from phene_type.model.evidence import EVIDENCE_KINDS
    from phene_type.schema.purity import identity_numerics

    assert "identity" not in EVIDENCE_KINDS
    assert identity_numerics(corpus_root()) == ()


def test_f13_gates_and_the_corpus_passes_all_three_parts(corpus):
    from phene_type.schema.purity import check_identity_purity
    from phene_type.schema.validate import IDENTITY_PURITY_GATE_ENABLED

    assert IDENTITY_PURITY_GATE_ENABLED is True
    assert check_identity_purity(corpus, corpus_root()) == ()


def test_a_broken_universal_claim_is_a_steering_finding_not_an_identity_one(corpus):
    """F13(c) / §3.3, tested on a doctored artifact rather than promised.

    A universal norm's violation produces an unobserved-but-legible letter; an
    identity violation produces a non-letter.  So when the population moves a
    row off INVARIANT, the finding must say STEERING -- and it must carry the
    protocol, because acting on it is a deliberate act.
    """
    from dataclasses import replace

    from phene_type.schema.evidence_check import DEMOTION_PROTOCOL, load_wide
    from phene_type.schema.purity import check_identity_purity

    wide = load_wide()
    doctored = replace(wide, rows=dict(
        wide.rows, B_upper_over_lower=dict(wide.rows["B_upper_over_lower"],
                                           verdict="FREE")))
    findings = check_identity_purity(corpus, corpus_root(), doctored)
    assert findings and all(d.code == "steering-update" for d in findings)
    assert all("per-genome F7 entries" in d.message for d in findings)
    assert DEMOTION_PROTOCOL in findings[0].message


def test_the_demotion_protocol_names_the_indexing_hole_it_closes():
    """A kind change that RE-INDEXES a value is a value move."""
    from phene_type.schema.evidence_check import DEMOTION_PROTOCOL

    assert "universal -> norm" in DEMOTION_PROTOCOL
    assert "per-class columns" in DEMOTION_PROTOCOL
    assert "owner's signature" in DEMOTION_PROTOCOL
    assert "never edits a description" in DEMOTION_PROTOCOL


def test_the_prose_says_which_claim_each_reference_makes():
    """§3.4's templates: a reader sees the claim without opening the ledger."""
    import sys

    sys.path.insert(0, str(REPO / "tools"))
    import describe                                    # noqa: E402

    describe._LEDGER = None
    marks = describe.Marks()
    universal = describe.say_observed("B_upper_over_lower", "B")
    assert "as every observed *B* draws it" in universal and "0.94" in universal
    # The sample kind has no rows left, and the norm clause is live: a
    # genome-indexed row says only that the value is the class's, because
    # which number it is needs a genome.
    norm = describe.say_observed("f_stem_centre_over_ink_width", "f")
    assert norm == "at the class's own value"
    control = describe.say_control("R_bowl_widest_control")
    # R's control reads the population's own centreline value; the PROSE
    # shape is what this test checks.
    assert control.startswith("a control: 0.722, placed so the drawing renders")
    assert "0.72" in control
    seed = describe.say_seed("l_turn_height")
    assert "a seed the genome may move" in seed and "would settle it" in seed
    # ...and the neutral-less tunable still says its number, because prose is
    # a render and not the essence artifact (§1.3 item 1).
    spoken = describe.say_construct(
        "tunable(bowl_foot, evidence: free(P_bowl_foot_over_ink_height))",
        marks, "P/x", "v")
    # `P_bowl_foot_over_ink_height` is ROW-READ; the prose speaks the row's
    # own value, which is what "reads its admission citation" means.
    assert "choice of the genome (neutral: 0.491)" in spoken


def test_the_prose_finally_says_where_a_declared_line_points():
    """A declared line says where it points."""
    import sys

    sys.path.insert(0, str(REPO / "tools"))
    import describe                                    # noqa: E402

    describe._LEDGER = None
    assert "dead vertical" in describe.say_angle("vertical")
    describe._BINDINGS = None
    # No corpus line declares its angle as a freedom since the k's arm came
    # to end inboard of the right limit (2026-11-30), so the declaration is
    # spelled out with its citation rather than read through a binding.
    spoken = describe.say_angle(
        "tunable(arm_angle, evidence: free(k_arm_angle_deg))")
    # `k_arm_angle_deg` is ROW-READ; the prose speaks the row's own value.
    assert "arm angle" in spoken and "45.873 degrees" in spoken


def test_the_prose_census_is_re_measured_after_the_relocation():
    """§8's report column: expected to drop, and it drops to zero.

    The unexplained-mark count is the honest measure of what the language
    cannot yet say.  It is empty because every carrier in the corpus is a
    construct the renderer has prose for -- and the counter is still live,
    which is what the second assertion pins.
    """
    import sys

    sys.path.insert(0, str(REPO / "tools"))
    import describe                                    # noqa: E402

    describe._LEDGER = None
    describe._BINDINGS = None
    total = 0
    for path in describe.corpus_files().values():
        _prose, marks = describe.describe(path, None)
        total += marks.count
    assert total == 0
    live = describe.Marks()
    describe.say_scalar(0.37, live, "x/y", "v")
    assert live.count == 1


# ---------------------------------------------------------------------------
# stage tags, the bridge accessor, and F12
# ---------------------------------------------------------------------------

def _package() -> Path:
    import phene_type

    return Path(phene_type.__file__).resolve().parent


def test_every_registry_entry_carries_a_stage_and_the_loader_refuses_one_without(
        corpus, sandbox):
    """§5.3: the tag is what makes F12's grep half mechanical."""
    from phene_type.schema.loader import BRIDGES, STAGES

    for role, entries in sorted(corpus.registry.params.items()):
        for name, spec in sorted(entries.items()):
            assert spec.stage in STAGES, f"{role}.{name}"
            assert spec.bridge is None or spec.bridge in BRIDGES
    for name, table in sorted(corpus.registry.classtables.items()):
        assert table.stage in STAGES, name

    path = sandbox / "params.yaml"
    path.write_text(path.read_text().replace(
        "spring:      {stage: shape, ", "spring:      {", 1))
    with pytest.raises(SchemaError, match=r"missing required key\(s\) \['stage'\]"):
        load_corpus(sandbox)


def test_the_stage_tags_are_the_designs_table(corpus):
    """§5.2, including the review's two answered `verify` rows."""
    table = {f"{role}.{name}": (spec.stage, spec.bridge)
             for role, entries in corpus.registry.params.items()
             for name, spec in entries.items()}
    # the nominal-ink bridge, as declared on the registry side
    assert table["bowl.weight"] == ("presentation", "nominal-ink")
    assert table["crossbar.weight"] == ("presentation", "nominal-ink")
    assert table["shoulder.taper"] == ("presentation", "nominal-ink")
    # terminal-shear: B3's finding, promoted from bug to declared crossing
    for name in ("style", "shear_reference", "angle"):
        assert table[f"terminal.{name}"] == ("presentation", "terminal-shear")
    # the review's verify answers: the limb gap places k's leg root, so it is
    # SHAPE; counters.* has no resolver read at all and is not a role param.
    # `junction.confluence_offset` is `junction.limb_gap` now and
    # `junction.confluence` is retired outright (the seat is a corpus
    # statement, `meets: seat:`); the STAGE of the surviving dial is
    # unchanged, which is the property this line asserts.
    assert table["junction.limb_gap"][0] == "shape"
    assert "junction.confluence" not in table
    assert "junction.confluence_offset" not in table
    assert "counters.area" not in table
    # ...and the bridge-free presentation set, enumerated
    from phene_type.schema.stages import BRIDGE_FREE_PRESENTATION

    for name in BRIDGE_FREE_PRESENTATION:
        assert table[name] == ("presentation", None), name


def test_the_bridge_list_is_the_two_declared_crossings(corpus):
    """§5.1: ten presentation parameters reach the resolver, and this is which."""
    from phene_type.resolver import bridge

    assert sorted(bridge.BRIDGES) == ["nominal-ink", "terminal-shear"]
    # `dot.width` carries `bridge: nominal-ink` in params.yaml and an
    # accessor in the bridge module, and was once missing from this tuple, so
    # "the complete bridge list" was one short of complete.  Nothing
    # behavioural depended on the omission, which is why it went unnoticed.
    assert len(bridge.NOMINAL_INK) + len(bridge.TERMINAL_SHEAR) == 11
    assert "terminal.style" in bridge.TERMINAL_SHEAR
    assert "metrics.overshoot" in bridge.NOMINAL_INK


def test_f12_grep_half_is_clean_and_actually_detects_a_crossing(corpus, tmp_path):
    """The audit, and the proof that the audit is alive.

    A check that finds nothing is worth exactly as much as its ability to find
    something, so the fixture puts one direct read back on each side.
    """
    import shutil

    from phene_type.schema.stages import check_stage_isolation

    assert check_stage_isolation(corpus.registry, _package()) == ()

    package = tmp_path / "phene_type"
    shutil.copytree(_package(), package)
    resolver = package / "resolver" / "resolve.py"
    # the accessor call the fixture puts a direct read beside.  The trio is
    # read per terminal, scoped by the stroke's role, so the
    # call carries the overlay and the role -- the crossing is the same one,
    # spelled with its scope.
    call = ("policy = bridge.terminal_policy(glyph.environment, "
            "glyph.terminal_roles,")
    assert call in resolver.read_text()
    resolver.write_text(resolver.read_text().replace(
        call,
        'style0 = str(glyph.environment["terminal"]["style"])\n'
        "        " + call, 1))
    renderer = package / "render" / "grotesque.py"
    renderer.write_text(renderer.read_text().replace(
        "params = glyph.style.params",
        'params = glyph.style.params\n'
        '    _sq = float(params["bowl"]["squareness"])', 1))
    codes = {d.code for d in check_stage_isolation(corpus.registry, package)}
    assert codes == {"stage-presentation-read-in-resolver",
                     "stage-shape-read-in-render"}


def test_the_required_accessor_covers_all_five_known_direct_read_sites():
    """B3: the extraction is REQUIRED, not conditional, and this is the proof.

    Five sites read bridge parameters directly before the accessor -- the weight
    law, ``_make_frame``'s overshoot, ``cap_stem``, ``contrast``, and the
    terminal trio -- and every one moves behind the accessor.  The assertion
    is the absence: outside ``bridge.py`` no module under ``resolver/`` names
    a bridge parameter at all.
    """
    import re

    pattern = re.compile(
        r'genome\.weights\[|genome\.metrics\["overshoot"\]'
        r'|\["terminal"\]\s*\[|\["bowl"\]\s*\[\s*"weight"'
        r'|\["crossbar"\]\s*\[\s*"weight"|\["shoulder"\]\s*\[\s*"taper"')
    for path in sorted((_package() / "resolver").glob("*.py")):
        if path.name == "bridge.py":
            continue
        assert not pattern.search(path.read_text()), path.name


def test_f12_behavioural_half_compares_skeletons_over_the_bridge_free_set(corpus):
    """§5.3: byte-identical SKELETONS under a bridge-free presentation change.

    Not ResolvedGlyphs: ``StyleSlice`` embeds the whole environment, so a
    literal dump differs for ANY parameter change, which makes such a
    fixture unspecifiable.  The skeleton -- segments, counters, node
    positions -- is the object the claim is actually about, and it holds
    exactly for the parameters the resolver provably never consumes.
    """
    import json
    from dataclasses import replace

    from phene_type.resolver.dump import skeleton_dict
    from phene_type.resolver.resolve import resolve_with_diagnostics
    from phene_type.schema.loader import genome_root, load_genome
    from phene_type.schema.stages import BRIDGE_FREE_PRESENTATION

    genome = load_genome(genome_root() / "neutral-grotesque.yaml")
    base = resolve_with_diagnostics(corpus, genome, genome.seed)
    moved = {"spine": {"cusp": "cusped"},
             "junction": {"taper": 0.30, "taper_extent": 2.4, "ink_trap": 0.0}}
    roles = {role: dict(values) for role, values in genome.roles.items()}
    for name in BRIDGE_FREE_PRESENTATION:
        role, param = name.split(".")
        roles.setdefault(role, {})[param] = moved[role][param]
    other = resolve_with_diagnostics(corpus, replace(genome, roles=roles),
                                     genome.seed)
    assert sorted(base.glyphs) == sorted(other.glyphs)
    for name in sorted(base.glyphs):
        assert json.dumps(skeleton_dict(base.glyphs[name]), sort_keys=True) == \
            json.dumps(skeleton_dict(other.glyphs[name]), sort_keys=True), name


def test_a_bridge_parameter_gets_no_behavioural_identity_claim(corpus):
    """B3: ``terminal.style`` moves skeletons in most glyphs, and that is DECLARED.

    Round one named this as the byte-identity fixture and the review ran it:
    it fails on 50 of 64 glyphs, by up to 47.5 font units.  v2.1 does not wish
    that away -- it declares the crossing and asserts the opposite, so the
    documentation and the code cannot drift apart.
    """
    import json
    from dataclasses import replace

    from phene_type.resolver.dump import skeleton_dict
    from phene_type.resolver.resolve import resolve_with_diagnostics
    from phene_type.schema.loader import genome_root, load_genome

    genome = load_genome(genome_root() / "neutral-grotesque.yaml")
    base = resolve_with_diagnostics(corpus, genome, genome.seed)
    roles = {role: dict(values) for role, values in genome.roles.items()}
    roles.setdefault("terminal", {})["style"] = "rounded"
    other = resolve_with_diagnostics(corpus, replace(genome, roles=roles),
                                     genome.seed)
    moved = [name for name in sorted(base.glyphs)
             if json.dumps(skeleton_dict(base.glyphs[name]), sort_keys=True)
             != json.dumps(skeleton_dict(other.glyphs[name]), sort_keys=True)]
    assert len(moved) > 40, len(moved)


# ---------------------------------------------------------------------------
# Values the ledger COMPUTES
#
# BOUNDARIES §2 rule 7: a ledger value is read from a population row, computed
# by a stated expression over rows, or it does not exist.  These tests pin the
# three forms the rule landed as -- a row-read neutral, a ``derive:``
# expression and the two "what is missing" fields -- and the census of them.
# ---------------------------------------------------------------------------

def test_the_derive_grammar_is_arithmetic_and_the_corpus_grammar_is_not():
    """The one language change, and the fence around it.

    ``parse_arith`` is a second entry point on the same scanner.  ``parse_expr``
    -- every corpus scalar -- still refuses an operator, so the corpus grammar
    has no arithmetic in it.
    """
    from phene_type.model.expr import Binary, Number, parse_arith, parse_expr

    node = parse_arith("row(a) - row(b)", where="t")
    assert isinstance(node, Binary) and node.op == "-"
    assert str(parse_arith("1 / row(x)", where="t")) == "(1.0 / row(x))"
    assert str(parse_arith("row(a).class(grotesque)", where="t")) == \
        "row(a).class(grotesque)"
    # NOMENCLATURE Phase 4: a CLASS KEY joins its two axes with a slash, so a
    # name may carry one -- and `/` is still division everywhere else.
    assert str(parse_arith("row(a).class(sans/grotesque)", where="t")) == \
        "row(a).class(sans/grotesque)"
    assert str(parse_arith("row(a)/row(b)", where="t")) == "(row(a) / row(b))"
    assert str(parse_arith("row(a).class(serif)/2", where="t")) == \
        "(row(a).class(serif) / 2.0)"
    assert parse_arith("-0.100", where="t").operand == Number(0.1)
    with pytest.raises(SchemaError, match="bare name"):
        parse_arith("centre + 1", where="t")
    with pytest.raises(SchemaError, match="trailing text"):
        parse_expr("row(a) - row(b)", where="t")


def test_a_neutral_with_no_value_reads_its_population_row(corpus):
    """Rule 1: the row's mean, at the ledger's own precision, at load time."""
    from phene_type.model.observations import LEDGER_PRECISION, ledger_round
    from phene_type.schema.evidence_check import load_wide

    assert LEDGER_PRECISION == 3
    wide = load_wide()
    read = corpus.observations.row_read_neutrals()
    assert len(read) > 50                       # the bulk of the kind
    for key in read:
        row = corpus.observations.get(key)
        assert row.authored_value is None and row.row_read
        assert row.value == ledger_round(float(wide.row(key)["mean"])), key


def test_a_control_may_state_its_arithmetic_instead_of_its_number(corpus):
    """Rule 2: ``derive:`` over population rows, evaluated by the loader.

    The apostrophe's foot is the type specimen -- what the population states
    is the mark's TOP and its HEIGHT, and no metric composes with a length, so
    the foot IS the difference and says so.
    """
    row = corpus.observations.get("apostrophe_foot_control")
    assert row.derive == \
        "row(apostrophe_top_over_cap_height) - row(apostrophe_height_over_cap_height)"
    assert row.authored_value is None and row.value == row.derived_value == 0.669
    assert corpus.observations.get("apostrophe_taper_control").value == 0.593


def test_a_derive_that_disagrees_keeps_the_value_and_is_reported(tmp_path):
    """The discrepancy shape: both numbers kept, geometry unmoved, lint says so."""
    ledger = _ledger(tmp_path, """\
        R_bowl_widest_control: {kind: control, value: 0.75,
                                aims_at: R_bowl_widest_v_over_ink_height,
                                derive: "row(R_bowl_widest_v_over_ink_height)"}
        """)
    row = ledger.get("R_bowl_widest_control")
    assert row.value == 0.75                     # the typed number still ships
    assert row.derived_value != 0.75 and row.derive_disagrees
    assert ledger.derive_discrepancies() == ("R_bowl_widest_control",)


def test_a_row_that_states_a_number_must_say_what_is_missing(tmp_path):
    """Rule 7 has no "house choice" door: a kept number names its blocker."""
    with pytest.raises(SchemaError, match="pending:"):
        _ledger(tmp_path, "B_upper_widest_v_over_ink_height: {kind: neutral, value: 0.75}\n")
    with pytest.raises(SchemaError, match="pending:"):
        _ledger(tmp_path, "R_c: {kind: control, value: 0.75, aims_at: R_x}\n")
    # ...and either field satisfies it, because the two say different things:
    # a probe would close a `pending:` row and nothing but a genome will close
    # a `reason:` one (decision 3).
    assert _ledger(tmp_path,
                   'B_upper_widest_v_over_ink_height: {kind: neutral, value: 0.75,\n'
                   '                    pending: "B_upper_skeleton_widest_v_over_ink_height"}\n')
    assert _ledger(tmp_path,
                   'B_upper_widest_v_over_ink_height: {kind: neutral, value: 0.75,\n'
                   '                    reason: "the genome owns the offset"}\n')


def test_the_computed_census_is_the_committed_one(corpus):
    """The computed census, pinned.

    A neutral reads its row, converts the row's sign with a ``derive:``, waits
    on a named probe, or is genome-owed -- and a genome-owed one carries the
    measurement that blocked reading its row, never a preference.  A control
    derives, names the probe that would let it, or is genome-owed because its
    correction term is a genome dial or a frame limit.  The direction of
    travel is one way: `row_read` and `derived` may only rise, `pending` may
    only fall.
    """
    ledger = corpus.observations
    # a row-read neutral states no `value:` at all -- rule 7's disposition,
    # and what a seed becomes when it closes
    # 171 -> 186 with batch 6's at sign: fifteen of its twenty population rows
    # reach the ledger, and every one of them is read straight.
    # 186 -> 187 when the at's ring was rewound counter-clockwise and its tail
    # re-placed from the skeleton instrument: two rows are WITHDRAWN
    # (`at_tail_v_over_cap_height`, a row-read neutral, and
    # `at_tail_h_over_ink_width`, evidence only -- the ink recipe read the
    # ring's own wall rather than the tail) and the skeleton's two tail-tip
    # rows land in their place, both read straight -- one out and two in on
    # THIS census, so it moves by the net.
    # 187 -> 199 with batch 6's ampersand: twelve of its twenty-two population
    # rows reach the ledger and every one is read straight.  Its first
    # landing brought thirteen; the thirteenth, the lower bowl's right wall,
    # placed a crossing that the resolver now finds for itself, so that row
    # stays as evidence and reads nothing.
    # 199 -> 202 when the at sign's inner a was re-placed from its own rows:
    # one ink-fillet attachment row leaves for two skeleton branch points,
    # and two centre-line wall rows leave for the bowl's four extremes -- six
    # in, three out, every one read straight.
    # 202 -> 214 with the teardrop terminal (2026-10): twelve free ends'
    # swells are neutrals read straight off their rows; the c's and e's lower
    # ends are BANDED and land as class-indexed norms, not neutrals.
    # 214 -> 212 when 6's top and 9's bottom withdrew theirs (the serif class
    # thins them, and the 9's ball was a form the population does not draw).
    # 212 -> 214 when the six's and nine's free ends were placed by where the
    # population ends them (`measure_terminal_end`, 2026-11-23): four rows in
    # (each end's h and v), two out (the two ink-run-middle h rows), and the
    # two height SEEDS they replace leave the unmeasured column; the five's
    # height swaps one row for its terminal-end twin, which nets nothing.
    # 214 -> 215 with the bar-less G's jaw top (`G_jaw_top_over_cap_height`).
    # 215 -> 216 with the six's side extreme (`six_outer_extreme_v_over_ink_
    # height`), where its arc turns into its crown.  216 -> 218 with the
    # nine's side extreme (`nine_outer_extreme_v_over_ink_height`) and its
    # bottom column (`nine_arc_bottom_over_ink_width`).  218 -> 219 with the
    # double-storey g's loop top (`g_loop_ink_top_over_x_height`).  219 ->
    # 218 when the a's spur left the stem's foot: its apex row
    # (`a_spur_apex_v_over_ink_height`) was the target of the spur's height
    # control, and nothing places the spur's height any more.  218 -> 217
    # when the f's hook end came to stand level with its crown: the hook's
    # end control aimed at `f_hook_terminal_ink_bottom_over_x_height`, and
    # nothing places the end's height any more.  217 -> 217 when the
    # three's two free ends were placed on their terminal-end rows: two in
    # (`three_upper_end_v_over_cap_height`, `three_lower_end_v_over_cap_
    # height`), two out (the ink rows the two hand controls aimed at).
    # 217 -> 218 with the single-storey g's tail turn
    # (`g_tail_turn_over_descender`); 218 -> 219 when the s's upper
    # terminal came to stand its reach inside the right limit
    # (`s_upper_terminal_inset_over_ink_width`).
    assert len(ledger.row_read_neutrals()) == 219
    # the only neutral that derives is the one that converts a row's sign
    # (j's tail terminal was the other, until the j's tail end came to stand
    # level with its own bottom)
    assert sorted(k for k, r in ledger.rows.items()
                  if r.kind == "neutral" and r.derive) == [
        "g_tail_terminal_over_descender"]
    # a derived control computes the population's own number by a stated
    # expression over rows; where it also has a HOUSE value that value is an
    # R6 `correction:`, never a typed one
    # 24 -> 28: Phase 8 batch 3 places the equals sign's two bars and the
    # less-than sign's two arm ends at the SHARED maths axis plus that mark's
    # own measured half-span -- one measured fact each and no third
    # 28 -> 29 (and pending 19 -> 18): t's foot control reads its skeleton
    # row with the tail's `tangent: onward` end, the refusal it carried
    # being a re-drawing that waited for that end
    # 29 -> 31 (and pending 18 -> 17): the 2's shoulder, its height and its
    # new reach, derive from tools/measure_two_shoulder.py's rows (batch 5)
    # 31 -> 30: the s's upper side is placed on its INK row
    # (`s_upper_bowl_inboard_over_ink_width`, a row-read neutral), and
    # `s_side_control`, which derived the side's centreline from the
    # skeleton row, places nothing any more
    # 30 -> 31 (and pending 15 -> 14): the 5's bowl's right extreme reads
    # its skeleton row; the arc passes through that waypoint with an upright
    # tangent, so the waypoint is the centreline's extreme and not a handle
    assert len(ledger.derived_controls()) == 31
    # a pending control names the probe that would let it derive.  17 -> 16
    # when the a's spur left the stem's foot: `a_spur_control`, pending on
    # the spur's skeleton apex row, placed a node that no longer exists.
    # 16 -> 15 when the f's hook end came to stand level with its crown:
    # `f_hook_end_control`, pending on the end's skeleton row, went with it.
    # 15 -> 14 when `five_bowl_right_control` derived (above).  14 -> 12
    # when the three's two free ends came to stand where the population
    # ends them (`measure_terminal_end`): `three_upper_terminal_control` and
    # `three_terminal_control` placed them by hand
    assert len([k for k, r in ledger.rows.items()
                if r.kind == "control" and r.pending]) == 12
    # genome-owed: the correction term is a genome dial or a frame limit
    assert len(ledger.genome_owed_controls()) == 5
    assert ledger.derive_discrepancies() == ()
    # every pending row names something, and every genome-owed one argues it
    for key in ledger.pending_rows():
        assert len(ledger.get(key).pending) > 20, key


# ---------------------------------------------------------------------------
# `refused:`, the structured line that replaced `provenance:`
# ---------------------------------------------------------------------------

#: A refusal that passes every shape rule, for the tests that vary one key.
_GOOD = ('{row: r_arm_v_over_x_height, read: 0.9278,'
         ' gate: "tier 2 median inside-envelope 0.7593 -> 0.7553"}')


def _seed(tmp_path, refused: str | None = None, extra: str = ""):
    line = f", refused: {refused}" if refused is not None else ""
    return _ledger(tmp_path, "r_arm_height: {kind: seed, value: 0.85,"
                             f" settles: r_arm_v_over_x_height{extra}{line}}}\n")


def test_a_seed_carries_its_refusal_as_three_fields(tmp_path):
    """The whole point: the numbers are addressable, not buried in a sentence."""
    row = _seed(tmp_path, _GOOD).get("r_arm_height")
    assert row.refused.row == "r_arm_v_over_x_height"
    assert row.refused.read == 0.9278
    assert row.refused.gate.startswith("tier 2")
    assert row.refused.reason is None
    assert row.refused.what == row.refused.gate
    assert row.refused.tried is True


def test_provenance_is_a_load_error_on_every_kind(tmp_path):
    """The prose field retires, and it retires loudly."""
    for row in ('{kind: universal, value: 0.94, provenance: "prose"}',
                '{kind: norm, columns: {serif: 0.9}, provenance: "prose"}',
                '{kind: neutral, provenance: "prose"}',
                '{kind: seed, value: 0.25, settles: p, provenance: "prose"}',
                '{kind: control, value: 0.75, aims_at: p, reason: "r",'
                ' provenance: "prose"}'):
        with pytest.raises(SchemaError, match="retired with H-7"):
            _ledger(tmp_path, f"s_row: {row}\n")


def test_refused_is_refused_on_a_row_the_population_supplies(tmp_path):
    """`refused:` belongs only where an AGENT chose the number."""
    for row in (f'{{kind: universal, value: 0.94, refused: {_GOOD}}}',
                f'{{kind: norm, columns: {{serif: 0.9}}, refused: {_GOOD}}}',
                f'{{kind: neutral, refused: {_GOOD}}}'):
        with pytest.raises(SchemaError, match="a value an AGENT chose"):
            _ledger(tmp_path, f"s_row: {row}\n")


def test_a_derived_control_may_not_state_a_refusal(tmp_path):
    """Nothing refused a control whose value the population computes."""
    with pytest.raises(SchemaError, match="nothing refused it"):
        _ledger(tmp_path,
                "R_c: {kind: control, aims_at: r_arm_v_over_x_height,"
                " derive: row(r_arm_v_over_x_height),"
                f" refused: {_GOOD}}}\n")


def test_an_underived_control_may_carry_one(tmp_path):
    """...and a control that still states a number of its own may."""
    ledger = _ledger(tmp_path,
                     "R_c: {kind: control, value: 0.75,"
                     " aims_at: r_arm_v_over_x_height,"
                     ' reason: "a genome dial, not a probe",'
                     f" refused: {_GOOD}}}\n")
    assert ledger.get("R_c").refused.read == 0.9278


def test_a_refusal_states_row_and_read(tmp_path):
    for body, missing in (
            ('{read: 0.9278, gate: "g"}', "row"),
            ('{row: r_arm_v_over_x_height, gate: "g"}', "read")):
        with pytest.raises(SchemaError, match=rf"states \['{missing}'\]"):
            _seed(tmp_path, body)


def test_a_refusal_names_what_refused_it_exactly_once(tmp_path):
    """Neither key, or both, and the line says nothing checkable."""
    for body in ('{row: r_arm_v_over_x_height, read: 0.9278}',
                 '{row: r_arm_v_over_x_height, read: 0.9278,'
                 ' gate: "g", reason: "r"}'):
        with pytest.raises(SchemaError, match="exactly one of"):
            _seed(tmp_path, body)


def test_an_empty_refusal_string_is_not_a_refusal(tmp_path):
    with pytest.raises(SchemaError, match="says what refused it"):
        _seed(tmp_path, '{row: r_arm_v_over_x_height, read: 0.9278, gate: "  "}')


def test_an_unknown_key_on_a_refusal_is_an_error(tmp_path):
    with pytest.raises(SchemaError, match=r"unknown key\(s\) \['batch'\]"):
        _seed(tmp_path, '{row: r_arm_v_over_x_height, read: 0.9278,'
                        ' gate: "g", batch: "wide2"}')


def test_row_none_takes_a_reason_and_never_a_gate(tmp_path):
    """A gate is something the tree RUNS against a row.

    With no row there is nothing to re-run, so a `row: none` refusal states
    its ground in `reason:` -- which is what "no face draws this form" and
    "not yet tried" are.
    """
    with pytest.raises(SchemaError, match="row: none names no row"):
        _seed(tmp_path, '{row: none, read: none, gate: "a bar"}')
    row = _seed(tmp_path, '{row: none, read: none,'
                          ' reason: "no face draws this form"}').get("r_arm_height")
    assert row.refused.row is None and row.refused.read is None


def test_a_named_row_must_exist_in_the_bound_artifact(tmp_path):
    """A refusal cites what was READ; an invented row cites nothing."""
    with pytest.raises(SchemaError, match="names no row of the bound"):
        _seed(tmp_path, '{row: no_such_measure_at_all, read: 0.5,'
                        ' gate: "a bar"}')


def test_not_yet_tried_is_the_one_reserved_reason(tmp_path):
    """The untried column's own spelling, and it is not a refusal."""
    from phene_type.model.observations import NOT_TRIED

    ledger = _seed(tmp_path, '{row: none, read: none,'
                             f' reason: "{NOT_TRIED}"}}')
    assert ledger.get("r_arm_height").refused.tried is False
    assert ledger.untried_rows() == ("r_arm_height",)
    assert ledger.refused_rows() == ()
    assert ledger.authored_rows() == ("r_arm_height",)


def test_an_authored_row_with_no_refusal_counts_as_untried(tmp_path):
    ledger = _seed(tmp_path)
    assert ledger.untried_rows() == ("r_arm_height",)
    assert ledger.refused_rows() == ()


def test_the_shipped_ledger_is_all_refused_and_none_untried(corpus):
    """Every authored row was tried against the population, pinned.

    29 authored rows -- 12 seeds and the 17 controls with no `derive:` (19
    until the three's two free ends were placed on their terminal-end rows;
    20 until the 5's bowl's right extreme derived from its skeleton row; 21
    until the f's hook end came to stand level with its crown and
    `f_hook_end_control` went; 22 until the a's spur left the stem's foot and its height control went; 23
    until t's foot control derived, with the t's onward tail end; 14 seeds
    until the six's and nine's end heights closed on their terminal-end rows,
    2026-11-23) -- and
    every one of them carries a refusal with a number behind it, because every
    one was put to the population and turned back.  A row added without trying
    would show here as `untried`.
    """
    ledger = corpus.observations
    # 35 -> 34: the 2's shoulder height, refused against the head's
    # extreme row, derives from the shoulder's own row (batch 5).  34 -> 33:
    # the a's spur leaves the stem's foot as a corner, so `a_spur_control`,
    # the freedom that placed it part-way up the stem, is gone.  33 -> 32:
    # the f's hook end stands level with its crown, so `f_hook_end_control`,
    # which placed it below, is gone.  32 -> 31: the 5's bowl's right
    # extreme derives from its skeleton row, its refusal (a Bezier handle,
    # no population point) false of an arc that passes through its waypoint
    # 31 -> 29: the three's two free ends stand on their terminal-end rows,
    # so the two hand controls that placed them are gone.  29 -> 28: the r's
    # arm end is cut where its crown's quadrant, continued, meets the right
    # limit, so `r_arm_height`, the seed that placed it, is gone
    assert len(ledger.authored_rows()) == 28
    assert len(ledger.refused_rows()) == 28
    assert ledger.untried_rows() == ()
    seeds = [k for k, r in ledger.rows.items() if r.kind == "seed"]
    assert len(seeds) == 11
    for key in ledger.authored_rows():
        refusal = ledger.get(key).refused
        assert refusal.what.strip(), key
        # a gate names a row it ran against; a reason need not
        assert not (refusal.gate and refusal.row is None), key


def test_no_row_that_reads_the_population_carries_a_refusal(corpus):
    """The other half of the rule, over the shipped ledger."""
    for key, row in sorted(corpus.observations.rows.items()):
        if row.authored:
            continue
        assert row.refused is None, key
