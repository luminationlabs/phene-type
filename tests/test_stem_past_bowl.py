"""How far a stem's free end stands past where its bowl's outer edge leaves it.

``tools/measure_stem_past_bowl.py`` reads, at a b d's foot and p q's top, the
distance from the stem's own end to where the bowl's outer edge leaves the
stem's side.  The population draws a spur there -- every sans class mean
over half a stem -- where the sans builds draw a stub of a tenth (b d p q)
and a third (a): the nicks the join-nick fill would have bridged the other
way, and the a's nub at its foot.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import measure_stem_past_bowl as probe_mod  # noqa: E402

ROWS = probe_mod.LANDED


@pytest.fixture(scope="module")
def rows():
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json").read_text("utf-8"))
    return {r["measure"]: r for r in data if r["measure"] in ROWS}


def test_the_rows_are_landed_by_class(rows):
    assert set(rows) == set(ROWS)
    for row in ROWS:
        assert rows[row]["n"] >= 50, row
        assert set(rows[row]["classes"]) == {
            "sans/geometric", "sans/grotesque", "sans/humanist", "serif"}


def test_every_sans_class_draws_a_spur_not_a_stub(rows):
    """Every sans class's mean is over half a stem at every site: the bowl's
    outer edge leaves the stem well short of the stem's end."""
    for row in ROWS:
        for klass in ("sans/geometric", "sans/grotesque", "sans/humanist"):
            assert rows[row]["classes"][klass]["mean"] > 0.5, (row, klass)
