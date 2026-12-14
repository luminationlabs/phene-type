"""The R's leg roots along its bowl where its row places it.

A limb that leaves a bowl along its return names its own gap,
``gap: $junction.bowl_limb_gap`` (the R's leg), in place of the shared
``$junction.limb_gap`` the K's and k's legs root on their straight arms
with.  ``tools/generate_genomes.py`` binds the cap-frame value to the class
column of ``R_leg_root_gap_over_cap_stem`` (2026-12-13): where the leg's own
line roots, from the stem's centreline, in capital stems
(``tools/measure_junction_ink.py``, sixth amendment).  A genome stands off
its column only by an override its source states; within one class sd of the
column it stands where it stood, outside one sd it takes the column.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from phene_type import api

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import measure_junction_ink as junction_ink  # noqa: E402

ROW = "R_leg_root_gap_over_cap_stem"

#: where each genome's R's leg roots, in capital stems from the stem's
#: centreline: the grotesque genomes stood outside one class sd of their
#: column at the shared limb gap's 1.95 and take it (2026-12-14, 2.956);
#: the humanist, the slab and the transitional draft stand within one sd
#: and hold the 1.95 they rooted at
BOUND = {"neutral-grotesque": 2.956, "demo-contrast": 2.956,
         "test-single-storey": 2.956, "test-double-storey": 2.956,
         "humanist": 1.95, "serif-slab": 1.95, "serif-transitional": 1.95}


def _load(name):
    if name in api.shipped_genomes():
        return api.load_genome(name)
    return api.load_genome(ROOT / "genomes" / "draft" / f"{name}.yaml")


def _column(style_class: str) -> float:
    rows = json.loads((ROOT / "refdata" / "wide" / "verdicts.json").read_text("utf-8"))
    row = next(r for r in rows if r["measure"] == ROW)
    return float(row["classes"][style_class]["mean"])


@pytest.mark.parametrize("name", sorted(BOUND))
def test_each_genome_roots_the_leg_at_its_bound_gap(name):
    genome = _load(name)
    assert genome.cap_roles["junction"]["bowl_limb_gap"] == pytest.approx(BOUND[name])


def test_the_r_names_the_gap_of_a_limb_leaving_a_bowl():
    corpus = api.load_corpus()
    letter = corpus.characters["R"]
    for alternate in letter.alternates.values():
        meets = [m for m in alternate.edges["leg"].meets if m.seat == "along"]
        assert [m.gap for m in meets] == ["$junction.bowl_limb_gap"]


def test_the_gap_moves_the_r_alone_and_the_row_reads_it_back():
    """The grotesque genome roots its leg at its class's column, which the
    row's instrument reads back within the control's 0.10 stems; at the 1.95
    the shared limb gap gave it, only the R differs."""
    corpus = api.load_corpus()
    genome = api.load_genome("neutral-grotesque")
    column = round(_column(genome.style_class), 3)
    assert genome.cap_roles["junction"]["bowl_limb_gap"] == pytest.approx(column)
    bound = api.build(corpus, genome, renderer="grotesque", seed=7, epoch=0)
    shared = api.build(corpus, genome.with_params(
        {"cap_roles.junction.bowl_limb_gap": 1.95}),
        renderer="grotesque", seed=7, epoch=0)
    assert sorted(n for n in bound.outlines
                  if bound.outlines[n] != shared.outlines.get(n)) == ["R"]
    got = junction_ink.read_root_ours("neutral-grotesque", "grotesque")
    assert got[ROW] == pytest.approx(column, abs=junction_ink.ROOT_CONTROL_STEMS)
