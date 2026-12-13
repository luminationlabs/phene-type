"""Renderer, edge-profile and hygiene tests (ARCHITECTURE §7/§8, TEST-PLAN §f0).

Structure, not coordinates: the corpus numbers move as the descriptions are
tuned, so every assertion here is about an invariant — a topology count, a
tolerance, an idempotence, a contract the documents state — and none of them
hard-codes a resolved position.
"""

from __future__ import annotations

import math

import pytest

from phene_type import hygiene
from phene_type.evaluate.raster import polygon_contour
from phene_type.model.resolved import Terminal
from phene_type.render import base as render_base
from phene_type.render import geom, monoline, profiles
from phene_type.render.base import EdgeProfile, PROFILE_ROWS, UnsupportedTerminal
from phene_type.resolver.geometry import cubic_point
from phene_type.resolver.resolve import resolve_with_diagnostics
from phene_type.schema.loader import genome_root, load_corpus, load_genome

GENOMES = ("neutral-grotesque", "test-single-storey", "test-double-storey",
           "humanist")   # the second genome runs every f0/f1 check the
                         # first one does


@pytest.fixture(scope="session")
def corpus():
    return load_corpus()


@pytest.fixture(scope="session")
def genomes():
    return {name: load_genome(genome_root() / f"{name}.yaml") for name in GENOMES}


@pytest.fixture(scope="session")
def resolved(corpus, genomes):
    """``genome name -> {glyph name: ResolvedGlyph}`` for all three genomes."""
    return {name: dict(resolve_with_diagnostics(corpus, genome, genome.seed).glyphs)
            for name, genome in genomes.items()}


@pytest.fixture(scope="session")
def outlines(resolved):
    """Cleaned, compile-ready contours for every glyph of every genome."""
    return {
        genome: {name: hygiene.clean(monoline.render(glyph).contours, glyph=glyph)
                 for name, glyph in glyphs.items()}
        for genome, glyphs in resolved.items()
    }


@pytest.fixture(scope="session")
def neutral(resolved):
    return resolved["neutral-grotesque"]


def _terminal(style: str, *, shear_reference: str = "perpendicular",
              shear_angle_deg: float = 0.0) -> Terminal:
    return Terminal(id="probe", style=style, position=(0.0, 0.0),
                    direction_deg=0.0, shear_reference=shear_reference,
                    shear_angle_deg=shear_angle_deg, segment="probe", which_end="end")


def _points(contour, per_segment: int = 24):
    return [cubic_point(cubic, step / per_segment)
            for cubic in contour for step in range(per_segment)]


def _bounds(contours):
    xs = [x for contour in contours for cubic in contour for x, _ in cubic]
    ys = [y for contour in contours for cubic in contour for _, y in cubic]
    return min(xs), min(ys), max(xs), max(ys)


# ---------------------------------------------------------------------------
# the plugin API (ARCHITECTURE §7)
# ---------------------------------------------------------------------------

def test_monoline_is_registered_under_its_name():
    assert render_base.get("monoline") is monoline.MonolineRenderer
    assert "monoline" in render_base.available()


def test_an_unknown_renderer_name_is_an_error():
    with pytest.raises(KeyError, match="unknown renderer"):
        render_base.get("no-such-renderer")


def test_every_glyph_renders_under_every_genome(resolved):
    """§7.3: a renderer must not fail on any valid corpus letter."""
    for genome, glyphs in resolved.items():
        for name, glyph in glyphs.items():
            drawing = monoline.render(glyph)
            assert drawing.contours, f"{genome}/{name} rendered no ink"
            assert drawing.name == name
            assert drawing.advance == pytest.approx(
                glyph.frame.body_right - glyph.frame.body_left)


def test_rendering_is_deterministic(neutral):
    for glyph in neutral.values():
        assert monoline.render(glyph).contours == monoline.render(glyph).contours


def test_renderer_params_can_override_the_stroke_width(neutral):
    from dataclasses import replace

    glyph = neutral["n"]
    thin = replace(glyph, style=replace(glyph.style,
                                        renderer_params={"stroke_width": 20.0}))
    default_width = _bounds(monoline.render(glyph).contours)[2]
    thin_width = _bounds(monoline.render(thin).contours)[2]
    assert thin_width < default_width


def test_every_rendered_contour_is_closed_and_counter_clockwise(neutral):
    for glyph in neutral.values():
        for contour in monoline.render(glyph).contours:
            assert contour[-1][3] == pytest.approx(contour[0][0], abs=1e-6)
            assert monoline.signed_area(contour) > 0.0


# ---------------------------------------------------------------------------
# stroke expansion
# ---------------------------------------------------------------------------

def _radial_error(centerline, offset, distance: float) -> float:
    """Worst |distance-to-centerline − distance| over the offset curve."""
    spine = [cubic_point(cubic, step / 200.0)
             for cubic in centerline for step in range(201)]
    worst = 0.0
    for point in _points(offset, per_segment=40):
        nearest = min(math.hypot(point[0] - s[0], point[1] - s[1]) for s in spine)
        worst = max(worst, abs(nearest - distance))
    return worst


def test_offset_of_a_straight_line_is_exact():
    line = (((0.0, 0.0), (100.0, 0.0), (200.0, 0.0), (300.0, 0.0)),)
    offset = monoline.offset_path(line, 44.0)
    for _, _, _, (x, y) in offset:
        assert y == pytest.approx(44.0, abs=1e-9)


