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

The crown's weight is the stroke's own; the END is cut at the swell its
description declares (``finish: {swell:}``, ``grotesque._set_cut_swell``,
2026-12-03), so every swell the renderer draws on the three styles reads its
class's row: the a's hook went from 0.83 to 0.95 stems against the grotesque
class's 0.955 (sd 0.063), and the 2's upper end from 1.07 to 1.02 against
0.998.  The f's hook, which runs straight and level into its cut, and the
j's and y's tails keep their stroke's width (``grotesque.cut_swell_drawn``);
their swells are queued.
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
    reads 0.955 (sd 0.063, least 0.838); ours read 0.83 until the cut end
    took its declared swell (below)."""
    assert our_swell is not None
    assert row["min"] <= our_swell <= row["max"], (our_swell, row["min"], row["max"])
    assert abs(our_swell - row["mean"]) <= 2.0 * row["sd"], (our_swell, row["mean"], row["sd"])


#: every end that declares a swell, by the probe's site, and the class each
#: build takes its means from
SWELL_SITES = ("a_hook", "c_upper", "five_lower", "r_arm", "three_upper",
               "three_lower", "two_upper")
#: the swelled ends drawn at their stroke's width: (glyph, terminal id)
QUEUED_ENDS = (("f", "hook.end"), ("j", "tail.end"), ("y", "tail.end"))
DRAWN_ENDS = (("a", "hook.end"), ("c", "start"), ("five", "end"), ("r", "arm.end"),
              ("three", "start"), ("three", "end"), ("two", "start"))
SWELL_BUILDS = {"neutral-grotesque": "sans/grotesque",
                "demo-contrast": "sans/grotesque",
                "humanist": "sans/humanist"}


@pytest.fixture(scope="module")
def swell_readings(tmp_path_factory, corpus):
    """Every declared swell on the three styles, read with the population's
    own instrument."""
    import measure_terminal_swell as probe_mod
    import measure_wide as mw

    picks = {f"{glyph}_{site}": (char, pick)
             for char, glyph, site, pick in probe_mod.SITES}
    out = {}
    for name, klass in SWELL_BUILDS.items():
        result = api.build(corpus, api.load_genome(name), renderer="grotesque",
                           seed=7, epoch=0)
        path = tmp_path_factory.mktemp("swell") / f"{name}.otf"
        api.save_font(result.font, path)
        profile = mw.WideProfile(str(path), "ours", klass, None)
        for site in SWELL_SITES:
            char, pick = picks[site]
            out[(name, site)] = probe_mod.swell(profile.g(char), profile.lc_stem, pick)
    return out


@pytest.mark.parametrize("name", sorted(SWELL_BUILDS))
@pytest.mark.parametrize("site", SWELL_SITES)
def test_a_declared_swell_reads_its_class(swell_readings, name, site):
    """A cut end is the swell wide: within two of its class's standard
    deviations of the class mean (all read within 0.91 on 2026-12-03)."""
    rows = json.loads((ROOT / "refdata" / "wide" / "verdicts.json").read_text("utf-8"))
    row = next(item for item in rows
               if item["measure"] == f"{site}_terminal_swell_over_lc_stem")
    cls = row["classes"][SWELL_BUILDS[name]]
    got = swell_readings[(name, site)]
    assert got is not None, (name, site)
    assert abs(got - cls["mean"]) <= 2.0 * cls["sd"], (name, site, got, cls["mean"], cls["sd"])


@pytest.mark.parametrize("name", sorted(SWELL_BUILDS))
def test_which_ends_take_the_cut_swell(corpus, name):
    """The rule, read on the builds: an end that runs straight and level into
    its cut, and an end of the ``tail`` role, keep their stroke's width; every
    other swelled end takes its swell."""
    genome = api.load_genome(name)
    glyphs = sorted({glyph for glyph, _ in QUEUED_ENDS + DRAWN_ENDS})
    resolved = api.resolve(corpus, genome, glyphs=glyphs).glyphs
    for glyph, end in QUEUED_ENDS + DRAWN_ENDS:
        rg = resolved[glyph]
        lc = float(rg.style.dot_stem or rg.style.stem_width)
        strokes = grotesque._build_strokes(rg)
        terminal = next(t for t in rg.terminals if t.id == end)
        assert terminal.swell is not None, (name, glyph, end)
        u = 1.0 if terminal.which_end == "end" else 0.0
        drawn = grotesque.cut_swell_drawn(strokes[terminal.segment], u, lc)
        assert drawn == ((glyph, end) in DRAWN_ENDS), (name, glyph, end)
