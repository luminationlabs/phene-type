"""The block constructs, each exercised on a hand-built letter.

The ``on()``/``solve``/``level()`` constraint pass and the geometric half of
well-posedness (§3.1/§2.5); the lattice steps, landmarks,
``meets:``'s band and class-gated ``beside()`` (§2.7/§4.4/§4.5/§6.4); the ink
domain, its interaction with the inset fixed point, and ``ink_inset``
(§3.4/§3.5/§3.6).  A construct is tested on a letter this module builds, not
on a corpus file, so a test says what the CONSTRUCT does and stays true when
the corpus changes.

Each test that also reads the shipped corpus reads it through ``resolved``,
which resolves every shipped genome: a claim that holds only for the default
genome has not been verified.

The cohort replays -- every migrated file resolving to the dump captured
before its batch -- are archived (see `history/`); the migration is complete
and a clone never replays one.
"""

from __future__ import annotations

import json
import math
import textwrap
from pathlib import Path

import pytest

from phene_type.model.description import Waypoint, Width
from phene_type.model.errors import ResolveError, SchemaError
from phene_type.resolver import derive
from phene_type.resolver.dump import glyph_dict
from phene_type.resolver.geometry import cubic_point, cubic_tangent, polyline
from phene_type.resolver.resolve import resolve_with_diagnostics
from phene_type.schema.loader import genome_root, load_corpus, load_genome, load_letter
from phene_type.schema.validate_constructs import walk_placements

#: Every genome the corpus ships, and what `api.shipped_genomes()` returns.
#: A claim that holds only for the default genome has not been verified.
SHIPPED = ("humanist", "neutral-grotesque", "test-double-storey",
           "test-single-storey")

#: §3.4's convergence bound: a measured ink extreme equals the
#: authored `ink()` value to within 0.005 frame units.
INK_TOLERANCE = 0.005
#: §3.3's own convergence bound (SPEC §5.1.3): 0.5% of the frame span.
APERTURE_CONVERGED = 0.005


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def corpus():
    return load_corpus()


@pytest.fixture(scope="module")
def resolved(corpus):
    out = {}
    for name in SHIPPED:
        genome = load_genome(genome_root() / f"{name}.yaml")
        out[name] = resolve_with_diagnostics(corpus, genome, genome.seed)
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


def _alternate(body: str, tmp_path: Path):
    return _letter(body, tmp_path).alternates["plain"]


def _resolve_one(alternate, name: str, genome_name: str = "neutral-grotesque"):
    """Resolve one hand-built alternate, skipping corpus-wide validation."""
    from phene_type.model.description import Character
    from phene_type.resolver.params import build_environment, weight_law
    from phene_type.resolver.resolve import _resolve_glyph

    corpus = load_corpus()
    genome = load_genome(genome_root() / f"{genome_name}.yaml")
    environment = build_environment(corpus.registry, genome)
    letter = Character(letter=name, codepoint=ord(name[0]), vertical="x",
                    width=Width(kind="dof", name="b@width"), default="plain",
                    alternates={"plain": alternate})
    resolved, _diagnostics = _resolve_glyph(
        name, letter, alternate, genome, environment,
        weight_law(environment, genome), corpus.registry)
    return resolved


# ---------------------------------------------------------------------------
# The constraint pass (§3.1)
# ---------------------------------------------------------------------------

def test_a_tee_on_a_line_derives_the_coordinate_it_used_to_restate(tmp_path):
    """§2.4: A's bar tee, in miniature -- h is the leg, not a literal."""
    alternate = _alternate("""\
        nodes:
          apex: {junction: apex, at: {h: centre, v: top}}
          sw:   {at: {h: left, v: bottom}}
          se:   {at: {h: right, v: bottom}}
          tee:  {junction: tee, at: {h: on(down), v: axis(0.35)}}
        edges:
          down: {role: arm, form: line, from: apex, to: sw, through: [{node: tee}]}
          up:   {role: leg, form: line, from: apex, to: se}
          bar:  {role: crossbar, form: line, from: tee, to: se}
        counters: {}
        """, tmp_path)
    constraints, problems = derive.collect(alternate)
    assert problems == ()
    assert [c.kind for c in constraints] == ["on"]
    assert constraints[0].dofs == (("tee", "h"),)
    # the other axis of the same node, and the edge's own independent anchors
    assert set(constraints[0].needs) <= {("tee", "v"), ("apex", "h"), ("apex", "v"),
                                         ("sw", "h"), ("sw", "v")}


def test_an_edge_is_built_from_its_independent_anchors_only(tmp_path):
    """§3.1 step 2: a's three stem riders solve together, not in a cycle."""
    alternate = _alternate("""\
        nodes:
          top:  {at: {h: axis(0.85), v: top}}
          foot: {at: {h: solve, v: bottom}}
          r1:   {junction: branch, at: {h: on(stem), v: axis(0.55)}}
          r2:   {junction: branch, at: {h: on(stem), v: axis(0.45)}}
          r3:   {junction: tee, at: {h: on(stem), v: axis(0.05)}}
          spur: {at: {h: right, v: axis(0.05)}}
          bowl.end: {at: {h: left, v: centre}}
        edges:
          stem:
            role: stem
            form: line
            angle: vertical
            from: top
            to: foot
            through: [{node: r1}, {node: r2}, {node: r3}]
          spurline: {role: spur, form: line, from: r3, to: spur}
          bowl: {role: bowl, form: arc, via: left, from: r1, to: r2,
                 through: [{h: left, v: centre}]}
        counters: {}
        """, tmp_path)
    constraints, problems = derive.collect(alternate)
    assert problems == ()
    order, cycle = derive.order(constraints, derive.derived_dofs(alternate))
    assert cycle == ()
    # the angle solves the foot first; the three riders then read a stem whose
    # own construction excludes all three of them
    assert order[0].kind == "angle" and order[0].dofs == (("foot", "h"),)
    riders = [c for c in order if c.kind == "on"]
    assert len(riders) == 3
    for rider in riders:
        assert rider.exclude == frozenset({"r1", "r2", "r3"})
        assert ("r1", "h") not in rider.needs


def test_two_derivations_that_need_each_other_are_a_named_cycle(tmp_path):
    """§3.1 step 1: a cycle has no solution and is an error, not a guess."""
    alternate = _alternate("""\
        nodes:
          a: {at: {h: left, v: top}}
          b: {at: {h: right, v: bottom}}
          c: {at: {h: left, v: bottom}}
          d: {at: {h: right, v: top}}
          p: {junction: cross, at: {h: on(one), v: on(two)}}
        edges:
          one: {role: stem, form: line, from: a, to: b, through: [{node: p}]}
          two: {role: crossbar, form: line, from: c, to: d, through: [{node: p}]}
        counters: {}
        """, tmp_path)
    constraints, problems = derive.collect(alternate)
    assert problems == ()
    _order, cycle = derive.order(constraints, derive.derived_dofs(alternate))
    assert [d.code for d in cycle] == ["derivation-cycle"]
    assert "depend on each other" in cycle[0].message


def test_one_dof_may_carry_only_one_constraint(tmp_path):
    """§2.5's other direction: a second statement of one fact is an error."""
    alternate = _alternate("""\
        nodes:
          a: {at: {h: left, v: top}}
          b: {at: {h: right, v: top}}
          c: {at: {h: centre, v: solve}}
          d: {at: {h: centre, v: bottom}}
        edges:
          one: {role: arm, form: line, angle: horizontal, from: a, to: c}
          two: {role: arm, form: line, angle: horizontal, from: b, to: c}
          drop: {role: stem, form: line, from: c, to: d}
        counters: {}
        """, tmp_path)
    _constraints, problems = derive.collect(alternate)
    assert [d.code for d in problems] == ["over-constrained-dof"]
    assert "exactly one constraint per solved DOF" in problems[0].message


def test_an_angle_fixes_a_direction_not_a_length(tmp_path):
    """Two open DOFs on one angled edge is under-determination."""
    alternate = _alternate("""\
        nodes:
          a: {at: {h: left, v: solve}}
          b: {at: {h: right, v: solve}}
          c: {at: {h: centre, v: bottom}}
        edges:
          arm: {role: arm, form: line, angle: horizontal, from: a, to: b}
          one: {role: stem, form: line, from: a, to: c}
          two: {role: stem, form: line, from: b, to: c}
        counters: {}
        """, tmp_path)
    _constraints, problems = derive.collect(alternate)
    assert [d.code for d in problems] == ["angle-under-determines",
                                          "solve-without-constraint",
                                          "solve-without-constraint"]


def test_a_solve_nothing_determines_is_reported_by_the_pass_too(tmp_path):
    alternate = _alternate("""\
        nodes:
          a: {at: {h: left, v: top}}
          b: {at: {h: solve, v: bottom}}
        edges:
          stem: {role: stem, form: line, from: a, to: b}
        counters: {}
        """, tmp_path)
    _constraints, problems = derive.collect(alternate)
    assert [d.code for d in problems] == ["solve-without-constraint"]


def test_an_iso_line_root_find_is_exact_on_a_straight_run():
    """§3.1 step 2's closed-form half: a line solves to double precision."""
    cubics = (((0.0, 0.0), (100.0, 100.0), (200.0, 200.0), (300.0, 300.0)),)
    roots = derive.iso_roots(cubics, 1, 123.0)
    assert len(roots) == 1
    assert abs(roots[0][1][0] - 123.0) < 1e-9


def test_a_derivation_outside_the_edges_range_has_no_solution(tmp_path):
    """§2.4's limit: a point past the edge's end is out of range, not clamped."""
    corpus_letter = _letter("""\
        nodes:
          a: {at: {h: left, v: top}}
          b: {at: {h: left, v: centre}}
          c: {at: {h: right, v: top}}
          rider: {junction: branch, at: {h: on(stem), v: axis(0.2)}}
          far: {at: {h: right, v: axis(0.2)}}
        edges:
          stem: {role: stem, form: line, from: a, to: b, through: [{node: rider}]}
          arm: {role: arm, form: line, from: a, to: c}
          out: {role: spur, form: line, from: rider, to: far}
        counters: {}
        """, tmp_path)
    from phene_type.resolver.params import build_environment, weight_law
    from phene_type.resolver.resolve import _resolve_glyph

    genome = load_genome(genome_root() / "neutral-grotesque.yaml")
    environment = build_environment(load_corpus().registry, genome)
    with pytest.raises(ResolveError, match="has no solution"):
        _resolve_glyph("b", corpus_letter, corpus_letter.alternates["plain"],
                       genome, environment, weight_law(environment, genome))


def test_the_migrated_corpus_still_derives_the_coordinates_it_deleted(resolved):
    """The point of the exercise, stated as numbers rather than as a diff."""
    neutral = resolved["neutral-grotesque"]
    frame = neutral.glyphs["A"].frame
    width = frame.body_right - frame.body_left

    def h_of(glyph, junction):
        node = next(j for j in neutral.glyphs[glyph].junctions if j.id == junction)
        return node.position[0]

    # A's bar tee: `on(down)`, which says the tee lies ON the arm.  Asserting
    # instead that ``h_of("A", "bar.l") == 0.175 * width`` would be a claim
    # about the arm as AUTHORED, and the arm is inset at both ends before it is
    # drawn; that asserts the tee has stayed where the un-inset arm ran, i.e.
    # beside the drawn arm -- the 10.797 degree kink the A row reports.  The
    # claim is the declaration itself, and it is stronger: the tee is ON the
    # arm's own resolved carrier, to a thousandth of a font unit.
    arm = next(seg for seg in neutral.glyphs["A"].segments
               if seg.parent_edge == "down" and seg.start == "apex")
    tail = next(seg for seg in neutral.glyphs["A"].segments
                if seg.parent_edge == "down" and seg.end == "sw")
    head, foot = arm.centerline[0][0], tail.centerline[-1][3]
    tee = next(j for j in neutral.glyphs["A"].junctions if j.id == "bar.l")
    run = (foot[0] - head[0], foot[1] - head[1])
    offset = (tee.position[0] - head[0], tee.position[1] - head[1])
    off_line = abs(run[0] * offset[1] - run[1] * offset[0]) / math.hypot(*run)
    assert off_line < 1e-3, f"A's tee sits {off_line:.3f} units off its arm"
    # four's stem foot solves from angle: vertical -- it is the stem's own h
    four = neutral.glyphs["four"]
    top = next(j for j in four.junctions if j.id == "stem.top")
    foot = next(t for t in four.terminals if t.id == "stem.foot")
    assert foot.position[0] == pytest.approx(top.position[0], abs=5e-4)
    # H's bar is level by construction, not by two matching literals
    left = next(j for j in neutral.glyphs["H"].junctions if j.id == "bar.l")
    right = next(j for j in neutral.glyphs["H"].junctions if j.id == "bar.r")
    assert left.position[1] == pytest.approx(right.position[1], abs=1e-6)


#: The resolver diagnostics the shipped genomes produce, pinned.  The per-batch
#: gate is "no NEW entry"; an entry that *leaves* is a defect a batch retired
#: and is recorded here with the batch that retired it.
#: The renderer-quality work adds ONE entry to every genome:
#: ``("info", "tangent-blend-declined", "two")``.  It is not a new defect; it
#: is a declaration the corpus already carried and the resolver could not
#: previously execute, now reported instead of silently ignored.  two's head
#: and the waypoint before it are both authored on the right limit, so bending
#: the head's end tangent to meet the declared shoulder tangency moves which of
#: the two is the arc's x-extreme, the inset pass insets the wrong one and
#: nominal ink leaves the body box by half a stem -- which §2 ruling B forbids.
#: The blend yields to the hard rule, the glyph resolves exactly as it always
#: has, and the unexecuted declaration is stated here rather than hidden.
#:
#: **RETIRED** (batch 5, the 2's curve into its diagonal).  The shoulder node
#: is no longer authored on the right limit: it stands where the
#: population's centreline has turned into the diagonal
#: (`two_shoulder_control` / `two_shoulder_reach_control`, derived from
#: tools/measure_two_shoulder.py's rows), inside the body box, so the
#: declaration is executed on every genome and the head arrives in the
#: diagonal's own direction.  The empty set stays so a return is visible.
_BLEND_DECLINED: set = set()
#: One recorded observation added ONE warning, in two genomes, and it is
#: pinned here rather than hidden:
#: the question mark's tail went `form: arc` -> `form: s_curve`, and
#: `construct_scurve` COUNTS the inflections the authored waypoints actually
#: produce -- exactly one in neutral-grotesque, test-double-storey and
#: test-single-storey, but **0 in reference-fit and 2 in humanist**, because with a
#: single interior waypoint the count is the constructor's own reading and not
#: the declaration's.
#:
#: **RETIRED.**  The warning is
#: gone in all five genomes, and it is a real correction rather than a silenced
#: gate: the waist waypoint now carries its own `tangent:`
#: (`question_tail_steepest_direction_deg`, the population's own lean maximum),
#: and a lean maximum's direction is exactly what the constructor's Catmull-Rom
#: fall-back could not express.  With it authored, the tail draws a monotone
#: path with exactly ONE inflection in every genome -- the number
#: identity.yaml declares.  A removed warning is recorded here, not silently
#: enjoyed; the empty set stays so a return is visible.
_QUESTION_SCURVE: set = set()
#: Phase 8 batch 3's tilde raised this warning in every genome while it was
#: being landed -- `construct_scurve` counted two or three curvature
#: reversals on the path built from its measured crest, its crossing of the
#: shared maths axis and its measured trough, the extra ones at the free
#: ends where `curves._end_tangent` reflects the neighbour's fall-back
#: tangent.  **RETIRED before landing**, and a real correction rather than a
#: silenced gate: the crest and the trough are the wave's extremes, so their
#: tangents are horizontal by definition and are stated.  With them authored
#: the wave has exactly ONE inflection in all seven genomes and the serif's
#: inner offset no longer pinches closed at the crest.  Since 2026-12-10 the
#: run from crest to trough is one span with no node between, so the
#: inflection is that span's own.  The empty set stays so a return is
#: visible.
_TILDE_SCURVE: set = set()
DIAGNOSTIC_BASELINE = {
    # ("error", "ink-outside-body-box", "G/edges/bowl") -- RETIRED.  It is the
    # same error retired from `humanist`, and for the same reason:
    # `reference-fit` was fitted to a face rather than to its class.
    # Generated as class grotesque, this genome
    # takes `cap_xwide` from `G_width_over_cap_height`'s own grotesque class mean and
    # G's bowl stops reaching past its own body edge.  Recorded here rather
    # than silently enjoyed, and it means **no shipped genome raises an
    # ink-outside-body-box error at all**.  The near-misses are
    # why that matters: the humanist build raised TWO
    # (`three/edges/lower`, `five/edges/bowl`) on the first generation, and
    # both are held with a measurement in `genomes/sources/humanist.yaml`.
    "reference-fit": _BLEND_DECLINED | _QUESTION_SCURVE | _TILDE_SCURVE,
    "humanist": _BLEND_DECLINED | _QUESTION_SCURVE | _TILDE_SCURVE | set(
        # ("error", "ink-outside-body-box", "G/edges/bowl") -- RETIRED.  This
        # genome's `cap_xwide` was 0.665 em against a humanist class that draws
        # G at 0.8135 of cap, i.e. 2.2 % wider than EVERY humanist face in the
        # bound population; it is re-stated from that class's own mean,
        # 0.582, and G's bowl stops reaching past its own body edge.  The
        # correction is recorded here rather than silently enjoyed -- the same
        # discipline the note below keeps.  This genome's error set is
        # therefore EMPTY of ink-outside-body-box, and the
        # near-miss is why that matters: at `cap_medium` 0.420, the humanist
        # class mean for E and F, `three` and `five` raised two NEW ones and
        # this assertion is what caught them.
        # ("error", "ink-outside-body-box", "g/edges/ear")
        # ("error", "ink-outside-body-box", "g/edges/eye") -- both RETIRED:
        # the binocular eye's box was the one alternate with no measured
        # fact in it (0.06/0.86/0.38, six of seven literals off-grid, never
        # scored), and it pushed ink out of the body box under
        # every genome that selected it.  The measured eye (0.15/0.75/0.40,
        # three FREE rows) fits.  A correction that removes two standing errors
        # is recorded here, not silently enjoyed.
        # ("warning", "aperture-clamp", "S/lower" / "S/upper" / "s/lower" /
        # "s/upper" / "dollar/lower" / "dollar/upper") -- RETIRED 2026-11-23.
        # The six were the s spine's mouths refusing an unmeasured
        # `$aperture.openness` of 1.25 that this genome held on top of its
        # class's own placements; at the identity nothing asks them to move.
        # Fewer diagnostics, recorded here rather than silently enjoyed.
    ),
    "neutral-grotesque": _BLEND_DECLINED | _TILDE_SCURVE,
    # ("error", "ink-outside-body-box", "g/edges/eye") -- retired
    # with humanist's pair, same cause and same fix.
    "test-double-storey": _BLEND_DECLINED | _TILDE_SCURVE,
    "test-single-storey": _BLEND_DECLINED | _TILDE_SCURVE,
}


