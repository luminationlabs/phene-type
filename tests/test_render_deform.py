"""``render.deform``: one point mapping applied to a whole resolved glyph.

Every test reads the corpus resolved under genome ``neutral-grotesque`` at
seed 7; the corpus-wide renders use the ``monoline`` renderer.  Two fields
are used throughout: a mild affine **shear** (about 11 degrees, leaning
right about the baseline) and a mild smooth **wave** (a sine displacement of
10 units across, 6 units up, wavelengths 700 and 600 units).
"""

from __future__ import annotations

import dataclasses
import math

import pytest

from phene_type import api, hygiene
from phene_type.render.deform import deform
from phene_type.render.monoline import MonolineRenderer
from phene_type.resolver.geometry import cubic_point, sub_path

GENOME, SEED = "neutral-grotesque", 7
SLANT = 0.2


@pytest.fixture(scope="module")
def glyphs():
    corpus, genome = api.load_corpus(), api.load_genome(GENOME)
    return api.resolve(corpus, genome, seed=SEED).glyphs


def shear(p):
    return (p[0] + SLANT * p[1], p[1])


def wave(p):
    x, y = p
    return (x + 10.0 * math.sin(2.0 * math.pi * y / 700.0),
            y + 6.0 * math.sin(2.0 * math.pi * x / 600.0))


def at(cubics, u):
    """The point at whole-centreline parameter ``u`` (piecewise uniform)."""
    n = len(cubics)
    i = min(int(u * n), n - 1)
    return cubic_point(cubics[i], u * n - i)


def end_of(segment, which_end):
    return (segment.centerline[0][0] if which_end == "start"
            else segment.centerline[-1][3])


def angle_gap(a, b):
    return abs((a - b + 180.0) % 360.0 - 180.0)


def worst_error(glyphs, field, subdivide):
    """Largest parameter-matched gap between field(old) and the new curve."""
    worst = 0.0
    for glyph in glyphs.values():
        moved = deform(glyph, field, subdivide=subdivide)
        for old, new in zip(glyph.segments, moved.segments):
            if not old.centerline:
                continue
            for step in range(201):
                u = step / 200
                worst = max(worst, math.dist(field(at(old.centerline, u)),
                                             at(new.centerline, u)))
    return worst


# -- geometry ----------------------------------------------------------------

def test_the_identity_field_returns_the_same_geometry(glyphs):
    for glyph in glyphs.values():
        same = deform(glyph, lambda p: p, subdivide=1)
        for old, new in zip(glyph.segments, same.segments):
            for a, b in zip(old.centerline, new.centerline):
                for p, q in zip(a, b):
                    assert math.dist(p, q) < 1e-9, (glyph.name, old.id)
        split = deform(glyph, lambda p: p)
        for old, new in zip(glyph.segments, split.segments):
            assert len(new.centerline) == 4 * len(old.centerline)
            for step in range(41):
                u = step / 40
                assert math.dist(at(old.centerline, u),
                                 at(new.centerline, u)) < 1e-9
        # Angles are re-read from the centreline, so they agree with the
        # resolver's records to the rounding of its six-decimal coordinates
        # (1e-5 degree on six's and nine's short handles), at every end:
        # both read past a cubic shrunk to a point (U's arch end, -90).
        segments = {s.id: s for s in glyph.segments}
        for a, b in zip(glyph.junctions, split.junctions):
            assert math.dist(a.position, b.position) < 1e-9
            for m, n in zip(a.members, b.members):
                assert angle_gap(m.tangent_deg, n.tangent_deg) < 1e-3, (
                    glyph.name, a.id, m.segment)
        # A terminal's direction is re-read the same way: six-decimal
        # coordinates on the r's arm end, whose last handle is 16 units, move
        # it by up to 4e-6 degree.
        for a, b in zip(glyph.terminals, split.terminals):
            assert math.dist(a.position, b.position) < 1e-9
            assert angle_gap(a.direction_deg, b.direction_deg) < 1e-5


