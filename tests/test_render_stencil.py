"""The stencil showcase renderer (``render/stencil.py``).

The rule under test: the drawing is the grotesque letter with every closed
counter cut open by bridges, so it encloses nothing -- zero closed counters on
every glyph, stated under ``topology="declared"`` and verified by hygiene's
raster count -- while a glyph with no closed counter is grotesque's outline
unchanged, the cuts take little ink, and the options do what they say.
"""

from __future__ import annotations

import dataclasses
import hashlib
import os
import pickle
import subprocess
import sys
from pathlib import Path

import pytest

from phene_type import api, hygiene
from phene_type.evaluate.raster import flatten_contours
from phene_type.render.grotesque import GrotesqueRenderer
from phene_type.render.stencil import StencilRenderer

SRC = Path(__file__).resolve().parent.parent / "src"
SEED = 7
#: The most of grotesque's ink a stencil glyph may lose to its bridges, as a
#: fraction.  Measured: 7.9 % at the most (the humanist four), every shipped
#: genome at seed 7, default options.
MAX_REMOVED = 0.10
#: The smallest piece of ink a bridge may leave, in square stems.  Measured:
#: 3.3 at the least (the dollar's bar ends), every shipped genome at seed 7.
MIN_PIECE_STEMS2 = 1.0


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


@pytest.fixture(scope="module")
def resolved(corpus):
    genome = api.load_genome("neutral-grotesque")
    return api.resolve(corpus, genome, seed=SEED).glyphs


def _closed(glyph) -> int:
    return sum(1 for counter in glyph.counters if counter.type == "closed")


def _polygon_area(polygon) -> float:
    xs, ys = polygon[:, 0], polygon[:, 1]
    return 0.5 * float((xs * ys[list(range(1, len(ys))) + [0]]).sum()
                       - (ys * xs[list(range(1, len(xs))) + [0]]).sum())


def _ink(contours) -> float:
    """Net ink area: outers count, holes subtract (hygiene's directions)."""
    return sum(_polygon_area(p) for p in flatten_contours(contours,
                                                          flatness=0.1))


def _pieces(contours) -> list[float]:
    return [a for a in (_polygon_area(p) for p in flatten_contours(
        contours, flatness=0.1)) if a > 0]


# --- registration -----------------------------------------------------------

def test_registered_as_a_showcase_declaring_only_its_topology():
    assert "stencil" in api.renderers()
    assert "stencil" in api.renderers.showcase()
    info = api.renderers.describe("stencil")
    assert info.tier == "showcase"
    assert info.relaxes == api.renderers.Relaxations(topology="declared")
    assert info.relaxes.ink_reach == 0.0


def test_options_are_validated():
    with pytest.raises(ValueError, match="bridges"):
        StencilRenderer(bridges="sideways")
    with pytest.raises(ValueError, match="bridge"):
        StencilRenderer(bridge=0)


# --- the whole corpus under every shipped genome ------------------------------

@pytest.mark.parametrize("genome_name", api.shipped_genomes())
def test_every_genome_builds_and_nothing_is_enclosed(corpus, genome_name):
    """The build passes every check, no glyph encloses a region, each one
    with a closed counter in its description was opened, and one without is
    grotesque's outline exactly."""
    genome = api.load_genome(genome_name)
    result = api.build(corpus, genome, renderer="stencil", seed=SEED)
    assert result.renderer_tier == "showcase"
    assert len(result.outlines) == len(result.resolved)
    grotesque = GrotesqueRenderer()
    declared = {1: 0, 2: 0}
    for name, glyph in result.resolved.items():
        drawn = result.rendered[name]
        assert drawn.closed_counters == 0
        assert hygiene.count_enclosed_regions(result.outlines[name]) == 0, name
        closed = _closed(glyph)
        if closed in declared:
            declared[closed] += 1
        body = grotesque.render(glyph)
        if closed == 0:
            assert drawn.contours == body.contours, name
            continue
        removed = 1.0 - _ink(drawn.contours) / _ink(body.contours)
        assert 0.0 < removed < MAX_REMOVED, (name, removed)
        stem2 = float(glyph.style.stem_width) ** 2
        assert min(_pieces(drawn.contours)) >= MIN_PIECE_STEMS2 * stem2, name
    # the corpus has one- and two-counter glyphs, and every one was opened
    assert declared[1] >= 1 and declared[2] >= 1


