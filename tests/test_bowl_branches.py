"""Where a bowl branches from its stem, our ink is the population's -- read on
the population's own instrument.

TEST-PLAN section b gates every junction of our builds on a window centred
on the DECLARED node over the through-stroke's window far from any node,
and its branch band was read on the population's arches.  At a bowl's
branch that window reads low by construction -- a's bowl.top 0.9498
against the band's 0.95 floor (2026-09-24), pinned as a bookmark in
tests/test_grotesque.py -- and the question that number asks is answered
here on the instrument the population was read with:
``tools/measure_bowl_density.py``'s, the same window centred on the
SKELETON's meeting over the stem's window at its point farthest from any
node, applied to our own shipped build exactly as it was applied to the 72
faces.  On it our a reads 1.139 where the population reads 1.107 (69 faces,
1.01 to 1.35), and b d p q's tops and feet 1.15 to 1.27 where the
population reads 1.20 to 1.24 (59 to 66 faces, 1.04 to 1.42): our bowl
branches carry the population's ink, and no fill is owed there.  The
renderer's relief at those seated arrivals moves the reading by 0.03
(1.139 -> 1.165 with it off), inside the population's own spread.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from phene_type import api
from phene_type.build.otf import save

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

SITES = ("a_bowl_top", "b_bowl_top", "b_bowl_foot", "d_bowl_top", "d_bowl_foot",
         "p_bowl_top", "p_bowl_foot", "q_bowl_top", "q_bowl_foot")


@pytest.fixture(scope="module")
def ours(tmp_path_factory):
    """The shipped neutral grotesque, read through the population's reader."""
    import measure_bowl_density as probe_mod
    import measure_wide as mw

    corpus = api.load_corpus()
    genome = api.load_genome("neutral-grotesque")
    result = api.build(corpus, genome, renderer="grotesque")
    path = tmp_path_factory.mktemp("bowl") / "neutral-grotesque.otf"
    save(result.font, str(path))
    profile = mw.WideProfile(str(path), "ours", "sans/grotesque", None)
    return probe_mod.measure_face(profile)


@pytest.fixture(scope="module")
def population():
    rows = json.loads((ROOT / "refdata" / "wide" / "verdicts.json").read_text("utf-8"))
    return {row["measure"]: row for row in rows if row.get("batch") == "bowl-density"}


def test_every_bowl_branch_is_read_on_our_build_too(ours):
    """The reader finds the same nine sites on our build as on a face: two
    meetings between the baseline and the x-height on b d p q and on a."""
    assert set(ours) == {f"{site}_density_ratio" for site in SITES}


@pytest.mark.parametrize("site", SITES)
def test_a_bowl_branch_carries_the_population_s_ink(ours, population, site):
    """Within the population's own range at every site, and within two of its
    standard deviations of its mean -- the same instrument on both."""
    row = population[f"{site}_density_ratio"]
    value = ours[f"{site}_density_ratio"]
    assert row["min"] <= value <= row["max"], (site, value, row["min"], row["max"])
    assert abs(value - row["mean"]) <= 2.0 * row["sd"], (site, value, row["mean"], row["sd"])
