"""The ``inline`` showcase renderer (``render/inline.py``).

The rule under test: the grotesque letter with a white line cut down the
middle of every stroke heavy and long enough to carry one, enclosed in ink and
unbroken through junctions; the number of closed counters it declares is read
from the skeleton (the description's closed counters plus the connected
components of the lined strokes), and the build's raster count is the
independent check that the drawing matches that claim.
"""

from __future__ import annotations

import dataclasses
import hashlib
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from phene_type import api, hygiene
from phene_type.evaluate.raster import enclosed_labels, rasterize_contours
from phene_type.model.errors import PheneTypeError
from phene_type.render import base as render_base
from phene_type.render import grotesque
from phene_type.render.inline import InlineRenderer, inline_components
from renaming import assert_identity_blind

TESTS = Path(__file__).resolve().parent
SRC = TESTS.parent / "src"
GENOME = "neutral-grotesque"
SEED = 7


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


@pytest.fixture(scope="module")
def resolved(corpus):
    return api.resolve(corpus, api.load_genome(GENOME), seed=SEED).glyphs


def _closed(glyph) -> int:
    return sum(1 for counter in glyph.counters if counter.type == "closed")


def _has_dot(glyph) -> bool:
    return any(segment.role == "tittle" for segment in glyph.segments)


def _has_detached_dot(glyph) -> bool:
    """A dot that meets no other stroke at any junction."""
    joined = {member.segment for junction in glyph.junctions
              for member in junction.members}
    return any(segment.role == "tittle" and segment.id not in joined
               for segment in glyph.segments)


@pytest.fixture(scope="module")
def structural_picks(resolved):
    """Four structurally different glyphs, chosen by structure, not by name:
    no closed counter, one, two, and a detached dot over a body."""
    ordered = [resolved[name] for name in sorted(resolved)]

    def first(test):
        return next(glyph for glyph in ordered if test(glyph))

    return (
        first(lambda g: _closed(g) == 0 and not _has_dot(g)
              and len(g.junctions) >= 2 and inline_components(g) >= 1),
        first(lambda g: _closed(g) == 1 and not _has_dot(g)
              and len(g.junctions) >= 1),
        first(lambda g: _closed(g) == 2 and not _has_dot(g)
              and len(g.junctions) >= 1),
        first(lambda g: _has_detached_dot(g)
              and any(s.role != "tittle" for s in g.segments)
              and inline_components(g) >= 1),
    )


# --- registration ------------------------------------------------------------

def test_it_is_a_registered_showcase_renderer_declaring_only_topology():
    assert render_base.get("inline") is InlineRenderer
    assert "inline" in api.renderers()
    assert "inline" in api.renderers.showcase()
    info = api.renderers.describe("inline")
    assert info.tier == "showcase"
    assert info.relaxes == api.renderers.Relaxations(topology="declared")
    # the ink never leaves the grotesque body, so no reach is declared
    assert info.relaxes.ink_reach == 0.0


# --- the whole corpus under every shipped genome -----------------------------

@pytest.mark.parametrize("genome", api.shipped_genomes())
def test_the_whole_corpus_builds_under_every_shipped_genome(corpus, genome):
    result = api.build(corpus, api.load_genome(genome), renderer="inline",
                       seed=SEED)
    assert len(result.compiled) == len(corpus.characters)
    assert result.renderer_tier == "showcase"
    for name, drawing in result.rendered.items():
        assert drawing.closed_counters == _closed(result.resolved[name]) \
            + inline_components(result.resolved[name])


# --- determinism -------------------------------------------------------------

_SUBSET = ["a", "e", "g", "B", "M", "eight", "i", "percent"]

_PROBE = f"""
import hashlib
from phene_type import api
result = api.build(api.load_corpus(), api.load_genome({GENOME!r}),
                   renderer="inline", seed={SEED}, glyphs={_SUBSET!r})
print(hashlib.sha256(repr(sorted(result.outlines.items())).encode()).hexdigest())
"""


def _digest(result) -> str:
    return hashlib.sha256(
        repr(sorted(result.outlines.items())).encode()).hexdigest()


