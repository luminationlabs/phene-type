"""Tier 2 — the ink envelope (EVALUATION-POPULATION §2.3) and the §2.1 subset rule.

Two populations are exercised here, deliberately distinguished:

* a **synthetic** one — squares and rectangles built straight into
  :class:`~phene_type.evaluate.raster.GlyphShape` — which pins the arithmetic
  of the consensus map and both membership scores to numbers that can be read
  off by hand, and which needs no font file at all;
* the **real** wide population under ``refdata/wide/``, which BOUNDARIES §3
  keeps out of version control, so every test that touches it skips on a clean
  clone exactly as the font-dependent tests in ``tests/conftest.py`` do.

``tools/select_subset.py``'s determinism is tested on both: a synthetic matrix
with three separated clumps, where the right answer is known, and the shipped
``subsets.json``, which must reproduce from the embedding it names.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

from conftest import REFDATA, WIDE
from phene_type.evaluate import envelope
from phene_type.model import population
from phene_type.evaluate.raster import (
    GlyphShape,
    polygon_contour,
    rasterize_shape,
)
from phene_type.evaluate.shape import aligned_coverage, soft_iou

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

#: The wide fonts are re-fetchable, not tracked (BOUNDARIES §3 / .gitignore).
_WIDE_FONTS = sorted(list(WIDE.glob("*.ttf")) + list(WIDE.glob("*.otf")))
requires_wide_fonts = pytest.mark.skipif(
    len(_WIDE_FONTS) < 5,
    reason="refdata/wide/ has fewer than 5 font binaries (not version-"
           "controlled — fetch it with tools/fetch_fonts.py)")
requires_style_space = pytest.mark.skipif(
    not (WIDE / "style-space.json").is_file(),
    reason="refdata/wide/style-space.json not present (per-face raw artifact, "
           "not version-controlled — regenerate with tools/style_space.py)")

#: A raster this coarse still lands every edge of the synthetic shapes on a
#: pixel boundary, so the expected coverages below are exact, not approximate.
PX = 16


def box(width: float, height: float = 100.0, *, name: str = "x",
        source: str = "synthetic") -> GlyphShape:
    """A filled rectangle sitting on the baseline, x-height 100 units."""
    return GlyphShape(
        name=name,
        contours=(polygon_contour([(0.0, 0.0), (width, 0.0),
                                   (width, height), (0.0, height)]),),
        x_height=100.0, upem=1000, source=source)


# ---------------------------------------------------------------------------
# the consensus map
# ---------------------------------------------------------------------------

def test_stack_reduces_to_the_pairwise_alignment():
    """Two faces stacked are exactly what §a's ``aligned_coverage`` produces.

    The map's alignment is not a second convention; if these two ever differ,
    tier 2 is scoring a superposition §a would not recognise.
    """
    a = rasterize_shape(box(100.0), x_height_px=PX)
    b = rasterize_shape(box(60.0, 70.0), x_height_px=PX)
    stack, baseline = envelope.stack_rasters([a, b])
    expected_a, expected_b = aligned_coverage(a, b)
    assert np.array_equal(stack[0], expected_a)
    assert np.array_equal(stack[1], expected_b)
    assert baseline == max(a.baseline_row, b.baseline_row)


def test_consensus_map_is_the_fraction_of_faces_with_ink():
    """Three wide faces and one narrow: 1.0 where all four ink, 0.75 where three."""
    shapes = [box(100.0), box(100.0), box(100.0), box(50.0)]
    cmap = envelope.consensus_from_shapes(
        "x", shapes, labels=list("abcd"), x_height_px=PX)
    assert cmap.n_faces == 4
    assert cmap.faces == ("a", "b", "c", "d")
    assert cmap.coverage.shape == (PX, PX)
    # the narrow face covers the left half, so every face inks it
    assert np.allclose(cmap.coverage[:, :PX // 2], 1.0)
    assert np.allclose(cmap.coverage[:, PX // 2:], 0.75)
    assert cmap.mask(0.9).sum() == PX * PX // 2
    assert cmap.mask(0.5).sum() == PX * PX


def test_a_unanimous_population_is_its_own_map():
    """n copies of one face average to that face — the map's degenerate case."""
    cmap = envelope.consensus_from_shapes("x", [box(100.0)] * 5, x_height_px=PX)
    raster = rasterize_shape(box(100.0), x_height_px=PX)
    assert np.allclose(cmap.coverage, raster.coverage)
    assert soft_iou(cmap.coverage, raster.coverage) == pytest.approx(1.0)


