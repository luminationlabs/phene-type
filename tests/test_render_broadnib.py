"""The ``broadnib`` showcase renderer (``docs/RENDERERS.md`` §11).

The rule under test: the ink is a rectangular pen swept along the skeleton,
so a stroke's thickness is a function of its direction and the pen alone --
``nib_width·|sin(theta - nib_angle)| + nib_thickness·|cos(theta - nib_angle)|``
across a straight stroke at angle ``theta`` -- and not of the genome's weight
model.  Corpus-wide builds use seed 7.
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
from phene_type.model.frames import Frame
from phene_type.model.resolved import ResolvedGlyph, Segment, StyleSlice
from phene_type.render import frame as render_frame
from phene_type.render.broadnib import (
    NIB_ANGLE, NIB_THICKNESS_STEMS, NIB_WIDTH_STEMS, BroadNibRenderer, render,
)

TESTS = Path(__file__).resolve().parent
SRC = TESTS.parent / "src"
SEED = 7

#: How far the ink reaches past the un-grown frame box (frame and
#: centrelines), in stems, measured over every shipped genome at seed 7: the
#: pen's own reach |n| + |m| in x, about 0.567 stems.  One stem is allowed
#: without a declaration, so nothing is declared.
MEASURED_REACH_STEMS = 0.6


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


def _outline_digest(outlines) -> str:
    digest = hashlib.sha256()
    for name in sorted(outlines):
        digest.update(name.encode())
        digest.update(repr(outlines[name]).encode())
    return digest.hexdigest()


# --- registration ----------------------------------------------------------

def test_registered_as_a_showcase_renderer_relaxing_nothing():
    assert "broadnib" in api.renderers()
    assert "broadnib" in api.renderers.showcase()
    info = api.renderers.describe("broadnib")
    assert info.tier == "showcase"
    assert info.relaxes == api.renderers.Relaxations()
    assert info.relaxes.ink_reach == 0.0
    assert info.relaxes.topology == "preserved"


# --- the whole corpus under every shipped genome ---------------------------

@pytest.mark.parametrize("genome_name", api.shipped_genomes())
def test_every_shipped_genome_builds_the_whole_corpus(corpus, genome_name):
    result = api.build(corpus, api.load_genome(genome_name),
                       renderer="broadnib", seed=SEED)
    assert len(result.compiled) == 101
    assert result.renderer_tier == "showcase"
    worst = 0.0
    for name, glyph in result.resolved.items():
        outline = result.outlines.get(name)
        if not outline or not glyph.segments:
            continue
        over = render_frame.ink_overflow(outline, glyph)
        worst = max(worst, max(over.values()) / glyph.style.stem_width)
    assert worst <= MEASURED_REACH_STEMS


# --- determinism -----------------------------------------------------------

_PROBE = """
import hashlib
from phene_type import api
r = api.build(api.load_corpus(), api.load_genome("neutral-grotesque"),
              renderer="broadnib", seed=7)
d = hashlib.sha256()
for name in sorted(r.outlines):
    d.update(name.encode())
    d.update(repr(r.outlines[name]).encode())