def test_two_builds_and_two_processes_agree(corpus, tmp_path):
    genome = api.load_genome(GENOME)
    first = api.build(corpus, genome, renderer="inline", seed=SEED,
                      glyphs=_SUBSET)
    second = api.build(corpus, genome, renderer="inline", seed=SEED,
                       glyphs=_SUBSET)
    assert first.outlines == second.outlines
    digests = []
    for hash_seed in ("1", "4242"):
        env = {**os.environ, "PYTHONHASHSEED": hash_seed,
               "PYTHONPATH": str(SRC)}
        run = subprocess.run([sys.executable, "-c", _PROBE], env=env,
                             capture_output=True, text=True, check=True,
                             cwd=tmp_path)
        digests.append(run.stdout.strip())
    assert digests == [_digest(first)] * 2


# --- identity blindness ------------------------------------------------------

def test_renaming_a_glyph_changes_nothing_drawn(resolved):
    """Every glyph of the corpus, every spelling renamed (tests/renaming.py):
    the same contours and the same declared number."""
    assert_identity_blind(InlineRenderer().render,
                          [resolved[name] for name in sorted(resolved)])


# --- the style ---------------------------------------------------------------

def _sea(contours, box, scale=0.5):
    """The background reaching the canvas border, on a fixed canvas."""
    xmin, ymin, xmax, ymax = box
    width = int((xmax - xmin) * scale) + 8
    height = int((ymax - ymin) * scale) + 8
    ink = rasterize_contours(contours, width=width, height=height, sx=scale,
                             sy=scale, tx=-xmin * scale + 4,
                             ty=-ymin * scale + 4) > 0.5
    labels, enclosed = enclosed_labels(~ink)
    return (~ink) & ~np.isin(labels, enclosed)


def _separate_lines(glyph) -> int:
    """How many separate white lines the glyph should carry, read from its
    skeleton graph by this test's own union-find, not the renderer's: every
    stroke but a dot carries a line, and strokes that meet at a junction
    share one."""
    strokes = [s.id for s in glyph.segments if s.role != "tittle"]
    parent = {stroke: stroke for stroke in strokes}

    def root(stroke):
        while parent[stroke] != stroke:
            stroke = parent[stroke]
        return stroke

    for junction in glyph.junctions:
        members = [m.segment for m in junction.members if m.segment in parent]
        for member in members[1:]:
            parent[root(member)] = root(members[0])
    return len({root(stroke) for stroke in strokes})


def _rings_with_nothing_between(glyph) -> bool:
    """Two or more closed loops and no junction: whether their lines touch
    is a fact of the drawing, not of the graph (docs/PLAN.md)."""
    loops = [s for s in glyph.segments if s.start is None]
    return len(loops) >= 2 and not glyph.junctions


def test_the_declared_number_is_the_skeleton_graph(resolved):
    """Every glyph but two rings with nothing between them declares its
    closed counters plus one per connected piece of its skeleton."""
    renderer = InlineRenderer()
    checked = 0
    for name in sorted(resolved):
        glyph = resolved[name]
        if _rings_with_nothing_between(glyph):
            continue
        assert renderer.render(glyph).closed_counters \
            == _closed(glyph) + _separate_lines(glyph), name
        checked += 1
    assert checked >= len(resolved) - 2


def test_the_raster_agrees_with_the_declared_number(structural_picks):
    renderer = InlineRenderer()
    for glyph in structural_picks:
        drawing = renderer.render(glyph)
        assert drawing.closed_counters > _closed(glyph)
        cleaned = hygiene.clean(drawing.contours, glyph=glyph,
                                closed_counters=drawing.closed_counters)
        assert hygiene.count_enclosed_regions(cleaned) \
            == drawing.closed_counters


def test_the_dot_carries_no_line(structural_picks):
    """A dot is shorter than its two end gaps: it is drawn solid, and the
    line count is the body's alone."""
    glyph = structural_picks[3]
    without_dot = dataclasses.replace(glyph, segments=tuple(
        s for s in glyph.segments if s.role != "tittle"))
    assert inline_components(glyph) == inline_components(without_dot)


def test_no_line_is_the_grotesque_letter_exactly(structural_picks):
    plain = InlineRenderer(inline_width=0.0)
    for glyph in structural_picks:
        drawing = plain.render(glyph)
        assert drawing.contours == grotesque.render(glyph).contours
        assert drawing.closed_counters == _closed(glyph)


