"""``geometry_seed`` reads no spelling, over the whole corpus.

The seed a playful renderer draws its noise from (``docs/RENDERERS.md`` §9)
must be the same for a glyph and for the same glyph with every
identity-bearing string renamed (``tests/renaming.py``), salted or not.
"""

from __future__ import annotations

import pytest

from phene_type import api
from phene_type.render.noise import geometry_seed
from renaming import renamed


@pytest.fixture(scope="module")
def glyphs():
    corpus = api.load_corpus()
    result = api.resolve(corpus, api.load_genome("neutral-grotesque"),
                         seed=7).glyphs
    return [result[name] for name in sorted(result)]


def test_every_glyph_keeps_its_seed_when_renamed(glyphs):
    for glyph in glyphs:
        other = renamed(glyph)
        assert geometry_seed(other) == geometry_seed(glyph), glyph.name
        assert geometry_seed(other, salt=5) == geometry_seed(glyph, salt=5), \
            glyph.name