def test_a_map_needs_a_face():
    with pytest.raises(ValueError, match="at least one face"):
        envelope.consensus_from_shapes("x", [])


def test_labels_must_match_the_shapes():
    with pytest.raises(ValueError, match="disagree in length"):
        envelope.consensus_from_shapes("x", [box(100.0)], labels=["a", "b"])


def test_consensus_map_drops_a_face_that_lacks_the_glyph():
    """``n_faces`` counts the faces that voted, not the faces that were offered."""

    class _Face:
        def __init__(self, width: float | None) -> None:
            self._width = width

        def shape(self, char: str) -> GlyphShape:
            if self._width is None:
                raise KeyError(char)
            return box(self._width)

    cmap = envelope.consensus_map(
        "x", [("has", _Face(100.0)), ("lacks", _Face(None)),
              ("has2", _Face(50.0))], x_height_px=PX)
    assert cmap.n_faces == 2
    assert cmap.faces == ("has", "has2")


# ---------------------------------------------------------------------------
# envelope membership
# ---------------------------------------------------------------------------

def test_membership_of_a_face_that_draws_the_consensus():
    """Ink exactly on the envelope: all of it inside, none of the core missed."""
    consensus = np.zeros((4, 4))
    consensus[:, :2] = 1.0
    ours = np.zeros((4, 4))
    ours[:, :2] = 1.0
    inside, missed = envelope.envelope_membership(ours, consensus)
    assert inside == pytest.approx(1.0)
    assert missed == pytest.approx(0.0)


def test_ink_where_nobody_else_draws_leaves_the_envelope():
    """Half our ink sits where only 20% of faces ink: ``inside`` reads 0.5."""
    consensus = np.zeros((4, 4))
    consensus[:, :2] = 1.0
    consensus[:, 2:] = 0.2
    ours = np.ones((4, 4))
    inside, _ = envelope.envelope_membership(ours, consensus)
    assert inside == pytest.approx(0.5)


def test_missed_consensus_is_weighted_by_how_much_the_population_agrees():
    """Ink almost everybody draws counts more than ink that scrapes the bar.

    Two high-consensus columns are left blank, one at 1.0 and one at 0.8; the
    miss is 1.8 / (1.0 + 0.8 + 0.9) = 0.667, not the 2/3 of columns a bare
    count would report — the same 2/3 here by construction is a coincidence of
    the third column's weight, so the fourth column pins the weighting.
    """
    consensus = np.array([[1.0, 0.8, 0.9, 0.1]] * 4)
    ours = np.array([[0.0, 0.0, 1.0, 1.0]] * 4)
    inside, missed = envelope.envelope_membership(
        ours, consensus, envelope_fraction=0.5, consensus_fraction=0.75)
    assert missed == pytest.approx(1.8 / 2.7)
    # our ink is half inside (the 0.9 column) and half outside (the 0.1 column)
    assert inside == pytest.approx(0.5)


def test_membership_with_no_ink_and_no_core_is_zero_not_an_error():
    zero = np.zeros((3, 3))
    assert envelope.envelope_membership(zero, zero) == (0.0, 0.0)


def test_membership_refuses_mismatched_canvases():
    with pytest.raises(ValueError, match="raster shapes differ"):
        envelope.envelope_membership(np.zeros((2, 2)), np.zeros((3, 3)))


def test_the_band_file_is_optional():
    assert envelope.load_band(Path("does/not/exist.json")) == {}


# ---------------------------------------------------------------------------
# the subset rule (EVALUATION-POPULATION §2.1)
# ---------------------------------------------------------------------------

def _three_clumps() -> np.ndarray:
    """Three tight, well-separated clumps of five points in the plane."""
    centres = [(0.0, 0.0), (10.0, 0.0), (0.0, 10.0)]
    rows = []
    for cx, cy in centres:
        for i in range(5):
            rows.append((cx + 0.01 * i, cy - 0.01 * i))
    return np.array(rows, dtype=np.float64)