def test_every_line_is_enclosed_in_ink(structural_picks):
    """Each white line is an enclosed background region and none reaches the
    outside: the outer background is the grotesque letter's own."""
    renderer = InlineRenderer()
    for glyph in structural_picks:
        lined = renderer.render(glyph).contours
        plain = grotesque.render(glyph).contours
        assert hygiene.count_enclosed_regions(lined) \
            - hygiene.count_enclosed_regions(plain) == inline_components(glyph)
        points = [p for contour in plain for cubic in contour for p in cubic]
        box = (min(p[0] for p in points), min(p[1] for p in points),
               max(p[0] for p in points), max(p[1] for p in points))
        grown = np.count_nonzero(_sea(lined, box) & ~_sea(plain, box))
        assert grown <= 4          # antialiasing at the rim, not a line


def test_a_wrong_declared_number_fails_the_build(corpus, structural_picks):
    glyph = structural_picks[1]

    class Miscounted(render_base.Renderer):
        tier = "showcase"
        relaxes = api.renderers.Relaxations(topology="declared")

        def render(self, glyph):
            drawing = InlineRenderer().render(glyph)
            return dataclasses.replace(
                drawing, closed_counters=drawing.closed_counters + 1)

    with pytest.raises(PheneTypeError, match="closed counter"):
        api.build(corpus, api.load_genome(GENOME), renderer=Miscounted(),
                  seed=SEED, glyphs=[glyph.name])


def test_options_come_from_the_constructor_and_the_genome(structural_picks):
    glyph = structural_picks[1]
    wide = InlineRenderer(inline_width=0.3).render(glyph)
    params = dataclasses.replace(glyph, style=dataclasses.replace(
        glyph.style, renderer_params={"inline_width": 0.3}))
    assert InlineRenderer().render(params).contours == wide.contours
    assert wide.contours != InlineRenderer().render(glyph).contours
    with pytest.raises(ValueError, match="inline_width"):
        InlineRenderer(inline_width=1.0).render(glyph)


# --- robustness: the line cut as one clean shape -------------------------------

def _contrast(value):
    return api.load_genome("demo-contrast").with_params(
        {"axes.contrast": value})


def test_two_touching_rings_keep_the_ink_inside_each_line(corpus, resolved):
    """Two closed rings with no junction between them (chosen by structure)
    each carry a ring of white line with a ring of ink inside it.  At
    demo-contrast with ``axes.contrast`` 0.4 the four overlapping halves of
    the two lines once went to the boolean as they were, and it returned the
    lower ring's inner ink as paper and its counter as ink: 2 enclosed
    regions against 3 declared."""
    name = next(n for n in sorted(resolved)
                if _closed(resolved[n]) == 2 and not resolved[n].junctions)
    result = api.build(corpus, _contrast(0.4), renderer="inline", seed=SEED,
                       glyphs=[name])
    drawing = result.rendered[name]
    assert drawing.closed_counters == 3
    assert hygiene.count_enclosed_regions(drawing.contours) == 3
    # every counter is still a hole: as many clockwise contours as the
    # body's counters plus one per line
    holes = [c for c in result.outlines[name] if _signed(c) < 0]
    assert len(holes) == 3


def _signed(contour) -> float:
    points = [cubic[0] for cubic in contour]
    return 0.5 * sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1)
                     in zip(points, points[1:] + points[:1]))


@pytest.mark.parametrize("contrast", [0.2, 0.4, 0.6, 1.0])
def test_the_whole_corpus_builds_across_contrast(corpus, contrast):
    result = api.build(corpus, _contrast(contrast), renderer="inline",
                       seed=SEED)
    assert len(result.compiled) == len(corpus.characters)


# --- the gates and the command line ------------------------------------------

def test_evaluate_refuses_and_the_cli_builds(corpus, tmp_path):
    result = api.build(corpus, api.load_genome(GENOME), renderer="inline",
                       seed=SEED, glyphs=["o"])
    with pytest.raises(PheneTypeError, match="showcase"):
        api.evaluate(result)
    from phene_type.cli import main

    out = tmp_path / "inline.otf"
    assert main(["build", "--genome", GENOME, "--renderer", "inline",
                 "--seed", str(SEED), "--out", str(out),
                 "--no-specimens"]) == 0
    assert out.exists()
