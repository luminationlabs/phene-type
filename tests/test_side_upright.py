"""How long the six's and nine's sides stand upright before they turn.

``tools/measure_side_upright.py`` reads, on the ink, how far the six's left
outer edge carries within 0.05 of the ink width of its own extreme, walking
up toward the crown, and the nine's right edge walking down toward the
bottom -- the nine read as the six turned half round.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

ROWS = ("six_side_upright_over_ink_height", "nine_side_upright_over_ink_height")

#: where the nine's right outer edge stands widest (tools/measure_shape_quality.py),
#: the height nine.yaml states its side's extreme at (`nine@arc_widest`)
NINE_WIDEST = "nine_outer_extreme_v_over_ink_height"


@pytest.fixture(scope="module")
def rows():
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json").read_text("utf-8"))
    return {r["measure"]: r for r in data if r["measure"] in ROWS + (NINE_WIDEST,)}


def test_the_rows_are_landed_by_class(rows):
    for row in ROWS:
        assert rows[row]["n"] >= 70, row
        assert set(rows[row]["classes"]) == {
            "sans/geometric", "sans/grotesque", "sans/humanist", "serif"}


def test_the_two_sides_stand_alike(rows):
    """The six's side and the nine's, turned half round, carry upright as
    far as each other, class by class, to within either row's sd."""
    six, nine = (rows[r]["classes"] for r in ROWS)
    for klass, a in six.items():
        b = nine[klass]
        assert abs(a["mean"] - b["mean"]) < min(a["sd"], b["sd"]), klass


#: every shipped build and the class its genome takes its means from
SHIPPED = {"neutral-grotesque": "sans/grotesque", "demo-contrast": "sans/grotesque",
           "test-single-storey": "sans/grotesque",
           "test-double-storey": "sans/grotesque", "humanist": "sans/humanist"}


@pytest.fixture(scope="module")
def readings(tmp_path_factory):
    import measure_shape_quality as widest_mod
    import measure_side_upright as probe_mod
    from measure_settling import SettlingProfile
    from phene_type import api

    corpus = api.load_corpus()
    out = {}
    for name in SHIPPED:
        result = api.build(corpus, api.load_genome(name), renderer="grotesque",
                           seed=7, epoch=0)
        path = tmp_path_factory.mktemp("sides") / f"{name}.otf"
        api.save_font(result.font, path)
        profile = SettlingProfile(str(path), name, "ours")
        out[name] = probe_mod.measure_face(profile)
        out[name][NINE_WIDEST] = widest_mod.measure_face(profile)[NINE_WIDEST]
    return out


@pytest.mark.parametrize("name", sorted(SHIPPED))
@pytest.mark.parametrize("measure", ROWS)
def test_each_side_stands_as_its_class(rows, readings, name, measure):
    """The decision rule, read with the probe's own instrument (seed 7,
    grotesque renderer).  The six's arc standing its crown quadrant on its own side
    extreme (`arc_widest`) and leaving its loop at the loop's side: six
    0.711 on the neutral grotesque and both test builds, 0.721
    demo-contrast, 0.663 humanist -- where the quadrant stood on the joint and
    the joint above the loop's side read 0.567, 0.577 and 0.548, the
    grotesque-class sixes two class sd short.  The nines read 0.702, 0.706
    and 0.620 while their tail turned under from the joint; turning from
    their side's own extreme (`nine@arc_widest`) with the bottom at its
    row-read column (`arc_bottom`), 0.726 (neutral and test builds), 0.730
    demo-contrast, 0.649 humanist."""
    cls = rows[measure]["classes"][SHIPPED[name]]
    got = readings[name][measure]
    assert abs(got - cls["mean"]) <= cls["sd"], (name, got, cls["mean"], cls["sd"])


@pytest.mark.parametrize("name", sorted(SHIPPED))
def test_each_nine_stands_widest_as_its_class(rows, readings, name):
    """The decision rule on where the nine's right side stands widest, read
    with the row's own instrument (seed 7, grotesque renderer).  The tail
    turning under from the joint stood it at 0.621 on the neutral grotesque
    and both test builds and 0.630 demo-contrast, against a grotesque class
    0.533 sd 0.080 -- more than a class sd low on the glyph -- and 0.648
    humanist (0.596 sd 0.060).  Stated as a waypoint on the frame's side at
    the class's height (`nine@arc_widest`): 0.529 (all four grotesque-class
    builds) and 0.593 humanist."""
    cls = rows[NINE_WIDEST]["classes"][SHIPPED[name]]
    got = readings[name][NINE_WIDEST]
    assert abs(got - cls["mean"]) <= cls["sd"], (name, got, cls["mean"], cls["sd"])