def test_an_affine_shear_is_exact(glyphs):
    for glyph in glyphs.values():
        leaning = deform(glyph, shear, subdivide=1)
        for old, new in zip(glyph.segments, leaning.segments):
            for a, b in zip(old.centerline, new.centerline):
                for p, q in zip(a, b):
                    assert math.dist(shear(p), q) < 1e-9, (glyph.name, old.id)
        split = deform(glyph, shear)
        for old, new in zip(glyph.segments, split.segments):
            for step in range(41):
                u = step / 40
                assert math.dist(shear(at(old.centerline, u)),
                                 at(new.centerline, u)) < 1e-9
        for a, b in zip(glyph.terminals, split.terminals):
            u = (math.cos(math.radians(a.direction_deg)),
                 math.sin(math.radians(a.direction_deg)))
            expected = math.degrees(math.atan2(u[1], u[0] + SLANT * u[1]))
            assert angle_gap(b.direction_deg, expected) < 1e-5, a.id


def test_a_smooth_field_is_followed_to_the_stated_accuracy(glyphs):
    """The Hermite remainder falls as subdivide^-4.  Measured over the
    corpus, the parameter-matched error on the wave, which moves points by up
    to 12 units (10 across, 6 up), is 22.7 units with no split, 5.48 at 2
    pieces, 0.42 at the default 4, 0.031 at 8 and 0.0021 at 16.  Fourth order
    means each doubling divides it by 16; the measured ratios are 13.5 and
    14.8, so the assertion asks for 10 at each step."""
    four = worst_error(glyphs, wave, 4)
    eight = worst_error(glyphs, wave, 8)
    sixteen = worst_error(glyphs, wave, 16)
    assert four < 1.0
    assert eight < four / 10.0
    assert sixteen < eight / 10.0


def test_member_tangents_are_the_moved_centreline_end_tangents(glyphs):
    for glyph in glyphs.values():
        moved = deform(glyph, wave)
        segments = {s.id: s for s in moved.segments}
        for junction in moved.junctions:
            for member in junction.members:
                cubic = (segments[member.segment].centerline[0]
                         if member.which_end == "start"
                         else segments[member.segment].centerline[-1])
                if member.which_end == "start":
                    away = (cubic[1][0] - cubic[0][0], cubic[1][1] - cubic[0][1])
                else:
                    away = (cubic[2][0] - cubic[3][0], cubic[2][1] - cubic[3][1])
                if math.hypot(*away) < 1e-6:
                    continue                # a degenerate handle: no tangent
                expected = math.degrees(math.atan2(away[1], away[0]))
                assert angle_gap(member.tangent_deg, expected) < 1e-6, (
                    glyph.name, junction.id, member.segment)


def test_segment_ends_land_on_their_junctions_and_terminals(glyphs):
    """Where a segment end sat on its junction before, it sits there after.

    Not every member does: M's diagonals start 47 units from the apex
    junction they are members of, in the resolved glyph itself.  Such a gap is
    carried through the field, not closed or opened by it.
    """
    for field in (shear, wave):
        for glyph in glyphs.values():
            moved = deform(glyph, field)
            old_segments = {s.id: s for s in glyph.segments}
            new_segments = {s.id: s for s in moved.segments}
            for old, new in zip(glyph.junctions, moved.junctions):
                for member in old.members:
                    before = math.dist(
                        end_of(old_segments[member.segment], member.which_end),
                        old.position)
                    after = math.dist(
                        end_of(new_segments[member.segment], member.which_end),
                        new.position)
                    # the field stretches no distance by more than 1.3x
                    assert after <= 1.3 * before + 1e-9, (glyph.name, old.id)
            for terminal in moved.terminals:
                assert end_of(new_segments[terminal.segment],
                              terminal.which_end) == terminal.position


