"""The release gates, cut over the population.

TEST-PLAN §"The two tier gates".  Judging a release by TEST-PLAN §a/§b/§c —
ink overlap against three close cousins, with a tolerance drawn from two of
their pairs — is what BOUNDARIES §2 rule 6 made untenable as *the* bar, so the
two population tiers are the gates and §a/§b/§c are a labelled fit test for the
one genome that declares a target face.  What is asserted here:

* **tier 1**, per shipped genome, renderer-free — the headline may not fall
  below the recorded value, and the set of named outliers may not grow.  It
  needs only the installed verdict artifacts, so it runs on a clean clone and
  in CI with no font at all.
* **tier 2**, per shipped genome x the ink renderer — no glyph may score below
  the population's own p05, and the median inside-envelope share may stand
  no more than the record's tolerance below its release baseline.
  Scoring *above* p95 is never a failure (EVALUATION-POPULATION §2.3 decision
  1: the map is the population's mean).  It needs the wide faces, which
  BOUNDARIES §3 keeps out of version control, so it skips on a clean clone
  exactly as the proprietary-reference tests in ``tests/conftest.py`` do.
  ``monoline`` is exempt for the reason TEST-PLAN §a exempts the monoline
  proof from IoU: a centreline proof cannot overlap ink.

**No threshold in this file is a number anybody chose.**  Every bar is the
last value the tree reached, recorded in ``tests/fixtures/population-gates.json``
by ``tools/record_population_gates.py`` — which is the only thing that writes
it.  A gate here can therefore be *passed*, or the record can be moved by a
tool run that prints what moved and which way; it cannot be quietly relaxed by
editing a constant in the test that failed.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from conftest import WIDE
from phene_type import api

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

FIXTURE = ROOT / "tests" / "fixtures" / "population-gates.json"

#: The wide fonts are re-fetchable, not tracked (BOUNDARIES §3 / .gitignore).
_WIDE_FONTS = sorted(list(WIDE.glob("*.ttf")) + list(WIDE.glob("*.otf")))
requires_wide_fonts = pytest.mark.skipif(
    len(_WIDE_FONTS) < 5,
    reason="refdata/wide/ has fewer than 5 font binaries (not version-"
           "controlled — fetch it with tools/fetch_fonts.py)")


@pytest.fixture(scope="module")
def record() -> dict:
    assert FIXTURE.is_file(), (
        f"{FIXTURE.relative_to(ROOT)} is missing — the gates have no recorded "
        f"bar; regenerate with tools/record_population_gates.py")
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# the record itself
# ---------------------------------------------------------------------------

def test_the_record_covers_every_shipped_genome(record):
    """A genome that ships without a recorded bar ships ungated.

    The gate is per genome by construction (no score in this project is ever
    "the engine's"), so adding a genome and not recording it would quietly
    shrink the gated set rather than fail anything.
    """
    recorded = set(record["tier1"]["genomes"])
    shipped = set(api.shipped_genomes())
    assert recorded == shipped, (
        f"tier 1's record and the shipped genomes disagree: "
        f"unrecorded {sorted(shipped - recorded)}, "
        f"stale {sorted(recorded - shipped)} — "
        f"rerun tools/record_population_gates.py")


def test_each_tier_2_pair_is_its_genome_under_its_own_renderer(record):
    """The recorded pairs are the shipped genomes, each under the renderer
    its own file names (``genome.renderer``), the exempt ones left out.

    The genome file is the one place the tree states which renderer draws a
    genome; a pair under any other renderer would gate a build nobody ships.
    """
    import record_population_gates as tool

    want = {f"{name}/{api.load_genome(name).renderer}"
            for name in api.shipped_genomes()
            if api.load_genome(name).renderer not in tool.EXEMPT}
    assert set(record["tier2"]["pairs"]) == want, (
        f"tier 2's pairs and the shipped genomes' own renderers disagree: "
        f"unrecorded {sorted(want - set(record['tier2']['pairs']))}, "
        f"stale {sorted(set(record['tier2']['pairs']) - want)} — rerun "
        f"tools/record_population_gates.py")


def test_the_recorder_asks_each_genome_for_its_renderer(monkeypatch):
    """No renderer is assumed: each genome is loaded and asked.

    Three stand-in genomes naming three renderers, the tier-2 measurement
    replaced by one that notes what it was asked: the serif genome is
    measured under ``serif``, the grotesque one under ``grotesque``, the
    monoline one not at all, and the record names the renderers it drew.
    """
    from types import SimpleNamespace

    import record_population_gates as tool

    drawn_by = {"sans": "grotesque", "slab": "serif", "proof": "monoline"}
    asked: list[str] = []

    def load_genome(name):
        asked.append(name)
        return SimpleNamespace(name=name, renderer=drawn_by[name])

    measured: list[tuple[str, str]] = []

    def measure_tier2(name, renderer, faces, band):
        measured.append((name, renderer))
        return {"median_inside_envelope": 0.75, "glyphs_below_band": 0}

    monkeypatch.setattr(tool.api, "load_genome", load_genome)
    monkeypatch.setattr(tool, "measure_tier2", measure_tier2)
    monkeypatch.setattr(tool, "load_faces", lambda: (["a face"], None))
    monkeypatch.setattr(tool, "head_commit", lambda: "0000000")

    record, notes = tool.build_record(sorted(drawn_by), tier1=False,
                                      tier2=True, previous={})
    assert not notes
    assert sorted(asked) == sorted(drawn_by), "every genome is asked"
    assert sorted(measured) == [("sans", "grotesque"), ("slab", "serif")]
    assert sorted(record["tier2"]["pairs"]) == ["sans/grotesque", "slab/serif"]
    assert record["tier2"]["renderer"] == "grotesque, serif"
    assert set(record["tier2"]["baseline"]["pairs"]) == {
        "sans/grotesque", "slab/serif"}, \
        "a pair first recorded enters the baseline at its first reading"


# ---------------------------------------------------------------------------
# tier 1 — the skeleton against the population, renderer-free
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


@pytest.mark.parametrize("name", api.shipped_genomes())
def test_tier_1_headline_does_not_fall(record, corpus, name):
    """The share of population measures the skeleton lands inside is a ratchet.

    Compared as a ratio of the two integer counts, not as the rounded float
    the record also carries, so there is no epsilon anywhere in tier 1 and no
    room for a rounding argument about whether a bar moved.
    """
    was = record["tier1"]["genomes"][name]
    genome = api.load_genome(name)
    report = api.evaluate_skeleton(api.resolve(corpus, genome), genome=genome)
    assert report.headline is not None, \
        f"{name}: tier 1 read no measure at all"
    floor = int(was["inside"]) / int(was["read"])
    assert report.headline >= floor, (
        f"tier 1 {name}: the skeleton lands inside the population on "
        f"{len(report.inside)}/{len(report.read)} measures "
        f"({report.headline:.1%}), below the recorded "
        f"{was['inside']}/{was['read']} ({floor:.1%}).  Newly outside: "
        f"{sorted(set(s.measure for s in report.outliers) - set(was['outliers']))}")


@pytest.mark.parametrize("name", api.shipped_genomes())
def test_tier_1_outliers_do_not_grow(record, corpus, name):
    """A measure that was inside the population and is now outside is a failure.

    The other direction is not: an outlier that resolves passes here and is
    recorded away by ``tools/record_population_gates.py``, which tightens the
    bar behind it.  That asymmetry is the whole ratchet.
    """
    was = set(record["tier1"]["genomes"][name]["outliers"])
    genome = api.load_genome(name)
    report = api.evaluate_skeleton(api.resolve(corpus, genome), genome=genome)
    now = {score.measure: score for score in report.outliers}
    gained = sorted(set(now) - was)
    detail = []
    for measure in gained:
        score = now[measure]
        z = "z n/a" if score.z is None else f"z {score.z:+.2f}"
        detail.append(f"{measure} (value {score.value}, {z})")
    assert not gained, (
        f"tier 1 {name}: {len(gained)} measure(s) left the population that "
        f"were inside it when the record was taken — "
        f"{'; '.join(detail)}.  Either the resolver moved a structural point "
        f"or the corpus did; record it away only if it is right.")


# ---------------------------------------------------------------------------
# tier 2 — a renderer/genome pair's ink against the population's ink
# ---------------------------------------------------------------------------

@pytest.mark.slow
@requires_wide_fonts
def test_tier_2_holds_for_every_shipped_pair(record):
    """Tier 2 for every shipped genome x the ink renderer, in one test.

    One test rather than one per genome, and one loop rather than five: the
    consensus map is the same 75-face average for every genome, so it is built
    once here and reused (``record_population_gates._shared_consensus_maps``).
    Split across xdist workers each would rebuild the whole population's
    rasters, which is five times the work for the same five numbers.

    Two assertions per pair, and only two: **no glyph below p05** — where the
    population's own leave-one-out disagreement ends, so a glyph under it is
    one the population would not own — and **the median inside-envelope share
    stands no more than the tolerance below the release baseline**.  Above p95 is deliberately not asserted on: the map is the
    population's mean and a centred face beats its own members.
    """
    import record_population_gates as tool

    tier2 = record["tier2"]
    faces, band = tool.load_faces()
    assert faces, "the wide fonts are on disk but the population loaded empty"
    tolerance = float(tier2["tolerance"])
    baseline = tier2["baseline"]["pairs"]

    failures: list[str] = []
    with tool._shared_consensus_maps():
        for name, renderer in tool.tier2_pairs(api.shipped_genomes()):
            key = f"{name}/{renderer}"
            was = tier2["pairs"].get(key)
            if was is None:
                failures.append(f"{key}: no recorded bar — rerun "
                                f"tools/record_population_gates.py")
                continue
            now = tool.measure_tier2(name, renderer, faces, band)
            if now["glyphs_below_band"]:
                failures.append(
                    f"{key}: {now['glyphs_below_band']} of "
                    f"{now['glyphs_banded']} glyph(s) score below the "
                    f"population's p05 — {', '.join(now['below_band_glyphs'])} "
                    f"— the population would not own them; the recorded count "
                    f"is {was['glyphs_below_band']}")
            floor = float(baseline[key]) - tolerance
            if now["median_inside_envelope"] < floor - 1e-9:
                failures.append(
                    f"{key}: median inside-envelope "
                    f"{now['median_inside_envelope']:.4f} is below "
                    f"{floor:.4f}, the release baseline "
                    f"{float(baseline[key]):.4f} less the tolerance "
                    f"{tolerance} — this pair's ink has moved out of the "
                    f"population's envelope")
    assert not failures, "tier 2 gate:\n" + "\n".join(failures)


# ---------------------------------------------------------------------------
# the ratchet's own arithmetic, on rows written out by hand
# ---------------------------------------------------------------------------

def test_the_ratchet_reports_a_drop_and_a_rise_differently():
    """Synthetic rows, no fonts: the two directions are not symmetric.

    Both tiers are ratchets, and a ratchet is exactly the claim that a fall
    and a rise mean different things.  The real populations exercise the same
    two functions above; this pins what they *say* when a bar moves, which is
    the half a passing tree can never demonstrate.
    """
    import record_population_gates as tool

    was = {"g": {"inside": 50, "read": 60, "headline": 0.8333,
                 "outliers": ["one", "two"]}}
    fell = {"g": {"inside": 49, "read": 60, "headline": 0.8167,
                  "outliers": ["one", "two"]}}
    rose = {"g": {"inside": 51, "read": 60, "headline": 0.85,
                  "outliers": ["one"]}}
    gained = {"g": {"inside": 50, "read": 60, "headline": 0.8333,
                    "outliers": ["one", "two", "three"]}}

    drops, moves = tool.diff_tier1(was, fell)
    assert len(drops) == 1 and "BELOW" in drops[0] and not moves
    drops, moves = tool.diff_tier1(was, rose)
    assert not drops, "a headline that rose is not a lowered bar"
    assert any("resolved" in line for line in moves)
    drops, _ = tool.diff_tier1(was, gained)
    assert len(drops) == 1 and "three" in drops[0], \
        "a new outlier at an unchanged headline must still fail"

    base = {"p": {"median_inside_envelope": 0.75, "glyphs_below_band": 0}}
    tol = tool.TIER2_TOLERANCE
    drops, _ = tool.diff_tier2(
        base, {"p": {"median_inside_envelope": 0.70, "glyphs_below_band": 0}})
    assert len(drops) == 1 and "BELOW" in drops[0]
    drops, _ = tool.diff_tier2(
        base, {"p": {"median_inside_envelope": 0.80, "glyphs_below_band": 1}})
    assert len(drops) == 2, \
        "a glyph below p05 fails even when the median rose"
    # the median is held to the RELEASE baseline less the tolerance, not to
    # the last commit: a fall within the tolerance of the baseline passes ...
    drops, moves = tool.diff_tier2(
        base, {"p": {"median_inside_envelope": 0.75 - tol / 2,
                     "glyphs_below_band": 0}}, baseline={"p": 0.75})
    assert not drops and moves, "a fall inside the tolerance is a move"
    # ... a run of such falls does not ratchet the floor down ...
    drops, _ = tool.diff_tier2(
        {"p": {"median_inside_envelope": 0.75 - tol / 2,
               "glyphs_below_band": 0}},
        {"p": {"median_inside_envelope": 0.75 - 1.5 * tol,
               "glyphs_below_band": 0}}, baseline={"p": 0.75})
    assert len(drops) == 1, "the floor is the baseline's, not the last commit's"
    # ... and a pair the baseline does not hold is held to its last record
    drops, _ = tool.diff_tier2(
        base, {"p": {"median_inside_envelope": 0.75 - 1.5 * tol,
                     "glyphs_below_band": 0}})
    assert len(drops) == 1


@pytest.mark.slow
@requires_wide_fonts
def test_tier_2_records_no_bar_for_the_exempt_renderer(record):
    """`monoline` is exempt, and the record must say so rather than omit it.

    TEST-PLAN §a exempts the monoline proof from IoU because a centreline
    cannot overlap ink; an ink envelope is the same instrument and inherits
    the same exemption.  An exemption that is only an absence is an exemption
    nobody can audit, so it is written down and checked here.
    """
    assert "monoline" in record["tier2"]["exempt"], \
        "the record does not state monoline's exemption"
    assert not any(pair.endswith("/monoline")
                   for pair in record["tier2"]["pairs"]), \
        "a monoline pair is recorded; the renderer is exempt from tier 2"


@pytest.mark.slow
@requires_wide_fonts
def test_the_recorded_tier_2_bar_is_the_population_it_names(record):
    """The bar was measured against the faces that are on disk now.

    A record taken over 75 faces and checked against 40 is not a ratchet, it
    is two different measurements wearing one number.
    """
    import record_population_gates as tool

    faces, _ = tool.load_faces()
    for pair, row in record["tier2"]["pairs"].items():
        assert row["n_faces"] == len(faces), (
            f"{pair}: recorded against {row['n_faces']} faces, "
            f"{len(faces)} are on disk — remeasure with "
            f"tools/record_population_gates.py before trusting the bar")
