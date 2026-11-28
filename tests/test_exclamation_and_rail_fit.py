"""Three proposed fixes: one landed, two refused, with the measurements.

**One landed; two are refused on measurements the proposals had not seen, and
this module is where those measurements live.**

1. **The exclamation's domain fix — LANDED.**  ``exclam.yaml``'s ``bar.foot``
   placed a BARE ``v`` in a cap-framed glyph while the row it cites is measured
   over the x-height, so the population's neutral was spent against the wrong
   metric.
2. **The longest-span curve fit — BUILT, REPRODUCED TO THE DIGIT, REFUSED.**
   The §b trade it claims reproduces here exactly.  It also moves the "dimple"
   ceilings, and one of the two corners it creates is one the fit INVENTS
   rather than reveals.  Refused, with the numbers.
3. **The question mark's tail — DIAGNOSED FURTHER, CONSTRUCT DESIGNED,
   REFUSED.**  The proposal was the inflection farther down and the very
   bottom of the tail tangent to vertical, curved throughout.  The language
   gap is real and closable — ``construct_scurve`` already accepts a tangent
   at an endpoint and only the description-side door is missing — and closing
   it says that sentence exactly while moving the measured row by less
   than two degrees, because the row is a 5-20 % window quantity and the
   construct is a terminal one.  Refused, with the numbers.

Every test states its item's mechanism as a measurement, with the value it
actually has, so a later change to one has to say so.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from phene_type.build.driver import build
from phene_type.schema.loader import (
    corpus_root,
    genome_root,
    load_corpus,
    load_genome,
)
from snapshot import snapshot

# `reference-fit` is retired, so it is not among the built genomes.
GENOMES = ("neutral-grotesque", "humanist", "test-double-storey",
           "test-single-storey")

#: The bound artifact's own rows, read rather than restated.
_VERDICTS = json.loads(
    (Path(__file__).resolve().parents[1] / "refdata" / "wide"
     / "verdicts.json").read_text())
POPULATION = {row["measure"]: row for row in _VERDICTS}


@pytest.fixture(scope="module")
def corpus():
    return load_corpus(corpus_root())


@pytest.fixture(scope="module")
def built():
    out = {}
    for name in GENOMES:
        genome = load_genome(genome_root() / f"{name}.yaml")
        out[name] = build(load_corpus(corpus_root()), genome,
                          renderer="grotesque", seed=7)
    return out


def _segment(result, glyph: str, edge: str):
    for segment in result.resolved[glyph].segments:
        if segment.id == f"{glyph}.{edge}":
            return segment
    raise AssertionError(f"{glyph}.{edge} not found")


# ---------------------------------------------------------------------------
# item 1 — the exclamation's bar foot is placed in the domain its row is in
# ---------------------------------------------------------------------------

def test_the_exclamation_bar_foot_is_placed_over_the_x_height(corpus):
    """The row is `_over_x_height`; the placement must scale the x-height.

    ``exclam`` is ``frame: {vertical: cap}``, so a BARE ``v`` is a fraction of
    the CAP.  ``bar.foot`` cites ``exclam_bar_foot_over_x_height``, which the
    72 faces measure over the X-HEIGHT, so the neutral 0.4026 was being spent
    as 0.4026 x 718 = 289 units instead of 0.4026 x 525 = 211.  The sibling
    node and the dot's override both state their domain; this one did not.

    Asserted structurally, on the description, because that is where the
    defect was: the fix is that the placement names the metric its evidence is
    measured against.
    """
    letter = corpus.characters["exclam"]
    assert letter.vertical == "cap"
    node = letter.alternates["plain"].nodes["bar.foot"]
    text = str(node.at_v)
    assert "x_height" in text, (
        "exclam/bar.foot cites exclam_bar_foot_over_x_height and must place "
        f"itself against the x-height, not the cap frame; got {text!r}")
    # The ROW is not written at the site -- the site declares `dof(bar_foot)`
    # and the binding names the row -- so the half of this assertion about
    # WHICH row is read where the row lives.  The half
    # about the DOMAIN stays on the description, because that is the fact the
    # defect was in, and it is still the description's to state.
    scaled = node.at_v.form
    assert scaled.times_tunable is not None
    assert scaled.times_tunable.origin.key == "exclam_bar_foot_over_x_height"


def test_the_exclamation_bar_foot_lands_inside_the_population(built):
    """The three rows the domain fix moves, at the values it gives them.

    Before the fix all three sat OUTSIDE the whole population range; after it
    all three are inside.  Measured on the rendered ink, in the scoring genome:
    the BAND is the assertion, the value itself a snapshot.
    """
    row = POPULATION["exclam_bar_foot_over_x_height"]
    for name, result in built.items():
        glyph = result.resolved["exclam"]
        foot = _segment(result, "exclam", "bar").centerline[-1][-1][1]
        ratio = foot / glyph.frame.x_height
        assert row["min"] <= ratio <= row["max"], (
            f"{name}: exclam bar foot {ratio:.4f} is outside the population's "
            f"[{row['min']:.4f}, {row['max']:.4f}]")
    scoring = built["neutral-grotesque"]
    foot = _segment(scoring, "exclam", "bar").centerline[-1][-1][1]
    snapshot("exclam bar foot over x height",
             round(foot / scoring.resolved["exclam"].frame.x_height, 4),
             tol=5e-4)


def test_the_exclamation_bar_span_reaches_the_population(built):
    """`exclam_bar_span_over_cap_height` was BELOW the population's minimum.

    The bar now spans inside the population's range.  This is the consequence
    row: nothing places the span, it is where the top and the foot ended up,
    so the band is the assertion and the span itself a snapshot.
    """
    row = POPULATION["exclam_bar_span_over_cap_height"]
    result = built["neutral-grotesque"]
    bar = _segment(result, "exclam", "bar")
    top = bar.centerline[0][0][1]
    foot = bar.centerline[-1][-1][1]
    span = (top - foot) / result.resolved["exclam"].frame.cap_height
    snapshot("exclam bar span over cap height", round(span, 4), tol=1e-3)
    assert row["min"] <= span <= row["max"]


# ---------------------------------------------------------------------------
# item 2 — the longest-span fit: REFUSED on a gate the proposal did not name
# ---------------------------------------------------------------------------

def test_the_rail_fit_still_halves_unconditionally(built):
    """The longest-span fit is NOT in the tree, and this is why.

    The trade it offers is a large drop in s's and S's outline roughness and
    several hundred fewer charstring pieces, against two humanist junctions
    crossing their cap ceiling.

    **Built here, reproduced to the digit, and refused on a THIRD cost the
    proposal did not name.**  It also breaks the "dimple" ceilings: read
    against a near-exact fit, six's ceiling was only ever met because the
    dyadic fit BLURRED a corner the geometry really has, but nine's is a
    corner the longest-span fit INVENTS.  The mechanism trades position
    fidelity for curvature fidelity; the roughness row reads the curvature
    side and the dimple probe reads the position side, and the trade only
    counted the first.

    What this test asserts is what is shipped: the dyadic walk.  The three
    readings beside it are snapshots -- the SHIPPED walk's own values, not
    thresholds -- kept so the refused fit's trade can be re-read against what
    is actually in the tree.  `S` is `from: s/plain`, so every control that
    moves `s` moves `S`; `o` is the control, an unmodulated weight, already
    clean.
    """
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import measure_shape_quality as shape_quality

    result = built["neutral-grotesque"]
    shipped = {}
    for name in ("s", "S", "o"):
        cap = result.resolved[name].frame.cap_height
        joins = []
        for contour in result.outlines[name]:
            joins += shape_quality.joins(list(contour), True, cap)
        shipped[name] = shape_quality.curvature_step(joins)["step_mean"]
        snapshot(f"{name}: shipped curvature step mean",
                 round(shipped[name], 3), tol=0.01)
    # and the walk that produced them is still the unconditional halving one
    source = (Path(__file__).resolve().parents[1] / "src" / "phene_type" / "render"
              / "geom.py").read_text()
    assert "_fit_recursive" in source and "_longest_span" not in source, (
        "the longest-span fit is in the tree; if it was landed, this test's "
        "record of why it was refused has to be re-read first")


def test_the_question_tail_refusal_is_closed(built):
    """Item 3: the terminal-tangent construct, designed, prototyped, refused,
    then CLOSED.

    The request: "I can see there is a slight inflection, but it would be
    closer to a typical question mark if the inflection happened farther down,
    and the very bottom (tail?) of the hook were tangent to vertical.  Curved
    throughout all that though."

    Both halves have landed rows -- `question_tail_steepest_v_over_tail` and
    `question_tail_foot_slope_deg` -- and the refusal's three obstructions
    were each removed in the order it named them:

    * the language gap: `Node` now carries `tangent:`, and `tail.foot` states
      `tangent: vertical`;
    * the missing row: `question_tail_lower_h_over_ink_width` /
      `question_tail_lower_v_over_cap_height` are the tail's own centre at a
      PRE-REGISTERED 0.25 of its band, over the same population
      (`tools/measure_question_tail.py`), so the waypoint stands on a landed
      measurement and not on a target;
    * the budget: raised to 45, recorded on `BUDGET_PER_ALTERNATE`.

    A fourth obstruction was found by building it and needed its own row: the
    constructor gives an interior waypoint the Catmull-Rom tangent
    `p[i+1] - p[i-1]`, which cannot express a lean MAXIMUM, so the waist's own
    tangent had to be measured (`question_tail_steepest_direction_deg`) and
    authored.

    This test pins the CLOSURE in the domain the refusal was measured in: the
    two readings are snapshots, and the assertions are that both sit where the
    population puts them.
    """
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import measure_owner_round as owner_round
    import measure_punctuation as punctuation

    result = built["neutral-grotesque"]
    glyph = punctuation._OurGlyph(result.outlines["question"])
    rows = owner_round.probe_question(
        glyph, result.resolved["question"].frame.cap_height)
    snapshot("question tail foot slope deg",
             round(rows["question_tail_foot_slope_deg"], 4), tol=0.01)
    snapshot("question tail steepest v over tail",
             round(rows["question_tail_steepest_v_over_tail"], 4), tol=1e-3)
    # and both are INSIDE where the population puts them: the foot is
    # plumb within the band most faces sit in, and the lean peaks
    # mid-band within a twentieth of the population's own mean.
    assert abs(rows["question_tail_foot_slope_deg"]) < 10.0
    assert abs(rows["question_tail_steepest_v_over_tail"]
               - POPULATION["question_tail_steepest_v_over_tail"]["mean"]) < 0.05
