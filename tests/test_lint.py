"""The §10.7 coarse-vocabulary linter (F4).

What is asserted here is that each RULE fires, and fires only where it should:
a bare off-grid literal is reported, a documenting comment closes it under the
spec rule and not under v2, an evidence tag closes it under both, a frame
token is never a finding, and the gate turns a warning into an error.  The
shipped corpus appears only where the claim is structural -- it carries no
numerals at all, and the summary line names the columns it counts.

This file pins no tally of the shipped corpus: such a number measures the
corpus rather than the linter, and a number that only ever moves with the
corpus is a number nobody reads a failure from.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from phene_type.model.description import Corpus, ParamRegistry
from phene_type.schema.lint import (
    attached_comment,
    documents_a_fact,
    lint,
    locate_scalars,
    on_grid,
)
from phene_type.schema.loader import corpus_root, load_corpus, load_letter


@pytest.fixture(scope="module")
def corpus() -> Corpus:
    return load_corpus(corpus_root())


# ---------------------------------------------------------------------------
# the rules, on the shipped corpus and on bad input
# ---------------------------------------------------------------------------

def test_the_v2_rule_counts_comments_for_nothing(corpus):
    """Evidence in a YAML comment is not a tag.

    The two rules agree on the shipped corpus, because **no comment is doing
    load-bearing work anywhere in it**.  That equality is the retirement of
    §10.7's comment exception, stated as a measurement rather than as an
    intention.
    """
    assert lint(corpus, rule="v2").summary() == \
        lint(corpus, rule="spec-10.7").summary()
    report = lint(corpus, rule="v2")
    assert report.findings == ()
    assert report.undocumented == 0


def test_the_gate_is_flipped_and_the_corpus_passes_it(corpus, tmp_path):
    """The §10.7 rule is GATING, not report-only.

    The shipped corpus has nothing left to report, so the severity switch is
    demonstrated on a fixture that does: the same violation is a warning
    without the gate and an error with it, and the shipped corpus raises
    neither.
    """
    from phene_type.schema.validate import LINT_GATE_ENABLED, LINT_RULE

    assert LINT_GATE_ENABLED is True and LINT_RULE == "v2"
    assert lint(corpus, rule="v2").findings == ()
    assert lint(corpus, rule="v2", gate=True).findings == ()
    offender = _fixture(tmp_path, "knee: {at: {h: left, v: axis(0.84)}}")
    assert {d.severity for d in lint(offender).findings} == {"warning"}
    assert {d.severity for d in lint(offender, gate=True).findings} == {"error"}


def test_an_unknown_rule_is_refused(corpus):
    with pytest.raises(ValueError, match="unknown lint rule"):
        lint(corpus, rule="whatever")


# ---------------------------------------------------------------------------
# the mechanics: grid, locations, comments
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("value,expected", [
    (0.05, True), (0.5, True), (-0.35, True), (1.0, True),
    (0.175, False), (0.92, False), (-0.06, False), (0.514, False),
])
def test_the_coarse_grid_test(value, expected):
    assert on_grid(value) is expected


def test_scalars_are_located_by_yaml_path():
    text = "a:\n  b: 1\n  c: [2, 3]\n"
    locations = locate_scalars(text)
    assert locations[("a", "b")] == 1
    assert locations[("a", "c", 1)] == 2


@pytest.mark.parametrize("comment,expected", [
    ("# h = 0.5*v, forced", True),
    ("# DERIVED: h = 0.50 - v/2", True),
    ("# MEASURED: terminal cut centre", True),
    ("# above the bowl's inset bottom extreme ~0.0725", False),
    ("# right extreme of the C; a grotesque", False),
    ("", False),
])
def test_a_comment_documents_a_fact_only_when_it_records_one(comment, expected):
    assert documents_a_fact(comment) is expected


def test_a_comment_continuation_is_attached_but_a_header_is_not():
    lines = [
        "# MEASURED: this header must not justify anything below it",
        "      tail.end: {at: {h: axis(0.22), v: axis(-0.30)}}  # ends near-vertical so",
        "                                           # the ink lands AT h 0",
        "      other:    {at: {h: axis(0.21), v: axis(-0.30)}}",
    ]
    assert "ends near-vertical" in attached_comment(lines, 1)
    assert "lands AT h 0" in attached_comment(lines, 1)
    assert attached_comment(lines, 3) == ""


# ---------------------------------------------------------------------------
# fixture corpus: the exception, and what closes it
# ---------------------------------------------------------------------------

def _fixture(tmp_path: Path, node_line: str):
    path = tmp_path / "k.yaml"
    path.write_text(textwrap.dedent(f"""\
        letter: k
        codepoint: 0x6b
        frame: {{vertical: x}}
        width: dof(n@width)
        default: plain
        alternates:
          plain:
            nodes:
              top:  {{at: {{h: left, v: top}}}}
              {node_line}
            edges:
              stem: {{role: stem, form: line, from: top, to: knee}}
            counters: {{}}
        """))
    letter = load_letter(path)
    return Corpus(characters={"k": letter}, registry=ParamRegistry(params={}),
                  identity={})


def test_a_bare_off_grid_literal_is_reported(tmp_path):
    report = lint(_fixture(tmp_path, "knee: {at: {h: left, v: axis(0.84)}}"))
    assert report.undocumented == 1
    finding, = report.findings
    assert finding.code == "coarse-literal" and "0.84" in finding.message
    assert "line 10" in finding.where


def test_a_documenting_comment_closes_it_under_the_spec_rule(tmp_path):
    corpus = _fixture(tmp_path,
                      "knee: {at: {h: left, v: axis(0.84)}}  # MEASURED: 0.838/0.841")
    assert lint(corpus).undocumented == 0
    assert lint(corpus, rule="v2").undocumented == 1


def test_an_evidence_tag_closes_it_under_both_rules(tmp_path):
    corpus = _fixture(
        tmp_path,
        "knee: {at: {h: left, v: axis(0.84), "
        "evidence: 'sample(\"knee 0.838/0.841/0.836\")'}}")
    assert lint(corpus).undocumented == 0
    assert lint(corpus, rule="v2").undocumented == 0
    # The census's `sample` column is gone with the ledger kind (§7.3).
    # `sample("<prose>")` survives as an EVIDENCE tag naming no
    # row, and what it still does is close the off-grid finding -- which is
    # what this test is about.


@pytest.mark.parametrize("tag,column", [
    ("default", "seeds"),
    ('provisional("0b probe")', "provisionals"),
])
def test_a_seed_or_a_provisional_does_not_license_a_fine_number(tag, column,
                                                                tmp_path):
    """§10.7 admits a measured fact; a coarse seed and a named unknown are not."""
    corpus = _fixture(tmp_path,
                      f"knee: {{at: {{h: left, v: axis(0.84), evidence: '{tag}'}}}}")
    report = lint(corpus)
    assert report.undocumented == 1
    assert getattr(report, column) == 1


def test_an_on_grid_literal_never_needs_evidence(tmp_path):
    report = lint(_fixture(tmp_path, "knee: {at: {h: left, v: axis(0.85)}}"))
    assert report.findings == () and report.non_frame == 1


def test_a_frame_value_is_not_a_literal_at_all(tmp_path):
    report = lint(_fixture(tmp_path, "knee: {at: {h: left, v: centre}}"))
    assert report.non_frame == 0 and report.marks == 0


def test_a_derived_placement_is_neither_a_mark_nor_a_literal(tmp_path):
    """The point of the whole exercise: on() carries no number to police."""
    corpus = _fixture(tmp_path, "knee: {at: {h: on(stem), v: axis(0.84)}}")
    report = lint(corpus)
    assert report.non_frame == 1          # v 0.84 remains; h is a reason now
    assert report.undocumented == 1


def test_the_tunable_columns_are_counted_separately(tmp_path):
    """F6's unprobed-tunable column must not grow."""
    probed = _fixture(
        tmp_path,
        "knee: {at: {h: left, v: 'axis(tunable(knee_height, 0.45, "
        "evidence: free(k_joint_height_over_body_height)))'}}")
    report = lint(probed)
    assert (report.tunables, report.unprobed_tunables) == (1, 0)

    unprobed = _fixture(
        tmp_path,
        "knee: {at: {h: left, v: 'axis(tunable(knee_height, 0.45, "
        "evidence: provisional(\"no k_knee row -- 0b\")))'}}")
    report = lint(unprobed)
    assert (report.tunables, report.unprobed_tunables) == (1, 1)


