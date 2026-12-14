"""The two recorded expressibility gaps, closed.

Two constructs close them, and this file holds the falsification tests their
design demands, written the way this suite writes them: each claim tied to the
specific number or the specific rule that produced it, so a change that breaks
it turns a test red rather than quietly shipping.

The two constructs, in one sentence each:

``offset(<value>, toward: <token>)``
    a quantity on the axis a symmetry reflects, declared as the DISPLACEMENT
    from that axis rather than as a coordinate.  The image is the same
    declaration with the side token flipped -- a name map, like ``on()``'s -- so
    §4.2's declaration transform never needs the arithmetic it does not have,
    and w's two vertices stay one DOF with two images.

``along(<edge>)``
    an endpoint on the CARRIER of its own line edge.  ``carrier(e)`` is a
    distinct dependency-graph vertex from ``geometry(e)``, depending on e's
    fixed points other than the solving node, which is what makes the
    derivation acyclic where ``on(e)`` from an endpoint is a cycle.
"""

from __future__ import annotations

import dataclasses
import hashlib
import math
import shutil
import textwrap
from pathlib import Path

import pytest

from conftest import requires_wide_artifact
from phene_type.build.driver import build
from phene_type.model.description import TunableSetting
from phene_type.model.errors import ResolveError, SchemaError
from phene_type.model.placement import parse_placement
from phene_type.model.placement_constructs import Along, Offset, Tunable
from phene_type.resolver import derive
from phene_type.resolver.dump import canonical_json
from phene_type.resolver.resolve import resolve_with_diagnostics
from phene_type.schema.envelopes import declarations
from phene_type.schema.evidence_check import load_wide
from phene_type.schema.lint import lint
from phene_type.schema.loader import (
    corpus_root,
    genome_root,
    ledger_path,
    load_corpus,
    load_genome,
    load_letter,
)
from phene_type.schema.validate_constructs import check_v2, walk_placements

# `reference-fit` is retired and is not shipped.
SHIPPED = ("humanist", "neutral-grotesque",
           "test-double-storey", "test-single-storey")
#: The delta sweep.  Deliberately wider than any shipped
#: genome uses: the reflection identity is a property of the construct, not of
#: the values the corpus happens to carry.
DELTAS = (-0.20, -0.05, 0.0, +0.05, +0.20)


@pytest.fixture(scope="module")
def corpus():
    return load_corpus()


@pytest.fixture(scope="module")
def genomes():
    return {name: load_genome(genome_root() / f"{name}.yaml") for name in SHIPPED}


@pytest.fixture(scope="module")
def wide():
    return load_wide()


def _with_spread(genome, delta, wide):
    """``genome`` with w's vertex spread moved by ``delta``, marked honestly."""
    if delta == 0.0:
        return genome
    row = wide.rows["w_vertex_spread_over_ink_width"]
    # `w_vertex_spread_over_ink_width` is ROW-READ, so the envelope check
    # has to add the delta to the neutral the row actually carries (0.207) or
    # it marks the wrong deltas beyond-observed.
    beyond = not (row["min"] - 1e-9 <= 0.207 + delta <= row["max"] + 1e-9)
    setting = TunableSetting(
        delta=delta, beyond_observed=beyond,
        source=(f"beyond-observed({delta:+g})" if beyond else f"{delta:+g}"))
    return dataclasses.replace(genome, tunables={"vertex_spread": setting})


def _placed(glyph):
    out = {node.id: node.position for node in glyph.junctions}
    out.update({node.id: node.position for node in glyph.terminals})
    return out


HEADER = """\
letter: b
codepoint: 0x62
frame: {vertical: x}
width: dof(b@width)
default: plain
alternates:
  plain:
"""


def _letter(body: str, tmp_path: Path, header: str = HEADER):
    path = tmp_path / "letter.yaml"
    path.write_text(header + textwrap.indent(textwrap.dedent(body), " " * 4))
    return load_letter(path)


def _codes(diagnostics) -> set[str]:
    return {d.code for d in diagnostics}


def _corpus_copy(tmp_path, *edits):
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
# The reflection identity, which is the property the construct exists
#         to guarantee
# ---------------------------------------------------------------------------

def test_the_reflection_identity_holds_over_every_genome_and_delta(
        corpus, genomes, wide):
    """``p + p' = 2c``, exactly, for every ``offset()`` on a reflected axis.

    This is the whole argument for declaring a displacement rather than a
    coordinate.  Under the coordinate reading the identity would hold too --
    but only because the author wrote two numbers that happen to sum right, and
    only until someone edits one of them.  Here it holds BY CONSTRUCTION: there
    is one declaration and the generator names its image rather than computing
    it, so there is no second number to drift.

    Components an ``overrides:`` entry re-places are exempt BY NAME (A3) and
    the corpus declares none, which this asserts rather than assumes -- a test
    that excuses its own failures is not a test.
    """
    alternate = corpus.characters["w"].alternates["plain"]
    assert alternate.symmetry is not None
    overridden = {o.target for o in alternate.symmetry.overrides}
    assert overridden == set(), \
        "an overrides: entry would need naming in the exemption list below"
    pairs = [(source, image)
             for image, source in alternate.symmetry.generates.items()
             if getattr(alternate.nodes[source], "at_h").kind == "offset"]
    assert pairs == [("v1", "v2")]

    for name, genome in sorted(genomes.items()):
        for delta in DELTAS:
            glyph = resolve_with_diagnostics(
                corpus, _with_spread(genome, delta, wide), 7).glyphs["w"]
            placed = _placed(glyph)
            centre = 0.5 * (glyph.frame.body_left + glyph.frame.body_right)
            for source, image in pairs:
                total = placed[source][0] + placed[image][0]
                assert total == pytest.approx(2.0 * centre, abs=1e-9), \
                    f"{name} delta={delta}: {source}+{image} = {total}"