def test_stroke_expansion_meets_its_error_tolerance():
    """A quarter circle is the worst simple case: constant, nonzero curvature."""
    k = 0.5522847498307936 * 200.0
    quarter = (((200.0, 0.0), (200.0, k), (k, 200.0), (0.0, 200.0)),)
    for distance in (30.0, -30.0, 80.0):
        offset = monoline.offset_path(quarter, distance)
        assert _radial_error(quarter, offset, abs(distance)) <= \
            monoline.DEFAULT_OFFSET_TOLERANCE


def test_stroke_expansion_meets_its_tolerance_on_real_centerlines(neutral):
    for name, glyph in neutral.items():
        radius = 0.5 * glyph.style.stem_width
        for segment in glyph.segments:
            centerline = monoline._without_degenerate(segment.centerline)
            if any(radius * abs(_max_curvature(cubic)) > 1.0
                   for cubic in centerline):
                continue  # a fold is pruned, so the offset is not the offset
            for distance in (radius, -radius):
                offset = monoline.offset_path(centerline, distance)
                error = _radial_error(centerline, offset, radius)
                assert error <= monoline.DEFAULT_OFFSET_TOLERANCE + 0.05, \
                    f"{name}/{segment.id}"


def _max_curvature(cubic) -> float:
    from phene_type.resolver.geometry import cubic_curvature

    return max((abs(cubic_curvature(cubic, step / 32.0)) for step in range(33)),
               default=0.0)


def test_a_tighter_tolerance_subdivides_further():
    k = 0.5522847498307936 * 200.0
    quarter = (((200.0, 0.0), (200.0, k), (k, 200.0), (0.0, 200.0)),)
    coarse = monoline.offset_path(quarter, 80.0, tolerance=2.0)
    fine = monoline.offset_path(quarter, 80.0, tolerance=0.02)
    assert len(fine) > len(coarse)
    assert _radial_error(quarter, fine, 80.0) <= 0.02


# ---------------------------------------------------------------------------
# terminals (ARCHITECTURE §5.2)
# ---------------------------------------------------------------------------

def _probe_stroke(style: str, **kwargs):
    line = (((0.0, 0.0), (100.0, 0.0), (200.0, 0.0), (300.0, 0.0)),)
    return monoline.stroke_path(line, 88.0, end_terminal=_terminal(style, **kwargs))


def test_a_cut_terminal_ends_its_ink_at_the_node():
    contour = _probe_stroke("sheared")
    assert max(x for x, _ in _points(contour)) == pytest.approx(300.0, abs=1e-6)


def test_a_rounded_terminal_extends_half_a_weight_past_the_node():
    contour = _probe_stroke("rounded")
    reach = max(x for x, _ in _points(contour)) - 300.0
    assert reach == pytest.approx(44.0, abs=0.5)


def test_a_pointed_terminal_tapers_over_one_and_a_half_weights():
    contour = _probe_stroke("pointed")
    reach = max(x for x, _ in _points(contour)) - 300.0
    assert reach == pytest.approx(monoline.POINTED_TAPER_WEIGHTS * 88.0, abs=0.5)


def test_an_angled_cut_shears_the_terminal():
    """``$terminal.angle`` deviates from the resolved reference plane (§5.2)."""
    straight = _probe_stroke("sheared")
    angled = _probe_stroke("sheared", shear_angle_deg=20.0)
    assert max(x for x, _ in _points(angled)) > \
        max(x for x, _ in _points(straight)) + 5.0


def test_a_reserved_terminal_style_raises_unsupported():
    # `teardrop` is ACTIVE since 2026-10 (tests/test_teardrop.py)
    for style in ("ball", "serif", "flared"):
        with pytest.raises(UnsupportedTerminal):
            _probe_stroke(style)


def test_a_junction_end_gets_a_round_join(neutral):
    """No terminal at an end means a semicircular cap, so joins weld (§7 v0)."""
    line = (((0.0, 0.0), (100.0, 0.0), (200.0, 0.0), (300.0, 0.0)),)
    contour = monoline.stroke_path(line, 88.0)
    assert max(x for x, _ in _points(contour)) == pytest.approx(344.0, abs=0.5)
    assert min(x for x, _ in _points(contour)) == pytest.approx(-44.0, abs=0.5)


