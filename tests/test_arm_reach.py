"""How far the k's and K's arm reaches against the leg.

``tools/measure_arm_reach.py`` reads, on each face's overlap-removed outline,
the rightmost x the outline reaches from 0.85 of the reference line (the
x-height for k, the cap height for K) up to the ink top -- the arm's end --
and from the ink bottom up to 0.15 of it -- the leg's end -- both from the
ink left, and lands the arm's reach over the leg's.  These tests hold the
instrument on a drawn polygon, our own builds' reading through it, and the
landed rows' shape.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import measure_arm_reach as probe_mod  # noqa: E402


@pytest.fixture(scope="module")
def rows():
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json")
                      .read_text("utf-8"))
    return {r["measure"]: r for r in data if r.get("batch") == "arm-reach"}


def test_the_probe_lands_its_rows(rows):
    """Two FREE rows over every population face (2026-12-14)."""
    assert set(rows) == set(probe_mod.LANDED)
    for measure, row in rows.items():
        assert row["verdict"] == "FREE", measure
        assert row["n"] == 72, measure
        assert set(row["classes"]) == {
            "sans/geometric", "sans/grotesque", "sans/humanist", "serif"}, measure


def test_the_population_ends_the_arm_short_of_the_leg(rows):
    """Every class's mean arm ends inboard of its leg, and the k's grotesque
    column stands 0.958 (sd 0.016, n 15), where our builds end the arm level
    with the leg."""
    for measure, row in rows.items():
        for klass, cell in row["classes"].items():
            assert cell["mean"] < 0.99, (measure, klass)
    grotesque = rows["k_arm_reach_over_leg_reach"]["classes"]["sans/grotesque"]
    assert grotesque["mean"] == pytest.approx(0.9578, abs=0.0005)
    assert grotesque["n"] == 15


def _k(arm_right: float, leg_right: float):
    """A k drawn as polygons: a stem 0-80 up to 700, an arm whose top edge
    on the x-height (500) runs out to ``arm_right``, a leg whose foot on the
    baseline runs out to ``leg_right``."""
    stem = [(0, 0), (80, 0), (80, 700), (0, 700)]
    arm = [(60, 200), (arm_right - 90, 500), (arm_right, 500), (90, 260)]
    leg = [(60, 300), (leg_right - 90, 0), (leg_right, 0), (90, 240)]
    contours = [stem, arm, leg]
    xs = [x for c in contours for x, _y in c]
    ys = [y for c in contours for _x, y in c]
    return SimpleNamespace(contours=contours,
                           bounds=(min(xs), min(ys), max(xs), max(ys)))


@pytest.mark.parametrize("arm_right, leg_right", [(400, 400), (380, 400), (410, 400)])
def test_the_instrument_reads_a_drawn_reach(arm_right, leg_right):
    """The arm's corner on the x-height is read where it stands, not at the
    nearest scanline below it."""
    got = probe_mod.reaches(_k(arm_right, leg_right), 500.0)
    assert got is not None
    arm, leg, width = got
    assert arm == pytest.approx(arm_right)
    assert leg == pytest.approx(leg_right)
    assert width == pytest.approx(max(arm_right, leg_right))


def test_our_arm_reads_level_with_the_leg():
    """The arm's cut corner stands on the body's right limit, as the leg's
    does, and the row reads 1 (neutral-grotesque, renderer grotesque, its
    own seed)."""
    got = probe_mod.read_build("neutral-grotesque", "grotesque")
    for measure in probe_mod.LANDED:
        assert got[measure] == pytest.approx(1.0, abs=0.0005), measure


def _neutral(measure: str) -> float:
    """The ledger's neutral for the inset: one less the row's mean at the
    ledger's three decimals."""
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json")
                      .read_text("utf-8"))
    row = next(r for r in data if r["measure"] == measure)
    return 1.0 - round(row["mean"], 3)


def _genomes():
    from phene_type import api

    return [api.load_genome(n) for n in api.shipped_genomes()]


def test_the_descriptions_place_the_arm_end_from_its_row():
    """Decision 2026-12-14: the arm's end stands an ink inset in from the
    right limit, a freedom bound to its row."""
    k = (ROOT / "corpus" / "lowercase" / "k.yaml").read_text("utf-8")
    K = (ROOT / "corpus" / "uppercase" / "K.yaml").read_text("utf-8")
    assert "arm.end:   {at: {h: 'ink_inset(right, dof(arm_inset))', v: top}}" in k
    assert "arm.end:   {at: {h: 'ink_inset(right, dof(cap_arm_inset))', v: top}}" in K


