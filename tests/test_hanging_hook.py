"""The f's `hanging_hook`: the hook runs on past its crest and is cut where its
arc, continued, meets the right limit.

``tools/measure_hook_reach.py`` reads the f's hook on every face: the
direction its centreline arrives at its tip in, and how far the tip stands
past the crest of its outer edge.  The sans classes run the hook level or
rising into its end; the serif class brings it down past its crest.  The
corpus describes both forms -- ``plain`` (the default: the end stands on the
right limit level with the crown, so the arc's last quadrant runs level into
it) and ``hanging_hook`` (`hook.end: {at: {h: right, v: solve}, tangent:
onward}`, the r's arm's end, DESCRIPTION-SPEC section 3.1).  No style that
does not assert the tag draws anything differently; serif-slab asserts it
and its hook reads near the six slab faces' medians.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

from phene_type import api
from phene_type.resolver.resolve import resolve_with_diagnostics

from conftest import every_genome, genome_path


def test_the_corpus_states_the_hanging_hook_and_keeps_the_plain_default():
    letter = api.load_corpus().characters["f"]
    assert letter.default == "plain"
    assert set(letter.alternates) == {"plain", "hanging_hook"}
    assert letter.alternates["hanging_hook"].tags == ("hanging_hook",)


def test_no_sans_genome_asserts_the_hanging_hook():
    """The hanging hook is the serif class's end (tools/measure_hook_reach.py);
    every sans genome, shipped or draft, keeps `plain`, wherever it stands."""
    sans = [name for name in every_genome()
            if not api.load_genome(genome_path(name)).serif]
    assert sans, "no sans genome found"
    for name in sans:
        assert "hanging_hook" not in api.load_genome(
            genome_path(name)).alternates, name


def _hook_end(genome):
    corpus = api.load_corpus()
    glyph = resolve_with_diagnostics(corpus, genome, seed=7, glyphs=["f"]).glyphs["f"]
    hook = next(s for s in glyph.segments if s.parent_edge == "hook")
    (_p0, _c1, c2, p3) = hook.centerline[-1]
    crown = max(p[1] for cubic in hook.centerline for p in cubic)
    return p3, math.degrees(math.atan2(p3[1] - c2[1], p3[0] - c2[0])), crown, glyph


def test_the_hanging_hook_comes_down_past_its_crest_on_every_shipped_genome():
    """Asserted on any shipped genome, the end stands on the same right limit
    as `plain`'s, below the crown, arriving descending; `plain` arrives level
    at the crown's height."""
    import dataclasses

    for name in api.shipped_genomes():
        genome = api.load_genome(name)
        if "hanging_hook" in genome.alternates:     # read both forms
            genome = dataclasses.replace(genome, alternates=tuple(
                tag for tag in genome.alternates if tag != "hanging_hook"))
        plain_end, plain_dir, plain_crown, _ = _hook_end(genome)
        assert abs(plain_dir) < 1e-6, name
        assert abs(plain_end[1] - plain_crown) < 1e-6, name
        hanging = dataclasses.replace(
            genome, alternates=tuple(genome.alternates) + ("hanging_hook",))
        end, direction, crown, glyph = _hook_end(hanging)
        assert abs(end[0] - plain_end[0]) < 1e-6, name
        assert end[1] < crown, name
        assert direction < -5.0, (name, direction)


ROOT = Path(__file__).resolve().parents[1]
SLAB = genome_path("serif-slab")

#: the six slab faces' medians of the hook's rows, and what the slab build
#: read when it took the hanging hook (renderer serif, seed 7, 2026-12-06):
#: each reading may move toward its median and never further from it
SLAB_MEDIANS = {"f_hook_end_deg": (-25.8886, -27.4535),
                "f_hook_tip_past_crest_over_ink_width": (0.3236, 0.3418)}
SLACK = {"f_hook_end_deg": 0.5, "f_hook_tip_past_crest_over_ink_width": 0.005}


def test_only_the_slab_genome_asserts_the_hanging_hook():
    """Of every genome in the tree, shipped or draft, serif-slab alone
    asserts the tag, wherever it stands."""
    asserting = {name for name in every_genome()
                 if "hanging_hook" in api.load_genome(
                     genome_path(name)).alternates}
    assert asserting == {"serif-slab"}


@pytest.fixture(scope="module")
def slab_readings(tmp_path_factory):
    sys.path.insert(0, str(ROOT / "tools"))
    import measure_hook_reach as probe_mod
    from measure_settling import SettlingProfile

    result = api.build(api.load_corpus(), api.load_genome(SLAB), renderer="serif",
                       seed=7, epoch=0)
    path = tmp_path_factory.mktemp("hanging-hook") / "serif-slab.otf"
    api.save_font(result.font, path)
    return probe_mod.f_hook_readings(SettlingProfile(str(path), "serif-slab", "ours"))


@pytest.mark.parametrize("row", sorted(SLAB_MEDIANS))
def test_the_slab_hook_reads_near_its_subclass_median(slab_readings, row):
    median, held = SLAB_MEDIANS[row]
    got = slab_readings[row]
    assert abs(got - median) <= abs(held - median) + SLACK[row], (row, got, median)