print(d.hexdigest())
"""


def test_two_builds_and_another_hash_seed_agree(corpus):
    genome = api.load_genome("neutral-grotesque")
    first = api.build(corpus, genome, renderer="broadnib", seed=SEED)
    second = api.build(corpus, genome, renderer="broadnib", seed=SEED)
    assert first.outlines == second.outlines
    env = {**os.environ, "PYTHONHASHSEED": "4242", "PYTHONPATH": str(SRC)}
    run = subprocess.run([sys.executable, "-c", _PROBE], env=env,
                         capture_output=True, text=True, check=True,
                         cwd=TESTS.parent)
    assert run.stdout.strip() == _outline_digest(first.outlines)


# --- identity blindness ----------------------------------------------------

def _renamed(glyph: ResolvedGlyph) -> ResolvedGlyph:
    """The same drawing under another name, codepoint and segment ids."""
    new_id = {s.id: f"renamed.edge{s.order}" for s in glyph.segments}
    return dataclasses.replace(
        glyph, name="renamed", codepoint=None,
        segments=tuple(dataclasses.replace(s, id=new_id[s.id],
                                           parent_edge=f"edge{s.order}")
                       for s in glyph.segments),
        terminals=tuple(dataclasses.replace(t, segment=new_id.get(
            t.segment, t.segment)) for t in glyph.terminals),
        junctions=tuple(dataclasses.replace(j, members=tuple(
            dataclasses.replace(m, segment=new_id.get(m.segment, m.segment))
            for m in j.members)) for j in glyph.junctions))


def test_renaming_a_glyph_changes_nothing_drawn(corpus):
    glyphs = api.resolve(corpus, api.load_genome("neutral-grotesque"),
                         seed=SEED).glyphs
    for name in ("a", "g", "B", "eight", "dollar", "i", "M"):
        glyph = glyphs[name]
        assert render(_renamed(glyph)).contours == render(glyph).contours, name


# --- the pen ---------------------------------------------------------------

def _segment(order: int, start, end) -> Segment:
    (x0, y0), (x3, y3) = start, end
    cubic = ((x0, y0), (x0 + (x3 - x0) / 3, y0 + (y3 - y0) / 3),
             (x0 + 2 * (x3 - x0) / 3, y0 + 2 * (y3 - y0) / 3), (x3, y3))
    return Segment(id=f"x.e{order}", parent_edge=f"e{order}", role="stem",
                   form="line", centerline=(cubic,), start=f"a{order}",
                   end=f"b{order}", style={}, order=order)


#: Three straight strokes far apart: a vertical stem, a horizontal bar and a
#: 60-degree diagonal, each with its mid point and direction.
STROKES = (
    ((100.0, 0.0), (100.0, 600.0)),
    ((300.0, 300.0), (800.0, 300.0)),
    ((1000.0, 0.0), (1000.0 + 600.0 * math.cos(math.radians(60)),
                     600.0 * math.sin(math.radians(60)))),
)


def _synthetic(contrast: float = 0.0) -> ResolvedGlyph:
    frame = Frame(upm=1000, baseline=0.0, x_height=500.0, cap_height=700.0,
                  ascender=700.0, descender=-200.0, overshoot=10.0,
                  body_left=0.0, body_right=1400.0)
    style = StyleSlice(stem_width=80.0, contrast=contrast, params={},
                       counters={}, renderer_params={})
    return ResolvedGlyph(
        name="x", codepoint=None, frame=frame,
        segments=tuple(_segment(i, a, b) for i, (a, b) in enumerate(STROKES)),
        junctions=(), terminals=(), counters=(), style=style)


def _thickness(contours, start, end) -> float:
    """Extent of ink on the line through the stroke's middle, across it."""
    mid = (0.5 * (start[0] + end[0]), 0.5 * (start[1] + end[1]))
    length = math.dist(start, end)
    d = ((end[0] - start[0]) / length, (end[1] - start[1]) / length)
    normal = (-d[1], d[0])
    hits: list[float] = []
    for contour in contours:
        for cubic in contour:              # every piece is straight here
            p, q = cubic[0], cubic[3]
            e = (q[0] - p[0], q[1] - p[1])
            det = e[0] * normal[1] - e[1] * normal[0]
            if abs(det) < 1e-12:
                continue
            w = (mid[0] - p[0], mid[1] - p[1])
            u = (w[0] * normal[1] - w[1] * normal[0]) / det
            s = (w[0] * e[1] - w[1] * e[0]) / det
            if -1e-9 <= u <= 1 + 1e-9 and abs(s) < 150.0:
                hits.append(s)
    return max(hits) - min(hits)


def _expected(width: float, thickness: float, angle: float, theta: float
              ) -> float:
    gap = math.radians(theta - angle)
    return width * abs(math.sin(gap)) + thickness * abs(math.cos(gap))