def test_every_genome_holds_its_arm_on_the_limit():
    """Every shipped genome holds a reach of zero (the delta takes the
    neutral off), so the arm stands where it was drawn before the reach was
    a freedom.  A shipped genome that takes its column changes this test."""
    for genome in _genomes():
        for feature, row in (("arm_inset", "k_arm_reach_over_leg_reach"),
                             ("cap_arm_inset", "K_arm_reach_over_leg_reach")):
            setting = genome.tunables[feature]
            assert abs(_neutral(row) + setting.delta) < 1e-9, (genome.name, feature)


def test_the_inset_reads_back_at_the_column():
    """The control on the mechanism: stated at the grotesque column, the
    row reads the reach back within 0.005 (neutral-grotesque, renderer
    grotesque, its own seed)."""
    from phene_type import api

    genome = api.load_genome("neutral-grotesque")
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json")
                      .read_text("utf-8"))
    rows = {r["measure"]: r for r in data if r.get("batch") == "arm-reach"}
    k_col = rows["k_arm_reach_over_leg_reach"]["mean"]
    K_col = rows["K_arm_reach_over_leg_reach"]["classes"]["sans/grotesque"]["mean"]
    params = {
        "tunables.arm_inset": round((1 - k_col) - _neutral("k_arm_reach_over_leg_reach"), 3),
        "tunables.cap_arm_inset": round((1 - K_col) - _neutral("K_arm_reach_over_leg_reach"), 3),
    }
    got = probe_mod.read_build("neutral-grotesque", "grotesque",
                               genome=genome.with_params(params), validate="none")
    assert got["k_arm_reach_over_leg_reach"] == pytest.approx(k_col, abs=0.005)
    assert got["K_arm_reach_over_leg_reach"] == pytest.approx(K_col, abs=0.005)


def test_the_transitional_draft_takes_its_column():
    """Decision 2026-12-14: the draft stood outside one class sd of its
    column and takes it -- the k at the neutral (R0's 72-face mean), the K at
    the serif class's mean -- and its k and K read back within one class sd
    (renderer serif; the slabs stand past the body, so both read long)."""
    from phene_type import api

    genome = api.load_genome(ROOT / "genomes" / "draft" / "serif-transitional.yaml")
    assert "arm_inset" not in genome.tunables
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json")
                      .read_text("utf-8"))
    rows = {r["measure"]: r for r in data if r.get("batch") == "arm-reach"}
    K_col = rows["K_arm_reach_over_leg_reach"]["classes"]["serif"]["mean"]
    assert genome.tunables["cap_arm_inset"].delta == pytest.approx(
        round((1 - K_col) - _neutral("K_arm_reach_over_leg_reach"), 3))
    got = probe_mod.read_build("serif-transitional", "serif", genome=genome)
    for measure, column in (("k_arm_reach_over_leg_reach", rows["k_arm_reach_over_leg_reach"]["mean"]),
                            ("K_arm_reach_over_leg_reach", K_col)):
        sd = rows[measure]["classes"]["serif"]["sd"]
        assert abs(got[measure] - column) < sd, measure


def test_a_heavy_narrow_k_takes_more_than_four_ink_passes(monkeypatch):
    """The ink pass stops at convergence and refuses a glyph that has not
    converged by its cap (``resolve._INK_ITERATIONS``, 8 since 2026-12-14).
    The k's arm placed by its inset at the grotesque column, at the heavy,
    narrow corner of the playground's knobs (weight 1.4, width 0.7, x-height
    362), takes five passes: it builds under the cap and is refused under
    the 4 the cap allowed before."""
    import importlib.util

    from phene_type import api
    from phene_type.resolver import resolve

    spec = importlib.util.spec_from_file_location(
        "arm_reach_playground", ROOT / "site" / "py" / "playground.py")
    playground = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(playground)
    corner = {"playground.weight": 1.4, "widths.scale": 0.7, "metrics.x_height": 362}
    genome = playground._genome("neutral-grotesque", playground._key(corner))
    genome = genome.with_params({"tunables.arm_inset": 0.0,
                                 "tunables.cap_arm_inset": -0.008})
    corpus = api.load_corpus()

    def build():
        return api.build(corpus, genome, renderer="grotesque", seed=0, epoch=0,
                         glyphs=["k"], validate="none")

    assert resolve._INK_ITERATIONS == 8
    build()
    monkeypatch.setattr(resolve, "_INK_ITERATIONS", 4)
    with pytest.raises(resolve.ResolveError, match="did not converge in 4 passes"):
        build()
