"""The double-storey a's hook ends where its class's does.

The hook's end is placed by its TIP -- ``hook.end: {h: ink(dof(hook_tip_inset))}``
-- and the row is the population's own leftmost ink of the hook
(``tools/measure_hook_reach.py``, ``a_hook_tip_inset_over_ink_width``).  It
was placed by the middle of the ink run at the cut's height
(``a_hook_terminal_centre_over_ink_width``), which on a terminal that runs out
nearly level stands far right of the tip, so a build sat on that row while its
hook stopped short: the humanist's read 0.276 of the ink width from the ink
left against its class's 0.082 (sd 0.030, widest 0.136).

The probe's pre-registered decision rule is the bar here: a build honours the
row when its own reading, by the probe's own instrument, lies within its
class's standard deviation of the class mean.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from phene_type import api

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

ROW = "a_hook_tip_inset_over_ink_width"

#: each build that draws the double-storey a, its renderer, and the class
#: its genome takes its means from
BUILDS = (
    ("neutral-grotesque", "grotesque", "sans/grotesque"),
    ("demo-contrast", "grotesque", "sans/grotesque"),
    ("test-double-storey", "grotesque", "sans/grotesque"),
    ("humanist", "grotesque", "sans/humanist"),
)


@pytest.fixture(scope="module")
def row():
    rows = json.loads((ROOT / "refdata" / "wide" / "verdicts.json").read_text("utf-8"))
    return next(item for item in rows if item["measure"] == ROW)


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


def _reading(corpus, tmp_path_factory, name: str, renderer: str) -> dict:
    import measure_hook_reach as probe_mod
    from measure_settling import SettlingProfile

    result = api.build(corpus, api.load_genome(name), renderer=renderer,
                       seed=7, epoch=0)
    path = tmp_path_factory.mktemp("hook-reach") / f"{name}.otf"
    api.save_font(result.font, path)
    return probe_mod.measure_face(SettlingProfile(str(path), name, "ours"))


@pytest.mark.parametrize("name,renderer,klass", BUILDS)
def test_the_hook_tip_lands_in_its_class(corpus, tmp_path_factory, row,
                                         name, renderer, klass):
    """Within one class standard deviation of the class mean, read with the
    probe's own instrument.  Under the run-middle placement the humanist read
    0.276 against 0.082 +/- 0.030."""
    got = _reading(corpus, tmp_path_factory, name, renderer)
    assert ROW in got, (name, got)
    cls = row["classes"][klass]
    assert abs(got[ROW] - cls["mean"]) <= cls["sd"], (
        name, round(got[ROW], 4), cls["mean"], cls["sd"])


def test_the_a_places_its_hook_by_the_tip():
    """The corpus states the end in the ink domain on the tip's row, not on
    the centreline at the run's middle."""
    text = (ROOT / "corpus" / "lowercase" / "a.yaml").read_text("utf-8")
    assert "ink(dof(hook_tip_inset))" in text
    assert "hook_terminal_centre" not in text
