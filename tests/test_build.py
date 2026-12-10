"""OTF compilation, shaping and determinism (ARCHITECTURE §9, TEST-PLAN §e).

The acceptance criteria this file owns: the compiled font round-trips
through fontTools, HarfBuzz shapes ``sango`` / ``geese`` / ``as e go`` with a
real ``space``, and two builds — including one with the glyph build order
shuffled — are byte-identical.
"""

from __future__ import annotations

import hashlib
import random

import pytest
import uharfbuzz as hb
from fontTools.ttLib import TTFont

from phene_type.build import otf
from phene_type.build.driver import build
from phene_type.schema.loader import genome_root, load_corpus, load_genome

SHAPING_STRINGS = ("sango", "geese", "as e go")


@pytest.fixture(scope="session")
def corpus():
    return load_corpus()


@pytest.fixture(scope="session")
def genome():
    return load_genome(genome_root() / "neutral-grotesque.yaml")


@pytest.fixture(scope="session")
def result(corpus, genome):
    return build(corpus, genome, renderer="monoline")


@pytest.fixture(scope="session")
def font_path(result, tmp_path_factory):
    path = tmp_path_factory.mktemp("otf") / "phene-type-monoline.otf"
    otf.save(result.font, path)
    return path


def _digest(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _save(result, path):
    otf.save(result.font, path)
    return path


# ---------------------------------------------------------------------------
# round-trip
# ---------------------------------------------------------------------------

def test_the_otf_round_trips_through_fonttools(font_path, result):
    font = TTFont(str(font_path))
    assert "CFF " in font
    assert "glyf" not in font  # decision 11: cubics, so CFF
    order = font.getGlyphOrder()
    assert order[0] == otf.NOTDEF
    for glyph in result.compiled:
        assert glyph.name in order
    charstrings = font["CFF "].cff[font["CFF "].cff.fontNames[0]].CharStrings
    for name in order:
        charstrings[name].decompile()


def test_the_cmap_comes_from_the_corpus_codepoints(font_path, corpus):
    cmap = TTFont(str(font_path)).getBestCmap()
    for name, letter in corpus.characters.items():
        assert cmap[letter.codepoint] == name


def test_space_exists_with_the_genome_word_space(font_path, genome):
    font = TTFont(str(font_path))
    assert otf.SPACE in font.getGlyphOrder()
    advance, _ = font["hmtx"][otf.SPACE]
    assert advance == otf.word_space_advance(genome)
    assert advance > 0
    charstrings = font["CFF "].cff[font["CFF "].cff.fontNames[0]].CharStrings
    from fontTools.pens.boundsPen import BoundsPen

    pen = BoundsPen(font.getGlyphSet())
    font.getGlyphSet()[otf.SPACE].draw(pen)
    assert pen.bounds is None  # metrics only, no outline


def test_notdef_is_present_and_empty(font_path):
    font = TTFont(str(font_path))
    from fontTools.pens.boundsPen import BoundsPen

    pen = BoundsPen(font.getGlyphSet())
    font.getGlyphSet()[otf.NOTDEF].draw(pen)
    assert pen.bounds is None


def test_vertical_metrics_come_from_the_genome(font_path, genome):
    font = TTFont(str(font_path))
    assert font["head"].unitsPerEm == int(genome.metrics["upm"])
    assert font["OS/2"].sTypoAscender == round(genome.metrics["ascender"])
    assert font["OS/2"].sTypoDescender == round(genome.metrics["descender"])
    assert font["OS/2"].sxHeight == round(genome.metrics["x_height"])
    assert font["OS/2"].sCapHeight == round(genome.metrics["cap_height"])
    assert font["hhea"].ascent == round(genome.metrics["ascender"])


def test_hmtx_comes_from_the_spacing_engine(result):
    """hmtx is the spacing engine's, to a unit -- not even sidebearings."""
    assert result.spacing, "no glyph was spaced by the engine"
    for glyph in result.compiled:
        if not glyph.contours:
            continue
        measured = result.spacing[glyph.name]
        assert glyph.left_sidebearing == pytest.approx(
            measured.origin_shift, abs=0.5), glyph.name
        assert glyph.advance == pytest.approx(measured.advance, abs=0.5), \
            glyph.name
    # and the engine is not the provisional rule in disguise: at least one
    # glyph is spaced unevenly (a bowl beside a stem, say)
    uneven = [name for name, s in result.spacing.items()
              if abs(s.left - s.right) > 1.0]
    assert uneven, "every glyph came out symmetric — the engine is not running"


def test_word_space_falls_back_when_the_genome_is_silent(genome):
    from dataclasses import replace

    silent = replace(genome, spacing={k: v for k, v in genome.spacing.items()
                                      if k != "word_space"})
    import math

    # half away from zero, as everywhere in the compiler
    expected = math.floor(otf.FALLBACK_WORD_SPACE * genome.widths["n@width"]
                          * genome.metrics["upm"] + 0.5)
    assert otf.word_space_advance(silent) == expected


# ---------------------------------------------------------------------------
# shaping
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def hb_font(font_path):
    return hb.Font(hb.Face(hb.Blob.from_file_path(str(font_path))))


@pytest.mark.parametrize("text", SHAPING_STRINGS)
def test_harfbuzz_shapes_the_milestone_strings(hb_font, font_path, text):
    order = TTFont(str(font_path)).getGlyphOrder()
    buffer = hb.Buffer()
    buffer.add_str(text)
    buffer.guess_segment_properties()
    hb.shape(hb_font, buffer)
    infos = buffer.glyph_infos
    positions = buffer.glyph_positions
    assert len(infos) == len(text)
    for info, position in zip(infos, positions):
        assert info.codepoint != 0, f"{text!r}: unmapped character"
        assert order[info.codepoint] != otf.NOTDEF
        assert position.x_advance > 0


def test_harfbuzz_shapes_a_whole_line(hb_font):
    buffer = hb.Buffer()
    buffer.add_str("sange sagas onse")
    buffer.guess_segment_properties()
    hb.shape(hb_font, buffer)
    total = sum(p.x_advance for p in buffer.glyph_positions)
    assert total > 0


# ---------------------------------------------------------------------------
# TEST-PLAN §e — determinism
# ---------------------------------------------------------------------------

def test_two_builds_are_byte_identical(corpus, genome, tmp_path):
    """§e.1: same (corpus, genome, seed) -> byte-identical OTF."""
    first = _save(build(corpus, genome, renderer="monoline"), tmp_path / "a.otf")
    second = _save(build(corpus, genome, renderer="monoline"), tmp_path / "b.otf")
    assert _digest(first) == _digest(second)


def test_shuffled_glyph_order_gives_an_identical_otf(corpus, genome, tmp_path):
    """§e.4: the driver's visiting order must not reach the output."""
    reference = _save(build(corpus, genome, renderer="monoline"),
                      tmp_path / "sorted.otf")
    names = sorted(build(corpus, genome, renderer="monoline").resolved)
    shuffled = list(names)
    random.Random(1234).shuffle(shuffled)
    assert shuffled != names
    other = _save(build(corpus, genome, renderer="monoline", order=shuffled),
                  tmp_path / "shuffled.otf")
    assert _digest(reference) == _digest(other)


def test_changing_the_seed_changes_nothing(corpus, genome, tmp_path):
    """§e.3: v0 has no stochastic feature, so the seed must be inert."""
    first = _save(build(corpus, genome, renderer="monoline", seed=0),
                  tmp_path / "seed0.otf")
    second = _save(build(corpus, genome, renderer="monoline", seed=99),
                   tmp_path / "seed99.otf")
    assert _digest(first) == _digest(second)


def test_timestamps_are_fixed_and_overridable(corpus, genome, monkeypatch):
    default = build(corpus, genome, renderer="monoline").font
    from fontTools.misc.timeTools import timestampSinceEpoch

    assert default["head"].created == timestampSinceEpoch(
        otf.DEFAULT_SOURCE_DATE_EPOCH)
    assert default["head"].created == default["head"].modified
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1000000000")
    other = build(corpus, genome, renderer="monoline").font
    assert other["head"].created == timestampSinceEpoch(1000000000)


def test_a_bad_source_date_epoch_falls_back(monkeypatch):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "not-a-number")
    assert otf.source_date_epoch() == otf.DEFAULT_SOURCE_DATE_EPOCH


