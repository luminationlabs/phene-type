"""An arch that ends in a hook keeps the crown's weight to its tip.

The renderer reads a shoulder's weight as a ramp across its horizontal
extent (``WeightLaw.shoulder_along``): the thin rise where the stroke springs
from a stem, the crown's ``$shoulder.taper`` at the top, the heavy fall where
it runs down to a foot.  A free end that never comes down to a foot -- the
r's arm, the f's and the double-storey a's hooks -- has no down-stroke to ramp
to and keeps the crown's weight.  ``grotesque._shoulder_ramps`` calls a free
end a hook when it stays on the crown's half of the glyph, nearer the crown's
height than the glyph's opposite extreme; the n's foot and the u's left top
are past half way and stay the ramp's full end.

The rule first read "nearer the crown than the arch's other end", and the
double-storey a failed it: its hook curls down past the height where its
shoulder leaves the stem, so its tip took the n's springing weight and read
0.53 stems on the population's own swell instrument, below every one of the
72 faces (``a_hook_terminal_swell_over_lc_stem``, 0.58 to 1.33).  These tests
pin the structural reading on every shipped build that draws the a, and the
neutral grotesque's tip against the population row.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from phene_type import api
from phene_type.render import grotesque

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

ROW = "a_hook_terminal_swell_over_lc_stem"


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


def _end_weights(corpus, genome_name: str, glyph: str) -> list[tuple[str, float, float]]:
    """``(role of the end, weight there in stems, the genome's crown weight)``
    for every free end of every shoulder of ``glyph``."""
    genome = api.load_genome(genome_name)
    resolved = api.resolve(corpus, genome, glyphs=[glyph]).glyphs[glyph]
    strokes = grotesque._build_strokes(resolved)
    terminals = {terminal.id for terminal in resolved.terminals}
    out = []
    for stroke in strokes.values():
        if stroke.segment.role != "shoulder":
            continue
        stem = float(stroke.law.stem)
        taper = float(stroke.law.shoulder_taper)
        for node, u in ((stroke.segment.start, 0.0), (stroke.segment.end, 1.0)):
            if node in terminals:
                out.append((node, stroke.nominal(u) / stem, taper))
    return out


@pytest.mark.parametrize("name", api.shipped_genomes())
def test_a_s_hook_ends_at_the_crown_s_weight(corpus, name):
    """Where a build draws the double-storey a, its hook's tip weighs the
    crown's ``$shoulder.taper`` -- not the springing weight of a stroke rising
    off a stem."""
    ends = _end_weights(corpus, name, "a")
    if not ends:
        pytest.skip(f"{name} draws the single-storey a, which has no hook")
    for node, weight, taper in ends:
        assert weight == pytest.approx(taper, abs=1e-6), (name, node, weight, taper)


@pytest.mark.parametrize("name", api.shipped_genomes())
def test_the_rule_reaches_no_foot(corpus, name):
    """The r's arm is a hook as before; the n's foot, on the baseline past the
    straight descent, is still the ramp's full end and weighs more than the
    crown."""
    for node, weight, taper in _end_weights(corpus, name, "r"):
        assert weight == pytest.approx(taper, abs=1e-6), (name, "r", node)
    feet = _end_weights(corpus, name, "n")
    assert feet, name
    for node, weight, taper in feet:
        assert weight > taper + 0.1, (name, "n", node, weight, taper)


@pytest.fixture(scope="module")
def our_swell(tmp_path_factory, corpus):
    """The shipped neutral grotesque's a, read with the population's own
    swell instrument (``tools/measure_terminal_swell.py``)."""
    import measure_terminal_swell as probe_mod
    import measure_wide as mw

    result = api.build(corpus, api.load_genome("neutral-grotesque"),
                       renderer="grotesque", seed=7, epoch=0)
    path = tmp_path_factory.mktemp("hook") / "neutral-grotesque.otf"
    api.save_font(result.font, path)
    profile = mw.WideProfile(str(path), "ours", "sans/grotesque", None)
    return probe_mod.swell(profile.g("a"), profile.lc_stem, probe_mod._HIGHEST)


@pytest.fixture(scope="module")
def row():
    rows = json.loads((ROOT / "refdata" / "wide" / "verdicts.json").read_text("utf-8"))
    return next(item for item in rows if item["measure"] == ROW)


def test_the_neutral_grotesque_s_hook_tip_is_the_population_s(our_swell, row):
    """Within the population's own range and within two of its standard
    deviations of its mean -- the same instrument on both.  Under the old rule
    it read 0.53, below the population's least.  The grotesque class alone
    still reads heavier (0.955, sd 0.063, least 0.838; ours 0.83): the
    renderer cuts a sheared end without its ``finish.swell``, which PLAN
    records."""
    assert our_swell is not None
    assert row["min"] <= our_swell <= row["max"], (our_swell, row["min"], row["max"])
    assert abs(our_swell - row["mean"]) <= 2.0 * row["sd"], (our_swell, row["mean"], row["sd"])
