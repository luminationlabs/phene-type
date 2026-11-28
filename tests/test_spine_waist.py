"""A spine's waist is a main stroke: it keeps the weight of the steepest point
it reaches beside its inflection (render/grotesque.py `_spine_waists`,
ARCHITECTURE §7.2's spine row).  The population's spine reads at least about
a stem at every contrast and heavier the more contrasted the face, so at the
contrast axis's far setting the spine may not draw lighter than its bowls."""
from __future__ import annotations

import pytest

from phene_type import api
from phene_type.render import grotesque


def _strokes(genome: str, glyph: str):
    corpus = api.load_corpus()
    resolved = api.resolve(corpus, api.load_genome(genome), seed=7, glyphs=[glyph])
    return grotesque._build_strokes(resolved.glyphs[glyph])


@pytest.mark.parametrize("glyph", ("S", "s"))
@pytest.mark.parametrize("genome", ("demo-contrast", "neutral-grotesque"))
def test_the_waist_carries_the_stem(genome, glyph):
    (stroke,) = [s for s in _strokes(genome, glyph).values()
                 if s.segment.role == "spine"]
    turn = grotesque._inflection(stroke)
    assert turn is not None
    stem = float(stroke.law.stem)
    # the waist reads the stem, where the bare law read contrast's share
    assert stroke.nominal(turn) == pytest.approx(stem, rel=1e-3)
    # and the crown, which runs horizontal, still thins by the law
    crown = min(stroke.nominal(k / 64) for k in range(65))
    assert crown < stem * (float(stroke.law.contrast) + 0.05)


def test_the_dollar_spine_is_read_across_its_pieces():
    strokes = _strokes("demo-contrast", "dollar")
    pieces = [s for s in strokes.values() if s.segment.role == "spine"]
    assert len(pieces) > 1
    assert any(s.waist for s in pieces)


@pytest.mark.parametrize("glyph", ("braceleft", "braceright"))
def test_a_spine_turning_on_a_vertical_has_no_waist_to_hold(glyph):
    for stroke in _strokes("demo-contrast", glyph).values():
        for u0, u1, held in stroke.waist:
            # nothing to hold: the inflection is already the steepest point
            assert u1 - u0 <= 1.0 / 128
