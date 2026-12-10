"""``tangent: onward`` -- an arc's end CUT from a curve that runs on past it.

An arc's endpoint that is its own extreme arrives cardinal; one short of the
arc's limit is a truncation of the quadrant that runs on to a virtual extreme
(ARCHITECTURE section 7.2).  ``onward`` states the second for an end that IS
the limit -- t's tail ends at the glyph's right, cut square while it is still
rising -- and the quadrant beyond is shaped like the one before it.  Each
rule here is one the construction keeps:

* the end is exactly where it was authored, and arrives along the curve:
  steeper than its chord from the neighbouring extreme, short of cardinal;
* the run stays one curve with no inflection;
* the quadrant beyond keeps the previous quadrant's proportions;
* with no quadrant to continue (an end level with its neighbour) the end is
  the extreme it always was;
* it is an ARC's word, refused on any other form, and a mirror leaves it as
  it is;
* an end that leaves one coordinate to ``solve`` lies on the quadrant beyond
  kept whole -- the previous quadrant's two semi-axes -- where it reaches the
  stated coordinate, and is never its arc's own extreme (the r's arm end).
"""
from __future__ import annotations

import math
import shutil

import pytest

from phene_type.model.description import Node
from phene_type.model.errors import SchemaError
from phene_type.model.placement import parse_placement
from phene_type.resolver import curves
from phene_type.resolver.geometry import cubic_tangent
from phene_type.resolver.resolve import resolve_with_diagnostics
from phene_type.schema.expand import TRANSFORMED_FIELDS, _transform_node_tangent
from phene_type.schema.loader import corpus_root, genome_root, load_corpus, load_genome
from phene_type.schema.validate_constructs import check_v2

#: t's tail as it stands: from the turn on the stem, through the foot's
#: bottom extreme, to an end a little higher at the right.
TURN, FOOT, END = (144.0, 95.0), (224.0, 25.0), (300.0, 39.0)
EXPONENT = 2.6


def _tangent_angles(cubics, samples=24):
    out = []
    for cubic in cubics:
        for k in range(samples + 1):
            dx, dy = cubic_tangent(cubic, k / samples)
            out.append(math.degrees(math.atan2(dy, dx)))
    return out


def _arc(**onward):
    return curves.construct_arc([TURN, FOOT, END], ["from", "through[0]", "to"],
                                EXPONENT, **onward).cubics


def test_onward_is_a_word_of_the_tangent_axis_alone():
    value = parse_placement("onward", axis="tangent", where="t")
    assert (value.kind, value.source) == ("onward", "onward")
    with pytest.raises(SchemaError, match="tangent axis only"):
        parse_placement("onward", axis="h", where="t")


def test_the_end_stays_put_and_arrives_along_the_curve():
    cubics = _arc(end_onward=True)
    assert cubics[-1][3] == END
    arriving = _tangent_angles(cubics)[-1]
    chord = math.degrees(math.atan2(END[1] - FOOT[1], END[0] - FOOT[0]))
    assert chord < arriving < 90.0 - 1.0, (chord, arriving)
    # without the word the same end is the arc's x-extreme, arriving cardinal
    assert abs(_tangent_angles(_arc())[-1] - 90.0) < 1e-6


def test_the_run_is_one_curve():
    angles = _tangent_angles(_arc(end_onward=True))
    turns = [b - a for a, b in zip(angles, angles[1:]) if abs(b - a) > 1e-9]
    assert all(t > 0.0 for t in turns), "the tangent turns one way only"


def test_the_quadrant_beyond_keeps_the_previous_ones_proportions():
    onward = curves._onward_extreme([TURN, FOOT, END], 2, 1, 0, "x", EXPONENT)
    assert onward is not None
    before = abs(FOOT[0] - TURN[0]) / abs(FOOT[1] - TURN[1])
    beyond = abs(onward[0] - FOOT[0]) / abs(onward[1] - FOOT[1])
    assert beyond == pytest.approx(before, rel=1e-9)
    # and the end lies on it
    a, b = abs(onward[0] - FOOT[0]), abs(onward[1] - FOOT[1])
    on = ((END[0] - FOOT[0]) / a) ** EXPONENT + ((onward[1] - END[1]) / b) ** EXPONENT
    assert on == pytest.approx(1.0, abs=1e-9)


