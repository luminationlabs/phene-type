"""§c's population band (EVALUATION-POPULATION §2.3) — the spacing tier 2.

Two populations are exercised, deliberately distinguished, the way
``tests/test_envelope.py`` distinguishes them for tier 2's ink envelope:

* a **synthetic** one — band rows written out by hand — which pins the
  arithmetic of "in band / below / above", the two-sided reading and the
  report's silence when no ``population=`` is given, and which needs no font
  file at all;
* the **real** wide population under ``refdata/wide/``, which BOUNDARIES §3
  keeps out of version control, so every test that touches it skips on a
  clean clone exactly as the proprietary-reference tests in
  ``tests/conftest.py`` do.

The band's own publication rule is a test here rather than a promise in the
tool's docstring: ``refdata/wide/population-pairgaps.json`` may carry
aggregates and provenance, and may name no face at all.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from conftest import REFDATA, WIDE
from phene_type.evaluate import spacing_eval
from phene_type.model import population

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

#: The wide fonts are re-fetchable, not tracked (BOUNDARIES §3 / .gitignore).
_WIDE_FONTS = sorted(list(WIDE.glob("*.ttf")) + list(WIDE.glob("*.otf")))
requires_wide_fonts = pytest.mark.skipif(
    len(_WIDE_FONTS) < 5,
    reason="refdata/wide/ has fewer than 5 font binaries (not version-"
           "controlled — fetch it with tools/fetch_fonts.py)")
PAIRGAPS = WIDE / "population-pairgaps.json"
requires_band = pytest.mark.skipif(
    not PAIRGAPS.is_file(),
    reason="refdata/wide/population-pairgaps.json not yet measured "
           "(tools/measure_population_pairgaps.py)")


def band(**pairs) -> dict:
    """A synthetic artifact: one tier, the pairs given, nothing else needed."""
    return {
        "generated_by": "tests",
        "population": {"n_faces_measured": {"kern-off": 9, "kerned": 7}},
        "pairs": {"kern-off": pairs, "kerned": {}},
    }


def row(median: float, p05: float, p95: float, n: int = 9) -> dict:
    return {"n": n, "median": median, "p05": p05, "p95": p95}


def report_with(pairs: dict, tier: str = "kern-off"
                ) -> spacing_eval.SpacingReport:
    return spacing_eval.SpacingReport(genome="g", renderer="r", tier=tier,
                                      pairs=pairs)


# ---------------------------------------------------------------------------
# the band arithmetic, synthetic
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("gap,side", [
    (0.10, "below"),            # tighter than every face in the population
    (0.20, "in"),               # exactly p05 is inside: the range is closed
    (0.25, "in"),
    (0.30, "in"),               # exactly p95, likewise
    (0.40, "above"),            # looser than every face
])
def test_a_gap_is_placed_on_the_side_of_the_range_it_falls(gap, side):
    """The reading is two-sided and the closed range belongs to neither side."""
    entry = row(0.25, 0.20, 0.30)
    out: dict = {}
    spacing_eval._population_row(out, gap, entry)
    assert out["population"] == [0.20, 0.30]
    assert out["population_median"] == 0.25
    assert out["population_n"] == 9
    assert out["population_side"] == side


def test_how_far_outside_is_recorded_with_its_sign_and_only_when_outside():
    """Signed distance from the edge that was crossed — the ranking key."""
    tighter: dict = {}
    spacing_eval._population_row(tighter, 0.15, row(0.25, 0.20, 0.30))
    assert tighter["population_outside"] == pytest.approx(-0.05)
    looser: dict = {}
    spacing_eval._population_row(looser, 0.34, row(0.25, 0.20, 0.30))
    assert looser["population_outside"] == pytest.approx(0.04)
    inside: dict = {}
    spacing_eval._population_row(inside, 0.25, row(0.25, 0.20, 0.30))
    assert "population_outside" not in inside


@pytest.mark.parametrize("entry", [None, {}, row(0.25, 0.20, 0.30, n=2)])
def test_a_pair_the_population_barely_states_gets_no_band_at_all(entry):
    """POPULATION_MIN_FACES on the read side too: two faces state no range."""
    out: dict = {}
    spacing_eval._population_row(out, 0.25, entry)
    assert out == {}


def test_the_summary_counts_the_two_sides_separately():
    """`pairs_in_band` + below + above is the compared count, never a verdict."""
    pairs = {
        "n|n": {"ours": 0.25}, "n|o": {"ours": 0.10},
        "o|o": {"ours": 0.40}, "a|f": {"ours": 0.26},
        "f|i": {"ours": 0.99},                 # no population row for this one
    }
    rows = {"n|n": row(0.25, 0.20, 0.30), "n|o": row(0.25, 0.20, 0.30),
            "o|o": row(0.25, 0.20, 0.30), "a|f": row(0.25, 0.20, 0.30)}
    for key, entry in rows.items():
        spacing_eval._population_row(pairs[key], pairs[key]["ours"], entry)
    report = report_with(pairs)
    spacing_eval._population_summary(report, band(**rows))

    summary = report.population
    assert summary["pairs_compared"] == 4
    assert summary["pairs_unbanded"] == 1
    assert summary["pairs_in_band"] == 2
    assert summary["pairs_below_band"] == 1
    assert summary["pairs_above_band"] == 1
    assert summary["n_faces"] == 9
    assert summary["tightest_pair"] == "n|o"
    assert summary["loosest_pair"] == "o|o"


def test_the_furthest_outside_pair_is_the_furthest_not_the_first():
    """Named so a reader has somewhere to look; ordering is by distance."""
    pairs = {"a|a": {"ours": 0.18}, "b|b": {"ours": 0.05},
             "c|c": {"ours": 0.31}, "d|d": {"ours": 0.90}}
    entry = row(0.25, 0.20, 0.30)
    for key in pairs:
        spacing_eval._population_row(pairs[key], pairs[key]["ours"], entry)
    report = report_with(pairs)
    spacing_eval._population_summary(
        report, band(**{key: entry for key in pairs}))
    assert report.population["tightest_pair"] == "b|b"
    assert report.population["loosest_pair"] == "d|d"


def test_a_band_with_no_row_for_this_tier_is_a_note_not_a_summary():
    """The kerned tier of a kern-off-only artifact says so rather than lying."""
    report = report_with({"n|n": {"ours": 0.25}}, tier="kerned")
    spacing_eval._population_summary(report, band(**{"n|n": row(0.25, 0.2, 0.3)}))
    assert report.population == {}
    assert any("population band" in note for note in report.notes)
    assert any("BOUNDARIES §3" in note for note in report.notes)


def test_the_tier_selects_the_mode_by_its_own_name():
    """``SpacingReport.tier`` indexes the artifact directly — no lookup table."""
    blob = {"pairs": {"kern-off": {"n|n": row(0.25, 0.2, 0.3)},
                      "kerned": {"o|o": row(0.3, 0.25, 0.35)}}}
    _, off = spacing_eval._population_band(blob, "kern-off")
    _, on = spacing_eval._population_band(blob, "kerned")
    assert set(off) == {"n|n"} and set(on) == {"o|o"}


def test_a_path_is_read_and_a_missing_one_is_empty(tmp_path):
    """The argument takes a loaded artifact or a path to one."""
    path = tmp_path / "population-pairgaps.json"
    path.write_text(json.dumps(band(**{"n|n": row(0.25, 0.2, 0.3)})),
                    encoding="utf-8")
    blob, rows = spacing_eval._population_band(path, "kern-off")
    assert set(rows) == {"n|n"}
    assert blob["generated_by"] == "tests"
    assert spacing_eval.load_population_pairgaps(tmp_path / "absent.json") == {}
    assert spacing_eval._population_band(tmp_path / "absent.json",
                                         "kern-off") == ({}, {})


# ---------------------------------------------------------------------------
# what the report says, and what it does not say
# ---------------------------------------------------------------------------

def test_without_a_population_the_report_carries_none_of_it():
    """The promise the module docstring makes: no argument, no change."""
    report = report_with({"n|n": {"ours": 0.25, "context": "nn@0"}})
    assert report.population == {}
    assert "population" not in json.loads(report.to_json())
    text = spacing_eval.markdown(report)
    assert "Population band" not in text
    assert "population (p05–p95)" not in text


def test_with_a_population_the_column_and_the_section_appear():
    pairs = {"n|n": {"ours": 0.25}, "n|o": {"ours": 0.05},
             "o|o": {"ours": 0.44}}
    entry = row(0.25, 0.20, 0.30)
    for key in pairs:
        spacing_eval._population_row(pairs[key], pairs[key]["ours"], entry)
    report = report_with(pairs)
    spacing_eval._population_summary(
        report, band(**{key: entry for key in pairs}))

    assert json.loads(report.to_json())["population"]["pairs_in_band"] == 1
    text = spacing_eval.markdown(report)
    assert "## Population band (EVALUATION-POPULATION §2.3)" in text
    assert "population (p05–p95)" in text
    # both sides are named, and the prose says which is which
    assert "**tighter**" in text and "**looser**" in text
    assert "tighter than *every* face" in text
    assert "0.2000–0.3000" in text


def test_the_population_reading_gates_nothing():
    """§c's verdict is unchanged by it: evidence, not a threshold (TEST-PLAN §0)."""
    pairs = {"n|n": {"ours": 0.90}}
    spacing_eval._population_row(pairs["n|n"], 0.90, row(0.25, 0.20, 0.30))
    report = report_with(pairs)
    spacing_eval._population_summary(report, band(**{"n|n": row(0.25, 0.2, 0.3)}))
    assert report.population["pairs_above_band"] == 1
    assert report.failures == []
    assert report.passed