def test_kmedoids_finds_the_clumps_and_does_not_move():
    from phene_type.evaluate.subsets import kmedoids

    rows = _three_clumps()
    distance = np.linalg.norm(rows[:, None, :] - rows[None, :, :], axis=2)
    medoids, cost, _ = kmedoids(distance, 3, seed=0)
    assert sorted(m // 5 for m in medoids) == [0, 1, 2]   # one per clump
    assert cost < 1.0
    for seed in (0, 1, 17, 4242):
        assert kmedoids(distance, 3, seed=seed)[0] == medoids


def test_kmedoids_refuses_an_impossible_k():
    from phene_type.evaluate.subsets import kmedoids

    distance = np.zeros((4, 4))
    with pytest.raises(ValueError, match="k must be in 1..4"):
        kmedoids(distance, 5)


@pytest.mark.slow
@requires_style_space
@requires_wide_fonts
def test_the_rule_reproduces_and_answers_in_roles():
    """§2.1: the rule chose the faces, so re-running it must choose them again.

    There is no shipped subset file to reproduce: the rule is a library
    function every consumer
    calls at run time, and its output is a gitignored cache nothing reads as
    an authority.  What has to hold is that the rule is DETERMINISTIC and
    answers in roles, so this runs it twice, at both scopes, and compares.
    """
    from phene_type.evaluate import subsets

    refdata = WIDE.parent
    assert set(subsets.RULES) >= {"class-1", "span-8"}
    for name, rule in subsets.RULES.items():
        first = subsets.select_subset(name, refdata)
        again = subsets.select_subset(name, refdata)
        assert first["faces"] == again["faces"], name
        assert first["roles"] == again["roles"], name
        assert len(first["roles"]) == len(first["faces"]), name
        assert rule.why_k and rule.purpose, f"{name}: no reason recorded"
        if rule.scope == "population":
            assert len(first["faces"]) == rule.k, name


@pytest.mark.slow
@requires_style_space
@requires_wide_fonts
def test_every_chosen_face_is_a_manifest_face_with_a_file():
    """BOUNDARIES §3: the answer is a selection record, not a per-face table.

    No chosen face is excluded for being one of the "narrow references": the
    population's drop-in faces are candidates on exactly the same terms as
    every fetched one, and the rule may land on either.  What is asserted is
    only that every ROLE resolves to a manifest face whose file the manifest
    records and which is on this machine.
    """
    from phene_type.evaluate import subsets
    from phene_type.model.population import manifest

    refdata = WIDE.parent
    index = manifest(refdata)
    for name in subsets.RULES:
        record = subsets.select_subset(name, refdata)
        for role, member in record["roles"].items():
            face = member["face"]
            assert face in index, f"{name}/{role}: not a manifest face"
            entry = index[face]
            assert entry.get("file") or entry.get("drop_in_file"), \
                f"{name}/{role}: the manifest records no file"
            assert (refdata / member["path"]).exists(), \
                f"{name}/{role}: {member['path']} is not on this machine"


# ---------------------------------------------------------------------------
# the real population
# ---------------------------------------------------------------------------

@pytest.mark.slow
@requires_wide_fonts
def test_the_population_loads_and_excludes_the_narrow_references():
    faces = envelope.load_population(WIDE)
    assert len(faces) >= 5
    labels = [label for label, _ in faces]
    assert labels == sorted(labels)
    # EVALUATION-POPULATION §2.1: a manifest entry with no ``file`` of its own
    # is measured out of ``refdata/`` and is NOT part of this population.  The
    # keys to exclude are read from the manifest rather than written out here
    # -- the manifest is the one tracked file that spells a face -- which
    # also makes this an exact test rather than a
    # spot check of three.
    index = json.loads((WIDE / "faces.json").read_text(encoding="utf-8"))
    narrow = {key for key, entry in index.items() if not entry.get("file")}
    assert narrow, "the manifest records no narrow reference to exclude"
    assert not (narrow & set(labels))


@pytest.mark.slow
@requires_wide_fonts
def test_load_population_refuses_a_face_it_has_never_heard_of():
    with pytest.raises(KeyError, match="no such face"):
        envelope.load_population(WIDE, only=["NotAFace"])


@pytest.mark.slow
@requires_wide_fonts
def test_a_real_consensus_map_behaves_like_a_distribution():
    """Every pixel is a fraction of faces; the letter's core is unanimous."""
    faces = envelope.load_population(WIDE)[:12]
    cmap = envelope.consensus_map("o", faces, x_height_px=64)
    assert cmap.n_faces == len(faces)
    assert cmap.coverage.min() >= 0.0
    assert cmap.coverage.max() <= 1.0
    assert cmap.mask(envelope.DEFAULT_CONSENSUS_FRACTION).any(), \
        "no pixel of o that three quarters of the faces agree on"
    # a member of the population scores itself well inside its own envelope
    ours = rasterize_shape(faces[0][1].shape("o"), x_height_px=64)
    mine, theirs = envelope._superimpose(ours, cmap)
    inside, missed = envelope.envelope_membership(mine, theirs)
    assert inside > 0.75
    assert missed < 0.25


@pytest.mark.slow
@requires_wide_fonts
def test_leave_one_out_matches_a_map_rebuilt_without_the_face():
    """The band tool's subtraction shortcut is the map it claims to be.

    ``tools/measure_population_band.py`` never rebuilds a map; it sums the
    stack once and subtracts.  If that ever stopped agreeing with an honest
    rebuild, every number in ``population-band.json`` would be wrong and
    nothing else would notice.
    """
    faces = envelope.load_population(WIDE)[:8]
    shapes = [font.shape("n") for _, font in faces]
    stack, baseline = envelope.stack_rasters(
        [rasterize_shape(shape, x_height_px=64) for shape in shapes])
    total = stack.sum(axis=0)
    n = stack.shape[0]

    for i in (0, n - 1):
        shortcut = (total - stack[i]) / (n - 1)
        rebuilt = envelope.consensus_from_shapes(
            "n", [s for j, s in enumerate(shapes) if j != i], x_height_px=64)
        mine, theirs = envelope._superimpose(
            envelope.Raster(stack[i], 64.0, 1.0, 1.0, baseline), rebuilt)
        assert soft_iou(stack[i], shortcut) == pytest.approx(
            soft_iou(mine, theirs), abs=1e-9)


@pytest.mark.slow
@requires_wide_fonts
def test_a_build_scores_against_the_population():
    """The whole tier-2 path over a shipped pair, on a handful of glyphs."""
    from phene_type import api

    result = api.build(api.load_corpus(),
                       api.load_genome("neutral-grotesque"),
                       renderer="grotesque")
    faces = envelope.load_population(WIDE)[:10]
    band = {"glyphs": {"o": {"median": 0.6, "p05": 0.4, "p95": 0.75}}}
    report = envelope.evaluate(result, faces, glyphs=["o", "n"],
                               x_height_px=64, band=band)

    assert report.genome == "neutral-grotesque"
    assert report.renderer == "grotesque"
    assert set(report.glyphs) == {"o", "n"}
    for name, row in report.glyphs.items():
        assert 0.0 < row["soft_iou"] <= 1.0, name
        assert 0.0 <= row["inside_envelope"] <= 1.0, name
        assert 0.0 <= row["missed_consensus"] <= 1.0, name
        assert row["n_faces"] == len(faces)
    assert "in_band" in report.glyphs["o"]        # the band was consulted
    assert "in_band" not in report.glyphs["n"]    # and only where it speaks
    assert report.summary["n_glyphs"] == 2
    assert "# Tier 2" in envelope.markdown(report)

    # the two sides of the band mean opposite things and are counted apart:
    # below p05 is a defect, above p95 is a face nearer the population's mean
    # than its own members are.
    lopsided = {"glyphs": {"o": {"median": 0.5, "p05": 0.0, "p95": 0.001},
                           "n": {"median": 0.5, "p05": 0.999, "p95": 1.0}}}
    split = envelope.evaluate(result, faces, glyphs=["o", "n"],
                              x_height_px=64, band=lopsided)
    assert split.summary["glyphs_banded"] == 2
    assert split.summary["glyphs_in_band"] == 0
    assert split.summary["glyphs_above_band"] == 1
    assert split.summary["glyphs_below_band"] == 1
    text = envelope.markdown(split)
    assert "| above |" in text and "| **below** |" in text


@pytest.mark.slow
@requires_wide_fonts
def test_a_per_face_score_appears_only_when_it_is_asked_for():
    """BOUNDARIES §2.6: a per-face IoU is a fit test and is labelled as one."""
    from phene_type import api

    result = api.build(api.load_corpus(),
                       api.load_genome("neutral-grotesque"),
                       renderer="grotesque")
    faces = envelope.load_population(WIDE)[:6]
    target = faces[0][0]

    plain = envelope.evaluate(result, faces, glyphs=["o"], x_height_px=64)
    assert "fit" not in plain.glyphs["o"]
    assert "Fit test" not in envelope.markdown(plain)

    fitted = envelope.evaluate(result, faces, glyphs=["o"], x_height_px=64,
                               fit_target=[target])
    assert set(fitted.glyphs["o"]["fit"]) == {target}
    assert 0.0 < fitted.glyphs["o"]["fit"][target] <= 1.0
    assert "NOT a population score" in envelope.markdown(fitted)

    with pytest.raises(KeyError, match="not in the population"):
        envelope.evaluate(result, faces, glyphs=["o"], x_height_px=64,
                          fit_target=["NotAFace"])


def test_an_absent_population_reports_itself_rather_than_nothing():
    """An installed copy has no refdata at all; the report must say so."""

    class _Result:
        genome_name = "neutral-grotesque"
        renderer_name = "grotesque"
        resolved: dict = {}
        outlines: dict = {}

    report = envelope.evaluate(_Result(), [])
    assert report.glyphs == {}
    assert report.notes and "BOUNDARIES §3" in report.notes[0]
    assert "no wide reference face" in envelope.markdown(report)


# ---------------------------------------------------------------------------
# the published band
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not (WIDE / "population-band.json").is_file(),
                    reason="refdata/wide/population-band.json not yet measured")
