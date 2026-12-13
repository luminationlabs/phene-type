"""How round the population draws a concave inside corner.

``tools/measure_crotch_radius.py`` reads, on each face's own outline at its
native units (quadratic or cubic, overlaps removed), the concave corner
where a straight stroke ends square on a straight stroke -- H's crossbar,
E's and F's middle arm, T's crotch, the t's and f's bar -- and the branch
crotches (the n h m r springing notch, the R's leg, the K's and k's V), as
the radius of the circular fillet that cuts the corner as far as the
outline does from the corner's sharp point: exactly 0 where the outline
keeps its corner.  These tests hold the instrument's control -- our own
drawing read back at the fillet it was drawn with, a polygon read as 0, an
ink trap told apart from a fillet -- and the landed rows' shape.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import measure_crotch_radius as probe_mod  # noqa: E402

SQUARE = ("H_bar", "E_arm", "F_arm", "T_crotch")


@pytest.fixture(scope="module")
def rows():
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json")
                      .read_text("utf-8"))
    return {r["measure"]: r for r in data if r.get("batch") == "crotch-radius"}


def test_the_probe_lands_its_rows(rows):
    assert set(rows) == set(probe_mod.LANDED)
    for measure, row in rows.items():
        assert set(row["classes"]) == {
            "sans/geometric", "sans/grotesque", "sans/humanist", "serif"}, measure


def test_the_population_draws_its_square_tees_nearly_sharp(rows):
    """Every class's mean radius at the square tees lies under a tenth of a
    stem, a third of the 0.30 the renderer drew before it was measured
    (read 2026-12-11)."""
    for site, _ch, frame in probe_mod.SQUARE_SITES:
        row = rows[probe_mod.row_name(site, frame)]
        for klass, cell in row["classes"].items():
            assert cell["mean"] < 0.1, (site, klass, cell["mean"])


def test_the_renderer_draws_inside_corners_at_the_rows_value(rows):
    """Decision 2026-12-13: a style's inside-corner radius is its class's
    measured value unless its genome states one.  The renderer's default
    (``grotesque.FILLET_STEMS``, which ``serif`` draws through its body) is
    that value: 0, which every class reads at every site of every landed
    row (its least reading), and no shipped or draft genome states one."""
    from phene_type import api
    from phene_type.render import grotesque

    assert grotesque.FILLET_STEMS == 0.0
    for measure, row in rows.items():
        for klass, cell in row["classes"].items():
            assert cell["min"] <= grotesque.FILLET_STEMS <= cell["max"], (
                measure, klass)
            assert cell["min"] == 0.0, (measure, klass)
    drafts = sorted((ROOT / "genomes" / "draft").glob("*.yaml"))
    for handle in list(api.shipped_genomes()) + [str(p) for p in drafts]:
        genome = api.load_genome(handle)
        for block in genome.renderer_params.values():
            assert "fillet" not in (block or {}), handle


def test_every_class_median_is_the_renderers_radius():
    """The decision rule, on the probe's per-face table (gitignored, so this
    skips without it): at every site, in every class, at least half the
    faces read sharp (under 2 per-mille of the em), so the class median is
    0 -- the renderer's ``FILLET_STEMS``."""
    import statistics
    from phene_type.render import grotesque

    path = ROOT / "refdata" / "wide" / "crotch_radius.json"
    if not path.exists():
        pytest.skip("refdata/wide/crotch_radius.json not present "
                    "(python tools/measure_crotch_radius.py)")
    blob = json.loads(path.read_text("utf-8"))
    fonts, classes = blob["fonts"], blob["classes"]
    for site, _ch, frame in probe_mod.SITES:
        row = probe_mod.row_name(site, frame)
        by: dict = {}
        for label, reading in fonts.items():
            if row in reading:
                by.setdefault(classes[label], []).append(
                    (reading[row], reading[f"{site}_corner_radius_pm"]))
        assert set(by) == {"sans/geometric", "sans/grotesque",
                           "sans/humanist", "serif"}, row
        for klass, cells in by.items():
            sharp = sum(1 for _r, pm in cells if pm < probe_mod.SHARP_PM)
            assert 2 * sharp >= len(cells), (row, klass, sharp, len(cells))
            median = statistics.median(r for r, _pm in cells)
            assert median == grotesque.FILLET_STEMS, (row, klass, median)


def _rect(pen, x0, y0, x1, y1):
    pen.moveTo((x0, y0))
    pen.lineTo((x1, y0))
    pen.lineTo((x1, y1))
    pen.lineTo((x0, y1))
    pen.closePath()


def test_a_polygon_reads_sharp():
    """Two stems and an overlapping bar: the union's four corners are
    vertices, and the instrument reads exactly 0 at each."""
    contours = probe_mod.simplified(lambda pen: [
        _rect(pen, *box) for box in ((0, 0, 90, 700), (400, 0, 490, 700),
                                     (45, 320, 445, 400))])
    got = probe_mod.read_site("H_bar", contours, 90.0, 700.0)
    assert got["n"] == 4 and got["traps"] == 0
    assert all(c["radius"] == 0.0 for c in got["corners"])


