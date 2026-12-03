"""The four filed language gaps, and the fifth designed in §9.

Four constructs were designed and built, and a fifth design (§9) appended
with its own adversarial review.  This file holds the falsification tests
those designs demand, written the way this suite writes them: each claim tied
to the specific number or the specific rule that produced it.

The constructs, one sentence each:

``springs: {at:, from:, by:}``
    how a member ARRIVES at a junction it does not own.  A junction KIND is one
    word for the whole meeting, which is enough at degree 2 and cannot name
    which member continues which at degree 3; this is the member-level half.

``departs: {at:, by:}``
    how a member LEAVES a joint it owns -- the same rotation off a different
    base.  At a joint the members explicitly do NOT continue one another, so
    the base is the cardinal direction the member's own form would take.

``ports: {<port>: {junction: <kind>}}`` (with ``as:``)
    a device port's junction kind is a fact about the CONSUMER's graph, and the
    device instantiates it as if it were a fact about the device.

``identity: <dimension>``
    a warrant that cites the structural layer, admitted only where the
    placement carries no magnitude.

``readings:``
    a sample row's measurements, as data -- sorted ascending and
    unattributed.  A regex over prose cannot tell a measurement from a
    mention.
"""

from __future__ import annotations

import math
import shutil
import textwrap
from pathlib import Path

import pytest

from phene_type.model.errors import ResolveError, SchemaError
from phene_type.model.observations import references
from phene_type.resolver.geometry import direction_deg
from phene_type.resolver.resolve import resolve_with_diagnostics
from phene_type.schema.lint import lint
from phene_type.schema.loader import (
    corpus_root,
    genome_root,
    ledger_path,
    load_corpus,
    load_genome,
)
from phene_type.schema.observed import load_observations
from phene_type.schema.validate import validate, _JUNCTION_DEGREE
from phene_type.schema.validate_constructs import check_v2
from snapshot import snapshot

# `reference-fit` is retired.
SHIPPED = ("humanist", "neutral-grotesque",
           "test-double-storey", "test-single-storey")

#: nine's `arc` today.  The `meets:` line states WHERE ROUND the loop the
#: arc branches and that it leaves ALONG the loop (2026-09-24), so the
#: fixture's splice replaces that block rather than adding one beside it --
#: one member's end, one block.
NINE_PLAIN = """      arc:
        role: bowl
        form: arc
        from: joint
        to: end
        meets: {at: joint, host: loop, tangent: true, around: dof(nine@joint_angle)}
        through:
          - {h: right, v: 'axis(dof(nine@arc_widest))'}
          - {h: axis(dof(arc_bottom)), v: bottom}"""


def _springs(by: str | None = None) -> str:
    """nine's arc, with the tangent statement spliced in.

    ``springs: {at: joint, from: loop, by: <by>}`` is
    ``meets: {at: joint, host: loop, tangent: true}`` plus, for a non-zero
    departure, ``angle: <by>``.  The fixture keeps the old function name
    because what it builds is the same claim.
    """
    angle = "" if by is None else f", angle: {by}"
    return _meets_block(f"at: joint, host: loop, "
                        f"around: dof(nine@joint_angle), tangent: true{angle}")


#: nine's own `meets:` line.
_NINE_MEETS = ("        meets: {at: joint, host: loop, tangent: true, "
               "around: dof(nine@joint_angle)}\n")


def _no_springs() -> str:
    """nine's arc with the tangent statement taken OUT: the placement alone."""
    return _meets_block("at: joint, host: loop, around: dof(nine@joint_angle)")


def _meets_block(body: str) -> str:
    """nine's arc with its ONE `meets:` block's body replaced by ``body``."""
    return NINE_PLAIN.replace(_NINE_MEETS, f"        meets: {{{body}}}\n")


@pytest.fixture(scope="module")
def corpus():
    return load_corpus()


@pytest.fixture(scope="module")
def genomes():
    return {name: load_genome(genome_root() / f"{name}.yaml") for name in SHIPPED}


def _corpus_copy(tmp_path, *edits, extra: dict[str, str] | None = None):
    root = tmp_path / "corpus"
    if not root.exists():
        shutil.copytree(corpus_root(), root)
    for relative, old, new in edits:
        path = root / relative
        if relative == "observed.yaml" and not path.is_file():
            shutil.copy(ledger_path(), path)
        text = path.read_text()
        assert old in text, f"{old!r} not found in {relative}"
        path.write_text(text.replace(old, new, 1))
    for relative, body in (extra or {}).items():
        (root / relative).write_text(textwrap.dedent(body))
    return root


def _codes(diagnostics) -> set[str]:
    return {d.code for d in diagnostics}


def _resolve(root, genome):
    return resolve_with_diagnostics(load_corpus(root), genome, 7)


def _junction(glyph, node_id):
    return next(j for j in glyph.junctions if j.id == node_id)


def _member(junction, segment_prefix, which_end):
    return next(m for m in junction.members
                if m.segment.endswith(segment_prefix) and m.which_end == which_end)


# ---------------------------------------------------------------------------
# the arrival at a junction the member does not own
# (spelled `meets: {tangent: true}`; `springs:` was the older spelling)
# ---------------------------------------------------------------------------

