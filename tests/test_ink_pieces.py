"""One piece of ink per stroke: every shipped drawing, read after the build.

The rule (2026-12-02): for a renderer that keeps the description's topology
(``relaxes.topology == "preserved"``), a glyph's cleaned outline draws no
more separate pieces of ink than its skeleton has connected strokes.  A
stroke drawn in two pieces -- a terminal cut off, a speck left beyond a cut
plane -- is a glyph the skeleton does not describe, and the counter check
does not see it: a speck encloses nothing.  ``monoline``'s cut trim left
such specks on the s and the tilde until it was stood on its plane.

This is a test over what ships, not a build-time refusal: a style may draw
separate dabs on purpose, and the build does not stop it.  The counting is
``api.renderers.ink_pieces`` and ``api.renderers.stroke_components``
(``phene_type.render.frame``), which a renderer author can run on their own
glyphs (``docs/RENDERERS.md`` §6).  A renderer that declares its own
topology (``"declared"``) states what it drew and is skipped by that
declaration.
"""

from __future__ import annotations

import pytest

from phene_type import api
from phene_type.render import base as _render_base
from phene_type.render import geom

GENOMES = tuple((name, False) for name in api.shipped_genomes()) \
    + tuple((name, True) for name in api.preview_genomes())
#: the renderers that ship -- their classes live in the package -- read at
#: import, before any test registers one of its own, so every worker
#: collects the same cases
SHIPPED_RENDERERS = tuple(
    name for name in api.renderers()
    if _render_base.registry[name].__module__.startswith("phene_type."))
PRESERVING = tuple(name for name in SHIPPED_RENDERERS
                   if api.renderers.describe(name).relaxes.topology
                   == "preserved")


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


def _square(x0, y0, x1, y1):
    return geom.orient_ccw(tuple(geom.line_cubic(a, b) for a, b in (
        ((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)),
        ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0)))))


def test_a_counter_is_not_a_piece_and_a_separate_square_is():
    ring = (_square(0.0, 0.0, 300.0, 300.0),
            tuple(reversed([tuple(reversed(c))
                            for c in _square(100.0, 100.0, 200.0, 200.0)])))
    assert api.renderers.ink_pieces(ring) == 1
    assert api.renderers.ink_pieces(ring + (_square(400.0, 0.0, 500.0,
                                                    100.0),)) == 2
    assert api.renderers.ink_pieces(()) == 0


def test_strokes_are_counted_through_junctions_and_shared_ends(corpus):
    resolved = api.resolve(corpus, api.load_genome("neutral-grotesque"),
                           seed=7).glyphs
    counts = {name: api.renderers.stroke_components(resolved[name])
              for name in ("o", "n", "i", "colon", "percent")}
    assert counts == {"o": 1, "n": 1, "i": 2, "colon": 2, "percent": 3}


def test_the_sweep_covers_the_preserving_renderers_and_skips_by_declaration():
    assert {"grotesque", "monoline", "serif"} <= set(PRESERVING)
    assert len(SHIPPED_RENDERERS) == 7
    for name in SHIPPED_RENDERERS:
        declared = api.renderers.describe(name).relaxes.topology
        assert (name in PRESERVING) == (declared == "preserved"), name


@pytest.mark.parametrize("renderer", PRESERVING)
@pytest.mark.parametrize("genome_name, preview", GENOMES,
                         ids=[name for name, _ in GENOMES])
def test_every_shipped_drawing_is_one_piece_of_ink_per_stroke(
        corpus, renderer, genome_name, preview):
    genome = api.load_genome(genome_name, preview=preview)
    result = api.build(corpus, genome, renderer=renderer, seed=7, epoch=0)
    over = {name: (api.renderers.ink_pieces(outline),
                   api.renderers.stroke_components(result.resolved[name]))
            for name, outline in result.outlines.items()}
    assert {name: pair for name, pair in over.items()
            if pair[0] > pair[1]} == {}
