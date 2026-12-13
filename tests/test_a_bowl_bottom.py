"""The double-storey a's bowl bottom stands on its class's row.

The bottom waypoint of the a's bowl (``dof(bowl_bottom_control)``) is bound
``measured: row(a_bowl_bottom_skeleton_centre_over_ink_width), by: class,
correction: genome`` (2026-12-11): the column at which the bowl's centreline
is lowest, over the ink width, read per style class (grotesque 0.400,
humanist 0.403, geometric 0.466, serif 0.346), and a genome may hold its own
class's column off by a ``tunables:`` delta its source spec states and
reasons.  Before, the waypoint was one authored control, 0.40 on every
style.  The row's own instrument (``tools/measure_ledger_offsets.py``,
``p_a_bowl_bottom``) reads that waypoint back off our builds within 0.002.
"""
from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from phene_type import api
from phene_type.model.description import TunableSetting
from phene_type.render import grotesque

ROOT = Path(__file__).resolve().parents[1]
ROW = "a_bowl_bottom_skeleton_centre_over_ink_width"
DIAL = "bowl_bottom_control"


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


def _load(name):
    if name in api.shipped_genomes():
        return api.load_genome(name)
    return api.load_genome(ROOT / "genomes" / "draft" / f"{name}.yaml")


def _bound(corpus, genome) -> float:
    column = float(corpus.observations.get(ROW).columns[genome.style_class])
    setting = genome.tunables.get(DIAL)
    return column + (setting.delta if setting is not None else 0.0)


#: where each genome's waypoint stands, over the a's ink width
BOUND = {"neutral-grotesque": 0.400, "demo-contrast": 0.400,
         "test-double-storey": 0.400, "humanist": 0.400,
         # each stood off the serif column by more than one class sd (the
         # slab +1.8, the draft +1.9) and takes it
         "serif-slab": 0.346, "serif-transitional": 0.346}


@pytest.mark.parametrize("name", sorted(BOUND))
def test_each_genome_places_the_bottom_at_its_bound_value(corpus, name):
    assert _bound(corpus, _load(name)) == pytest.approx(BOUND[name], abs=1e-9)


def _bottom_over_width(corpus, genome) -> float:
    """The bowl centreline's lowest point, from the a's ink left, over its
    ink width, read off the resolver's strokes and the built outline."""
    renderer = genome.renderer
    result = api.build(corpus, genome, renderer=renderer, seed=0, epoch=0,
                       glyphs=["a"])
    xs = [p[0] for contour in result.outlines["a"] for seg in contour
          for p in (seg[0], seg[3])]
    from phene_type.build.driver import inject_renderer_params
    glyph = inject_renderer_params(result.resolved["a"], genome, renderer)
    bowl = next(s for s in grotesque._build_strokes(glyph).values()
                if s.segment.role == "bowl")
    lowest = min((bowl.centre(k / 400) for k in range(401)), key=lambda p: p[1])
    return (lowest[0] - min(xs)) / (max(xs) - min(xs))


def test_the_dial_moves_the_bottom_by_its_delta(corpus):
    """The resolver reads the genome's delta off the class column: a delta of
    +0.054 over the serif column (the slab's hold of 0.40 until 2026-12-13)
    stands the bottom 0.054 of the ink width further right than the column
    itself does, and the slab with no delta stands on the column."""
    genome = api.load_genome("serif-slab")
    column = _bottom_over_width(corpus, genome)
    held = _bottom_over_width(corpus, dataclasses.replace(genome, tunables={
        **genome.tunables, DIAL: TunableSetting(delta=0.054, source="+0.054")}))
    assert held - column == pytest.approx(0.054, abs=0.004)
    assert column == pytest.approx(0.346, abs=0.005)
    assert held == pytest.approx(0.40, abs=0.005)