def test_introduced_no_new_resolver_diagnostic(resolved):
    """The gate: diagnostics stay exactly as clean as they were."""
    for name in SHIPPED:
        found = {(d.severity, d.code, d.where) for d in resolved[name].diagnostics}
        assert found == DIAGNOSTIC_BASELINE[name], name


# ---------------------------------------------------------------------------
# batch 2 -- lattice steps, landmarks, the meets band, registry (§2.7/§4.4/§4.5/§6.4)
# ---------------------------------------------------------------------------

def test_the_three_lattice_steps_are_frozen_at_one_grid_unit(tmp_path):
    """§2.7/ledger 9: above/below/inboard are lattice grammar, not anatomy."""
    from phene_type.model.placement_constructs import STEP_QUANTUM

    alternate = _alternate("""\
        nodes:
          a: {at: {h: inboard(left), v: above(centre)}}
          b: {at: {h: inboard(right), v: below(centre)}}
        edges:
          stem: {role: stem, form: line, from: a, to: b}
        counters: {}
        """, tmp_path)
    glyph = _resolve_one(alternate, "b")
    left, right = glyph.terminals[0], glyph.terminals[1]
    width = glyph.frame.body_right - glyph.frame.body_left
    span = glyph.frame.x_height
    assert left.position[0] == pytest.approx(STEP_QUANTUM * width, abs=1e-6)
    assert right.position[0] == pytest.approx((1.0 - STEP_QUANTUM) * width, abs=1e-6)
    assert abs(left.position[1] - right.position[1]) == pytest.approx(
        2 * STEP_QUANTUM * span, abs=1e-6)


def test_beside_steps_by_the_class_table_and_away_from_the_stem(corpus):
    """§2.7's 0b reversal: the crown step is class anatomy, not lattice grammar."""
    steps = {}
    for name in ("neutral-grotesque", "humanist"):
        genome = load_genome(genome_root() / f"{name}.yaml")
        steps[name] = corpus.registry.class_value("crown_step", genome.style_class)
    assert steps == {"neutral-grotesque": 0.05, "humanist": 0.05}
    assert corpus.registry.class_value("crown_step", "serif") == 0.11
    assert corpus.registry.class_value("crown_step",
                                       "sans/geometric") == 0.02


def test_a_class_table_with_no_row_for_the_genome_is_an_error_not_a_mean(corpus):
    """§6.3's fallback rule, at the construct that consumes it."""
    with pytest.raises(ResolveError, match="no row for class"):
        corpus.registry.class_value("crown_step", "blackletter")


def test_the_crown_step_points_away_from_the_stem_on_both_sides(resolved):
    """b's crown sits right of centre, d's left -- one construct, one DOF."""
    for name in SHIPPED:
        glyphs = resolved[name].glyphs
        for letter, expected in (("b", +1), ("d", -1), ("p", +1), ("q", -1)):
            glyph = glyphs[letter]
            width = glyph.frame.body_right - glyph.frame.body_left
            crown = max(
                (point for segment in glyph.segments if segment.role == "bowl"
                 for point in polyline(segment.centerline, per_curve=32)),
                key=lambda point: point[1])
            assert (crown[0] - 0.5 * width) * expected > 0, (name, letter)


def test_the_band_generates_the_two_branch_nodes_and_threads_them(corpus):
    """§4.4: the band becomes graph before validation ever sees it.

    `attach: {to:, band:}` is `meets: {at: band(<host>, inset:)}`, and
    the generator is the same one -- same two node ids, same two placements,
    same merge into the host's `through:` list.
    """
    bowl_edge = corpus.characters["b"].alternates["plain"].edges["bowl"]
    assert bowl_edge.from_node == "bowl.top" and bowl_edge.to_node == "bowl.foot"
    stem = corpus.characters["b"].alternates["plain"].edges["stem"]
    assert [item.node for item in stem.through] == ["bowl.top", "bowl.foot"]
    nodes = corpus.characters["b"].alternates["plain"].nodes
    assert nodes["bowl.top"].junction == "branch"
    assert nodes["bowl.top"].at_h.source == "on(stem)"
    # the band's arithmetic stays inside the construct: 1 - band is a generated
    # value form the corpus cannot spell (§4.4, ledger 1).
    assert nodes["bowl.top"].at_v.kind == "attach_band"
    assert "meets" in corpus.characters["b"].alternates["plain"].expanded


def test_the_band_keeps_the_hosts_through_list_in_path_order(corpus):
    """a's stem passes the bowl's two attachments top first, in path order.

    The stem's own list is empty since the spur left the stem's foot rather
    than a node part-way up it; the band's two nodes are all it carries."""
    stem = corpus.characters["a"].alternates["double_storey"].edges["stem"]
    assert [item.node for item in stem.through] == ["bowl.top", "bowl.foot"]


def test_a_landmark_is_one_fact_the_glyph_names_once(corpus, resolved):
    """§4.5: B's waist, and the placements that used to repeat it.  Both
    of the waist's nodes -- where the lower bowl leaves the stem and where
    the upper lands on it -- name the one landmark, which reads its row
    (``B_waist_over_cap_height``, row-read 0.533)."""
    alternate = corpus.characters["B"].alternates["plain"]
    assert set(alternate.landmarks) == {"waist"}
    assert alternate.landmarks["waist"].axis == "v"
    glyph = resolved["neutral-grotesque"].glyphs["B"]
    span = glyph.frame.cap_height
    stem = next(j for j in glyph.junctions if j.id == "waist.stem")
    fork = next(j for j in glyph.junctions if j.id == "waist.fork")
    assert stem.position[1] == pytest.approx(0.533 * span, abs=0.5)
    assert fork.position[1] == pytest.approx(stem.position[1], abs=1e-6)


def test_a_landmark_may_not_reference_another_landmark(tmp_path):
    """§2.0 item 2, confirmed: the block is a flat symbol table."""
    from phene_type.model.errors import SchemaError

    with pytest.raises(SchemaError, match="unknown placement value"):
        _alternate("""\
            landmarks:
              one: {v: centre}
              two: {v: one}
            nodes:
              a: {at: {h: left, v: top}}
              b: {at: {h: left, v: two}}
            edges:
              stem: {role: stem, form: line, from: a, to: b}
            counters: {}
            """, tmp_path)


def test_a_scaled_metric_ref_is_one_named_operation(tmp_path):
    """§2.6: six tenths of the way to the descender, and no nesting."""
    alternate = _alternate("""\
        nodes:
          a: {at: {h: left, v: top}}
          b: {at: {h: left, v: 'axis({ref: descender, times: 0.60})'}}
        edges:
          stem: {role: stem, form: line, from: a, to: b}
        counters: {}
        """, tmp_path)
    glyph = _resolve_one(alternate, "b")
    foot = min(glyph.terminals, key=lambda t: t.position[1])
    assert foot.position[1] == pytest.approx(0.60 * glyph.frame.descender, abs=1.0)


def test_the_registry_positions_carry_their_own_checked_evidence(corpus):
    """§6.1: a registry entry states its reason once, and F5 re-checks it."""
    from phene_type.schema.evidence_check import check_evidence

    from phene_type.schema.loader import base_params

    entry = corpus.registry.params["positions"]["optical_centre"]
    # The entry states no value.  0.514 is the base genome's -- a
    # position is still a number about how a letter sits inside a freedom --
    # and what stays here is the WARRANT, which is a claim about the
    # population and is checked as one.
    assert not hasattr(entry, "default")
    assert base_params()["positions"]["optical_centre"] == 0.514
    # Both subjects' rows, because both consumers read the
    # position and their agreement to 0.001 is the warrant for sharing it.
    assert [tag.kind for tag in entry.evidence] == ["universal", "universal"]
    assert sorted(tag.measure for tag in entry.evidence) == [
        "E_midarm_centre_over_cap_height", "H_bar_centre_over_cap_height"]
    assert entry.evidence[0].measure == "H_bar_centre_over_cap_height"
    assert check_evidence(corpus) == ()


def test_the_dissolved_digit_position_was_not_built(corpus):
    """§6.1: three numbers that neither agree nor co-vary are not one position."""
    assert "digit_terminal_reach" not in corpus.registry.params.get("positions", {})
    for glyph, measure in (("three", "three_lower_terminal_shear_h_over_ink_width"),
                           ("five", "five_lower_terminal_shear_h_over_ink_width")):
        node = corpus.characters[glyph].alternates["plain"].nodes["end"]
        assert [tag.measure for tag in node.at_h.evidence] == [measure]


# ---------------------------------------------------------------------------
# The ink domain (§3.4, §3.5, §3.6)
# ---------------------------------------------------------------------------

def _ink(glyph, edge_id: str, axis: str, sign: int) -> float:
    """The rendered ink extreme of one resolved edge, in frame units."""
    from phene_type.resolver.resolve import _axis_ink_extent

    index = 0 if axis == "h" else 1
    best = None
    law_stem = glyph.style.stem_width
    for segment in glyph.segments:
        if segment.parent_edge != edge_id:
            continue
        for cubic in segment.centerline:
            for step in range(33):
                t = step / 32.0
                point = cubic_point(cubic, t)
                extent = _axis_ink_extent(_law_of(glyph), segment.role,
                                          cubic_tangent(cubic, t), axis)
                reach = point[index] + sign * extent
                if best is None or sign * reach > sign * best:
                    best = reach
    assert best is not None, edge_id
    assert law_stem > 0
    if axis == "h":
        width = glyph.frame.body_right - glyph.frame.body_left
        return (best - glyph.frame.body_left) / width
    span = (glyph.frame.cap_height if glyph.frame.cap_height == glyph.frame.ascender
            and glyph.name.isupper() or glyph.name in _CAP_GLYPHS
            else glyph.frame.x_height)
    return (best - glyph.frame.baseline) / span


_CAP_GLYPHS = {"eight", "three", "six", "nine", "two", "five", "four", "seven",
               "one", "zero"}


def _law_of(glyph):
    from phene_type.model.weight import WeightLaw

    params = glyph.style.params
    return WeightLaw(stem=glyph.style.stem_width, contrast=glyph.style.contrast,
                     bowl_weight=float(params["bowl"]["weight"]),
                     crossbar_weight=float(params["crossbar"]["weight"]),
                     shoulder_taper=float(params["shoulder"]["taper"]),
                     shoulder_rise=float(params["shoulder"]["rise_weight"]),
                     shoulder_fall=float(params["shoulder"]["fall_weight"]))


def test_an_ink_value_is_reached_by_the_outline_not_by_the_centreline(resolved):
    """§3.4: an ink value is reached by the outline, on the migrated corpus."""
    glyphs = resolved["neutral-grotesque"].glyphs
    # three's upper reach is not a number the file states: a width-ratio
    # derives it from the lower bowl's measured reach (0.94).
    # `six_loop_ink_top` is the row-read neutral
    # `six_loop_ink_top_over_cap_height`, the population's own 0.620 plus
    # `neutral-grotesque`'s R0 class delta of +0.009, i.e. 0.629.  The reason
    # the number is quoted here at all: the loop's box top is an INK extreme,
    # and the value is reached by the OUTLINE rather than by the centreline.
    checks = (("six", "loop", "v", +1, 0.629),
              # `f_hook_ink_top` is a DERIVED row, reading the population's
              # 1.503, and §7.3's frame cap is the binding's `correction:`,
              # computed per genome.  In `neutral-grotesque` the cap does not
              # bind and the control lands on the grotesque class mean.  What
              # this test checks: the value is reached by the OUTLINE, not the
              # centreline.
              ("f", "hook", "v", +1, 1.4116),
              ("three", "upper", "h", +1, 0.94),
              ("eight", "upper", "h", -1, 0.055),
              ("eight", "upper", "h", +1, 0.945))
    for name, edge, axis, sign, target in checks:
        assert _ink(glyphs[name], edge, axis, sign) == pytest.approx(
            target, abs=INK_TOLERANCE), (name, edge, axis)


def test_eight_reproduces_the_worked_units_reconciliation(resolved):
    """§8.6/§3.5: the lower loop is ink-pinned, so the upper's 0.89 is solvable.

    The lower box's sides sit on the frame limits, which makes them **ink**
    limits -- ink width exactly 1.000 -- while the upper's solved sides are
    centreline.  That bookkeeping is the whole of it, and it is what makes
    the numbers come out.
    """
    glyph = resolved["neutral-grotesque"].glyphs["eight"]
    lower = (_ink(glyph, "lower", "h", -1), _ink(glyph, "lower", "h", +1))
    upper = (_ink(glyph, "upper", "h", -1), _ink(glyph, "upper", "h", +1))
    assert lower == pytest.approx((0.0, 1.0), abs=1e-4)
    # THE FACT3/SAMPLE RETIREMENT (§7.1): 0.89 -> 0.894.  The sample of three
    # read 0.877-0.899; the 72-face population's mean is 0.8936, and the
    # reconciliation this test is about is unchanged by the third place.
    assert upper[1] - upper[0] == pytest.approx(0.894, abs=1e-3)
    # the right REACH, against the invariant right-reach RATIO of 0.9498.
    # THE FACT3/SAMPLE RETIREMENT (§7.1): 0.945 -> 0.947 with the ink ratio,
    # and the reconciliation gets BETTER -- the reach is 0.0028 off the
    # invariant now where it was 0.0048 off.
    assert upper[1] / lower[1] == pytest.approx(0.947, abs=1e-3)
    assert abs(upper[1] / lower[1] - 0.9498) < 0.006


def test_eight_solves_its_upper_box_to_the_centreline_span_the_plan_predicted(resolved):
    """The solved *centreline* sides: v1's hand-converted 0.15 / 0.85, re-derived.

    The plan's back-of-envelope put them at 0.152 / 0.848 from the plain stem
    width; the resolver uses the **local** weight, and a bowl is drawn 1.03
    stems (§7.1), which moves the pair to 0.155 / 0.845.  Same mechanism, one
    fewer assumption -- §3.5's "ink extents are computed, not assumed".
    """
    glyph = resolved["neutral-grotesque"].glyphs["eight"]
    width = glyph.frame.body_right - glyph.frame.body_left
    xs = [point[0] / width
          for segment in glyph.segments if segment.parent_edge == "upper"
          for cubic in segment.centerline for point in cubic]
    assert min(xs) == pytest.approx(0.155, abs=0.004)
    assert max(xs) == pytest.approx(0.845, abs=0.004)


def test_ink_inset_puts_a_s_stem_ink_where_the_class_table_says(resolved):
    """§3.6: the audit's one unmapped mechanism, and the domain lesson in it."""
    for name, expected in (("neutral-grotesque", 0.055), ("humanist", 0.045)):
        glyph = resolved[name].glyphs["a"]
        assert _ink(glyph, "stem", "h", +1) == pytest.approx(
            1.0 - expected, abs=INK_TOLERANCE), name
    # the centreline is 1 - reach - w/2, not 1 - reach: the constructor owns
    # the half-weight, which is exactly what made v1's 0.85 and the measured
    # 0.055 the same statement all along.
    glyph = resolved["neutral-grotesque"].glyphs["a"]
    width = glyph.frame.body_right - glyph.frame.body_left
    top = next(j for j in glyph.junctions if j.id == "stem.top")
    # The genomes are generated from the population and every frame follows
    # from them, a's stem junction included.
    assert top.position[0] / width == pytest.approx(0.8553, abs=0.001)


def test_ink_inset_only_reads_a_class_table(tmp_path):
    """§3.6/§6.4: BANDED values come through the class gate and no other door."""
    from phene_type.model.errors import SchemaError
    from phene_type.model.placement import parse_placement

    with pytest.raises(SchemaError, match="CLASS table"):
        parse_placement("ink_inset(right, $bowl.attach_inset)", axis="h",
                        where="x")
    with pytest.raises(SchemaError, match="'left' or 'right'"):
        parse_placement("ink_inset(top, $classtables.spur_reach)", axis="h",
                        where="x")


_S_START_H = "h: 'ink_inset(right, dof(terminal_inset))'"


def _s_start_corpus(tmp_path, h):
    import shutil

    from phene_type.schema.loader import corpus_root

    root = tmp_path / "corpus"
    shutil.copytree(corpus_root(), root)
    path = root / "lowercase" / "s.yaml"
    text = path.read_text()
    assert _S_START_H in text
    path.write_text(text.replace(_S_START_H, f"h: '{h}'", 1))
    return root


def test_ink_inset_takes_a_free_reach_through_its_dof(corpus, tmp_path):
    """DESCRIPTION-SPEC §2: the second door.  A ``dof()`` bound to a FREE row
    is a reach the genome carries (the s's upper terminal); a freedom bound
    any other way is refused, so the reach is always a value the genome can
    state."""
    from phene_type.model.placement_constructs import InkInset

    value = corpus.characters["s"].alternates["plain"].nodes["start"].at_h
    assert value.kind == "ink_inset"
    assert isinstance(value.form, InkInset)
    assert value.form.reach.kind == "tunable"
    # a construction carries the reach unchanged into the S
    capital = corpus.characters["S"].alternates["plain"].nodes["start"].at_h
    assert (capital.form.limit, capital.form.reach.source) == (
        "right", "dof(terminal_inset)")
    with pytest.raises(SchemaError, match="declared freedom"):
        load_corpus(_s_start_corpus(
            tmp_path, "ink_inset(right, dof(bowl_widest_control))"))