def test_a_member_seated_off_its_node_is_joined_back_to_it(resolved, outlines):
    """A rail-seated end is bridged to its node, so the join is one convex round.

    Rule (2026-12-09): the M's diagonals are seated on their stems' rails and
    end 47-53 units off the top corners' nodes, so their caps were a second
    disc beside the stem's, with a notch between.  Every off-node end is
    bridged, and nothing else is: the comma's tail, seated inside its dot,
    gets no bridge.
    """
    for genome, glyphs in resolved.items():
        width = monoline._stroke_width(glyphs["M"])
        bridges = monoline.seat_bridges(glyphs["M"], width)
        assert len(bridges) == 2, genome
        assert monoline.seat_bridges(
            glyphs["comma"], monoline._stroke_width(glyphs["comma"])) == ()
        assert monoline.seat_bridges(
            glyphs["N"], monoline._stroke_width(glyphs["N"])) == ()
        # no notch: between the stem's cap top and the diagonal's, the
        # outline's top stands on or above the chord joining the two
        glyph = glyphs["M"]
        node = next(j for j in glyph.junctions if j.id == "l.top")
        ends = {}
        for member in node.members:
            segment = next(s for s in glyph.segments if s.id == member.segment)
            ends[segment.role] = (segment.centerline[0][0]
                                  if member.which_end == "start"
                                  else segment.centerline[-1][3])
        r = 0.5 * width
        (xa, ya), (xb, yb) = ends["stem"], ends["arm"]
        ya, yb = ya + r, yb + r
        points = [point for contour in outlines[genome]["M"]
                  for point in _points(contour, 64)]
        for step in range(1, 10):
            x = xa + (xb - xa) * step / 10
            top = max(y for px, y in points if abs(px - x) <= 1.5)
            chord = ya + (yb - ya) * (x - xa) / (xb - xa)
            assert top >= chord - 1.0, (genome, x, top, chord)


def test_a_union_that_fails_its_bounds_is_still_read_for_its_fill(resolved,
                                                                 outlines):
    """Rule (2026-12-09): every union answer goes through the same retries
    and fill check, whether or not the first answer kept its bounds.  The
    humanist z under ``monoline`` ends its diagonal and its base bar in two
    round caps of one radius about one node; the first answer lost ink past
    its bounds, the reversed one kept the bounds and dropped the whole base
    bar, and it was taken unread.  Every glyph's union now holds every
    stroke's own ink: a point on each segment's centreline lies inside."""
    for genome, glyphs in resolved.items():
        for name in ("z", "Z", "seven"):
            path = hygiene._whole(outlines[genome][name])
            for segment in glyphs[name].segments:
                for cubic in segment.centerline:
                    point = cubic_point(cubic, 0.5)
                    assert path.contains(point), (genome, name, segment.id,
                                                  point)


def test_cut_terminal_ink_does_not_cross_its_own_plane(neutral):
    """§5.2: a cut terminal's own stroke ends its ink at the node.

    The check is per *stroke*: what other strokes of the glyph do near the same
    place is the union's business, and a round junction join legitimately puts
    ink on the far side of a nearby terminal's plane.
    """
    for name, glyph in neutral.items():
        by_id = {segment.id: segment for segment in glyph.segments}
        ends = {(t.segment, t.which_end): t for t in glyph.terminals}
        for terminal in glyph.terminals:
            if terminal.style != "sheared" or terminal.shear_reference != "horizontal":
                continue
            outward = math.sin(math.radians(terminal.direction_deg))
            if abs(outward) < 0.5:
                continue
            segment = by_id[terminal.segment]
            contour = monoline.stroke_path(
                segment.centerline, glyph.style.stem_width,
                start_terminal=ends.get((segment.id, "start")),
                end_terminal=ends.get((segment.id, "end")))
            trims = monoline._cut_planes(
                monoline._without_degenerate(segment.centerline),
                ends.get((segment.id, "start")), ends.get((segment.id, "end")),
                0.5 * glyph.style.stem_width)
            pieces = monoline.trim_cut_terminals(contour, trims)
            limit = terminal.position[1]
            reach = 0.5 * glyph.style.stem_width
            for x, y in _points_of(pieces):
                if math.hypot(x - terminal.position[0],
                              y - terminal.position[1]) > reach:
                    continue
                beyond = (y - limit) * (1.0 if outward > 0 else -1.0)
                assert beyond <= 1.0, f"{name}/{terminal.id}: ink past the cut"


def _points_of(contours):
    return [point for contour in contours for point in _points(contour, 12)]


# ---------------------------------------------------------------------------
# edge profiles (ARCHITECTURE §10)
# ---------------------------------------------------------------------------

def test_cubic_roots_finds_the_roots_of_a_known_polynomial():
    # (t - 0.25)(t - 0.5)(t - 0.75) = t^3 - 1.5 t^2 + 0.6875 t - 0.09375
    roots = profiles.cubic_roots(1.0, -1.5, 0.6875, -0.09375)
    assert len(roots) == 3
    for got, want in zip(roots, (0.25, 0.5, 0.75)):
        assert got == pytest.approx(want, abs=1e-9)


def test_cubic_roots_handles_degree_drops():
    assert profiles.cubic_roots(0.0, 1.0, -0.75, 0.125) == \
        pytest.approx((0.25, 0.5), abs=1e-9)
    assert profiles.cubic_roots(0.0, 0.0, 2.0, -1.0) == pytest.approx((0.5,))
    assert profiles.cubic_roots(1.0, 0.0, 0.0, 8.0) == ()


def test_profile_of_a_rectangle_is_exact(neutral):
    frame = neutral["n"].frame
    rectangle = polygon_contour([(50.0, -400.0), (250.0, -400.0),
                                 (250.0, 900.0), (50.0, 900.0)])
    profile = profiles.from_contours([rectangle], frame)
    assert profile.rows == PROFILE_ROWS
    assert profile.band == pytest.approx(
        (-0.02 * frame.x_height, 1.02 * frame.x_height))
    for index in range(profile.rows):
        assert profile.left[index] == pytest.approx(50.0, abs=1e-9)
        assert profile.right[index] == pytest.approx(250.0, abs=1e-9)


