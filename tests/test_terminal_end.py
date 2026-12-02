"""Where the open digits' free strokes end, on our builds against their class.

``tools/measure_terminal_end.py`` reads the middle of each free stroke's cut
-- the centreline end the corpus's node names -- over the population, on
lining figures.  The six's head, the nine's tail, the five's tail and the
three's two arcs are placed on those rows (the five's and the three's
heights; their h stay on their cut rows, which the resolver's body box
holds), and an end within half a stroke of its own
extreme waypoint's line takes the extreme's place
(``resolve._end_at_its_extreme``).  Which ends that reaches is decided by
where the class ends them, and nothing else: the humanist and serif classes
end the six at the top and the nine at the baseline, so theirs draw open;
the humanist five ends above its bowl's bottom (0.126 of cap, sd 0.054), so
its bowl still turns through the bottom and rises to the end.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from phene_type import api

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

ROWS = ("six_head_end_h_over_ink_width", "six_head_end_v_over_cap_height",
        "nine_tail_end_h_over_ink_width", "nine_tail_end_v_over_cap_height",
        "five_tail_end_h_over_ink_width", "five_tail_end_v_over_cap_height",
        "three_upper_end_h_over_ink_width", "three_upper_end_v_over_cap_height",
        "three_lower_end_h_over_ink_width", "three_lower_end_v_over_cap_height")
#: the rows the corpus places an end on: all but the five's and the three's
#: h, which stay on their cut rows
PLACED = tuple(r for r in ROWS if not r.endswith("_end_h_over_ink_width")
               or r.startswith(("six_", "nine_")))


@pytest.fixture(scope="module")
def classes():
    rows = json.loads((ROOT / "refdata" / "wide" / "verdicts.json").read_text("utf-8"))
    return {r["measure"]: r["classes"] for r in rows if r["measure"] in ROWS}


def _reading(tmp_path_factory, name: str) -> dict:
    import measure_terminal_end as probe_mod
    from measure_settling import SettlingProfile

    result = api.build(api.load_corpus(), api.load_genome(name),
                       renderer="grotesque", seed=7, epoch=0)
    path = tmp_path_factory.mktemp("terminal-end") / f"{name}.otf"
    api.save_font(result.font, path)
    return probe_mod.measure_face(SettlingProfile(str(path), name, "ours"))


def test_the_neutral_grotesque_ends_inside_its_class(tmp_path_factory, classes):
    got = _reading(tmp_path_factory, "neutral-grotesque")
    for row in ROWS:
        cls = classes[row]["sans/grotesque"]
        assert abs(got[row] - cls["mean"]) <= cls["sd"], (row, got[row], cls)


def test_the_humanist_ends_inside_its_class(tmp_path_factory, classes):
    """The pre-registered decision rule, on every row the corpus places an
    end on.  Until 2026-11-23 the six ended at 0.767 of cap (3.3 class sd
    low) and the nine at 0.231 (2.5 sd high)."""
    got = _reading(tmp_path_factory, "humanist")
    for row in PLACED:
        cls = classes[row]["sans/humanist"]
        assert abs(got[row] - cls["mean"]) <= cls["sd"], (row, got[row], cls)


def _path(glyph, edge: str) -> list[tuple[float, float]]:
    """The edge's constructed centreline, sampled."""
    from phene_type.resolver.geometry import cubic_point

    return [cubic_point(cubic, step / 32.0)
            for segment in glyph.segments if segment.parent_edge == edge
            for cubic in segment.centerline for step in range(33)]


def _end(glyph, node: str) -> tuple[float, float]:
    return next(t.position for t in glyph.terminals if t.id == node)


@pytest.mark.parametrize("genome,opens", [
    ("humanist", True), ("draft/serif-slab", True),
    ("draft/serif-transitional", True), ("neutral-grotesque", False)])
def test_an_end_at_its_class_extreme_is_the_extreme(genome, opens):
    """Where the class ends the six's head at the top and the nine's tail at
    the baseline, the stroke's extreme IS its end -- no turn through the
    frame's limit and back.  The grotesque class ends both well inside, and
    its strokes keep the turn."""
    folder = "genomes/draft" if genome.startswith("draft/") else "genomes/shipped"
    path = ROOT / folder / f"{genome.split('/')[-1]}.yaml"
    resolved = api.resolve(api.load_corpus(), api.load_genome(path), seed=7)
    glyphs = resolved.glyphs
    six, nine = glyphs["six"], glyphs["nine"]
    top = max(y for _, y in _path(six, "arc"))
    bottom = min(y for _, y in _path(nine, "arc"))
    six_end, nine_end = _end(six, "start")[1], _end(nine, "end")[1]
    if opens:
        assert top == pytest.approx(six_end, abs=1.0)
        assert bottom == pytest.approx(nine_end, abs=1.0)
    else:
        assert top > six_end + 10.0
        assert bottom < nine_end - 10.0


def test_the_humanist_five_keeps_its_turn():
    """The humanist class ends the five's tail ABOVE its bowl's bottom line
    (its five rise, end over the lowest ink, averages 1.1 stems), so the bowl
    turns through the bottom and comes up to the end.  The rule reached it
    while the five's height read a row two old-style faces pulled down."""
    resolved = api.resolve(api.load_corpus(), api.load_genome("humanist"), seed=7)
    five = resolved.glyphs["five"]
    bottom = min(y for _, y in _path(five, "bowl"))
    assert bottom < _end(five, "end")[1] - 10.0