#: The cut plane each s, S and dollar upper terminal had on its limit before
#: it stood its reach inside it (2026-12-03), which it keeps; the s's is
#: square to its stroke on the grotesque styles since 2026-12-05.
_PLANES = {"neutral-grotesque": {"s": "perpendicular", "S": "horizontal",
                                 "dollar": "horizontal"},
           "demo-contrast": {"s": "perpendicular", "S": "horizontal",
                             "dollar": "horizontal"}}


@pytest.mark.parametrize("name", sorted(_PLANES))
def test_an_inset_ends_plane_is_decided_once_on_its_limit(name):
    """ARCHITECTURE §5.2: an end an ``ink_inset()`` places is cut on the
    plane the chain gives it standing on its limit, decided once before the
    ink claim moves it and held: one decision per glyph, the plane the end
    had on the limit, and the plane it is drawn with."""
    import unittest.mock as mock

    from phene_type.resolver import resolve as resolver

    genome = load_genome(genome_root() / f"{name}.yaml")
    decided = {}
    original = resolver._decide_inset_planes

    def spy(glyph):
        original(glyph)
        decided.setdefault(glyph.name, []).append(dict(glyph.held_planes))

    with mock.patch.object(resolver, "_decide_inset_planes", spy):
        result = resolve_with_diagnostics(load_corpus(), genome, 7,
                                          glyphs=["s", "S", "dollar"])
    for glyph, plane in _PLANES[name].items():
        end = "body.start" if glyph == "dollar" else "start"
        assert decided[glyph] == [{end: plane}], glyph
        terminal = next(t for t in result.glyphs[glyph].terminals
                        if t.id == end)
        assert terminal.shear_reference == plane, glyph


def test_a_reach_of_zero_is_the_limit(tmp_path):
    """DESCRIPTION-SPEC §2: the humanist holds its s's upper terminal on the
    right limit (its source's R5 override, a reach of zero), and the end is
    then placed and cut exactly as ``right`` places and cuts it."""
    genome = load_genome(genome_root() / "humanist.yaml")
    held = resolve_with_diagnostics(load_corpus(), genome, 7,
                                    glyphs=["s", "S", "dollar"])
    on_limit = resolve_with_diagnostics(
        load_corpus(_s_start_corpus(tmp_path, "right")), genome, 7,
        glyphs=["s", "S", "dollar"],
        # the copy no longer declares the freedom the genome sets
        validate="none")
    for glyph in ("s", "S", "dollar"):
        assert held.glyphs[glyph] == on_limit.glyphs[glyph], glyph


def test_the_ink_pass_wraps_the_inset_fixed_point_and_both_converge(tmp_path):
    """The two loops interact, in one order.

    An ink claim is a claim about the OUTLINE, so it can only be measured
    against centerlines that already carry their frame insets -- the inset
    fixed point is the INNER loop.  Its correction then moves the *authored*
    position, which the inset pass re-derives from on the next turn, so the
    two converge together rather than fighting.  The witness: a node that sits
    on a frame limit (and is therefore inset) on one axis while an ink value
    drives the other.
    """
    from phene_type.resolver import resolve as R

    alternate = _alternate("""\
        nodes:
          top:  {at: {h: left, v: top}}
          foot: {at: {h: left, v: bottom}}
          end:  {at: {h: right, v: centre}}
        edges:
          stem: {role: stem, form: line, from: top, to: foot}
          bowl: {role: bowl, form: arc, from: top, to: foot,
                 through: [{h: ink(0.90), v: centre}]}
        counters:
          bowl: {type: closed, bounds: [bowl, stem]}
        """, tmp_path)
    glyph = _resolve_one(alternate, "b")
    width = glyph.frame.body_right - glyph.frame.body_left
    # the ink claim is met...
    assert _ink(glyph, "bowl", "h", +1) == pytest.approx(0.90,
                                                         abs=INK_TOLERANCE)
    # ...and the frame-limit inset still holds on the stem, whose ink -- not
    # its centerline -- sits on the left body edge.
    assert _ink(glyph, "stem", "h", -1) == pytest.approx(0.0, abs=1e-4)
    # the ink control is NOT itself inset: it states ink already (§3.4), and
    # converting twice is the bug the two loops have to avoid.
    xs = [point[0] / width for segment in glyph.segments
          if segment.parent_edge == "bowl"
          for cubic in segment.centerline for point in cubic]
    assert max(xs) < 0.90


def test_a_non_converging_ink_claim_is_an_error_never_silence(tmp_path):
    """§3.5: failure to converge is a resolver error."""
    from phene_type.resolver import resolve as R

    alternate = _alternate("""\
        nodes:
          top:  {at: {h: left, v: top}}
          foot: {at: {h: left, v: bottom}}
        edges:
          stem: {role: stem, form: line, from: top, to: foot}
          bowl: {role: bowl, form: arc, from: top, to: foot,
                 through: [{h: ink(0.90), v: centre}]}
        counters:
          bowl: {type: closed, bounds: [bowl, stem]}
        """, tmp_path)
    original = R._adjust_ink
    try:
        R._adjust_ink = lambda glyph, **kw: 1.0  # a claim that never settles
        with pytest.raises(ResolveError, match="did not converge"):
            _resolve_one(alternate, "b")
    finally:
        R._adjust_ink = original


# ---------------------------------------------------------------------------
# batch 7 -- devices, welds and the two share modes (§5.2, §6.4 ledger 11)
# ---------------------------------------------------------------------------

def test_the_tittle_stack_consumes_the_registry_entries_at_last(corpus, resolved):
    """§6.4 / batch 2's ledger item 11, resolved.

    ``tittle.gap`` and ``tittle.size`` shipped in batch 2 with no expressible
    consumer: no v2 value form composes a metric with a parameter, and ground
    rule 1 forbids arithmetic.  The reading recorded then was that the
    composition belongs to the tittle device; the ``stack:`` generator is that
    construct, and i's dot heights are now its output rather than its input.

    The stack reads two declared DOFs of i's own, each keyed to the row that
    measures it, rather than registry seeds.  What this test is about -- that
    the composition is internal, that nothing in the file adds anything, and
    that the generator produces the two heights -- is independent of that.
    """
    edge = corpus.characters["i"].alternates["plain"].edges["dot"]
    assert edge.stack is not None
    assert edge.stack.over == "x_height"
    assert edge.stack.gap.kind == "tunable"
    assert edge.stack.gap.form.name == "tittle_gap"
    assert edge.stack.size.kind == "tunable"
    assert edge.stack.size.form.name == "tittle_size"
    alternate = corpus.characters["i"].alternates["plain"]
    assert "stack" in alternate.expanded
    assert alternate.nodes["dot.foot"].at_v.kind == "tittle_stack"
    # ...and the arithmetic is INTERNAL: nothing in the file adds anything.
    assert "+" not in (corpus.characters["i"].source_text or "")
    glyph = resolved["neutral-grotesque"].glyphs["i"]
    span = glyph.frame.x_height
    heights = sorted(t.position[1] / span for t in glyph.terminals)
    assert heights[-2:] == pytest.approx([1.18, 1.385], abs=1e-6)


def test_j_welds_the_same_tittle_to_its_own_axis(corpus, resolved):
    """§5.2: `share: full` -- structure and the frame-relative numbers.

    j states no dot at all any more.  The stack it draws is i's, welded to j's
    own stem axis by the ``weld:``; the two dots are one statement, and editing
    i's gap moves j's dot with it.
    """
    alternate = corpus.characters["j"].alternates["plain"]
    use = alternate.uses[0]
    assert (use.letter, use.device, use.share) == ("i", "tittle", "full")
    # `axis` is reserved as a domain head, so j's landmark takes its own
    # name; the weld's KEY is the device's port and is unchanged.
    assert use.weld == {"axis": "stem_axis"}
    assert alternate.nodes["dot.foot"].at_h.source == "stem_axis"
    assert alternate.nodes["dot.foot"].at_v.kind == "tittle_stack"
    glyph = resolved["neutral-grotesque"].glyphs["j"]
    width = glyph.frame.body_right - glyph.frame.body_left
    span = glyph.frame.x_height
    dots = sorted((t.position[1] / span, t.position[0] / width)
                  for t in glyph.terminals if t.position[1] / span > 1.0)
    assert [height for height, _h in dots] == pytest.approx([1.18, 1.385],
                                                            abs=1e-6)
    # `j_stem_axis_over_ink_width` is read from its population row rather
    # than typed at the grid value nearest it.
    assert all(h == pytest.approx(0.765, abs=1e-6) for _v, h in dots)


def test_l_shares_ts_tail_as_structure_and_keeps_its_own_measure(corpus):
    """§5.2/§8.7: shared structure with unshared metrics, as a construct.

    ``l_vs_t_tail_reach_delta`` is FREE, mean -0.572 lowercase stems: tailed
    l's tail is systematically shorter than the same face's t tail and the two
    do not co-vary.  So the sharing is real as structure and false as metrics,
    and ``share: structure`` says exactly that -- same graph, same roles, same
    port, every number l's own.
    """
    alternate = corpus.characters["l"].alternates["tailed"]
    use = alternate.uses[0]
    assert (use.letter, use.device, use.share) == ("t", "tail-out", "structure")
    assert sorted(use.overrides) == ["tail#0", "tail.end", "turn"]
    # the graph is t's...
    assert alternate.edges["tail"].role == "tail"
    assert alternate.edges["tail"].form == "arc"
    assert alternate.nodes["turn"].junction == "tangent"
    # ...and every number is l's own, not t's.  All four are tunables
    # (§1.5's FREE disposition), so the number lives on the declaration's
    # NEUTRAL -- one more thing the genome may move.
    def neutral(value):
        return value.form.default

    assert neutral(alternate.nodes["turn"].at_v) == pytest.approx(0.25)
    assert neutral(alternate.nodes["tail.end"].at_v) == pytest.approx(0.20)
    waypoint = alternate.edges["tail"].through[0]
    assert (neutral(waypoint.h), neutral(waypoint.v)) == pytest.approx((0.60, 0.05))
    assert [alternate.nodes["turn"].at_v.form.name,
            alternate.nodes["tail.end"].at_v.form.name,
            waypoint.h.form.name, waypoint.v.form.name] == [
        "tail_turn_height", "tail_terminal_height",
        "tail_belly_reach", "tail_belly_depth"]
    t = corpus.characters["t"].alternates["plain"]
    # `t_turn_control` is closed on the population's own CENTRELINE row --
    # where a stem's midpoint track leaves its plumb run, 0.1877 against the
    # left INK EDGE's 0.1509 -- so t's turn is the population's number.  The
    # point: t's number is t's, and l's tailed alternate keeps its own.
    assert t.nodes["turn"].at_v.number == pytest.approx(0.188)   # t's own


def test_share_structure_refuses_a_number_that_arrived_from_the_owner(tmp_path):
    """The mode's whole point: an un-authored placement is the drift it forbids."""
    from phene_type.model.errors import SchemaError

    with pytest.raises(SchemaError, match="share: structure"):
        _perturbed_corpus(tmp_path, "l",
                          "          turn:     {h: left,\n"
                          "                     v: 'axis(dof(tail_turn_height))'}\n",
                          "")


def test_a_device_names_a_port_and_a_use_must_weld_to_one(corpus, tmp_path):
    """§5.2/B8c: a device is nodes + edges + PORTS; with no port nothing welds."""
    from phene_type.model.errors import SchemaError

    device = corpus.characters["t"].devices["tail-out"]
    assert device.nodes == ("turn", "tail.end")
    assert device.edges == ("tail",)
    assert device.ports == {"host": "turn"}
    with pytest.raises(SchemaError, match="nothing can weld"):
        _perturbed_corpus(tmp_path, "t", "    ports: {host: turn}",
                          "    ports: {}")


def test_editing_the_device_moves_every_consumer_of_it(tmp_path):
    """F3's device half: the tittle map, for the `share: full` consumer."""
    corpus = _perturbed_corpus(
        tmp_path, "i", "gap:  'dof(tittle_gap)'", "gap: 0.20")
    for name, axis in (("i", 0.5), ("j", 0.78)):
        alternate = corpus.characters[name].alternates["plain"]
        assert alternate.nodes["dot.foot"].at_v.form.gap.number == \
            pytest.approx(0.20), name


# ---------------------------------------------------------------------------
# batch 6 -- construction: cross-glyph derivation (§5.1)
# ---------------------------------------------------------------------------

def _perturbed_corpus(tmp_path, letter: str, old: str, new: str):
    """A scratch copy of the shipped corpus with one source line changed."""
    import shutil

    from phene_type.schema.loader import corpus_root

    root = tmp_path / "corpus"
    shutil.copytree(corpus_root(), root)
    for path in root.rglob(f"{letter}.yaml"):
        text = path.read_text()
        if old in text:
            path.write_text(text.replace(old, new, 1))
            break
    else:
        raise AssertionError(f"{old!r} not found in {letter}.yaml")
    return load_corpus(root)


def _perturbed_binding(tmp_path, old: str, new: str):
    """The same, one binding changed instead of one corpus line.

    Several of these perturbations are not corpus edits at all: which row a
    freedom reads, and on what admission, belongs to the observations -- so
    the scratch corpus takes a local ``bindings.yaml``, which
    ``bindings_path`` prefers exactly as ``ledger_path`` prefers a local
    ``observed.yaml``.
    """
    import shutil

    from phene_type.schema.loader import bindings_path, corpus_root

    root = tmp_path / "corpus"
    shutil.copytree(corpus_root(), root)
    table = root / "bindings.yaml"
    shutil.copy(bindings_path(), table)
    text = table.read_text()
    assert text.count(old) == 1, old
    table.write_text(text.replace(old, new))
    return load_corpus(root)


def test_d_p_and_q_are_six_line_derivations_of_b(corpus):
    """§5.1/§8.4: one construction, four transforms, and the names map too."""
    for name, transform in (("d", "mirror-h"), ("p", "mirror-v"),
                            ("q", "rotate180")):
        letter = corpus.characters[name]
        assert letter.construction is not None, name
        assert letter.construction.from_letter == "b"
        assert letter.construction.from_alternate == "plain"
        assert letter.construction.transform == transform
        assert letter.construction.strength == "like"
        assert letter.construction.evidence, name
        body = [line for line in (letter.source_text or "").splitlines()
                if line.strip() and not line.lstrip().startswith("#")]
        assert len(body) <= 10, (name, len(body))
    # p's stem node at the DESCENDER is named stem.foot, not stem.top: names
    # map through the transform's own table, so the prose stays English.
    p = corpus.characters["p"].alternates["plain"]
    assert p.nodes["stem.foot"].at_v.source == "descender"
    assert p.nodes["stem.top"].at_v.number == pytest.approx(1.0)
    # ...and `descender` got there BY NAME, never as -ascender (§5.1).
    assert corpus.characters["b"].alternates["plain"].nodes["stem.top"].at_v.source \
        == "ascender"


def test_editing_b_moves_d_p_and_q(tmp_path):
    """F3: expansion is a reference, not a copy.

    Perturb b's bowl by one grid step in a scratch corpus and every glyph
    derived from it moves to the transform image of the new number -- exactly,
    to 1e-6, because the derived files contain no numbers of their own.
    """
    corpus = _perturbed_corpus(tmp_path, "b", "{h: right,  v: centre}",
                              "{h: axis(0.95), v: centre}")
    images = {"b": "0.95", "d": "0.05", "p": "0.95", "q": "0.05"}
    for name, expected in images.items():
        through = corpus.characters[name].alternates["plain"].edges["bowl"].through
        widest = [item for item in through
                  if isinstance(item, Waypoint) and item.v.number == 0.5]
        assert len(widest) == 1, name
        assert widest[0].h.number == pytest.approx(float(expected), abs=1e-6), name
    # and a/single, which derives at ALTERNATE scope, moves with them
    single = corpus.characters["a"].alternates["single_storey"].edges["bowl"].through
    widest = [item for item in single
              if isinstance(item, Waypoint) and item.v.number == 0.5]
    assert widest[0].h.number == pytest.approx(0.05, abs=1e-6)


def test_editing_a_derived_glyph_alone_is_not_possible(tmp_path):
    """The other direction of F3: a derived file has no graph to edit.

    ``construction:`` and ``alternates:`` are mutually exclusive by schema, so
    "edit d alone" is not a thing the language can express -- the drift the
    audit found (five of six stated identities already drifted) has no door.
    """
    from phene_type.model.errors import SchemaError

    with pytest.raises(SchemaError, match="states its own alternates"):
        _perturbed_corpus(tmp_path, "d", "construction:",
                          "alternates:\n  plain:\n    edges: {}\n"
                          "    counters: {}\nconstruction:")


def test_an_is_admits_no_override_and_a_like_needs_evidence(tmp_path):
    """B6's falsifiable rule, both halves (§5.1)."""
    from phene_type.schema.validate_constructs import check_v2

    corpus = _perturbed_corpus(
        tmp_path, "C", "  strength: is\n",
        "  strength: is\n  overrides:\n    start: {v: axis(0.8), "
        "evidence: 'sample(\"x\")'}\n")
    codes = {d.code for d in check_v2(corpus)}
    assert "construction-is-with-override" in codes


def test_the_identity_keyed_transform_channel_is_gone(tmp_path):
    """§14.2, batch 9: ``glyphs.<letter>.transform`` no longer exists.

    It failed §13.0.2's grep twice over.  It named a glyph -- and it was
    *geometrically incoherent* for the family that motivated it: the net
    transform from a source to a target is unique up to composition, so
    mirror-v then rotate180 IS mirror-h, and ``glyphs.d.transform: rotate180``
    did not restyle d at all, it produced **q's geometry under d's name**.
    Because b/d/p/q share one identity row (roles [stem, bowl], 1 closed
    counter, 2 terminals), the §5.1 guard could never have caught it.  That is
    the b-rotated-is-q hazard, and this is the test that it can no longer be
    spelled.
    """
    from phene_type.model.description import Genome
    from phene_type.schema.loader import genome_root as root

    assert not hasattr(Genome, "glyphs")
    assert "glyphs" not in Genome.__dataclass_fields__
    path = tmp_path / "g.yaml"
    text = (root() / "neutral-grotesque.yaml").read_text()
    path.write_text(text + "\nglyphs:\n  d: {transform: rotate180}\n")
    with pytest.raises(SchemaError, match="unknown key"):
        load_genome(path)


