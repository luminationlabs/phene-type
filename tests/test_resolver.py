"""Resolver tests: form constructors, splitting, determinism, frame invariants.

Covers TEST-PLAN §h's "unit: curves/resolver" row and the parts of §e and §f1
that are about the resolver rather than the compiled font: G2 continuity where
ARCHITECTURE §5.3 promises it, the arch's computed blend point, the spring
via-frame rule, edge splitting as an exact reparametrization, aperture travel
limits, byte-identical canonical dumps across runs and seeds, and the
ink-referenced frame insets.
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from phene_type.model.errors import ResolveError
from phene_type.resolver import curves
from phene_type.resolver.aperture import solve_displacement
from phene_type.resolver.dump import canonical_json, glyph_dict
from phene_type.resolver.geometry import (
    count_inflections,
    cubic_curvature,
    distance,
    nearest_on_cubics,
    polyline,
)
from phene_type.resolver.resolve import APERTURE_CLAMP, resolve, resolve_with_diagnostics
from phene_type.resolver.split import split_path
from phene_type.schema.validate import effective_alternates
from phene_type.schema.loader import genome_root, load_corpus, load_genome

#: The development set; still named where a specific letter's defect
#: motivated a rule.  Coverage assertions run over the shipped corpus, which
#: is a-z + period + comma.
HOSTILE_SIX = ("a", "e", "g", "n", "o", "s")


@pytest.fixture(scope="module")
def corpus():
    return load_corpus()


@pytest.fixture(scope="module")
def neutral():
    return load_genome(genome_root() / "neutral-grotesque.yaml")


@pytest.fixture(scope="module")
def glyphs(corpus, neutral):
    return resolve(corpus, neutral)


def _joins(centerline):
    """``(curvature before, curvature after)`` at every interior join."""
    return [(cubic_curvature(centerline[index], 1.0),
             cubic_curvature(centerline[index + 1], 0.0))
            for index in range(len(centerline) - 1)]


# ---------------------------------------------------------------------------
# form constructors
# ---------------------------------------------------------------------------

def test_kappa_matches_the_circle_constant():
    """squareness 0 is a true ellipse; the mapping is monotone (decision 24)."""
    assert curves.kappa(2.0) == pytest.approx(0.5522847498307936, abs=1e-12)
    assert curves.kappa(2.4) > curves.kappa(2.0)
    assert curves.kappa(6.0) > curves.kappa(2.4)


def test_loop_is_g2_at_every_join():
    """A ``loop`` is one closed G2 cycle (ARCHITECTURE §5.3)."""
    loop = curves.construct_ring(50.0, 450.0, 500.0, 40.0, 2.4)
    assert len(loop.cubics) == 4
    for before, after in _joins(loop.cubics + loop.cubics[:1]):
        assert before == pytest.approx(after, rel=1e-6)
    assert count_inflections(loop.cubics) == 0


def test_loop_kisses_its_box():
    loop = curves.construct_ring(50.0, 450.0, 500.0, 40.0, 2.4)
    points = polyline(loop.cubics)
    assert min(p[0] for p in points) == pytest.approx(50.0, abs=0.5)
    assert max(p[0] for p in points) == pytest.approx(450.0, abs=0.5)
    assert min(p[1] for p in points) == pytest.approx(40.0, abs=0.5)
    assert max(p[1] for p in points) == pytest.approx(500.0, abs=0.5)


def test_squareness_fills_the_box(neutral):
    """A squarer superellipse encloses more area for the same box."""
    def area(exponent: float) -> float:
        points = polyline(curves.construct_ring(0.0, 100.0, 100.0, 0.0, exponent).cubics)
        total = 0.0
        for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]):
            total += x0 * y1 - x1 * y0
        return abs(total) / 2.0
    assert area(2.0) < area(2.4) < area(6.0)


def test_arc_has_no_inflection_and_is_g2(glyphs):
    """e's bowl is one curved run through four extremes (§3.2)."""
    bowl = [s for s in glyphs["e"].segments if s.parent_edge == "bowl"]
    for segment in bowl:
        assert count_inflections(segment.centerline) == 0
    first = bowl[0]
    for before, after in _joins(first.centerline):
        assert before == pytest.approx(after, rel=0.02)


def test_arc_endpoint_truncation_keeps_the_authored_point(glyphs):
    """The virtual-extreme construction still ends exactly where authored.

    G's bowl is the corpus's remaining witness: both of its terminals are
    non-extremes, so both are constructed on the virtual extreme the
    superellipse would reach and truncated back.  (e's mouth is not authored
    at all, and its endpoint-free construction is asserted in
    ``tests/test_constructs_on_letters.py``.)
    """
    G = glyphs["G"]
    for terminal in G.terminals:
        segment = next(s for s in G.segments if s.id == terminal.segment)
        end = (segment.centerline[-1][3] if terminal.which_end == "end"
               else segment.centerline[0][0])
        assert end == pytest.approx(terminal.position, abs=1e-6), terminal.id


def test_arch_blends_into_a_straight_run(glyphs):
    """The blend point is computed, and the run into ``to`` is straight (§3.2)."""
    arch = next(s for s in glyphs["n"].segments if s.parent_edge == "arch")
    last = arch.centerline[-1]
    xs = {round(point[0], 3) for point in last}
    assert len(xs) == 1, "the straight run is not vertical"
    assert last[3][1] == pytest.approx(0.0, abs=1e-6)
    assert cubic_curvature(last, 0.5) == pytest.approx(0.0, abs=1e-9)
    blend = last[0]
    # the blend sits at `$shoulder.descent`, the far quadrant's own height,
    # not at the springing's: the population's arch springs low and lands
    # high (2026-09-28), and the two quadrants are two dials
    descent = float(glyphs["n"].style.params["shoulder"]["descent"])
    assert blend[1] == pytest.approx(descent * glyphs["n"].frame.x_height, abs=1e-6)
    spring = next(j for j in glyphs["n"].junctions if j.id == "spring")
    assert blend[1] > spring.position[1]


def test_arch_entry_angle_measured_from_the_stem(glyphs, neutral):
    """§f2's skeleton assertion, on the resolver's own data."""
    spring = next(j for j in glyphs["n"].junctions if j.id == "spring")
    arch = next(m for m in spring.members if m.segment.endswith("arch"))
    upward = next(m for m in spring.members
                  if m.segment.endswith("stem#0") and m.which_end == "end")
    entry = float(neutral.roles["shoulder"]["entry_angle"])
    assert abs(upward.tangent_deg - arch.tangent_deg) == pytest.approx(entry, abs=0.5)


def test_spring_uses_the_via_opposite_frame(glyphs, neutral):
    """n's branch sits at ``v = spring`` for an arch with ``via: up`` (B4)."""
    spring = next(j for j in glyphs["n"].junctions if j.id == "spring")
    expected = float(neutral.roles["shoulder"]["spring"]) * glyphs["n"].frame.x_height
    assert spring.position[1] == pytest.approx(expected, abs=1e-6)


def test_arch_rejects_a_blend_beyond_its_endpoint():
    with pytest.raises(ResolveError, match="blend point"):
        curves.construct_arch(start=(0.0, 400.0), entry=(0.3, 0.95), apex_y=480.0,
                              end=(300.0, 450.0), exponent=2.0)


