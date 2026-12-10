"""What a renderer declares, and the build-time checks that hold it to it.

``docs/RENDERERS.md`` §8: every check is on by default, for every renderer,
registered or handed over.  A renderer that needs room states how much on the
class (``relaxes = Relaxations(...)``) and is then held to what it declared.

The renderers here are throwaway: each wraps the shipped ``monoline`` drawing
and changes one thing about it, and none is given a registry name, so nothing
leaks into the process-global registry.
"""

from __future__ import annotations

import math
from dataclasses import replace

import pytest

from phene_type import api
from phene_type.render import base as render_base
from phene_type.render.frame import (SIDES, check_frame, frame_box,
                                     ink_overflow, reach_box)


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


@pytest.fixture(scope="module")
def genome():
    return api.load_genome("neutral-grotesque")


@pytest.fixture(scope="module")
def resolved_l(corpus, genome):
    return api.resolve(corpus, genome, seed=7, glyphs=["l"]).glyphs["l"]


def _square(x0, y0, x1, y1):
    """An axis-aligned closed square of straight cubics."""
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    out = []
    for i in range(4):
        a, b = corners[i], corners[(i + 1) % 4]
        out.append((a, (a[0] + (b[0] - a[0]) / 3, a[1] + (b[1] - a[1]) / 3),
                    (a[0] + 2 * (b[0] - a[0]) / 3,
                     a[1] + 2 * (b[1] - a[1]) / 3), b))
    return tuple(out)


class _Reaching(render_base.Renderer):
    """``monoline``, plus a square whose far edge lies ``stems`` stem widths
    to the right of the glyph's frame box."""

    stems = 2.0

    def render(self, glyph):
        drawing = render_base.get("monoline")().render(glyph)
        stem = glyph.style.stem_width
        xmax = frame_box(glyph)[2]
        far = xmax + self.stems * stem
        extra = _square(far - 0.5 * stem, 0.0, far, stem)
        return replace(drawing, contours=drawing.contours + (extra,))


# ---------------------------------------------------------------------------
# A. relaxations and the frame check
# ---------------------------------------------------------------------------

#: The in-tree standard renderers' declared relaxations: ``serif`` holds a
#: slab's reach at the style's own weight (its rule 10), so at a lighter
#: stem its slabs stand past the one drawn stem, and it says how far.
STANDARD_RELAXES = {"serif": api.renderers.Relaxations(ink_reach=0.1)}


def test_the_standard_renderers_relax_only_what_they_declare():
    """The in-tree standard-tier renderers draw inside the default reach box
    and keep the description's counters, but for the serif renderer's held
    slab reach (:data:`STANDARD_RELAXES`); none relaxes the topology."""
    shipped = [name for name in api.renderers()
               if render_base.get(name).__module__.startswith(
                   "phene_type.render.")
               and api.renderers.describe(name).tier == "standard"]
    assert set(shipped) >= {"grotesque", "monoline", "serif"}
    for name in shipped:
        assert render_base.get(name).relaxes == STANDARD_RELAXES.get(
            name, api.renderers.Relaxations())


def test_the_reach_box_is_the_frame_and_centrelines_grown_by_a_stem(
        resolved_l):
    glyph = resolved_l
    frame = glyph.frame
    xmin, ymin, xmax, ymax = frame_box(glyph)
    assert xmin <= frame.body_left and xmax >= frame.body_right
    assert ymin <= frame.descender and ymax >= frame.ascender
    stem = glyph.style.stem_width
    assert reach_box(glyph) == (xmin - stem, ymin - stem,
                                xmax + stem, ymax + stem)
    wide = api.renderers.Relaxations(ink_reach=0.1)
    grow = stem + 0.1 * frame.upm
    assert reach_box(glyph, wide) == pytest.approx(
        (xmin - grow, ymin - grow, xmax + grow, ymax + grow))


def test_ink_overflow_reads_every_side(resolved_l):
    xmin, ymin, xmax, ymax = frame_box(resolved_l)
    outline = (_square(xmin - 5, ymin - 7, xmax + 11, ymax + 13),)
    assert ink_overflow(outline, resolved_l) == pytest.approx(
        {"left": 5, "bottom": 7, "right": 11, "top": 13})
    assert tuple(ink_overflow((), resolved_l)) == SIDES