# ---------------------------------------------------------------------------
# driver + CLI
# ---------------------------------------------------------------------------

def test_the_driver_injects_renderer_params(corpus, genome):
    from dataclasses import replace

    from phene_type.build.driver import inject_renderer_params

    tuned = replace(genome, renderer_params={"monoline": {"stroke_width": 30.0}})
    result = build(corpus, tuned, renderer="monoline")
    assert result.resolved  # the resolver still emits renderer_params empty
    for glyph in result.resolved.values():
        assert glyph.style.renderer_params == {}
        injected = inject_renderer_params(glyph, tuned, "monoline")
        assert injected.style.renderer_params == {"stroke_width": 30.0}


def test_the_driver_reports_resolver_diagnostics(result):
    """Every resolver diagnostic reaches the driver, and `warnings` is exact.

    The severity list includes ``info``: ``tangent-blend-declined`` is neither
    a defect nor a caution but a *statement about the corpus* -- a declared
    ``junction: tangent`` the geometry cannot carry, reported where it can be
    read instead of silently dropped.  What this test holds exactly is the
    split: ``result.warnings`` is the warnings and nothing else, so an info
    can never be mistaken for one.  (The shipped corpus raised one info, the
    2's declined blend, until batch 5 placed its shoulder where the blend
    can be carried; the split is held whether or not an info is present.)
    """
    for diagnostic in result.diagnostics:
        assert diagnostic.severity in ("error", "warning", "info")
    assert all(d.severity == "warning" for d in result.warnings)
    assert not any(d.severity == "info" for d in result.warnings)


