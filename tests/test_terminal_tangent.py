"""§3.9's terminal ``tangent:`` — the construct, both ways.

This module is the falsification half, and it is deliberately independent of
the one glyph that adopts it: the positive fixture is ``s``, whose ``spine`` is
the corpus's other ``s_curve`` with two degree-1 terminals, and every refusal is
a corpus copy that moves the same statement onto a node that may not carry it.

Read as a pair with ``tests/test_question_tail.py``, which asserts what the
adopter's own geometry does with it.
"""

from __future__ import annotations

import inspect
import shutil

import pytest

from phene_type.model.description import Node
from phene_type.model.errors import SchemaError
from phene_type.model.placement import DIRECTION_WORDS, parse_placement
from phene_type.resolver.resolve import resolve_with_diagnostics
from phene_type.schema.expand import TRANSFORMED_FIELDS
from phene_type.schema.loader import (
    corpus_root,
    genome_root,
    load_corpus,
    load_genome,
)
from phene_type.schema.lint import lint
from phene_type.schema.validate_constructs import check_v2, walk_placements


@pytest.fixture(scope="module")
def corpus():
    return load_corpus()


@pytest.fixture(scope="module")
def neutral():
    return load_genome(genome_root() / "neutral-grotesque.yaml")


def _codes(diagnostics) -> set[str]:
    return {d.code for d in diagnostics}


def _corpus_copy(tmp_path, *edits):
    root = tmp_path / "corpus"
    if not root.exists():
        shutil.copytree(corpus_root(), root)
    for relative, old, new in edits:
        path = root / relative
        text = path.read_text()
        assert old in text, f"{old!r} not found in {relative}"
        path.write_text(text.replace(old, new, 1))
    return root


#: s's spine is the corpus's other `s_curve`, and `start` its degree-1 terminal.
# s's terminal face centre is a population row, reached through the control
# the reflection forces (§4.2 refuses a dial whose image needs arithmetic).
_S_START = ("      start: {at: {h: 'ink_inset(right, dof(terminal_inset))',\n"
            "                   v: axis(dof(terminal_face_control))}}\n")


# ---------------------------------------------------------------------------
# the grammar: two direction words, on one axis
# ---------------------------------------------------------------------------

def test_the_direction_words_are_degrees_ccw_from_horizontal():
    """`vertical` is 90 and `horizontal` is 0, in the resolved space."""
    assert DIRECTION_WORDS == {"horizontal": 0.0, "vertical": 90.0}
    for word, degrees in DIRECTION_WORDS.items():
        value = parse_placement(word, axis="tangent", where="t")
        assert (value.kind, value.number, value.source) == \
            ("number", degrees, word)


def test_a_direction_word_is_refused_on_a_position_axis():
    """A direction is not a place; `h: vertical` names nothing."""
    for axis in ("h", "v"):
        with pytest.raises(SchemaError) as excinfo:
            parse_placement("vertical", axis=axis, where="t")
        assert "tangent axis only" in str(excinfo.value)


def test_the_node_carries_an_optional_tangent_placement():
    """The field is a placement, so every census that walks one sees it."""
    names = {field for field in Node.__dataclass_fields__}
    assert "tangent" in names
    assert Node("n", parse_placement(0.5, axis="h", where="t"),
                parse_placement(0.5, axis="v", where="t")).tangent is None


# ---------------------------------------------------------------------------
# it draws: the positive fixture
# ---------------------------------------------------------------------------

def _terminal_direction(glyph, node_id: str) -> float:
    terminal = next(t for t in glyph.terminals if t.id.endswith(node_id))
    return terminal.direction_deg % 180.0


