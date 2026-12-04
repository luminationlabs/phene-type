"""The s and the S stand upright as their dials turn.

``tools/measure_spine_lean.py`` reads a letter's lean as the offset between
its upper and lower halves' ink extents, over the ink width: positive when
the upper half stands to the right.  The s's halves are its two bowls, each
running from a side to a terminal, so the reading moves wherever one of the
four ends moves against the others.

Before the upper side was placed on its INK row, it was the one end of the
four stated on the centreline: its centreline stood at the skeleton row's
0.1447 of the width while both terminals and the lower side stood on the
frame's limits by their ink.  So its ink stood a half stroke inside that
fraction, and the weight and the width moved it alone: on the neutral
grotesque the s read +3.9 class sd at a weight of 0.4 and -0.0 at 1.4, and
+0.5 to +2.5 sd across the width's slider; the S the same.  With the side's
ink at ``s_upper_bowl_inboard_over_ink_width`` the reading is the same at
every weight and width.

Genome, renderer and seed are pinned: ``neutral-grotesque``, ``humanist``
and ``demo-contrast`` under ``grotesque``, seed 7.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from phene_type import api

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

ROWS = ("S_halves_offset_over_ink_width", "s_halves_offset_over_ink_width")
RENDERER = "grotesque"
SEED = 7

#: the three genomes and the class each takes its means from
GENOMES = (
    ("neutral-grotesque", "sans/grotesque"),
    ("humanist", "sans/humanist"),
    ("demo-contrast", "sans/grotesque"),
)

#: Readings outside their class's sd somewhere on the sweeps, with the worst
#: reading held: they may come toward the class mean and never go further.
#: Before the side took its ink row, at the style's own values, the s read
#: 1.55 sd (grotesque styles) and 1.66 (humanist), the S 1.83 and 1.80, and
#: across the sweeps up to 3.9; now the worst of the sweeps is the reading
#: held here, 1.12 sd (grotesque s), 1.27 and 1.45 (humanist s and S).  What
#: was left is the upper terminal's reach.  On the grotesque styles it now
#: stands its class's inset inside the right limit
#: (``s_upper_terminal_inset_over_ink_width``, 2026-12-03) and every reading
#: of the sweeps is inside the class's sd; the humanist holds its terminal on
#: the limit (its source's R5 override: at its class's reach its s and S
#: mouths fall to -2.6 and -2.3 sd), so its two readings stay held.
#: Accepted 2026-12-02.
HELD = {("humanist", "s_halves_offset_over_ink_width"): 0.0170,
        ("humanist", "S_halves_offset_over_ink_width"): 0.0168}

#: Each dial alone at the ends of its slider, and the weight with the width
#: and with the x-height at the corners: the settings that moved the lean.
#: The weight multiplies both stem weights, as the playground's knob does.
#: ``roles.aperture.openness`` has its own slider below.
SWEEPS = (
    {},
    {"weight": 0.4}, {"weight": 0.7}, {"weight": 1.4},
    {"widths.scale": 0.7}, {"widths.scale": 1.3},
    {"metrics.x_height": 0.7}, {"metrics.x_height": 1.3},
    {"width": 0.7}, {"width": 1.3},
    {"roles.spine.slope": -34.0}, {"roles.spine.slope": -11.1},
    {"roles.spine.tension": 0.597}, {"roles.spine.tension": 0.704},
    {"weight": 0.4, "widths.scale": 1.3}, {"weight": 1.4, "widths.scale": 0.7},
    {"weight": 0.4, "metrics.x_height": 1.3},
    {"weight": 1.4, "metrics.x_height": 0.7},
)


@pytest.fixture(scope="module")
def rows():
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json")
                      .read_text("utf-8"))
    return {r["measure"]: r for r in data if r["measure"] in ROWS}


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


class _Face:
    """The probe's view of one saved build: ``cg(ch)``, as the population's."""

    def __init__(self, path):
        from fontTools.ttLib import TTFont
        from measure_wide import CleanGeometry

        font = TTFont(path)
        self._set = font.getGlyphSet()
        self._cmap = font.getBestCmap()
        self._geometry = CleanGeometry

    def cg(self, ch):
        return self._geometry(self._set, self._cmap[ord(ch)])


def _genome(name: str, setting: dict):
    base = api.load_genome(name)
    params = {}
    for key, value in setting.items():
        if key == "weight":
            params["weights.stem"] = base.weights["stem"] * value
            params["weights.cap_stem"] = base.weights["cap_stem"] * value
        elif key == "metrics.x_height":
            params[key] = base.metrics["x_height"] * value
        elif key == "width":
            # the per-letter widths: the s is the n's width, the S its own
            # or the capitals' upright cluster
            params["widths.n@width"] = base.widths["n@width"] * value
            cap = "S@width" if "S@width" in base.widths else "cap_upright"
            params[f"widths.{cap}"] = base.widths[cap] * value
        else:
            params[key] = value
    return base.with_params(params)


def _reading(corpus, tmp_path, genome) -> dict | None:
    """The probe's readings on one build, or ``None`` where the engine
    refuses the letters (a refusal is allowed; drawing them leaning is not).
    The humanist refuses its s at weight 1.4 with the x-height at 0.7, its
    counter closed, before and after the side took its ink row."""
    import measure_spine_lean as probe_mod
    from phene_type.model.errors import PheneTypeError

    try:
        result = api.build(corpus, genome, renderer=RENDERER, seed=SEED,
                           epoch=0, glyphs=["s", "S"])
    except PheneTypeError:
        return None
    path = tmp_path / "lean.otf"
    api.save_font(result.font, path)
    return probe_mod.measure_face(_Face(str(path)))


#: How far each terminal stands inside the opposite bowl's extreme: the two
#: quantities the offset is made of, landed beside it.
INSET_ROWS = ("S_lower_terminal_inset_over_ink_width",
              "S_upper_terminal_inset_over_ink_width",
              "s_lower_terminal_inset_over_ink_width",
              "s_upper_terminal_inset_over_ink_width")


def test_the_rows_are_landed_by_class():
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json")
                      .read_text("utf-8"))
    rows = {r["measure"]: r for r in data}
    for row in ROWS + INSET_ROWS:
        assert rows[row]["n"] == 72, row
        assert set(rows[row]["classes"]) == {
            "sans/geometric", "sans/grotesque", "sans/humanist", "serif"}


def _outside(corpus, tmp_path, rows, name, klass, settings) -> list:
    """Every reading outside its class band (or past its held reading)
    over ``settings``."""
    out = []
    for setting in settings:
        got = _reading(corpus, tmp_path, _genome(name, setting))
        if got is None:
            continue
        for row in ROWS:
            cls = rows[row]["classes"][klass]
            bound = cls["sd"]
            if (name, row) in HELD:
                # to the probe's four decimals, the held reading
                bound = max(bound,
                            abs(HELD[name, row] - cls["mean"]) + 0.00005)
            if abs(got[row] - cls["mean"]) > bound:
                out.append((setting, row, round(got[row], 4),
                            round(cls["mean"], 4), round(cls["sd"], 4)))
    return out


@pytest.mark.parametrize("name,klass", GENOMES)
def test_the_lean_stays_in_its_class_band_as_the_dials_turn(
        corpus, tmp_path, rows, name, klass):
    """The pre-registered decision rule, s and S both, at the style's own
    values and at every setting of :data:`SWEEPS`."""
    assert _outside(corpus, tmp_path, rows, name, klass, SWEEPS) == []


#: The aperture lever across its slider (0.5 to 1.5, the points
#: ``tests/test_dial_ranges.py`` draws whole).
OPENNESS = (0.5, 0.7, 0.9, 0.95, 0.98, 1.02, 1.05, 1.1, 1.3, 1.5)


@pytest.mark.parametrize("name,klass", GENOMES)
def test_the_lean_stays_in_its_class_band_as_the_aperture_opens(
        corpus, tmp_path, rows, name, klass):
    """A terminal standing on a frame limit opens and closes along it.
    Retracted along their strokes instead, the s's terminals each came
    inboard of the opposite bowl's extreme and the letter leaned back: the
    neutral grotesque's s read -0.040 of the ink width at openness 1.04
    and -0.151 at 1.1 (-3 and -12 class sd), the S -0.119 at 1.1, where
    the population's offset is flat across its whole aperture range."""
    settings = [{"roles.aperture.openness": value} for value in OPENNESS]
    assert _outside(corpus, tmp_path, rows, name, klass, settings) == []