def test_a_renderer_drawing_two_stems_outside_fails_by_default(corpus,
                                                               genome):
    with pytest.raises(api.FrameError) as caught:
        api.build(corpus, genome, renderer=_Reaching(), seed=7, glyphs=["l"])
    assert isinstance(caught.value, api.ContractError)
    assert isinstance(caught.value, api.PheneTypeError)
    message = str(caught.value)
    assert message.startswith("l: ink reaches ")
    assert "past the right of its reach box" in message
    assert "ink_reach 0 x upm" in message
    assert "Renderer.relaxes" in message and "Relaxations(ink_reach=" in message


def test_the_error_states_the_overflow_and_the_bound(resolved_l):
    stem = resolved_l.style.stem_width
    drawing = _Reaching().render(resolved_l)
    from phene_type import hygiene
    outline = hygiene.clean(drawing.contours, glyph=resolved_l)
    with pytest.raises(api.FrameError) as caught:
        check_frame(outline, resolved_l)
    bound = reach_box(resolved_l)[2]
    excess = ink_overflow(outline, resolved_l)["right"] - stem
    assert excess == pytest.approx(stem, abs=1.0)   # cleaned to integers
    assert f"ink reaches {excess:.1f} font units" in str(caught.value)
    assert f"x = {bound:.1f}" in str(caught.value)


def test_declaring_enough_ink_reach_passes(corpus, genome, resolved_l):
    upm = resolved_l.frame.upm
    stem = resolved_l.style.stem_width

    class Declared(_Reaching):
        relaxes = api.renderers.Relaxations(ink_reach=1.5 * stem / upm)

    class TooLittle(_Reaching):
        relaxes = api.renderers.Relaxations(ink_reach=0.5 * stem / upm)

    result = api.build(corpus, genome, renderer=Declared(), seed=7,
                       glyphs=["l"])
    assert result.outlines["l"]
    with pytest.raises(api.FrameError, match="ink_reach"):
        api.build(corpus, genome, renderer=TooLittle(), seed=7, glyphs=["l"])


@pytest.mark.parametrize("bad", [-0.01, math.nan, math.inf, "0.1", True])
def test_a_bad_ink_reach_is_refused_when_declared(bad):
    with pytest.raises(ValueError, match="ink_reach"):
        api.renderers.Relaxations(ink_reach=bad)


def test_a_forced_or_mistyped_declaration_is_refused_at_definition():
    forced = api.renderers.Relaxations()
    object.__setattr__(forced, "ink_reach", -1.0)
    with pytest.raises(ValueError, match="ink_reach"):
        class Forced(render_base.Renderer):                  # noqa: F841
            relaxes = forced

            def render(self, glyph):                         # pragma: no cover
                raise NotImplementedError

    with pytest.raises(TypeError, match="Relaxations"):
        class Mistyped(render_base.Renderer):                # noqa: F841
            relaxes = {"ink_reach": 0.1}

            def render(self, glyph):                         # pragma: no cover
                raise NotImplementedError


@pytest.mark.parametrize("given", [
    "everything", api.renderers.Relaxations(ink_reach=1.0)])
def test_an_instance_cannot_dodge_the_check(corpus, genome, given):
    """A declaration is read off the class: an instance that carries its own
    ``relaxes`` -- well-formed or not -- is refused, not honoured."""
    engine = _Reaching()
    engine.relaxes = given
    with pytest.raises(api.ContractError, match="declare relaxes on the class"):
        api.build(corpus, genome, renderer=engine, seed=7, glyphs=["l"])
    with pytest.raises(api.ContractError, match="sets its own 'relaxes'"):
        api.renderers.describe(engine)