@pytest.mark.parametrize("angle", (NIB_ANGLE, 0.0, 45.0, 90.0, -20.0))
def test_stroke_thickness_is_the_pen_across_the_stroke(angle):
    """Within 0.01 font units of the formula, on all three strokes."""
    width, thickness = 100.0, 8.0
    contours = render(_synthetic(), nib_width=width, nib_thickness=thickness,
                      nib_angle=angle).contours
    for (start, end), theta in zip(STROKES, (90.0, 0.0, 60.0)):
        measured = _thickness(contours, start, end)
        assert measured == pytest.approx(
            _expected(width, thickness, angle, theta), abs=0.01), (angle, theta)


def test_turning_the_pen_changes_which_strokes_are_thick():
    def stem_and_bar(angle):
        contours = render(_synthetic(), nib_width=100.0, nib_thickness=8.0,
                          nib_angle=angle).contours
        return (_thickness(contours, *STROKES[0]),
                _thickness(contours, *STROKES[1]))

    stem, bar = stem_and_bar(0.0)            # pen flat: stems thick
    assert stem > 10 * bar
    stem, bar = stem_and_bar(90.0)           # pen upright: bars thick
    assert bar > 10 * stem


def test_the_defaults_scale_from_the_stem_and_genome_params_are_read():
    glyph = _synthetic()
    contours = render(glyph).contours
    stem = glyph.style.stem_width
    assert _thickness(contours, *STROKES[0]) == pytest.approx(_expected(
        NIB_WIDTH_STEMS * stem, NIB_THICKNESS_STEMS * stem, NIB_ANGLE, 90.0),
        abs=0.01)
    params = {"nib_width": 60.0, "nib_thickness": 4.0, "nib_angle": 0.0}
    tuned = dataclasses.replace(glyph, style=dataclasses.replace(
        glyph.style, renderer_params=params))
    assert _thickness(render(tuned).contours, *STROKES[0]) == pytest.approx(
        60.0, abs=0.01)
    # a constructor keyword wins over the genome
    engine = BroadNibRenderer(nib_angle=90.0)
    assert _thickness(engine.render(tuned).contours, *STROKES[0]) \
        == pytest.approx(4.0, abs=0.01)


def test_contrast_is_not_read():
    glyph = _synthetic()
    assert render(glyph).contours == render(_synthetic(contrast=0.9)).contours


def test_two_contrast_values_draw_the_same_glyph(corpus):
    """Through the whole build: a glyph whose skeleton contrast does not move
    is drawn identically, while the weight-law renderer draws it differently.
    """
    genome = api.load_genome("neutral-grotesque")
    low, high = (genome.with_params({"weights.contrast": v})
                 for v in (0.3, 0.95))
    name = "t"
    skeletons = [api.resolve(corpus, g, seed=SEED, glyphs=[name]).glyphs[name]
                 for g in (low, high)]
    assert [s.centerline for s in skeletons[0].segments] \
        == [s.centerline for s in skeletons[1].segments]
    assert skeletons[0].style.contrast != skeletons[1].style.contrast

    def drawn(g, renderer):
        return api.build(corpus, g, renderer=renderer, seed=SEED,
                         glyphs=[name]).outlines[name]

    assert drawn(low, "grotesque") != drawn(high, "grotesque")
    assert drawn(low, "broadnib") == drawn(high, "broadnib")


def test_a_bad_option_is_refused():
    with pytest.raises(ValueError, match="nib_width"):
        render(_synthetic(), nib_width=0.0)
    with pytest.raises(ValueError, match="nib_thickness"):
        render(_synthetic(), nib_thickness=-1.0)


# --- not scored; built from the command line -------------------------------

def test_evaluate_refuses_and_the_command_line_builds(corpus, tmp_path, capsys):
    from phene_type import cli

    result = api.build(corpus, api.load_genome("neutral-grotesque"),
                       renderer="broadnib", seed=SEED, glyphs=["n"])
    with pytest.raises(api.PheneTypeError, match="showcase renderer"):
        api.evaluate(result)
    out = tmp_path / "broadnib.otf"
    assert cli.main(["build", "--renderer", "broadnib", "--out", str(out),
                     "--no-specimens", "--seed", "7"]) == 0
    capsys.readouterr()
    assert out.stat().st_size > 0
