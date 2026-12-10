"""How the four showcase renderers read their options (RENDERERS §11).

One rule for all four: a constructor keyword wins over the genome's
``renderer_params``, which wins over the default; an unknown key in either
source is a ``ValueError`` naming it and the valid options; a bool, a string
or a non-finite value where a number is expected is a ``ValueError``.
"""

from __future__ import annotations

import dataclasses
import math

import pytest

from phene_type import api
from phene_type.render.broadnib import BroadNibRenderer
from phene_type.render.handdrawn import HandDrawnRenderer
from phene_type.render.inline import InlineRenderer
from phene_type.render.stencil import BRIDGE_MIN_STEMS, StencilRenderer

#: renderer -> (class, a numeric option, a value, another value, every option)
SPECS = {
    "broadnib": (BroadNibRenderer, "nib_width", 70.0, 110.0,
                 ("nib_width", "nib_thickness", "nib_angle")),
    "inline": (InlineRenderer, "inline_width", 0.3, 0.1,
               ("inline_width", "end_gap", "min_weight", "min_span")),
    "handdrawn": (HandDrawnRenderer, "wobble", 0.3, 0.9, ("wobble", "seed")),
    "stencil": (StencilRenderer, "bridge", 0.6, 0.3, ("bridge", "bridges")),
}
NAMES = sorted(SPECS)


@pytest.fixture(scope="module")
def glyph():
    """A glyph with a closed counter, so every option changes the drawing."""
    corpus = api.load_corpus()
    glyphs = api.resolve(corpus, api.load_genome("neutral-grotesque"),
                         seed=7).glyphs
    return next(glyphs[n] for n in sorted(glyphs)
                if sum(c.type == "closed" for c in glyphs[n].counters) == 1
                and not glyphs[n].junctions and not glyphs[n].terminals)


def _with(glyph, params):
    return dataclasses.replace(glyph, style=dataclasses.replace(
        glyph.style, renderer_params=params))


@pytest.mark.parametrize("name", NAMES)
def test_the_genome_sets_an_option(glyph, name):
    cls, key, value, _, _ = SPECS[name]
    given = cls(**{key: value}).render(glyph).contours
    assert cls().render(_with(glyph, {key: value})).contours == given
    assert given != cls().render(glyph).contours


@pytest.mark.parametrize("name", NAMES)
def test_the_constructor_wins_over_the_genome(glyph, name):
    cls, key, value, other, _ = SPECS[name]
    renderer = cls(**{key: value})
    assert renderer.render(_with(glyph, {key: other})).contours \
        == renderer.render(glyph).contours


@pytest.mark.parametrize("name", NAMES)
def test_an_unknown_key_in_the_genome_is_refused(glyph, name):
    cls, key, value, _, valid = SPECS[name]
    typo = key[:-2] + key[-1] + key[-2]          # inline_width -> inline_widht
    with pytest.raises(ValueError, match=typo) as caught:
        cls().render(_with(glyph, {typo: value}))
    assert all(option in str(caught.value) for option in valid)


@pytest.mark.parametrize("name", NAMES)
def test_an_unknown_keyword_is_refused(name):
    cls, key, value, _, valid = SPECS[name]
    with pytest.raises(ValueError, match="colour") as caught:
        cls(colour=value)
    assert all(option in str(caught.value) for option in valid)


_NOT_NUMBERS = [True, False, "0.3", [0.3], {"value": 0.3}]
_NOT_FINITE = [math.inf, -math.inf, math.nan]


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("bad", _NOT_NUMBERS + _NOT_FINITE, ids=repr)
def test_a_number_must_be_a_finite_number(glyph, name, bad):
    cls, key, _, _, _ = SPECS[name]
    with pytest.raises(ValueError, match=key):
        cls().render(_with(glyph, {key: bad}))
    with pytest.raises(ValueError, match=key):
        cls(**{key: bad}).render(glyph)


@pytest.mark.parametrize("bad", [math.inf, 10**400, 10**40, 2**31, 0.5,
                                 "1", True])
def test_the_hand_seed_must_be_a_whole_finite_number(glyph, bad):
    with pytest.raises(ValueError, match="seed"):
        HandDrawnRenderer().render(_with(glyph, {"seed": bad}))
    with pytest.raises(ValueError, match="seed"):
        HandDrawnRenderer(seed=bad)


@pytest.mark.parametrize("bad", [0, -1, 0.5 * BRIDGE_MIN_STEMS, 0.012])
def test_a_stencil_bridge_below_the_minimum_is_refused(glyph, bad):
    """Under about 0.012 stems a slot is too narrow to cut and the build
    used to fail later with a counter error; now both paths say why."""
    with pytest.raises(ValueError, match="bridge"):
        StencilRenderer().render(_with(glyph, {"bridge": bad}))
    with pytest.raises(ValueError, match="bridge"):
        StencilRenderer(bridge=bad)


def test_the_stencil_minimum_bridge_still_opens_every_counter(glyph):
    drawing = StencilRenderer(bridge=BRIDGE_MIN_STEMS).render(glyph)
    from phene_type import hygiene

    cleaned = hygiene.clean(drawing.contours, glyph=glyph, closed_counters=0)
    assert hygiene.count_enclosed_regions(cleaned) == 0