# ---------------------------------------------------------------------------
# The SENSE of the dial, pinned numerically
# ---------------------------------------------------------------------------

#: The vertex-spread table, recomputed by the resolver.  Font units, seed 7.
#: These are the numbers that tell the three readings of "w's vertex spread"
#: apart: all three agree at the neutral and disagree everywhere else, and
#: this table is the half-spread reading.
#
# Re-read from the resolver, never re-derived by hand: both halves of the
# table come from the population -- the neutral the delta=0.00 rows read
# (`w_vertex_spread_over_ink_width` is ROW-READ) and the frame every column is
# measured in (the genomes are GENERATED).
F14B = {
    ("neutral-grotesque", 0.00): (205.2465, 495.2535, 290.0070),
    ("neutral-grotesque", +0.05): (170.2215, 530.2785, 360.0570),
    ("neutral-grotesque", -0.05): (240.2715, 460.2285, 219.9570),
    ("humanist", 0.00): (215.5601, 520.1399, 304.5798),
    ("humanist", +0.05): (178.7751, 556.9249, 378.1498),
    ("humanist", -0.05): (252.3451, 483.3549, 231.0098),
    # `reference-fit` is retired, so it is not among the shipped genomes
    # this table covers.
}


def test_the_dial_widens_when_it_is_turned_up(corpus, genomes, wide):
    """A dial named ``vertex_spread`` that NARROWS when turned up is not a bug
    in the arithmetic; it is the honest consequence of declaring a coordinate
    and calling it a spread -- and which way it went would be decided by which
    half of the letter happened to be authored first.

    This is the test that would catch one candidate reading shipped under
    another's name, so it asserts the numbers and not the inequality.
    """
    for (name, delta), (want_v1, want_v2, want_gap) in sorted(F14B.items()):
        glyph = resolve_with_diagnostics(
            corpus, _with_spread(genomes[name], delta, wide), 7).glyphs["w"]
        placed = _placed(glyph)
        v1, v2 = placed["v1"][0], placed["v2"][0]
        assert (v1, v2) == pytest.approx((want_v1, want_v2), abs=1e-9), (name, delta)
        assert v2 - v1 == pytest.approx(want_gap, abs=1e-9), (name, delta)


# ---------------------------------------------------------------------------
# The two resolve-time rules, which are the construct earning its keep
# ---------------------------------------------------------------------------

def test_the_crossing_and_frame_rules_are_two_rules_and_both_fire(
        corpus, genomes, wide):
    """A4: only the displacement form can see the crossing.

    Under the coordinate reading, ``delta = -0.30`` gives v1 0.550 and v2 0.450
    -- two perfectly legal coordinates, in the frame, on the grid -- and the w
    that comes out has its arms crossed and its two open counters interchanged
    with every gate passing.  Here it is a named error.

    They are two rules and not one: the crossing rule bounds WHICH SIDE of the
    axis the element sits on, the frame rule bounds WHERE it may sit.  For a
    symmetry whose axis is not the ink centre they part company, and a single
    "is it in range" check would report the wrong one.
    """
    genome = genomes["neutral-grotesque"]
    with pytest.raises(ResolveError, match="offset-crosses-axis"):
        resolve_with_diagnostics(corpus, _with_spread(genome, -0.30, wide), 7)
    with pytest.raises(ResolveError, match="offset-leaves-frame"):
        resolve_with_diagnostics(corpus, _with_spread(genome, +0.30, wide), 7)
    # ...and the whole legal interval between them resolves, including both
    # degenerate boundaries: at -neutral the vertices coincide on the axis, at
    # (0.5 - neutral) they sit on the ink edges and the outer arms go plumb.
    #
    # The boundary deltas are a function of the neutral, which the row
    # supplies (`w_vertex_spread_over_ink_width` is ROW-READ at 0.207), so the
    # degenerate points are -0.207 and +0.293 and the -0.30/+0.30 above lie
    # outside the legal interval on both sides.  The sum at either boundary is
    # the frame's own width, which the generated genome takes from the
    # population.
    for delta in (-0.207, +0.293):
        placed = _placed(resolve_with_diagnostics(
            corpus, _with_spread(genome, delta, wide), 7).glyphs["w"])
        assert placed["v1"][0] + placed["v2"][0] == pytest.approx(700.5, abs=1e-9)


# ---------------------------------------------------------------------------
# The static and parse refusals
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text, message", [
    ("offset(tunable(spread, 0.25), toward: centre)", "offset-toward-centre"),
    ("offset(tunable(spread, 0.25), toward: top)", "offset-toward-wrong-axis"),
    ("offset(tunable(spread, 0.25), toward: middle)", "offset-toward-wrong-axis"),
    ("offset(offset(tunable(spread, 0.25), toward: left), toward: left)",
     "offset-nested"),
    ("offset(0.25, toward: left)", "offset-value-not-a-reference"),
    ("offset($shoulder.spring, toward: left)", "offset-value-not-a-reference"),
    ("offset(centre, toward: left)", "offset-value-not-a-reference"),
    ("offset(tunable(spread, 0.25))", "must state 'toward:'"),
])
def test_the_parse_refusals(text, message):
    """Four of the ten failure modes are decidable from the text alone.

    ``offset($role.param, ...)`` is the one worth naming: a genome-settable
    registry quantity inside a reflected value is exactly the smuggling B1
    closed for ``about:``.  The displacement may be style -- it just has to say
    so as a tunable, where the census can see it.
    """
    with pytest.raises(SchemaError, match=message):
        parse_placement(text, axis="h", where="fixture")


