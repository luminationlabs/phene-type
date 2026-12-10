"""R's, P's, D's and B's `round_bowl`: the bowl's level runs end partway across
the counter, the share a freedom on tools/measure_cap_bowl.py's counter-top
rows; B's waist point, where its bowls part, stands partway across by a share
of its own on the upper counter's bottom row.

The corpus describes both forms -- ``plain`` (the default: the level runs end
one class crown step past the frame's centre) and ``round_bowl``.  No style
that does not assert the tag draws anything differently; serif-slab asserts it
and reads its six slab faces' medians back off its own build.
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

import pytest

from phene_type import api

from conftest import every_genome, genome_path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))


def test_the_corpus_states_the_round_bowl_and_keeps_the_plain_default():
    corpus = api.load_corpus()
    for name in ("R", "P", "D", "B"):
        letter = corpus.characters[name]
        assert letter.default == "plain"
        assert set(letter.alternates) == {"plain", "round_bowl"}
        assert letter.alternates["round_bowl"].tags == ("round_bowl",)


def test_only_the_slab_genome_asserts_the_round_bowl():
    """Of every genome in the tree, shipped or draft, serif-slab alone
    asserts the tag, wherever it stands."""
    asserting = {name for name in every_genome()
                 if "round_bowl" in api.load_genome(genome_path(name)).alternates}
    assert asserting == {"serif-slab"}


@pytest.fixture(scope="module")
def slab_readings():
    import measure_cap_bowl as m
    return m.measure_build(m.build_ours(genome_path("serif-slab"), "serif"))


@pytest.mark.parametrize("row,median", [
    ("R_bowl_counter_top_straight_over_reach", 0.5474),
    ("P_bowl_counter_top_straight_over_reach", 0.5152),
    ("D_bowl_counter_top_straight_over_reach", 0.3993),
    ("B_upper_bowl_counter_top_straight_over_reach", 0.5574),
    ("B_upper_bowl_counter_bottom_straight_over_reach", 0.5381)])
def test_the_slab_counter_reads_its_subclass_median(slab_readings, row, median):
    """The share is the value at which the probe reads the six slab faces'
    median back off the slab build, to within half a hundredth of the reach."""
    got = slab_readings[row]
    assert abs(got - median) <= 0.005, (row, got, median)
