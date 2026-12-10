"""The ``teardrop`` terminal (ARCHITECTURE section 5.2, 2026-10).

The description states WHERE a free end has a swell (``finish: {swell:
dof(...)}``) and the ledger its size; the genome's terminal style says
whether it is drawn.  Each rule here is one the renderer and resolver keep:

* a style FINISHES an end and never MOVES it -- every node and centreline is
  what the cut style resolves;
* the ball is drawn exactly where the declared swell is wider than the stroke
  at the NECK -- one ball diameter back from the end, behind the last half
  stem every curved end curls into at its bowl's extreme -- and the end is
  the ordinary cut everywhere else;
* the serif device puts no slab on a drawn ball, and keeps it on an end whose
  ball is not drawn;
* the ball is a disc centred on the end that reaches one ball radius past
  it, no further (a terminal style that reaches past its node, joined after
  the body clamp like a serif's slab), and the stroke swells into it along
  its own curve without folding on a tight curl;
* a swell is a declared degree of freedom, never a number in a description.
"""
from __future__ import annotations

import dataclasses
import math

import pytest

from phene_type import api
from phene_type.build.driver import inject_renderer_params
from phene_type.model.errors import SchemaError
from phene_type.render import grotesque, serif
from phene_type.schema.loader_constructs import load_swell

GENOME = "genomes/draft/serif-transitional.yaml"
GLYPHS = ["a", "c", "e", "f", "j", "r", "y", "two", "three", "five", "six", "nine", "n"]


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


@pytest.fixture(scope="module")
def genome():
    return api.load_genome(GENOME)


def _as_cut(genome):
    """The same genome with every teardrop role cut instead."""
    roles = {role: dict(entries) for role, entries in genome.terminal_roles.items()}
    for entries in roles.values():
        if entries.get("style") == "teardrop":
            entries["style"] = "sheared"
    return dataclasses.replace(genome, terminal_roles=roles)


@pytest.fixture(scope="module")
def resolved(corpus, genome):
    return api.resolve(corpus, genome, glyphs=GLYPHS, validate="none").glyphs


def _ends(glyph, genome):
    glyph = inject_renderer_params(glyph, genome, "serif")
    strokes = grotesque._build_strokes(glyph)
    for terminal in glyph.terminals:
        stroke = strokes[terminal.segment]
        u = 1.0 if terminal.which_end == "end" else 0.0
        yield glyph, terminal, stroke, u


def test_the_genome_asks_for_teardrops(genome):
    assert {entries.get("style") for entries in genome.terminal_roles.values()} \
        >= {"teardrop"}


def test_a_style_finishes_an_end_and_never_moves_it(corpus, genome, resolved):
    cut = api.resolve(corpus, _as_cut(genome), glyphs=GLYPHS, validate="none").glyphs
    for name, glyph in resolved.items():
        assert [t.position for t in glyph.terminals] == \
            [t.position for t in cut[name].terminals], name
        assert [s.centerline for s in glyph.segments] == \
            [s.centerline for s in cut[name].segments], name


def test_a_ball_is_drawn_exactly_where_the_swell_outgrows_the_stroke(genome, resolved):
    drawn, cut = set(), set()
    for name, glyph in resolved.items():
        for _glyph, terminal, stroke, u in _ends(glyph, genome):
            wanted = (terminal.style == "teardrop" and terminal.swell is not None
                      and terminal.swell > grotesque.neck_width(stroke, u, terminal))
            assert grotesque.teardrop_drawn(stroke, u, terminal) == wanted, \
                (name, terminal.id)
            if terminal.swell is not None:
                (drawn if wanted else cut).add((name, terminal.id))
    # both halves of the rule are exercised by the corpus
    assert drawn and cut, (drawn, cut)
    # an end with no declared swell is never a ball, whatever its style
    assert ("n", "arch.foot") not in drawn