def test_an_end_level_with_its_neighbour_is_the_extreme_it_was():
    level = (300.0, FOOT[1])
    assert curves._onward_extreme([TURN, FOOT, level], 2, 1, 0, "x", EXPONENT) is None
    assert curves._onward_extreme([FOOT, level], 1, 0, 0, "x", EXPONENT) is None


def test_a_mirror_leaves_it_as_it_is():
    assert "onward" in TRANSFORMED_FIELDS[Node]["tangent"]
    value = parse_placement("onward", axis="tangent", where="t")

    class _Mirror:
        axes = ("h",)
    assert _transform_node_tangent(_Mirror(), value, "t") is value


def _corpus_copy(tmp_path, relative, old, new):
    root = tmp_path / "corpus"
    shutil.copytree(corpus_root(), root)
    path = root / relative
    text = path.read_text()
    assert old in text, f"{old!r} not found in {relative}"
    path.write_text(text.replace(old, new, 1))
    return root


def test_refused_on_anything_but_an_arc(tmp_path):
    """s's spine is an s_curve: it has no quadrant to run on."""
    line = ("      start: {at: {h: 'ink_inset(right, dof(terminal_inset))',\n"
            "                   v: axis(dof(terminal_height))}}\n")
    root = _corpus_copy(tmp_path, "lowercase/s.yaml", line,
                        line.rstrip()[:-1] + ", tangent: onward}\n")
    assert "onward-not-an-arc" in {d.code for d in check_v2(load_corpus(root))}


def test_the_t_resolves_through_it(tmp_path):
    """A corpus copy whose t declares it: the tail's end is no longer cardinal."""
    line = "      tail.end: {at: {h: right, v: axis(dof(t@tail_terminal_height))}}"
    text = (corpus_root() / "lowercase/t.yaml").read_text()
    if "tangent: onward" in text:
        root = corpus_root()
    else:
        root = _corpus_copy(tmp_path, "lowercase/t.yaml", line,
                            line[:-1] + ", tangent: onward}")
    genome = load_genome(genome_root() / "neutral-grotesque.yaml")
    resolved = resolve_with_diagnostics(load_corpus(root), genome, glyphs=["t"])
    tail = next(s for s in resolved.glyphs["t"].segments if s.id == "t.tail")
    angles = _tangent_angles(tail.centerline)
    assert 0.0 < angles[-1] < 89.0, angles[-1]


# ---------------------------------------------------------------------------
# one coordinate left to `solve` (DESCRIPTION-SPEC section 3.1)
# ---------------------------------------------------------------------------

#: an arm springing from a stem, over its crown, cut on the right limit
SPRING, CROWN, LIMIT = (60.0, 280.0), (300.0, 450.0), (420.0, 0.0)


def test_a_solved_end_lies_on_the_mirror_of_the_quadrant_before():
    """The quadrant beyond keeps the previous one's two semi-axes, so the end
    stands where that mirror reaches the stated coordinate."""
    end = curves.onward_solved_point([SPRING, CROWN, LIMIT], at_start=False,
                                     axis=1, exponent=EXPONENT)
    assert end is not None and end[0] == LIMIT[0]
    a, b = CROWN[0] - SPRING[0], CROWN[1] - SPRING[1]
    on = ((end[0] - CROWN[0]) / a) ** EXPONENT + ((end[1] - SPRING[1]) / b) ** EXPONENT
    assert on == pytest.approx(1.0, abs=1e-9)
    # and the onward construction then finds that very mirror beyond it
    beyond = curves._onward_extreme([SPRING, CROWN, end], 2, 1, 0, "x", EXPONENT)
    assert beyond == pytest.approx((CROWN[0] + a, SPRING[1]), abs=1e-6)