def test_shared_points_stay_shared_and_loops_stay_closed(glyphs):
    loops = 0
    for glyph in glyphs.values():
        moved = deform(glyph, wave)
        ends = {}
        for old, new in zip(glyph.segments, moved.segments):
            if not old.centerline:
                continue
            for which in ("start", "end"):
                ends.setdefault(end_of(old, which), set()).add(
                    end_of(new, which))
            if old.start is None and old.end is None:
                loops += 1
                assert new.centerline[0][0] == new.centerline[-1][3]
            for a, b in zip(new.centerline, new.centerline[1:]):
                assert a[3] == b[0]
        assert all(len(images) == 1 for images in ends.values()), glyph.name
    assert loops, "the corpus should carry at least one unsplit loop"


def test_boundary_span_parameters_stay_valid(glyphs):
    """A span's ``t0``/``t1`` name the same stretch after a deformation.

    The parameter is piecewise uniform per cubic (``resolver.geometry
    .sub_path``, the reading every consumer uses), and every cubic is split
    into the same number of equal-parameter pieces, so ``(i + t) / n`` on the
    old centreline and the same number on the new one are one point.
    """
    spans = 0
    for field, tolerance in ((shear, 1e-9), (wave, 1.0)):
        for glyph in glyphs.values():
            moved = deform(glyph, field)
            old_segments = {s.id: s for s in glyph.segments}
            new_segments = {s.id: s for s in moved.segments}
            for counter in glyph.counters:
                for span in counter.boundary:
                    spans += 1
                    old = old_segments[span.segment].centerline
                    new = new_segments[span.segment].centerline
                    a, b = sub_path(old, span.t0, span.t1), sub_path(new, span.t0, span.t1)
                    for p, q in ((a[0][0], b[0][0]), (a[-1][3], b[-1][3])):
                        assert math.dist(field(p), q) < tolerance, (
                            glyph.name, counter.id, span.segment)
                    mid = 0.5 * (span.t0 + span.t1)
                    assert math.dist(field(at(old, mid)), at(new, mid)) < tolerance
    assert spans


def test_counter_mouths_move_and_resolved_statements_stay(glyphs):
    for glyph in glyphs.values():
        moved = deform(glyph, wave)
        assert moved.frame == glyph.frame and moved.style == glyph.style
        assert (moved.name, moved.codepoint) == (glyph.name, glyph.codepoint)
        for old, new in zip(glyph.counters, moved.counters):
            assert new.boundary == old.boundary
            if old.opening_chord is None:
                assert new.opening_chord is None
            else:
                for p, q in zip(old.opening_chord, new.opening_chord):
                    assert q == wave(p)
        for old, new in zip(glyph.terminals, moved.terminals):
            assert (new.shear_reference, new.shear_angle_deg, new.style,
                    new.swell) == (old.shear_reference, old.shear_angle_deg,
                                   old.style, old.swell)
        for old, new in zip(glyph.segments, moved.segments):
            assert new.taper == old.taper
            assert (new.start, new.end, new.order) == (old.start, old.end,
                                                      old.order)


def mirror(p):
    return (500.0 - p[0], p[1])


def fold(p):
    # dX/dx = 1 + 200 x 2 pi / 600 x cos(...) goes negative: the field folds
    x, y = p
    return (x + 200.0 * math.sin(2.0 * math.pi * x / 600.0), y)


@pytest.mark.parametrize("field", [mirror, fold], ids=["mirror", "fold"])
def test_an_orientation_reversing_field_is_refused(glyphs, field):
    """A mirror or a fold turns every stroke's left into its right, so each
    counter span's ``side`` would name the wrong rail; refused, not drawn."""
    with pytest.raises(ValueError, match="mirrors or folds"):
        deform(glyphs["o"], field)


def test_a_glyph_with_no_segments_passes_through(glyphs):
    empty = dataclasses.replace(next(iter(glyphs.values())), segments=(),
                                junctions=(), terminals=(), counters=())
    assert deform(empty, wave) == empty