# --- determinism and identity -------------------------------------------------

def _digest(outlines) -> str:
    return hashlib.sha256(pickle.dumps(sorted(outlines.items()))).hexdigest()


GLYPHS = ["A", "B", "e", "o", "eight", "dollar"]

_PROBE = """
import hashlib, pickle
from phene_type import api
result = api.build(api.load_corpus(), api.load_genome("neutral-grotesque"),
                   renderer="stencil", seed=7, glyphs={glyphs!r})
print(hashlib.sha256(pickle.dumps(sorted(result.outlines.items()))).hexdigest())
"""


def test_deterministic_in_process_and_across_hash_seeds(corpus, tmp_path):
    genome = api.load_genome("neutral-grotesque")
    first = api.build(corpus, genome, renderer="stencil", seed=SEED,
                      glyphs=GLYPHS)
    second = api.build(corpus, genome, renderer="stencil", seed=SEED,
                       glyphs=GLYPHS)
    assert first.outlines == second.outlines
    env = {**os.environ, "PYTHONHASHSEED": "31337", "PYTHONPATH": str(SRC)}
    run = subprocess.run(
        [sys.executable, "-c", _PROBE.format(glyphs=GLYPHS)], env=env,
        capture_output=True, text=True, check=True, cwd=tmp_path)
    assert run.stdout.strip() == _digest(first.outlines)


def _anonymised(glyph):
    """The same glyph under another name, codepoint, segment ids and edge
    names -- renamed consistently, so the pieces of one edge stay one edge."""
    rename = {segment.id: f"s{index}" for index, segment
              in enumerate(glyph.segments)}
    edges: dict[str, str] = {}
    for segment in glyph.segments:
        edges.setdefault(segment.parent_edge, f"edge{len(edges)}")
    segments = tuple(dataclasses.replace(segment, id=rename[segment.id],
                                         parent_edge=edges[segment.parent_edge])
                     for segment in glyph.segments)
    junctions = tuple(dataclasses.replace(
        junction, members=tuple(dataclasses.replace(
            member, segment=rename[member.segment])
            for member in junction.members)) for junction in glyph.junctions)
    terminals = tuple(dataclasses.replace(terminal,
                                          segment=rename[terminal.segment])
                      for terminal in glyph.terminals)
    counters = tuple(dataclasses.replace(counter, boundary=tuple(
        dataclasses.replace(span, segment=rename[span.segment])
        for span in counter.boundary)) for counter in glyph.counters)
    return dataclasses.replace(glyph, name="anon", codepoint=None,
                               segments=segments, junctions=junctions,
                               terminals=terminals, counters=counters)


@pytest.mark.parametrize("name", GLYPHS)
def test_blind_to_the_glyph_s_identity(resolved, name):
    renderer = StencilRenderer()
    glyph = resolved[name]
    assert renderer.render(_anonymised(glyph)).contours \
        == renderer.render(glyph).contours


# --- the style: what the bridges do -------------------------------------------

def _gap_widths(contours, y: float) -> list[float]:
    """Widths of the gaps between ink on the horizontal line ``y``."""
    xs: list[float] = []
    for polygon in flatten_contours(contours, flatness=0.05):
        px, py = polygon[:, 0], polygon[:, 1]
        for i in range(len(px)):
            j = (i + 1) % len(px)
            if (py[i] > y) != (py[j] > y):
                xs.append(px[i] + (y - py[i]) * (px[j] - px[i])
                          / (py[j] - py[i]))
    xs.sort()
    return [b - a for a, b in zip(xs[1::2], xs[2::2])]


@pytest.mark.parametrize("bridge", [0.3, 0.45, 0.6])
def test_bridge_sets_the_slot_width_in_stems(resolved, bridge):
    """Read across the o's top wall: the one gap in the ink is the slot, and
    it is ``bridge`` stems wide."""
    glyph = resolved["o"]
    stem = float(glyph.style.stem_width)
    body = GrotesqueRenderer().render(glyph).contours
    top = max(point[1] for contour in body for cubic in contour
              for point in cubic)
    drawn = StencilRenderer(bridge=bridge).render(glyph).contours
    gaps = _gap_widths(drawn, top - 0.3 * stem)
    assert len(gaps) == 1
    assert gaps[0] == pytest.approx(bridge * stem, abs=0.5)