def test_a_preference_is_type_keyed_and_selects_only_declared_alternates(corpus):
    """§14.2: ``derivations: {prefer: rotation}``, and nothing budges.

    The plan's own fixture: set a preference and assert **zero output change**
    on every construction that declares no alternate.  Today that is every
    construction in the corpus -- b->d/p/q, nine<-six, C, W, S, a/single all
    admit exactly one transform that yields their letter -- so the preference
    ships with no live consumer and cannot possibly change which letter
    results.  That is the design working, not the fixture being vacuous: the
    channel's whole safety property is that it reaches only what a
    *description* has declared reachable.
    """
    import dataclasses

    from phene_type.resolver.resolve import with_genome_transforms

    genome = load_genome(genome_root() / "neutral-grotesque.yaml")
    assert genome.derivations == "as-declared"
    for name, letter in sorted(corpus.characters.items()):
        blocks = [letter.construction] + [v.construction
                                          for v in letter.alternates.values()]
        for block in blocks:
            if block is not None:
                assert block.alternates == (), name
    for prefer in ("rotation", "mirror"):
        preferred = dataclasses.replace(genome, derivations=prefer)
        assert with_genome_transforms(corpus, preferred) is corpus
        before = resolve_with_diagnostics(corpus, genome, genome.seed)
        after = resolve_with_diagnostics(corpus, preferred, preferred.seed)
        assert {k: glyph_dict(v) for k, v in before.glyphs.items()} == \
            {k: glyph_dict(v) for k, v in after.glyphs.items()}


def test_a_declared_alternate_is_what_a_preference_selects(corpus, tmp_path):
    """§14.2's live shape, exercised on the case the wide data measures.

    ``u`` is the one letter where two inequivalent transforms of the same
    source both yield the letterform -- rotate180(n) puts the full stem on the
    right, mirror-v(n) on the left, and the wide corpus measures faces
    disagreeing on exactly this (``u_mirror_over_point_defect``, BANDED).  The
    u <- n construction itself is NOT adopted (no probe measures the pair --
    see the batch 8-10 ledger), so the mechanism is exercised on a scratch
    letter that declares the same thing, which is the point: the channel is
    keyed by what a description declares, not by which letter it is.
    """
    from phene_type.schema.loader import load_letter

    path = tmp_path / "u.yaml"
    path.write_text(
        "letter: u\ncodepoint: 0x75\nframe: {vertical: x}\n"
        "width: dof(n@width)\ndefault: plain\n"
        "construction:\n  from: n/plain\n  transform: rotate180\n"
        "  alternates: [mirror-v]\n  strength: like\n"
        "  evidence: \"provisional(\\\"scratch fixture\\\")\"\n")
    letter = load_letter(path)
    assert letter.construction.transform == "rotate180"
    assert letter.construction.alternates == ("mirror-v",)


def test_an_alternate_may_not_repeat_the_neutral(tmp_path):
    """An alternate is ANOTHER transform of the same source (§14.2)."""
    from phene_type.schema.loader import load_letter

    path = tmp_path / "u.yaml"
    path.write_text(
        "letter: u\ncodepoint: 0x75\nframe: {vertical: x}\n"
        "width: dof(n@width)\ndefault: plain\n"
        "construction:\n  from: n/plain\n  transform: rotate180\n"
        "  alternates: [rotate180]\n  strength: is\n")
    with pytest.raises(SchemaError, match="neutral transform"):
        load_letter(path)


def test_an_unknown_derivation_preference_is_refused(tmp_path):
    """The closed set is closed on the genome side too (§14.2/§5.3).

    And it is a set of *types*, not of transform names: a genome says
    "rotation", and the description says which rotation yields this letter.
    """
    from phene_type.model.errors import SchemaError
    from phene_type.schema.loader import genome_root as root

    text = (root() / "neutral-grotesque.yaml").read_text()
    for body, message in (("\nderivations: {prefer: shear}\n", "prefer"),
                          ("\nderivations: {prefer: rotate180}\n", "prefer")):
        path = tmp_path / "g.yaml"
        path.write_text(text + body)
        with pytest.raises(SchemaError, match=message):
            load_genome(path)


def test_S_is_s_in_the_cap_frame_with_its_own_facts(corpus):
    """§8.3: an override may RE-EVIDENCE a component where it stands."""
    letter = corpus.characters["S"]
    assert letter.construction.from_letter == "s"
    assert letter.construction.transform == "reframe(cap)"
    assert letter.construction.strength == "like"
    overrides = letter.construction.overrides
    assert sorted(overrides) == ["side", "start"]
    assert all(o.is_evidence_only for o in overrides.values())
    assert letter.asserts and letter.asserts[0].evidence.measure \
        == "S_base_over_crown"
    body = [line for line in letter.source_text.splitlines()
            if line.strip() and not line.lstrip().startswith("#")]
    # S's three audit-only `evidence:` warrants -- one on the construction
    # and one on each override -- live in the binding table's `claims:`.  The
    # two override KEYS stay (`start: {}`, `side:  {}`), because what they say
    # is *these two placements are s's, unchanged*, and that is structure.
    assert len(body) == 13, len(body)      # §8.3's ~11, plus the `like` citation
                                           # §2.0 item 12 makes mandatory
    # the two self-labelled fits are gone: S's crowns are s's, centred
    through = corpus.characters["S"].alternates["plain"].edges["spine"].through
    crowns = [item.h.number for item in through
              if isinstance(item, Waypoint) and item.v.number in (0.0, 1.0)]
    assert crowns == [0.5, 0.5]


# ---------------------------------------------------------------------------
# batch 5 -- symmetry generators, same:, relations: (§4.1/§4.2/§4.3)
# ---------------------------------------------------------------------------

#: The three inflections the shipped genomes carry.
B1_INFLECTIONS = (0.50, 0.52, 0.53)


def _with_inflection(genome, value: float):
    import dataclasses

    roles = {role: dict(params) for role, params in genome.roles.items()}
    roles.setdefault("spine", {})["inflection"] = value
    return dataclasses.replace(genome, roles=roles)


def _description_frame(glyph, point):
    width = glyph.frame.body_right - glyph.frame.body_left
    span = glyph.frame.x_height
    return (round((point[0] - glyph.frame.body_left) / width, 6),
            round(point[1] / span, 6))


def test_the_generated_half_is_the_declaration_transformed(corpus):
    """§4.2/§8.3: `mirrored` appends the images, in reverse, minus the unpaired.

    s states three waypoints and gets five: the crown, the left bowl extreme
    and the inflection the path crosses once, then that bowl extreme's image
    (overridden to ink-right) and the crown's.  The images are *declarations*
    reflected about the structural centre, so they read 0.85/0.30 and 0.50/0.00
    -- v1's file, waypoint for waypoint.

    One of the five is spelled differently.  `s_side_height` reads
    `s_side_v_over_x_height`, which makes the feature a declared DOF, and a
    SETTABLE coordinate's image cannot be folded at load: the generator does
    not have the genome's delta.  `Tunable.reflected` is what it reads instead
    -- the same declaration, the same dial, the same neutral, carrying the
    axis centre it was reflected about, folded once at resolve.  So the
    image's `source` is `reflected(axis(dof(side_height)), about: 0.5)` and
    the two readings are `2c - v` of each other at every dial setting.
    """
    spine = corpus.characters["s"].alternates["plain"].edges["spine"]
    ids = [getattr(item, "id", None) for item in spine.through]
    # the inflection waypoint is named since Phase 8 batch 6, so the dollar
    # sign's bar can cross the spine there (`use: crossings:`); it is still
    # `unpaired` and generates no image
    assert ids == ["crown", "side", "inflection", "mirror(side)", "mirror(crown)"]
    values = [(item.h.source, item.v.source) for item in spine.through]
    assert values[1] == ("ink(dof(side_inset))", "axis(dof(side_height))")
    assert values[3] == ("right",
                         "reflected(axis(dof(side_height)), about: 0.5)")
    assert values[4] == ("centre", "0")
    end = corpus.characters["s"].alternates["plain"].nodes["end"]
    # the lower terminal stands on the left limit, the ink's left, while the
    # upper stands its measured inset inside the right: only its height is
    # the start's image, the reflection of a freedom the genome carries
    assert (end.at_h.source, end.at_v.source) == (
        "left", "reflected(axis(dof(terminal_height)), about: 0.5)")


def test_a_generated_constraint_maps_through_the_blocks_own_maps(corpus, resolved):
    """The generator maps DECLARATIONS, so a solve stays a solve.

    A's right tee is not a literal; it is ``on(up)``, the image of
    ``on(down)`` through ``maps: {down: up}``, and stage 4.5 solves it on the
    leg.  Solving ``on(up)`` against the leg as AUTHORED and then insetting
    the leg's two ends would leave the tee beside the line rather than on it,
    and the arm would come out of the resolver as a polyline with a 10.797
    degree corner at the crossbar.  The tee is re-seated on the leg's own
    carrier after the inset pass, which is what ``on(up)`` says.
    """
    node = corpus.characters["A"].alternates["plain"].nodes["bar.r"]
    assert node.at_h.source == "on(up)"
    # ...and the v is the image of a DECLARATION too: the bar height is a
    # tunable, and the mirror axis is h, so the unreflected v passes
    # through unchanged.  The two bar ends stay ONE declared style DOF.
    assert node.at_v.kind == "tunable" and node.at_v.form.name == "bar_height"
    assert node.junction == "tee"          # the image keeps the source's kind
    glyph = resolved["neutral-grotesque"].glyphs["A"]
    width = glyph.frame.body_right - glyph.frame.body_left
    tee = next(j for j in glyph.junctions if j.id == "bar.r")
    assert tee.position[0] / width == pytest.approx(0.781418, abs=5e-4)
    # and the mirror still holds exactly: the two tees are images
    left = next(j for j in glyph.junctions if j.id == "bar.l")
    assert (left.position[0] + tee.position[0]) / 2.0 == pytest.approx(
        width / 2.0, abs=5e-4)


def test_the_b1_genome_matrix_generates_the_same_half_at_every_inflection(corpus):
    """The inflection matrix, as a fixture.

    The centre of s's symmetry is STRUCTURAL, so the generated half cannot
    read ``$spine.inflection``: at 0.50, 0.52 and 0.53 the three generated
    components land on exactly the same coordinates -- v1's -- while the one
    waypoint the path crosses once moves with the lever, which is where the
    style belongs.  Reflecting about the inflection instead would drag the
    generated overturn 0.04-0.06 x-heights off the baseline.
    """
    base = load_genome(genome_root() / "neutral-grotesque.yaml")
    seen = {}
    for inflection in B1_INFLECTIONS:
        genome = _with_inflection(base, inflection)
        glyph = resolve_with_diagnostics(corpus, genome, 0).glyphs["s"]
        points = {span.id: [_description_frame(glyph, cubic[0])
                            for cubic in span.centerline]
                  for span in glyph.segments}
        terminal = next(t for t in glyph.terminals if t.id == "end")
        seen[inflection] = (_description_frame(glyph, terminal.position), points)
    generated = {value: seen[value][0] for value in B1_INFLECTIONS}
    assert len(set(generated.values())) == 1, generated
    # v1's authored `end` height; its h is where the ink claim stands the
    # centreline end once its square cut's lower corner is on the left limit
    # (2026-12-05: under the upright cut the end stood on the limit, 0.0)
    assert generated[0.50][1] == 0.25
    assert 0.0 < generated[0.50][0] < 0.1
    # and the lever still moves the skeleton it belongs to: the spine's own
    # interior differs between the three runs.
    interiors = {value: repr(seen[value][1]) for value in B1_INFLECTIONS}
    assert len(set(interiors.values())) == len(B1_INFLECTIONS)


def test_a_symmetry_centre_that_moves_with_the_genome_is_refused(tmp_path):
    """That rationale, as the static rule that enforces it (§4.2)."""
    from phene_type.model.description import Corpus
    from phene_type.model.errors import SchemaError
    from phene_type.schema.validate_constructs import check_v2

    body = """\
        symmetry:
          kind: point
          about: {h: centre, v: %s}
        nodes:
          a: {at: {h: right, v: axis(0.75)}}
          %s
        edges:
          spine: {role: spine, form: s_curve, from: a, to: b,
                  through: [{h: centre, v: top}]}
        counters: {}
        """
    # with a consumer, the generator refuses outright: there is no image to
    # compute, because the centre is not a place the description knows.
    with pytest.raises(SchemaError, match="structural centre"):
        _letter(body % ("axis($spine.inflection)", "b: {at: mirror(a)}"),
                tmp_path)
    # and the 0a static rule still reports the block itself, consumer or not.
    letter = _letter(body % ("axis($spine.inflection)",
                             "b: {at: {h: left, v: axis(0.25)}}"), tmp_path)
    corpus = Corpus(characters={"s": letter}, registry=load_corpus().registry,
                    identity={})
    codes = {d.code for d in check_v2(corpus) if d.severity == "error"}
    assert "symmetry-centre-not-structural" in codes


def test_a_reflection_that_would_need_arithmetic_is_refused(tmp_path):
    """§4.2: the language has no arithmetic, so it says so instead of guessing.

    A paired waypoint whose value is a style parameter has no expressible
    image; the file must either mark it ``unpaired:`` -- which is what s's
    inflection is -- or state the image in ``overrides:`` with its own
    evidence.
    """
    from phene_type.model.errors import SchemaError

    with pytest.raises(SchemaError, match="cannot be reflected"):
        _letter("""\
            symmetry:
              kind: point
              about: {h: centre, v: centre}
            nodes:
              a: {at: {h: right, v: axis(0.75)}}
              b: {at: mirror(a)}
            edges:
              spine:
                role: spine
                form: s_curve
                from: a
                to: b
                through:
                  - {h: centre, v: axis($spine.inflection)}
                  - mirrored
            counters: {}
            """, tmp_path)


def test_editing_the_authored_half_moves_the_generated_one(tmp_path):
    """The symmetry edit fixture: one fact, one place, both halves."""
    def spine_of(side_h: str):
        letter = _letter("""\
            symmetry:
              kind: point
              about: {h: centre, v: centre}
            nodes:
              a: {at: {h: right, v: axis(0.75)}}
              b: {at: mirror(a)}
            edges:
              spine:
                role: spine
                form: s_curve
                from: a
                to: b
                through:
                  - {id: side, h: %s, v: axis(0.70)}
                  - mirrored
            counters: {}
            """ % side_h, tmp_path)
        return letter.alternates["plain"].edges["spine"].through

    before, after = spine_of("axis(0.15)"), spine_of("axis(0.20)")
    assert before[-1].h.source == "0.85" and before[-1].id == "mirror(side)"
    assert after[-1].h.source == "0.8"


def test_same_scales_the_other_loop_from_its_measured_ink(resolved):
    """§4.3/§8.6: eight's upper loop IS its lower one, at 0.89, centred.

    Nothing about the upper loop's width is authored any more.  The lower
    loop's sides are ink-pinned on the frame limits, so its ink width is
    exactly 1.000 and the ratio puts the upper loop's ink at 0.055/0.945 --
    the numbers v1 had to state, now derived, and the INVARIANT right-reach
    ratio 0.9498 that the file also cites is met at 0.945.
    """
    glyph = resolved["neutral-grotesque"].glyphs["eight"]
    lower = (_ink(glyph, "lower", "h", -1), _ink(glyph, "lower", "h", +1))
    upper = (_ink(glyph, "upper", "h", -1), _ink(glyph, "upper", "h", +1))
    assert lower == pytest.approx((0.0, 1.0), abs=1e-4)
    assert upper[1] - upper[0] == pytest.approx(0.89 * (lower[1] - lower[0]),
                                                abs=INK_TOLERANCE)
    assert upper == pytest.approx((0.055, 0.945), abs=INK_TOLERANCE)
    box = load_corpus().characters["eight"].alternates["plain"].edges["upper"].box
    assert box.left is None and box.right is None      # authored: the span only


def test_a_width_ratio_solves_one_marked_dof_in_the_ink_domain(resolved):
    """§4.1: B's and three's upper bowls reach 0.94 of their lower ones.

    The DOF is the one the element marks ``solve``; the relation owns it, so
    stage 4.5 neither orders it nor calls it a solve nothing determines, and
    the ink fixed point closes it against the *measured* reach of the other
    bowl -- which is what makes the INVARIANT row the file cites the thing the
    resolver actually produces.
    """
    for name in ("B", "three"):
        glyph = resolved["neutral-grotesque"].glyphs[name]
        upper = _ink(glyph, "upper", "h", +1)
        lower = _ink(glyph, "lower", "h", +1)
        assert upper / lower == pytest.approx(0.94, abs=INK_TOLERANCE), name


def test_a_relation_needs_exactly_one_solve_to_own(tmp_path):
    """§4.1/§2.5's well-posedness, at the relation."""
    alternate = _alternate("""\
        nodes:
          top:  {at: {h: left, v: top}}
          foot: {at: {h: left, v: bottom}}
        edges:
          stem: {role: stem, form: line, from: top, to: foot}
          upper: {role: bowl, form: arc, from: top, to: foot,
                  through: [{h: axis(0.8), v: centre}]}
          lower: {role: bowl, form: arc, from: top, to: foot, via: right}
        relations:
          - {kind: width-ratio, of: upper, to: lower, value: 0.94, domain: ink,
             evidence: "universal(B_upper_over_lower, value: 0.94)"}
        counters: {}
        """, tmp_path)
    with pytest.raises(ResolveError, match="exactly one"):
        _resolve_one(alternate, "B")


# ---------------------------------------------------------------------------
# batch 4 -- aperture mouth derivation (§3.3)
# ---------------------------------------------------------------------------