def test_a_circular_fillet_reads_its_radius_under_either_curve():
    """A quarter-circle fillet of 27 units in an L, drawn once as a cubic
    and once as quadratics, reads 27 within half a unit."""
    r, k = 27.0, 4.0 / 3.0 * math.tan(math.pi / 8.0)

    def cubic(pen):
        pen.moveTo((0, 0))
        pen.lineTo((400, 0))
        pen.lineTo((400, 80))
        pen.lineTo((90 + r, 80))
        pen.curveTo((90 + r - k * r, 80), (90, 80 + r - k * r), (90, 80 + r))
        pen.lineTo((90, 700))
        pen.lineTo((0, 700))
        pen.closePath()

    from fontTools.pens.cu2quPen import Cu2QuPen
    from fontTools.pens.recordingPen import RecordingPen

    rec = RecordingPen()
    cubic(Cu2QuPen(rec, max_err=0.1, reverse_direction=False))
    assert any(op == "qCurveTo" for op, _ in rec.value)
    for contours in (probe_mod.simplified(cubic),
                     probe_mod.simplified(rec.replay)):
        corners = [c for c in probe_mod.glyph_corners(contours, 90.0)
                   if abs(c["opening"] - 90.0) < 5.0]
        assert len(corners) == 1
        assert corners[0]["radius"] == pytest.approx(r, abs=0.5)
        assert not corners[0]["trap"]


def test_an_ink_trap_is_told_apart_from_a_fillet():
    """A notch cut into the corner, 10 units into the stem, reads as a trap
    at least that deep."""
    def trap(pen):
        pen.moveTo((0, 0))
        pen.lineTo((400, 0))
        pen.lineTo((400, 80))
        pen.lineTo((95, 80))
        pen.lineTo((80, 90))
        pen.lineTo((90, 95))
        pen.lineTo((90, 700))
        pen.lineTo((0, 700))
        pen.closePath()

    contours = probe_mod.simplified(trap)
    trapped = [c for c in probe_mod.glyph_corners(contours, 90.0) if c["trap"]]
    assert trapped
    assert max(c["trap_depth"] for c in trapped) >= 9.5


@pytest.mark.parametrize("genome,renderer", (("neutral-grotesque", "grotesque"),
                                             ("serif-slab", "serif")))
@pytest.mark.parametrize("fillet", (0.0, 0.30, 0.47))
def test_our_drawing_reads_back_the_fillet_it_was_drawn_with(genome, renderer, fillet):
    """The control: a build drawn with the fillet stated at 0 reads 0 at
    every square-tee corner, and stated at 0.30 reads 0.30 within 0.01
    stems.  Stated at 0.47, under the population's roundest site reading
    (the T's crotch, 0.4746), it reads 0.47: the depth cap follows the
    radius stated, so a right angle is drawn as stated."""
    result = probe_mod.build_ours(genome, renderer, fillet=fillet,
                                  glyphs=["H", "E", "F", "T"])
    for site in SQUARE:
        ch = site[0]
        glyph = result.resolved[ch]
        stem = float(glyph.style.stem_width)
        got = probe_mod.read_site(
            site, probe_mod.cubic_contours(result.outlines[ch]), stem,
            float(glyph.frame.cap_height))
        assert got is not None and got["traps"] == 0, site
        assert got["radius"] / stem == pytest.approx(fillet, abs=0.01), site


@pytest.mark.parametrize("genome_name", ("neutral-grotesque", "serif-slab"))
def test_a_stated_radius_lies_within_the_populations_range(genome_name):
    """Decision 2026-12-13: a stated inside corner radius lies within the
    population's range, 0 to the median of the square-tee rows' maxima
    (0.247 stems).  The rule check passes a radius inside it, in the block
    of the renderer the genome is drawn by, and refuses one past either
    end, or one that is not a number."""
    import dataclasses
    from phene_type import api
    from phene_type.schema import envelopes
    from phene_type.schema.evidence_check import load_wide

    low, high = envelopes.inside_corner_range(load_wide())
    assert low == 0.0 and high == pytest.approx(0.24725)
    corpus = api.load_corpus()
    genome = api.load_genome(genome_name)

    def codes(value):
        params = dict(genome.renderer_params)
        params[genome.renderer] = {**(params.get(genome.renderer) or {}),
                                   "fillet": value}
        stated = dataclasses.replace(genome, renderer_params=params)
        return {d.code for d in api.validate(corpus, stated)
                if d.severity == "error"}

    assert codes(0.0) == set() and codes(0.2) == set() and codes(high) == set()
    assert "inside-corner-outside-population" in codes(0.30)
    assert "inside-corner-outside-population" in codes(-0.01)
    assert "inside-corner-not-a-number" in codes("round")
