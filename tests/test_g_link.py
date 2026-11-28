"""The double-storey g's link and loop.

``tools/measure_g_link.py`` reads, on the faces whose g has an eye and a
closed loop, where the loop's ink top stands and so the gap the link spans
down from the eye, how tall the loop and its counter stand, how wide the
loop runs, and how evenly the link carries its weight.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

ROWS = ("g_loop_ink_top_over_x_height", "g_link_gap_over_x_height",
        "g_loop_ink_height_over_x_height",
        "g_loop_counter_height_over_x_height", "g_loop_counter_aspect_ratio",
        "g_loop_ink_width_over_x_height",
        "g_loop_ink_width_over_eye_ink_width",
        "g_link_thickness_min_over_lc_stem",
        "g_link_thickness_max_over_lc_stem")
CLASSES = {"sans/geometric", "sans/grotesque", "sans/humanist", "serif"}


@pytest.fixture(scope="module")
def rows():
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json")
                      .read_text("utf-8"))
    return {r["measure"]: r for r in data}


@pytest.mark.parametrize("row", ROWS)
def test_the_rows_are_landed_by_class(rows, row):
    """Every row reads the closed-loop double-storey faces, by class; the
    settling probe's binocular rows read 46, of which three draw an open
    loop."""
    assert rows[row]["n"] == 43, row
    assert set(rows[row]["classes"]) == CLASSES
    assert rows[row]["n"] < rows["g_counter_ink_bottom_over_x_height"]["n"]


def test_the_loop_starts_above_the_baseline(rows):
    """Every class starts its loop above the baseline, by more than its own
    sd on the sans classes: the link spans less than the eye stands above
    the baseline."""
    top = rows["g_loop_ink_top_over_x_height"]["classes"]
    gap = rows["g_link_gap_over_x_height"]["classes"]
    eye = rows["g_counter_ink_bottom_over_x_height"]["classes"]
    for klass in CLASSES:
        assert top[klass]["mean"] > 0, klass
        assert gap[klass]["mean"] < eye[klass]["mean"], klass
    for klass in ("sans/grotesque", "sans/humanist"):
        assert top[klass]["mean"] > top[klass]["sd"], klass


def test_the_link_thins_in_its_middle(rows):
    """Every class's link is thinner at its least than at its greatest by
    more than the least's own sd: the link carries less than a stem."""
    lo = rows["g_link_thickness_min_over_lc_stem"]["classes"]
    hi = rows["g_link_thickness_max_over_lc_stem"]["classes"]
    for klass in ("sans/grotesque", "sans/humanist", "serif"):
        assert hi[klass]["mean"] - lo[klass]["mean"] > lo[klass]["sd"], klass


#: the builds that draw the double-storey g and the class each takes its
#: means from
DOUBLE_STOREY = {"humanist": "sans/humanist",
                 "test-double-storey": "sans/grotesque"}

#: the rows the loop's row-read top answers (g.yaml's loop box spells its top
#: `ink(dof(g@loop_ink_top))`)
HONOURED = ("g_loop_ink_top_over_x_height", "g_link_gap_over_x_height",
            "g_loop_counter_height_over_x_height")


@pytest.fixture(scope="module")
def readings(tmp_path_factory):
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    import measure_g_link as probe_mod
    from measure_settling import SettlingProfile
    from phene_type import api

    corpus = api.load_corpus()
    out = {}
    for name in DOUBLE_STOREY:
        result = api.build(corpus, api.load_genome(name), renderer="grotesque",
                           seed=7, epoch=0)
        path = tmp_path_factory.mktemp("g") / f"{name}.otf"
        api.save_font(result.font, path)
        out[name] = probe_mod.measure_face(SettlingProfile(str(path), name, "ours"))
    return out


@pytest.mark.parametrize("name", sorted(DOUBLE_STOREY))
@pytest.mark.parametrize("measure", HONOURED)
def test_the_loop_starts_where_its_class_starts_it(rows, readings, name, measure):
    """The decision rule, read with the probe's own instrument (seed 7,
    grotesque renderer).  With the loop's box top on the baseline
    (`top: bottom`) test-double-storey / humanist read loop ink top 0.021 /
    0.022, gap 0.328 / 0.294, loop ink height 0.442 / 0.487, counter height
    0.164 / 0.215 -- 2.6 to 5.3 class sd out; on the row-read top 0.178 /
    0.156, 0.172 / 0.160, 0.599 / 0.621, 0.321 / 0.349.  The loop's ink
    height is read but not held: the loop ends on the genome's descender, and
    test-double-storey's g bottoms at -0.421 of the x-height where its
    class's double-storey faces bottom at -0.395 (sd 0.066), so its 0.599
    stands 1.04 sd over the class's 0.573 (sd 0.025) -- the descender's
    reading, not the loop top's.

    Not held here, and open in PLAN: the link's least thickness (0.978 /
    0.928 of the stem against 0.692 sd 0.149 / 0.681 sd 0.096) -- the link
    is drawn at a stroke's weight and does not thin in its middle -- and
    the grotesque loop counter's aspect (1.645 against 2.073 sd 0.219, -2.0), with
    the g drawn at b's width (loop ink width 0.867 of the x-height against
    0.967 sd 0.075)."""
    entry = rows[measure]["classes"][DOUBLE_STOREY[name]]
    value = readings[name][measure]
    assert abs(value - entry["mean"]) <= entry["sd"], (name, measure, value)
