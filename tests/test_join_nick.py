"""The deepest nick in a glyph's outline, where strokes join.

``tools/measure_join_nick.py`` reads, over every stretch of outline an eighth
of a stem long, how far the outline runs out to BOTH sides of the stretch's
chord: a curve, a corner or a fillet lies on one side and reads 0, a step or
a dent cornered on both sides reads up to half its depth.  The population
draws none at that scale (every class mean under 0.001 of a stem).
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import measure_join_nick as probe_mod  # noqa: E402

ROWS = probe_mod.LANDED


@pytest.fixture(scope="module")
def rows():
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json").read_text("utf-8"))
    return {r["measure"]: r for r in data if r["measure"] in ROWS}


def test_the_rows_are_landed_by_class(rows):
    assert set(rows) == set(ROWS)
    for row in ROWS:
        assert rows[row]["n"] >= 70, row
        assert set(rows[row]["classes"]) == {
            "sans/geometric", "sans/grotesque", "sans/humanist", "serif"}


def test_the_population_draws_no_nick_at_that_scale(rows):
    for row in ROWS:
        for klass, cell in rows[row]["classes"].items():
            assert cell["mean"] < 0.001, (row, klass)


def _square(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def test_a_corner_a_curve_and_a_fillet_read_nothing():
    stem = 80.0
    assert probe_mod.glyph_nick([_square(0, 0, 300, 300)], stem)[0] == 0.0
    ring = [(150 + 120 * math.cos(a), 150 + 120 * math.sin(a))
            for a in [k * math.pi / 180 for k in range(360)]]
    assert probe_mod.glyph_nick([ring], stem)[0] < 1e-4
    # an L with a filleted inside corner
    arc = [(40 + 20 * math.cos(a), 40 + 20 * math.sin(a))
           for a in [math.pi + k * math.pi / 32 for k in range(17)]][::-1]
    shape = [(0, 0), (200, 0), (200, 20)] + arc + [(20, 200), (0, 200)]
    assert probe_mod.glyph_nick([shape], stem)[0] < 1e-4


def test_a_step_reads_up_to_half_its_depth():
    stem = 80.0
    # a foot with a 4-unit step in its bottom edge
    shape = [(0, 0), (100, 0), (100, -4), (200, -4), (200, 100), (0, 100)]
    value, where = probe_mod.glyph_nick([shape], stem)
    assert 1.0 / stem < value < 2.0 / stem
    assert abs(where[0] - 100) < 10


@pytest.mark.parametrize("genome", ["neutral-grotesque", "humanist", "demo-contrast"])
def test_the_a_s_hook_leaves_its_stem_at_the_stem_s_weight(genome):
    """A degree-2 join whose members run straight on is a continuation
    (grotesque._continues): the double-storey a's hook rises out of its stem
    at the stem's weight, so the two rails meet with no step.  Before, the
    hook was 3 units wider than its stem there (a 2-unit step on the
    counter's side, 1 on the outside: `a_outline_nick_over_lc_stem`)."""
    from phene_type import api
    from phene_type.render import grotesque

    corpus = api.load_corpus()
    glyph = api.resolve(corpus, api.load_genome(genome), seed=7,
                        glyphs=["a"]).glyphs["a"]
    strokes = grotesque._build_strokes(glyph)
    hook, stem = strokes["a.hook"], strokes["a.stem#0"]
    # the hook leaves upward from the stem's top and the stem runs down from
    # it, so the hook's left rail continues the stem's right rail
    assert hook.half(0.0, "left") == pytest.approx(stem.half(0.0, "right"), abs=0.05)
    assert hook.half(0.0, "right") == pytest.approx(stem.half(0.0, "left"), abs=0.05)


def test_a_split_cubic_s_two_halves_are_the_curve():
    """De Casteljau at t: each half, at its own parameter, is the curve.

    The first half was (p0, a, b, f), b on the control polygon, until
    2026-11-26: every piece a fillet cut back ended on another curve, and
    the fillet's arc ran backwards out of it -- the counter barbs in d, p
    and the at sign's inner a."""
    from phene_type.render import grotesque
    from phene_type.resolver.geometry import cubic_point

    cubic = ((339.68, 437.91), (351.92, 433.65), (359.24, 429.99), (364.0, 425.75))
    for t in (0.2, 0.49, 0.8):
        first, second = grotesque._split_cubic(cubic, t)
        for s in (0.0, 0.25, 0.5, 0.75, 1.0):
            a = cubic_point(first, s)
            b = cubic_point(cubic, s * t)
            assert math.dist(a, b) < 1e-9, (t, s)
            c = cubic_point(second, s)
            d = cubic_point(cubic, t + s * (1.0 - t))
            assert math.dist(c, d) < 1e-9, (t, s)


@pytest.mark.parametrize("genome", ["neutral-grotesque", "humanist", "demo-contrast"])
def test_the_y_s_diagonal_and_tail_continue_unrelieved(genome):
    """A junction no edge passes through, whose two members run straight on,
    is one stroke continuing (grotesque._through_edges): the y's right
    diagonal and its tail take no junction relief where they continue each
    other, and only the left diagonal, which attaches, thins.  Before, both
    thinned at the crotch and their shared outer edge dented: the kink where
    the diagonal turns into the tail."""
    from phene_type import api
    from phene_type.render import grotesque

    corpus = api.load_corpus()
    glyph = api.resolve(corpus, api.load_genome(genome), seed=7,
                        glyphs=["y"]).glyphs["y"]
    strokes = grotesque._build_strokes(glyph)
    assert strokes["y.up"].scale(0.0) == pytest.approx(1.0)
    assert strokes["y.tail"].scale(0.0) == pytest.approx(1.0)
    assert strokes["y.down"].scale(1.0) < 1.0


@pytest.mark.parametrize("genome", ["neutral-grotesque", "humanist", "demo-contrast"])
def test_the_a_s_foot_carries_no_step(genome):
    """The union's nicks are filled (grotesque._fill_nicks, a quarter-stem
    bridge, landed 2026-11-27): the double-storey a's foot, where its stem
    stood 4 units above its spur's foot, reads under 0.002 of a stem
    (0.0136 neutral grotesque, 0.0155 demo-contrast, 0.0050 humanist
    before)."""
    from phene_type import api, hygiene
    from phene_type.render import grotesque

    glyph = api.resolve(api.load_corpus(), api.load_genome(genome), seed=7,
                        glyphs=["a"]).glyphs["a"]
    contours = hygiene.clean(grotesque.render(glyph).contours, glyph=glyph)
    points = [[seg[0] for seg in contour] for contour in contours]
    flat = []
    for contour in contours:
        ring = []
        for seg in contour:
            for k in range(8):
                t = k / 8
                ring.append(tuple((1 - t) ** 3 * seg[0][i] + 3 * (1 - t) ** 2 * t * seg[1][i]
                                  + 3 * (1 - t) * t * t * seg[2][i] + t ** 3 * seg[3][i]
                                  for i in (0, 1)))
        flat.append(ring)
    assert points
    value, _where = probe_mod.glyph_nick(flat, float(glyph.style.stem_width))
    assert value < 0.002, value


def test_a_step_under_a_quarter_stem_is_filled():
    """A 4-unit step on a 200-unit foot is bridged; the corners go."""
    from phene_type.render import geom, grotesque

    pts = [(0, 0), (100, 0), (100, -4), (200, -4), (200, 100), (0, 100)]
    contour = tuple(geom.line_cubic(pts[i], pts[(i + 1) % len(pts)])
                    for i in range(len(pts)))
    filled = grotesque._fill_nicks(contour, 0.125 * 80.0, 0.25 * 80.0)
    corners = {tuple(round(v, 3) for v in seg[0]) for seg in filled}
    assert (100.0, 0.0) not in corners or (100.0, -4.0) not in corners