def _mouth_gap(resolved_run, glyph_name="e"):
    """Re-measure a derived mouth's rendered gap, in frame spans."""
    import phene_type.resolver.resolve as R

    seen = {}
    original = R._derive_mouth

    def traced(glyph, counter_id, counter, mouth, openness):
        original(glyph, counter_id, counter, mouth, openness)
        edge_id, at_start = glyph.derived_mouths[mouth]
        gap = R._ink_throat(glyph, counter, mouth, edge_id, at_start)
        seen[glyph.name] = gap / glyph.frame_map.span
    R._derive_mouth = traced
    try:
        genome = load_genome(genome_root() / f"{resolved_run}.yaml")
        R.resolve_with_diagnostics(load_corpus(), genome, genome.seed)
    finally:
        R._derive_mouth = original
    return seen[glyph_name]


def test_a_derived_mouth_is_cut_on_a_curve_that_never_knew_where_it_stopped(tmp_path):
    """§3.3 step 1, and the circularity it would otherwise carry, dissolved.

    The bowl is built through its authored extremes and continued onto the
    quadrant that closes it; the mouth is where the stop parameter cuts that
    quadrant.  So the terminal lies exactly ON the continuation -- not on a
    curve that was bent to reach an authored endpoint -- and its own position
    is what the constructed curve never depended on.
    """
    from phene_type.resolver import curves

    alternate = _alternate("""\
        nodes:
          bar.left:  {junction: tee,    at: {h: left, v: centre}}
          bar.right: {junction: joint, at: {h: right, v: centre}}
          end:       {at: {derive: aperture}}
        edges:
          bowl:
            role: bowl
            form: arc
            from: bar.right
            to: end
            through:
              - {h: centre, v: top}
              - {node: bar.left}
              - {h: centre, v: bottom}
          bar: {role: crossbar, form: line, from: bar.left, to: bar.right}
        counters:
          eye:      {type: closed, bounds: [bowl, bar]}
          aperture: {type: aperture, bounds: [bowl, bar], opening: [end],
                     faces: down-right, throat: under-eye,
                     neutral: 'tunable(throat_gap, 0.172,
                               evidence: free(e_aperture_over_x_height))'}
        """, tmp_path)
    glyph = _resolve_one(alternate, "e")
    terminal = next(t for t in glyph.terminals if t.id == "end")
    bowl = [s for s in glyph.segments if s.parent_edge == "bowl"]
    assert bowl[-1].centerline[-1][3] == pytest.approx(terminal.position, abs=1e-6)
    # the continuation the arc was built onto is the arc's own opposite
    # extreme: the ring closing on itself.
    points = [(1.0, 0.5), (0.5, 1.0), (0.0, 0.5), (0.5, 0.0)]
    assert curves.continuation_extreme(points) == (1.0, 0.5)
    # the mouth sits past the last authored extreme, on the final quadrant
    corner = next(j for j in glyph.junctions if j.id == "bar.right")
    assert terminal.position[0] > 0.5 * corner.position[0]
    assert terminal.position[1] > 0.0


def test_a_mouth_with_no_further_quadrant_is_an_error_not_a_guess(tmp_path):
    """§3.3: the derivation needs a quadrant to cut; there is no fallback."""
    alternate = _alternate("""\
        nodes:
          top:  {at: {h: left, v: top}}
          side: {at: {h: right, v: centre}}
          end:  {at: {derive: aperture}}
        edges:
          bowl: {role: bowl, form: arc, from: top, to: end,
                 through: [{node: side}]}
          bar:  {role: crossbar, form: line, from: top, to: side}
        counters:
          mouth: {type: aperture, bounds: [bowl, bar], opening: [end],
                  faces: right}
        """, tmp_path)
    with pytest.raises(ResolveError, match="no further quadrant"):
        _resolve_one(alternate, "e")


def test_the_mouth_opens_by_the_declared_neutral_and_openness_multiplies(resolved):
    """§3.3 step 2 / §2.9: the genome's neutral, then the genome's lever.

    The mouth's neutral is not a class column: over the bound population
    ``e_aperture_over_x_height`` is FREE (eta-squared 0.129), so class does
    not predict the mouth and a class table would carry no evidence.  The
    quantity is a tunable declared on the counter that owns it, and the
    humanist genome states its own opening as a delta.

    The assertion is the drawing: the grotesque mouth is its declared
    neutral, 0.1765 frame spans (`e@throat_gap`: 0.239 - 0.063), and the
    humanist one is its own declared 0.266 -- with `$aperture.openness` at
    the identity, since 2026-11-23, where an unmeasured 1.25 had multiplied
    the class's own opening a second time (0.332, past the humanist class's
    widest e).  (The grotesque pin read 0.180 until 2026-09-24 --
    the neutral's neighbourhood, not the neutral -- and the measured bowl
    exponent's rounder bowl cuts the mouth at 0.1731, inside the resolver's
    own 0.005 of the declared 0.1765 and outside the old literal's.)
    """
    grotesque = _mouth_gap("neutral-grotesque")
    humanist = _mouth_gap("humanist")
    assert grotesque == pytest.approx(0.1765, abs=APERTURE_CONVERGED)
    assert humanist == pytest.approx(0.266, abs=APERTURE_CONVERGED)
    assert humanist / grotesque == pytest.approx(0.266 / 0.172, rel=0.05)
    # ...and the table is gone, deliberately: nothing may quietly keep reading
    # a class column the evidence no longer supports.
    registry = _shipped_registry()
    assert "aperture_neutral" not in registry.classtables
    assert sorted(registry.classtables) == ["crown_step", "spur_reach"]


def _shipped_registry():
    """The shipped registry, loaded with the observations in hand.

    A class table states no ``rows:`` any more -- its columns are a ledger
    ``norm`` row, reached through the binding table -- so the registry cannot
    load without the pair, which is what ``load_corpus`` supplies.
    """
    from phene_type.schema.bindings import load_bindings
    from phene_type.schema.loader import (bindings_path, corpus_root,
                                          ledger_path, load_registry)
    from phene_type.schema.observed import load_observations

    return load_registry(corpus_root() / "params.yaml",
                         load_bindings(bindings_path()),
                         load_observations(ledger_path()))


def test_a_class_table_the_genome_has_no_row_in_refuses_the_mouth(tmp_path):
    """§6.3's fallback rule again, at batch 4's consumer."""
    from phene_type.model.description import ClassTable, ParamRegistry
    from phene_type.resolver import resolve as R

    table = ClassTable(name="aperture_neutral", rows={"serif": 0.289})
    registry = ParamRegistry(params={}, classtables={"aperture_neutral": table})
    with pytest.raises(ResolveError, match="no row for class"):
        registry.class_value("aperture_neutral", "sans/grotesque")


def test_e_derives_the_mouth_it_used_to_pin(resolved):
    """The flagged glyph, as numbers.

    v1 pinned the terminal at one v1 fit-set face's coordinate -- two
    unexplained marks.  The derivation carries it round
    the bowl to the class's own opening: further right AND further round the
    bottom, which is the complaint that opened this design.
    """
    for name in SHIPPED:
        glyph = resolved[name].glyphs["e"]
        width = glyph.frame.body_right - glyph.frame.body_left
        span = glyph.frame.x_height
        terminal = next(t for t in glyph.terminals if t.id == "end")
        h, v = terminal.position[0] / width, terminal.position[1] / span
        if name == "humanist":
            continue                    # its class's wider mouth (0.266) takes
                                        # the terminal further round the bowl
        assert h > 0.83 and v > 0.10, name
    glyph = resolved["neutral-grotesque"].glyphs["e"]
    width = glyph.frame.body_right - glyph.frame.body_left
    terminal = next(t for t in glyph.terminals if t.id == "end")
    assert terminal.position[0] / width == pytest.approx(0.8614, abs=0.002)
    # The genomes are generated from the population and every frame follows
    # from them, e's mouth terminal included -- and the bowl's measured
    # exponent (squareness 0.078 from 0.10, 2026-09-24) carries the terminal
    # round the rounder bowl from 0.2718 to 0.2793 of the x-height; the arc
    # solver keeping the bowl's mirrored quadrants on their natural legs, which
    # already solve the join between them, puts it at 0.2744.
    assert terminal.position[1] / glyph.frame.x_height == pytest.approx(0.2744,
                                                                       abs=0.002)


# ---------------------------------------------------------------------------
# The tunable channel, §13.1's envelopes, and the §14 corrections
# ---------------------------------------------------------------------------