def test_profile_rows_without_ink_are_infinite(neutral):
    frame = neutral["n"].frame
    high = polygon_contour([(0.0, 900.0), (100.0, 900.0), (100.0, 1000.0),
                            (0.0, 1000.0)])
    profile = profiles.from_contours([high], frame)
    assert all(math.isinf(value) for value in profile.left)
    assert all(not profile.has_ink(index) for index in range(profile.rows))


def test_rendered_profiles_track_the_ink(neutral):
    #: `render()` samples the DEFAULT band, which is the x-height's
    #: (-0.02 to 1.02 x-heights).  Two characters' ink lies entirely outside
    #: it: the grave runs from 0.822 to 1.063 of CAP height
    #: (`grave_foot_over_cap_height`, `grave_top_over_cap_height`) and the low
    #: line sits under the baseline (`underscore_centre_over_cap_height`
    #: -0.133), so the x band sees neither.  That is what the per-frame band
    #: the spacing engine fits from exists for (`tests/test_kerning.py`), and
    #: here it is named rather than papered over: the glyph has ink, and this
    #: profile has none of it.
    OUTSIDE_THE_X_BAND = {"grave", "underscore"}
    blind = set()
    for name, glyph in neutral.items():
        drawing = monoline.render(glyph)
        left, _, right, _ = _bounds(drawing.contours)
        inked = [i for i in range(drawing.profiles.rows)
                 if drawing.profiles.has_ink(i)]
        if not inked:
            blind.add(name)
            assert right > left, f"{name}: no ink at all"
            continue
        assert min(drawing.profiles.left[i] for i in inked) >= left - 1e-6
        assert max(drawing.profiles.right[i] for i in inked) <= right + 1e-6
    assert blind == OUTSIDE_THE_X_BAND


def test_edge_profile_rejects_a_wrong_length():
    with pytest.raises(ValueError):
        EdgeProfile(rows=2, band=(0.0, 1.0), left=(0.0,), right=(1.0,))


# ---------------------------------------------------------------------------
# hygiene (ARCHITECTURE §8)
# ---------------------------------------------------------------------------

def test_union_merges_overlapping_squares():
    a = polygon_contour([(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)])
    b = polygon_contour([(5.0, 5.0), (15.0, 5.0), (15.0, 15.0), (5.0, 15.0)])
    merged = hygiene.union([a, b])
    assert len(merged) == 1
    assert abs(hygiene.signed_area(merged[0])) == pytest.approx(175.0, abs=1.0)


def test_hygiene_is_idempotent(resolved):
    for genome, glyphs in resolved.items():
        for name, glyph in glyphs.items():
            once = hygiene.clean(monoline.render(glyph).contours, glyph=glyph)
            assert hygiene.clean(once, glyph=glyph) == once, f"{genome}/{name}"


def test_hygiene_normalizes_directions(outlines):
    """Outer contours counter-clockwise, holes clockwise (§8 pass 2).

    Structural over whatever corpus exists: "outer" is a nesting property, not
    "the biggest one".  i and j have two disjoint ink bodies (stem and tittle)
    and therefore two outer contours, so the old largest-area-wins reading
    called the tittle a counter-clockwise hole.
    """
    for genome, glyphs in outlines.items():
        for name, contours in glyphs.items():
            for index, contour in enumerate(contours):
                point = hygiene._sample(contour[0], 0.5)
                depth = sum(
                    1 for other_index, other in enumerate(contours)
                    if other_index != index
                    and hygiene._contains(hygiene._polygon(other), point))
                area = hygiene.signed_area(contour)
                if depth % 2 == 0:
                    assert area > 0.0, \
                        f"{genome}/{name}: an outer contour is clockwise"
                else:
                    assert area < 0.0, \
                        f"{genome}/{name}: a hole is counter-clockwise"


def test_hygiene_rounds_to_integers(outlines):
    for glyphs in outlines.values():
        for contours in glyphs.values():
            for contour in contours:
                for cubic in contour:
                    for x, y in cubic:
                        assert x == int(x) and y == int(y)


def test_hygiene_leaves_no_interior_extrema(outlines):
    """Every horizontal/vertical extreme is an on-curve point (§8 pass 3)."""
    for genome, glyphs in outlines.items():
        for name, contours in glyphs.items():
            for contour in contours:
                for cubic in contour:
                    for t in hygiene._extrema_parameters(cubic):
                        span = max(abs(cubic[3][0] - cubic[0][0]),
                                   abs(cubic[3][1] - cubic[0][1]))
                        assert span <= 1.0, (
                            f"{genome}/{name}: extremum left inside a segment "
                            f"at t={t:.3f}")


def test_hygiene_contours_are_closed_and_continuous(outlines):
    for contours in outlines["neutral-grotesque"].values():
        hygiene.check(contours)


def test_hygiene_rejects_a_wrong_counter_count(neutral):
    glyph = neutral["o"]
    contours = hygiene.clean(monoline.render(glyph).contours, glyph=glyph)
    with pytest.raises(hygiene.HygieneError, match="closed counter"):
        hygiene.check(contours, closed_counters=3, name="o")


# ---------------------------------------------------------------------------
# TEST-PLAN §f0 — identity from rendered rasters
# ---------------------------------------------------------------------------