def test_an_instance_cannot_change_its_tier(corpus, genome):
    """A showcase class stays a showcase, and is never scored, whatever an
    instance says; the instance is refused rather than recorded."""

    class Show(render_base.Renderer):
        tier = "showcase"

        def render(self, glyph):
            return render_base.get("monoline")().render(glyph)

    engine = Show()
    engine.tier = "standard"
    with pytest.raises(api.ContractError, match="declare tier on the class"):
        api.build(corpus, genome, renderer=engine, seed=7, glyphs=["l"])
    assert api.build(corpus, genome, renderer=Show(), seed=7,
                     glyphs=["l"]).renderer_tier == "showcase"


def test_a_class_declaration_changed_later_is_read_by_build_and_describe(
        corpus, genome):
    """Both read the class when called, so they cannot disagree."""

    class Later(_Reaching):
        pass

    with pytest.raises(api.FrameError):
        api.build(corpus, genome, renderer=Later(), seed=7, glyphs=["l"])
    Later.relaxes = api.renderers.Relaxations(ink_reach=1.0)
    assert api.renderers.describe(Later()).relaxes.ink_reach == 1.0
    assert api.build(corpus, genome, renderer=Later(), seed=7,
                     glyphs=["l"]).outlines["l"]
    Later.relaxes = "everything"
    with pytest.raises(TypeError, match="Relaxations"):
        api.build(corpus, genome, renderer=Later(), seed=7, glyphs=["l"])


# ---------------------------------------------------------------------------
# B. declared topology
# ---------------------------------------------------------------------------

class _Filled(render_base.Renderer):
    """``monoline``, with the glyph's frame box inked solid -- no counters.

    ``says`` is what it puts in ``RenderedGlyph.closed_counters``.
    """

    says = None

    def render(self, glyph):
        drawing = render_base.get("monoline")().render(glyph)
        frame = glyph.frame
        solid = _square(frame.body_left, frame.baseline, frame.body_right,
                        frame.x_height)
        return replace(drawing, contours=drawing.contours + (solid,),
                       closed_counters=self.says)


class _Plain(render_base.Renderer):
    """``monoline`` as drawn, saying ``says`` about its counters."""

    says = None

    def render(self, glyph):
        drawing = render_base.get("monoline")().render(glyph)
        return replace(drawing, closed_counters=self.says)


_DECLARED = api.renderers.Relaxations(topology="declared")


def _build_o(corpus, genome, engine):
    return api.build(corpus, genome, renderer=engine, seed=7, glyphs=["o"])


def test_preserved_without_a_number_checks_the_description(corpus, genome):
    """preserved + None: today's behaviour; a filled o is refused."""
    assert _build_o(corpus, genome, _Plain()).outlines["o"]
    with pytest.raises(api.PheneTypeError,
                       match="encloses 0 region.*declares 1 closed"):
        _build_o(corpus, genome, _Filled())


def test_preserved_with_a_number_is_a_contract_error(corpus, genome):
    """preserved + a number: the renderer said two different things."""
    engine = _Plain()
    engine.says = 1
    with pytest.raises(api.ContractError, match="o: .*closed_counters.*"
                                                "preserved"):
        _build_o(corpus, genome, engine)


def test_declared_without_a_number_is_a_contract_error(corpus, genome):
    """declared + None: the check is never off, so the number is owed."""

    class Silent(_Filled):
        relaxes = _DECLARED

    with pytest.raises(api.ContractError, match="o: .*declared.*"
                                                "closed_counters"):
        _build_o(corpus, genome, Silent())


def test_declared_with_the_right_number_builds(corpus, genome):
    """declared + the drawn count: a filled o is a legitimate drawing."""

    class Filled(_Filled):
        relaxes = _DECLARED
        says = 0

    assert _build_o(corpus, genome, Filled()).outlines["o"]


def test_declared_with_the_wrong_number_still_fails_the_counter_check(
        corpus, genome):
    """The counter check runs against the declared number, and fires."""

    class Wrong(_Filled):
        relaxes = _DECLARED
        says = 1

    class AlsoWrong(_Plain):
        relaxes = _DECLARED
        says = 0

    with pytest.raises(api.PheneTypeError, match="encloses 0 region"):
        _build_o(corpus, genome, Wrong())
    with pytest.raises(api.PheneTypeError, match="encloses 1 region"):
        _build_o(corpus, genome, AlsoWrong())