def test_the_band_artifact_is_aggregates_only():
    """BOUNDARIES §3: n, median and percentiles — never a face's own row."""
    blob = envelope.load_band(WIDE / "population-band.json")
    assert blob["generated_by"] == "tools/measure_population_band.py"
    faces = set(population.face_index(REFDATA))   # the manifest, not its cache
    text = json.dumps(blob)
    for face in faces:
        assert f'"{face}"' not in text, f"{face} named in the published band"
    for character, row in blob["glyphs"].items():
        assert row["n"] >= 3, character
        assert 0.0 <= row["p05"] <= row["median"] <= row["p95"] <= 1.0, character
        assert set(row) == {"n", "median", "p05", "p95", "mean", "sd",
                            "min", "max"}, character


def test_the_band_tables_cover_every_character_the_corpus_scores():
    """Both band tables hold a row or an absence for every scored character.

    Tier 2 bands only the glyphs these two tables carry, and they are
    regenerated only by `tools/regenerate_all.py --full`, which needs the
    fonts.  A character added to the corpus would otherwise go unbanded with
    no failing check on a clone; this reads the tracked tables and the
    corpus, and no font.
    """
    import measure_population_band

    want = set(measure_population_band.corpus_characters())
    band = envelope.load_band(WIDE / "population-band.json")
    have = set(band["glyphs"]) | set(band["aggregate"]["glyphs_absent"])
    assert have == want, (
        f"population-band.json lacks {''.join(sorted(want - have))!r} and "
        f"has {''.join(sorted(have - want))!r} the corpus does not score; "
        "regenerate it with tools/measure_population_band.py")
    classes = json.loads(
        (WIDE / "population-band-classes.json").read_text("utf-8"))
    for name, block in classes["classes"].items():
        have = set(block["glyphs"]) | set(block["glyphs_absent"])
        assert have == want, (
            f"population-band-classes.json's {name} lacks "
            f"{''.join(sorted(want - have))!r}; regenerate it with "
            "tools/measure_population_band.py --by-class")