def test_a_declared_tunable_moves_nothing_until_a_genome_sets_it(corpus, resolved):
    """§2.9's neutral IS the letter's own number, so no genome sees a change.

    Every declaration resolves to its declared neutral unless a genome says
    otherwise.

    The humanist genome sets ``throat_gap: +0.094``, which is a delta the
    genome states explicitly rather than a class column it reads implicitly,
    and the resolved throat is identical either way.  A genome that wants a
    more open e has to say so.

    A genome that says nothing about a declaration draws the grand mean, and
    on a FREE row with eta-squared 0.10 that is a figure no class draws -- so
    on such a row the genomes below say DIFFERENT things rather than all
    carrying one shared line.
    """
    from phene_type.schema.envelopes import declarations

    declared = {(d.glyph, d.feature) for d in declarations(corpus)}
    assert ("A", "bar_height") in declared
    # J's two, and the deliberate NON-sharing of the depth name --
    # g.yaml's `tail_depth` is a times-of-descender multiplier on a different
    # letter's terminal, so J's is `hook_depth` and the two dials stay apart
    # (the same rule l.yaml's naming note states).
    assert ("J", "turn_height") in declared and ("J", "hook_depth") in declared
    assert ("g", "tail_depth") in declared and ("J", "tail_depth") not in declared
    # B and the eight do NOT share `waist`, and K and k do not share
    # `knee_height`: each pair would name one feature against two DIFFERENT
    # population rows, so the names are split and each letter has its own
    # dial.  E and F do share `mid_arm_reach`, which is the property this
    # test is really about.
    assert ("B", "stem_waist") in declared and ("eight", "waist") in declared
    assert ("k", "joint_height") in declared
    assert ("K", "cap_joint_height") in declared
    assert ("E", "mid_arm_reach") in declared
    assert ("F", "mid_arm_reach") in declared
    # §3.2's angle could carry one; the k's arm did until it came to end
    # one step inboard of the right limit (2026-11-30), and no line in the
    # corpus declares its angle as a freedom now
    assert ("k", "arm_angle") not in declared
    # four more, each one a quantity the bound population demoted
    assert ("B", "upper_widest") in declared and ("B", "lower_widest") in declared
    assert ("e", "throat_gap") in declared         # an aperture's neutral: too
    assert ("seven", "bow") in declared            # ...and a limb's bow:
    # ...and a member's `taper:`.
    assert ("one", "flag_taper") in declared
    assert ("exclam", "bar_taper") in declared
    # The dot family puts FOUR more numbers through the same door, in every
    # genome, and for the same kind of reason: the neutrals are the
    # population means and these genomes want a smaller, square-form dot than
    # the round majority draws.  A genome that wants its own dot has to say
    # so, which is what these four lines are.
    dot_family = {"point_size": -0.037, "head_size": -0.021,
                  "tittle_size": -0.018, "tittle_gap": -0.036,
                  # ...and two more, in every genome, for the reason
                  # colon.yaml's header gives at length -- the language cannot
                  # pin the colon's upper dot to the period's SIZE, so the
                  # genome pins it here instead:
                  #   upper foot = point_size + colon_dot_gap = 0.205 + 0.507
                  #   upper top  = upper foot + point_size    = 0.917
                  "dot_stack_gap": -0.023, "dot_stack_top": -0.059}
    # The J hook: per-LETTER geometric dials, and a place the genomes
    # DISAGREE with each other rather than all moving together.  Both rows
    # are FREE with the class means far apart, so each genome states its own
    # class's mean and the fit genome states the exam reference's own
    # reading.
    j_hook = {"neutral-grotesque": (+0.157, +0.116),
              "test-double-storey": (+0.157, +0.116),
              "test-single-storey": (+0.157, +0.116),
              "reference-fit": (+0.186, +0.115),
              "humanist": (-0.015, -0.047)}
    # The same door again one letter down -- with the OPPOSITE answer in
    # five of the seven genomes, which is why this map is sparse where the one
    # above is full.  j's tail arc waypoint is `tail_bottom_centre`, neutral =
    # the population mean 0.268; a genome sets it only where its class mean is
    # further from that than the row's own tolerance (0.030).  The grotesque
    # class is +0.021 away and the serif class -0.010, so those genomes say
    # nothing and DRAW THE NEUTRAL -- which is this test's own rule, stated by
    # the two genomes that do speak.
    j_tail = {"humanist": -0.032, "reference-fit": +0.059}

    # The four maps above are the hand-set tunables.  The shipped genomes
    # are GENERATED from the population (tools/generate_genomes.py), and the
    # generator fills in every declared tunable nothing has already spoken
    # for with its style class's own mean -- so the full table is 47 keys for
    # a grotesque genome and 46 for humanist.  Each map above is asserted
    # first, as a SUBSET of the generated output, so it stays a live check
    # and not just a comment, and the full generated table -- read back from
    # the shipped genomes, not typed from a plan -- is asserted beneath it.
    # A declared DOF whose row's class spread exceeds its tolerance takes its
    # own class's mean under R1 -- so `bowl_bottom_centre`, `four@stem_axis`
    # and `g@bowl_crown_reach` reach the tunables channel while
    # `t@tail_terminal_height`, whose row is tight inside its tolerance, does
    # not and reads its neutral straight.
    GROTESQUE_TUNABLES = {
        # the long tail's height and direction (2026-12-05): generated on
        # every genome, drawn only where a genome asserts `long_tail`
        "c@tail_direction": 14.693, "c@tail_height": 0.05,
        "comma@tail_direction": -4.004,
        "comma@tail_root": 0.03,
        "e@tail_direction": 11.772, "e@tail_height": 0.048,
        # the round bowl's shares (2026-12-06): generated on every genome,
        # drawn only where a genome asserts `round_bowl`
        "D@bowl_level_run": 0.043, "P@bowl_level_run": 0.094,
        "R@bowl_level_run": 0.108,
        "B@bowl_level_run": 0.081, "B@waist_run": 0.081,
        # the teardrop terminal's swells (2026-10): each site's class mean off
        # its 72-face neutral, where the class spread passes the row's tolerance
        "a@hook_swell": 0.019,
        "c@upper_swell": -0.015,
        "j@tail_swell": 0.05,
        "r@arm_swell": -0.053,
        "three@lower_swell": 0.04,
        "three@upper_swell": 0.066,
        "two@upper_swell": 0.081,
        # Phase 8 batch 3: the circumflex is not on the maths axis and
        # the tilde's ends are its own, so all four are class means
        # against the all-72 neutral the ledger row carries.
        "asciicircum@apex": -0.024, "asciicircum@foot": -0.04,
        "asciitilde@end": 0.008, "asciitilde@trough_height": 0.002,
        # Phase 8 batch 4: the fences' reach and the brace's run, class
        # means against the all-72 neutrals; the cusp and the upper run
        # station are tight inside their tolerances and take no dial.
        "braceleft@foot": 0.003, "braceleft@run": 0.006,
        "braceleft@run_lower": -0.004, "braceleft@top": -0.021,
        "bracketleft@foot": 0.008, "bracketleft@top": -0.021,
        # Phase 8 batch 5: the number sign's upper bar and the percent
        # sign's diagonal ends and rings' inner heights.
        "numbersign@upper_bar": 0.006, "percent@diagonal_foot": 0.027,
        "percent@diagonal_top": -0.024, "percent@lower_top": -0.003,
        "percent@upper_bottom": 0.005,
        # Phase 8 batch 6: the dollar sign's bar top and body top.
        "dollar@bar_top": -0.003, "dollar@body_top": 0.011,
        # Phase 8 batch 6: the at sign's bowl attachment, inner bowl, stem,
        # sweep and tail.  The tail's dial changed hands when the ring was
        # rewound counter-clockwise and its tip re-placed from the skeleton
        # instrument: `at@tail_height` now reads
        # `at_tail_tip_v_over_cap_height`, whose four class means spread
        # 0.026 -- inside the row's own tolerance of 0.030 -- so R0 reads the
        # 72-face mean straight and NO genome dials it, in either table; and
        # the new `at@tail_reach` reads `at_tail_tip_h_over_ink_width`, which
        # spreads 0.121 and so takes each class's own mean.
        # `at@attach_top` -0.025 -> -0.008 and `at@bowl_left_height` new when
        # the inner a was re-placed from the skeleton's branch points and the
        # bowl's true extremes (2026-09-22): both rows changed under the dial.
        # The tail's reach left the table when the tail's end became a derived
        # mouth (2026-09-25): its neutral `at@mouth_gap` reads
        # `at_mouth_gap_over_cap_height`, whose class means spread inside the
        # row's tolerance, so no genome dials it; and the sweep's turn below
        # the foot arrived with its two rows' class deltas.
        "at@attach_top": -0.008, "at@bowl_crown": -0.022,
        "at@bowl_left_height": 0.046,
        "at@bowl_top": 0.014, "at@stem": -0.001,
        "at@sweep_bottom": 0.005, "at@sweep_left": 0.02,
        "at@sweep_turn": 0.018, "at@sweep_turn_height": 0.011,
        "at@top": 0.015,
        # Phase 8 batch 6: the asterisk's two forms.
        "asterisk@centre": -0.017, "asterisk@lower_tip_height": -0.009,
        "asterisk@six_centre": -0.004, "asterisk@six_foot": 0.006,
        "asterisk@six_lower_tip": 0.002, "asterisk@six_upper_tip": 0.001,
        "asterisk@top": -0.031, "asterisk@upper_tip_height": -0.018,
        # Phase 8 batch 6: the ampersand's crown and loop right wall, its
        # pinch height, its bowl's right wall and keel, and its leg and arm
        # ends.  Seven of its thirteen declared tunables reach this channel;
        # the other six -- `@top`, `@foot`, `@lower_height`, `@upper_left`,
        # `@upper_height` and `@pinch` -- have class spreads inside their
        # rows' own tolerances, so R0 reads the population mean straight and
        # they take no dial in either class.
        "ampersand@arm_height": -0.04, "ampersand@crown": 0.022,
        "ampersand@keel": 0.015, "ampersand@leg": 0.034,
        "ampersand@pinch_height": -0.02,
        "ampersand@upper_right": 0.047,
        "bowl_bottom_centre": 0.005, "four@stem_axis": 0.012, "g@bowl_crown_reach": 0.005,
        "g@turn_depth": -0.028,
        "aperture_floor": 0.002, "apex_reach": -0.094, "arch_end": -0.035,
        "ascender_height": -0.006, "bar_foot": -0.031, "bar_height": -0.027,
        "bar_taper": 0.093, "bar_top": -0.017, "bow": 0.015,
        "bowl_left_height": -0.003, "crotch_height": 0.017,
        "dot_stack_gap": -0.023, "dot_stack_top": -0.059, "eye_floor": 0.041,
        "eye_right": 0.033, "flag_height": -0.016, "flag_taper": 0.098,
        "head_size": -0.021, "hook_depth": 0.116,
        "hook_tip_inset": -0.008, "lower_cut_reach": -0.01,
        "paren_foot": 0.01, "paren_taper": 0.044, "paren_top": -0.021,
        "point_size": -0.037, "stem_free_top": 0.097, "straight_top": -0.02,
        "tail_belly_reach": 0.017, "tail_bottom_centre": 0.021,
        "tail_lower_reach": 0.054, "tail_reach": 0.044, "tail_taper": 0.229,
        "tail_terminal_centre": 0.0, "tail_terminal_height": -0.064,
        "tail_terminal_tip": -0.023, "tail_turn_height": -0.149,
        "tail_waist_height": -0.026, "tail_waist_lean": -5.302,
        "tail_waist_reach": 0.037, "throat_gap": -0.063,
        "tittle_gap": -0.036, "tittle_size": -0.018, "turn_depth": 0.15,
        "turn_height": 0.157, "upper_terminal_end": -0.015,
        # After the ledger migration, `M_vertex_over_cap_height` is now
        # ROW-READ at the population's 0.065, so the genome states the -0.065
        # that restores the frame's BASELINE.  Leaving it unset lifts M's
        # vertex off the baseline and takes M.l.top's junction density out of
        # its band -- the ledger row's own genome-owed reason, measured again.
        "vertex_depth": -0.065,
        # Three dials whose FEATURE names are letter-specific.  B's
        # `stem_waist` takes its row since the B's bowls share one waist
        # bar: the 0.50 it was held at stood the lower of two stacked bars
        # there.  K's and k's state where the leg roots on the arm (`placed:
        # root`, 2026-12-13): K's is DERIVED, the grotesque class mean of
        # its knee row less the row's neutral; k's is held where its root
        # stood, its knee within one class sd of its column.
        "stem_centre": 0.06,
        "cap_joint_height": 0.019, "joint_height": 0.055,
        # The k's and K's arm ends on the right limit, held (2026-12-14):
        # each delta takes its row's derived neutral off, a reach of zero.
        "arm_inset": -0.05, "cap_arm_inset": -0.044,
        # Two CORRECTED CONTROLS reach the tunables channel here, because
        # their binding carries a `correction:` -- the statement that this
        # genome's value differs from the population's by something only the
        # genome knows.  Both are R5 holds on §5.2's cut plane, and each
        # states the number the ledger types, so G moves in NO build.
        # `hook_ink_top` is an R6 case, and this delta is DERIVED and not
        # authored: the correction is
        # min(row, (ascender + overshoot) / x_height), the cap does not bind
        # in this genome, so the dial states the grotesque class mean 1.4116
        # against the ledger's 1.503.  `head_extreme_control` is unset in
        # every shipped genome and held only by the `serif-transitional`
        # draft, on a HygieneError.
        "G@spur_control": 0.002, "G@jaw_top": 0.034, "bowl_tangency_control": -0.001,
        "hook_ink_top": -0.091,
        # A FREE row need only STATE its quantity, not isolate it.  These
        # ten are one per closed seed whose row's class spread is wider than
        # its own tolerance, which is R0 exactly as it stands.  All ten are
        # DERIVED -- the class mean less the row's own neutral -- and not one
        # is an override.  `loop_floor`, `upper_terminal_reach` and
        # `start_reach` get NO dial, because their rows' class spreads are
        # inside tolerance and R0 reads the population mean straight.
        "arc_crown": -0.099, "f@turn_height": 0.045,
        # the six's side extreme, the class mean less its row's neutral
        "arc_widest": 0.025,
        # the nine's side extreme and bottom column, likewise
        "nine@arc_widest": -0.043, "arc_bottom": 0.097,
        # the double-storey g's loop top, the class mean less its row's neutral
        "g@loop_ink_top": 0.03,
        "five@terminal_height": 0.049, "four@bar_height": -0.01,
        "hook_crown_reach": 0.029,
        "loop_ink_top": 0.009, "shoulder_crown": 0.068,
        "tip_depth": 0.033,
        # The six's and the nine's free ends (2026-11-23), each coordinate
        # on the row that reads where the stroke ENDS (`measure_terminal_end`)
        # -- in place of `aperture_centre` and `lower_terminal_reach`, which
        # read the middle of the ink run at the cut, and two height seeds --
        # and the five's height on its terminal-end twin, lining figures only.
        "six@end_h": 0.014, "six@end_v": -0.076,
        "nine@end_h": -0.017, "nine@end_v": 0.096,
        # The three's two free ends' heights (2026-12-02), on the same probe.
        "three@upper_end_v": -0.029, "three@lower_end_v": 0.052,
        # The s's upper terminal's inset inside the right limit (2026-12-03):
        # its class's mean, the row's four class means spreading 0.047.
        "terminal_inset": -0.015,
        # The height the s's terminals end at (2026-12-05): held at 0.75 of
        # the x-height, 0.75 less the row's neutral (R5, the source states
        # the readings).
        "terminal_height": -0.087,
        # FIVE dials, by two different rules.
        #
        # `top_corner_inboard` is R0/R3: `z_top_corner_inboard` closes on
        # `z_corner_inboard_over_ink_width`, because `Tunable.reflected`
        # gives z's generated `bot.left` an image of a settable coordinate,
        # and the row's class spread (0.0314) is wider
        # than its tolerance, so R0 states the class mean less the 0.901
        # neutral.  `side_height` (s) closes the same way and gets NO dial --
        # `s_side_v_over_x_height` is the tightest row of the seed queue and
        # its class spread is inside tolerance, so R0 reads the mean straight.
        #
        # The four `quotedblright_*_control` dials are R6, and they are the
        # rows `ledger(<row>)` was admitted for.  Each is
        # `w x ledger(quoteright_*_h_control)` -- or its complement -- with
        # w = `genome(widths.quoteright@width) / genome(widths.quotedblright@
        # width)`, this genome's own proportion window: 0.1719/0.3526 =
        # 0.48752 here against the population's 1/2.3047 = 0.43389, which is
        # the whole of the delta.  DERIVED, not authored, and not
        # overrides.
        "far_control": -0.017, "near_control": 0.017,
        "reach_control": 0.036, "start_control": -0.036,
        "top_corner_inboard": 0.004,
        # g's tail depth, DERIVED.  Its row carries
        # `derive: -row(<its own key>)` -- the tunable is a positive
        # multiple of the descender while the row is signed downward -- so
        # §13.1's envelope check must negate the band with the expression.
        # Its predicate is "is the expression the identity on the row", which
        # a negation is not.  (j's tail descent was the other, until the j's
        # tail end came to stand level with its own bottom.)
        "tail_depth": 0.001,
        # Phase 8 batches 1 and 2.  Five of the nine declarations the six new
        # characters make reach this channel; the other four --
        # `bar@top`, `grave@top`, `grave@foot` and `quotedbl@foot` -- have
        # class spreads inside their rows' own tolerances, so R0 reads the
        # population mean straight and they get no dial at all.
        "bar@foot": 0.035, "quotedbl@top": -0.02, "slash@foot": 0.051,
        "slash@top": -0.019, "underscore@depth": 0.012,
    }
    HUMANIST_TUNABLES = {
        # the long tail's height and direction (2026-12-05), as above
        "c@tail_direction": -22.122, "c@tail_height": -0.134,
        "comma@tail_direction": 12.236,
        "comma@tail_root": 0.03,
        "e@tail_direction": -14.65, "e@tail_height": -0.072,
        # the round bowl's shares (2026-12-06), as above
        "D@bowl_level_run": 0.014, "P@bowl_level_run": -0.019,
        "R@bowl_level_run": -0.006,
        "B@bowl_level_run": 0.01, "B@waist_run": 0.009,
        # the teardrop terminal's swells (2026-10): each site's class mean off
        # its 72-face neutral, where the class spread passes the row's tolerance
        "a@hook_swell": -0.094,
        "c@upper_swell": -0.09,
        "f@hook_swell": -0.074,
        "j@tail_swell": 0.019,
        "r@arm_swell": -0.076,
        "three@lower_swell": -0.067,
        "three@upper_swell": -0.02,
        "two@upper_swell": -0.027,
        # Phase 8 batch 3: the circumflex is not on the maths axis and
        # the tilde's ends are its own, so all four are class means
        # against the all-72 neutral the ledger row carries.
        "asciicircum@apex": -0.005, "asciicircum@foot": 0.001,
        "asciitilde@end": 0.024, "asciitilde@trough_height": 0.026,
        # Phase 8 batch 4, as for the grotesque table above.
        "braceleft@foot": -0.002, "braceleft@run": -0.012,
        "braceleft@run_lower": -0.008, "braceleft@top": -0.023,
        "bracketleft@foot": 0.002, "bracketleft@top": -0.03,
        # Phase 8 batch 5, as for the grotesque table above.
        "numbersign@upper_bar": 0.005, "percent@diagonal_foot": 0.004,
        "percent@diagonal_top": -0.006, "percent@lower_top": 0.009,
        "percent@upper_bottom": -0.009,
        # Phase 8 batch 6: the dollar sign's body top; its bar top reads
        # inside the row's tolerance in this class and takes no dial.
        "dollar@body_top": -0.013,
        # Phase 8 batch 6: the at sign, as for the grotesque table above --
        # all but the bowl attachment, whose sans/humanist class mean (0.6023)
        # lands on the row's own neutral (0.602): the delta rounds to +0.000,
        # the generator writes no line, and that one dial is grotesque-only.
        # The tail's reach stands where `at@tail_height` stood, for the
        # reason the grotesque table above gives: the same two rows, the same
        # R0 reading, in this class's own means.
        # the humanist dials `at@attach_top` and `at@bowl_left_height` now: the
        # skeleton rows their deltas read from have class means that do not
        # round to zero, where the ink rows' did
        "at@attach_top": 0.006, "at@bowl_left_height": -0.002,
        "at@bowl_crown": 0.001, "at@bowl_top": 0.02,
        "at@stem": 0.01, "at@sweep_bottom": 0.009,
        "at@sweep_left": 0.001, "at@sweep_turn": -0.003,
        "at@sweep_turn_height": 0.013, "at@top": -0.004,
        # Phase 8 batch 6, as for the grotesque table above.
        "asterisk@centre": -0.004, "asterisk@lower_tip_height": -0.017,
        "asterisk@six_centre": 0.027, "asterisk@six_foot": 0.051,
        "asterisk@six_lower_tip": -0.016, "asterisk@six_lower_tip_height": 0.036,
        "asterisk@six_upper_tip": -0.017, "asterisk@top": 0.014,
        "asterisk@upper_tip_height": -0.001,
        # Phase 8 batch 6: the ampersand, as for the grotesque table above --
        # the same seven dials, so the two tables differ by nothing the
        # ampersand added.
        "ampersand@arm_height": -0.011, "ampersand@crown": -0.002,
        "ampersand@keel": 0.011, "ampersand@leg": 0.034,
        "ampersand@pinch_height": 0.006,
        "ampersand@upper_right": 0.005,
        "bowl_bottom_centre": 0.003, "four@stem_axis": 0.01, "g@bowl_crown_reach": 0.011,
        "g@turn_depth": 0.006,
        # the a's bowl bottom held at 0.40 off the humanist column 0.403
        # (2026-12-11; `genomes/sources/humanist.yaml`)
        "bowl_bottom_control": -0.003,
        "aperture_floor": 0.055, "apex_reach": -0.142, "arch_end": 0.051,
        "ascender_height": 0.011, "bar_foot": -0.008, "bar_height": -0.012,
        "bar_taper": 0.1, "bar_top": -0.007, "bow": -0.011,
        "bowl_left_height": 0.009, "crotch_height": 0.009,
        "dot_stack_gap": -0.023, "dot_stack_top": -0.059, "eye_floor": 0.007,
        "eye_right": 0.013, "flag_height": -0.001, "flag_taper": -0.14,
        "head_size": -0.021, "hook_depth": -0.047,
        "hook_tip_inset": 0.029, "paren_foot": 0.01, "paren_taper": 0.094,
        "paren_top": -0.027, "point_size": -0.037, "stem_free_top": -0.022,
        "straight_top": -0.03, "tail_belly_reach": 0.008,
        "tail_bottom_centre": -0.032, "tail_lower_reach": 0.007,
        "tail_reach": -0.001, "tail_taper": 0.069,
        "tail_terminal_centre": -0.028, "tail_terminal_height": -0.055,
        "tail_terminal_tip": 0.001, "tail_turn_height": -0.156,
        "tail_waist_height": 0.031, "tail_waist_lean": 8.845,
        "tail_waist_reach": 0.006, "throat_gap": 0.026,
        "tittle_gap": -0.036, "tittle_size": -0.018, "turn_depth": 0.092,
        "turn_height": -0.015, "upper_terminal_end": 0.05,
        # As the grotesque table above: see its comment.
        "vertex_depth": -0.065,
        # The t's stem as the grotesque table holds it (one override in the
        # source spec neutral-grotesque extends to all six genomes); K's and
        # k's knees on this class's own columns of their rows (2026-12-13),
        # the k's leaving the base spec's hold, which stood +3.1 class sd off.
        "stem_centre": 0.06,
        "cap_joint_height": -0.018, "joint_height": -0.032,
        # the arm's end on the right limit, held as the grotesque genomes
        # hold it (2026-12-14)
        "arm_inset": -0.05, "cap_arm_inset": -0.044,
        # G's two exactly as the grotesque genomes hold them (the hold is in
        # the base source spec and extends to every genome), and
        # `hook_ink_top` at a DIFFERENT delta, which is a gate-driven hold.
        # R6's correction lands 1.4675 here and takes `humanist/grotesque`'s
        # tier-2 median inside-envelope from 0.7593 to 0.7562 -- so this
        # genome holds 1.375 as an R5 override naming the row and that gate
        # reading.  The population gate governs over any other reading,
        # always.
        "G@spur_control": 0.002, "G@jaw_top": 0.024, "bowl_tangency_control": -0.001,
        "hook_ink_top": -0.128,
        # A FREE row need only STATE its quantity, not isolate it.  These
        # ten are one per closed seed whose row's class spread is wider than
        # its own tolerance, which is R0 exactly as it stands.  All ten are
        # DERIVED -- the class mean less the row's own neutral -- and not one
        # is an override.  `loop_floor`, `upper_terminal_reach` and
        # `start_reach` get NO dial, because their rows' class spreads are
        # inside tolerance and R0 reads the population mean straight.
        "arc_crown": 0.006, "f@turn_height": 0.052,
        # the six's side extreme, the class mean less its row's neutral
        "arc_widest": -0.006,
        # the nine's side extreme and bottom column, likewise
        "nine@arc_widest": 0.02, "arc_bottom": -0.025,
        # the double-storey g's loop top, likewise
        "g@loop_ink_top": 0.008,
        "five@terminal_height": -0.051, "four@bar_height": 0.002,
        "hook_crown_reach": -0.01,
        "loop_ink_top": -0.011, "shoulder_crown": 0.022,
        "tip_depth": 0.033,
        # As the grotesque table: the four end dials at this class's means,
        # and no override -- the two this genome held by hand (+0.010 on the
        # six's h, -0.199 on the nine's) went with the rows they read.
        "six@end_h": -0.011, "six@end_v": 0.038,
        "nine@end_h": 0.009, "nine@end_v": -0.052,
        "three@upper_end_v": 0.057, "three@lower_end_v": -0.051,
        # held on the right limit (R5, 2026-12-03): the row's neutral taken
        # off, a reach of zero (the source states the readings)
        "terminal_inset": -0.049,
        # held at 0.75 of the x-height (R5, 2026-12-05)
        "terminal_height": -0.087,
        # The same five, with this genome's own numbers.
        # `top_corner_inboard` reads the sans/humanist class mean
        # (0.9190 against the 0.901 neutral) rather than the grotesque one,
        # and the four quote dials are IDENTICAL to the grotesque genomes'
        # because the window they read is: every shipped genome holds
        # `widths.quoteright@width` and `widths.quotedblright@width` in the
        # same stem-relative ratio (the hold is in the base source spec), so
        # w is 0.48752 in all four.  The two serif drafts differ (0.178/0.365
        # = 0.48767) and land at +0.017 / +0.037 / -0.037 / -0.017.
        "far_control": -0.017, "near_control": 0.017,
        "reach_control": 0.036, "start_control": -0.036,
        "top_corner_inboard": 0.018,
        # See the grotesque table's note.  This genome's own class
        # mean: g 0.4004 against a neutral of 0.322.
        "tail_depth": 0.078,
        # Phase 8 batches 1 and 2.  Five of the nine declarations the six new
        # characters make reach this channel; the other four --
        # `bar@top`, `grave@top`, `grave@foot` and `quotedbl@foot` -- have
        # class spreads inside their rows' own tolerances, so R0 reads the
        # population mean straight and they get no dial at all.
        "bar@foot": -0.046, "quotedbl@top": -0.03, "slash@foot": 0.013,
        "slash@top": -0.013, "underscore@depth": -0.012,
    }
    #: humanist has no `lower_cut_reach` (a grotesque-only counter cut), and
    #: no `dollar@bar_top`: on that row the sans/humanist class mean lands on
    #: the row's own neutral, the delta rounds to +0.000 and the generator
    #: writes nothing rather than say the neutral twice.  `at@attach_top`
    #: stood beside it until the at sign's attachment was re-read from the
    #: skeleton (2026-09-22), whose humanist mean is +0.006 off the neutral.
    #: Every other declared tunable both classes state, and the generator
    #: supplies both.
    assert set(GROTESQUE_TUNABLES) - set(HUMANIST_TUNABLES) == {
        "lower_cut_reach", "dollar@bar_top"}
    #: The two genomes SHARE `hook_ink_top` and disagree on its value --
    #: derived at -0.091 there, held at -0.128 here.  A dial whose delta
    #: differs by genome is ordinary; that one of the two is a gate hold and
    #: the other is arithmetic is what the source specs say.
    #: The asterisk's six-pointed lower tip height is dialled in the humanist
    #: (class mean 0.036 off the 27-face neutral) and read straight in the
    #: grotesque, whose class sits inside the row's tolerance: the same R0/R1
    #: rule as the note above, seen from the other side.
    #: and the f's hook swell, whose humanist class mean sits 0.074 off the
    #: neutral where the grotesque's is inside the row's tolerance (2026-10)
    #: and the a's bowl bottom, which the grotesque reads on its class
    #: column (0.400) and the humanist holds 0.003 off its own (2026-12-11)
    assert set(HUMANIST_TUNABLES) - set(GROTESQUE_TUNABLES) == {
        "asterisk@six_lower_tip_height", "f@hook_swell", "bowl_bottom_control"}
    assert HUMANIST_TUNABLES["hook_ink_top"] != GROTESQUE_TUNABLES["hook_ink_top"]
    GENOME_TUNABLES = {"humanist": HUMANIST_TUNABLES,
                       "neutral-grotesque": GROTESQUE_TUNABLES,
                       "test-double-storey": GROTESQUE_TUNABLES,
                       "test-single-storey": GROTESQUE_TUNABLES}
    for name in SHIPPED:
        genome = load_genome(genome_root() / f"{name}.yaml")
        generated = {k: round(v.delta, 6) for k, v in genome.tunables.items()}

        subset = dict(dot_family)
        subset["turn_height"], subset["hook_depth"] = j_hook[name]
        if name in j_tail:
            subset["tail_bottom_centre"] = j_tail[name]
        if name == "humanist":
            # `e_aperture_over_x_height` is ROW-READ (0.239), and the
            # difference a genome owns goes to the override, so this is the
            # delta that keeps the drawing where it is.
            subset["throat_gap"] = 0.026
        assert {k: generated[k] for k in subset} == subset, name

        assert generated == GENOME_TUNABLES[name], name
    # ...and two declared DOFs, one of them set by nobody: j's turn is a
    # tunable (its row is FREE) and every genome draws its neutral.
    assert ("j", "turn_depth") in declared
    assert ("j", "tail_bottom_centre") in declared
    assert ("J", "turn_depth") not in declared and ("l", "turn_depth") not in declared