def _chord_bar(a, b, width: float = 6.0, extend: float = 5.0):
    """A thin counter-clockwise bar along a mouth chord, used to seal it."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    ux, uy = dx / length, dy / length
    a = (a[0] - ux * extend, a[1] - uy * extend)
    b = (b[0] + ux * extend, b[1] + uy * extend)
    px, py = -uy * width / 2.0, ux * width / 2.0
    bar = polygon_contour([(a[0] + px, a[1] + py), (b[0] + px, b[1] + py),
                           (b[0] - px, b[1] - py), (a[0] - px, a[1] - py)])
    if hygiene.signed_area(bar) > 0.0:
        return bar
    return tuple((s[3], s[2], s[1], s[0]) for s in reversed(bar))


def test_f0_closed_counters_match_the_identity_table(corpus, genomes, resolved,
                                                     outlines):
    """Enclosed background components of the raster = ``closed`` (TEST-PLAN §f0)."""
    from phene_type.schema.validate import effective_alternates

    for genome_name, glyphs in resolved.items():
        alternates = effective_alternates(corpus, genomes[genome_name])
        for name, glyph in glyphs.items():
            row = corpus.identity[name][alternates[name]]
            found = hygiene.count_enclosed_regions(outlines[genome_name][name],
                                                   height_px=512)
            assert found == row.closed, f"{genome_name}/{name}"


def test_f0_mouth_chord_closure_recovers_every_counter(corpus, genomes, resolved,
                                                       outlines):
    """Sealing each mouth chord makes open and aperture counters countable."""
    from phene_type.schema.validate import effective_alternates

    for genome_name, glyphs in resolved.items():
        alternates = effective_alternates(corpus, genomes[genome_name])
        for name, glyph in glyphs.items():
            row = corpus.identity[name][alternates[name]]
            bars = [_chord_bar(*counter.opening_chord) for counter in glyph.counters
                    if counter.opening_chord is not None]
            sealed = tuple(outlines[genome_name][name]) + tuple(bars)
            found = hygiene.count_enclosed_regions(sealed, height_px=512)
            assert found == row.closed + row.open + row.aperture, \
                f"{genome_name}/{name}"


def test_f0_resolved_counters_match_the_identity_table(corpus, genomes, resolved):
    """The chord-closure test is only meaningful if the chords are all there."""
    from phene_type.schema.validate import effective_alternates

    for genome_name, glyphs in resolved.items():
        alternates = effective_alternates(corpus, genomes[genome_name])
        for name, glyph in glyphs.items():
            row = corpus.identity[name][alternates[name]]
            kinds = [counter.type for counter in glyph.counters]
            assert kinds.count("closed") == row.closed
            assert kinds.count("open") == row.open
            assert kinds.count("aperture") == row.aperture
            for counter in glyph.counters:
                assert (counter.opening_chord is None) == (counter.type == "closed")


def _shear_face_reach(glyph) -> float:
    """The widest lateral reach any of ``glyph``'s cut terminal faces has.

    §5.2's cut geometry: a **cardinal** cut plane on a **diagonal** stroke
    makes a face wider than the stroke — its half-extent along the plane is
    ``(w/2) / |sin(angle between the plane and the stroke)|``, which is
    ``(w/2)`` only when the two are perpendicular.  K's arm leaves its knee at
    36.5° and is cut on the cap plane, so its face reaches 1.68 half-weights
    sideways, not 1.0.  That is the geometry the spec canonizes, not slop, so
    the monoline tolerance below has to know about it.
    """
    widest = 0.5 * glyph.style.stem_width
    for terminal in glyph.terminals:
        if terminal.style != "sheared":
            continue
        plane = math.radians(
            (0.0 if terminal.shear_reference == "horizontal" else 90.0)
            + terminal.shear_angle_deg) \
            if terminal.shear_reference in ("horizontal", "vertical") \
            else math.radians(terminal.direction_deg + 90.0)
        separation = abs(math.sin(plane - math.radians(terminal.direction_deg)))
        if separation < 1e-6:
            continue
        widest = max(widest, 0.5 * glyph.style.stem_width / separation)
    return widest


#: The marks authored above the cap line, with the row that puts each there.
#: Feature-keyed by codepoint semantics, not a blanket loosening: a new glyph
#: is not in it.
_ABOVE_THE_CAP_LINE = {
    "parenleft": 1.087, "parenright": 1.087,
    "quoteright": 1.042, "quoteleft": 1.042,
    "quotedblright": 1.042, "quotedblleft": 1.042,
    "apostrophe": 1.034, "question": 1.024, "exclam": 1.017,
}


def test_rendered_ink_respects_the_frame_within_one_cut_face(outlines, resolved):
    """§7.3's frame obligation, at the monoline renderer's honest tolerance.

    A uniform-width stroke cannot land nominal ink on the frame everywhere: the
    resolver inset each frame-touching placement by half the *role's* weight
    (§7.1/§7.2 — 0.89 stem at an arch apex, 1.03 stem on a bowl), and monoline
    strokes everything at one stem, so ink lands within half a stroke of where
    the law says.  Interior placements are looser still: g's tail terminal is
    authored inside the left frame edge and its 88-unit stroke reaches past it.
    Both are consequences of strategy A, not of a broken frame — the
    two-sided renderer owns landing ink exactly (and trims itself to the body
    box; see ``grotesque._clamp_to_body``).  What this test defends is that
    nothing escapes by more than one terminal face.
    """
    for genome_name, glyphs in outlines.items():
        for name, contours in glyphs.items():
            glyph = resolved[genome_name][name]
            frame = glyph.frame
            slack = _shear_face_reach(glyph) + 1.0
            # Four marks are AUTHORED above the cap line and the population
            # is what puts them there --
            # `parenleft_top_over_cap_height` 1.087 (and 1.021 of the ascender: 64 of
            # 72 faces rise above the cap), `quoteright_top_over_cap_height` 1.042,
            # `apostrophe_top_over_cap_height` 1.034, `question_height_over_cap_height`
            # 1.024.  §7.3's own text says vertical limits are exceeded
            # legitimately; this is a second case beside overshoot, and it is
            # admitted PER GLYPH from that glyph's own row so a mark rising for
            # no reason is still the finding.
            ceiling = frame.ascender
            above = _ABOVE_THE_CAP_LINE.get(name)
            if above is not None:
                ceiling = max(ceiling, above * frame.cap_height)
            left, bottom, right, top = _bounds(contours)
            assert left >= frame.body_left - slack, f"{genome_name}/{name}"
            assert right <= frame.body_right + slack, f"{genome_name}/{name}"
            assert bottom >= frame.descender - slack, f"{genome_name}/{name}"
            assert top <= ceiling + slack, f"{genome_name}/{name}"


def test_a_flat_stem_top_lands_on_the_x_height(neutral):
    """n's stem is a vertical line cut horizontally: its ink top is exact."""
    glyph = neutral["n"]
    terminal = next(t for t in glyph.terminals if t.id == "stem.top")
    segment = next(s for s in glyph.segments if s.id == terminal.segment)
    contour = monoline.stroke_path(segment.centerline, glyph.style.stem_width,
                                   start_terminal=terminal)
    assert max(y for _, y in _points(contour)) == \
        pytest.approx(glyph.frame.x_height, abs=0.5)