def test_the_other_coordinate_solves_the_same_quadrant():
    height = curves.onward_solved_point([SPRING, CROWN, LIMIT], at_start=False,
                                        axis=1, exponent=EXPONENT)
    column = curves.onward_solved_point([SPRING, CROWN, (0.0, height[1])],
                                        at_start=False, axis=0, exponent=EXPONENT)
    assert column == pytest.approx(height, abs=1e-9)


def test_a_stated_coordinate_outside_the_quadrant_has_no_answer():
    past = (CROWN[0] + (CROWN[0] - SPRING[0]) + 1.0, 0.0)
    behind = (CROWN[0] - 1.0, 0.0)
    for end in (past, behind):
        assert curves.onward_solved_point([SPRING, CROWN, end], at_start=False,
                                          axis=1, exponent=EXPONENT) is None


R_END = "      arm.end:   {at: {h: right, v: solve}, tangent: onward}"


def test_the_r_states_its_arm_end_this_way():
    assert R_END in (corpus_root() / "lowercase/r.yaml").read_text()


def test_solve_on_both_coordinates_of_an_onward_end_is_refused(tmp_path):
    root = _corpus_copy(tmp_path, "lowercase/r.yaml", R_END,
                        "      arm.end:   {at: {h: solve, v: solve}, tangent: onward}")
    assert "solve-without-constraint" in {d.code for d in check_v2(load_corpus(root))}


def test_solve_without_onward_is_refused(tmp_path):
    root = _corpus_copy(tmp_path, "lowercase/r.yaml", R_END,
                        "      arm.end:   {at: {h: right, v: solve}}")
    assert "solve-without-constraint" in {d.code for d in check_v2(load_corpus(root))}


def test_the_r_arm_runs_on_past_its_crown_and_is_cut_on_the_limit():
    """The crown stays the arc's extreme although the end stands within half
    a stroke of its line: an onward end is never its arc's own extreme."""
    genome = load_genome(genome_root() / "neutral-grotesque.yaml")
    glyph = resolve_with_diagnostics(load_corpus(), genome, glyphs=["r"]).glyphs["r"]
    arm = next(s for s in glyph.segments if s.parent_edge == "shoulder")
    angles = _tangent_angles(arm.centerline)
    # rises from the stem, turns level over the crown, and runs on DOWN past
    # it into the end, short of vertical
    assert max(angles) > 60.0
    assert -45.0 < angles[-1] < 0.0, angles[-1]
    end = arm.centerline[-1][3]
    top = max(p[1] for c in arm.centerline for p in (c[0], c[3]))
    assert end[1] < top


@pytest.mark.parametrize("draft", ["serif-slab", "serif-transitional"])
def test_a_solved_end_stands_on_no_limit_it_leaves(draft):
    """The solved coordinate is where the curve reaches the stated one, not a
    frame limit (decision 2026-12-06).  The r's arm end is stated on the right
    limit and solved in height: it stands on the right limit alone, is cut on
    that limit's upright plane, and its face stays in the body box.  Borrowed
    from the crown it continues, the end stood on the x-line as well, the
    corner rule cut it on the x-line's plane at 34 degrees, and the face read
    68 units past the body on the slab draft (66 on the transitional)."""
    from conftest import genome_path

    genome = load_genome(genome_path(draft))
    result = resolve_with_diagnostics(load_corpus(), genome, seed=7, glyphs=["r"])
    assert not [d for d in result.diagnostics
                if d.code == "ink-outside-body-box"], result.diagnostics
    end = next(t for t in result.glyphs["r"].terminals if t.id == "arm.end")
    assert end.shear_reference == "vertical"
    assert abs(end.position[0] - result.glyphs["r"].frame.body_right) < 1e-6