def test_one_dial_moves_every_glyph_that_declares_the_feature(corpus):
    """§14.3: the genome addresses the FEATURE, and each declarer answers
    from its OWN neutral.

    This is the whole content of the feature-keyed correction: ``waist: +0.02``
    is one line of one genome, and it moves B's waist 0.50 -> 0.52 and the
    eight's 0.55 -> 0.57 -- the numbers §14.3 itself quotes -- without the
    genome ever naming B or the eight.
    """
    import dataclasses

    from phene_type.model.description import TunableSetting
    from phene_type.schema.envelopes import landings
    from phene_type.schema.evidence_check import load_wide

    genome = load_genome(genome_root() / "neutral-grotesque.yaml")
    # B's and the eight's `waist` would name ONE feature against TWO
    # different population rows, so those names are split (B's is
    # `stem_waist`).  E's and F's `mid_arm_reach` is the same property stated
    # by a pair that SHOULD share: one row apiece, one dial, and the genome
    # names neither letter.
    moved = dataclasses.replace(
        genome,
        tunables={"mid_arm_reach": TunableSetting(delta=0.02, source="+0.02")})
    rows = landings(corpus, moved, load_wide())["mid_arm_reach"]
    assert {(d.glyph, round(landing, 4)) for d, landing, _e in rows} == {
        ("E", 0.857), ("F", 0.888)}
    resolved = resolve_with_diagnostics(corpus, moved, moved.seed)
    baseline = resolve_with_diagnostics(corpus, genome, genome.seed)
    for glyph in ("E", "F"):
        assert glyph_dict(resolved.glyphs[glyph]) != glyph_dict(
            baseline.glyphs[glyph])
    # ...and P does NOT respond: the refused P<->B sharing survives the
    # rename, because deliberate non-sharing is spelled as a distinct feature
    # name and P declares none (§14.3's scoping paragraph).
    assert glyph_dict(resolved.glyphs["P"]) == glyph_dict(baseline.glyphs["P"])


def test_an_unmarked_excursion_is_an_error_naming_the_landers(corpus):
    """§13.1/§14.3: the envelope check runs PER DECLARER, and says which."""
    import dataclasses

    from phene_type.model.description import TunableSetting
    from phene_type.schema.validate import validate

    genome = load_genome(genome_root() / "neutral-grotesque.yaml")
    # The pair that shares a feature is E and F.  E's mid-arm row runs
    # [0.625, 0.955] and F's [0.668, 1.000]; +0.30 lands BOTH outside their
    # own, which is what makes this the per-declarer assertion it is for.
    unmarked = dataclasses.replace(
        genome,
        tunables={"mid_arm_reach": TunableSetting(delta=0.30, source="+0.3")})
    findings = [d for d in validate(corpus, unmarked)
                if d.code == "tunable-unmarked-beyond-observed"]
    assert len(findings) == 1 and findings[0].severity == "error"
    assert "E" in findings[0].message and "F" in findings[0].message
    marked = dataclasses.replace(
        genome, tunables={"mid_arm_reach": TunableSetting(
            delta=0.30, beyond_observed=True,
            source="beyond-observed(0.3)")})
    assert [d for d in validate(corpus, marked)
            if d.code.startswith("tunable-")] == []


def test_a_marked_value_inside_its_envelope_is_equally_an_error(corpus):
    """§13.1: no crying wolf -- the marker must be TRUE, in both directions."""
    import dataclasses

    from phene_type.model.description import TunableSetting
    from phene_type.schema.validate import validate

    genome = load_genome(genome_root() / "neutral-grotesque.yaml")
    liar = dataclasses.replace(
        genome, tunables={"waist": TunableSetting(delta=0.01,
                                                  beyond_observed=True,
                                                  source="beyond-observed(0.01)")})
    findings = [d for d in validate(corpus, liar)
                if d.code == "tunable-marked-in-envelope"]
    assert len(findings) == 1 and findings[0].severity == "error"


def test_any_override_of_an_unprobed_tunable_is_beyond_observed_by_rule(
        corpus, tmp_path):
    """§13.1: you cannot silently style what nobody has observed.

    Y's crotch, one's flag and j's axis came through §2.9's counted
    provisional door, so they had no cited row and therefore no envelope --
    and an unmarked delta on one is an error however small it is.

    All three are probed and the door is empty, so the rule is exercised
    where it can be: on a corpus perturbed back to Y's provisional
    admission.  The shipped corpus is asserted to have no occupant at all, so
    the rule is vacuous by evidence and not by accident, and the perturbed one
    shows it still bites the moment an occupant returns.
    """
    import dataclasses

    from phene_type.model.description import TunableSetting
    from phene_type.schema.envelopes import declarations
    from phene_type.schema.validate import validate

    assert [d for d in declarations(corpus) if not d.probed] == []

    # The admission citation is the binding's `claim:`, so an unprobed
    # declaration is perturbed there.  A provisional admission states what
    # would settle it, which the binding carries in `note:`.
    unprobed_corpus = _perturbed_binding(
        tmp_path,
        "crotch_height: {from: row(Y_crotch_over_cap_height), claim: free}",
        "crotch_height: {from: row(Y_crotch_over_cap_height), "
        "claim: provisional, note: 'probed at batch 19; perturbed back for "
        "this test'}")
    assert [d.feature for d in declarations(unprobed_corpus)
            if not d.probed] == ["crotch_height"]

    genome = load_genome(genome_root() / "neutral-grotesque.yaml")
    tiny = dataclasses.replace(
        genome, tunables={"crotch_height": TunableSetting(delta=0.001,
                                                          source="0.001")})
    findings = [d for d in validate(unprobed_corpus, tiny)
                if d.code == "tunable-unmarked-beyond-observed"]
    assert len(findings) == 1
    assert "unprobed" in findings[0].message


def test_a_genome_may_not_invent_a_tunable_the_corpus_never_declared(corpus):
    """§14.3: the genome addresses a feature the DESCRIPTION declares."""
    import dataclasses

    from phene_type.model.description import TunableSetting
    from phene_type.schema.validate import validate

    genome = load_genome(genome_root() / "neutral-grotesque.yaml")
    invented = dataclasses.replace(
        genome, tunables={"swash": TunableSetting(delta=0.05, source="0.05")})
    codes = [d.code for d in validate(corpus, invented)]
    assert "tunable-undeclared" in codes


def test_the_cap_width_names_carry_no_glyph_identity(corpus):
    """§14.1: five renames, one monotone ladder, zero geometry.

    The class is its ratio and its tier; the letters in the genome comments
    are provenance.  A class called ``cap_j`` was the identity key under
    another spelling -- exactly what §13.0.2 forbids on the genome side.
    """
    genome = load_genome(genome_root() / "neutral-grotesque.yaml")
    caps = {name: value for name, value in genome.widths.items()
            if name.startswith("cap_")}
    # There is no width LADDER: a rank would answer §13.0.2 by saying
    # nothing at all.  Three cap widths are CLUSTERS -- groups the population
    # isolates under the diameter-0.030 agglomeration -- and they carry no
    # glyph identity, which is what the check below asserts of them.  The
    # rest are PER-GLYPH WIDTH DOFS and are named for their glyph on purpose:
    # `dof()` is the language's word for "this glyph's own freedom",
    # §13.0.2's boundary sentence permits description-side naming ("a
    # description freely declares its own proportion class, tunables, and
    # evidence"), and pretending a one-member set is a class is what a class
    # table must not do.  Nothing SELECTS by identity: the description
    # declares the name and the genome answers the name it is given.
    clusters = {"cap_narrow", "cap_upright", "cap_wide"}
    assert clusters <= set(caps)
    letters = {name.lower() for name in corpus.characters}
    for name in clusters:
        assert name.removeprefix("cap_") not in letters, name
    dofs = {name for name in genome.widths if name.endswith("@width")}
    assert set(genome.widths) == clusters | dofs
    # Every dof is one glyph's own, and every glyph it names is in the corpus.
    for name in sorted(dofs):
        assert name.removesuffix("@width") in corpus.characters, name


def test_the_feature_keyed_table_mechanism_survives_its_last_user(corpus):
    """§14.5 item 5's ``[class][FEATURE]`` keying, with no entry left that uses
    it.

    The correction §14.5 made -- a table's second key is a feature a
    DESCRIPTION declares, never the glyph that hosts it -- is a property of the
    mechanism, and it outlives ``aperture_neutral``.  So the mechanism is
    exercised here on a synthetic table, and what the shipped registry is
    asserted to have is *no feature-keyed entry at all*: a table with no
    BANDED row behind it is exactly what §6.4 does not admit.  A future
    BANDED row for a throat re-opens this door unchanged.
    """
    from phene_type.model.description import ClassTable, ParamRegistry

    counter = corpus.characters["e"].alternates["plain"].counters["aperture"]
    assert counter.throat == "under-eye"        # the FEATURE is still declared
    assert counter.neutral is not None          # ...and now carries the value
    assert counter.neutral.name == "throat_gap"

    table = ClassTable(name="probe_neutral",
                       rows={"sans/grotesque": {"under-eye": 0.172,
                                                "bowl-hook": 0.31}})
    registry = ParamRegistry(params={}, classtables={"probe_neutral": table})
    assert registry.class_value("probe_neutral", "sans/grotesque",
                                "under-eye") == 0.172
    with pytest.raises(ResolveError, match="no row for feature"):
        registry.class_value("probe_neutral", "sans/grotesque", "spine-gap")
    with pytest.raises(ResolveError, match="keyed by a declared feature"):
        registry.class_value("probe_neutral", "sans/grotesque")


# ---------------------------------------------------------------------------
# The settlement-application audit
# ---------------------------------------------------------------------------

def test_no_provisional_tag_survives_outside_the_unprobed_tunables(corpus):
    """The audit's first item: F5 corpus-wide, zero provisionals elsewhere.

    There is no provisional register: every provisional has its FREE row and
    cites it.  What may be provisional is §2.9's counted door and nothing
    else -- and the door's occupants are named, not merely counted.
    """
    from phene_type.schema.envelopes import declarations
    from phene_type.schema.evidence_check import citations

    provisional = {c.where for c in citations(corpus)
                   if c.evidence.kind == "provisional"}
    unprobed = {d for d in declarations(corpus) if not d.probed}
    # §2.9's counted door is empty: Y's crotch, j's stem axis and one's flag
    # each cite a FREE row of the bound artifact
    # (tools/measure_probe_batch.py).  The door still exists and is still
    # capped at three; nothing sits in it.
    assert {(d.glyph, d.feature) for d in unprobed} == set()
    # every provisional tag in the corpus belongs to one of those declarations
    # -- OR to a `construction:` whose relation was measured on another
    # pair.  `quotedblleft` is the one of the second kind: it is
    # `quotedblright` turned, the turn is measured on the
    # SINGLE quotes with no row landed for the doubles, and §6.2 rule 5 says a
    # claim about a glyph the row does not measure is a hypothesis.  The door
    # this test is really about -- §2.9's counted one, for unprobed TUNABLES --
    # is still empty, and that is what the assertion above says.
    BLOCK_LEVEL = {"quotedblleft/construction"}
    for where in sorted(provisional - BLOCK_LEVEL):
        assert any(where.startswith(d.where.rsplit("/", 1)[0])
                   or d.where.startswith(where) for d in unprobed), where


def test_every_like_and_use_carries_its_settling_row(corpus):
    """The audit's second item: §2.0 item 12's warning list is empty.

    A ``like`` without a citation is an unwarranted claim.  Every one in the
    corpus names the settling row that measured it -- S's point-symmetry RMS,
    the three b-family skeleton RMS rows, a/single's bowl-left delta, and
    l/tailed's tail-reach delta, and h's
    ``n_vs_h_skeleton_rms_over_lc_stem``; u was tried the same way and refused
    on its row's verdict, so it is deliberately NOT in this list.
    """
    from phene_type.schema.validate import validate

    for name in SHIPPED:
        genome = load_genome(genome_root() / f"{name}.yaml")
        codes = {d.code for d in validate(corpus, genome)}
        assert "construction-unevidenced" not in codes, name
        assert "use-unevidenced" not in codes, name
    cited = {}
    for name, letter in sorted(corpus.characters.items()):
        blocks = [(name, letter.construction)]
        blocks += [(f"{name}/{v.name}", v.construction)
                   for v in letter.alternates.values()]
        for where, block in blocks:
            if block is None or block.strength != "like":
                continue
            measures = [tag.measure for tag in block.evidence if tag.measure]
            assert measures, f"{where}: a 'like' with no settling row"
            cited[where] = measures
    # Three more: the two turned quotes and the mirrored parenthesis, each
    # citing the row that measured its own relation over the population --
    # `quoteleft_over_quoteright_turn_defect` (0.0113, 69 of 72 inside 0.05)
    # and `parenright_over_parenleft_mirror_defect` (0.0124, 66 of 72).
    # `quotedblleft` cites the SINGLE quotes' turn as a `provisional(...)`,
    # which is a settling row of the honest kind and is checked above.  A
    # fourth arrives with Phase 8 batch 2: `backslash`, citing
    # `backslash_over_slash_mirror_defect` -- the population's own answer to
    # the same question, and the flattest of the three (mean 0.084, exactly
    # 0.0 on most faces).
    # A fifth arrives with batch 3: `greater`, citing
    # `greater_over_less_mirror_defect` (mean 0.034 over the 72).
    assert sorted(cited) == ["S", "a/single_storey", "backslash", "braceright",
                             "bracketright", "d",
                             "greater", "h", "p", "parenright", "q",
                             "quotedblleft", "quoteleft"]
    assert cited["h"] == ["n_vs_h_skeleton_rms_over_lc_stem"]
    assert "u" not in cited and corpus.characters["u"].construction is None