# ---------------------------------------------------------------------------
# the published artifact
# ---------------------------------------------------------------------------

@requires_band
def test_the_artifact_is_aggregates_only():
    """BOUNDARIES §3: n, median and percentiles — never a face's own row."""
    blob = spacing_eval.load_population_pairgaps(PAIRGAPS)
    assert blob["generated_by"] == "tools/measure_population_pairgaps.py"
    assert blob["gate"] == "TEST-PLAN §c"
    faces = set(population.face_index(REFDATA))   # the manifest, not its cache
    text = json.dumps(blob)
    for face in faces:
        assert f'"{face}"' not in text, f"{face} named in the published band"
    for mode, rows in blob["pairs"].items():
        assert mode in ("kern-off", "kerned"), mode
        for key, entry in rows.items():
            assert entry["n"] >= spacing_eval.POPULATION_MIN_FACES, key
            # deliberately no non-negativity assertion: a real face may kern
            # `ft` until the f's arm reaches over the t inside the band, and
            # the measured kerned band for that pair does go below zero.  §c
            # judges *our* collisions; the population's are its own business.
            assert entry["p05"] <= entry["median"] <= entry["p95"], key
            assert -1.0 < entry["p05"] and entry["p95"] < 2.0, key
            assert set(entry) == {"n", "median", "p05", "p95", "mean", "sd",
                                  "min", "max"}, key