def test_union_recovers_when_skia_drops_a_coincident_piece(neutral):
    """§8 pass 1 self-check.

    monoline caps every member ending at a junction with a semicircle of the
    same radius about the same node, so two strokes meeting there present two
    arcs of one identical circle.  skia-pathops can silently drop a whole limb
    on that input — it did on w, returning a 64-unit² sliver instead of the
    letter — so :func:`hygiene.union` checks that its result still contains
    every input and re-runs the boolean the other way round if it does not.
    """
    for name, glyph in neutral.items():
        raw = monoline.render(glyph).contours
        merged = hygiene.union(raw)
        assert merged, name
        assert hygiene._covers(merged, [c for c in raw if c]), name


#: Two dial sets inside the playground's sliders under which the grotesque
#: renderer's union drew two touching rings wrongly on the neutral
#: grotesque: a chord across the upper counter, filled (one enclosed region
#: where two are declared), and a sliver of ink missing beside the waist
#: (three).
TOUCHING_RING_DIALS = (
    {"widths.scale": 0.87, "weights.contrast": 0.875,
     "metrics.cap_height": 684.0, "widths.E@width": 0.445,
     "roles.bowl.squareness": 0.067, "counters.area": 0.925},
    {"weights.stem": 69.7, "weights.cap_stem": 73.8,
     "widths.scale": 0.84, "weights.contrast": 0.84,
     "metrics.cap_height": 690.0, "roles.bowl.squareness": 0.0995,
     "roles.bowl.weight": 1.047, "counters.area": 0.975},
)


@pytest.mark.parametrize("dials", TOUCHING_RING_DIALS)
def test_two_touching_rings_union_into_their_own_counters(corpus, neutral,
                                                          dials):
    """Two closed rings with no junction between them (chosen by structure)
    touch where their centrelines meet, and each is stroked as two halves,
    so four butt ends lie on one line there.  skia's union answered that
    with outlines that kept their bounds and their largest operand's area
    and were still wrong, and the build refused the glyph; the union now
    reads its answer's fill against the operands' and retries."""
    from phene_type import api

    names = [name for name, glyph in sorted(neutral.items())
             if sum(1 for s in glyph.segments if s.start is None) >= 2
             and not glyph.junctions
             and sum(1 for c in glyph.counters if c.type == "closed") == 2]
    assert names
    genome = api.load_genome("neutral-grotesque").with_params(dials)
    result = api.build(corpus, genome, renderer="grotesque", seed=7, epoch=0,
                       glyphs=names)
    for name in names:
        assert hygiene.count_enclosed_regions(result.outlines[name]) == 2, name


def test_union_refuses_an_answer_whose_fill_is_wrong():
    """The guard's own behaviour, with the boolean forced to misbehave.

    Two overlapping squares; the first answer is their bounding box, which
    covers both inputs' bounds and more than the larger's area -- what the
    bounds-and-area check alone accepts -- but fills the two corners no
    square reaches.  The reversed winding answers honestly and is taken."""
    def square(x0, y0, x1, y1):
        return geom.orient_ccw(tuple(geom.line_cubic(a, b) for a, b in (
            ((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)),
            ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0)))))

    a, b = square(0.0, 0.0, 100.0, 100.0), square(50.0, 50.0, 150.0, 150.0)
    honest = hygiene.union([a, b])
    box = (square(0.0, 0.0, 150.0, 150.0),)
    assert hygiene._covers(box, [a, b])

    real = hygiene._skia_union
    hygiene._skia_union = lambda kept, *, reverse: (
        real(kept, reverse=True) if reverse else box)
    try:
        assert hygiene.union([a, b]) == real([a, b], reverse=True)
    finally:
        hygiene._skia_union = real
    assert 17000.0 < hygiene._total_area(honest) < 17600.0