def test_scurve_pins_its_ink_extremes(corpus, glyphs):
    """A waypoint authored ON a frame limit is inset by half the local weight.

    Structural and corpus-wide, not coordinate-pinned to one letter: the
    reference S and s are NOT width-symmetric (exactly one terminal and one
    bowl extreme define the ink box, on opposite diagonals), so *neither* of
    s's side waypoints is on a limit and a test written around s's two would
    be stale.  What the rule actually says is checked instead, on every edge in the corpus that pins a ``through``
    waypoint to h 0.0 or h 1.0: the constructed centerline reaches exactly half
    a stroke inside that limit, and nothing leaves the body box.
    """
    checked = 0
    for name, glyph in glyphs.items():
        letter = corpus.characters.get(name)
        if letter is None:
            continue
        alternate = letter.alternates[letter.default]
        frame = glyph.frame
        stem_half = glyph.style.stem_width / 2.0
        for edge_id, edge in alternate.edges.items():
            on_limit = {round(float(item.h.number), 6) for item in edge.through
                        if getattr(item, "h", None) is not None
                        and item.h.kind == "number"
                        and round(float(item.h.number), 6) in (0.0, 1.0)}
            if not on_limit:
                continue
            points = [point for segment in glyph.segments
                      if segment.parent_edge == edge_id
                      for point in polyline(segment.centerline)]
            if len(points) < 20:
                continue
            # the terminals sit *outside* the side waypoints and are placed by
            # their own rule (§5.2's cut retraction), so the waypoint inset is
            # measured on the body of the stroke, away from its ends
            body = points[len(points) // 10:-len(points) // 10]
            checked += 1
            if 0.0 in on_limit:
                assert min(p[0] for p in body) == pytest.approx(
                    stem_half, abs=2.0), f"{name}/{edge_id}"
            if 1.0 in on_limit:
                assert max(p[0] for p in body) == pytest.approx(
                    frame.body_right - stem_half, abs=2.0), f"{name}/{edge_id}"
            assert min(p[0] for p in points) >= -1.0, f"{name}/{edge_id}"
            assert max(p[0] for p in points) <= frame.body_right + 1.0, \
                f"{name}/{edge_id}"
    assert checked, "no edge in the corpus pins a waypoint to a side limit"


def test_loop_box_clamped_by_the_frame_warns(corpus, neutral):
    """A loop box side the frame overrules is a warning, not a silent rewrite.

    The ``loop`` form is the only one whose extent is
    declared as a box rather than as nodes, and the §4 limit rule silently
    accepts a side the author put past a frame limit — the ink then lands
    outside the body box and §7.3 makes the renderer trim it back.  The
    shipped corpus never does this (the assertion below pins that), so the
    diagnostic is exercised on a description that does.
    """
    from dataclasses import replace as _replace

    from phene_type.model.placement import parse_placement

    def _relocated(number: float):
        """A placement standing in for a ledger row.

        This fixture deliberately puts a box side past a frame limit to
        exercise the RESOLVER's diagnostic.  Under F10 an authored number in
        a description is itself an error, so the stand-in carries the
        provenance a real relocation would: the value is a ledger row's, and
        what is under test is what the resolver does with it.
        """
        from phene_type.model.observations import Origin

        value = parse_placement(number, axis="h", where="test")
        return _replace(value, origin=Origin("test_box_side", "seed",
                                             "seed(test_box_side)"))

    clean = resolve_with_diagnostics(corpus, neutral)
    assert [d for d in clean.diagnostics if d.code == "loop-box-clamped"] == []

    letter = corpus.characters["six"]
    alternate = letter.alternates[letter.default]
    edge = alternate.edges["loop"]
    box = _replace(edge.box,
                   left=_relocated(-0.4), right=_relocated(1.4))
    wide = _replace(corpus, characters=dict(
        corpus.characters,
        six=_replace(letter, alternates=dict(
            letter.alternates,
            **{letter.default: _replace(alternate, edges=dict(
                alternate.edges, loop=_replace(edge, box=box)))}))))
    result = resolve_with_diagnostics(wide, neutral)
    warnings = [d for d in result.diagnostics if d.code == "loop-box-clamped"]
    assert len(warnings) == 1, [d.code for d in result.diagnostics]
    assert "left" in warnings[0].message and "right" in warnings[0].message


def test_scurve_terminal_cuts_follow_their_stroke(glyphs):
    """``auto`` resolves every S terminal to a CARDINAL plane (§5.2).

    The stated rule is "whichever cardinal plane is nearer the perpendicular",
    never the perpendicular itself; which of the two cardinals wins is a
    property of the stroke's own exit angle.  Recorded rather than pinned:
    s and S leave their terminals at 52-58 deg from horizontal where the
    references leave at about 30, so the near-horizontal shear §5.2's example
    describes is not what the constructor currently produces — the cause is
    ``_end_tangent``'s circular-arc reflection, an open blocker rather than
    something this test should encode as correct.
    """
    for terminal in glyphs["S"].terminals:
        assert terminal.shear_reference in ("vertical", "horizontal")
    # the neutral grotesque states the lowercase s's spine cut square to the
    # stroke (`terminal_roles.spine`, 2026-12-05), and the S, drawn in the
    # cap frame, keeps `auto` (`cap_terminal_roles.spine`)
    for terminal in glyphs["s"].terminals:
        assert terminal.shear_reference == "perpendicular"


# ---------------------------------------------------------------------------
# splitting
# ---------------------------------------------------------------------------

def test_split_never_reshapes():
    """Pieces are exact reparametrizations of the parent (§6 stage 6)."""
    loop = curves.construct_ring(0.0, 200.0, 300.0, 0.0, 2.4)
    pieces = split_path(loop.cubics, [(0.15, "a"), (0.62, "b")], None, None,
                        closed=True)
    walked = [c for piece in pieces for c in piece.cubics]
    for sample in polyline(tuple(walked), per_curve=12):
        _, _, gap = nearest_on_cubics(loop.cubics, sample)
        assert gap < 1e-6


def test_split_preserves_role_and_parent(glyphs, corpus, neutral):
    """Splitting keeps ``parent_edge``/``role``, so identity is unaffected (B1)."""
    for name in HOSTILE_SIX:
        glyph = glyphs[name]
        alternate = corpus.characters[name].alternates[
            effective_alternates(corpus, neutral)[name]]
        roles = sorted(edge.role for edge in alternate.edges.values())
        parents = {segment.parent_edge for segment in glyph.segments}
        assert parents == set(alternate.edges)
        by_parent = sorted(alternate.edges[parent].role for parent in parents)
        assert by_parent == roles
        assert sorted(corpus.identity[name][alternate.name].roles) == roles


def test_every_junction_member_is_a_segment_end(glyphs, corpus, neutral):
    """After splitting there are no mid-segment junctions.

    The claim about the GRAPH — "the resolver splits edges at every
    ``through`` node so all junctions are end-to-end" — is asserted for every
    member unconditionally: `which_end` is a real end and the segment names
    this junction there.

    The positional half — every member's own endpoint standing ON
    ``junction.position`` — is amended rather than dropped.  A member that
    declares ``roots: {at:, from:}`` states that it
    does NOT reach the shared node: its end sits on the host's rail, which is
    half the host's own weight away, perpendicular to the host there.  So the
    assertion for such a member is the construct's own invariant, which is
    tighter than "somewhere near": the offset is measured and must be
    perpendicular.  Every other member in the corpus still lands exactly on
    the node, and that is what the ``else`` branch keeps.
    """
    for name, glyph in sorted(glyphs.items()):
        alternate = corpus.characters[name].alternates[
            effective_alternates(corpus, neutral)[name]]
        # `roots:` is `meets: {seat: rail}` -- same construct, same
        # invariant, one block.
        rails = {(block.at, edge_id): block.host_edge
                 for edge_id, edge in sorted(alternate.edges.items())
                 for block in edge.meets if block.seat == "rail"}
        by_id = {segment.id: segment for segment in glyph.segments}
        hosts = {segment.parent_edge: segment for segment in glyph.segments}
        insides = {(block.at, edge_id): block.host_edge
                   for edge_id, edge in sorted(alternate.edges.items())
                   for block in edge.meets if block.seat == "inside"}
        for junction in glyph.junctions:
            assert junction.members, junction.id
            for member in junction.members:
                assert member.which_end in ("start", "end")
                segment = by_id[member.segment]
                assert getattr(segment, member.which_end) == junction.id
                end = (segment.centerline[0][0] if member.which_end == "start"
                       else segment.centerline[-1][3])
                inside = insides.get((junction.id, segment.parent_edge))
                if inside is not None:
                    # `meets: seat: inside` (DESCRIPTION-SPEC §3.3): the end
                    # stands at the dot's middle, across it by the difference
                    # of the two half-widths, and the segment carries the seat
                    host = hosts[inside]
                    top, foot = host.centerline[0][0], host.centerline[-1][3]
                    middle = (0.5 * (top[0] + foot[0]), 0.5 * (top[1] + foot[1]))
                    assert segment.seat is not None, segment.id
                    host_half = 0.5 * float(host.style["width"]) * glyph.style.stem_width
                    assert abs(abs(end[0] - middle[0])
                               - (host_half - 0.5 * segment.seat[1])) < 0.5, segment.id
                    assert abs(end[1] - middle[1]) < 0.5, segment.id
                    continue
                host_id = rails.get((junction.id, segment.parent_edge))
                if host_id is None:
                    assert distance(end, junction.position) < 1e-3
                    continue
                # §2.15, resolved into its two components against the host's
                # own direction.  ACROSS the host is the construct's whole
                # claim and is exact: half the host's own resolved weight, the
                # distance from its centreline to its ink.  ALONG the host is
                # the member's own frame inset at the limit it stands on, so it
                # is bounded by the member's half weight and never more.
                host = next(s for s in glyph.segments
                            if s.parent_edge == host_id
                            and junction.id in (s.start, s.end))
                first, last = host.centerline[0][0], host.centerline[-1][3]
                span = distance(first, last)
                unit = ((last[0] - first[0]) / span, (last[1] - first[1]) / span)
                offset = (end[0] - junction.position[0],
                          end[1] - junction.position[1])
                along = unit[0] * offset[0] + unit[1] * offset[1]
                across = -unit[1] * offset[0] + unit[0] * offset[1]
                half = 0.5 * glyph.style.stem_width
                assert abs(across) == pytest.approx(half, abs=1e-3), (
                    name, junction.id)
                assert abs(along) <= half + 1e-3, (name, junction.id)


def test_through_stroke_contributes_two_members(glyphs):
    """n's stem passes through its branch, so it is there twice (B1)."""
    spring = next(j for j in glyphs["n"].junctions if j.id == "spring")
    stems = [m for m in spring.members if "stem" in m.segment]
    assert len(stems) == 2
    assert {m.which_end for m in stems} == {"start", "end"}
    assert abs(stems[0].tangent_deg - stems[1].tangent_deg) == pytest.approx(180.0,
                                                                            abs=1e-6)


def test_counter_boundaries_reference_split_segments(glyphs):
    """n's open counter is lined by the below-spring stem only (B5)."""
    counter = next(c for c in glyphs["n"].counters if c.id == "inner")
    assert counter.type == "open"
    segments = [span.segment for span in counter.boundary]
    assert "n.stem#1" in segments and "n.stem#0" not in segments
    assert counter.opening_chord is not None
    assert {t.id for t in glyphs["n"].terminals} >= set(counter.opening)


def test_closed_counters_have_no_mouth_chord(glyphs):
    for glyph in glyphs.values():
        for counter in glyph.counters:
            if counter.type == "closed":
                assert counter.opening_chord is None and counter.opening == ()
            else:
                assert counter.faces is not None


def test_loop_through_nodes_are_projected(corpus):
    """A loop's through-node is projected onto the constructed curve."""
    genome = load_genome(genome_root() / "test-double-storey.yaml")
    glyph = resolve(corpus, genome)["g"]
    eye = [s for s in glyph.segments if s.parent_edge == "eye"]
    curve = tuple(c for segment in eye for c in segment.centerline)
    for junction in glyph.junctions:
        if junction.id in ("ear.root", "link.top"):
            _, _, gap = nearest_on_cubics(curve, junction.position)
            assert gap < 1.0


# ---------------------------------------------------------------------------
# aperture adjustment
# ---------------------------------------------------------------------------

def test_neutral_openness_moves_nothing(corpus, neutral, glyphs, monkeypatch):
    """openness 1.0 is "as authored", and requires no clamp warnings: every
    mouth terminal stands where stage 5 placed it, as it does with the
    aperture stage taken out."""
    from phene_type.resolver import resolve as resolver

    result = resolve_with_diagnostics(corpus, neutral)
    assert [d for d in result.diagnostics if d.code == "aperture-clamp"] == []
    monkeypatch.setattr(resolver, "_adjust_apertures", lambda glyph: None)
    placed = resolve_with_diagnostics(corpus, neutral)
    for name in ("s", "S", "dollar", "a", "six", "nine"):
        got = {t.id: t.position for t in result.glyphs[name].terminals}
        want = {t.id: t.position for t in placed.glyphs[name].terminals}
        assert got == want, name


def test_solve_displacement_respects_the_iteration_cap():
    calls: list[float] = []

    def throat(displacement: float) -> float:
        calls.append(displacement)
        return 100.0 - displacement          # never reaches a 10x target

    displacement, converged, clamped = solve_displacement(
        throat, neutral=100.0, openness=10.0, limits=(50.0, 50.0), tolerance=1.0)
    assert len(calls) <= 8
    assert abs(displacement) <= 50.0
    assert not converged and clamped


def test_solve_displacement_converges_and_stays_in_the_clamp():
    def throat(displacement: float) -> float:
        return 100.0 - displacement

    displacement, converged, clamped = solve_displacement(
        throat, neutral=100.0, openness=0.9, limits=(50.0, 50.0), tolerance=0.5)
    assert converged and not clamped
    assert displacement == pytest.approx(10.0, abs=0.5)


def _turning_throat(displacement: float) -> float:
    """A throat that opens as the terminal retracts, peaks 25 units back
    and closes again past that -- an s's lower terminal coming round its
    curve until it faces the stroke across the counter."""
    back = -displacement
    return 100.0 + back - back * back / 50.0


def test_solve_displacement_never_closes_a_mouth_by_retracting():
    """Closing is asked and the frame holds the extend side at zero: the
    terminal stays where it is and the bind is reported, rather than
    retracting past the turn to where the throat happens to read small."""
    displacement, converged, clamped = solve_displacement(
        _turning_throat, neutral=100.0, openness=0.9, limits=(80.0, 0.0),
        tolerance=0.5)
    assert displacement == 0.0
    assert clamped and not converged


def test_solve_displacement_opens_at_the_first_reach():
    """Opening stops where the throat first reaches the target, about 14
    units back and short of the turn, which probing only the clamp's far
    end (where the throat has fallen back below the target) never found."""
    displacement, converged, clamped = solve_displacement(
        _turning_throat, neutral=100.0, openness=1.1, limits=(80.0, 0.0),
        tolerance=0.5)
    assert converged and not clamped
    assert -25.0 < displacement < 0.0
    assert _turning_throat(displacement) == pytest.approx(110.0, abs=0.5)


def test_solve_displacement_never_retracts_past_the_turn():
    """An opening the throat cannot reach stops at the most open step
    walked before the turn, never beyond it."""
    displacement, converged, clamped = solve_displacement(
        _turning_throat, neutral=100.0, openness=1.5, limits=(80.0, 0.0),
        tolerance=0.5)
    assert clamped and not converged
    assert -25.0 <= displacement < 0.0
    assert _turning_throat(displacement) > 100.0


def _set_dial_value(text: str, key: str, new_value: str) -> str:
    """Replace one dial's VALUE by its KEY, leaving its trailing comment.

    The shipped genomes are GENERATED, so
    ``roles: {aperture: {openness: 1.0}}`` does not exist as a single
    hand-written line -- it is a multi-line ``aperture:`` block with a
    derivation comment after ``openness:``, and ``text.replace`` on the
    one-line spelling is a silent no-op: the fixture would never touch the
    genome under test.  This finds the line by KEY, the way
    ``tests/test_schema.py``'s ``_rename_dial`` renames one, and replaces
    only the value between the colon and the comment (or line end).
    """
    out = []
    done = False
    for line in text.splitlines(keepends=True):
        head, sep, rest = line.partition(":")
        if not done and sep and head.strip() == key:
            value, hash_, comment = rest.partition("#")
            line = f"{head}{sep} {new_value}  {hash_}{comment}" if hash_ \
                else f"{head}{sep} {new_value}\n"
            done = True
        out.append(line)
    assert done, f"no dial named {key!r} in the genome"
    return "".join(out)


def test_aperture_travel_is_clamped(corpus, tmp_path):
    """However hard a genome pulls, the terminal stays within the §5.1.4 clamp."""
    text = (genome_root() / "neutral-grotesque.yaml").read_text()
    path = tmp_path / "open.yaml"
    path.write_text(_set_dial_value(text, "openness", "4.0"))
    genome = load_genome(path)
    neutral_glyphs = resolve(corpus, load_genome(
        genome_root() / "neutral-grotesque.yaml"))
    result = resolve_with_diagnostics(corpus, genome)
    assert any(d.code == "aperture-clamp" for d in result.diagnostics)
    for name in ("s", "e"):
        before = {t.id: t.position for t in neutral_glyphs[name].terminals}
        for terminal in result.glyphs[name].terminals:
            if terminal.id not in before:
                continue
            travel = distance(before[terminal.id], terminal.position)
            # no edge in the corpus is longer than 4000 units of arc
            assert travel <= APERTURE_CLAMP * 4000.0, terminal.id


# ---------------------------------------------------------------------------
# determinism (TEST-PLAN §e)
# ---------------------------------------------------------------------------

def test_two_runs_are_byte_identical(corpus, neutral):
    first = canonical_json(resolve(corpus, neutral))
    second = canonical_json(resolve(corpus, neutral))
    assert first == second


def test_reloading_the_corpus_is_byte_identical(neutral):
    first = canonical_json(resolve(load_corpus(), neutral))
    second = canonical_json(resolve(load_corpus(), neutral))
    assert first == second


def test_seed_change_does_not_move_anything(corpus, neutral):
    """v0 has no stochastic features, so the seed must not reach the output."""
    base = canonical_json(resolve(corpus, neutral, seed=0))
    for seed in (1, 7, 2 ** 31 - 1):
        assert canonical_json(resolve(corpus, neutral, seed=seed)) == base


def test_dump_rounds_to_1e6(glyphs):
    for glyph in glyphs.values():
        data = glyph_dict(glyph)
        for segment in data["segments"]:
            for cubic in segment["centerline"]:
                for point in cubic:
                    for value in point:
                        assert value == round(value, 6)


def test_segments_are_emitted_in_declaration_order(corpus, glyphs):
    """The corpus file's ``edges:`` order IS the emission order.

    Three claims, over the whole shipped corpus:

    1. ``Segment.order`` is 0-based, dense and equal to the segment's index in
       ``ResolvedGlyph.segments`` — so "emission order" is one thing, not two.
    2. Grouping by parent edge, the parent edges appear in the order their
       alternate declares them (``Edge.order``), and the pieces of a split
       edge are adjacent and in path order.
    3. No two edges of a resolved alternate share an ``Edge.order``, so the
       edge-id tie-break in ``_emission_order`` never fires on this corpus.
    """
    selected = effective_alternates(corpus, None)
    chosen = {name: letter.alternates[selected[name]]
              for name, letter in corpus.characters.items()
              if selected.get(name) in letter.alternates}
    assert len(chosen) >= 78            # every letter but `space`, which is
    for name, glyph in glyphs.items():  # advance_only and draws nothing
        if name not in chosen:
            assert not glyph.segments, name
            continue
        assert [segment.order for segment in glyph.segments] == \
            list(range(len(glyph.segments))), name
        parents: list[str] = []
        for segment in glyph.segments:
            if not parents or parents[-1] != segment.parent_edge:
                assert segment.parent_edge not in parents, (name, segment.id)
                parents.append(segment.parent_edge)
        alternate = chosen[name]
        declared = [edge_id for edge_id, _edge
                    in sorted(alternate.edges.items(),
                              key=lambda item: item[1].order)]
        assert parents == [edge_id for edge_id in declared
                           if edge_id in parents], name
        orders = [edge.order for edge in alternate.edges.values()]
        assert len(set(orders)) == len(orders), name


def test_split_pieces_keep_path_order(glyphs):
    """Within one parent edge, emission order is the ``#N`` path order."""
    for name, glyph in glyphs.items():
        by_parent: dict[str, list] = {}
        for segment in glyph.segments:
            by_parent.setdefault(segment.parent_edge, []).append(segment)
        for parent, pieces in by_parent.items():
            if len(pieces) == 1:
                continue
            suffixes = [int(piece.id.partition("#")[2]) for piece in pieces]
            assert suffixes == list(range(len(pieces))), (name, parent)


def test_resolver_is_renderer_blind(glyphs):
    """§f1's API half: nothing about a renderer reaches the resolver output."""
    for glyph in glyphs.values():
        assert glyph.style.renderer_params == {}
    stripped = canonical_json(glyphs, renderer_params=False)
    assert "renderer" not in stripped
    source = Path(__file__).resolve().parents[1] / "src" / "phene_type" / "resolver"
    for path in sorted(source.glob("*.py")):
        text = path.read_text()
        assert "monoline" not in text and "grotesque" not in text.replace(
            "neutral grotesque", "").replace("grotesque)", ""), path.name


# ---------------------------------------------------------------------------
# smoke: the hostile six under the neutral genome
# ---------------------------------------------------------------------------

#: The twenty authored marks and symbols, named once so this module and
#: `test_schema` cannot drift apart about what the corpus is.
PUNCTUATION_ROUND = (
    "colon", "semicolon", "question", "exclam", "hyphen", "endash", "emdash",
    "quoteright", "quoteleft", "quotedblright", "quotedblleft", "apostrophe",
    "parenleft", "parenright",
    # Phase 8 batches 1 and 2: the two straight marks off the apostrophe's own
    # device, and the four single-line symbols.
    "quotedbl", "grave",
    "underscore", "bar", "slash", "backslash",
    # Phase 8 batch 3: the operators about the one maths axis, and the two
    # marks that hang from the cap line and cross that axis.
    "plus", "equal", "less", "greater", "asciicircum", "asciitilde",
    # Phase 8 batch 4: the two fences and their mirrors.
    "bracketleft", "bracketright", "braceleft", "braceright",
    # Phase 8 batch 5: the number sign and the percent sign.
    "numbersign", "percent",
    # Phase 8 batch 6: the asterisk, the dollar sign, the at sign and the
    # ampersand.
    "asterisk", "dollar", "at", "ampersand",
)


def test_all_six_resolve_with_plausible_boxes(glyphs, corpus):
    """Every structural glyph in the corpus resolves inside a plausible box."""
    assert set(HOSTILE_SIX) <= set(glyphs)
    digits = {"zero", "one", "two", "three", "four", "five", "six", "seven",
              "eight", "nine"}
    assert set(glyphs) == {chr(code) for code in range(ord("a"), ord("z") + 1)} \
        | {chr(code) for code in range(ord("A"), ord("Z") + 1)} | digits \
        | {"period", "comma"} | set(PUNCTUATION_ROUND)
    for name, glyph in sorted(glyphs.items()):
        frame = glyph.frame
        points = [p for segment in glyph.segments
                  for p in polyline(segment.centerline, per_curve=8)]
        assert points, name
        left = min(p[0] for p in points)
        right = max(p[0] for p in points)
        bottom = min(p[1] for p in points)
        top = max(p[1] for p in points)
        half = glyph.style.stem_width
        ceiling = max(frame.x_height, frame.cap_height, frame.ascender)
        # the dot family: a TITTLE tops out at
        # `x_height + gap + size`, where no metric line is -- which is exactly
        # what i's and j's `reaches:` rows have always said, and why the
        # identity schema takes a REACH claim rather than an extremes one.  It
        # used to land under the ascender by accident (0.16 + 0.18 = 1.34
        # x-heights against this genome's 1.368 ascender); the re-placed dial
        # puts it at 1.385, which is 0.017 x-heights ABOVE the ascender and is
        # where the v1 fit set put theirs (1.372-1.380, against their own
        # cap lines).  The bound stays a bound: five
        # per cent of the x-height, and `tests/test_dot_family.py` pins the
        # exact height.
        tittled = any(segment.role == "tittle" for segment in glyph.segments)
        allowance = 0.05 * frame.x_height if tittled else 1.0
        # Four marks are drawn ABOVE the cap line and the population is what
        # says so -- `parenleft_top_over_cap_height`
        # 1.087 (and 1.021 of the ASCENDER: 64 of 72 faces rise above the cap),
        # `quoteright_top_over_cap_height` 1.042, `apostrophe_top_over_cap_height` 1.034 and
        # `question_height_over_cap_height` 1.024, every one of them a FREE row of the
        # bound artifact.  The allowance is NAMED per glyph and computed from
        # the row, so a mark that rises for no reason is still the finding this
        # assertion exists to make.
        # Five more with Phase 8's batches 1 and 2, each from its own row:
        # `bar_top_over_cap_height` 1.095, `grave_top_over_cap_height` 1.063,
        # `slash_top_over_cap_height` 1.054 (and `backslash` is the solidus
        # mirrored) and `quotedbl_top_over_cap_height` 1.034.
        above_the_line = {"parenleft": 1.087, "parenright": 1.087,
                          "quoteright": 1.042, "quoteleft": 1.042,
                          "quotedblright": 1.042, "quotedblleft": 1.042,
                          "apostrophe": 1.034, "question": 1.024,
                          "exclam": 1.017,
                          "bar": 1.095, "grave": 1.063,
                          "slash": 1.054, "backslash": 1.054,
                          "quotedbl": 1.034,
                          # Phase 8 batch 6: `dollar_bar_top_over_cap_height`
                          # 1.113, the bar above the S
                          "dollar": 1.113}
        if name in above_the_line:
            allowance = max(
                allowance,
                (above_the_line[name] - 1.0) * frame.cap_height + 1.0)
        assert -1.0 <= left and right <= frame.body_right + 1.0, name
        assert 0.0 <= right - left <= frame.body_right + 1.0, name
        assert top <= ceiling + allowance, name
        if name == "underscore":
            # The one character whose whole skeleton is BELOW the baseline:
            # `underscore_centre_over_cap_height` is -0.133, so the floor the
            # period's dot sets has nothing to say about it.  Its own bound is
            # that it stays off the descender.
            assert frame.descender < top < 0.0, name
        else:
            assert top > 0.15 * frame.x_height, name  # period's dot is the floor
        # ...and the parenthesis hangs BELOW the baseline without reaching the
        # descender: `parenleft_foot_over_cap_height` -0.254 is 0.772 of it
        # (`parenleft_foot_over_descender_ratio`), so the existing bound holds
        # for it unchanged.
        assert bottom >= frame.descender - 1.0, name
        # the three dashes are ONE HORIZONTAL STROKE, so their
        # centreline has no vertical extent at all -- and a glyph that spans
        # nothing is still what this line is checking for.  The claim is that
        # the skeleton spans SOMETHING; which axis it spans along is the
        # letterform's business, and the dash is the corpus's first mark whose
        # answer is "the other one".
        assert max(top - bottom, right - left) > 0.15 * frame.x_height, name
        # cap-frame glyphs carry the genome's cap_stem (the weight rule)
        letter_frame = corpus.characters[name].vertical
        # The shipped neutral-grotesque genome is generated from the bound
        # population, and both stem weights are the
        # population's own means: cap_stem 90.0, stem 85.0.  The property
        # this line checks -- cap-frame glyphs carry `cap_stem`, others carry
        # `stem` -- is independent of those values.
        assert half == pytest.approx(90.0 if letter_frame == "cap" else 85.0)


def test_flat_extremes_land_on_their_metric_lines(glyphs):
    """A cut terminal's ink ends at the node, so no inset applies along it."""
    n = glyphs["n"]
    positions = {t.id: t.position for t in n.terminals}
    assert positions["stem.top"][1] == pytest.approx(n.frame.x_height, abs=1e-6)
    assert positions["stem.foot"][1] == pytest.approx(0.0, abs=1e-6)
    assert positions["arch.foot"][1] == pytest.approx(0.0, abs=1e-6)
    for terminal in n.terminals:
        assert terminal.shear_reference == "horizontal"


def test_stems_are_inset_by_half_a_stem(glyphs):
    n = glyphs["n"]
    half = n.style.stem_width / 2.0
    positions = {t.id: t.position for t in n.terminals}
    assert positions["stem.foot"][0] == pytest.approx(half, abs=1e-6)
    assert positions["arch.foot"][0] == pytest.approx(n.frame.body_right - half,
                                                      abs=1e-6)


def test_o_centerline_is_inset_by_half_the_local_weight(glyphs):
    """The round side is heavier and the horizontal weight lighter (§7.1/§7.2)."""
    o = glyphs["o"]
    style = o.style.params
    reference = float(style["bowl"]["weight"]) * o.style.stem_width
    points = polyline(o.segments[0].centerline)
    assert min(p[0] for p in points) == pytest.approx(reference / 2.0, abs=0.5)
    assert max(p[0] for p in points) == pytest.approx(
        o.frame.body_right - reference / 2.0, abs=0.5)
    horizontal = reference * o.style.contrast
    assert max(p[1] for p in points) == pytest.approx(
        o.frame.x_height - horizontal / 2.0, abs=0.5)
    assert min(p[1] for p in points) == pytest.approx(horizontal / 2.0, abs=0.5)


def test_arch_apex_is_inset_by_half_the_taper_weight(glyphs):
    """The shoulder's own law replaces the contrast law (decision 20)."""
    n = glyphs["n"]
    taper = float(n.style.params["shoulder"]["taper"])
    apex = max(p[1] for segment in n.segments if segment.parent_edge == "arch"
               for p in polyline(segment.centerline))
    assert apex == pytest.approx(n.frame.x_height - taper * n.style.stem_width / 2.0,
                                 abs=0.5)


def test_counters_match_the_identity_table(glyphs, corpus, neutral):
    for name, glyph in sorted(glyphs.items()):
        alternate = effective_alternates(corpus, neutral)[name]
        row = corpus.identity[name][alternate]
        counts = {"closed": 0, "open": 0, "aperture": 0}
        for counter in glyph.counters:
            counts[counter.type] += 1
        assert counts == {"closed": row.closed, "open": row.open,
                          "aperture": row.aperture}, name
        assert len(glyph.terminals) == row.terminals, name


def test_skeleton_svg_is_written(glyphs, tmp_path):
    from phene_type.resolver.dump import write_skeletons
    written = write_skeletons(glyphs, tmp_path / "skeletons")
    assert [p.name for p in written] == sorted(f"{n}.svg" for n in glyphs)
    text = (tmp_path / "skeletons" / "n.svg").read_text()
    assert text.startswith("<svg") and text.rstrip().endswith("</svg>")
    assert "baseline" in text and "spring" in text


# ---------------------------------------------------------------------------
# the arch through-node rule; m is the letter it serves
# ---------------------------------------------------------------------------

_M_TEMPLATE = """\
letter: m
codepoint: 0x6D
frame: {{vertical: x}}
width: dof(m@width)
default: plain
alternates:
  plain:
    nodes:
      stem.top:   {{at: {{h: left, v: top}}}}
      stem.foot:  {{at: {{h: left, v: bottom}}}}
      spring:     {{junction: branch, at: {{h: left, v: axis($shoulder.spring)}}}}
      arch.foot:  {{at: {{h: centre, v: bottom}}}}
      spring2:    {{junction: branch, at: {{h: centre, v: axis(control(m_spring2_height))}}}}
      arch2.foot: {{at: {{h: right, v: bottom}}}}
    edges:
      stem:
        role: stem
        from: stem.top
        to: stem.foot
        through: [{{node: spring}}]
      arch:
        role: shoulder
        from: spring
        to: arch.foot
        via: up
        through: [{{node: spring2}}]
      arch2:
        role: shoulder
        from: spring2
        to: arch2.foot
        via: up
    counters:
      inner:  {{type: open, bounds: [stem, arch], opening: [stem.foot, arch.foot], faces: down}}
      inner2: {{type: open, bounds: [arch, arch2], opening: [arch.foot, arch2.foot], faces: down}}
"""
_M_IDENTITY = ("\nm: {plain: {closed: 0, open: 2, aperture: 0, terminals: 4, "
               "inflections: 0, roles: [stem, shoulder, shoulder]}}\n")


def _corpus_with_m(tmp_path: Path, height: str):
    import shutil
    from phene_type.schema.loader import corpus_root, ledger_path
    target = tmp_path / "corpus"
    shutil.copytree(corpus_root(), target)
    # BOUNDARIES §2.3 moved the ledger out of the corpus, so the copytree no
    # longer brings it; take the sandbox's own copy through §2.2's swap seam.
    shutil.copy(ledger_path(), target / "observed.yaml")
    (target / "lowercase" / "m.yaml").write_text(_M_TEMPLATE.format())
    # The height under test is a corpus magnitude like any
    # other, so the fixture puts it where the rule puts it -- a ledger row --
    # and the template references it.  What varies between the two tests is
    # the row's value.  The `sample` kind is retired (FACT3-RETIREMENT
    # §7.3), and `control` is what a fixture can honestly write:
    # `universal` and `norm` must key a measure of the
    # bound artifact and this quantity has none, and a `seed` would spend §8's
    # unmeasured ceiling, which is a committed gate.  A control is the AUTHORED
    # value that renders a measurement and is never value-checked against it
    # (B1), which is exactly what an authored fixture height is.
    ledger = target / "observed.yaml"
    ledger.write_text(
        ledger.read_text().rstrip("\n")
        + f"\n  m_spring2_height:\n    kind: control\n"
          f"    value: {height}\n"
          f"    aims_at: u_springing_over_ink_height\n"
          f'    reason: "a fixture control: no expression over population '
          f'rows produces a test height"\n')
    identity = target / "identity.yaml"
    text = identity.read_text()
    if not any(line.startswith("m:") for line in text.splitlines()):
        identity.write_text(text + _M_IDENTITY)   # a corpus without m
    return load_corpus(target)


def test_arch_through_node_on_the_straight_run_resolves(tmp_path, neutral):
    """m's second arch branches from the first arch's descent."""
    corpus = _corpus_with_m(tmp_path, "0.40")
    glyph = resolve(corpus, neutral)["m"]
    assert sorted(s.id for s in glyph.segments) == [
        "m.arch#0", "m.arch#1", "m.arch2", "m.stem#0", "m.stem#1"]
    spring2 = next(j for j in glyph.junctions if j.id == "spring2")
    assert spring2.kind == "branch"
    assert len(spring2.members) == 3
    assert spring2.position[1] == pytest.approx(0.40 * glyph.frame.x_height, abs=1e-6)


def test_arch_through_node_above_the_blend_point_is_rejected(tmp_path, neutral):
    """A through-node on the *curved* part is a validation error."""
    corpus = _corpus_with_m(tmp_path, "0.90")
    with pytest.raises(ResolveError, match="blend point"):
        resolve(corpus, neutral)


# ---------------------------------------------------------------------------
# the ink-referenced frame inset knows the cut plane
# ---------------------------------------------------------------------------

def test_shear_plane_decides_the_frame_inset_on_a_diagonal(glyphs):
    """A cut terminal ends at its own plane, so the inset along that plane's
    normal is **zero** and the inset across it is ``(w/2)/sin``.

    The old rule insets by ``w/2 |sin(tangent, limit)|`` — the *perpendicular*
    cap — which is right for a vertical stem cut horizontally and wrong for
    every diagonal given a cardinal cut: x's four corners were pulled 28 units
    below the x-line they should touch while spilling 25 units past the body
    edge they should touch, and v spilled 8 units left of the body box.
    """
    for name in ("x", "v", "y", "w"):
        glyph = glyphs[name]
        for terminal in glyph.terminals:
            if terminal.style != "sheared":
                continue
            if terminal.shear_reference == "horizontal" \
                    and abs(terminal.position[1] - glyph.frame.x_height) < 60.0:
                assert terminal.position[1] == pytest.approx(
                    glyph.frame.x_height, abs=1.0), f"{name}/{terminal.id}"


def test_diagonal_cut_terminals_reach_the_body_edges(glyphs):
    """The same rule, horizontal half: a vertically cut diagonal ends its ink
    on the body edge rather than a half-weight past it."""
    # only terminals whose authored ``h`` *is* a frame limit (k's arm ends
    # inboard at h 0.90, so it has no horizontal limit to land on)
    for name, terminal_id, edge in (("k", "leg.end", 1.0),
                                    ("z", "bot.right", 1.0), ("z", "top.left", 0.0)):
        glyph = glyphs[name]
        terminal = next(t for t in glyph.terminals if t.id == terminal_id)
        if terminal.shear_reference != "vertical":
            continue
        target = glyph.frame.body_left if edge == 0.0 else glyph.frame.body_right
        assert terminal.position[0] == pytest.approx(target, abs=1.0), \
            f"{name}/{terminal_id}"


def test_via_opposite_spring_frame(glyphs, neutral):
    """One ``$shoulder.spring`` serves n m h r *and* u.

    ``via: up`` measures from the baseline, ``via: down`` from the frame top,
    so u's branch lands at ``1 - spring`` without any arithmetic in the corpus
    (which the description language forbids) and without a second parameter
    (which would falsify ARCHITECTURE §2's one-statement claim).
    """
    spring = float(glyphs["n"].style.params["shoulder"]["spring"])
    assert 0.0 < spring < 1.0
    for name in ("n", "h", "r", "m"):
        glyph = glyphs[name]
        node = next(j for j in glyph.junctions if j.id == "spring")
        assert node.position[1] == pytest.approx(spring * glyph.frame.x_height,
                                                 abs=1.0), name
    u = glyphs["u"]
    node = next(j for j in u.junctions if j.id == "spring")
    assert node.position[1] == pytest.approx((1.0 - spring) * u.frame.x_height,
                                             abs=1.0)


def test_via_down_arch_mirrors_the_via_up_one(glyphs):
    """u's arch is n's, turned over: same springing height above its own
    frame extreme, so its curve spans the same fraction of the x-height.

    With the spring measured from the wrong extreme u's arch spanned 0.72 of
    the x-height instead of 0.28 and drew a V-bottom.
    """
    def arch_span(name):
        glyph = glyphs[name]
        ys = [p[1] for segment in glyph.segments
              if segment.parent_edge == "arch"
              for cubic in segment.centerline for p in cubic]
        return (max(ys) - min(ys)) / glyph.frame.x_height
    assert arch_span("u") == pytest.approx(arch_span("n"), rel=0.35)


# ---------------------------------------------------------------------------
# the authored cut plane, and _face_fits as a validator
# ---------------------------------------------------------------------------

#: The 24 corner terminals of `tools/measure_corner_orientation.py`, as
#: (glyph, node).  The condition is that a plane is authored ONLY
#: where the population says the plane is structure, and this is that set.
CORNER_TERMINALS = (
    ("K", "arm.end"), ("K", "leg.end"), ("k", "arm.end"), ("k", "leg.end"),
    ("x", "nw"), ("x", "ne"), ("x", "sw"), ("x", "se"),
    ("X", "nw"), ("X", "ne"), ("X", "sw"), ("X", "se"),
    ("v", "nw"), ("v", "ne"), ("V", "nw"), ("V", "ne"),
    ("w", "nw"), ("w", "ne"), ("W", "nw"), ("W", "ne"),
    ("y", "nw"), ("y", "ne"), ("Y", "nw"), ("Y", "ne"),
)

#: The two tails the `long_tail` alternate cuts square to their stroke
#: (`cross-stroke`): five of the six slab faces cut both within 10 degrees of
#: square (`tools/measure_open_tail.py`, 2026-12-05).  A claim of the form,
#: which only a genome asserting the tag draws.
LONG_TAIL_PLANES = (("e", "end"), ("c", "end"))

#: The comma's tail end, cut square to its stroke at the direction its
#: class's cut plane gives (comma_tail_cut_plane_deg, 2026-12-07).  The
#: semicolon's comma carries the comma's finish.
COMMA_TIP_PLANES = (("comma", "tip"), ("semicolon", "lower.tip"))

#: The tilde's two ends, cut square to their stroke: the population cuts them
#: a median 7.7 degrees off square, 71% of 126 ends within 15
#: (`tools/measure_tilde_ends.py`, 2026-12-10).
TILDE_END_PLANES = (("asciitilde", "start"), ("asciitilde", "end"))


def test_every_corner_terminal_states_its_plane(corpus):
    """The authored set is exactly the probe's 24 plus the long tail's two,
    the comma's tip and the tilde's two ends, and no other end states one."""
    stated = set()
    for name, letter in sorted(corpus.characters.items()):
        for alternate in letter.alternates.values():
            for node_id, spec in alternate.terminals.items():
                if spec.finish is not None and spec.finish.reference != "auto":
                    stated.add((name, node_id))
    assert stated == (set(CORNER_TERMINALS) | set(LONG_TAIL_PLANES)
                      | set(COMMA_TIP_PLANES) | set(TILDE_END_PLANES))


def test_every_authored_plane_is_the_line_its_node_sits_on(corpus):
    """`on(<line>)` is a claim about THIS node, and the loader checks it."""
    lines = {"cap": {"top": "cap_height", "bottom": "baseline"},
             "x": {"top": "x_height", "bottom": "baseline"}}
    seen = 0
    for name, letter in sorted(corpus.characters.items()):
        for alternate in letter.alternates.values():
            for node_id, spec in sorted(alternate.terminals.items()):
                finish = spec.finish
                if finish is None or finish.plane != "on":
                    continue
                node = alternate.nodes[node_id]
                word = node.at_v.source
                assert lines[letter.vertical][word] == finish.line, (name, node_id)
                seen += 1
    assert seen, "no terminal states a plane on a line; the check read nothing"


def test_the_authored_plane_is_what_the_resolver_draws(glyphs):
    """All 24 resolve horizontal at angle 0 -- the population's own reading."""
    for name, node_id in CORNER_TERMINALS:
        terminal = next(t for t in glyphs[name].terminals if t.id == node_id)
        assert terminal.shear_reference == "horizontal", (name, node_id)
        assert terminal.shear_angle_deg == 0.0, (name, node_id)


def test_no_shipped_genome_reports_an_authored_plane_finding(corpus):
    """`_face_fits` declines NONE of the 24, on any shipped house."""
    for name in sorted(genome_root().glob("*.yaml")):
        genome = load_genome(name)
        result = resolve_with_diagnostics(corpus, genome, seed=7)
        planes = [d for d in result.diagnostics
                  if d.code.startswith("authored-plane")]
        assert planes == [], (genome.name, [d.message for d in planes])


def test_an_authored_plane_overrides_the_chains_own_answer(corpus):
    """The validator half, exercised: the chain would say something else."""
    import dataclasses

    from phene_type.model.constructs import Finish, TerminalSpec

    genome = load_genome(genome_root() / "neutral-grotesque.yaml")
    letter = corpus.characters["x"]
    alternate = letter.alternates["plain"]
    turned = dataclasses.replace(
        alternate,
        terminals={**alternate.terminals,
                   "nw": TerminalSpec(finish=Finish(plane="cross-stroke"))})
    patched = dataclasses.replace(
        corpus,
        characters={**corpus.characters,
                 "x": dataclasses.replace(
                     letter, alternates={**letter.alternates,
                                         "plain": turned})})
    glyphs = resolve(patched, genome, seed=7)
    terminal = next(t for t in glyphs["x"].terminals if t.id == "nw")
    assert terminal.shear_reference == "perpendicular"
    # and the rest of the letter is untouched by the one end's plane
    other = next(t for t in glyphs["x"].terminals if t.id == "se")
    assert other.shear_reference == "horizontal"


def test_a_one_mouth_counter_follows_the_stroke_that_bounds_it(glyphs):
    """g's tail: the chord runs to the bowl's underside, not to the attachment.

    The walk stops at ``bowl.foot`` because the bowl arrives there, but the
    bowl then runs on LEFT above the tail and is the region's ceiling; a
    chord to the node cut across the counter's own white and, once the
    attachment band was measured (0.22 of x-height), read as a third
    enclosed region at 512px from 0.24 up.  The boundary now follows the bowl
    on the piece adjacent to the node, to its nearest approach to the tail's
    end, and the chord runs from there -- shorter than the chord to the node,
    on the bowl's own centreline, and the seal holds at every band tried.
    """
    from phene_type.resolver.geometry import nearest_on_cubics

    glyph = glyphs["g"]
    counter = next(c for c in glyph.counters if c.id == "tail")
    if counter.type != "open":
        pytest.skip("this genome draws the double-storey g")
    spans = [span.segment for span in counter.boundary]
    assert spans[:2] == ["g.tail", "g.stem#2"]
    assert spans[2].startswith("g.bowl"), spans
    last = counter.boundary[-1]
    assert last.t0 == 1.0 and 0.0 < last.t1 < 1.0, (last.t0, last.t1)
    far, mouth = counter.opening_chord
    bowl = next(s for s in glyph.segments if s.id == last.segment)
    _index, _t, gap = nearest_on_cubics(tuple(bowl.centerline), far)
    assert gap < 1e-3, "the chord's far end is on the bowl's centreline"
    foot = next(j for j in glyph.junctions if j.id == "bowl.foot")
    assert math.dist(far, mouth) < math.dist(foot.position, mouth)
    # nothing else moved: every other one-mouth counter still ends at its node
    for name in ("N", "M", "j", "w", "three", "five"):
        for other in glyphs[name].counters:
            if other.type == "open" and len(other.opening) == 1:
                assert all(span.t0 in (0.0, 1.0) and span.t1 in (0.0, 1.0)
                           for span in other.boundary), (name, other.id)


def test_arch_crown_cusp_is_named_and_the_shipped_arches_are_clear(corpus, neutral):
    """A crown whose centreline radius is under half the stroke's weight is a
    warning (`arch-crown-cusp`): the inner offset cusps.  The bound is the
    offset's own, not a chosen number.  It is the failure the 2026-09-27
    entry-angle solve produced -- the cap U at 51 degrees read as a V while
    both tier gates rose -- and it fires on that case and on no shipped arch."""
    import dataclasses

    from phene_type.resolver.resolve import resolve_with_diagnostics

    clear = resolve_with_diagnostics(corpus, neutral, neutral.seed)
    assert not [d for d in clear.diagnostics if d.code == "arch-crown-cusp"]
    roles = {role: dict(entries) for role, entries in neutral.roles.items()}
    cap_roles = {role: dict(entries) for role, entries in neutral.cap_roles.items()}
    roles["shoulder"]["entry_angle"] = 51
    cap_roles.setdefault("shoulder", {})["entry_angle"] = 51
    bent = dataclasses.replace(neutral, roles=roles, cap_roles=cap_roles)
    result = resolve_with_diagnostics(corpus, bent, bent.seed, glyphs=["U", "n"])
    cusps = [d for d in result.diagnostics if d.code == "arch-crown-cusp"]
    assert [d.where for d in cusps] == ["U/edges/arch"], cusps
    assert "radius" in cusps[0].message and cusps[0].severity == "warning"


def test_an_arc_waypoint_on_the_body_edge_is_its_x_extreme(corpus):
    """A waypoint authored on the body box's left or right edge is the arc's
    x-extreme, whatever the neighbour chord says: its tangent is vertical and
    the inset brings its ink inside the box.  Two's head on serif-slab
    is the case -- wide for its head's height, the chord read it as a
    y-extreme and its ink left the box by half a stroke."""
    from conftest import genome_path

    genome = load_genome(genome_path("serif-slab"))
    result = resolve_with_diagnostics(corpus, genome, seed=7, glyphs=["two"])
    assert not [d for d in result.diagnostics
                if d.code == "ink-outside-body-box"], result.diagnostics
    glyph = result.glyphs["two"]
    head = next(s for s in glyph.segments if s.parent_edge == "head")
    # the piece arriving at the right-edge waypoint ends travelling straight down
    _, _, c2, end = head.centerline[1]
    assert abs(c2[0] - end[0]) < 1e-6 and c2[1] > end[1]
    assert end[0] < glyph.frame.body_right - 1.0


def test_a_span_along_its_own_chord_is_built_straight():
    """A span whose end tangents both lie within a degree of its chord is a
    straight run (ARCHITECTURE §5.3): legs a third of the chord along the
    tangents.  Read off the tangent lines' near-coincident corner and solved
    for curvature, the span's second leg landed past its first -- the
    control polygon crossed and the span folded back on itself (a vertical
    run ending 0.3 degrees off vertical, the six's side run into its loop)."""
    tilt = math.radians(-89.7)
    top, foot = (53.2, 292.8), (53.2, 217.6)
    cubics, _ = curves.build_chain([top, foot],
                                   [(0.0, -1.0), (math.cos(tilt), math.sin(tilt))],
                                   curves.kappa(2.4))
    (p0, c1, c2, p3), = cubics
    assert p0[1] > c1[1] > c2[1] > p3[1], "the control polygon runs one way"
    assert c1[1] - c2[1] > 0.25 * (p0[1] - p3[1])


def test_a_member_tangent_is_read_past_a_cubic_shrunk_to_a_point(corpus, neutral):
    """genome neutral-grotesque, seed 7: a segment may end in a cubic whose
    four points coincide, and such a cubic has no direction.  Its tangent is
    the zero vector, which read as -180 degrees (atan2 of two signed zeros)
    on the U's arch where it meets the left stem; the stroke arrives there
    travelling straight down, so the direction away from the node is -90.

    Chosen by structure: every member whose end cubic is a point must record
    the direction of the nearest cubic that has one."""
    resolved = resolve(corpus, neutral, 7)
    found = 0
    for glyph in resolved.values():
        segments = {segment.id: segment for segment in glyph.segments}
        for junction in glyph.junctions:
            for member in junction.members:
                line = segments[member.segment].centerline
                end = line[0] if member.which_end == "start" else line[-1]
                if any(math.dist(end[0], p) > 1e-9 for p in end[1:]):
                    continue
                drawn = [c for c in line
                         if any(math.dist(c[0], p) > 1e-9 for p in c[1:])]
                if not drawn:
                    continue
                found += 1
                if member.which_end == "start":
                    c = drawn[0]
                    dx, dy = c[1][0] - c[0][0], c[1][1] - c[0][1]
                    if dx == dy == 0.0:
                        dx, dy = c[2][0] - c[0][0], c[2][1] - c[0][1]
                else:
                    c = drawn[-1]
                    dx, dy = c[2][0] - c[3][0], c[2][1] - c[3][1]
                    if dx == dy == 0.0:
                        dx, dy = c[1][0] - c[3][0], c[1][1] - c[3][1]
                expected = math.degrees(math.atan2(dy, dx))
                gap = abs((member.tangent_deg - expected + 180.0) % 360.0
                          - 180.0)
                assert gap < 1e-3, (glyph.name, junction.id, member.segment,
                                    member.tangent_deg, expected)
    assert found >= 1, "no member ends in a point cubic; the fixture is gone"
