"""The adopter's half of the question tail.

The construct's own falsification lives in ``tests/test_terminal_tangent.py``;
this module covers the landed rows, the three declarations `question/plain`
spends them on, and what the drawn tail does with them.  Every number here is
read off the built glyph through the measurement probe, so a change that moved
the letter and left the record standing fails here rather than drifting.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from phene_type.model.description import Waypoint
from phene_type.resolver.resolve import resolve_with_diagnostics
from phene_type.schema.loader import genome_root, load_corpus, load_genome
from phene_type.schema.validate import (
    BUDGET_PER_ALTERNATE,
    count_authored_lines,
)
from snapshot import snapshot

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

# `reference-fit` is retired.
SHIPPED = ("humanist", "neutral-grotesque",
           "test-double-storey", "test-single-storey")

#: The three landed rows, and the declaration each one places.
LANDED = {
    "question_tail_lower_h_over_ink_width": "tail_lower_reach",
    "question_tail_lower_v_over_cap_height": "tail_lower_height",
    "question_tail_steepest_direction_deg": "tail_waist_lean",
}


@pytest.fixture(scope="module")
def corpus():
    return load_corpus()


@pytest.fixture(scope="module")
def rows():
    path = Path("refdata/wide/verdicts.json")
    return {r["measure"]: r for r in json.loads(path.read_text())}


# ---------------------------------------------------------------------------
# the measurement
# ---------------------------------------------------------------------------

def test_every_landed_row_is_bound_and_free(rows):
    """Three rows, over the 72-face population, in one batch, all FREE.

    FREE is load-bearing and not decoration: `tunable(...)` is legal only
    against a FREE row (§2.9's gate), which is what makes all three
    declarations admissible at all.
    """
    for measure in LANDED:
        row = rows[measure]
        assert row["n"] == 72, measure
        assert row["batch"] == "question-tail" and row["corpus"] == "wide2"
        assert row["verdict"] == "FREE", measure


def test_the_lower_point_sits_left_of_the_waist_in_the_population(rows):
    """The census's substantive fact: the tail comes back in as it descends.

    The mean lower-quarter reading is left of the mean waist by a fifth of the
    mark's own ink width, which is the half of the design statement a single
    interior waypoint could not draw.
    """
    lower = rows["question_tail_lower_h_over_ink_width"]["mean"]
    waist = rows["question_tail_waist_h_over_ink_width"]["mean"]
    assert lower < waist
    snapshot("waist minus lower, population means", round(waist - lower, 4),
             tol=1e-3)


def test_the_pre_registered_height_is_the_one_the_module_states():
    """0.25 of the tail band, fixed before the run and committed before it."""
    import measure_question_tail as tail

    assert tail.QUESTION_LOWER == 0.25
    assert set(tail.LANDED) == set(LANDED)


def test_the_check_guard_still_reproduces_the_owner_rounds_numbers():
    """The guard re-verifies the published numbers.

    It asserts this module's readings AND the four earlier question rows over
    the same three primaries.
    """
    import measure_question_tail as tail

    assert tail.check() == 0


# ---------------------------------------------------------------------------
# the description
# ---------------------------------------------------------------------------

def test_the_foot_states_its_own_tangent(corpus):
    """The description says it as a word: "tangent to vertical"."""
    node = corpus.characters["question"].alternates["plain"].nodes["tail.foot"]
    assert node.tangent is not None
    assert node.tangent.source == "vertical"
    assert node.tangent.number == 90.0
    assert node.junction is None                 # a degree-1 terminal


def test_the_tail_carries_two_waypoints_and_the_waist_states_its_lean(corpus):
    """Waist then lower, top to bottom, and the waist pins its own direction."""
    tail = corpus.characters["question"].alternates["plain"].edges["tail"]
    points = [item for item in tail.through if isinstance(item, Waypoint)]
    assert len(points) == 2
    waist, lower = points
    assert waist.tangent is not None
    # a `tunable(...)` carries its neutral on the parsed form, not as a bare
    # number; the waist is the UPPER of the two, which is what fixes the order
    # the path visits them in (`from: neck`, downward).
    assert waist.v.form.default > lower.v.form.default


def test_every_new_declaration_cites_its_own_landed_row(corpus):
    """No declaration stands on a number that was not measured."""
    from phene_type.schema.validate_constructs import walk_placements

    found = {}
    alternate = corpus.characters["question"].alternates["plain"]
    for _where, value in walk_placements(alternate):
        if value.kind != "tunable":
            continue
        feature = value.form.name
        cited = [tag.measure for tag in value.evidence if tag.kind == "free"]
        found[feature] = cited
    for measure, feature in LANDED.items():
        assert found[feature] == [measure], feature


def test_the_alternate_is_inside_the_signed_budget(corpus):
    """`question/plain` is inside the line budget, and by how much.

    The alternate carries ONE measured waypoint whose declarations could not
    fit on their own lines while each carried its citation -- `tunable(
    tail_waist_lean, evidence: free(question_tail_steepest_direction_deg))`
    and its neighbours ran to continuation lines.  The citations live on the
    binding table instead, which shortens every one of them, so the ceiling is
    not touched.

    Lowering the ceiling is a separate decision; what this test pins is that
    the alternate is inside it, and no alternate is outside it.
    """
    count = count_authored_lines(corpus.characters["question"], "plain")
    snapshot("question/plain authored lines", count)
    assert count <= BUDGET_PER_ALTERNATE
    others = {(name, alternate): count_authored_lines(letter, alternate)
              for name, letter in corpus.characters.items()
              for alternate in letter.alternates
              if not (name == "question" and alternate == "plain")}
    assert max(others.values()) <= BUDGET_PER_ALTERNATE, \
        max(others, key=others.get)


# ---------------------------------------------------------------------------
# what it draws
# ---------------------------------------------------------------------------

def test_the_tail_has_exactly_one_inflection_in_every_genome(corpus):
    """identity.yaml declares 1, and the constructor counts 1.

    This is what the waist's own tangent buys.  Without it the count is 2
    with the terminal tangent and 3 without: the fall-back tangent at an
    interior waypoint lies strictly between its two adjacent chords, and a
    lean MAXIMUM's tangent is steeper than both, so the waist-to-lower piece
    gets both end tangents on the same side of its own chord.
    """
    for name in SHIPPED:
        genome = load_genome(genome_root() / f"{name}.yaml")
        result = resolve_with_diagnostics(corpus, genome, 7)
        offending = [d for d in result.diagnostics
                     if d.code == "s_curve-inflections"]
        assert offending == [], (name, [d.message for d in offending])
    assert corpus.identity["question"]["plain"].inflections == 1


def test_the_tail_leaves_its_foot_plumb_in_every_genome(corpus):
    """The construct's own claim, measured on the resolved centreline.

    Read on the SKELETON rather than the ink deliberately: `tangent:` is a
    statement about the path, the population row that warrants it is a
    centreline row, and the ink domain adds a stroke half-width that has
    nothing to do with a direction.  Every genome, because the claim is
    structural.
    """
    import math

    for name in SHIPPED:
        genome = load_genome(genome_root() / f"{name}.yaml")
        glyph = resolve_with_diagnostics(corpus, genome, 7).glyphs["question"]
        terminal = next(t for t in glyph.terminals
                        if t.id.endswith("tail.foot"))
        off_vertical = abs((terminal.direction_deg % 180.0) - 90.0)
        assert off_vertical < 0.01, (name, terminal.direction_deg)
        assert not math.isnan(off_vertical)