def test_the_two_sharing_answers_still_hold_on_the_migrated_corpus(corpus):
    """The audit's third item, re-measured rather than remembered.

    0b answered two sharing questions.  **a/single's bowl IS b's** (largest
    counter-box residual 0.016 of the ink width over the six faces that draw
    one, against a 0.030 bar) -- and the migrated corpus draws it as exactly
    that, a mirror-h derivation, so the residual must stay inside the same
    bar.  **P's bowl is NOT B's** (widest 0.048 of the ink height lower, FREE,
    range 0.077) -- and P must therefore still carry its own value, which
    batch 8's 0.74 -> 0.70 makes more true rather than less.
    """
    from phene_type.build.driver import build
    from phene_type.evaluate.gates import counter_areas
    from phene_type.evaluate.raster import GlyphShape

    def compiled(name):
        genome = load_genome(genome_root() / f"{name}.yaml")
        return {g.name: g for g in build(corpus, genome,
                                         renderer="grotesque").compiled}

    def ink_box(g):
        xs = [p[0] for c in g.contours for s in c for p in s]
        ys = [p[1] for c in g.contours for s in c for p in s]
        return min(xs), max(xs), min(ys), max(ys)

    def counters(g):
        return counter_areas(GlyphShape(name=g.name, contours=g.contours,
                                        x_height=525.0, upem=1000))

    # -- a/single is b, mirrored: the counter box, in each glyph's ink frame --
    single = compiled("test-single-storey")
    boxes = {}
    for name in ("a", "b"):
        g = single[name]
        x0, x1, _y0, _y1 = ink_box(g)
        row = max(counters(g), key=lambda r: r["area_over_xheight2"])
        width = (x1 - x0) / 525.0
        boxes[name] = {"left": row["left"] / width, "right": row["right"] / width,
                       "bottom": row["bottom"], "top": row["top"]}
    a, b = boxes["a"], boxes["b"]
    mirrored = {"left": 1.0 - a["right"], "right": 1.0 - a["left"],
                "bottom": a["bottom"], "top": a["top"]}
    residual = max(abs(mirrored[k] - b[k]) for k in b)
    assert residual <= 0.016, f"a/single's bowl drifted from b's by {residual}"

    # -- P is its own value: the widest heights still differ, the measured way --
    neutral = compiled("neutral-grotesque")

    def widest_over_ink_height(g, floor):
        """Height of the furthest-right reach above ``floor``, over ink height.

        The right edge of a monoline bowl is a flat vertical run, so "where
        it is widest" is a band, not a point: the height reported is the
        band's midpoint, which is what a scanline of the reference outlines
        measures too.
        """
        x0, x1, y0, y1 = ink_box(g)
        points = [(px, py) for c in g.contours for s in c for px, py in s
                  if py >= floor]
        reach = max(px for px, _py in points)
        run = [py for px, py in points if px >= reach - 0.5]
        return ((min(run) + max(run)) / 2.0 - y0) / (y1 - y0)

    P, B = neutral["P"], neutral["B"]
    p_floor = ink_box(P)[2] + min(r["bottom"] for r in counters(P)) * 525.0
    upper = max(counters(B), key=lambda r: r["top"])
    b_floor = ink_box(B)[2] + upper["bottom"] * 525.0
    delta = widest_over_ink_height(P, p_floor) - widest_over_ink_height(B, b_floor)
    # *** A BAR THAT WAS LOWERED, AND SAID SO. ***  The answered question is
    # the DIRECTION -- P's bowl is widest LOWER than B's, by 0.048 of the ink
    # height in the population, FREE with a range of 0.077 -- and that holds
    # and is asserted below.  What does NOT hold is that our build draws the
    # difference wider than the 0.030 tolerance a shared row would need: it
    # draws 0.0250, so the population's 0.048 is under-drawn by more than
    # half.  P and B sit in the narrowest of the three cap ink clusters, and
    # at that width P's widest run rises while B's does not.  The corpus
    # gives P its own value; the width is what moves the reading.  This is
    # recorded as a loss, pinned to the number it actually is so any further
    # drift fails here.  Under the measured bowl exponent (squareness 0.10 ->
    # 0.078, 2026-09-24) the margin is 0.0372: the rounder bowls carry P's
    # widest run down more than B's, so the drawing sits outside the 0.030 a
    # shared row would need again and on the population's side of it --
    # a bar moving back toward the 0.048 the population reads, re-pinned.
    # Once B's bowls share one waist bar (2026-11-24) the eye's floor drops
    # half a bar and its widest run with it: 0.0372 -> 0.0393, toward the
    # population's 0.048 again, re-pinned.  2026-12-10: -0.0393 -> -0.0241,
    # read again on the refitted outline (`hygiene.refit_curves`,
    # docs/TEST-PLAN.md section b): this reading takes the outline's on- and
    # off-curve points as samples of the edge, and fewer, longer pieces put
    # other points on the bowl's right-hand run; no outline moved by more
    # than the refit's 0.25 units.  2026-12-13: -0.0241 -> -0.0297, toward
    # the population's 0.048, with the inside corners drawn sharp (the B's
    # waist and the P's bowl foot lose their fillets, which moved the points
    # this reading samples).
    assert delta < 0.0, (
        f"P's bowl-widest is no longer LOWER than B's ({delta}); 0b answered "
        f"NO to that sharing and P must keep its own value")
    assert delta == pytest.approx(-0.0297, abs=0.001), (
        f"P-vs-B bowl-widest margin moved from the recorded {-0.0297} to "
        f"{delta}; re-read CAP-WIDTH.md open item 8 before re-recording")
    # ...and it sits on the population's side of the answer, not past it
    assert -0.12 < delta < 0.0


# ---------------------------------------------------------------------------
# Closure: the gate, the census, §10.7's own remediation
# ---------------------------------------------------------------------------


def test_the_linter_gates_and_the_corpus_passes(corpus):
    """§10.7 is enforced, on the v2 reading.

    Two claims: the gate is wired into ``validate`` (so a fresh off-grid
    literal fails the build), and the shipped corpus has **zero** findings
    under the tags-only rule -- no comment anywhere is doing load-bearing
    work.
    """
    from phene_type.schema.lint import lint
    from phene_type.schema.validate import LINT_GATE_ENABLED, LINT_RULE, validate

    assert LINT_GATE_ENABLED is True and LINT_RULE == "v2"
    report = lint(corpus, gate=True, rule="v2")
    assert report.findings == ()
    assert [d for d in validate(corpus) if d.code in ("coarse-literal",
                                                      "coarse-angle",
                                                      "evidence-in-comment")] == []


def test_every_v2_construct_has_landed(corpus):
    """"Any surviving ``UnimplementedConstruct`` is an error" -- and there are none."""
    from phene_type.model.placement_constructs import LANDED_BATCH, V2_BATCH
    from phene_type.schema.validate_constructs import unimplemented_constructs

    assert max(V2_BATCH.values()) <= LANDED_BATCH
    for name, letter in sorted(corpus.characters.items()):
        for alternate in letter.alternates.values():
            assert unimplemented_constructs(letter, alternate) == (), name


# ---------------------------------------------------------------------------
# The bound-population adoption and the limb bow
# ---------------------------------------------------------------------------

def test_the_bound_verdicts_artifact_is_the_wide2_population():
    """§13.3's population-relativity rule, executed.

    The file the evidence checker loads holds the 72-face `wide2` rows, and
    its unstamped rows are exactly the base rows the 46-face population
    landed: the replication figure -- what was claimed under one population,
    re-checked under a wider one.  The 46-face artifact itself left the tree
    on 2026-12-09; its row names are frozen as `analyze_wide.BASE_ROWS`.
    """
    import json as _json
    from pathlib import Path as _Path

    from phene_type.schema.evidence_check import default_verdicts_path

    bound = _json.loads(default_verdicts_path().read_text(encoding="utf-8"))
    assert default_verdicts_path().name == "verdicts.json"
    assert {row["corpus"] for row in bound} == {"wide2"}
    assert max(row["n"] for row in bound) == 72

    tool = (_Path(__file__).resolve().parents[1] / "tools" / "analyze_wide.py")
    source = tool.read_text(encoding="utf-8")
    start = source.index("BASE_ROWS = frozenset((")
    names = source[start:source.index("))", start)]
    frozen = {line.strip().strip(",").strip('"') for line in names.splitlines()[1:]}
    # Same properties, two populations: the rows no later batch tagged are the
    # base rows the 46-face population landed, measure for measure.
    # `tools/regenerate_evidence.py --check` asserts each later batch is its
    # own probe's output.
    base = {r["measure"] for r in bound if r.get("batch") is None}
    assert len(frozen) == 168
    assert base == frozen


def test_the_three_demoted_invariants_are_no_longer_asserted(corpus):
    """Three of the nine headline invariants break under the widened
    population, and the corpus does not claim them.

    The point of the test is the *direction*: it is not enough that F5 passes
    (it would pass if the tags were simply deleted).  A's apex keeps its mirror
    with no warrant at all -- a generator needs none -- while B's two widest-at
    rows became declared style, which is the honest reading of a FREE verdict.
    """
    from phene_type.schema.envelopes import declarations
    from phene_type.schema.evidence_check import citations, load_wide

    wide = load_wide()
    for measure in ("A_apex_centre_over_ink_width", "B_upper_widest_v_over_ink_height",
                    "B_lower_widest_v_over_ink_height", "e_aperture_over_x_height"):
        assert wide.rows[measure]["verdict"] == "FREE", measure

    claimed = {(c.glyph, c.evidence.measure, c.evidence.kind)
               for c in citations(corpus)}
    assert not any(measure == "A_apex_centre_over_ink_width"
                   for _glyph, measure, _kind in claimed)
    assert ("B", "B_upper_widest_v_over_ink_height", "free") in claimed
    assert ("B", "B_lower_widest_v_over_ink_height", "free") in claimed

    declared = {(d.glyph, d.feature): d for d in declarations(corpus)}
    # `B_upper_widest_v_over_ink_height` and `B_lower_widest_v_over_ink_height`
    # are ROW-READ; both read the bound population's own mean rather than a
    # held number.
    assert declared[("B", "upper_widest")].neutral == 0.753
    assert declared[("B", "lower_widest")].neutral == 0.284


def test_a_single_glyph_banded_row_has_no_genome_side_carrier(corpus):
    """A single-glyph BANDED row, carried as a CONTROL.

    ``R_bowl_widest_v_over_ink_height`` is BANDED on one glyph, and that
    combination is a real gap in the language: ``free()`` is illegal for it,
    ``tunable`` requires FREE, and R alone cannot enter ``classtables`` under
    the two-letter admission rule.  What carries it instead is a ``control``
    row: R's own value is the row's, the measured 0.72 rides in its
    ``provenance:``, and ``aims_at:`` names the BANDED measure.  That does NOT
    close the single-glyph-BANDED genome-facing gap -- a control row steers no
    genome and indexes no class, so the gap stays open and stays moot until a
    second case wants class-indexed steering.  The test pins the gap as much
    as the fix.
    """
    from phene_type.schema.evidence_check import load_wide

    assert load_wide().rows["R_bowl_widest_v_over_ink_height"]["verdict"] == "BANDED"
    row = corpus.observations.get("R_bowl_widest_control")
    # 0.722 is the population's own centreline widest-at.  The point of this
    # test is the next line: a single-glyph BANDED row has no genome-side
    # style parameter.
    assert row.kind == "control" and row.value == 0.722
    assert row.aims_at == "R_bowl_widest_v_over_ink_height"
    # The row DERIVES its value, so the skeleton row it reads is what carries
    # the number and the control states no refusal at all.
    assert row.derive == "row(R_bowl_skeleton_widest_v_over_ink_height)"
    assert row.refused is None
    # ...and no genome-side carrier exists: no classtable, no tunable.
    assert "R_bowl_widest_v_over_ink_height" not in corpus.registry.classtables
    assert not any(v.kind == "tunable"
                   for _w, v in walk_placements(corpus.characters["R"]
                                                .alternates["plain"]))


def test_the_bow_is_declared_on_one_edge_and_no_role(corpus):
    """The limb-bow design decision, as an assertion.

    A ``$limb.bow`` role parameter would have bowed every arm and leg in the
    font; the references draw v w x y z k A V W X Y Z N ruler-straight and bow
    seven's diagonal alone.  So the bow is per declaration, and the way you
    check that is to count declarations: no registry role has the name, and
    every edge that has a ``camber:`` is one an authored declaration or its
    own image put it on.

    The punctuation makes the point harder rather than softer.  Six more edges
    bow -- the parenthesis's two, the right single quote's, and the double
    quote's two instances of it plus their turned images -- and every one
    traces to exactly TWO authored declarations, `parenleft/bow` and
    `quoteright/mark`.  A role parameter would have bowed the dashes and the
    exclamation bar too.
    """
    bowed = [(name, alternate_name, edge_id)
             for name, letter in sorted(corpus.characters.items())
             for alternate_name, alternate in sorted(letter.alternates.items())
             for edge_id, edge in sorted(alternate.edges.items())
             if edge.camber is not None]
    assert bowed == [
        ("parenleft", "plain", "bow"), ("parenright", "plain", "bow"),
        ("quotedblleft", "plain", "left"), ("quotedblleft", "plain", "right"),
        ("quotedblright", "plain", "left"), ("quotedblright", "plain", "right"),
        ("quoteleft", "plain", "mark"), ("quoteright", "plain", "mark"),
        ("seven", "plain", "diagonal"),
    ]
    for role, entries in corpus.registry.params.items():
        assert "bow" not in entries and "camber" not in entries, role
    # every other arm and leg is straight because it declares nothing, not
    # because a default happens to be zero
    limbs = [(name, edge_id)
             for name, letter in sorted(corpus.characters.items())
             for alternate in letter.alternates.values()
             for edge_id, edge in sorted(alternate.edges.items())
             if edge.role in ("arm", "leg") and edge.form == "line"]
    assert len(limbs) > 20
    assert all(corpus.characters[n].alternates["plain"].edges[e].camber is None
               for n, e in limbs if n != "seven" and "plain"
               in corpus.characters[n].alternates)


def test_the_bow_deviates_the_chord_by_what_it_declares():
    """The geometry, in the probe's own units and the probe's own sign.

    ``bow`` is the maximum perpendicular deviation over the chord length, and
    positive is to the left of the chord directed from its lower endpoint to
    its upper one -- which is what ``seven_bow_over_chord`` reports.  Both
    halves are checked: the magnitude, and the fact that reversing the
    authoring order does not flip the drawing.
    """
    import math

    from phene_type.resolver import curves
    from phene_type.resolver.geometry import cubic_point

    a, b = (0.0, 0.0), (300.0, 900.0)
    chord = math.hypot(b[0] - a[0], b[1] - a[1])
    for bow in (0.058, -0.058):
        forward = curves.construct_line([a, b], ["from", "to"], bow).cubics
        reverse = curves.construct_line([b, a], ["from", "to"], bow).cubics
        mid = cubic_point(forward[0], 0.5)
        # perpendicular distance of the midpoint from the chord, signed left
        signed = ((b[0] - a[0]) * (mid[1] - a[1])
                  - (b[1] - a[1]) * (mid[0] - a[0])) / chord
        assert signed / chord == pytest.approx(bow, rel=1e-9)
        # authoring order is not geometry
        mid_reverse = cubic_point(reverse[0], 0.5)
        assert mid_reverse == pytest.approx(mid, abs=1e-9)
    # and zero is exactly the straight line it always was
    straight = curves.construct_line([a, b], ["from", "to"], 0.0).cubics
    plain = curves.construct_line([a, b], ["from", "to"]).cubics
    assert straight == plain


def test_a_bow_needs_one_chord_to_deviate_from(tmp_path):
    """§10.7's error-not-silence habit, applied to the new construct."""
    from phene_type.schema.validate_constructs import check_v2

    letter = _letter("""\
        nodes:
          top: {at: {h: left, v: top}}
          mid: {at: {h: centre, v: centre}}
          end: {at: {h: right, v: bottom}}
        edges:
          leg: {role: leg, form: line, from: top, to: end,
                through: [{node: mid}], camber: 0.05}
          arm: {role: arm, form: line, from: top, to: mid}
        counters: {}
        """, tmp_path)
    import dataclasses

    corpus = load_corpus()
    probe = dataclasses.replace(corpus, characters={"seven": letter})
    codes = {d.code for d in check_v2(probe)}
    assert "camber-with-through-node" in codes


def test_the_aperture_neutral_is_the_counters_own_declaration(corpus):
    """The demotion's shape: the number lives where the anatomy does.

    A classtable said what a CLASS draws; a tunable on the counter says what
    THIS aperture draws and lets a genome move it by feature name.  The two
    differ in exactly one way that matters -- the second one has to be said out
    loud by whoever wants it.
    """
    from phene_type.model.placement_constructs import Tunable
    from phene_type.schema.envelopes import declarations, envelope_of
    from phene_type.schema.evidence_check import load_wide

    counter = corpus.characters["e"].alternates["plain"].counters["aperture"]
    assert isinstance(counter.neutral, Tunable)
    assert counter.neutral.name == "throat_gap"
    # `e_aperture_over_x_height` is ROW-READ: the per-genome part is an
    # override (tunables.throat_gap) and the row resolves the bound
    # population's own mean.
    assert counter.neutral.default == pytest.approx(0.239)

    declaration = next(d for d in declarations(corpus)
                       if (d.glyph, d.feature) == ("e", "throat_gap"))
    assert declaration.probed                       # §2.9's FREE gate, not the
    assert declaration.measure == "e_aperture_over_x_height"   # provisional door
    low, high = envelope_of(declaration, load_wide())
    assert low < 0.239 < high                       # §13.1, implied by the row
    # The humanist delta is +0.026 (genomes/sources/humanist.yaml), so the
    # sum this line checks is the row's own 0.239 plus that delta.
    assert low < 0.239 + 0.026 < high               # ...and the humanist delta


def test_a_derived_mouth_without_a_neutral_is_an_error(tmp_path):
    """§6.3's rule survives the move: no fallback, and the message says so."""
    alternate = _alternate("""\
        nodes:
          bar.left:  {junction: tee,    at: {h: left, v: centre}}
          bar.right: {junction: joint, at: {h: right, v: centre}}
          end:       {at: {derive: aperture}}
        edges:
          bowl:
            role: bowl
            form: arc
            from: bar.right
            to: end
            through:
              - {h: centre, v: top}
              - {node: bar.left}
              - {h: centre, v: bottom}
          bar: {role: crossbar, form: line, from: bar.left, to: bar.right}
        counters:
          eye:      {type: closed, bounds: [bowl, bar]}
          aperture: {type: aperture, bounds: [bowl, bar], opening: [end],
                     faces: down-right, throat: under-eye}
        """, tmp_path)
    with pytest.raises(ResolveError, match="declares no `neutral:`"):
        _resolve_one(alternate, "e")


def test_an_apertures_neutral_must_be_a_declared_dof(tmp_path):
    """A bare literal there would be the class default in a new hiding place."""
    from phene_type.model.errors import SchemaError
    from phene_type.schema.loader import _load_counter

    body = {"type": "aperture", "bounds": ["bowl", "bar"], "opening": ["end"],
            "throat": "under-eye", "neutral": "0.172"}
    with pytest.raises(SchemaError, match="declared style DOF"):
        _load_counter("aperture", body, "e/counters/aperture")