def test_the_departure_is_exactly_what_the_declaration_says(tmp_path,
                                                                 genomes):
    """`by: tangent` makes the member's tangent the parent's, to 1e-6 degrees.

    Asserted on a fixture, because no shipped description states a tangent
    arrival here: nine and six are REFUSED ON MEASUREMENT, not blocked on
    the construct.
    """
    root = _corpus_copy(tmp_path, ("digits/nine.yaml", NINE_PLAIN, _springs()))
    for name, genome in genomes.items():
        glyph = _resolve(root, genome).glyphs["nine"]
        joint = _junction(glyph, "joint")
        loop = _member(joint, "loop#0", "start")
        arc = _member(joint, "arc", "start")
        assert abs(loop.tangent_deg - arc.tangent_deg) < 1e-6, name


def test_the_sense_is_pinned_numerically(tmp_path, genomes):
    """A non-zero departure turns AWAY from the first interior constraint.

    §2.3's prose borrows the arch's "toward"; §2.4's own computed table uses
    the opposite sense, and the table is what the implementation follows (the
    batch record's ambiguity ledger 1 says so out loud).  This test is the pin:
    a refactor cannot silently flip the rotation.
    """
    import dataclasses

    root = _corpus_copy(tmp_path,
                        ("digits/nine.yaml", NINE_PLAIN,
                         _springs("$shoulder.entry_angle")))
    # the shipped `$shoulder.entry_angle` reads zero since 2026-09-28 (the
    # springing quadrant's own axis crossing), and a zero rotation cannot pin
    # a sense: the genome is bent to 18 degrees for the check
    genome = genomes["neutral-grotesque"]
    roles = {role: dict(entries) for role, entries in genome.roles.items()}
    roles["shoulder"]["entry_angle"] = 18
    genome = dataclasses.replace(genome, roles=roles)
    entry = float(genome.roles["shoulder"]["entry_angle"])
    glyph = _resolve(root, genome).glyphs["nine"]
    joint = _junction(glyph, "joint")
    loop = _member(joint, "loop#0", "start").tangent_deg
    arc = _member(joint, "arc", "start").tangent_deg
    # away from the arc's own first waypoint, which lies BELOW-LEFT of the
    # joint, i.e. counter-clockwise from the loop's downward tangent
    assert arc - loop == pytest.approx(entry, abs=1e-6)


def test_by_tangent_is_not_the_same_as_no_springs(tmp_path, genomes):
    """A construct whose presence changes nothing is not running.

    With the tangent statement taken out, nine's arc leaves its loop 88.5723
    degrees off tangent under neutral-grotesque: it heads straight for the
    side extreme it now states as its first waypoint (`nine@arc_widest`,
    2026-11-24), where it read 1.4311 while its first waypoint was its bottom
    (and 2.1405 before the measured bowl exponent and the seed's re-fit to
    2.44 degrees, 2026-09-24; 88.5689 until the arc solver kept natural legs
    that already solve a join), and `tangent: true` closes exactly that and
    nothing else.  The angle
    itself is a consequence of the population: `neutral-grotesque` is
    GENERATED, and the loop's floor is the row-read neutral
    `nine_loop_floor_over_cap_height` (0.394), one end of the very loop this
    joint leaves off tangent.  The structural claim is the one asserted
    below: the shipped nine, which declares the tangent, sits at exactly 0.
    """
    genome = genomes["neutral-grotesque"]
    root = _corpus_copy(tmp_path, ("digits/nine.yaml", NINE_PLAIN, _no_springs()))
    joint = _junction(_resolve(root, genome).glyphs["nine"], "joint")
    before = (_member(joint, "arc", "start").tangent_deg
              - _member(joint, "loop#0", "start").tangent_deg)
    assert before == pytest.approx(88.5723, abs=5e-4)
    shipped = resolve_with_diagnostics(load_corpus(), genome, 7).glyphs["nine"]
    after_joint = _junction(shipped, "joint")
    after = (_member(after_joint, "arc", "start").tangent_deg
             - _member(after_joint, "loop#0", "start").tangent_deg)
    assert abs(after) < 1e-6


@pytest.mark.parametrize("block,code", [
    ("{at: nowhere, host: loop, tangent: true}", "meets-unknown-node"),
    ("{at: end, host: loop, tangent: true}", "meets-on-a-terminal"),
    ("{at: joint, host: nothing, tangent: true}", "meets-unknown-host"),
    ("{at: joint, host: arc, tangent: true}", "meets-host-is-self"),
])
def test_the_static_refusals(tmp_path, block, code):
    """Every row of §2.6 that a corpus edit can reach, by finding code.

    The codes were renamed with the block (``springs-unknown-node`` ->
    ``meets-unknown-node``, and ``-unknown-parent`` -> ``-unknown-host``,
    ``-parent-is-self`` -> ``-host-is-self``, because a meeting has a host and
    only a tangent statement has a parent).  Each still refuses the same case.
    """
    root = _corpus_copy(
        tmp_path, ("digits/nine.yaml", NINE_PLAIN,
                   NINE_PLAIN.replace(_NINE_MEETS,
                                      f"        meets: {block}\n")))
    assert code in _codes(check_v2(load_corpus(root)))