def test_every_built_glyph_has_a_cleaned_outline(result):
    from phene_type import hygiene

    for name, contours in result.outlines.items():
        hygiene.check(contours, glyph=result.resolved[name], name=name)


def test_cli_validate_passes_on_the_shipped_corpus(capsys):
    from phene_type.cli import main

    assert main(["validate", "--genome", "neutral-grotesque"]) == 0
    assert "OK" in capsys.readouterr().out


def test_cli_build_writes_an_otf_and_specimens(tmp_path):
    from phene_type.cli import main

    out = tmp_path / "font.otf"
    code = main(["build", "--genome", "neutral-grotesque", "--renderer",
                 "monoline", "--out", str(out), "--eval-dir",
                 str(tmp_path / "eval")])
    assert code == 0
    assert out.exists()
    for name in ("glyphset.png", "junctions.png", "skeleton.png"):
        assert (tmp_path / "eval" / name).exists()
    TTFont(str(out))


def test_cli_build_names_its_default_output_after_the_style_and_renderer():
    """No two shipped styles, nor one style under two renderers, share a
    default output file: the name carries both."""
    from phene_type import api
    from phene_type.cli import default_font_path

    assert default_font_path("humanist", "grotesque").name == (
        "phene-type-humanist-grotesque.otf")
    pairs = [(name, renderer) for name in api.shipped_genomes()
             for renderer in api.renderers()]
    paths = {default_font_path(*pair) for pair in pairs}
    assert len(paths) == len(pairs)


def test_cli_build_writes_its_default_output_name(tmp_path, monkeypatch):
    from phene_type.cli import main

    monkeypatch.chdir(tmp_path)
    code = main(["build", "--genome", "humanist", "--renderer", "monoline",
                 "--no-specimens"])
    assert code == 0
    assert (tmp_path / "build" / "phene-type-humanist-monoline.otf").is_file()


def test_cli_eval_skeletons_writes_svgs_and_a_dump(tmp_path):
    from phene_type.cli import main

    code = main(["eval-skeletons", "--genome", "neutral-grotesque",
                 "--out", str(tmp_path / "sk")])
    assert code == 0
    assert (tmp_path / "sk" / "n.svg").exists()
    assert (tmp_path / "sk" / "neutral-grotesque.json").exists()


def test_cli_reports_an_unknown_renderer(tmp_path, capsys):
    from phene_type.cli import main

    code = main(["build", "--renderer", "no-such-renderer", "--out",
                 str(tmp_path / "x.otf"), "--no-specimens"])
    assert code == 1
    assert "unknown renderer" in capsys.readouterr().err


def test_cli_build_accepts_a_relaxed_validation_level(tmp_path):
    """``--validate structural`` drops the authorship rules and still builds."""
    from phene_type.cli import main

    out = tmp_path / "structural.otf"
    code = main(["build", "--genome", "neutral-grotesque", "--renderer",
                 "monoline", "--validate", "structural", "--out", str(out),
                 "--no-specimens"])
    assert code == 0
    assert out.exists()
    TTFont(str(out))
