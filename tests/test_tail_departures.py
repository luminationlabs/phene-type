"""Four recorded observations, as rows and as falsification tests.

Four rows, measured over the 72-face bound population before anything moved,
and the falsification tests one language change and three geometry moves
demand.  Each claim is tied to the number that produced it, the way this
suite writes them.

The language change, in one sentence: ``springs:`` at a ``confluence`` was
refused outright, and that refusal was narrowed to confluences of degree 2
(and to ``departs:`` at any) because what §5.1 delegates is which member
WELDS to which -- a question naming one parent among three does not answer.

**The narrowing is closed by the removal of what it narrowed.**
``confluence`` is not a junction kind any more and ``$junction.confluence`` is
not a parameter: every member of every meeting states its own seat
(``meets: seat:``), so there is no delegation for a corpus statement to take
back and both refusals -- the narrowed one and the whole one -- are gone. y's
claim is untouched and is asserted below in the grammar that replaced
``springs:``; the refusal tests are the record of what the rule was and the
assertion that it no longer exists.
"""

from __future__ import annotations

import json
import math
import shutil
from pathlib import Path

import pytest

from phene_type.resolver.geometry import direction_deg
from phene_type.resolver.resolve import resolve_with_diagnostics
from phene_type.schema.loader import (
    corpus_root,
    genome_root,
    load_corpus,
    load_genome,
)
from phene_type.schema.validate_constructs import check_v2
from snapshot import snapshot

# `reference-fit` retired.
SHIPPED = ("humanist", "neutral-grotesque",
           "test-double-storey", "test-single-storey")

#: The landed rows, and the population fact each states.  Read from the bound
#: artifact rather than restated, so a re-run that moved a number fails here
#: instead of drifting silently.
LANDED = (
    "comma_left_edge_second_riser_over_ink_width",
    "question_tail_foot_slope_deg",
    "question_tail_steepest_v_over_tail",
    "y_right_edge_turn_max_deg",
    "y_right_edge_turn_rms_deg",
    "y_tail_carrier_offset_max_over_ink_width",
    "y_tail_terminal_off_leg_over_ink_width",
)


@pytest.fixture(scope="module")
def corpus():
    return load_corpus()


@pytest.fixture(scope="module")
def genomes():
    return {name: load_genome(genome_root() / f"{name}.yaml")
            for name in SHIPPED}


@pytest.fixture(scope="module")
def rows():
    path = Path("refdata/wide/verdicts.json")
    return {r["measure"]: r for r in json.loads(path.read_text())}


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


# ---------------------------------------------------------------------------
# the measurement: every landed row is in the bound artifact
# ---------------------------------------------------------------------------

def test_every_landed_row_is_bound(rows):
    """The seven rows exist, over the 72-face population, in one batch."""
    for measure in LANDED:
        row = rows[measure]
        assert row["n"] == 72, measure
        assert row["batch"] == "owner-round" and row["corpus"] == "wide2"


def test_the_comma_row_is_invariant_at_zero(rows):
    """Row 1 as a population fact: no comma has a second riser.

    A comma's left ink edge steps right at most ONCE -- where the head's wide
    dot gives way to the narrower tail -- and many faces draw a wedge with no
    step at all.  The row is the SECOND-largest riser, so it reads exactly 0
    on every face, which is why it lands INVARIANT with min == max == 0.
    """
    row = rows["comma_left_edge_second_riser_over_ink_width"]
    assert row["verdict"] == "INVARIANT"
    assert row["min"] == 0.0 and row["max"] == 0.0


def test_the_question_rows_say_the_tail_ends_plumb_and_turns(rows):
    """Row 2 as two population facts.

    `question_tail_foot_slope_deg` is the tail's direction where it ends: the
    population's mean is within a couple of degrees of vertical and no face
    reaches 40.  `question_tail_steepest_v_over_tail` puts the hardest lean
    mid-band on average -- an interior maximum, which is a path that turned
    one way and then the other.
    """
    foot = rows["question_tail_foot_slope_deg"]
    assert abs(foot["mean"]) < 2.0
    assert max(abs(foot["min"]), abs(foot["max"])) < 40.0
    snapshot("question tail foot slope population mean",
             round(foot["mean"], 4), tol=1e-3)
    steep = rows["question_tail_steepest_v_over_tail"]
    assert 0.35 < steep["mean"] < 0.75
    snapshot("question tail steepest v population mean",
             round(steep["mean"], 4), tol=1e-3)


def test_the_y_rows_say_the_tail_continues_the_leg(rows):
    """Row 3 as two population facts, and they are not close.

    The right outer edge -- the one edge of a y the arm never reaches -- turns
    by under a degree and a half through the crotch on any face of the
    population.  And the tail's own centre against the leg's carrier continued
    past the crotch is NEGATIVE at the mean: the tail is on the leg's line and
    then peels LEFT off it.
    """
    turn = rows["y_right_edge_turn_max_deg"]
    assert turn["max"] < 1.5 and turn["mean"] < 0.3
    snapshot("y right edge turn max", round(turn["max"], 4), tol=1e-3)
    offset = rows["y_tail_carrier_offset_max_over_ink_width"]
    assert offset["mean"] < 0.0 and offset["max"] < 0.01
    snapshot("y tail carrier offset mean", round(offset["mean"], 4),
             tol=1e-3)