def test_no_slab_sits_on_a_drawn_ball(genome, resolved):
    for name, glyph in resolved.items():
        glyph_in = inject_renderer_params(glyph, genome, "serif")
        slabs = serif.serif_contours(glyph_in)
        for _glyph, terminal, stroke, u in _ends(glyph, genome):
            if not grotesque.teardrop_drawn(stroke, u, terminal):
                continue
            x, y = terminal.position
            for contour in slabs:
                points = [p for cubic in contour for p in cubic]
                nearest = min(math.dist(p, (x, y)) for p in points)
                assert nearest > 0.25 * float(glyph.style.stem_width), \
                    (name, terminal.id)


def test_the_ball_reaches_one_radius_past_its_end(genome, resolved):
    """A ball is centred on its end and reaches one radius past it; a ball
    at an aperture's mouth stands a radius back and reaches the end's node
    (``grotesque.MOUTH_BALL_SET_BACK``, 2026-12-08)."""
    mouths = 0
    for name, glyph in resolved.items():
        for _glyph, terminal, stroke, u in _ends(glyph, genome):
            if not grotesque.teardrop_drawn(stroke, u, terminal):
                continue
            set_back = grotesque.ball_set_back(glyph, terminal)
            mouths += set_back != grotesque.TEARDROP_SET_BACK
            grotesque._set_swell(stroke, u, terminal, set_back)
            disc = grotesque._ball_disc(stroke, u, terminal)
            travel = stroke.direction(u)
            if u < 0.5:
                travel = (-travel[0], -travel[1])
            norm = math.hypot(*travel)
            out = (travel[0] / norm, travel[1] / norm)
            node = stroke.centre(u)

            def along(cubic, t):
                a, b, c, d = cubic
                m = 1.0 - t
                return (m**3 * a[0] + 3 * m * m * t * b[0] + 3 * m * t * t * c[0] + t**3 * d[0],
                        m**3 * a[1] + 3 * m * m * t * b[1] + 3 * m * t * t * c[1] + t**3 * d[1])
            reach = max((p[0] - node[0]) * out[0] + (p[1] - node[1]) * out[1]
                        for cubic in disc for p in (along(cubic, k / 16) for k in range(17)))
            radius = 0.5 * float(terminal.swell)
            if set_back == grotesque.TEARDROP_SET_BACK:
                assert radius - 0.5 <= reach <= radius + 0.5, \
                    (name, terminal.id, reach)
            else:
                # set back along the curve, the disc turns with it: the slab
                # a's reaches 5.0 units past its node along the end's own
                # direction, against 42.6 centred on it
                assert -0.5 <= reach <= 0.15 * radius, (name, terminal.id, reach)
    # the slab's a draws the mouth's ball
    assert mouths, "no ball at an aperture's mouth was exercised"


def test_a_swelling_rail_never_folds_or_shrinks_back(genome, resolved):
    """On the inside of a tight curl an offset wider than the centreline's
    radius of curvature folds back on itself (the r's arm): the swell's inner
    rail is bounded by the tightest radius along the swell and never shrinks."""
    for name, glyph in resolved.items():
        for _glyph, terminal, stroke, u in _ends(glyph, genome):
            if not grotesque.teardrop_drawn(stroke, u, terminal):
                continue
            u_neck = grotesque._set_swell(
                stroke, u, terminal, grotesque.ball_set_back(glyph, terminal))
            which = "end" if u >= 0.5 else "start"
            inner = "left" if stroke.swells[which][1] == "right" else "right"
            u_ball = stroke.swells[which][5]
            samples = [u_neck + (u_ball - u_neck) * k / 32 for k in range(33)]
            halves = [stroke.half(v, inner) for v in samples]
            for v, half in zip(samples, halves):
                assert half <= 0.9 * stroke.radius_at(v) + 1.0 or half <= halves[0] + 1e-6, \
                    (name, terminal.id, v)


@pytest.mark.parametrize("value", [0.9, "$terminal.swell"])
def test_a_swell_is_never_a_number_or_a_house_quantity(value):
    with pytest.raises(SchemaError, match="swell-by-a"):
        load_swell(value, where="x/finish/swell")