@requires_band
def test_the_artifact_covers_the_pairs_c_measures():
    """Both of §c's tiers find a row: the band is measured over §c's own list."""
    blob = spacing_eval.load_population_pairgaps(PAIRGAPS)
    for mode in ("kern-off", "kerned"):
        keys = set(blob["pairs"][mode])
        assert {"n|n", "n|o", "o|o"} <= keys, mode
        assert {"T|o", "V|a", "y|,"} <= keys, mode   # the kerning probe pairs
        assert blob["aggregate"][mode]["n_pairs"] == len(keys)


@pytest.mark.slow
@requires_wide_fonts
def test_the_tool_measures_c_s_own_gap_on_the_population():
    """The tool reuses ``ShapedFont``; a face's row is that face's §c gap."""
    import measure_population_pairgaps as tool

    faces = tool.load_faces(WIDE)[:5]
    assert len(faces) == 5
    values, n_faces = tool.pair_rows(faces, kern=False,
                                     corpus=("nn", "no", "oo"))
    assert n_faces == 5
    assert set(values) == {"n|n", "n|o", "o|o"}
    label, font = faces[0]
    assert values["n|n"][0] == pytest.approx(
        font.corpus_gaps(("nn",))[("n", "n")].gap)
    aggregated = tool.aggregate(values["n|n"])
    assert aggregated["n"] == 5
    assert aggregated["p05"] <= aggregated["median"] <= aggregated["p95"]
    assert tool.aggregate(values["n|n"][:2]) is None    # POPULATION_MIN_FACES


@pytest.mark.slow
@requires_wide_fonts
def test_only_faces_that_actually_kern_the_pairs_join_the_kerned_band():
    """A face whose kerning never fires would make the kerned band a copy."""
    import measure_population_pairgaps as tool

    faces = tool.load_faces(WIDE)
    kerning = [key for key, font in faces if tool.face_kerns(font)]
    _, n_kerned = tool.pair_rows(faces[:8], kern=True)
    assert n_kerned == sum(1 for key, _ in faces[:8] if key in kerning)
    assert 0 < len(kerning) <= len(faces)


@pytest.mark.slow
@requires_wide_fonts
@requires_band
def test_a_shipped_build_reads_against_the_population():
    """End to end: the band lands on a real §c report, and the counts add up."""
    from phene_type.build.driver import build
    from phene_type.schema.loader import genome_root, load_corpus, load_genome

    genome = load_genome(genome_root() / "neutral-grotesque.yaml")
    result = build(load_corpus(), genome, renderer="grotesque")
    population = spacing_eval.load_population_pairgaps(PAIRGAPS)
    report = spacing_eval.evaluate(result.font, genome=genome.name,
                                   renderer="grotesque",
                                   population=population)

    summary = report.population
    assert summary["tier"] == "kern-off"
    assert summary["pairs_compared"] == (summary["pairs_in_band"]
                                         + summary["pairs_below_band"]
                                         + summary["pairs_above_band"])
    assert (summary["pairs_compared"] + summary["pairs_unbanded"]
            == len(report.pairs))
    assert summary["pairs_compared"] > 50
    banded = [r for r in report.pairs.values() if "population" in r]
    assert banded and all(r["population"][0] <= r["population"][1]
                          for r in banded)
    assert "## Population band" in spacing_eval.markdown(report)