def test_offset_without_a_symmetry_is_a_static_error(tmp_path):
    letter = _letter("""\
        nodes:
          a: {at: {h: 'offset(tunable(spread, 0.25), toward: left)', v: bottom}}
          b: {at: {h: right, v: top}}
        edges:
          e: {role: stem, form: line, from: a, to: b}
        counters: {}
        """, tmp_path)
    codes = _codes(check_v2(_corpus_of(letter)))
    assert "offset-without-symmetry" in codes


def test_offset_on_an_unreflected_axis_is_a_static_error(tmp_path):
    """A displacement from an axis that is not reflected has no image."""
    letter = _letter("""\
        symmetry:
          kind: mirror
          axis: {h: centre}
          maps: {}
          generates: {}
        nodes:
          a: {at: {h: left, v: 'offset(tunable(depth, 0.25), toward: bottom)'}}
          b: {at: {h: right, v: top}}
        edges:
          e: {role: stem, form: line, from: a, to: b}
        counters: {}
        """, tmp_path)
    assert "offset-off-axis" in _codes(check_v2(_corpus_of(letter)))


def test_offset_about_a_frame_limit_is_a_static_error(tmp_path):
    """One side of the displacement would fall outside the frame by
    construction, so the axis has to be a structural CENTRE."""
    letter = _letter("""\
        symmetry:
          kind: mirror
          axis: {h: left}
          maps: {}
          generates: {}
        nodes:
          a: {at: {h: 'offset(tunable(spread, 0.25), toward: left)', v: bottom}}
          b: {at: {h: right, v: top}}
        edges:
          e: {role: stem, form: line, from: a, to: b}
        counters: {}
        """, tmp_path)
    assert "offset-on-a-frame-axis" in _codes(check_v2(_corpus_of(letter)))


def _corpus_of(*letters):
    from phene_type.model.description import Corpus, ParamRegistry

    return Corpus(characters={letter.letter: letter for letter in letters},
                  registry=ParamRegistry(params={}), identity={})


# ---------------------------------------------------------------------------
# Every census must see all declaration sites
# ---------------------------------------------------------------------------

def test_the_envelope_gate_sees_every_declared_dof(corpus):
    """A2, and it is a finding about the SHIPPED TREE, not only about the fix.

    The two censuses disagreed::

        phene-type lint              ->  tunables 32
        envelopes.declarations()   ->  30

    The two missing were g's ``tail_depth`` and j's ``tail_descent``, the v2.1
    scaled-ref multipliers: ``walk_placements``'s nested walk had no
    ``ScaledRef`` branch, so their ``Tunable`` never reached ``_tunables_of``.
    Two of the corpus's declared style DOFs were therefore outside the
    beyond-observed envelope gate, outside the identity-keyed-name linter and
    outside the unprobed-door test -- and no test noticed, because no shipped
    genome sets either feature.  ``offset()`` would have made a third.

    The invariant, stated so it cannot rot again: the two censuses agree.
    """
    assert len(declarations(corpus)) == lint(corpus).tunables
    declared = {(d.glyph, d.feature) for d in declarations(corpus)}
    # (j's ``tail_descent`` was the other until the j's tail end came to
    # stand level with its own bottom and lost its dial; the j's turn is the
    # same carrier.)
    for site in (("g", "tail_depth"), ("j", "turn_depth"),
                 ("w", "vertex_spread")):
        assert site in declared, site


def test_the_walk_reaches_a_tunable_nested_in_either_carrier(corpus):
    """The mechanism under the count: the walk itself descends."""
    def nested(glyph, alternate):
        return {value.form.name
                for _where, value in walk_placements(
                    corpus.characters[glyph].alternates[alternate])
                if value.kind == "tunable" and isinstance(value.form, Tunable)}

    assert "tail_depth" in nested("g", "single_storey")   # a ScaledRef carrier
    assert "vertex_spread" in nested("w", "plain")       # an Offset carrier


def test_a_tunable_declared_only_inside_an_offset_is_counted(tmp_path):
    """The fixture form of the same rule, on a corpus of one letter."""
    letter = _letter("""\
        symmetry:
          kind: mirror
          axis: {h: centre}
          maps: {}
          generates: {b: a}
        nodes:
          a: {at: {h: 'offset(tunable(spread, 0.25), toward: left)', v: bottom}}
          c: {at: {h: right, v: top}}
        edges:
          e: {role: stem, form: line, from: a, to: c}
        counters: {}
        """, tmp_path)
    corpus = _corpus_of(letter)
    found = [d for d in declarations(corpus) if d.feature == "spread"]
    assert len(found) == 1, "the image restates the source's declaration"
    assert found[0].neutral == pytest.approx(0.25)


# ---------------------------------------------------------------------------
# Byte identity at adoption
# ---------------------------------------------------------------------------

def test_the_adoption_moves_nothing_at_delta_zero(corpus, genomes):
    """The claim `cmp` checks on the compiled OTFs, made per-genome and exact.

    w's vertices sit where they sat before the adoption, in every shipped
    genome, because ``0.5 - neutral`` and ``0.5 + neutral`` are exactly what
    the construct resolves to at delta 0.  The neutral is the row's own
    (`w_vertex_spread_over_ink_width` is ROW-READ at 0.207), which is why the
    two readings below are 0.293 and 0.707.  If this moves, the adoption does
    not land -- it is not an F7 entry to write.
    """
    for name, genome in sorted(genomes.items()):
        glyph = resolve_with_diagnostics(corpus, genome, 7).glyphs["w"]
        placed = _placed(glyph)
        left, right = glyph.frame.body_left, glyph.frame.body_right
        width = right - left
        assert (placed["v1"][0] - left) / width == pytest.approx(0.293, abs=1e-12)
        assert (placed["v2"][0] - left) / width == pytest.approx(0.707, abs=1e-12)


# ---------------------------------------------------------------------------
# The prose round-trip (§7 is a formal property, not a nicety)
# ---------------------------------------------------------------------------

