"""A bowl's cut end eases over the stroke past the bowl's extreme alone.

A cut end that declares a swell (``finish: {swell:}``) takes it on its inner
rail over the stroke's last ``CUT_SWELL_RUN_STEMS`` lowercase stems
(``grotesque._set_cut_swell``).  On a ``bowl`` stroke that run reached back
past the bowl's horizontal extreme -- the bottom under an e's or a c's tail,
the top over a 2's or a 3's -- and moved it, though the extreme's weight is
the round's (the contrast law's horizontal, which the o's bottom measures).
The rule, 2026-12-09: on a bowl stroke the ease starts at the last point
where the centreline runs level before the cut, and over that stretch the
stroke runs from its own width there to the swell
(``grotesque._bowl_extreme``).  These tests read the renderer's own widths,
with and without the cut swell, at seed 7 on every shipped style.
"""
from __future__ import annotations

import pytest

from phene_type import api
from phene_type.render import grotesque

#: (glyph, terminal) for every bowl end that declares a swell
BOWL_ENDS = (("c", "start"), ("c", "end"), ("e", "end"), ("two", "start"),
             ("three", "start"), ("three", "end"), ("five", "end"))
#: how far a width may stray past the span between the extreme's width and
#: the swell, in lowercase stems: the inner rail's floor and the rail-length
#: parameterisation, nothing more
TOLERANCE = 0.01


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


def _ends(corpus, name):
    """``(glyph, end, stroke, u, lc stem)`` for each drawn bowl cut end."""
    genome = api.load_genome(name)
    glyphs = sorted({glyph for glyph, _ in BOWL_ENDS})
    resolved = api.resolve(corpus, genome, seed=7, glyphs=glyphs).glyphs
    out = []
    for glyph, end in BOWL_ENDS:
        rg = resolved[glyph]
        terminal = next((t for t in rg.terminals if t.id == end), None)
        if terminal is None or terminal.swell is None:
            continue
        lc = float(rg.style.dot_stem or rg.style.stem_width)
        strokes = grotesque._build_strokes(rg)
        stroke = strokes[terminal.segment]
        if stroke.segment.role != "bowl":
            continue
        u = 1.0 if terminal.which_end == "end" else 0.0
        if not grotesque.cut_swell_drawn(stroke, u, lc):
            continue
        out.append((glyph, end, stroke, terminal, u, lc))
    return out


def _width(stroke, u, cut_swell=True):
    return (stroke.half(u, "left", cut_swell=cut_swell)
            + stroke.half(u, "right", cut_swell=cut_swell))


@pytest.mark.parametrize("name", api.shipped_genomes())
def test_the_ease_leaves_the_bowl_s_extreme_where_it_was(corpus, name):
    """Everything up to and at the extreme is the stroke's own width."""
    ends = _ends(corpus, name)
    assert ends, name
    for glyph, end, stroke, terminal, u, lc in ends:
        run = min(stroke.exact_walked(1.0), grotesque.CUT_SWELL_RUN_STEMS * lc)
        total = stroke.exact_walked(1.0)
        u_run = grotesque._u_at_length(stroke, total - run if u else run)
        extreme = grotesque._bowl_extreme(stroke, u_run, u >= 0.5)
        assert extreme is not None, (name, glyph, end)
        grotesque._set_cut_swell(stroke, u, terminal, lc)
        span = (0.0, extreme) if u else (extreme, 1.0)
        for k in range(41):
            v = span[0] + (span[1] - span[0]) * k / 40
            assert _width(stroke, v) == pytest.approx(
                _width(stroke, v, cut_swell=False), abs=1e-6), (name, glyph, end, v)


@pytest.mark.parametrize("name", api.shipped_genomes())
def test_past_the_extreme_the_width_runs_between_its_two_ends(corpus, name):
    """From the extreme to the cut the width never leaves the span between
    the extreme's own width and the swell, and arrives at the swell."""
    for glyph, end, stroke, terminal, u, lc in _ends(corpus, name):
        grotesque._set_cut_swell(stroke, u, terminal, lc)
        which = "end" if u else "start"
        base = stroke.cut_swells[which][5]
        assert base is not None, (name, glyph, end)
        swell = float(terminal.swell)
        lo, hi = min(base, swell) - TOLERANCE * lc, max(base, swell) + TOLERANCE * lc
        run = min(stroke.exact_walked(1.0), grotesque.CUT_SWELL_RUN_STEMS * lc)
        total = stroke.exact_walked(1.0)
        u_run = grotesque._u_at_length(stroke, total - run if u else run)
        extreme = grotesque._bowl_extreme(stroke, u_run, u >= 0.5)
        for k in range(41):
            v = extreme + (u - extreme) * k / 40
            assert lo <= _width(stroke, v) <= hi, (name, glyph, end, v, _width(stroke, v), lo, hi)
        assert _width(stroke, u) == pytest.approx(swell, abs=TOLERANCE * lc), (name, glyph, end)
