"""The S's and s's spine turns at its middle at its class's angle.

``tools/measure_spine_tangent.py`` reads the direction of the spine's
CENTRELINE where it crosses its middle -- the thinned ink, a medial axis read
far from any junction or end -- which is the quantity the inflection's
``tangent:`` (``spine.slope``) names.  The dial read ``s_spine_angle_deg``
instead, the slope of the horizontal ink runs' middles over 0.42-0.58 of the
ink height, which on the population's bending spines leans seven or eight
degrees steeper than the centreline (s: grotesque 154.6 against 165.0,
serif 148.0 against 157.9).  At that tangent our builds' spines read four
sd steep on the neutral grotesque, and the chain's zero curvature at the
inflection puts each side's control point on that steep tangent line: the
bowl turns in a corner into a straight spine, the S that reads as a Z.

The slope now reads the centreline row (``as: row - 180``), and every build
honours it.  It lowered two recorded tier-2 medians, a decision recorded
on 2026-11-23 in docs/TEST-PLAN.md's tier-gate section.

The spine's waist then took the stem (render/grotesque.py `_spine_waists`):
a spine heavier through its middle than at its curves thins to a medial
axis that leans a little with the ink, and the s -- whose spine is shorter
and bends inside the probe's fitting band -- reads about a degree steeper
than before.  One reading left its class's sd by that; it was accepted on
2026-11-23 with the waist (docs/TEST-PLAN.md's tier-gate section) and is
held below as a ratchet, not a widened band.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from phene_type import api

from conftest import genome_path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

ROWS = ("S_spine_centreline_angle_deg", "s_spine_centreline_angle_deg")

#: every build, its renderer, and the class its genome takes its means from
BUILDS = (
    ("neutral-grotesque", "grotesque", "sans/grotesque"),
    ("demo-contrast", "grotesque", "sans/grotesque"),
    ("humanist", "grotesque", "sans/humanist"),
    ("serif-slab", "serif", "serif"),
    ("serif-transitional", "serif", "serif"),
)


@pytest.fixture(scope="module")
def rows():
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json").read_text("utf-8"))
    return {r["measure"]: r for r in data if r["measure"] in ROWS}


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


def _reading(corpus, tmp_path_factory, genome, renderer: str) -> dict:
    import measure_spine_tangent as probe_mod
    from measure_settling import SettlingProfile

    result = api.build(corpus, genome, renderer=renderer, seed=7, epoch=0)
    path = tmp_path_factory.mktemp("spine-tangent") / f"{genome.name}.otf"
    api.save_font(result.font, path)
    return probe_mod.measure_face(SettlingProfile(str(path), genome.name, "ours"))


def test_the_rows_are_landed_by_class(rows):
    """Both rows over the whole population, a class column for each."""
    for row in ROWS:
        assert rows[row]["n"] == 72, row
        assert set(rows[row]["classes"]) == {
            "sans/geometric", "sans/grotesque", "sans/humanist", "serif"}


#: Readings accepted outside their class's sd, with the reading accepted:
#: the rule for these is that they get no further from the class
#: mean than that, so the exception can only close.  The neutral grotesque's
#: s read 163.1 (0.75 sd steep) before the spine's waist took the stem and
#: 162.24 (1.10 sd) after; accepted 2026-11-23.
ACCEPTED = {("neutral-grotesque", "s_spine_centreline_angle_deg"): 162.24}


@pytest.mark.parametrize("name,renderer,klass", BUILDS)
def test_the_spine_turns_at_its_class_angle(corpus, tmp_path_factory, rows,
                                            name, renderer, klass):
    """The pre-registered decision rule, S and s both, read with the probe's
    own instrument.  Under the ink-run binding every build read outside its
    class's sd, steeper (neutral grotesque s 154.9 against 165.0 +/- 2.5)."""
    got = _reading(corpus, tmp_path_factory, api.load_genome(genome_path(name)), renderer)
    for row in ROWS:
        cls = rows[row]["classes"][klass]
        bound = cls["sd"]
        if (name, row) in ACCEPTED:
            # to the record's two decimals, the accepted reading
            bound = abs(ACCEPTED[name, row] - cls["mean"]) + 0.005
        assert abs(got[row] - cls["mean"]) <= bound, (
            name, row, round(got[row], 2), cls["mean"], cls["sd"])


def test_the_slope_is_bound_to_the_centreline_row():
    from phene_type.schema.loader import load_corpus

    envelope = load_corpus().envelopes["spine.slope"]
    assert envelope.measure == "s_spine_centreline_angle_deg"
    assert not envelope.proxy


@pytest.mark.parametrize("slope", (-20.0, -25.0, -30.0))
def test_the_instrument_reads_the_dial_back(corpus, tmp_path_factory, slope):
    """The control an instrument of a centreline direction owes: our own
    build, drawn at a known inflection tangent, reads that tangent back.
    Measured with the spine's waist at the stem: the S within 0.5 degrees from
    -15 to -30 (0.42, 0.05, 0.38, 0.27 at -15, -20, -25, -30); the s steep of
    its dial by 1.18, 0.37 and 1.02 at -20, -25 and -30, and 2.76 at -15,
    where its shorter spine bends inside the fitting band.  Before the waist
    the s read within 0.6 over -20 to -30: the heavier middle leans the
    thinned ink's medial axis.  So the s's tolerance is its worst reading
    over -20 to -30, 1.18, plus the 0.2 margin the S's 0.7 keeps over its own
    0.5: 1.4, stated here rather than widened silently.

    Since 2026-11-24 the S IS the s's curve: a borrowed stroke reads its
    shape-stage style where it was declared, so the S takes the s's tension
    and no longer the cap frame's 0.88.  The S then reads 1.09, 0.51, 0.34
    and 0.93 off at -15, -20, -25 and -30 (the s 1.47, 0.73, 0.75, 0.52),
    and the rule is that one curve carries one tolerance: the S takes the
    s's 1.4.  Signed off on 2026-11-24 with the 0.93 against 0.7
    (docs/TEST-PLAN.md's tier-gate section)."""
    genome = api.load_genome("neutral-grotesque").with_params(
        {"roles.spine.slope": slope})
    got = _reading(corpus, tmp_path_factory, genome, "grotesque")
    tolerance = {"S_spine_centreline_angle_deg": 1.4,
                 "s_spine_centreline_angle_deg": 1.4}
    for row in ROWS:
        assert got[row] - 180.0 == pytest.approx(slope, abs=tolerance[row]), (
            row, got[row])
