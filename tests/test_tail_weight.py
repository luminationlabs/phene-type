"""How heavy a tail is through its turn.

``tools/measure_tail_weight.py`` walks a tail's outer edge down from the
plain stroke above its turn and reads the stroke's thickness along the
edge's inward normal where the edge first runs at 45 degrees and where it
first runs horizontal: over the face's stem, and over the same reading on
the face's round (the o's, or the O's for a capital-framed site, lower right
quadrant).  The sites are named by structure: the single-storey g's, the j's
and the y's tails, the t's foot, the J's hook, and the comma's and question
mark's tails at 45 degrees.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANS = ("sans/geometric", "sans/grotesque", "sans/humanist")

#: the hooks whose turn runs through the horizontal on most faces
BOTTOMS = ("g_tail_weight_bottom_over_o_bottom",
           "j_tail_weight_bottom_over_o_bottom",
           "J_tail_weight_bottom_over_O_bottom")


@pytest.fixture(scope="module")
def rows():
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json")
                      .read_text("utf-8"))
    return {r["measure"]: r for r in data if r.get("batch") == "tail-weight"}


def test_the_probe_lands_its_rows(rows):
    """Twenty-eight rows: four per hook, two for each tail that does not run
    horizontal, and the round's own four."""
    assert len(rows) == 28
    assert rows["g_tail_weight_45_over_lc_stem"]["n"] == 26
    assert rows["J_tail_weight_45_over_cap_stem"]["n"] == 72
    assert rows["o_round_weight_bottom_over_lc_stem"]["n"] == 72


@pytest.mark.parametrize("row", BOTTOMS)
def test_a_sans_tail_bottom_is_as_heavy_as_the_round(rows, row):
    """The pre-registered rule's reading: in every sans class a tail's bottom
    reads 1 of the round's bottom within the class's sd -- the round's
    weight, not the stem's, which would read 1 / bowl.weight."""
    for klass in SANS:
        cell = rows[row]["classes"][klass]
        assert abs(cell["mean"] - 1.0) <= cell["sd"], (klass, cell)


def test_the_round_bottom_thins_with_the_class_contrast(rows):
    """The round the tails are read against thins at its bottom as the
    class's contrast rises: serif under every sans class."""
    classes = rows["o_round_weight_bottom_over_lc_stem"]["classes"]
    assert classes["serif"]["mean"] < min(classes[k]["mean"] for k in SANS)


def test_a_tail_leaves_its_stem_at_the_stem_and_bottoms_at_the_round():
    """The weight law's tail: the stem's weight where it runs vertical, the
    round's where it runs horizontal (ARCHITECTURE §7.2)."""
    from phene_type.model.weight import WeightLaw

    law = WeightLaw(stem=100.0, contrast=0.52, bowl_weight=1.112,
                    crossbar_weight=0.54, shoulder_taper=0.8)
    assert law.weight("tail", 90.0) == pytest.approx(law.weight("stem", 90.0))
    assert law.weight("tail", 0.0) == pytest.approx(law.weight("bowl", 0.0))


@pytest.fixture(scope="module")
def contrasted():
    from phene_type.resolver.resolve import resolve_with_diagnostics
    from phene_type.schema.loader import genome_root, load_corpus, load_genome

    genome = load_genome(genome_root() / "demo-contrast.yaml")
    return resolve_with_diagnostics(load_corpus(), genome, genome.seed).glyphs


@pytest.mark.parametrize("glyph", ("g", "J", "j", "t"))
def test_a_stem_that_turns_into_a_tail_stays_plumb(contrasted, glyph):
    """The stem's centreline stands at one column from its top to the node
    it hands its tail at, on the most contrasted build: a tail heavier than
    its stem at the join would move the node the two share on a frame limit
    inboard of the stem's top."""
    xs = [point[0] for segment in contrasted[glyph].segments
          if segment.role == "stem"
          for cubic in segment.centerline for point in (cubic[0], cubic[3])]
    assert max(xs) - min(xs) < 1e-6, (glyph, min(xs), max(xs))