def _prose(stem: str, alternate: str | None = None) -> tuple[str, int]:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import describe as describe_tool

    files = describe_tool.corpus_files()
    text, marks = describe_tool.describe(files[stem], alternate)
    return text, marks.count


def test_ws_prose_names_the_side_and_the_dial(corpus):
    """If the template drops the side, the displacement-versus-coordinate
    failure simply reappears at the prose layer -- a reader could not tell a displacement from
    a coordinate, which is the distinction the construct exists to draw."""
    text, marks = _prose("w")
    assert "to the left of the centre line" in text
    assert "*vertex spread*" in text
    # `w_vertex_spread_over_ink_width` is ROW-READ, so the prose speaks the
    # row's own value
    assert "a choice of the genome (neutral: 0.207)" in text
    assert marks == 0


def test_ys_prose_names_the_leg_it_continues(corpus):
    """A carrier the reader cannot identify is not a
    reconstructable declaration."""
    text, marks = _prose("y", "straight_tail")
    assert "carried on along the" in text
    assert "leg" in text
    assert "a seed the genome may move" in text          # the other axis
    assert marks == 0


def test_the_whole_corpus_still_describes_with_no_unexplained_placements():
    """F1's census, which both constructs must leave at zero."""
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import describe as describe_tool

    total = 0
    for stem, path in sorted(describe_tool.corpus_files().items()):
        _text, marks = describe_tool.describe(path)
        total += marks.count
    assert total == 0


# ---------------------------------------------------------------------------
# The derivation reproduces the retired fact
# ---------------------------------------------------------------------------

#: Computed by the resolver: the whole content of the
#: deleted ``y_straight_tail_cut`` row, per genome, in font units.
# The derivation's own invariant -- the terminal sits at exactly 0.325 of the
# frame width, asserted below -- holds whatever the frame is; these are the
# font-unit values that fraction resolves to, and both genomes' frames are
# GENERATED from the population.
F15A = {"neutral-grotesque": 153.92, "humanist": 161.5575}


@pytest.fixture(scope="module")
def m5_genomes(genomes):
    return {name: dataclasses.replace(genome, name=f"{name}-m5",
                                      alternates=("tailed", "straight_tail"))
            for name, genome in genomes.items()
            if name in F15A}


def test_the_derivation_reproduces_the_retired_row(corpus, m5_genomes):
    """0.325 was a number in the ledger; it is now a consequence of the shape.

    Asserted WITH the numbers, because they are the whole content of the row
    the adoption deletes: if the derivation did not reproduce them the deletion
    would be a change of drawing dressed as a change of language.
    """
    assert corpus.observations.get("y_straight_tail_cut") is None
    for name, want in sorted(F15A.items()):
        glyph = resolve_with_diagnostics(corpus, m5_genomes[name], 7).glyphs["y"]
        terminal = _placed(glyph)["tail.end"]
        assert terminal[0] == pytest.approx(want, abs=1e-9), name
        width = glyph.frame.body_right - glyph.frame.body_left
        assert terminal[0] / width == pytest.approx(0.325, abs=1e-12), name


def test_the_collinearity_is_the_same_fact_in_both_frames(corpus, m5_genomes):
    """The affine claim y.yaml used to make in a comment, made mechanical.

    The description frame is anisotropic, so a DIRECTION does not transfer --
    which is why a frozen ``angle:`` is genome-dependent and misses humanist's
    crotch by 16.86 u, nearly 1.5x the validator's own tolerance.  A
    COLLINEARITY does transfer, because the frame map is affine.  Solving the
    carrier directly in font units and solving it in the description frame then
    mapping give the same point.
    """
    from phene_type.model.frames import FrameMap
    from phene_type.resolver.resolve import _make_frame

    letter = corpus.characters["y"]
    alternate = letter.alternates["straight_tail"]
    for name, genome in sorted(m5_genomes.items()):
        frame_map = FrameMap(_make_frame(genome, letter, alternate), letter.vertical)
        # the carrier's two fixed points, AS AUTHORED, mapped into font units
        (x0, y0) = frame_map.x(0.5), frame_map.y(0.0)          # crotch
        (x1, y1) = frame_map.x(1.0), frame_map.y(1.0)          # ne
        depth = frame_map.y(-0.35)                             # the terminal's v
        in_units = x0 + (depth - y0) * (x1 - x0) / (y1 - y0)
        glyph = resolve_with_diagnostics(corpus, genome, 7).glyphs["y"]
        terminal = _placed(glyph)["tail.end"]
        assert terminal[1] == pytest.approx(depth, abs=1e-9), name
        # solved in the description frame (what the resolver does) and solved
        # in font units are the same point
        assert terminal[0] == pytest.approx(in_units, abs=1e-9), name
        assert terminal[0] == pytest.approx(frame_map.x(0.325), abs=1e-9), name


def test_the_carrier_point_ordering_is_normative(corpus, m5_genomes):
    """The solve is one ULP from breaking the byte-identity claim.

    The two arithmetically identical parameterizations of y's carrier are not
    identical in floating point -- ``P0 = crotch`` reproduces the retired
    literal bit-for-bit and ``P0 = ne`` lands one ULP below.  The rule is
    therefore written down (``carrier_keys``: nearest to the solving node in
    path order) and pinned here, in bits rather than in tolerances.
    """
    edge = corpus.characters["y"].alternates["straight_tail"].edges["up"]
    assert derive.carrier_keys(edge, "tail.end") == ["crotch", "ne"]
    # ...and the ordering is what it is because of this, computed:
    forward = 0.5 + (-0.35 - 0.0) * (1.0 - 0.5) / (1.0 - 0.0)
    backward = 1.0 + (-0.35 - 1.0) * (0.5 - 1.0) / (0.0 - 1.0)
    assert forward.hex() == (0.325).hex()
    assert backward.hex() != (0.325).hex()
    assert forward != backward
    # ...and reversing the edge's own sense does not reverse the carrier: a
    # carrier line is sense-independent, which is one interaction fewer than
    # `angle:` has.
    reversed_edge = dataclasses.replace(edge, from_node="ne", to_node="tail.end",
                                        through=edge.through)
    assert derive.carrier_keys(reversed_edge, "tail.end") == ["crotch", "ne"]