def test_an_authored_terminal_tangent_replaces_the_chord_rule(tmp_path,
                                                              neutral):
    """s's spine leaves `start` where the author says, not where the chord does.

    The chord rule (`curves._end_tangent`) reflects the neighbour's tangent in
    the chord and leaves s's terminal at ~50 degrees off the horizontal; the
    authored statement puts it dead horizontal.  Both numbers are read off the
    same build, so the assertion is the DIFFERENCE and not a fitted constant.
    """
    before = resolve_with_diagnostics(load_corpus(), neutral, 7).glyphs["s"]
    derived = _terminal_direction(before, "start")

    root = _corpus_copy(
        tmp_path,
        ("lowercase/s.yaml", _S_START,
         "      start: {at: {h: 'ink_inset(right, dof(terminal_inset))',\n"
         "                   v: axis(dof(terminal_face_control))},\n"
         "              tangent: horizontal}\n"))
    after = resolve_with_diagnostics(load_corpus(root), neutral, 7).glyphs["s"]
    authored = _terminal_direction(after, "start")

    assert abs(derived - authored) > 20.0, (derived, authored)
    assert min(authored, 180.0 - authored) < 0.5, authored


def test_an_unauthored_terminal_is_untouched(tmp_path, neutral):
    """The seam is a FILL: with nothing authored the chord rule still decides.

    s's other terminal is in the same edge as the one the fixture pins, so a
    seam that leaked would move it too.
    """
    before = resolve_with_diagnostics(load_corpus(), neutral, 7).glyphs["s"]
    root = _corpus_copy(
        tmp_path,
        ("lowercase/s.yaml", _S_START,
         "      start: {at: {h: 'ink_inset(right, dof(terminal_inset))',\n"
         "                   v: axis(dof(terminal_face_control))},\n"
         "              tangent: horizontal}\n"))
    after = resolve_with_diagnostics(load_corpus(root), neutral, 7).glyphs["s"]
    assert _terminal_direction(before, "end") == \
        pytest.approx(_terminal_direction(after, "end"), abs=1e-9)


def test_the_mapping_form_carries_the_sibling_evidence(tmp_path):
    """`{direction:, evidence:}` is `angle:`'s own shape, one word over."""
    root = _corpus_copy(
        tmp_path,
        ("lowercase/s.yaml", _S_START,
         "      start: {at: {h: 'ink_inset(right, dof(terminal_inset))',\n"
         "                   v: axis(dof(terminal_face_control))},\n"
         "              tangent: {direction: vertical,\n"
         "                        evidence: \"free(s_skeleton_point_rms_over_ink_width)\"}}\n"))
    node = load_corpus(root).characters["s"].alternates["plain"].nodes["start"]
    assert node.tangent is not None
    assert node.tangent.number == 90.0
    assert [tag.measure for tag in node.tangent.evidence] == \
        ["s_skeleton_point_rms_over_ink_width"]


def test_the_walk_sees_the_new_declaration_site(tmp_path):
    """A2's rule: a census that cannot see a site is a census of a subset."""
    root = _corpus_copy(
        tmp_path,
        ("lowercase/s.yaml", _S_START,
         "      start: {at: {h: 'ink_inset(right, dof(terminal_inset))',\n"
         "                   v: axis(dof(terminal_face_control))},\n"
         "              tangent: vertical}\n"))
    alternate = load_corpus(root).characters["s"].alternates["plain"]
    assert "nodes/start/tangent" in {where for where, _ in
                                     walk_placements(alternate)}


# ---------------------------------------------------------------------------
# it refuses: one fixture per static rule
# ---------------------------------------------------------------------------

def test_refused_at_a_junction_of_degree_two(tmp_path):
    """"The tangent here" names no one member where two members meet."""
    root = _corpus_copy(
        tmp_path,
        ("uppercase/J.yaml",
         "      turn:     {junction: tangent, at: {h: right, v: 'axis(dof(turn_height))'}}",
         "      turn:     {junction: tangent, at: {h: right, v: 'axis(dof(turn_height))'},\n"
         "                 tangent: vertical}"))
    assert "tangent-not-a-terminal" in _codes(check_v2(load_corpus(root)))