@pytest.mark.parametrize("name,klass", [g for g in GENOMES
                                        if g[1] == "sans/grotesque"])
def test_the_upper_terminal_stands_its_class_inset_inside_the_lower_bowl(
        corpus, tmp_path, name, klass):
    """The quantity the offset was made of (2026-12-03): on the grotesque
    styles the s's and S's upper terminal stands its class's reach inside
    the right limit (``ink_inset(right, dof(terminal_inset))``), so its ink
    stands inside the lower bowl's extreme by the class's inset, and at
    every openness of the slider: the lever moves an inset end along its
    limit with its ink at the reach.  The lower terminal stays on the left
    limit, the ink's left (its class stands it past the upper bowl's
    extreme, -0.039, sd 0.013, where ours read -0.033)."""
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json")
                      .read_text("utf-8"))
    rows = {r["measure"]: r for r in data if r["measure"] in INSET_ROWS}
    for value in (None,) + OPENNESS:
        setting = {} if value is None else {"roles.aperture.openness": value}
        got = _reading(corpus, tmp_path, _genome(name, setting))
        for row in ("s_upper_terminal_inset_over_ink_width",
                    "S_upper_terminal_inset_over_ink_width"):
            cls = rows[row]["classes"][klass]
            assert abs(got[row] - cls["mean"]) <= cls["sd"], (
                value, row, round(got[row], 4), cls["mean"], cls["sd"])