# ---------------------------------------------------------------------------
# the class reading (EVALUATION-POPULATION §4.5) — reported BESIDE the
# population's, never in place of it, and gating nothing
# ---------------------------------------------------------------------------

class _Face:
    """A face that draws one rectangle for every character."""

    def __init__(self, width: float) -> None:
        self._width = width

    def shape(self, char: str) -> GlyphShape:
        return box(self._width)


class _Build:
    """The three attributes ``envelope.evaluate`` reads off a ``BuildResult``."""

    genome_name = "synthetic"
    renderer_name = "grotesque"

    def __init__(self, width: float) -> None:
        self.outlines = {"x": list(box(width).contours)}

        class _Glyph:
            codepoint = ord("x")

            class frame:
                x_height = 100.0
                upm = 1000

        self.resolved = {"x": _Glyph()}


def _synthetic_population():
    """Four faces of two classes, so the two maps say different things.

    ``house`` draws the letter 50 units wide (three faces), ``other`` 100
    (three), so the whole-population map is 1.0 on the left half and 0.5 on the
    right while the ``house`` map is 1.0 and 0.0 — which is exactly §4.5's
    situation: ink that follows a style class rather than the grand mean of
    two classes at once.  Three faces a class, because ``MIN_CLASS_FACES``
    is 3.
    """
    faces = [("h1", _Face(50.0)), ("h2", _Face(50.0)), ("h3", _Face(50.0)),
             ("o1", _Face(100.0)), ("o2", _Face(100.0)), ("o3", _Face(100.0))]
    classes = {"h1": "house", "h2": "house", "h3": "house",
               "o1": "other", "o2": "other", "o3": "other"}
    return faces, classes


