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

def test_no_shipped_renderer_relaxes_anything():
    """The three in-tree renderers draw inside the default reach box."""
    shipped = [name for name in api.renderers()
               if render_base.get(name).__module__.startswith(
                   "phene_type.render.")]
    assert set(shipped) >= {"grotesque", "monoline", "serif"}
    for name in shipped:
        assert render_base.get(name).relaxes == api.renderers.Relaxations()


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


def test_an_instance_cannot_dodge_the_check(corpus, genome):
    """The driver reads the declaration off the engine it is handed."""
    engine = _Reaching()
    engine.relaxes = "everything"
    with pytest.raises(TypeError, match="Relaxations"):
        api.build(corpus, genome, renderer=engine, seed=7, glyphs=["l"])
