"""The ``handdrawn`` showcase renderer (``render/handdrawn.py``).

What makes it the style it is, asserted on measured geometry: two glyphs
drawn on the same stroke wobble differently, one glyph wobbles the same way
every time, ``wobble=0`` is a plain round-capped stroke of the skeleton as
resolved, and more wobble moves the outline further from that stroke.  Plus
the showcase obligations: the whole corpus builds under every shipped genome
with every build-time check passing, the drawing is the same in every process
and blind to what the glyph is called, and the build is not scored.
"""

from __future__ import annotations

import dataclasses
import hashlib
import math
import os
import subprocess
import sys
from pathlib import Path

import pytest

from phene_type import api
from phene_type.render.handdrawn import HandDrawnRenderer
from phene_type.resolver.geometry import cubic_point

TESTS = Path(__file__).resolve().parent
SRC = TESTS.parent / "src"


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


@pytest.fixture(scope="module")
def glyphs(corpus):
    genome = api.load_genome("neutral-grotesque")
    return api.resolve(corpus, genome, seed=7).glyphs


def _by_char(glyphs, char):
    return next(g for g in glyphs.values() if g.codepoint == ord(char))


# --- registration ----------------------------------------------------------

def test_registered_as_a_showcase_renderer_with_its_declaration_pinned():
    info = api.renderers.describe("handdrawn")
    assert info.tier == "showcase"
    assert info.relaxes == api.renderers.Relaxations(ink_reach=0.05)
    assert info.relaxes.topology == "preserved"
    assert "handdrawn" in api.renderers.showcase()
    assert "handdrawn" in api.renderers()


# --- the whole corpus, every shipped genome ---------------------------------

@pytest.mark.parametrize("genome_name", api.shipped_genomes())
def test_the_whole_corpus_builds_under_every_shipped_genome(corpus,
                                                            genome_name):
    """Every build-time check holds: hygiene's counter check against the
    description's counters, and the frame check against ``ink_reach``."""
    genome = api.load_genome(genome_name)
    result = api.build(corpus, genome, renderer="handdrawn", seed=7)
    assert result.renderer_tier == "showcase"
    assert len(result.compiled) == 101
    for name, glyph in result.resolved.items():
        if glyph.segments:
            assert result.outlines[name], name


# --- determinism -----------------------------------------------------------

_SAMPLE = ["n", "o", "g", "B", "S", "four", "ampersand"]


def _digest(result) -> str:
    h = hashlib.sha256()
    for name in sorted(result.outlines):
        h.update(name.encode())
        h.update(repr(result.outlines[name]).encode())
    return h.hexdigest()


_PROBE = f"""
import hashlib
from phene_type import api
from test_render_handdrawn import _digest
result = api.build(api.load_corpus(), api.load_genome("neutral-grotesque"),
                   renderer="handdrawn", seed=7, glyphs={_SAMPLE!r})
print(_digest(result))
"""


def test_two_builds_and_two_processes_draw_the_same_outlines(corpus,
                                                             tmp_path):
    genome = api.load_genome("neutral-grotesque")
    first = api.build(corpus, genome, renderer="handdrawn", seed=7,
                      glyphs=_SAMPLE)
    second = api.build(corpus, genome, renderer=HandDrawnRenderer(), seed=7,
                       glyphs=_SAMPLE)
    assert first.outlines == second.outlines
    outputs = []
    for hash_seed in ("1", "4242"):
        env = {**os.environ, "PYTHONHASHSEED": hash_seed,
               "PYTHONPATH": os.pathsep.join([str(SRC), str(TESTS)])}
        run = subprocess.run([sys.executable, "-c", _PROBE], env=env,
                             capture_output=True, text=True, check=True,
                             cwd=tmp_path)
        outputs.append(run.stdout.strip())
    assert outputs[0] == outputs[1] == _digest(first)


# --- identity blindness ----------------------------------------------------

def _renamed(glyph):
    """``glyph`` with its name, codepoint, segment ids and parent edges
    renamed, every record that refers to a segment kept consistent."""
    new = {s.id: f"renamed.stroke{s.order}" for s in glyph.segments}
    return dataclasses.replace(
        glyph, name="renamed", codepoint=None,
        segments=tuple(dataclasses.replace(s, id=new[s.id],
                                           parent_edge=f"stroke{s.order}")
                       for s in glyph.segments),
        junctions=tuple(dataclasses.replace(j, members=tuple(
            dataclasses.replace(m, segment=new.get(m.segment, m.segment))
            for m in j.members)) for j in glyph.junctions),
        terminals=tuple(dataclasses.replace(
            t, segment=new.get(t.segment, t.segment))
            for t in glyph.terminals),
        counters=tuple(dataclasses.replace(c, boundary=tuple(
            dataclasses.replace(b, segment=new.get(b.segment, b.segment))
            for b in c.boundary)) for c in glyph.counters))


@pytest.mark.parametrize("char", ["n", "a", "B", "8", "i"])
def test_renaming_a_glyph_changes_nothing_it_draws(glyphs, char):
    glyph = _by_char(glyphs, char)
    renderer = HandDrawnRenderer()
    assert renderer.render(_renamed(glyph)).contours \
        == renderer.render(glyph).contours


# --- the style -------------------------------------------------------------

def _lower_left_stem(glyph):
    """The stem segment reaching lowest, leftmost first: read by geometry."""
    stems = [s for s in glyph.segments if s.role == "stem"]
    return min(stems, key=lambda s: (
        min(p[1] for c in s.centerline for p in c),
        min(p[0] for c in s.centerline for p in c)))