def test_class_population_is_the_faces_class_column_and_nothing_else():
    faces, classes = _synthetic_population()
    kin = envelope.class_population(faces, "house", classes=classes)
    assert [label for label, _ in kin] == ["h1", "h2", "h3"]
    assert envelope.class_population(faces, "", classes=classes) == []
    assert envelope.class_population(faces, "nobody", classes=classes) == []


def test_face_classes_reads_the_index_and_survives_its_absence(tmp_path):
    (tmp_path / "faces.json").write_text(json.dumps({
        "A": {"serif": False, "style": "humanist", "file": "A.ttf"},
        "B": {"serif": True, "style": "old-style", "file": "B.ttf"},
        "C": {"file": None},                      # a narrow reference: no class
    }), encoding="utf-8")
    assert envelope.face_classes(tmp_path) == {"A": "sans/humanist", "B": "serif"}
    assert envelope.face_classes(tmp_path / "nowhere") == {}


def test_the_class_reading_adds_a_column_and_moves_no_population_number():
    """§4.5's first rule: every existing key keeps its existing value.

    The population reading is the bar (BOUNDARIES §2 rule 6), so declaring a
    class must be unable to change one number a gate reads.
    """
    faces, classes = _synthetic_population()
    result = _Build(50.0)              # drawn like the ``house`` class, not
                                       # the mean
    plain = envelope.evaluate(result, faces, glyphs=["x"], x_height_px=PX)
    withclass = envelope.evaluate(result, faces, glyphs=["x"], x_height_px=PX,
                                  style_class="house", classes=classes)

    population_keys = set(plain.glyphs["x"])
    assert set(withclass.glyphs["x"]) == population_keys | {"class"}
    for key in population_keys:
        assert withclass.glyphs["x"][key] == plain.glyphs["x"][key], key
    for key, value in plain.summary.items():
        assert withclass.summary[key] == value, key
    assert "class" not in plain.summary          # and nothing appears unasked

    # our ink IS the ``house`` class's ink: the class map scores it 1.0 where
    # the population's — an average over both classes — scores 0.5/0.75.
    row = withclass.glyphs["x"]["class"]
    assert row["class"] == "house" and row["n_faces"] == 3
    assert row["soft_iou"] == pytest.approx(1.0)
    assert withclass.glyphs["x"]["soft_iou"] == pytest.approx(2 / 3, abs=1e-4)
    assert row["inside_envelope"] == pytest.approx(1.0)
    assert row["missed_consensus"] == pytest.approx(0.0)
    assert withclass.summary["class_n_faces"] == 3
    assert withclass.summary["class_median_soft_iou"] == pytest.approx(1.0)
    assert "REPORT-ONLY" in envelope.markdown(withclass)
    assert "class reading" not in envelope.markdown(plain)


def test_a_class_the_population_barely_carries_is_refused_not_estimated():
    """The ``min_faces`` discipline, applied to a class as it is to a glyph."""
    faces, classes = _synthetic_population()
    classes = dict(classes, o3="lonely")
    report = envelope.evaluate(_Build(50.0), faces, glyphs=["x"],
                               x_height_px=PX, style_class="lonely",
                               classes=classes)
    assert "class" not in report.glyphs["x"]
    assert "class" not in report.summary
    assert any("class reading skipped" in note for note in report.notes)


def test_a_small_class_is_marked_thin_wherever_it_is_reported():
    """A band whose p05 no face witnesses says so — row, summary, page, JSON."""
    faces, classes = _synthetic_population()   # three house faces: thin
    report = envelope.evaluate(_Build(50.0), faces, glyphs=["x"],
                               x_height_px=PX, style_class="house",
                               classes=classes)
    assert report.n_class_faces == 3 < envelope.THIN_CLASS_N
    assert report.glyphs["x"]["class"]["thin"] is True
    assert report.summary["class_thin_band"] is True
    assert any("THIN band" in note for note in report.notes)
    assert "**This band is THIN**" in envelope.markdown(report)
    assert json.loads(report.to_json())["class_reading"]["thin"] is True