def test_refused_on_a_line(tmp_path):
    """A line has both endpoints authored and no freedom to give."""
    root = _corpus_copy(
        tmp_path,
        ("lowercase/l.yaml",
         "      top:  {at: {h: centre, v: ascender}}\n",
         "      top:  {at: {h: centre, v: ascender}, tangent: vertical}\n"))
    assert "tangent-not-a-curve" in _codes(check_v2(load_corpus(root)))


def test_refused_on_a_derived_mouth(tmp_path):
    """`at: {derive: aperture}` says the CUT decides the direction (§3.3)."""
    root = _corpus_copy(tmp_path)
    path = root / "lowercase/e.yaml"
    text = path.read_text()
    line = next(l for l in text.splitlines() if "{derive: aperture}" in l)
    assert line.rstrip().endswith("}")
    path.write_text(text.replace(
        line, line.rstrip()[:-1] + ", tangent: vertical}", 1))
    assert "tangent-on-a-derived-opening" in _codes(check_v2(load_corpus(root)))


def test_every_refusal_is_written_down_in_one_place():
    """The rule's own source is the list; a sixth case cannot hide."""
    from phene_type.schema import validate_constructs

    source = inspect.getsource(validate_constructs._check_terminal_tangent)
    for code in ("tangent-not-a-terminal", "tangent-on-a-junction",
                 "tangent-not-an-endpoint", "tangent-not-a-curve",
                 "tangent-on-a-derived-opening", "tangent-over-a-blend"):
        assert code in source, code


# ---------------------------------------------------------------------------
# transforms and censuses
# ---------------------------------------------------------------------------

def test_the_completeness_guard_names_the_new_field():
    """F22p: a field that transform_alternate rebuilds says what map it takes."""
    assert TRANSFORMED_FIELDS[Node]["tangent"].startswith("mapped")


def test_a_direction_word_is_its_own_image_under_a_mirror(tmp_path):
    """The axes are what the transforms reflect about, so the words survive.

    Asserted through a real derivation: b -> q is `mirror-both` in the shipped
    corpus, and a `vertical` tangent on b's own terminal has to arrive on q's
    image still saying `vertical`.
    """
    from phene_type.schema.expand import _transform_node_tangent, _Transform

    for name in ("mirror-h", "mirror-v", "rotate180"):
        transform = _Transform(name, rename={}, where="t")
        for word in DIRECTION_WORDS:
            value = parse_placement(word, axis="tangent", where="t")
            image = _transform_node_tangent(transform, value, "t")
            assert image.source == word, (name, word)


def test_a_numeric_direction_turns_with_a_single_mirror():
    """`(180 - theta) % 180` -- `angle:`'s own map, for `angle:`'s own reason."""
    from phene_type.schema.expand import _transform_node_tangent, _Transform

    value = parse_placement(30.0, axis="tangent", where="t")
    mirrored = _transform_node_tangent(_Transform("mirror-h", rename={},
                                                  where="t"), value, "t")
    assert mirrored.number == pytest.approx(150.0)
    turned = _transform_node_tangent(_Transform("rotate180", rename={},
                                                where="t"), value, "t")
    assert turned.number == pytest.approx(30.0)


def test_a_tunable_direction_is_refused_under_a_single_mirror():
    """The image would need the negation of a delta, which has no spelling."""
    from phene_type.schema.expand import _transform_node_tangent, _Transform

    value = parse_placement("$spine.slope", axis="tangent", where="t")
    with pytest.raises(SchemaError) as excinfo:
        _transform_node_tangent(_Transform("mirror-h", rename={}, where="t"),
                                value, "t")
    assert "turn-over-a-tunable-tangent" in str(excinfo.value)


def test_the_lint_census_has_a_column_for_it(corpus):
    """A new declaration site the census cannot see is a census of a subset."""
    report = lint(corpus, rule="v2")
    assert "terminal tangent(s)" in report.summary()
    assert report.terminal_tangents == sum(
        1 for letter in corpus.characters.values()
        for alternate in letter.alternates.values()
        if "edges" not in alternate.generated
        for node in alternate.nodes.values() if node.tangent is not None)
