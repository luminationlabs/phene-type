"""Deterministic noise for renderers (``render/noise.py``).

The rule under test: a renderer's noise is a function of the glyph's resolved
centrelines and of nothing else -- not its name, its segment ids, the process
it runs in, or a last-ulp wobble in a coordinate -- and it is smooth and
bounded.
"""

from __future__ import annotations

import dataclasses
import math
import os
import subprocess
import sys
from pathlib import Path

import pytest

from phene_type import api
from phene_type.model.frames import Frame
from phene_type.model.resolved import ResolvedGlyph, Segment, StyleSlice
from phene_type.render.noise import geometry_seed, value_noise, value_noise_2d

TESTS = Path(__file__).resolve().parent
SRC = TESTS.parent / "src"


def _segment(order: int, centerline, name: str = "x") -> Segment:
    return Segment(id=f"{name}.e{order}", parent_edge=f"e{order}", role="stem",
                   form="line", centerline=centerline, start="a", end="b",
                   style={}, order=order)


def _glyph(segments, name: str = "x") -> ResolvedGlyph:
    frame = Frame(upm=1000, baseline=0.0, x_height=500.0, cap_height=700.0,
                  ascender=700.0, descender=-200.0, overshoot=10.0,
                  body_left=0.0, body_right=400.0)
    style = StyleSlice(stem_width=80.0, contrast=0.0, params={}, counters={},
                       renderer_params={})
    return ResolvedGlyph(name=name, codepoint=None, frame=frame,
                         segments=tuple(segments), junctions=(), terminals=(),
                         counters=(), style=style)


#: A synthetic two-segment glyph whose seed is pinned below.  It is built by
#: hand so the golden value does not move when the corpus is re-tuned.
STEM = (((40.0, 0.0), (40.0, 166.25), (40.0, 333.5), (40.0, 500.0)),)
ARCH = (((40.0, 400.0), (120.0, 520.0), (360.0, 520.0), (360.0, 380.0)),
        ((360.0, 380.0), (360.0, 250.0), (360.0, 120.0), (360.0, 0.0)))
SYNTHETIC = _glyph([_segment(0, STEM), _segment(1, ARCH)])


@pytest.fixture(scope="module")
def n_and_h():
    corpus = api.load_corpus()
    genome = api.load_genome("neutral-grotesque")
    glyphs = api.resolve(corpus, genome, seed=7, glyphs=["n", "h"]).glyphs
    return glyphs["n"], glyphs["h"]


# --- golden values ---------------------------------------------------------

GOLDEN_SEED = 9907208694099900641
GOLDEN_SEED_SALT_3 = 15985362750414803896
#: value_noise(12345, 2, 0.37), value_noise(12345, 2, 7.0)
GOLDEN_1D = (0.40380792450665953, 0.17142358572701033)
#: value_noise_2d(12345, 1, 0.25, -3.5)
GOLDEN_2D = -0.4334853449504283


def test_golden_values():
    """Pinned numbers: a change to the hash input or the blend fails here."""
    assert geometry_seed(SYNTHETIC) == GOLDEN_SEED
    assert geometry_seed(SYNTHETIC, salt=3) == GOLDEN_SEED_SALT_3
    assert (value_noise(12345, 2, 0.37), value_noise(12345, 2, 7.0)) \
        == pytest.approx(GOLDEN_1D, abs=1e-15)
    assert value_noise_2d(12345, 1, 0.25, -3.5) \
        == pytest.approx(GOLDEN_2D, abs=1e-15)


def test_the_seed_is_64_bits_and_salt_changes_it():
    seeds = {geometry_seed(SYNTHETIC, salt=s) for s in range(32)}
    assert len(seeds) == 32
    assert all(0 <= s < 2 ** 64 for s in seeds)


# --- determinism across processes -----------------------------------------

_PROBE = """
from test_render_noise import SYNTHETIC
from phene_type.render.noise import geometry_seed, value_noise, value_noise_2d
print(geometry_seed(SYNTHETIC), repr(value_noise(99, 4, 3.3)),
      repr(value_noise_2d(99, 4, 1.7, -2.2)))
"""


