"""The G's jaw: a bar where the class draws a bar, an upright with a slab where
it does not.

``tools/measure_slab_sites.py`` reads the jaw -- the upright that ends a
bowl's lower arm, below its mouth -- on every face: how far ink reaches
inward from its top (an inward reach over 1.5 cap stems is a BAR), how far
outward past its outer flank (a slab), whether the face draws the bar at all
(``G_jaw_bar_drawn``, so a class mean is the share that does) and where the
jaw's ink tops out.  The corpus describes both forms: ``plain`` (the default,
an arc rising to a corner and a bar) and ``barless`` (the bowl turning up into
a straight upright that stops free).  A genome takes the bar-less form when
fewer than half its class's faces draw the bar; the serif renderer slabs a
jaw's top by the census's own two reaches (rule 6).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from phene_type import api

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

GENOMES = {
    "neutral-grotesque": "sans/grotesque",
    "demo-contrast": "sans/grotesque",
    "test-double-storey": "sans/grotesque",
    "test-single-storey": "sans/grotesque",
    "humanist": "sans/humanist",
    "genomes/draft/serif-slab.yaml": "serif",
    "genomes/draft/serif-transitional.yaml": "serif",
}
DRAFTS = ("genomes/draft/serif-slab.yaml", "genomes/draft/serif-transitional.yaml")


@pytest.fixture(scope="module")
def jaw_rows():
    rows = json.loads((ROOT / "refdata" / "wide" / "verdicts.json").read_text("utf-8"))
    return {r["measure"]: r["classes"] for r in rows
            if r["measure"].startswith("G_jaw_")}


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


@pytest.mark.parametrize("name,klass", sorted(GENOMES.items()))
def test_each_genome_draws_the_form_its_class_draws(jaw_rows, name, klass):
    """The selection rule: bar-less where under half the class draws a bar
    (serif 3 of 34), barred where at least half does (grotesque 15 of 15,
    humanist 8 of 13) -- so no shipped genome changes form."""
    share = jaw_rows["G_jaw_bar_drawn"][klass]["mean"]
    barless = "barless" in api.load_genome(name).alternates
    assert barless == (share < 0.5), (name, klass, share)


def test_the_corpus_states_the_barless_form_and_keeps_the_plain_default():
    g = api.load_corpus().characters["G"]
    assert g.default == "plain"
    assert set(g.alternates) == {"plain", "barless"}
    assert "barless" in g.alternates["barless"].tags


@pytest.mark.parametrize("name", DRAFTS)
def test_the_jaw_is_upright(corpus, name):
    """The upright the bowl turns into stands plumb: both its ends take the
    same stroke's inset (it is the bowl's own straight end, so one weight),
    where the bar's spur leaned by the bowl's arrival angle."""
    glyph = api.resolve(corpus, api.load_genome(name), seed=7,
                        glyphs=["G"]).glyphs["G"]
    jaw = next(s for s in glyph.segments if s.parent_edge == "jaw")
    start, end = jaw.centerline[0][0], jaw.centerline[-1][3]
    assert start[0] == pytest.approx(end[0], abs=0.01), (start, end)


@pytest.mark.parametrize("name", DRAFTS)
def test_the_drafts_jaw_reads_inside_its_class(corpus, tmp_path_factory,
                                               jaw_rows, name):
    """Read with the census's own instrument on the build (serif renderer,
    seed 7): no bar, and the slab's two reaches and the jaw's top each within
    the serif class's sd of its mean.  Before: inward 2.32 cap stems (a bar),
    outward -0.01."""
    import measure_slab_sites as probe_mod
    import measure_wide as mw

    result = api.build(corpus, api.load_genome(name), renderer="serif",
                       seed=7, epoch=0)
    path = tmp_path_factory.mktemp("jaw") / "draft.otf"
    api.save_font(result.font, path)
    profile = mw.WideProfile(str(path), "ours", "ours", None)
    got = probe_mod.jaw(profile.g("G"), profile.cap, profile.cap_stem)
    assert got["G_jaw_bar_drawn"] == 0.0
    for row in ("G_jaw_inward_reach_over_cap_stem",
                "G_jaw_outward_reach_over_cap_stem",
                "G_jaw_top_over_cap_height"):
        cls = jaw_rows[row]["serif"]
        assert abs(got[row] - cls["mean"]) <= cls["sd"], (row, got[row], cls)


@pytest.mark.parametrize("name,expected", [
    ("genomes/draft/serif-slab.yaml", [("G", "jaw.top")]),
    ("neutral-grotesque", []),
])
def test_the_jaw_rule_reaches_the_jaw_and_nothing_else(corpus, name, expected):
    from phene_type.build.driver import inject_renderer_params
    from phene_type.render import grotesque, serif

    genome = api.load_genome(name)
    hits = []
    for glyph_name, glyph in api.resolve(corpus, genome, seed=7).glyphs.items():
        glyph = inject_renderer_params(glyph, genome, "serif")
        strokes = grotesque._build_strokes(glyph)
        for terminal in glyph.terminals:
            stroke = strokes.get(terminal.segment)
            if stroke is not None and serif._is_a_jaw(glyph, stroke, terminal):
                hits.append((glyph_name, terminal.id))
    assert hits == expected
