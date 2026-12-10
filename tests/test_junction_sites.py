"""The sites our builds are pinned out of band at, read on the population's
own instrument over our own build.

Five junctions have stood in tests/test_grotesque.py's
``B_OUT_OF_BAND_PENDING_OWNER`` since their characters landed: the plus's
crossing (1.44 against a cross band of 0.95-1.385), the angle brackets'
vertices (0.78 against a vertex floor of 0.80) and the braces' cusps
(0.77).  The bands were read on three faces at the x's crossing and the e's
corner.  ``tools/measure_junction_sites.py`` reads section b's window on
the 72 faces at each of those sites -- the skeleton's one meeting for a
crossing, the ridge at the ink's own extreme for a vertex, over the ridge
point farthest from any node -- and this module applies the same reader to
our shipped build, so each pin is weighed against the population at the
same place on the same instrument, as the bowls' branches were
(tests/test_bowl_branches.py).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from phene_type import api
from phene_type.build.otf import save

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

#: The x's crossing is not among them: on 40 of the 72 faces the x's ridge
#: carries more than one meeting (a crossing drawn as two offset meetings,
#: a serif's own branches), so its row fell under the population bar
#: (n < 36) and was dropped -- and our own x reads the same way, two
#: meetings, so the reader finds no crossing on it either.
SITES = ("plus_cross", "less_vertex", "greater_vertex",
         "braceleft_cusp", "braceright_cusp")


@pytest.fixture(scope="module")
def ours(tmp_path_factory):
    """The shipped neutral grotesque, read through the population's reader."""
    import measure_junction_sites as probe_mod
    import measure_wide as mw

    corpus = api.load_corpus()
    genome = api.load_genome("neutral-grotesque")
    result = api.build(corpus, genome, renderer="grotesque")
    path = tmp_path_factory.mktemp("sites") / "neutral-grotesque.otf"
    save(result.font, str(path))
    profile = mw.WideProfile(str(path), "ours", "sans/grotesque", None)
    return probe_mod.measure_face(profile)


@pytest.fixture(scope="module")
def population():
    rows = json.loads((ROOT / "refdata" / "wide" / "verdicts.json").read_text("utf-8"))
    return {row["measure"]: row for row in rows if row.get("batch") == "junction-sites"}


def test_every_site_is_read_on_our_build_too(ours):
    """The reader finds the five sites on our build: one meeting on the plus,
    a ridge at the extreme on the brackets and braces -- and no crossing on
    the x, whose ridge meets twice, as on most of the population."""
    assert set(ours) == {f"{site}_density_ratio" for site in SITES}


@pytest.mark.parametrize("site", SITES)
def test_a_pinned_site_reads_inside_the_population(ours, population, site):
    """Within the population's own range at every site, and within two of its
    standard deviations of its mean -- the same instrument on both.

    Read this way (2026-09-25) our plus reads 1.335 where the population
    reads 1.429 over 72 faces (1.18 to 1.69), our brackets' vertices 1.095
    and 1.129 where it reads 1.142 and 1.169 (0.65 to 1.44), and our braces'
    cusps 1.153 and 1.202 where it reads 0.799 and 0.851 with a spread of
    0.25 (0.27 to 1.29): every pinned site is the population's, and the
    evaluator's 1.44 / 0.78 / 0.77 are what ITS window reads there.
    """
    row = population[f"{site}_density_ratio"]
    value = ours[f"{site}_density_ratio"]
    assert row["min"] <= value <= row["max"], (site, value, row["min"], row["max"])
    assert abs(value - row["mean"]) <= 2.0 * row["sd"], (site, value, row["mean"], row["sd"])


def test_a_junction_the_skeleton_lists_twice_is_measured_once():
    """Section b reads each junction site once: the ampersand's join, which
    the resolved skeleton lists twice at one place, gives one reading and so
    at most one failure line in ``phene-type eval``."""
    from phene_type.evaluate import junctions

    corpus, genome = api.load_corpus(), api.load_genome("humanist")
    result = api.build(corpus, genome, renderer="grotesque",
                       glyphs=["ampersand"])
    glyph = result.resolved["ampersand"]
    readings = junctions.measure_glyph(
        glyph, result.outlines["ampersand"], float(glyph.style.stem_width))
    sites = [(r.junction, tuple(r.position)) for r in readings]
    assert len(sites) == len(set(sites))
    assert {j.id for j in glyph.junctions} == {r.junction for r in readings}