def test_identical_across_processes_with_different_hash_seeds(tmp_path):
    """No builtin ``hash()`` reaches a number: two hash seeds, one answer."""
    outputs = []
    for hash_seed in ("1", "4242"):
        env = {**os.environ, "PYTHONHASHSEED": hash_seed,
               "PYTHONPATH": os.pathsep.join([str(SRC), str(TESTS)])}
        run = subprocess.run([sys.executable, "-c", _PROBE], env=env,
                             capture_output=True, text=True, check=True,
                             cwd=tmp_path)
        outputs.append(run.stdout)
    assert outputs[0] == outputs[1]
    expected = (f"{geometry_seed(SYNTHETIC)} {value_noise(99, 4, 3.3)!r} "
                f"{value_noise_2d(99, 4, 1.7, -2.2)!r}\n")
    assert outputs[0] == expected


# --- range and continuity --------------------------------------------------

def test_one_dimensional_noise_is_bounded_and_continuous():
    samples = [value_noise(7, 0, i / 100) for i in range(-2000, 2000)]
    assert all(-1.0 <= v <= 1.0 for v in samples)
    assert max(samples) - min(samples) > 0.5          # it is not flat
    # Lipschitz: the quintic's slope is at most 15/8 times a lattice step of
    # at most 2, so a step of 0.01 moves the value by at most 0.0375.
    steps = [abs(b - a) for a, b in zip(samples, samples[1:])]
    assert max(steps) <= 2 * 15 / 8 * 0.01 + 1e-12


def test_one_dimensional_noise_meets_itself_at_every_lattice_point():
    for i in range(-5, 6):
        below = value_noise(7, 0, i - 1e-12)
        at = value_noise(7, 0, float(i))
        assert below == pytest.approx(at, abs=1e-9)


def test_two_dimensional_noise_is_bounded_and_continuous():
    grid = [[value_noise_2d(7, 0, x / 20, y / 20) for x in range(-60, 60)]
            for y in range(-60, 60)]
    flat = [v for row in grid for v in row]
    assert all(-1.0 <= v <= 1.0 for v in flat)
    assert max(flat) - min(flat) > 0.5
    bound = 2 * 2 * 15 / 8 * (1 / 20) + 1e-12      # both axes
    for row in grid:
        assert max(abs(b - a) for a, b in zip(row, row[1:])) <= bound
    for upper, lower in zip(grid, grid[1:]):
        assert max(abs(b - a) for a, b in zip(upper, lower)) <= bound
    for i in range(-3, 4):
        assert value_noise_2d(7, 0, i - 1e-12, 0.5) \
            == pytest.approx(value_noise_2d(7, 0, float(i), 0.5), abs=1e-9)


def test_channels_are_independent_streams():
    a = [value_noise(7, 0, i + 0.5) for i in range(50)]
    b = [value_noise(7, 1, i + 0.5) for i in range(50)]
    assert a != b
    assert value_noise(7, 0, 0.5) != value_noise_2d(7, 0, 0.5, 0.0)


@pytest.mark.parametrize("call", [
    lambda: value_noise(1, 0, 1e300),
    lambda: value_noise(1, 2 ** 130, 0.5),
    lambda: value_noise_2d(2 ** 200, 0, 0.5, 0.5),
    lambda: geometry_seed(SYNTHETIC, salt=-(2 ** 130)),
], ids=["huge t", "huge channel", "huge seed", "huge salt"])
def test_an_input_too_large_to_hash_is_a_value_error(call):
    with pytest.raises(ValueError, match="does not fit"):
        call()


@pytest.mark.parametrize("call", [
    lambda: value_noise(True, 0, 0.5),
    lambda: value_noise(1, False, 0.5),
    lambda: value_noise_2d(1, True, 0.5, 0.5),
    lambda: geometry_seed(SYNTHETIC, salt=True),
], ids=["seed", "channel", "2-D channel", "salt"])
def test_a_bool_is_not_a_seed_a_channel_or_a_salt(call):
    with pytest.raises(TypeError, match="not a bool"):
        call()


def test_non_finite_input_is_refused():
    with pytest.raises(ValueError):
        value_noise(1, 0, math.nan)
    with pytest.raises(ValueError):
        value_noise_2d(1, 0, 0.0, math.inf)
    broken = _glyph([_segment(0, (((0.0, 0.0), (0.0, math.nan),
                                    (0.0, 1.0), (0.0, 2.0)),))])
    with pytest.raises(ValueError):
        geometry_seed(broken)