def test_bad_arguments_are_refused(glyphs):
    glyph = glyphs["n"]
    for bad in (0, -1, 2.0, True):
        with pytest.raises(ValueError, match="subdivide"):
            deform(glyph, wave, subdivide=bad)
    with pytest.raises(ValueError, match="non-finite"):
        deform(glyph, lambda p: (math.nan, p[1]))
    with pytest.raises(ValueError, match="not a point"):
        deform(glyph, lambda p: None)


def test_the_public_name(glyphs):
    assert api.renderers.deform is deform


# -- the whole corpus, drawn ---------------------------------------------------

@pytest.mark.parametrize("field", [shear, wave], ids=["shear", "wave"])
def test_the_deformed_corpus_renders_and_cleans(glyphs, field):
    """genome neutral-grotesque, seed 7, renderer monoline: every glyph,
    deformed, strokes and passes hygiene's checks against its own record.

    A stronger wave is the next test's.
    """
    renderer = MonolineRenderer()
    for glyph in glyphs.values():
        moved = deform(glyph, field)
        drawn = renderer.render(moved)
        cleaned = hygiene.clean(drawn.contours, glyph=moved)
        if glyph.segments:
            assert cleaned, glyph.name


def test_a_strong_wave_keeps_the_monoline_d_counter(glyphs):
    """genome neutral-grotesque, seed 7, renderer monoline: at 12 units
    across and 8 up the D's stem and bowl, each capped about its corners by
    arcs of one radius that the wave moves a fraction of a unit apart, came
    back from skia's union with the counter joined to the outside by a slit
    at a corner, whichever way they were wound.  ``hygiene.union`` snaps
    such operands to a fine grid and unions them again."""
    def strong(p):
        x, y = p
        return (x + 12.0 * math.sin(2.0 * math.pi * y / 700.0),
                y + 8.0 * math.sin(2.0 * math.pi * x / 600.0))

    moved = deform(glyphs["D"], strong)
    cleaned = hygiene.clean(MonolineRenderer().render(moved).contours,
                            glyph=moved)
    assert hygiene.count_enclosed_regions(cleaned) == 1


# -- the worked example in docs/RENDERERS.md §8 --------------------------------

def _doc_block(marker):
    import re
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / "docs" / "RENDERERS.md"
            ).read_text(encoding="utf-8")
    assert marker in text, f"RENDERERS.md has lost its {marker} marker"
    match = re.search(r"```python\n(.*?)```", text.split(marker, 1)[1],
                      re.DOTALL)
    assert match, f"no python block after {marker}"
    return match.group(1)


def test_the_documented_slanted_renderer_builds():
    """genome neutral-grotesque, seed 7: §10's renderer, on top of §4's,
    builds through the whole pipeline and leans its letters."""
    from phene_type.render import base as render_base

    before = set(render_base.registry)
    namespace: dict[str, object] = {}
    try:
        for marker in ("<!-- renderer-example -->", "<!-- deform-example -->"):
            exec(compile(_doc_block(marker), "RENDERERS.md", "exec"),  # noqa: S102
                 namespace)
        corpus, genome = api.load_corpus(), api.load_genome(GENOME)
        names = ["l", "n", "D", "g"]
        plain = api.build(corpus, genome, seed=SEED, glyphs=names,
                          renderer=namespace["SkeletonBrushRenderer"]())
        slanted = api.build(corpus, genome, seed=SEED, glyphs=names,
                            renderer=namespace["SlantedBrushRenderer"]())
    finally:
        for name in set(render_base.registry) - before:
            del render_base.registry[name]

    def right(result, name):
        return max(p[0] for contour in result.outlines[name]
                   for cubic in contour for p in cubic)

    assert set(slanted.outlines) >= set(names)
    # the l's top is about 700 units up: tan(12°) x 700 is about 150
    assert right(slanted, "l") - right(plain, "l") > 100.0