def test_the_m5_alternate_geometry_is_byte_identical_across_the_adoption(
        corpus, m5_genomes, tmp_path):
    """No shipped genome selects `straight_tail`, so the five OTFs cannot move
    -- but the fixture tests render it, and its geometry must not move
    either.  Compared as the canonical resolved dump of the WHOLE corpus, under
    each genome, against a copy carrying the description it replaced.
    """
    old = load_corpus(_corpus_copy(
        tmp_path,
        ("observed.yaml", "  y_tail_terminal_tip_over_ink_width:",
         # The row is retired, and FACT3-RETIREMENT §7.3 retired the KIND it
         # was written in.  Resurrected as a `control` --
         # apt, because what A8 caught was that this row was never a
         # measurement: it restated a DERIVATION `along(up)` now performs.
         # The value is untouched, which is all the geometry sees.
         "  y_straight_tail_cut:\n    kind: control\n"
         "    value: 0.325\n"
         "    aims_at: y_tail_terminal_tip_over_ink_width\n"
         "    reason: \"a fixture control: an authored h no expression over "
         "population rows produces\"\n"
         "  y_tail_terminal_tip_over_ink_width:"),
        ("lowercase/y.yaml", "at: {h: 'along(up)', v: axis(dof(tail_terminal_depth))}",
         "at: {h: axis(control(y_straight_tail_cut)), v: axis(dof(tail_terminal_depth))}")))
    for name, genome in sorted(m5_genomes.items()):
        before = canonical_json(resolve_with_diagnostics(old, genome, 7).glyphs)
        after = canonical_json(resolve_with_diagnostics(corpus, genome, 7).glyphs)
        assert hashlib.sha256(after.encode()).hexdigest() == \
            hashlib.sha256(before.encode()).hexdigest(), name


# ---------------------------------------------------------------------------
# along()'s five static rules
# ---------------------------------------------------------------------------

ALONG_HEADER = HEADER


def test_along_from_a_non_endpoint_is_an_error(tmp_path):
    """From the middle of an edge it is ``on(e)``, and it says so."""
    letter = _letter("""\
        nodes:
          a: {at: {h: left, v: bottom}}
          m: {at: {h: 'along(e)', v: axis(0.5)}}
          z: {at: {h: right, v: top}}
        edges:
          e: {role: stem, form: line, from: a, to: z, through: [{node: m}]}
        counters: {}
        """, tmp_path)
    assert "along-not-an-endpoint" in _codes(check_v2(_corpus_of(letter)))


def test_along_needs_a_line(tmp_path):
    """An arc has no carrier line."""
    letter = _letter("""\
        nodes:
          a: {at: {h: 'along(e)', v: bottom}}
          m: {at: {h: axis(0.5), v: axis(0.5)}}
          z: {at: {h: right, v: top}}
        edges:
          e: {role: bowl, form: arc, via: down, from: a, to: z,
              through: [{node: m}]}
        counters: {}
        """, tmp_path)
    assert "along-needs-a-line" in _codes(check_v2(_corpus_of(letter)))


def test_along_needs_two_other_fixed_points(tmp_path):
    """A carrier fixes a line, and one point is not a line.

    A NUMERIC ``angle:`` deliberately does not qualify: it does not transfer
    across the anisotropic frame, so admitting it would reintroduce the
    frozen-angle reading that is disqualified, through a side door.
    """
    body = """\
        nodes:
          a: {at: {h: 'along(e)', v: bottom}}
          z: {at: {h: right, v: top}}
        edges:
          e: {role: stem, form: line, from: a, to: z%s}
        counters: {}
        """
    assert "along-underdetermined" in _codes(
        check_v2(_corpus_of(_letter(body % "", tmp_path))))
    numeric = _letter(body % ", angle: {degrees: 65.4328, "
                              "evidence: 'sample(\"the leg, 65.4 deg\")'}",
                      tmp_path)
    assert "along-underdetermined" in _codes(check_v2(_corpus_of(numeric)))
    # ...and a CARDINAL angle does qualify: both frames agree on the cardinals.
    cardinal = _letter(body % ", angle: vertical", tmp_path)
    assert "along-underdetermined" not in _codes(check_v2(_corpus_of(cardinal)))


def test_along_may_not_take_both_axes(tmp_path):
    letter = _letter("""\
        nodes:
          a: {at: {h: 'along(e)', v: 'along(e)'}}
          m: {at: {h: axis(0.5), v: axis(0.5)}}
          z: {at: {h: right, v: top}}
        edges:
          e: {role: stem, form: line, from: a, to: z, through: [{node: m}]}
        counters: {}
        """, tmp_path)
    assert "along-both-axes" in _codes(check_v2(_corpus_of(letter)))


def test_along_is_exclusive_with_bow(tmp_path):
    """A bowed line deviates from its own chord: it has no carrier."""
    letter = _letter("""\
        nodes:
          a: {at: {h: 'along(e)', v: bottom}}
          z: {at: {h: right, v: top}}
        edges:
          e: {role: stem, form: line, from: a, to: z, angle: vertical,
              camber: {ratio: 0.02, evidence: 'sample("a bow, 0.02")'}}
        counters: {}
        """, tmp_path)
    assert "along-with-camber" in _codes(check_v2(_corpus_of(letter)))


