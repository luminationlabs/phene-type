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
    assert len(result.compiled) == 101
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

def _renamed(glyph):
    """The same skeleton with its name, codepoint, segment ids and node ids
    spelt differently, every cross-reference kept in step."""
    seg = {s.id: f"x{s.order}" for s in glyph.segments}
    nodes = sorted({n for s in glyph.segments for n in (s.start, s.end)
                    if n is not None} | {j.id for j in glyph.junctions}
                   | {t.id for t in glyph.terminals})
    node = {n: f"n{i}" for i, n in enumerate(nodes)}
    return dataclasses.replace(
        glyph, name="renamed", codepoint=None,
        segments=tuple(dataclasses.replace(
            s, id=seg[s.id], parent_edge=f"edge{s.order}",
            start=node.get(s.start), end=node.get(s.end))
            for s in glyph.segments),
        junctions=tuple(dataclasses.replace(
            j, id=node[j.id], members=tuple(
                dataclasses.replace(m, segment=seg[m.segment])
                for m in j.members)) for j in glyph.junctions),
        terminals=tuple(dataclasses.replace(
            t, id=node[t.id], segment=seg[t.segment])
            for t in glyph.terminals),
        counters=tuple(dataclasses.replace(
            c, boundary=tuple(dataclasses.replace(b, segment=seg[b.segment])
                              for b in c.boundary))
            for c in glyph.counters))


def test_renaming_a_glyph_changes_nothing_drawn(structural_picks):
    renderer = InlineRenderer()
    for glyph in structural_picks:
        a, b = renderer.render(glyph), renderer.render(_renamed(glyph))
        assert a.contours == b.contours
        assert a.closed_counters == b.closed_counters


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


def test_the_declared_number_is_structure_and_the_raster_agrees(
        structural_picks):
    renderer = InlineRenderer()
    for glyph in structural_picks:
        drawing = renderer.render(glyph)
        lines = inline_components(glyph)
        assert lines >= 1
        assert drawing.closed_counters == _closed(glyph) + lines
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