def test_an_angle_off_whole_degrees_needs_evidence(tmp_path):
    def corpus(angle: str):
        path = tmp_path / "k.yaml"
        path.write_text(textwrap.dedent(f"""\
            letter: k
            codepoint: 0x6b
            frame: {{vertical: x}}
            width: dof(n@width)
            default: plain
            alternates:
              plain:
                nodes:
                  a: {{at: {{h: left, v: axis(0.45)}}}}
                  b: {{at: {{h: solve, v: top}}}}
                edges:
                  arm: {{role: arm, form: line, from: a, to: b, angle: {angle}}}
                counters: {{}}
            """))
        letter = load_letter(path)
        return Corpus(characters={"k": letter}, registry=ParamRegistry(params={}),
                      identity={})

    assert [d.code for d in lint(corpus("38.6")).findings] == ["coarse-angle"]
    assert lint(corpus("38")).findings == ()
    assert lint(corpus("{degrees: 38.6, evidence: 'sample(\"k arm 38.6\")'}")
                ).findings == ()


def test_the_summary_line_names_both_metrics(corpus):
    """The summary reports the columns it counts -- whatever they read."""
    report = lint(corpus)
    summary = report.summary()
    assert f"{report.undocumented} undocumented off-grid" in summary
    assert f"{report.non_frame} non-frame values" in summary
    assert f"{report.marks} unexplained marks" in summary