def test_a_departure_by_a_magnitude_and_on_a_line(tmp_path):
    """The refusals that need a different host than nine."""
    # a magnitude and a tunable are refused at PARSE time, by name
    for body, fragment in (("2", "meets-by-a-magnitude"),
                           ("tunable(x)", "meets-by-a-tunable")):
        with pytest.raises(SchemaError) as excinfo:
            _corpus_copy(
                tmp_path / f"m{fragment}", ("digits/nine.yaml", NINE_PLAIN,
                 _meets_block(f"at: joint, host: loop, "
                              f"tangent: true, angle: {body}")))
            load_corpus(tmp_path / f"m{fragment}" / "corpus")
        assert fragment in str(excinfo.value)
    # and a line has no freedom to give: both its endpoints are authored
    root = _corpus_copy(
        tmp_path / "line",
        ("digits/five.yaml",
         "      drop: {role: stem, form: line, from: corner, to: shoulder}",
         "      drop: {role: stem, form: line, from: corner, to: shoulder,\n"
         "             meets: {at: shoulder, host: bowl, tangent: true}}"))
    assert "meets-tangent-not-a-curve" in _codes(check_v2(load_corpus(root)))


def test_the_tee_refusal_is_keyed_on_the_kind(corpus):
    """A tangent arrival is forbidden on a `tee`, by KIND.

    A tee asserts an abutment: the members stop against one another rather
    than continue, so a departure there takes back a claim the description has
    already made.  Asserted against the rule's own source rather than a
    fixture, so the kind cannot drift apart from the message that names it.

    **The confluence half of this test retired with the kind.**  It read: "a
    confluence hands the meeting to the renderer
    ($junction.confluence); a departure there takes back a claim the
    description has already delegated."  There is no `confluence` kind and no
    `$junction.confluence`, so there is nothing delegated -- every member of
    every meeting states its own seat.  The absence is asserted in
    `tests/test_tail_departures.py`, which is where the narrowing that preceded
    the retirement lives.
    """
    import inspect
    from phene_type.schema import validate_constructs
    source = inspect.getsource(validate_constructs._check_meets)
    assert 'node.junction == "tee"' in source
    assert "-on-a-tee" in source
    assert "-on-a-terminal" in source


def test_the_degree_gate_is_untouched(tmp_path, corpus):
    """RENDER-FEEDBACK's pin keeps passing: nine's `joint` is still degree 3.

    The taxonomy was not wrong -- it was answering a different question -- and
    `springs:` routes around it rather than weakening it -- unlike a pin
    whose blocker is actually removed, which retires.
    """
    assert _JUNCTION_DEGREE == {"tangent": 2, "joint": 2, "apex": 2,
                                "vertex": 2, "branch": 3, "tee": 3, "cross": 4}
    root = _corpus_copy(tmp_path,
                        ("digits/nine.yaml", "joint: {junction: branch}",
                         "joint: {junction: tangent}"))
    assert "degree-mismatch" in _codes(validate(load_corpus(root)))


def test_two_members_springing_from_each_other_is_a_cycle(tmp_path):
    """`tangent(a,n) -> geometry(a) -> tangent(b,n) -> geometry(b)`."""
    text = (corpus_root() / "digits" / "three.yaml").read_text()
    assert "waist" in text
    root = _corpus_copy(tmp_path)
    path = root / "digits" / "three.yaml"
    body = path.read_text()
    body = body.replace("      upper:\n        role: bowl\n",
                        "      upper:\n        role: bowl\n"
                        "        meets: {at: waist, host: lower, tangent: true}\n", 1)
    body = body.replace("      lower:\n        role: bowl\n",
                        "      lower:\n        role: bowl\n"
                        "        meets: {at: waist, host: upper, tangent: true}\n", 1)
    path.write_text(body)
    assert "meets-tangent-cycle" in _codes(check_v2(load_corpus(root)))


def test_springs_has_exactly_four_shipped_declarers_and_says_which(corpus):
    """Landed unadopted; ADOPTED by exactly four descriptions, each named.

    The construct's claim was never "nobody will ever adopt this": §2.7
    pre-registered a probe to decide the amount, and what it measured is that
    there was nothing left at NINE's joint for the construct to say -- the
    departure is 2.44 degrees, and making it exactly zero moves the OFFICIAL
    turn measure the wrong way (nine 6.12 -> 8.52, six 9.16 -> 9.59).  Refused
    on measurement, and still refused: nine declares nothing, which is the
    half of this test that was ever about the construct's worth.

    The first adopter is y's tail, on the observation that it is "part of
    its identity that
    the tail be more associated with the right side of the 'v' or 'u' shape (in
    terms of being an extension of it)".  Over the 72-face bound population the
    y's right outer edge turns by at most 1.418 degrees through the crotch and
    the tail's centre never runs right of the leg's carrier; ours read 22.775
    and +0.0342.  So the count is 1 and the test says WHICH -- a census that
    only ever counts to zero stops being a census the day something adopts.
    """
    #
    # The second adopter is the ampersand's upper loop, leaving the pinch
    # along the diagonal's own tangent.  Cut there instead, the sheet
    # showed a corner where the letter has none -- measured, the tangent broke
    # by 41.9 degrees -- and the declaration is what makes the diagonal run on
    # into the loop as one stroke.
    #
    # The third and fourth are the six's and the nine's arc, on the loop each
    # leaves -- the joint this construct was written for and refused at on
    # measurement, twice.  What changed is the measurement: the "official turn
    # measure" it was refused against read the scan's row phase and a rail the
    # renderer fitted across a knot, not the join (2026-09-24), and read
    # phase-robustly the population's outer edge through that join is one
    # curve (1.65 degrees at the median, 2.9 at the worst of 72 faces).  With
    # the renderer seating the arc on its loop and the measured bowl exponent
    # applied, the arc placed by `around:` alone met the loop at 6 degrees
    # (six 7.57 on that reading); leaving along the loop's tangent -- what the
    # two descriptions' own first line always said, "joining it tangentially"
    # -- six reads 3.22 and nine 2.49, 2.04 and 1.96 before the integer grid.
    # Four adopters, each named, each with the reading that put it here.
    assert lint(corpus).meets_tangent == 4
    declared = {(letter.letter, alternate.name, edge.id)
                for letter in corpus.characters.values()
                for alternate in letter.alternates.values()
                for edge in alternate.edges.values()
                for block in edge.meets if block.tangent}
    assert declared == {("y", "plain", "tail"), ("ampersand", "plain", "loop.left"),
                        ("six", "plain", "arc"), ("nine", "plain", "arc")}
    # nine's arc states WHERE ROUND the loop it branches (a placement) and
    # that it leaves along the loop (the tangent); it states no departure
    # angle, which is the half the construct's amount question was about.
    for alternate in corpus.characters["nine"].alternates.values():
        for edge in alternate.edges.values():
            for block in edge.meets:
                assert block.tangent and block.angle is None, edge.id