@pytest.mark.parametrize("says", [-1, 1.0, True, "1"])
def test_a_declared_count_must_be_a_whole_number(corpus, genome, says):
    class Odd(_Plain):
        relaxes = _DECLARED

    engine = Odd()
    engine.says = says
    with pytest.raises(api.ContractError, match="closed_counters"):
        _build_o(corpus, genome, engine)


def test_an_unknown_topology_is_refused():
    with pytest.raises(ValueError, match="topology"):
        api.renderers.Relaxations(topology="free")


class _Blank(render_base.Renderer):
    """``monoline``'s record with every contour dropped: no ink at all."""

    says = None

    def render(self, glyph):
        drawing = render_base.get("monoline")().render(glyph)
        return replace(drawing, contours=(), closed_counters=self.says)


def test_a_glyph_with_strokes_that_draws_nothing_is_refused(corpus, genome):
    """An empty outline would pass the counter check (nothing to count) and
    the frame check (nothing to reach); the build refuses it instead, under
    either topology and whatever number is declared."""

    class Declared(_Blank):
        relaxes = _DECLARED
        says = 5

    for engine in (_Blank(), Declared()):
        with pytest.raises(api.ContractError,
                           match="o: the renderer drew no ink"):
            _build_o(corpus, genome, engine)


# ---------------------------------------------------------------------------
# C. the centreline term of the reach box
# ---------------------------------------------------------------------------

def _synthetic(*centrelines):
    """A hand-built resolved glyph: frame 0..400 by -200..700, stem 80."""
    from phene_type.model.frames import Frame
    from phene_type.model.resolved import ResolvedGlyph, Segment, StyleSlice

    frame = Frame(upm=1000, baseline=0.0, x_height=500.0, cap_height=700.0,
                  ascender=700.0, descender=-200.0, overshoot=10.0,
                  body_left=0.0, body_right=400.0)
    style = StyleSlice(stem_width=80.0, contrast=0.0, params={}, counters={},
                       renderer_params={})
    segments = tuple(
        Segment(id=f"x.e{i}", parent_edge=f"e{i}", role="stem", form="line",
                centerline=line, start="a", end="b", style={}, order=i)
        for i, line in enumerate(centrelines))
    return ResolvedGlyph(name="x", codepoint=None, frame=frame,
                         segments=segments, junctions=(), terminals=(),
                         counters=(), style=style)


#: Ends at x = 350, inside the frame; handles at x = 650.  Its right extreme
#: is the interior turning point at t = 1/2, x = 350/4 + 3 x 650/4 = 575 --
#: past the frame (400), short of the handles.
_BULGE = (((350.0, 0.0), (650.0, 100.0), (650.0, 400.0), (350.0, 500.0)),)
#: A straight run whose far end sits outside the frame on the left and above.
_REACH = (((100.0, 600.0), (50.0, 650.0), (0.0, 700.0), (-50.0, 760.0)),)


def test_the_frame_box_holds_the_centrelines_where_they_leave_the_frame():
    glyph = _synthetic(_BULGE, _REACH)
    assert frame_box(glyph) == pytest.approx((-50.0, -200.0, 575.0, 760.0))


def test_a_centreline_is_bounded_at_its_turning_points_not_its_handles():
    """Ends alone would give 400 (the frame); handles would give 650."""
    xmax = frame_box(_synthetic(_BULGE))[2]
    assert xmax == pytest.approx(575.0)


def test_ink_on_a_centreline_outside_the_frame_is_inside_its_reach():
    """A stroke drawn on the bulge's extreme passes; one stem past it fails."""
    glyph = _synthetic(_BULGE)
    stem = glyph.style.stem_width
    edge = 575.0 + 0.5 * stem                       # half a stroke past it
    check_frame((_square(300.0, 200.0, edge, 300.0),), glyph)
    over = ink_overflow((_square(300.0, 200.0, edge, 300.0),), glyph)
    assert over["right"] == pytest.approx(0.5 * stem)
    beyond = 575.0 + 1.5 * stem
    with pytest.raises(api.FrameError, match="right of its reach box"):
        check_frame((_square(300.0, 200.0, beyond, 300.0),), glyph)


