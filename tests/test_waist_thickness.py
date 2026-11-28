"""How thick the B's waist is against its own outer bars.

``tools/measure_waist_thickness.py`` reads the vertical ink between the B's
two counters over the mean of its top and bottom bars at the same cuts, so a
waist both bowls share as one bar of the glyph's horizontal weight reads 1
and two bars stacked a gap apart read more.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pytest

from phene_type import api

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

ROW = "B_waist_thickness_ratio"


@pytest.fixture(scope="module")
def row():
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json").read_text("utf-8"))
    return next(r for r in data if r["measure"] == ROW)


def test_the_row_is_landed_by_class(row):
    assert row["n"] == 72
    assert set(row["classes"]) == {
        "sans/geometric", "sans/grotesque", "sans/humanist", "serif"}


def test_the_population_draws_one_waist_bar(row):
    """The finding the shared-waist rule rests on: in every class the B's
    waist is one bar of the outer bars' weight -- each class mean within
    0.1 of 1, and no face's waist reads as much as two bars stacked half a
    bar apart (1.5)."""
    for klass, cls in row["classes"].items():
        assert abs(cls["mean"] - 1.0) < 0.1, (klass, cls["mean"])
    assert row["max"] < 1.5


#: every shipped build and the class its genome takes its means from
SHIPPED = {"neutral-grotesque": "sans/grotesque", "demo-contrast": "sans/grotesque",
           "test-single-storey": "sans/grotesque",
           "test-double-storey": "sans/grotesque", "humanist": "sans/humanist"}


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


@pytest.mark.parametrize("name", sorted(SHIPPED))
def test_each_build_draws_one_waist_bar(corpus, tmp_path_factory, row, name):
    """The decision rule, read with the probe's own instrument (seed 7,
    grotesque renderer): every build's B lies within its class's sd.
    Measured: 1.012 on the four grotesque-class builds, 0.998 humanist --
    where two stacked bars read 1.46-1.67."""
    import measure_waist_thickness as probe_mod
    from measure_settling import SettlingProfile

    result = api.build(corpus, api.load_genome(name), renderer="grotesque",
                       seed=7, epoch=0)
    path = tmp_path_factory.mktemp("waist") / f"{name}.otf"
    api.save_font(result.font, path)
    got = probe_mod.measure_face(SettlingProfile(str(path), name, "ours"))[ROW]
    cls = row["classes"][SHIPPED[name]]
    assert abs(got - cls["mean"]) <= cls["sd"], (name, got, cls["mean"], cls["sd"])


def _parent(segment_id: str) -> str:
    return segment_id.split("#")[0]


def _crosswise_meetings(glyph):
    """``(through edge, position)`` for each junction where a stroke leaves a
    through-stroke ACROSS it (more than 45 degrees off its direction)."""
    out = []
    for junction in glyph.junctions:
        if junction.kind not in ("branch", "tee"):
            continue
        ends = {}
        for member in junction.members:
            ends.setdefault(_parent(member.segment), []).append(member)
        through = [edge for edge, members in ends.items()
                   if {m.which_end for m in members} == {"start", "end"}]
        if len(through) != 1:
            continue
        axis = ends[through[0]][0].tangent_deg
        for edge, members in ends.items():
            if edge == through[0]:
                continue
            for member in members:
                off = abs((member.tangent_deg - axis + 90.0) % 180.0 - 90.0)
                if off > 45.0:
                    out.append((through[0], junction.position))
    return out


@pytest.mark.parametrize("name", sorted(SHIPPED))
def test_no_two_meetings_stack_on_one_stroke(corpus, name):
    """The shared-waist rule (DESCRIPTION-SPEC §3.3, one meeting one
    stroke), read on every glyph of every shipped build: where strokes
    leave one through-stroke across it, two such meetings are one node or
    at least a stroke width apart -- never a lattice step apart, which draws
    two bars stacked into one thick one (the B before the rule: its bowls
    left the stem 34.6 units apart under a 76-unit bar).  The double-storey
    a's bowl leaves its stem ALONG it, 52 units between top and foot, and
    is not a crosswise meeting."""
    resolved = api.resolve(corpus, api.load_genome(name), seed=7)
    stacked = []
    for glyph_name, glyph in resolved.glyphs.items():
        stem = float(glyph.style.stem_width)
        meetings = _crosswise_meetings(glyph)
        for i, (edge_a, at_a) in enumerate(meetings):
            for edge_b, at_b in meetings[i + 1:]:
                gap = math.dist(at_a, at_b)
                if edge_a == edge_b and 1e-6 < gap < stem:
                    stacked.append((glyph_name, edge_a, round(gap, 1)))
    assert not stacked, stacked
