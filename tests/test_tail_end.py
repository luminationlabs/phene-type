"""The open lower end of e and c takes its class's measured end thickness.

``e_lower_terminal_swell_over_lc_stem`` and ``c_lower_terminal_swell_over_lc_stem``
(``tools/measure_terminal_swell.py``: the widest disc the end holds within
one stem of it) are BANDED: every sans class ends the stroke about as wide as
the stroke behind it (grotesque 0.913 and 0.924 stems), the serif class thins
it (0.570 and 0.583).  Both ends declare the swell (``finish: {swell:
dof(e@lower_swell)}``) and the rows are class-indexed ledger rows; a serif
genome holds its own subclass's median off the serif column through the
binding's ``correction: genome`` (the slab 0.741 and 0.792, the transitional
draft 0.562 and 0.553).  Before 2026-12-09 nothing was declared, and the
contrast law, reading the tail's turn toward upright, ended it at the round's
side weight: 0.93 stems on ``serif-slab`` against a slab median of 0.74 and a
slab maximum of 0.89.

The bowl's bottom is held where it was by ``tests/test_bowl_end_ease.py``:
the ease starts at the bowl's last level point, and every width up to it is
the stroke's own, read in the same process with and without the swell.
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

ENDS = (("e", "end", "e_lower_terminal_swell_over_lc_stem", "e@lower_swell"),
        ("c", "end", "c_lower_terminal_swell_over_lc_stem", "c@lower_swell"))
#: how far the tail's width may rise past its width at the bowl's bottom on a
#: serif style, in lowercase stems: the slab's c ends 0.79 stems over a bottom
#: of 0.76, its own subclass's median over the contrast law's horizontal
RISE = 0.05
#: how far the drawn end may read from its bound value, in lowercase stems:
#: the inner rail's floor of one unit, and the instrument's raster
END_TOLERANCE = 0.03
SERIF = ("serif-slab", "serif-transitional")


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


@pytest.fixture(scope="module")
def ledger(corpus):
    return corpus.observations


def _genomes():
    return list(api.shipped_genomes()) + ["serif-transitional"]


def _load(name):
    if name in api.shipped_genomes():
        return api.load_genome(name)
    return api.load_genome(ROOT / "genomes" / "draft" / f"{name}.yaml")


def _bound(ledger, genome, row, dial):
    """The class column, plus the genome's delta where it states one."""
    column = float(ledger.get(row).columns[genome.style_class])
    setting = genome.tunables.get(dial)
    return column + (setting.delta if setting is not None else 0.0)


@pytest.mark.parametrize("name", _genomes())
def test_the_lower_end_is_cut_at_its_bound_value(corpus, ledger, name):
    genome = _load(name)
    resolved = api.resolve(corpus, genome, seed=7, glyphs=["e", "c"]).glyphs
    for glyph, end, row, dial in ENDS:
        rg = resolved[glyph]
        lc = float(rg.style.dot_stem or rg.style.stem_width)
        terminal = next(t for t in rg.terminals if t.id == end)
        want = _bound(ledger, genome, row, dial)
        assert terminal.swell == pytest.approx(want * lc, abs=1e-3), (name, glyph)


def test_the_serif_genomes_hold_their_subclass_medians(ledger):
    """The slab and the transitional draft read their subclass, not the
    serif column the old-style and transitional faces set."""
    want = {"serif-slab": (0.741, 0.792), "serif-transitional": (0.561, 0.552)}
    for name, (e_end, c_end) in want.items():
        genome = _load(name)
        assert _bound(ledger, genome, ENDS[0][2], ENDS[0][3]) == pytest.approx(e_end, abs=1e-3)
        assert _bound(ledger, genome, ENDS[1][2], ENDS[1][3]) == pytest.approx(c_end, abs=1e-3)


def _tail(corpus, genome, glyph, end):
    rg = api.resolve(corpus, genome, seed=7, glyphs=[glyph]).glyphs[glyph]
    lc = float(rg.style.dot_stem or rg.style.stem_width)
    terminal = next(t for t in rg.terminals if t.id == end)
    stroke = grotesque._build_strokes(rg)[terminal.segment]
    u = 1.0 if terminal.which_end == "end" else 0.0
    assert grotesque.cut_swell_drawn(stroke, u, lc)
    grotesque._set_cut_swell(stroke, u, terminal, lc)
    total = stroke.exact_walked(1.0)
    run = min(total, grotesque.CUT_SWELL_RUN_STEMS * lc)
    u_run = grotesque._u_at_length(stroke, total - run if u else run)
    extreme = grotesque._bowl_extreme(stroke, u_run, u >= 0.5)
    assert extreme is not None
    widths = [stroke.half(v, "left") + stroke.half(v, "right")
              for v in (extreme + (u - extreme) * k / 60 for k in range(61))]
    return widths, lc


@pytest.mark.parametrize("name", SERIF)
def test_a_serif_tail_does_not_grow_toward_its_end(corpus, name):
    """From the bowl's bottom to the cut the width never rises more than
    ``RISE`` stems over its least so far: the flare the contrast law drew is
    gone."""
    genome = _load(name)
    for glyph, end, _row, _dial in ENDS:
        widths, lc = _tail(corpus, genome, glyph, end)
        least = widths[0]
        for w in widths:
            assert w <= least + RISE * lc, (name, glyph, w / lc, least / lc)
            least = min(least, w)


@pytest.fixture(scope="module")
def drawn(tmp_path_factory, corpus):
    """The end read off the drawn ink with the population's own instrument,
    on the two builds whose ends are cut on a plane the stroke crosses
    obliquely (the slab's square cut on a 51-degree tail is the control)."""
    import measure_terminal_swell as probe_mod
    import measure_wide as mw

    out = {}
    for name in ("neutral-grotesque", "serif-slab"):
        genome = _load(name)
        result = api.build(corpus, genome, renderer=genome.renderer, seed=7, epoch=0)
        path = tmp_path_factory.mktemp("tail") / f"{name}.otf"
        api.save_font(result.font, path)
        profile = mw.WideProfile(str(path), "ours", genome.style_class, None)
        for glyph in ("e", "c"):
            out[(name, glyph)] = probe_mod.swell(profile.g(glyph), profile.lc_stem,
                                                 probe_mod._LOWEST)
    return out


@pytest.mark.parametrize("name", ("neutral-grotesque", "serif-slab"))
def test_the_drawn_end_reads_its_bound_value(drawn, ledger, name):
    """The value governs the stroke's thickness across its own direction:
    neutral-grotesque's e is cut on the horizontal at 66.8 degrees, so its
    face is 1/sin longer than the stroke is thick, and the population's
    instrument, which reads the widest disc, still reads the bound value."""
    genome = _load(name)
    for glyph, _end, row, dial in ENDS:
        got = drawn[(name, glyph)]
        assert got is not None, (name, glyph)
        want = _bound(ledger, genome, row, dial)
        assert got == pytest.approx(want, abs=END_TOLERANCE), (name, glyph, got, want)