def test_renderer_params_set_the_options(resolved):
    glyph = resolved["o"]
    style = dataclasses.replace(glyph.style,
                                renderer_params={"bridge": 0.6,
                                                 "bridges": "top"})
    given = dataclasses.replace(glyph, style=style)
    assert StencilRenderer().render(given).contours \
        == StencilRenderer(bridge=0.6, bridges="top").render(glyph).contours


@pytest.mark.parametrize("bridges", ["top", "bottom"])
def test_one_wall_per_counter_still_opens_every_counter(resolved, bridges):
    """With one wall cut, each glyph keeps one piece per counter fewer cut:
    nothing is enclosed, and an o is one piece (one slot) not two."""
    renderer = StencilRenderer(bridges=bridges)
    for name, glyph in resolved.items():
        if _closed(glyph) == 0:
            continue
        drawn = renderer.render(glyph)
        cleaned = hygiene.clean(drawn.contours, glyph=glyph,
                                closed_counters=0, name=name)
        assert hygiene.count_enclosed_regions(cleaned) == 0, name
    assert len(_pieces(renderer.render(resolved["o"]).contours)) == 1
    assert len(_pieces(StencilRenderer().render(resolved["o"]).contours)) == 2


def test_a_shared_wall_is_cut_once_and_never_on_a_junction(resolved):
    """The eight's waist is shared by its two counters and cut once: three
    slots (top, waist, foot), not four, splitting it into a left and a right
    half.  A's apex is a junction, so it is left whole and the bar cut alone
    opens the counter."""
    eight = StencilRenderer().render(resolved["eight"]).contours
    body = GrotesqueRenderer().render(resolved["eight"]).contours
    assert len(_pieces(eight)) == 2           # split left from right
    removed = _ink(body) - _ink(eight)
    o_removed = (_ink(GrotesqueRenderer().render(resolved["o"]).contours)
                 - _ink(StencilRenderer().render(resolved["o"]).contours))
    assert removed < 2.0 * o_removed          # three slots, not four
    # A: the apex is a junction and the bar cut alone opens the counter
    a_cut = StencilRenderer().render(resolved["A"]).contours
    a_top = max(point[1] for contour in a_cut for cubic in contour
                for point in cubic)
    a_body = GrotesqueRenderer().render(resolved["A"]).contours
    assert a_top == max(point[1] for contour in a_body for cubic in contour
                        for point in cubic)
    assert len(_gap_widths(a_cut, a_top - 0.5 * resolved["A"].style.stem_width
                           )) == 0


def test_stating_the_wrong_number_fails_the_build(corpus):
    """The count is checked, not trusted: a subclass that states the
    description's closed counters for its opened drawing is refused."""

    class Wrong(StencilRenderer):
        name = ""

        def render(self, glyph):
            drawn = super().render(glyph)
            return dataclasses.replace(drawn, closed_counters=_closed(glyph))

    genome = api.load_genome("neutral-grotesque")
    with pytest.raises(hygiene.HygieneError, match="encloses 0 region"):
        api.build(corpus, genome, renderer=Wrong(), seed=SEED, glyphs=["o"])


# --- the public surface -------------------------------------------------------

def test_evaluate_refuses_a_stencil_build(corpus):
    result = api.build(corpus, api.load_genome("neutral-grotesque"),
                       renderer="stencil", seed=SEED, glyphs=["o"])
    with pytest.raises(api.PheneTypeError, match="showcase renderer"):
        api.evaluate(result)


def test_the_cli_builds_with_the_stencil_renderer(tmp_path, capsys):
    from phene_type import cli

    out = tmp_path / "stencil.otf"
    assert cli.main(["build", "--renderer", "stencil", "--out", str(out),
                     "--no-specimens", "--seed", "7"]) == 0
    assert out.stat().st_size > 0