# ---------------------------------------------------------------------------
# E. the renderer tier
# ---------------------------------------------------------------------------

@pytest.fixture
def showcase_renderer():
    """A throwaway registered showcase renderer, unregistered afterwards.

    There is no public unregister; the registry is
    ``phene_type.render.base.registry`` and a test may reach for it, as
    ``tests/test_api_renderer.py`` does.
    """
    before = set(render_base.registry)

    class Loud(_Reaching):
        name = "test-showcase-loud"
        tier = "showcase"
        relaxes = api.renderers.Relaxations(ink_reach=0.5)

    yield Loud
    for name in set(render_base.registry) - before:
        del render_base.registry[name]


def test_the_default_tier_is_standard_and_nothing_shipped_is_a_showcase():
    assert render_base.Renderer.tier == "standard"
    assert not {"grotesque", "monoline", "serif"} & set(
        api.renderers.showcase())
    info = api.renderers.describe("grotesque")
    assert (info.name, info.tier, info.relaxes) == (
        "grotesque", "standard", api.renderers.Relaxations())


def test_an_unknown_tier_is_refused_at_definition_and_registration():
    with pytest.raises(ValueError, match="tier"):
        class Fancy(render_base.Renderer):                   # noqa: F841
            tier = "fancy"

            def render(self, glyph):                         # pragma: no cover
                raise NotImplementedError

    class Later(render_base.Renderer):
        def render(self, glyph):                             # pragma: no cover
            raise NotImplementedError

    Later.name, Later.tier = "test-later", "premium"
    with pytest.raises(ValueError, match="tier"):
        api.register_renderer(Later)
    assert "test-later" not in render_base.registry


def test_the_record_describe_returns_is_a_public_type():
    info = api.renderers.describe("grotesque")
    assert isinstance(info, api.renderers.RendererInfo)
    assert api.renderers.RendererInfo is render_base.RendererInfo


def test_describe_and_showcase_name_a_showcase_renderer(showcase_renderer):
    assert "test-showcase-loud" in api.renderers.showcase()
    assert "grotesque" not in api.renderers.showcase()
    for given in ("test-showcase-loud", showcase_renderer,
                  showcase_renderer()):
        info = api.renderers.describe(given)
        assert info.name == "test-showcase-loud"
        assert info.tier == "showcase"
        assert info.relaxes.ink_reach == 0.5
    with pytest.raises(Exception):
        info.tier = "standard"                              # frozen
    with pytest.raises(KeyError):
        api.renderers.describe("no-such-renderer")


def test_a_showcase_build_is_held_to_its_checks_and_not_scored(
        corpus, genome, showcase_renderer):
    result = api.build(corpus, genome, renderer="test-showcase-loud",
                       seed=7, glyphs=["l"])
    assert result.renderer_tier == "showcase"
    with pytest.raises(api.NotScoredError, match="showcase renderer") as caught:
        api.evaluate(result)
    assert isinstance(caught.value, api.PheneTypeError)
    assert not isinstance(caught.value, api.ContractError)
    message = str(caught.value)
    assert "exempt from the population-similarity gates" in message
    assert "frame check" in message and "closed-counter check" in message

    class Undeclared(_Reaching):                # same drawing, nothing declared
        tier = "showcase"

    with pytest.raises(api.FrameError):
        api.build(corpus, genome, renderer=Undeclared(), seed=7, glyphs=["l"])


def test_a_standard_build_records_its_tier(corpus, genome):
    result = api.build(corpus, genome, renderer="monoline", seed=7,
                       glyphs=["l"])
    assert result.renderer_tier == "standard"


def test_eval_refuses_a_showcase_renderer(showcase_renderer, capsys):
    from phene_type import cli

    code = cli.main(["eval", "--renderer", "test-showcase-loud",
                     "--no-specimens"])
    err = capsys.readouterr().err
    assert code == 1
    assert err.startswith("eval: renderer 'test-showcase-loud' is a "
                          "showcase renderer")
    assert "exempt from the population-similarity gates" in err
    assert "phene-type build --renderer test-showcase-loud" in err