def test_the_prose_says_what_springs_means(tmp_path):
    """F1's round-trip honesty: a statement the prose omits is a lie by silence."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import describe as describe_tool

    spoken = "\n".join(describe_tool.say_meets(
        {"at": "joint", "host": "loop", "tangent": True},
        describe_tool.Marks(), "nine/arc"))
    assert "springs from *loop*" in spoken
    assert "along its own line" in spoken
    assert "junction *joint*" in spoken


# ---------------------------------------------------------------------------
# the departure from a joint (§9)
# (spelled `meets: {angle:}`; `departs:` was the older spelling)
# ---------------------------------------------------------------------------

def test_five_declares_its_joint_departure(corpus):
    """The adopted statement, read off the shipped corpus."""
    edge = corpus.characters["five"].alternates["plain"].edges["bowl"]
    assert edge.sole_meets is not None and not edge.sole_meets.tangent
    assert edge.sole_meets.at == "shoulder"
    assert edge.sole_meets.angle == "$bowl.joint_departure"
    assert lint(corpus).meets_angle == 1


def test_the_departure_is_executed_and_leaves_the_joint_rising(genomes):
    """The bowl's start tangent is turned off its cardinal by the registry angle.

    An arc's endpoint is otherwise always its own extreme -- a CARDINAL tangent
    -- which is `construct_arc`'s own docstring and the reason five's bowl left
    its shoulder flat.  Ten degrees off that cardinal is what the corpus now
    states, and this is the assertion that the renderer performs it.
    """
    glyph = resolve_with_diagnostics(load_corpus(), genomes["neutral-grotesque"],
                                     7).glyphs["five"]
    bowl = next(s for s in glyph.segments if s.parent_edge == "bowl")
    first = bowl.centerline[0]
    departure = direction_deg((first[1][0] - first[0][0],
                               first[1][1] - first[0][1]))
    assert departure == pytest.approx(10.0, abs=0.5)


def test_a_departure_is_refused_where_the_meeting_is_not_a_joint(tmp_path):
    """`departs:` states the direction a member leaves a CORNER in.

    A meeting the members continue through is a `springs:`, and one node may
    not carry both readings.  This is the boundary between the two halves of
    one construct, asserted rather than argued.
    """
    root = _corpus_copy(
        tmp_path,
        ("digits/nine.yaml", NINE_PLAIN,
         _meets_block("at: joint, host: loop, "
                      "angle: $bowl.joint_departure")))
    assert "meets-angle-not-a-joint" in _codes(check_v2(load_corpus(root)))


def test_a_departure_is_refused_on_a_form_with_no_cardinal(tmp_path):
    """Only `arc` has the cardinal endpoint a departure turns off."""
    root = _corpus_copy(
        tmp_path,
        ("digits/five.yaml", "      drop: {role: stem, form: line, from: corner, to: shoulder}",
         "      drop: {role: stem, form: line, from: corner, to: shoulder,\n"
         "             meets: {at: shoulder, host: bowl,\n"
         "                     angle: $bowl.joint_departure}}"))
    assert "meets-angle-not-an-arc" in _codes(check_v2(load_corpus(root)))


def test_the_amount_is_a_registry_parameter_and_never_a_digit(corpus):
    """The house owns the angle; the description names it (§9.3, ground rule 5).

    A per-glyph `tunable(...)` is refused for the same reason a tangent
    arrival refuses one: two glyphs drawing the same joint would be free to disagree
    with nothing saying that they do.  Eleven joint sites in ten glyphs joint a
    curved member to a joint, which is the two-letter admission rule met in
    kind.
    """
    entry = corpus.registry.params["bowl"]["joint_departure"]
    assert entry.type == "degrees"
    assert entry.stage == "shape"
    from phene_type.schema.loader import base_params

    assert base_params()["bowl"]["joint_departure"] == 10   # the base
    text = (corpus_root() / "digits" / "five.yaml").read_text()
    assert "angle: $bowl.joint_departure" in text


def test_the_prose_says_what_departs_means(tmp_path):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import describe as describe_tool

    spoken = "\n".join(describe_tool.say_meets(
        {"at": "shoulder", "host": "drop", "angle": "$bowl.joint_departure"},
        describe_tool.Marks(), "five/bowl"))
    assert "leaves the joint *shoulder*" in spoken
    assert "rather than flat along the frame" in spoken


# ---------------------------------------------------------------------------
# ports: and as:
# ---------------------------------------------------------------------------

DEVICES_BLOCK = """
devices:
  dot:
    nodes: [dot.top, dot.foot]
    edges: [dot]
    ports: {foot: dot.foot}