# ---------------------------------------------------------------------------
# the language change: springs: at a confluence of three, and only of three
# ---------------------------------------------------------------------------

def test_the_tails_arrival_is_admitted_at_ys_crotch(corpus):
    """y's crotch is a degree-3 meeting and the shipped corpus springs at it.

    This is the whole extension, asserted on the shipped description rather
    than on a fixture.  The sentence was rewritten and the claim kept:
    `springs: {at: crotch, from: up, by: tangent}` is
    `meets: {at: crotch, host: up, tangent: true}`, the node is `branch`
    rather than `confluence`, and `check_v2` is silent about it.
    """
    y = corpus.characters["y"].alternates["plain"]
    assert y.nodes["crotch"].junction == "branch"
    assert y.degree("crotch") == 3
    meets = y.edges["tail"].sole_meets
    assert meets is not None and meets.tangent and meets.angle is None
    assert (meets.at, meets.host_edge) == ("crotch", "up")
    assert meets.seat == "axis"
    codes = _codes(check_v2(corpus))
    assert not any(code.startswith("meets-") for code in codes)


def test_the_two_member_refusal_is_gone_with_the_kind_it_was_keyed_on():
    """The narrowed refusal retired with the thing it narrowed.

    What the rule was: at degree 2 there is no third member for the statement
    to be silent about, so an arrival IS the whole meeting -- exactly the
    decision §5.1 delegated to `$junction.confluence`, and
    `springs-on-a-confluence` fired.  Both halves of that ground are gone:
    `confluence` is not a kind and `$junction.confluence` is not a parameter,
    so no meeting is delegated and no statement about one takes anything back.

    Asserted against the rule's own source, the way this file's sibling below
    is: the code is not there, and neither is the enumeration it was keyed on.
    Anything that wants the refusal back has to write a new ground for it,
    which is the point of testing the absence rather than deleting the test.
    """
    import inspect

    from phene_type.schema import loader, validate_constructs

    source = inspect.getsource(validate_constructs._check_meets)
    # the docstring RECORDS the retirement, so read the body
    body = source.split('"""', 2)[-1]
    assert "confluence" not in body
    assert "confluence" not in loader.JUNCTION_KINDS
    assert not any(code in body for code in
                   ("springs-on-a-confluence", "departs-on-a-confluence",
                    "roots-at-a-confluence", "springs-and-departs"))


def test_departs_keeps_its_own_ground_and_it_is_the_corner(corpus):
    """`departs:`'s surviving rule: an angle off a cardinal needs a JOINT.

    The two fields were refused at a confluence for different reasons and the
    source had to keep saying so.  One of those reasons -- "a confluence is
    not a corner at any degree" -- is subsumed: `angle:` (which is what
    `departs:` became) is refused at every kind that is not a `joint`, which
    covers a `branch` and covered a `confluence`.  The rule is narrower in
    words and identical in reach, and it is still keyed on the KIND.
    """
    import inspect

    from phene_type.schema import validate_constructs

    source = inspect.getsource(validate_constructs._check_meets)
    assert 'node.junction != "joint"' in source
    assert "meets-angle-not-a-joint" in source
    assert 'node.junction == "tee"' in source
    # and the one shipped declarer is still five's bowl, at a joint
    five = corpus.characters["five"].alternates["plain"]
    meets = five.edges["bowl"].sole_meets
    assert meets.angle == "$bowl.joint_departure" and not meets.tangent
    assert five.nodes[meets.at].junction == "joint"


def test_the_tail_leaves_along_the_leg_in_every_shipped_genome(genomes, corpus):
    """`by: tangent` is zero departure, and it is genome-independent.

    The claim is structural, so it must hold on every genome: the tail's start
    direction and the leg's direction at the crotch agree to within a degree,
    whatever the crotch and the x-line are in that genome.  A frozen `angle:`
    could not do this -- the same argument `along()` carries for the straight
    tail two alternates down.
    """
    for name, genome in genomes.items():
        glyph = resolve_with_diagnostics(corpus, genome, 7).glyphs["y"]
        tail = next(s for s in glyph.segments if s.parent_edge == "tail")
        leg = next(s for s in glyph.segments if s.parent_edge == "up")
        crotch = next(j for j in glyph.junctions if j.id == "crotch")
        tail_member = next(m for m in crotch.members
                           if m.segment == tail.id)
        leg_member = next(m for m in crotch.members if m.segment == leg.id)
        # both members are reported OUTGOING from the node, so a tail that
        # CONTINUES the leg leaves the way the leg arrives: 180 degrees apart.
        delta = abs((tail_member.tangent_deg - leg_member.tangent_deg) % 360.0)
        assert abs(delta - 180.0) < 1.0, (name, delta)


def test_the_identity_row_still_holds(corpus):
    """The move is a TANGENT, not a topology change: y's row is untouched.

    roles, terminals, counters and inflections are all what they were -- which
    is why the identity claim needed a construct at all.  identity.yaml counts
    and names; it has no dimension for "this member continues that one",
    and that gap is recorded in its own commentary rather than closed here.
    """
    row = corpus.identity["y"]["plain"]
    assert sorted(row.roles) == ["arm", "leg", "tail"]
    assert (row.terminals, row.inflections) == (3, 0)
    assert (row.closed, row.open, row.aperture) == (0, 1, 0)