def test_a_glyph_is_a_finding_only_when_it_misses_both_bands():
    """§4.5's third rule, in all four combinations of the two bands."""
    faces, classes = _synthetic_population()
    result = _Build(75.0)                 # neither house's ink, so both bands
    high = {"p05": 0.99, "p95": 1.0}      # nothing we draw can reach it
    low = {"p05": 0.0, "p95": 1.0}        # anything we draw is inside

    def verdict(population_band, class_band):
        report = envelope.evaluate(
            result, faces, glyphs=["x"], x_height_px=PX, style_class="house",
            classes=classes,
            band={"glyphs": {"x": dict(population_band, median=0.5)}},
            class_band={"glyphs": {"x": dict(class_band, median=0.5)}})
        return report, report.glyphs["x"]["class"]["verdict"]

    report, name = verdict(high, high)
    assert name == "below-both"
    assert report.summary["glyphs_below_both"] == 1
    assert report.summary["below_both_glyphs"] == ["x"]
    assert report.summary["glyphs_class_explained"] == 0

    report, name = verdict(high, low)
    assert name == "class-explained"
    assert report.summary["glyphs_below_both"] == 0
    assert report.summary["glyphs_class_explained"] == 1
    assert report.summary["class_explained_glyphs"] == ["x"]
    # the population's own count is untouched by the explanation
    assert report.summary["glyphs_below_band"] == 1

    assert verdict(low, high)[1] == "below-class-only"
    assert verdict(low, low)[1] == "in-band-somewhere"


def test_a_class_band_that_was_never_measured_borrows_no_other_band():
    faces, classes = _synthetic_population()
    report = envelope.evaluate(
        _Build(50.0), faces, glyphs=["x"], x_height_px=PX,
        style_class="house", classes=classes,
        band={"glyphs": {"x": {"p05": 0.0, "p95": 1.0, "median": 0.5}}})
    row = report.glyphs["x"]["class"]
    assert "band" not in row and "verdict" not in row
    assert "in_band" in report.glyphs["x"]      # the population's, still there
    assert envelope.load_class_band("house", Path("does/not/exist.json")) == {}


@pytest.mark.skipif(not (WIDE / "population-band-classes.json").is_file(),
                    reason="refdata/wide/population-band-classes.json not yet "
                           "measured (tools/measure_population_band.py "
                           "--by-class)")
def test_the_class_band_artifact_is_aggregates_only_and_says_it_is_thin():
    """BOUNDARIES §3 again, per class: no face is named, and n is never hidden."""
    path = WIDE / "population-band-classes.json"
    blob = envelope.load_band(path)
    assert blob["generated_by"] == "tools/measure_population_band.py --by-class"
    faces = set(population.face_index(REFDATA))   # the manifest, not its cache
    text = json.dumps(blob)
    for face in faces:
        assert f'"{face}"' not in text, f"{face} named in the published band"
    for style_class, block in blob["classes"].items():
        assert block["n_faces"] >= envelope.MIN_CLASS_FACES, style_class
        assert block["thin"] is (block["n_faces"] < envelope.THIN_CLASS_N)
        for character, row in block["glyphs"].items():
            assert row["n"] >= 3, (style_class, character)
            assert 0.0 <= row["p05"] <= row["median"] <= row["p95"] <= 1.0
            assert set(row) == {"n", "median", "p05", "p95", "mean", "sd",
                                "min", "max"}, (style_class, character)
        assert envelope.load_class_band(style_class, path)["glyphs"] == \
            block["glyphs"]


def test_the_ratchet_records_no_class_number():
    """§4.5 is report-only: the release gates read the population's columns.

    The record is written by ``tools/record_population_gates.py`` and read by
    ``tests/test_population_gates.py``; a class number reaching it would make
    the class reading a bar without a decision to make it one.
    """
    record = json.loads((ROOT / "tests" / "fixtures" /
                         "population-gates.json").read_text(encoding="utf-8"))
    for pair, row in record["tier2"]["pairs"].items():
        assert not [key for key in row if key.startswith("class")], pair
    assert "population-band-classes.json" not in json.dumps(record)