def test_an_unknown_edge_is_named(tmp_path):
    letter = _letter("""\
        nodes:
          a: {at: {h: 'along(nope)', v: bottom}}
          z: {at: {h: right, v: top}}
        edges:
          e: {role: stem, form: line, from: a, to: z}
        counters: {}
        """, tmp_path)
    assert "along-unknown-edge" in _codes(check_v2(_corpus_of(letter)))


def test_on_self_edge_is_still_an_unconditional_gate(tmp_path):
    """§2.4's Limits are UNCHANGED.  ``along()`` is a different head with a
    stricter rule, not a weakened ``on-self-edge`` -- gates that become
    conditional are how gates stop being read."""
    letter = _letter("""\
        nodes:
          a: {at: {h: 'on(e)', v: bottom}}
          m: {at: {h: axis(0.5), v: axis(0.5)}}
          z: {at: {h: right, v: top}}
        edges:
          e: {role: stem, form: line, from: a, to: z, through: [{node: m}]}
        counters: {}
        """, tmp_path)
    assert "on-self-edge" in _codes(check_v2(_corpus_of(letter)))


def test_along_is_a_derived_kind_and_never_resolves_in_place():
    """A half-resolved construct must never reach the geometry."""
    from phene_type.model.errors import ResolveError as _ResolveError
    from phene_type.model.frames import FrameMap
    from phene_type.model.placement import resolve_placement

    value = parse_placement("along(up)", axis="h", where="fixture")
    assert value.kind == "along" and isinstance(value.form, Along)
    with pytest.raises(_ResolveError, match="derived placement"):
        resolve_placement(value, axis="h", frame=None, params={}, where="fixture")


def test_offset_parses_into_the_typed_payload_with_no_anchor_of_its_own():
    """§2.3: the anchor is NOT an argument.  Parse leaves it open and the
    generator fills it from the symmetry in scope, which is what keeps
    ``offset()`` from being a general signed-addition primitive."""
    value = parse_placement("offset(tunable(spread, 0.25), toward: left)",
                            axis="h", where="fixture")
    assert value.kind == "offset"
    form = value.form
    assert isinstance(form, Offset)
    assert form.toward == "left" and form.anchor is None
    assert isinstance(form.inner.form, Tunable)


def test_the_anchor_is_bound_at_load_from_the_enclosing_symmetry(corpus):
    alternate = corpus.characters["w"].alternates["plain"]
    for node_id, toward in (("v1", "left"), ("v2", "right")):
        form = alternate.nodes[node_id].at_h.form
        assert isinstance(form, Offset)
        assert form.toward == toward
        assert form.anchor == 0.5
        # one DOF, two images: the SAME inner value object, carried through
        assert form.inner is alternate.nodes["v1"].at_h.form.inner


# ---------------------------------------------------------------------------
# The deferred envelope declarations (§13.1)
# ---------------------------------------------------------------------------

#: F6's ``unobserved-envelope`` column, committed.
#: A carrier LEAVES this column when the measurement its
#: `unobserved:` envelope names is made, because a tunable's envelope is
#: IMPLIED by its cited FREE row and never declared: that is what became of
#: ``tunable.j.stem_axis`` (``j_stem_axis_over_ink_width``, FREE, mean 0.7648)
#: and of `tittle.gap` and `tittle.size`, whose envelopes named "i dot ink
#: height, over x-height" and "i dot ink-bottom minus x-line, over x-height"
#: -- both quantities were measured, the shared number is split into
#: per-feature dials, and the entries left for the channel a FREE quantity
#: belongs in.  The column's discipline is that it must not GROW.
#: `bowl.joint_departure` is the one entry that grew it, recorded rather than
#: absorbed: the alternative was to leave five's bowl departure inexpressible,
#: the quantity is an angle in degrees and no wide row measures one -- the
#: same standing as `shoulder.entry_angle`, the corpus's other departure angle
#: -- and its `wants` names the probe that would close it.  It has since SHRUNK
#: by one: `bowl.attach_inset`'s wish was "medial-axis branch-point heights on
#: b's bowl/stem junctions (recovering the centreline band needs a junction
#: model)", and `tools/measure_branch.py` is that junction model, so the entry
#: is now a `measure:` naming the row it asked for.  And by one more:
#: `shoulder.entry_angle` left the column as a PROXY (2026-09-26) -- the
#: centreline's own tangent at the branch refused three ways on the medial
#: axis (its envelope says how), and its closest published correlate is the
#: shoulder's NOTCH, `n_shoulder_notch_over_lc_stem`
#: (`tools/measure_shoulder_notch.py`), which indicates and never warrants.
#: And by one more: `spine.tension` left it as a `measure:` (2026-11-24) --
#: `tools/measure_spine_fullness.py` reads the superellipse exponent of the
#: s's bowls, and the dial is that exponent's `kappa`.
UNOBSERVED_ENVELOPE_BASELINE = 5
#: §4.3's proxy bindings.  Two from §4.3 (`shoulder.spring` cross-glyph,
#: `shoulder.taper` a different quantity) plus `aperture.openness`, which §7
#: item 2 of the same document says must become proxy "until a ratio row
#: exists": openness is a MULTIPLIER given an ABSOLUTE envelope, a domain
#: mismatch of exactly the kind §6.2 rule 4 exists to catch, hiding inside
#: the envelope table.  `bowl.squareness` was the third of §4.3's, "a
#: correlate of the exponent" (`o_counter_aspect_ratio`), until
#: `tools/measure_exponent.py` read the exponent itself off the o's skeleton
#: (`o_ring_exponent`, 2026-09-23); its envelope is direct now, through the
#: stated conversion `(n - 2) / 4`.  `shoulder.entry_angle` joined as the
#: fourth (2026-09-26): its quantity, the centreline's tangent at the
#: branch, is not readable off the medial axis, and the shoulder's notch is
#: the correlate the eye reads it by.
#: `shoulder.taper` LEFT the proxies (2026-09-27): its quantity, the crown's
#: weight over the stem, is read perpendicular to the ridge at the crown
#: (`n_arch_weight_at_crown_over_lc_stem`, tools/measure_arch_weight.py),
#: so the envelope is direct now; the arch's two ramp ends,
#: `shoulder.rise_weight` and `shoulder.fall_weight`, joined as proxies on
#: the rows read a fifth and four fifths of the way across, where the arch
#: is steep but not vertical.
#: `shoulder.spring` LEFT the proxies (2026-09-28): the springing quadrant's
#: centre is fitted on the n's own ridge (`n_arch_spring_over_x_height`,
#: tools/measure_shoulder_notch.py) where it had been read on the U;
#: `shoulder.descent`, the far quadrant's blend height, joined on the ridge a
#: fifth from the far stem, a height the blend moves and not the blend.
PROXY_ENVELOPES = {"shoulder.descent", "aperture.openness", "shoulder.entry_angle",
                   "shoulder.rise_weight", "shoulder.fall_weight"}