def test_the_hard_gate_is_on_and_the_corpus_is_clean(corpus, tmp_path,
                                                     monkeypatch):
    """One flag turns §10.7 into a gate; this is the flag, and the proof.

    The shipped corpus passes with the gate on, so the negative half still has
    to be shown: a scratch corpus with one off-grid literal is validated with
    the gate on and fails as an error naming §10.7.
    """
    from phene_type.schema import validate as validate_module

    assert validate_module.LINT_GATE_ENABLED is True
    assert validate_module.LINT_RULE == "v2"
    assert validate_module.validate(corpus) == ()

    offender = _fixture(tmp_path, "knee: {at: {h: left, v: axis(0.84)}}")
    gated = validate_module.validate(offender)
    errors = [d for d in gated if d.code == "coarse-literal"]
    assert [d.severity for d in errors] == ["error"]
    assert "§10.7" in errors[0].message

    # ...and with the flag off it is a warning again, which is the whole of
    # what the flag does.
    monkeypatch.setattr(validate_module, "LINT_GATE_ENABLED", False)
    assert [d for d in validate_module.validate(offender)
            if d.code == "coarse-literal" and d.severity == "error"] == []


# ---------------------------------------------------------------------------
# v2.1.1 -- numeric frame references
# ---------------------------------------------------------------------------

def test_a_numeral_at_a_frame_position_is_refused_outright(tmp_path):
    """v2.1.1's soft rule is a hard one.

    ``h: 0.0`` used to load and be REPORTED -- the position is legal, the
    spelling is not, and the finding named the token to use.  A bare numeral
    at a coordinate no longer loads at all: it states no domain, and
    ``left`` and ``axis(0.0)`` are two different claims that the one numeral
    cannot choose between.  The census column stays, at zero by construction.
    """
    from phene_type.model.errors import SchemaError

    with pytest.raises(SchemaError, match="placement-without-domain"):
        _fixture(tmp_path, "knee: {at: {h: 0.0, v: 0.0}}")
    report = lint(_fixture(tmp_path, "knee: {at: {h: left, v: bottom}}"))
    assert report.numeric_frame == 0
    assert report.non_frame == 0
    assert report.marks == 0


def test_a_frame_token_is_never_a_finding(tmp_path):
    report = lint(_fixture(tmp_path, "knee: {at: {h: left, v: bottom}}"))
    assert report.findings == ()
    assert report.numeric_frame == 0


def test_the_corpus_carries_no_numeric_frame_references(corpus):
    """The v2.1.1 pass's own gate: after the token migration the descriptions
    carry no numerals at all -- 0 non-frame (F10) AND 0 numeric spellings of
    frame positions -- and the summary line reports the count."""
    report = lint(corpus)
    assert report.numeric_frame == 0
    assert "0 numeric frame reference(s)" in report.summary()


def test_the_terminal_columns_count_the_authored_body(corpus):
    """The census sees `terminals:`, and sees the AUTHORED entries only.

    A cut plane used to be the resolver's own choice and a stop used to be a
    serif renderer's heuristic, so neither had a census column at all -- and
    every census must see all declaration sites, or it is a census of a
    subset.  28 planes rather than 30 (the e's and c's `long_tail` cut
    their tails square, 2026-12-05; the comma's tip, 2026-12-07, whose
    semicolon instance carries the comma's statement; the tilde's two ends,
    2026-12-10) and 24 stops (17 until the a's
    spur left the stem's foot and the foot became a stop, 18 until R's, P's
    and D's `round_bowl` forms stated their own four, 22 until B's stated
    its own two, 2026-12-06),
    because `w`'s mirrored `ne` and `W`'s whole derived pair restate `w`'s one
    statement and counting them would charge one fact three times.
    """
    report = lint(corpus)
    assert report.authored_planes == 28
    assert report.stops == 24
    assert "28 authored plane(s), 24 stop(s)" in report.summary()


def test_the_conflict_column_reads_zero_on_every_shipped_genome(corpus):
    """Report-only, and zero: no genome's plane reaches an authored end."""
    from phene_type.schema.loader import genome_root, load_genome

    genomes = [load_genome(path)
               for path in sorted(genome_root().glob("*.yaml"))]
    report = lint(corpus, genomes=genomes)
    assert set(report.terminal_conflicts.values()) == {0}
    assert len(report.terminal_conflicts) == len(genomes)