def test_union_refuses_two_contours_laid_over_each_other():
    """The guard's own behaviour: the first answer is the two squares
    themselves, unmerged -- ink exactly where the operands are, so the fill
    agrees, but the overlap is inked twice and the outline draws one
    square's edge across the other's ink.  The reversed winding's honest
    answer is taken."""
    def square(x0, y0, x1, y1):
        return geom.orient_ccw(tuple(geom.line_cubic(a, b) for a, b in (
            ((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)),
            ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0)))))

    a, b = square(0.0, 0.0, 100.0, 100.0), square(50.0, 50.0, 150.0, 150.0)
    real = hygiene._skia_union
    hygiene._skia_union = lambda kept, *, reverse: (
        real(kept, reverse=True) if reverse else (a, b))
    try:
        merged = hygiene.union([a, b])
    finally:
        hygiene._skia_union = real
    assert len(merged) == 1
    assert hygiene._total_area(merged) == pytest.approx(17500.0, abs=1.0)


@pytest.mark.parametrize("genome_name", GENOMES + ("demo-contrast",))
def test_monoline_trims_a_cut_end_to_both_its_corners(corpus, genome_name):
    """A cut end's trim reaches along its plane at least to both of the
    cap's own corners (2026-12-02).  The trim's half-disc turned its two
    quarter arcs about the stroke's travel, so where the plane is oblique to
    the stroke one arc spanned less than a quarter and the trim fell short
    of one corner: the s kept two 22 unit² specks beyond its planes
    (neutral-grotesque and both test styles) and the tilde one of 13
    (those and demo-contrast).  Each is one stroke with no counter, so
    trimmed whole it is one contour."""
    from phene_type import api

    names = ["s", "asciitilde"]
    result = api.build(corpus, api.load_genome(genome_name),
                       renderer="monoline", seed=7, epoch=0, glyphs=names)
    assert {name: len(result.outlines[name]) for name in names} \
        == {name: 1 for name in names}


def test_hygiene_reaches_a_fixed_point_in_one_call(neutral):
    """``clean`` is idempotent because passes 4 and 5 are run to a fixed point.

    Rounding to integers makes segments collinear that were not, and merging
    them moves control points back off the grid; running each once left
    monoline's c one merge short of its own output (the idempotence defect).
    """
    for name, glyph in neutral.items():
        once = hygiene.clean(monoline.render(glyph).contours, glyph=glyph)
        assert hygiene.clean(once, glyph=glyph) == once, name


def test_intersect_never_returns_more_than_its_subject(neutral):
    """§8's boolean primitives, guarded on BOTH sides.

    :func:`hygiene.union` has always checked that its result still covers its
    inputs, because skia-pathops can silently lose a piece on coincident
    geometry.  The same degeneracy can push the other way — measured on a bowl
    whose union left two sub-unit slivers, a box intersect came back with 2.3x
    the subject's area, reaching 700 units above it — and an intersect that is
    checked on neither side is where that lands.  The property is the mirror of
    the union's and holds over every glyph the corpus draws.
    """
    for name, glyph in neutral.items():
        raw = [c for c in hygiene.union(monoline.render(glyph).contours) if c]
        if not raw:
            continue
        xs = [p[0] for c in raw for cubic in c for p in cubic]
        ys = [p[1] for c in raw for cubic in c for p in cubic]
        half = geom.orient_ccw(tuple(geom.line_cubic(a, b) for a, b in (
            ((min(xs) - 1.0, min(ys) - 1.0), (0.5 * (min(xs) + max(xs)), min(ys) - 1.0)),
            ((0.5 * (min(xs) + max(xs)), min(ys) - 1.0), (0.5 * (min(xs) + max(xs)), max(ys) + 1.0)),
            ((0.5 * (min(xs) + max(xs)), max(ys) + 1.0), (min(xs) - 1.0, max(ys) + 1.0)),
            ((min(xs) - 1.0, max(ys) + 1.0), (min(xs) - 1.0, min(ys) - 1.0)))))
        cut = hygiene.intersect(raw, (half,))
        assert hygiene._contained(cut, raw), name