# --- identity neutrality ---------------------------------------------------

def test_n_and_h_get_different_seeds(n_and_h):
    n, h = n_and_h
    assert geometry_seed(n) != geometry_seed(h)


def test_renaming_a_glyph_and_its_segments_leaves_the_seed(n_and_h):
    """The seed reads no name: the same skeleton under another name agrees."""
    n, _ = n_and_h
    renamed = dataclasses.replace(
        n, name="renamed", codepoint=None,
        segments=tuple(dataclasses.replace(s, id=f"renamed.edge{s.order}",
                                           parent_edge=f"edge{s.order}",
                                           role="other")
                       for s in n.segments))
    assert geometry_seed(renamed) == geometry_seed(n)
    assert geometry_seed(renamed, salt=5) == geometry_seed(n, salt=5)


def test_a_tiny_perturbation_leaves_the_seed(n_and_h):
    n, h = n_and_h
    for glyph in (n, h, SYNTHETIC):
        nudged = dataclasses.replace(glyph, segments=tuple(
            dataclasses.replace(s, centerline=tuple(
                tuple((x + 1e-9, y - 1e-9) for x, y in cubic)
                for cubic in s.centerline))
            for s in glyph.segments))
        assert geometry_seed(nudged) == geometry_seed(glyph)


def _nudged(glyph, direction):
    """``glyph`` with every centreline coordinate moved one ulp."""
    return dataclasses.replace(glyph, segments=tuple(
        dataclasses.replace(s, centerline=tuple(
            tuple((math.nextafter(x, direction), math.nextafter(y, direction))
                  for x, y in cubic)
            for cubic in s.centerline))
        for s in glyph.segments))


@pytest.mark.parametrize("genome_name", ["neutral-grotesque", "demo-contrast"])
def test_a_one_ulp_wobble_in_any_resolved_coordinate_leaves_every_seed(
        genome_name):
    """Every coordinate of every glyph, one ulp up and one ulp down.

    Resolved coordinates sit on a six-decimal grid, which includes the odd
    eighths where cells centred on quarter units meet; the cells are shifted
    so that no grid value lies within half a grid step of a cell edge.  Each
    coordinate is quantised on its own, so moving all of them one way at
    once covers every one of them moving that way.  genome as named, seed 7.
    """
    corpus = api.load_corpus()
    glyphs = api.resolve(corpus, api.load_genome(genome_name),
                         seed=7).glyphs
    on_an_odd_eighth = 0
    for glyph in glyphs.values():
        seed = geometry_seed(glyph)
        assert geometry_seed(_nudged(glyph, math.inf)) == seed, glyph.name
        assert geometry_seed(_nudged(glyph, -math.inf)) == seed, glyph.name
        on_an_odd_eighth += sum(
            (v * 8) % 2 == 1 for s in glyph.segments for c in s.centerline
            for p in c for v in p)
    assert on_an_odd_eighth, "the corpus should exercise the old cell edges"


def test_the_cell_edges_sit_between_two_six_decimal_values():
    """An odd eighth (100.125) shares a cell with the quarter above it; the
    six-decimal value just below it is in the cell beneath.  The edge lies
    halfway between, at 100.1249995."""
    def seed_at(x):
        return geometry_seed(_glyph([_segment(0, (((x, 0.0), (x, 1.0),
                                                   (x, 2.0), (x, 3.0)),))]))

    assert seed_at(100.125) == seed_at(100.25) == seed_at(100.3749985)
    assert seed_at(100.124999) == seed_at(100.0) != seed_at(100.125)
    assert seed_at(100.375) != seed_at(100.3749985)


def test_moving_the_skeleton_reshuffles_the_seed():
    moved = _glyph([_segment(0, STEM),
                    _segment(1, tuple(tuple((x + 1.0, y) for x, y in c)
                                      for c in ARCH))])
    assert geometry_seed(moved) != geometry_seed(SYNTHETIC)


def test_the_same_points_split_differently_hash_differently():
    joined = _glyph([_segment(0, STEM + ARCH)])
    assert geometry_seed(joined) != geometry_seed(SYNTHETIC)


def test_the_api_exports_the_same_functions():
    assert api.renderers.geometry_seed is geometry_seed
    assert api.renderers.value_noise is value_noise
    assert api.renderers.value_noise_2d is value_noise_2d