#: The carriers the study enumerated that have NO HOME in the tree, with the
#: reason each one has none.  Recorded rather than silently dropped: the
#: study counted 26 declarations against the tree's 21 then (28 now), and the difference is
#: these five decisions.
HOMELESS_CARRIERS = {
    # removed: the row is FREE over the bound population, so class does not
    # predict the mouth and the table has nothing left to stand on
    "classtables.aperture_neutral",
    # never built, and confirmed they should not be (STATUS.md): both rows
    # are FREE over the bound population
    "classtables.mid_arm_reach", "classtables.top_arm_reach",
    # a tunable's envelope is implied by its cited FREE row (§13.1) -- there is
    # no declaration site, which is the design working, not a gap
    "tunable.B.waist", "tunable.j.stem_axis",
    # removed: both quantities the two `unobserved:` envelopes named were
    # measured, the shared `$tittle.size` is split into per-FEATURE dials, and
    # the pair left the registry for the same channel `tunable.j.stem_axis` is
    # in.  They are `tunable.i.tittle_gap` and `tunable.i.tittle_size`, and a
    # tunable has no declaration site -- the design working, again.
    "tittle.gap", "tittle.size",
}
#: The carriers the study enumerates that are GENOME WEIGHTS rather than
#: registry entries: every genome states its `weights:` itself, so they have
#: no declaration in `corpus/params.yaml` and no `envelope:`.  The study lists
#: `weights.contrast` so the `contrast` axis can gear the thin/thick ratio.
GENOME_WEIGHT_CARRIERS = {"weights.contrast"}


@pytest.mark.slow
@requires_wide_artifact("style-space.json", "tools/style_space.py")
def test_the_envelope_declarations_cover_every_carrier_with_a_home(corpus):
    """The enumerated style carriers, reconciled with the tree.

    The style-space study enumerated 27 style carriers.  One is a genome
    weight (``GENOME_WEIGHT_CARRIERS``); of the other 26, twenty-one are
    registry entries this tree still has and the rest are accounted for by
    name in ``HOMELESS_CARRIERS`` above, each with the decision that removed it.
    A future re-emission of the artifact that adds a carrier will fail here
    rather than land unnoticed, which is the point of asserting the count.
    """
    import json

    from phene_type.schema.envelopes import registry_carriers

    artifact = json.loads(
        (Path(__file__).resolve().parents[1]
         / "refdata/wide/style-space.json").read_text())
    enumerated = {e["carrier"] for e in artifact["envelopes"]}
    declared = {carrier.name for carrier in registry_carriers(corpus)}
    assert len(enumerated) == 27
    assert GENOME_WEIGHT_CARRIERS <= enumerated
    enumerated -= GENOME_WEIGHT_CARRIERS
    # `bowl.joint_departure` is a carrier the style-space study could not
    # have enumerated, because the language had no way to state a corner
    # departure at all; `dot.width` is the dot device's own ink width in
    # lowercase stems.  Both are newer than the study, and a carrier the
    # artifact does not know is exactly what this assertion exists to expose,
    # so they are named here rather than absorbed into the set difference.
    # The bowl's entry (`bowl.entry_reach`, `bowl.entry_weight`) and the
    # shoulder's crown, descent, squareness and its two weights are carriers
    # the arch and bowl-entry constructions brought with them, after the
    # study's list was fixed at 27.
    NEW_SINCE_THE_STUDY = {"bowl.joint_departure", "dot.width",
                           "bowl.entry_reach", "bowl.entry_weight",
                           "shoulder.crown", "shoulder.descent",
                           "shoulder.fall_weight", "shoulder.rise_weight",
                           "shoulder.squareness"}
    assert declared - NEW_SINCE_THE_STUDY == enumerated - HOMELESS_CARRIERS
    # `dot.width` is a real carrier with a bound envelope
    # (`period_dot_width_over_lc_stem`); `$dot.shape` beside it declares none,
    # because it is an enum and an enum has no envelope to declare, exactly as
    # `terminal.style` and `spine.cusp` have none.
    assert len(declared) == 28