def test_two_skeletons_drawn_on_one_stem_wobble_differently(glyphs):
    """The n's and the h's stems below the arch are one centreline as
    resolved; each glyph's own skeleton seeds its hand, so they part."""
    n, h = _by_char(glyphs, "n"), _by_char(glyphs, "h")
    n_stem, h_stem = _lower_left_stem(n), _lower_left_stem(h)
    assert n_stem.centerline == h_stem.centerline          # same before
    renderer = HandDrawnRenderer()
    n_drawn = renderer.redraw(n).segments[n_stem.order]
    h_drawn = renderer.redraw(h).segments[h_stem.order]
    apart = max(math.dist(cubic_point(a, t / 8), cubic_point(b, t / 8))
                for a, b in zip(n_drawn.centerline, h_drawn.centerline)
                for t in range(9))
    assert apart > 3.0                                     # different after


def test_the_same_glyph_is_drawn_the_same_way_every_time(corpus, glyphs):
    glyph = _by_char(glyphs, "g")
    again = api.resolve(corpus, api.load_genome("neutral-grotesque"), seed=7,
                        glyphs=[glyph.name]).glyphs[glyph.name]
    assert HandDrawnRenderer().render(glyph).contours \
        == HandDrawnRenderer().render(again).contours


def _polyline(cubics, steps=64):
    return [cubic_point(c, k / steps) for c in cubics for k in range(steps + 1)]


def _distance(point, polyline):
    best = math.inf
    for a, b in zip(polyline, polyline[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        span = dx * dx + dy * dy
        t = 0.0 if span <= 0.0 else max(0.0, min(1.0, (
            (point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / span))
        best = min(best, math.hypot(point[0] - a[0] - t * dx,
                                    point[1] - a[1] - t * dy))
    return best


def _deviation(glyph, contours):
    """Per sample of the unioned outline, how far it lies from the boundary
    of the plain round-capped stroke of the RESOLVED skeleton at each role's
    width."""
    from phene_type.hygiene import union
    from phene_type.render.handdrawn import _weight_law

    law = _weight_law(glyph)
    strokes = [(_polyline(s.centerline), 0.5 * law.reference_weight(s.role))
               for s in glyph.segments if s.centerline]
    out = []
    for contour in union(contours):
        for cubic in contour:
            for k in range(4):
                p = cubic_point(cubic, k / 4)
                out.append(min(abs(_distance(p, line) - r)
                               for line, r in strokes))
    return out


_PLAIN = ["n", "h", "o", "B", "k", "A", "e", "S"]


def test_no_wobble_is_a_plain_round_capped_stroke_of_the_skeleton(glyphs):
    """Every sample of the unioned outline lies on the plain stroke's
    boundary.  The one allowance is where two round ends of one radius meet
    at one node (the A's apex): the union rounds that join off by under a
    tenth of a stem, the near-coincident-arc behaviour hygiene documents."""
    renderer = HandDrawnRenderer(wobble=0.0)
    for char in _PLAIN + ["i", "j"]:
        glyph = _by_char(glyphs, char)
        deviation = sorted(_deviation(glyph, renderer.render(glyph).contours))
        assert sum(d > 0.5 for d in deviation) <= 3, char
        assert deviation[-1] < 0.1 * glyph.style.stem_width, char


def test_more_wobble_moves_the_outline_further(glyphs):
    means = []
    for wobble in (0.0, 0.3, 0.6, 1.0):
        renderer = HandDrawnRenderer(wobble=wobble)
        samples = [d for char in _PLAIN
                   for d in _deviation(_by_char(glyphs, char), renderer.render(
                       _by_char(glyphs, char)).contours)]
        means.append(sum(samples) / len(samples))
    assert means[0] < 0.2
    assert means[0] < means[1] < means[2] < means[3]
    assert means[3] > 2.0 * means[1] > 4.0


# --- options ---------------------------------------------------------------

def test_options_come_from_the_genome_and_the_constructor_wins(glyphs):
    glyph = _by_char(glyphs, "a")
    tuned = dataclasses.replace(glyph, style=dataclasses.replace(
        glyph.style, renderer_params={"wobble": 0.25, "seed": 3}))
    by_genome = HandDrawnRenderer().render(tuned).contours
    assert by_genome == HandDrawnRenderer(wobble=0.25, seed=3).render(
        glyph).contours
    assert HandDrawnRenderer(wobble=0.9).render(tuned).contours \
        == HandDrawnRenderer(wobble=0.9, seed=3).render(glyph).contours
    assert HandDrawnRenderer(seed=1).render(glyph).contours \
        != HandDrawnRenderer(seed=2).render(glyph).contours


@pytest.mark.parametrize("options", [dict(wobble=-0.1), dict(wobble=1.5),
                                     dict(wobble="loud"), dict(seed=1.5),
                                     dict(seed=True)])
def test_bad_options_are_refused(options):
    with pytest.raises(ValueError, match="handdrawn"):
        HandDrawnRenderer(**options)


# --- not scored, and built from the command line ---------------------------

def test_a_handdrawn_build_is_not_scored(corpus):
    result = api.build(corpus, api.load_genome("neutral-grotesque"),
                       renderer="handdrawn", seed=7, glyphs=["n"])
    with pytest.raises(api.PheneTypeError, match="showcase renderer"):
        api.evaluate(result)


def test_the_command_line_builds_it(tmp_path, capsys):
    from phene_type import cli

    out = tmp_path / "hand.otf"
    code = cli.main(["build", "--renderer", "handdrawn", "--out", str(out),
                     "--no-specimens"])
    assert code == 0, capsys.readouterr().err
    assert out.stat().st_size > 0