"""

COMMA_AUTHORED = """      dot:
        role: tittle
        form: line
        from: dot.top
        to: dot.foot
"""


def _device_corpus(tmp_path, use_block: str):
    """A corpus where period exports its dot and comma instantiates it."""
    # period SHIPS its `devices:` block -- §7.1 is what wrote it -- so the
    # fixture adds none.  It is the same device with one more port (`top:`,
    # which the comma does not use), and every assertion below is about the
    # port the comma welds.
    edits: list = []
    root = _corpus_copy(tmp_path, *edits)
    text = (root / "lowercase" / "comma.yaml").read_text()
    # Strip the two authored dot nodes and the authored dot edge, and put the
    # use: in their place.  The nodes are addressed by POSITION -- everything
    # between `dot.top:` and `tip:` -- rather than by their exact text: the
    # head carries its own declared dial and the node is several lines long,
    # and a fixture that has to be re-typed whenever a value changes is a
    # fixture that tests the typing.
    start = text.index("      dot.top:")
    end = text.index("      tip:")
    text = text[:start] + text[end:]
    text = text.replace(COMMA_AUTHORED, "")
    text = text.replace("    edges:\n", "    " + use_block + "    edges:\n")
    (root / "lowercase" / "comma.yaml").write_text(text)
    # The semicolon consumes `comma/mark`, whose edge list names the
    # `dot` edge this fixture has just replaced with a device instance -- so
    # the semicolon is dropped from the fixture corpus.  It is not what any
    # assertion here is about, and leaving it would make every one of them fail
    # on a glyph three files away.
    (root / "punctuation" / "semicolon.yaml").unlink(missing_ok=True)
    return root


USE_WITH_PORT = """use:
      - device: period/dot
        weld: {foot: tail}
        share: full
        ports: {foot: {junction: tangent}}
"""
USE_WITHOUT_PORT = """use:
      - device: period/dot
        weld: {foot: tail}
        share: full