def test_every_declared_envelope_reads_its_range_off_the_bound_artifact(corpus,
                                                                        wide):
    """§13.1's bargain: the declaration IS the row.

    The range is not cached beside the declaration: a cached copy would be
    observation numbers living in the corpus.  ``carrier_ranges`` computes the
    range from the row at the point of use, so what this test asserts is that
    every declaration RESOLVES -- there is nothing that could disagree.
    """
    from phene_type.schema.envelopes import (carrier_ranges, registry_carriers,
                                             registry_envelope_findings,
                                             through_derive)

    assert registry_envelope_findings(corpus, wide) == ()
    checked = 0
    for carrier in registry_carriers(corpus):
        envelope = carrier.envelope
        if envelope.unobserved:
            continue
        row = wide.rows[envelope.measure]
        observed, classes = carrier_ranges(carrier, wide)

        def want(entry, convert=envelope.as_):
            """The entry's ``[min, max]`` in the CARRIER's own units."""
            low, high = entry["min"], entry["max"]
            if convert:
                low, high = (through_derive(convert, low),
                             through_derive(convert, high))
            return (min(low, high), max(low, high))

        assert observed == pytest.approx(want(row)), carrier.name
        assert set(classes) == set(row["classes"]), carrier.name
        for style_class, span in classes.items():
            assert span == pytest.approx(want(row["classes"][style_class])), \
                (carrier.name, style_class)
        checked += 1
    # nineteen declared envelopes -- the shoulder's springing exponent and
    # far-quadrant blend the newest (2026-09-28), its two ramp ends before
    # them (2026-09-27) -- `dot.width`'s among them (bound to
    # `period_dot_width_over_lc_stem`), `bowl.attach_inset`'s (bound to
    # `b_attach_skeleton_lo_over_x_height`, which retired its `unobserved:`)
    # and `shoulder.entry_angle`'s the newest (a proxy on
    # `n_shoulder_notch_over_lc_stem`, which retired its `unobserved:`); the
    # two class tables' envelopes count too, because a class table is a style
    # carrier whose values are chosen from those bands.  Twenty since
    # `spine.tension` bound `s_spine_exponent` through `kappa` (2026-11-24);
    # twenty-two since the bowl's entry (2026-11-26): `bowl.entry_weight`
    # and `bowl.entry_reach`, with `bowl.attach_inset` rebound to
    # `b_bowl_entry_v_over_x_height`, where the bowl's centreline crosses
    # its stem's edge; twenty-three since `shoulder.crown` bound
    # `n_arch_crown_column_over_gap` (2026-12-03), the column an arch crowns at;
    # twenty-four since `junction.bowl_limb_gap` bound
    # `R_leg_root_gap_over_cap_stem` (2026-12-13), where a limb leaving a
    # bowl roots along its return.
    assert checked == 24


def test_a_declaration_addressing_no_carrier_is_a_finding(corpus, wide):
    """The check can fail, which is the only thing that makes it a check.

    A range computed from the row cannot drift from the row, so drift is not
    the failure mode.  The one that is left: the declaration and the carrier
    are in different files, so a declaration can outlive the carrier it
    envelopes, exactly as a ``claims:`` entry can outlive its site.
    """
    import dataclasses as dc

    from phene_type.model.description import Envelope
    from phene_type.schema.envelopes import registry_envelope_findings

    table = dict(corpus.envelopes)
    table["crossbar.no_such_param"] = Envelope(
        measure="e_bar_centre_over_x_height", source="declared")
    findings = registry_envelope_findings(dc.replace(corpus, envelopes=table),
                                          wide)
    assert {d.code for d in findings} == {"envelope-unknown-carrier"}


def test_the_unobserved_envelope_column_is_committed_and_names_its_probes(corpus):
    """F6's newest column: *legal, honest, and counted* -- and a work list.

    ``envelope: unobserved`` exposes which style knobs are observation-grounded
    and which are constructor-fitted.  It must not grow, and every entry names
    the one measurement that would close it, so a reader can see what work
    would shrink it rather than only that it is nonzero.
    """
    from phene_type.schema.envelopes import registry_carriers, unobserved_envelopes

    unobserved = unobserved_envelopes(corpus)
    assert len(unobserved) == UNOBSERVED_ENVELOPE_BASELINE
    assert lint(corpus).unobserved_envelopes == UNOBSERVED_ENVELOPE_BASELINE
    for carrier in registry_carriers(corpus):
        if carrier.envelope.unobserved:
            assert carrier.envelope.wants, carrier.name
    # ...and one entry of the study's wishlist is gone because its probe was
    # RUN, which is the column doing what it is for.
    assert "tunable.j.stem_axis" not in unobserved
    declared = {d.feature: d for d in declarations(corpus) if d.glyph == "j"}
    assert declared["stem_axis"].probed


def test_the_proxy_bindings_are_marked_and_never_their_own_warrant(corpus):
    """§4.3: a proxy is the closest published CORRELATE, not the quantity.

    It is indicative, the prose says so, and it can never be the evidence for
    the carrier it stands in for -- you cannot hard-gate a claim on a quantity
    the probe does not actually measure.
    """
    from phene_type.schema.envelopes import registry_carriers

    proxies = {c.name for c in registry_carriers(corpus) if c.envelope.proxy}
    assert proxies == PROXY_ENVELOPES
    assert lint(corpus).proxy_envelopes == len(PROXY_ENVELOPES)
    for carrier in registry_carriers(corpus):
        if not carrier.envelope.proxy:
            continue
        head, _, name = carrier.name.partition(".")
        entry = corpus.registry.params[head][name]
        assert all(tag.measure != carrier.envelope.measure
                   for tag in entry.evidence), carrier.name


def test_an_envelope_declaration_moves_no_geometry(corpus, genomes):
    """§13.0.1, structurally: the envelope has no path into resolution.

    ``envelopes.py`` is style-side bookkeeping and no resolver or renderer
    module may import it -- that is F8's grep half made structural.  The
    declarations landing here are read by the linter and by F5 and by nothing
    else, so they cannot bias, gate or default a rendering.
    """
    import subprocess

    root = Path(__file__).resolve().parents[1]
    hits = subprocess.run(
        ["/bin/sh", "-c",
         "grep -rn 'schema.envelopes\\|schema import envelopes' "
         "src/phene_type/resolver src/phene_type/render src/phene_type/build || true"],
        cwd=root, capture_output=True, text=True).stdout.strip()
    assert hits == "", hits
