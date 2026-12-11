"""The CFF private dictionary's alignment zones and standard stems.

The rule is :mod:`phene_type.build.hints`'s docstring (2026-12-11).  Each
built font is saved and read back, so what is checked is what the file
carries: the Type 1 / CFF constraints on the zones, every flat and round
extreme at each metric line inside its zone, and the standard stems against
the ink they were read from.
"""

from __future__ import annotations

import io

import pytest
from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont

from phene_type import api
from phene_type.build import hints

#: Two styles under their own renderers: the slab (serifs drawn as
#: horizontal strokes, its own metrics) and the contrast style (horizontal
#: strokes about half its vertical ones).
BUILDS = (("serif-slab", "serif"), ("demo-contrast", "grotesque"))

#: (metric line, side, flat glyphs, round glyphs) read at each zone.
EXTREMES = (
    ("baseline", "bottom", ("H", "x", "one"), ("O", "o", "zero", "eight")),
    ("x_height", "top", ("x", "z"), ("o",)),
    ("cap_height", "top", ("H", "one", "four"), ("O", "zero", "eight")),
    ("ascender", "top", ("l", "d"), ()),
    ("descender", "bottom", ("p", "q"), ("g",)),
)


@pytest.fixture(scope="module", params=BUILDS, ids="/".join)
def built(request):
    genome_name, renderer = request.param
    genome = api.load_genome(genome_name)
    result = api.build(api.load_corpus(), genome, renderer=renderer, seed=7)
    buffer = io.BytesIO()
    result.font.save(buffer)
    buffer.seek(0)
    return genome, result, TTFont(buffer)


def _pairs(values) -> list[tuple[int, int]]:
    values = list(values or ())
    assert len(values) % 2 == 0
    return [(values[i], values[i + 1]) for i in range(0, len(values), 2)]


def _extremes(font) -> dict[str, tuple[float, float]]:
    glyphs = font.getGlyphSet()
    out = {}
    for name in font.getGlyphOrder():
        pen = BoundsPen(glyphs)
        glyphs[name].draw(pen)
        if pen.bounds:
            out[name] = (pen.bounds[1], pen.bounds[3])
    return out


def test_the_zones_obey_the_format(built):
    _, _, font = built
    private = font["CFF "].cff[0].Private
    blues = _pairs(private.BlueValues)
    others = _pairs(getattr(private, "OtherBlues", None))
    fuzz = private.BlueFuzz
    assert fuzz == 0
    assert private.BlueShift == hints.BLUE_SHIFT
    assert 1 <= len(blues) <= hints.MAX_BLUE_VALUES
    assert len(others) <= hints.MAX_OTHER_BLUES
    assert blues[0][1] == 0, "the baseline pair comes first"
    every = sorted(blues + others)
    for low, high in every:
        assert low <= high
    for (_, top), (bottom, _) in zip(every, every[1:]):
        assert bottom - top >= 2 * fuzz + 1
    assert blues == sorted(blues)
    assert all(high < blues[0][0] for _, high in others)
    tallest = max(high - low for low, high in every)
    assert private.BlueScale * tallest < 1


def test_every_flat_and_round_extreme_lies_in_its_zone(built):
    genome, _, font = built
    private = font["CFF "].cff[0].Private
    zones = _pairs(private.BlueValues) + _pairs(private.OtherBlues)
    extremes = _extremes(font)
    overshoot = round(genome.metrics["overshoot"])
    for metric, side, flat, round_ in EXTREMES:
        line = 0 if metric == "baseline" else round(genome.metrics[metric])
        expected = ((line, line + overshoot) if side == "top"
                    else (line - overshoot, line))
        assert expected in zones, (metric, expected, zones)
        pick = 1 if side == "top" else 0
        for name in flat:
            assert extremes[name][pick] == line, (metric, name)
        for name in round_:
            value = extremes[name][pick]
            assert expected[0] <= value <= expected[1], (metric, name, value)
            assert value != line, (metric, name, "a round extreme overshoots")


def test_every_written_zone_is_reached(built):
    _, _, font = built
    private = font["CFF "].cff[0].Private
    extremes = _extremes(font).values()
    for low, high in _pairs(private.BlueValues)[1:]:
        assert any(low <= top <= high for _, top in extremes), (low, high)
    for low, high in [_pairs(private.BlueValues)[0]] + _pairs(
            private.OtherBlues):
        assert any(low <= bottom <= high for bottom, _ in extremes), (low, high)


def test_the_standard_stems_are_the_inks(built):
    genome, result, font = built
    private = font["CFF "].cff[0].Private
    outlines = result.outlines
    x_height = genome.metrics["x_height"]
    cap = genome.metrics["cap_height"]

    def widths(name, y):
        return [round(b - a) for a, b in hints.runs(outlines[name], y, 1)]

    # the vertical stems: every stem of l, n and H at a quarter height
    assert widths("l", x_height / 4) == [private.StdVW]
    assert private.StdVW in widths("n", x_height / 3)
    assert private.StdVW == round(genome.weights["stem"])
    assert widths("H", cap / 4) == [round(genome.weights["cap_stem"])] * 2
    assert private.StemSnapV == sorted({private.StdVW,
                                        round(genome.weights["cap_stem"])})
    # the horizontal stems: the weight law, stem x contrast, on the z's arms
    # and the E's
    lowercase = genome.weights["stem"] * genome.weights["contrast"]
    capital = genome.weights["cap_stem"] * genome.weights["contrast"]
    assert abs(private.StdHW - lowercase) <= 1
    assert private.StemSnapH == sorted({private.StdHW, round(capital)})
    assert private.StdHW < private.StdVW
    for snap in (private.StemSnapH, private.StemSnapV):
        assert len(snap) <= 12 and snap == sorted(snap)


def test_lines_too_close_merge_into_one_zone():
    genome = api.load_genome("neutral-grotesque")
    cap = round(genome.metrics["cap_height"])
    overshoot = round(genome.metrics["overshoot"])
    close = genome.with_params({"metrics.ascender": cap + overshoot})
    reached = {"H": (0, cap), "l": (0, cap + overshoot), "O": (-overshoot, 0)}
    blues, others = hints.alignment_zones(close, reached)
    assert others == ()
    assert [(zone.bottom, zone.top) for zone in blues] == [
        (-overshoot, 0), (cap, cap + 2 * overshoot)]
    assert blues[1].lines == ("cap_height", "ascender")


def test_a_zone_no_glyph_reaches_is_not_written():
    genome = api.load_genome("neutral-grotesque")
    blues, others = hints.alignment_zones(genome, {"x": (0, 518)})
    assert [zone.lines for zone in blues] == [("baseline",), ("x_height",)]
    assert others == ()
    # with no baseline zone, no BlueValues: the first pair must be its
    blues, others = hints.alignment_zones(genome, {"p": (-207, 518)})
    assert blues == () and [zone.lines for zone in others] == [("descender",)]


def test_blue_scale_drops_below_the_default_only_when_it_must():
    zone = hints.Zone(0, 25, "top", ("x_height",))
    assert hints.blue_scale([zone]) == hints.DEFAULT_BLUE_SCALE
    tall = hints.Zone(0, 26, "top", ("x_height",))
    scale = hints.blue_scale([tall])
    assert scale < hints.DEFAULT_BLUE_SCALE and scale * 26 < 1
    assert (scale + 1e-6) * 26 >= 1
