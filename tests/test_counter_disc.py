"""A counter is never sharper than the disc it holds.

``grotesque._Stroke.rounded_rail`` (rule, 2026-12-10): where a rail turns
towards its own white tighter than a disc of ``COUNTER_RADIUS_STEMS`` stems
rolls -- a short quadrant, or a centreline curling tighter than its
half-width, where the offset folds -- the rail is the disc's arc, tangent to
the offset either side.  The radius is the population p05 of the double-storey
a's bowl counter's least radius (``a_counter_least_radius_over_lc_stem``,
``tools/measure_bowl_modulation.py``).

The invariant it holds, from *The slab's a across the weight knob*: on
``serif-slab`` (renderer ``serif``), the a's counter is no sharper at either
end of the playground's weight slider than at the style's own weight.  Read
2026-12-10, seed 0, by the probe's own counter instrument on the renderer's
union before the outline is rounded to whole units: before the rule 0.348
stems at the style's weight and 0.125 at weight 1.4, where the inner rail
folded and the counter took a 28-degree corner; after it 0.526 and 0.525.
The rounded outline reads within about 0.06 stems of the union: integer
handles on short pieces (``hygiene.round_coordinates``) are their own queued
item.
"""
from __future__ import annotations

import dataclasses
import importlib.util
import json
import sys
from functools import lru_cache
from pathlib import Path

import pytest

from phene_type import api, hygiene
from phene_type.render import geom, grotesque

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

ROW = "a_counter_least_radius_over_lc_stem"
STYLE = "serif-slab"
RENDERER = "serif"
#: the share of the style's own reading an end of the slider may read and
#: still be "no sharper": the instrument samples the outline every fortieth
#: of a stem, and the disc's own arc reads within 1% of its radius
ALLOWANCE = 0.98


def _playground():
    spec = importlib.util.spec_from_file_location(
        "counter_disc_playground", ROOT / "site" / "py" / "playground.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@lru_cache(maxsize=1)
def corpus():
    return api.load_corpus()


def _reading(weight: float, stress: float = 0.0, style: str = STYLE) -> float:
    """The a's counter's least radius, in stems, at the weight knob's
    ``weight`` and the genome's ``weights.stress`` at ``stress``."""
    import measure_bowl_modulation as probe_module

    genome = api.load_genome(style)
    if stress:
        genome = dataclasses.replace(genome, weights={**genome.weights,
                                                      "stress": stress})
    if weight != 1.0:
        genome = genome.with_params(
            {path: float(genome.weights[path.split(".")[1]]) * weight
             for path in ("weights.stem", "weights.cap_stem")})
    result = api.build(corpus(), genome, renderer=RENDERER, seed=0, epoch=0,
                       glyphs=["a"])
    drawn = hygiene.union(result.rendered["a"].contours)
    areas = [geom.signed_area(c) for c in drawn]
    outer = max(areas, key=abs)
    holes = [(abs(a), c) for c, a in zip(drawn, areas) if a * outer < 0.0]
    hole = max(holes, key=lambda h: h[0])[1]
    polygon = []
    for p0, p1, p2, p3 in hole:
        for i in range(32):
            t = i / 32.0
            u = 1.0 - t
            polygon.append(tuple(u ** 3 * a + 3 * u * u * t * b + 3 * u * t * t * c
                                 + t ** 3 * d for a, b, c, d in zip(p0, p1, p2, p3)))
    return probe_module.least_radius(polygon, float(genome.weights["stem"]))


@pytest.fixture(scope="module")
def own() -> float:
    return _reading(1.0)


@pytest.mark.parametrize("end", (0, 1), ids=("lightest", "heaviest"))
def test_the_slab_a_counter_is_no_sharper_at_either_end_of_the_weight_slider(own, end):
    weight = _playground().WEIGHT_RANGE[end]
    got = _reading(weight)
    assert got >= ALLOWANCE * own, (
        f"weight {weight}: the a's counter turns at {got:.3f} stems, "
        f"sharper than {own:.3f} at the style's own weight")


def test_the_style_own_counter_turns_no_tighter_than_the_disc(own):
    assert own >= ALLOWANCE * grotesque.COUNTER_RADIUS_STEMS


#: stated stresses: the slab subclass's fitted 3.0 either way, the old-style
#: subclass's 10.8 on the slab, and the transitional subclass's 2.4 on the
#: transitional draft
STRESSED = ((STYLE, 3.0), (STYLE, -3.0), (STYLE, 10.8),
            (str(ROOT / "genomes" / "draft" / "serif-transitional.yaml"), 2.4))


@pytest.mark.parametrize("style, stress", STRESSED,
                         ids=[f"{Path(s).stem}@{v}" for s, v in STRESSED])
def test_the_style_own_counter_holds_its_disc_under_a_stated_stress(style, stress):
    """A tilt does not take the disc away (rule, 2026-12-11): read
    2026-12-11, seed 0, before the rule the slab's a turned at 0.362 stems
    at 3.0 degrees, where its rail's kink at the bowl's left knot joined the
    counter's tight stretch into one whose shared disc did not fit; after it
    0.527, and 0.527 on the transitional draft at 2.4."""
    got = _reading(1.0, stress, style)
    assert got >= ALLOWANCE * grotesque.COUNTER_RADIUS_STEMS, (
        f"stress {stress}: the a's counter turns at {got:.3f} stems, tighter "
        f"than the disc's {grotesque.COUNTER_RADIUS_STEMS}")


def test_the_disc_reads_the_population_row():
    """The constant is the row's p05: inside the row's range, under its mean
    by about 1.6 sd."""
    rows = json.loads((ROOT / "refdata" / "wide" / "verdicts.json").read_text())
    rows = rows["rows"] if isinstance(rows, dict) else rows
    row = next(r for r in rows if r["measure"] == ROW)
    value = grotesque.COUNTER_RADIUS_STEMS
    assert row["min"] <= value <= row["mean"]
    assert abs((row["mean"] - value) / row["sd"] - 1.645) < 0.35