def test_intersect_falls_back_when_the_boolean_grows_the_outline():
    """The guard's own behaviour, with the boolean forced to misbehave.

    The property test above passes whenever skia behaves; this one proves the
    guard is what would catch it if skia did not.  Both windings are made to
    return a box twice the subject's size, and the subject comes back
    untrimmed — ink that was never trimmed is still ink, and an outline that
    GREW under an intersect is not.
    """
    square = geom.orient_ccw(tuple(geom.line_cubic(a, b) for a, b in (
        ((0.0, 0.0), (100.0, 0.0)), ((100.0, 0.0), (100.0, 100.0)),
        ((100.0, 100.0), (0.0, 100.0)), ((0.0, 100.0), (0.0, 0.0)))))
    clip = geom.orient_ccw(tuple(geom.line_cubic(a, b) for a, b in (
        ((0.0, 0.0), (50.0, 0.0)), ((50.0, 0.0), (50.0, 100.0)),
        ((50.0, 100.0), (0.0, 100.0)), ((0.0, 100.0), (0.0, 0.0)))))
    honest = hygiene.intersect((square,), (clip,))
    assert 0.0 < hygiene._total_area(honest) < hygiene._total_area([square])

    from phene_type.hygiene import pathops

    def liar(subject, clip_paths, pen):
        pen.moveTo((-200.0, -200.0))
        for point in ((200.0, -200.0), (200.0, 200.0), (-200.0, 200.0)):
            pen.lineTo(point)
        pen.closePath()

    real = pathops.intersection
    pathops.intersection = liar
    try:
        assert hygiene.intersect((square,), (clip,)) == (square,)
    finally:
        pathops.intersection = real


def test_difference_cuts_the_line_out_of_two_touching_rings(corpus, neutral):
    """§8's boolean primitives: the difference is guarded too.

    Two closed rings with no junction between them (chosen by structure),
    drawn by the grotesque body under demo-contrast at ``axes.contrast``
    0.4, minus the four overlapping halves of the line the inline renderer
    engraves down them, given as separate clip contours: skia's difference
    returned the lower ring's inner ink as paper and its counter as ink, 2
    enclosed regions where the 2 counters and the line make 3."""
    from phene_type import api
    from phene_type.render import grotesque, inline

    name = next(n for n, glyph in sorted(neutral.items())
                if not glyph.junctions
                and sum(1 for s in glyph.segments if s.start is None) >= 2
                and sum(1 for c in glyph.counters if c.type == "closed") == 2)
    genome = api.load_genome("demo-contrast").with_params(
        {"axes.contrast": 0.4})
    glyph = api.resolve(corpus, genome, seed=7, glyphs=[name]).glyphs[name]
    body = grotesque.render(glyph).contours
    cut, lines = inline.inline_contours(glyph, body,
                                        inline._options(glyph, None))
    out = hygiene.difference(body, geom.canonical_order(cut))
    assert hygiene.count_enclosed_regions(out) == 2 + lines == 3


def test_difference_refuses_an_answer_whose_fill_is_wrong():
    """The guard's own behaviour, with the boolean forced to misbehave: the
    first answer is the subject uncut, ink where the clip is, which an
    area check alone could not tell from a clip that missed; the answer
    against the clip unioned first is honest and is taken."""
    square = geom.orient_ccw(tuple(geom.line_cubic(a, b) for a, b in (
        ((0.0, 0.0), (100.0, 0.0)), ((100.0, 0.0), (100.0, 100.0)),
        ((100.0, 100.0), (0.0, 100.0)), ((0.0, 100.0), (0.0, 0.0)))))
    clip = geom.orient_ccw(tuple(geom.line_cubic(a, b) for a, b in (
        ((0.0, 0.0), (50.0, 0.0)), ((50.0, 0.0), (50.0, 100.0)),
        ((50.0, 100.0), (0.0, 100.0)), ((0.0, 100.0), (0.0, 0.0)))))
    honest = hygiene.difference((square,), (clip,))
    assert hygiene._total_area(honest) == pytest.approx(5000.0, abs=1.0)

    real = hygiene._skia_difference
    calls = []

    def liar(subject, cut):
        calls.append(len(calls))
        return tuple(subject) if len(calls) == 1 else real(subject, cut)

    hygiene._skia_difference = liar
    try:
        retried = hygiene.difference((square,), (clip,))
    finally:
        hygiene._skia_difference = real
    assert len(calls) == 2
    assert hygiene._total_area(retried) == pytest.approx(5000.0, abs=1.0)


def test_a_contour_that_is_one_needle_does_not_survive_hygiene():
    """A union can leave a crack where two edges run along each other a
    fraction of a unit apart: a contour of two pieces, out along one edge and
    back along the other (the transitional draft's at sign at stress -6,
    serif renderer: 14 units long, at most 0.27 units across, 2.3 units²).
    It holds no ink and no white a rasterizer can draw, so the point pass
    drops it, as it drops a needle inside a longer contour; the ink beside it
    is untouched."""
    crack = (((571.8, 86.1), (567.4, 85.0), (562.8, 84.2), (558.0, 83.8)),
             ((558.0, 83.8), (562.6, 84.5), (567.2, 85.3), (571.8, 86.1)))
    ink = tuple(hygiene._line(a, b) for a, b in (
        ((0.0, 0.0), (800.0, 0.0)), ((800.0, 0.0), (800.0, 300.0)),
        ((800.0, 300.0), (0.0, 300.0)), ((0.0, 300.0), (0.0, 0.0))))
    kept = hygiene.reduce_points((ink, crack))
    assert len(kept) == 1 and len(kept[0]) == 4
    # a thin contour that is NOT one needle -- 3 units across -- stays
    sliver = (((571.8, 86.1), (567.4, 83.0), (562.8, 82.2), (558.0, 83.8)),
              ((558.0, 83.8), (562.6, 87.5), (567.2, 88.3), (571.8, 86.1)))
    assert len(hygiene.reduce_points((ink, sliver))) == 2
