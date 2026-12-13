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
    stem, a third of the renderer's 0.30 (read 2026-12-11)."""
    for site, _ch, frame in probe_mod.SQUARE_SITES:
        row = rows[probe_mod.row_name(site, frame)]
        for klass, cell in row["classes"].items():
            assert cell["mean"] < 0.1, (site, klass, cell["mean"])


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
@pytest.mark.parametrize("fillet", (0.0, 0.30))
def test_our_drawing_reads_back_the_fillet_it_was_drawn_with(genome, renderer, fillet):
    """The control: a build drawn with the fillet at 0 reads 0 at every
    square-tee corner, and at 0.30 reads 0.30 within 0.01 stems."""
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