"""


def test_the_port_junction_is_load_bearing(tmp_path):
    """The test that proves the construct works is the test that removes it.

    Without `ports:` the instantiated `dot.foot` arrives with junction=None,
    its degree in the consumer is 2 because the tail hangs there, and the
    expansion fails.  There is no override that answers it: `_apply_overrides`
    writes at_h/at_v and nothing else.
    """
    root = _device_corpus(tmp_path / "with", USE_WITH_PORT)
    assert load_corpus(root)                                  # expands cleanly
    root = _device_corpus(tmp_path / "without", USE_WITHOUT_PORT)
    # `orphan-observation` is the fixture's own doing and not the finding under
    # test: stripping comma's authored dot node strips the only consumer of
    # `comma_ink_top_over_x_height`, the head's own dial.  The
    # construct's absence is what this test is about, so the fixture's
    # bookkeeping is excluded by name rather than by loosening the comparison.
    assert _codes(validate(load_corpus(root))) - {"orphan-observation"} == {
        "missing-junction"}


def test_the_gate_is_not_weakened(tmp_path):
    """A wrong kind is still a `degree-mismatch`, through the EXISTING path."""
    root = _device_corpus(
        tmp_path,
        USE_WITH_PORT.replace("junction: tangent", "junction: branch"))
    assert "degree-mismatch" in _codes(validate(load_corpus(root)))


def test_a_junction_on_a_degree_one_port_is_still_refused(tmp_path):
    """`junction-on-terminal`, unchanged, and now reachable through the field."""
    second = (USE_WITH_PORT
              + "      - device: period/dot\n"
                "        weld: {foot: upper.foot}\n"
                "        share: full\n"
                "        ports: {foot: {junction: tangent}}\n"
                "        as: {dot: upper, dot.top: upper.top, dot.foot: upper.foot}\n")
    root = _device_corpus(tmp_path, second)
    assert "junction-on-terminal" in _codes(validate(load_corpus(root)))


def test_a_port_junction_is_not_an_override(tmp_path):
    """§6/B4's deciding argument against extending `Override`, asserted.

    `construction-override-budget` counts overrides as "exception versus
    claim"; a port-junction is not an exception to the device, it is the device
    working.  So the ratio must not move -- as a dict comparison, not as an
    absence of findings.
    """
    root = _device_corpus(tmp_path, USE_WITH_PORT)
    letter = load_corpus(root).characters["comma"]
    use = letter.alternates["plain"].uses[0]
    assert use.ports == {"foot": "tangent"}
    assert dict(use.overrides) == {}


def test_as_renames_the_generated_set(tmp_path):
    """§8.0's counting rule must charge the owner.

    Under `share: full` the device's placements are the owner's and the
    consumer is charged for none of them.  If `as:` renamed the ids and not
    the `generated` set, the consumer would be charged for placements it did
    not author -- a census hole.
    """
    root = _device_corpus(
        tmp_path,
        USE_WITH_PORT.replace(
            "        share: full\n",
            "        share: full\n"
            "        as: {dot: lower, dot.top: lower.top, dot.foot: lower.foot}\n")
        .replace("weld: {foot: tail}", "weld: {foot: tail}")
        .replace("ports: {foot: {junction: tangent}}",
                 "ports: {foot: {junction: tangent}}"))
    text = (root / "lowercase" / "comma.yaml").read_text()
    (root / "lowercase" / "comma.yaml").write_text(
        text.replace("from: dot.foot", "from: lower.foot"))
    alternate = load_corpus(root).characters["comma"].alternates["plain"]
    assert "lower.foot" in alternate.nodes and "dot.foot" not in alternate.nodes
    assert "nodes/lower.foot" in alternate.generated
    assert "nodes/dot.foot" not in alternate.generated
    assert "edges/lower" in alternate.generated


def test_one_device_twice_in_one_alternate(tmp_path):
    """Without `as:` the second instantiation overwrites the first, and says so."""
    twice = (USE_WITH_PORT
             + "      - device: period/dot\n"
               "        weld: {foot: tail}\n"
               "        share: full\n")
    root = _device_corpus(tmp_path / "clash", twice)
    with pytest.raises(SchemaError) as excinfo:
        load_corpus(root)
    assert "would overwrite" in str(excinfo.value)
    renamed = (USE_WITH_PORT
               + "      - device: period/dot\n"
                 "        weld: {foot: upper.foot}\n"
                 "        share: full\n"
                 "        as: {dot: upper, dot.top: upper.top, dot.foot: upper.foot}\n")
    root = _device_corpus(tmp_path / "renamed", renamed)
    alternate = load_corpus(root).characters["comma"].alternates["plain"]
    assert {"dot.top", "dot.foot", "upper.top", "upper.foot"} <= set(alternate.nodes)
    assert {"dot", "upper"} <= set(alternate.edges)


def test_the_owner_is_untouched_by_a_consumers_port_declaration(tmp_path):
    """A device is READ, never edited, by its consumers."""
    root = _device_corpus(tmp_path, USE_WITH_PORT)
    period = load_corpus(root).characters["period"].alternates["plain"]
    assert period.nodes["dot.foot"].junction is None
    assert period.nodes["dot.foot"].terminal is None


def test_a_ports_degree_is_monotone_under_instantiation(corpus):
    """The rule, asserted rather than argued.

    `_expand_uses` instantiates EVERY edge of a device with no filter, so a
    port's degree in a consumer is its degree in the owner plus whatever the
    consumer adds.  That is why `ports:` carries `junction:` only and the
    symmetric `terminal:` form was dropped: it could never fire.
    """
    for name, letter in sorted(corpus.characters.items()):
        for alternate in letter.alternates.values():
            for use in alternate.uses:
                owner = corpus.characters[use.letter]
                device = owner.devices[use.device]
                source = owner.alternates[owner.default]
                for port, node_id in device.ports.items():
                    image = use.rename(node_id)
                    if image not in alternate.nodes:
                        continue        # a stack regenerates its own nodes
                    assert alternate.degree(image) >= source.degree(node_id), \
                        f"{name}/{port}"


def test_the_weld_incidence_check_exists_and_the_corpus_passes_it(corpus, tmp_path):
    """§6/B3: `weld:` was validated for its key and then ignored.

    l's `weld: {host: stem}` was documentation -- if l pointed its stem
    somewhere else the line would still read as before and nothing would fire.
    One static incidence check on data the expander already has.
    """
    assert "weld-not-incident" not in _codes(check_v2(corpus))
    root = _corpus_copy(tmp_path,
                        ("lowercase/l.yaml", "weld: {host: stem}",
                         "weld: {host: top}"))
    assert "weld-not-incident" in _codes(check_v2(load_corpus(root)))


def test_the_prose_says_what_a_port_junction_means(tmp_path):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import describe as describe_tool

    spoken = describe_tool.say_uses(
        [{"device": "period/dot", "share": "full", "weld": {"foot": "tail"},
          "ports": {"foot": {"junction": "tangent"}},
          "as": {"dot": "lower"}}],
        describe_tool.Marks(), "comma")
    text = "\n".join(spoken)
    assert "period/dot" in text
    assert "not a free end but a tangent junction" in text
    assert "*dot* as *lower*" in text


# ---------------------------------------------------------------------------
# identity: a warrant that cites the structural layer
# ---------------------------------------------------------------------------

def test_h_carries_an_identity_citation_and_no_default_tag(corpus):
    """The census column stops carrying a debt that could never be paid.

    `default seeds` means *coarse authored choices the genome may move*, and
    h's ascender is not movable: a genome that moved it would not be drawing
    an h.  The disappearance is ASSERTED rather than observed.
    """
    override = corpus.characters["h"].construction.overrides["stem.top"]
    assert override.identity == "reaches"
    assert override.evidence == ()
    assert override.warranted
    report = lint(corpus)
    # j's `turn` node carried `evidence: {v: default}` beside
    # `seed(j_turn_depth)`, and both went when the probe the seed
    # pre-registered landed FREE.  The column's meaning is unchanged and h's
    # own entry is still the one this test is about; what fell is a debt that
    # got PAID.
    assert report.seeds == 8
    assert report.identity_citations == 1
    body = (corpus_root() / "lowercase" / "h.yaml").read_text()
    assert "stem.top: {v: ascender, identity: reaches}" in body
    assert "stem.top: {v: ascender, evidence: default}" not in body


def test_the_reach_claim_can_fail(tmp_path, genomes):
    """An identity claim that cannot fail is not an identity claim.

    Today identity.yaml cannot be wrong about h's height because it says
    nothing about it.  Now it can.
    """
    root = _corpus_copy(tmp_path,
                        ("identity.yaml", "reaches: [baseline, x_height]}}\nh:",
                         "reaches: [baseline, cap_height]}}\nh:"))
    result = _resolve(root, genomes["neutral-grotesque"])
    assert "identity-reach-unmet" in _codes(result.diagnostics)


def test_the_laundering_door_is_shut(tmp_path):
    """The test the whole design rests on, and it was written first.

    Without rule 3 `identity:` is a channel through which any number could be
    declared identity and stop being counted.
    """
    root = _corpus_copy(
        tmp_path,
        ("lowercase/h.yaml", "stem.top: {v: ascender, identity: reaches}",
         "stem.top: {v: axis(seed(h_stem_top)), identity: reaches}"),
        # Any surviving seed key serves as the insertion point -- the test
        # needs a place in the ledger to put `h_stem_top`, not a particular
        # row -- and `a_bowl_crown_reach` is chosen because it is refused for
        # a reason no ruling can retire (SEED-QUEUE §5.2: the quantity is not
        # separable on a double-storey a).
        ("observed.yaml", "  a_bowl_crown_reach:",
         "  h_stem_top:\n    kind: seed\n    value: 0.95\n"
         "    settles: h_stem_top_over_ascender\n"
         "  a_bowl_crown_reach:"))
    assert "identity-warrant-over-a-magnitude" in _codes(check_v2(load_corpus(root)))


def test_a_metric_outside_the_declared_reach_is_refused(tmp_path):
    root = _corpus_copy(
        tmp_path,
        ("lowercase/h.yaml", "stem.top: {v: ascender, identity: reaches}",
         "stem.top: {v: cap_height, identity: reaches}"))
    assert "identity-not-in-the-reach" in _codes(check_v2(load_corpus(root)))


def test_one_warrant_per_statement(tmp_path):
    with pytest.raises(SchemaError) as excinfo:
        _corpus_copy(
            tmp_path,
            ("lowercase/h.yaml", "stem.top: {v: ascender, identity: reaches}",
             "stem.top: {v: ascender, identity: reaches, evidence: default}"))
        load_corpus(tmp_path / "corpus")
    assert "identity-and-evidence" in str(excinfo.value)


def test_identity_yaml_is_still_number_free(corpus):
    """F13's grep half keeps passing with `reaches:` present.

    Names, not numbers -- satisfied by grammar, exactly as it is for `roles:`.
    """
    from phene_type.schema.purity import identity_numerics

    assert identity_numerics(corpus_root()) == ()
    assert "reaches:" in (corpus_root() / "identity.yaml").read_text()


def test_h_and_n_are_now_distinguishable_in_the_structural_layer(corpus):
    """It failed before this batch, and the reason it failed IS the gap.

    l and I too: the same row for a lowercase l and a capital I, whose whole
    difference is extent.
    """
    n = corpus.identity["n"]["plain"]
    h = corpus.identity["h"]["plain"]
    fields = ("closed", "open", "aperture", "terminals", "inflections", "roles")
    assert all(getattr(n, f) == getattr(h, f) for f in fields)
    assert n.reaches != h.reaches
    assert h.reaches == ("baseline", "ascender")
    assert corpus.identity["l"]["plain"].reaches != corpus.identity["I"]["plain"].reaches


def test_the_prose_says_the_identity_warrant(corpus):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import describe as describe_tool

    text, marks = describe_tool.describe(corpus_root() / "lowercase" / "h.yaml")
    assert "runs to the ascender" in text
    assert "which is what makes it this letter" in text
    assert marks.count == 0


# ---------------------------------------------------------------------------
# the ledger's own rules (the sample range rule is retired with its
# kind; ``ledger-names-a-face`` is what outlived it)
# ---------------------------------------------------------------------------

def _ledger():
    return load_observations(ledger_path())


# The `_SAMPLE_LEDGER` fixture and the six tests that ran §3.1's shape rules
# over it are DELETED with the `sample` kind those rules belonged to: when the
# last sample row is replaced, the kind is deleted.
# `test_the_band_rows_are_marked_and_named` and
# `test_every_wide_spread_row_explains_itself` go the same way: `band:` and
# `sample-spread-unexplained` were the kind's own fields and its own warning.
# What SURVIVES the kind is the gate below.


def test_no_shipped_row_names_a_face(corpus):
    """``ledger-names-a-face``, over the shipped ledger.

    This began as `sample-names-a-face`, over the one kind whose rows were
    measured on the v1 fit set.  That kind is retired and the gate was
    GENERALISED rather than deleted with it: it binds every row of every kind
    now, and it is what keeps the references minimal with the kind that used
    to carry them gone.
    It is a LOAD error, so loading the ledger at all runs it over every row;
    this asserts the coverage as well as the pass.
    """
    ledger = _ledger()
    snapshot("ledger rows", len(ledger.rows))
    for key, row in sorted(ledger.rows.items()):
        refused = row.refused
        for text in (row.record, row.degenerate, row.reason,
                     refused.what if refused else None,
                     refused.row if refused else None):
            for face in references():
                assert face not in (text or ""), key


def test_f_hook_ink_top_is_the_case_the_audit_found(corpus):
    """The one shipped row the design changes the disposition of.

    Value 1.375 against readings [1.391, 1.404] -- 0.016 below the floor, half
    a tolerance outside the measurement it claimed to be.  It passed the old
    check only because "0.013" (an agreement tolerance) and "748" (font units)
    were numerals in its own sentence, giving an admitted interval 747.99 wide.
    """
    ledger = _ledger()
    control = ledger.rows["f_hook_ink_top"]
    assert control.kind == "control"
    # The row does not TYPE 1.375: it
    # `derive:`s its own measurement row, so the ledger holds the population's
    # 1.503, and §7.3's frame cap -- which is what 1.375 always was -- is the
    # binding's `correction:`, computed per house from that house's ascender,
    # overshoot and x-height.  The audit's finding is untouched and is now
    # STRUCTURAL rather than a number: a control sits below what it renders
    # because a frame caps it, and the cap is a genome dial.
    assert control.derive == "row(f_hook_ink_top_over_x_height)"
    assert control.value == 1.503
    # The measurement half is the population row it always pointed at,
    # `kind: neutral` at the 72-face mean.  The audit's finding is unchanged
    # and larger -- the control sits below what it renders, which is why it is
    # a control and not a measurement.
    assert control.aims_at == "f_hook_ink_top_over_x_height"
    measurement = ledger.rows["f_hook_ink_top_over_x_height"]
    assert measurement.kind == "neutral"
    assert measurement.value == 1.503
    # The two are the SAME number in the ledger, and the gap the audit found
    # lives where it belongs -- in each house's own dial.  The
    # three grotesque houses land f's hook at 1.4116 and `humanist` holds
    # 1.375, each stated in its genome with the row and the reason.
    assert control.value == measurement.value
    # and the description now cites it in the form its kind requires
    assert "ink(dof(hook_ink_top))" in \
        (corpus_root() / "lowercase" / "f.yaml").read_text()


def test_the_census_moved_exactly_as_the_audit_predicted(corpus):
    """The audit predicted the census, and these are its columns.

    The census's `sample` column was asserted here too, at 0; it is gone with
    the kind.
    """
    report = lint(corpus)
    snapshot("ledger rows", report.ledger_rows)
    # a control is an authored value rendering a measured fact, each one a
    # DOMAIN correction its own citation site needs (§9.2 item 3)
    snapshot("ledger control rows", report.controls)
    # the unmeasured column may only FALL: a seed closes when a row states its
    # quantity (rule 7), which is why the seeds refused ON SPREAD could close
    # on the rows that measured them.  What does not close names its reason --
    # the GRAMMAR (`z_top_corner_inboard`: z is point-symmetric), a FRAME
    # (`y_tail_terminal_depth`: descender row, x-height node), the POPULATION
    # GATE (`r_arm_height`); a MALFORMED GLYPH (`nine_terminal_height`) stood
    # here until it closed with the six's end height on 2026-11-23.
    #
    # the column has another exit: a seed only a `disabled: true`
    # alternate reads is PARKED, not closed.  Its row, its kind and its
    # provenance all stay; what leaves is the DEBT, because a form no face in
    # the reference population draws cannot be measured at all.  Three rows
    # left that way (the pronged four's prong top, the crossed seven's two
    # crossbar coordinates) and `seed` did not move with them.  A third
    # exit: four of the ten crossing seeds were the SECOND number of a pair
    # stating one degree of freedom, and left with the `near:` construct.
    snapshot("unmeasured rows", report.unmeasured)
    snapshot("disabled alternates", report.disabled_alternates)
    snapshot("parked rows", report.parked_rows)
    snapshot("ledger seed rows",
             sum(1 for row in corpus.observations.rows.values()
                 if row.kind == "seed"))


def test_the_gates_alphabet_is_the_manifests_and_not_a_chosen_few(corpus):
    """A face is named ONCE, in the manifest, and the gate reads it there.

    A hard-coded triple here would be the last place in the ledger's
    vocabulary where three faces held a standing their own names gave them.
    No face has that standing, and what stands instead is the
    property that made the triple wrong in the first place: the gate's
    alphabet is every name every POPULATION face answers to, read from the
    manifest, so a row is refused for naming any face at all rather than one
    of a chosen few.
    """
    from phene_type.model.population import COLLISIONS, manifest

    entries = manifest()
    assert entries, "no population manifest installed"
    alphabet = set(references())

    # not a hand-picked handful, and not a hard-coded anything: every
    # manifest key and every family, straight out of the file.
    assert len(entries) > 3
    assert set(entries) - COLLISIONS <= alphabet
    families = {str(entry["family"]) for entry in entries.values()
                if entry.get("family")}
    assert families - COLLISIONS <= alphabet
    # and nothing else -- the alphabet is the manifest's, not a superset a
    # test could quietly widen: its keys, families, the names in a family's
    # parentheses, and its files' names with and without the extension.
    import re
    from pathlib import Path

    spelled = set(entries) | families | {
        str(entry["drop_in_name"]) for entry in entries.values()
        if entry.get("drop_in_name")}
    spelled |= {alias.strip() for family in families
                for alias in re.findall(r"\(([^)]*)\)", family)}
    for entry in entries.values():
        for field in ("file", "drop_in_file"):
            if entry.get(field):
                name = Path(str(entry[field])).name
                spelled |= {name, Path(name).stem}
    assert alphabet <= spelled
    # the one token this project already used for something else is out, or
    # the gate would fire on the resolver's own primitive.
    assert not (alphabet & COLLISIONS)
