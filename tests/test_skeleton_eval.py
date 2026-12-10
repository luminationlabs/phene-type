"""Tier 1 — the skeleton against the population (EVALUATION-POPULATION §2.2).

Three things are asserted, in the order §2.2 states them:

* **the adapter table binds.**  Every name the table uses -- adapted, out of
  scope or not yet -- is a row of the shipped ``refdata/wide/verdicts.json``,
  no name is in two lists, and an adapter naming a row that does not exist is
  a load error rather than a silent skip;
* **the arithmetic is what it says.**  A synthetic one-row corpus with a
  hand-computed z-score and a hand-computed class band, so the scoring rule is
  pinned to numbers a reader can check without a font;
* **every adapter runs on every shipped genome.**  Five genomes over the real
  corpus, each report well-formed: every score carries its verdict, its band
  and its provenance, the headline is the share of read measures inside, and
  the markdown sheet renders.  No threshold is asserted on the *values* --
  tier 1 is a measurement, and a test that fixed its result would make the
  measurement unable to say anything new (the same reason TEST-PLAN keeps its
  §a numbers out of the suite's assertions).

A fourth group covers the scanline model the later rows rest on: that
``View.runs`` is the same ink the boundary-walking readings see, that the
identity :data:`OUT_OF_SCOPE` cites for the two mirror-mismatch rows really
holds, that a sub-population row is read only inside its own population, and
that the two spur rows share one numerator.
"""

from __future__ import annotations

import pytest

from phene_type import api
from phene_type.evaluate import skeleton_adapters as adapters
from phene_type.evaluate import skeleton_eval
from phene_type.evaluate.skeleton_adapters import (
    ADAPTERS,
    Adapter,
    NOT_YET,
    OUT_OF_SCOPE,
    SkeletonAdapterError,
    adapters_by_measure,
    check_table,
    coverage,
)
from phene_type.evaluate.skeleton_eval import evaluate, markdown
from phene_type.schema.evidence_check import WideCorpus, load_wide

# `reference-fit` is retired.
SHIPPED = ("humanist", "neutral-grotesque", "test-double-storey",
           "test-single-storey")


@pytest.fixture(scope="module")
def wide() -> WideCorpus:
    return load_wide()


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


@pytest.fixture(scope="module")
def reports(corpus, wide) -> dict:
    """One tier-1 report per shipped genome, resolved once for the module."""
    out = {}
    for name in SHIPPED:
        genome = api.load_genome(name)
        resolved = api.resolve(corpus, genome)
        out[name] = evaluate(resolved, wide, style_class=genome.style_class,
                             genome=genome.name)
    return out


# ---------------------------------------------------------------------------
# 1. the table binds to the corpus
# ---------------------------------------------------------------------------

def test_every_named_measure_has_a_verdict_row(wide: WideCorpus) -> None:
    """§2.2's gate, stated positively: the table names only rows that exist."""
    check_table(wide)
    for measure in (*adapters_by_measure(), *OUT_OF_SCOPE, *NOT_YET):
        assert wide.row(measure) is not None, measure


def test_the_table_names_nothing_twice() -> None:
    names = [adapter.measure for adapter in ADAPTERS]
    assert len(names) == len(set(names))
    assert not set(names) & set(OUT_OF_SCOPE)
    assert not set(names) & set(NOT_YET)
    assert not set(OUT_OF_SCOPE) & set(NOT_YET)


def test_an_adapter_for_a_missing_row_is_a_load_error(
        monkeypatch, wide: WideCorpus) -> None:
    """"An adapter that names a measure with no verdict row is an error" — and
    it must fire at the gate, not leave a report one row shorter."""
    bogus = Adapter("Z_no_such_measure_over_cap", "Z", lambda view: 1.0)
    monkeypatch.setattr(adapters, "ADAPTERS", (*ADAPTERS, bogus))
    with pytest.raises(SkeletonAdapterError, match="Z_no_such_measure_over_cap"):
        check_table(wide)


def test_a_measure_in_two_lists_is_a_load_error(monkeypatch,
                                                wide: WideCorpus) -> None:
    claimed = ADAPTERS[0].measure
    monkeypatch.setattr(adapters, "OUT_OF_SCOPE",
                        {**OUT_OF_SCOPE, claimed: "claimed twice"})
    with pytest.raises(SkeletonAdapterError, match="two of"):
        check_table(wide)


def test_every_invariant_and_banded_row_is_classified(wide: WideCorpus) -> None:
    """Coverage is honest only if nothing falls through: every INVARIANT and
    BANDED row is adapted, out of scope, or waiting, and says which."""
    counts = coverage(wide)
    for verdict in ("INVARIANT", "BANDED"):
        row = counts[verdict]
        assert row["unclassified"] == 0, verdict
        assert (row["adapted"] + row["out_of_scope"] + row["not_yet"]
                == row["total"])
    # §2.2 asks for at least twenty measures adapted; the landing has more.
    adapted = sum(counts[v]["adapted"] for v in ("INVARIANT", "BANDED"))
    assert adapted >= 20
    assert adapted == len(ADAPTERS)


def test_every_out_of_scope_and_not_yet_entry_gives_a_reason() -> None:
    for reason in (*OUT_OF_SCOPE.values(), *NOT_YET.values()):
        assert reason.strip()


def test_every_adapter_names_the_glyphs_it_reads() -> None:
    """``needs`` must include the subject; a cross-glyph row must name both."""
    for adapter in ADAPTERS:
        assert adapter.glyphs(), adapter.measure
        assert adapter.glyph in adapter.glyphs(), adapter.measure


# ---------------------------------------------------------------------------
# 2. the arithmetic, on a synthetic corpus
# ---------------------------------------------------------------------------

def _synthetic(rows) -> WideCorpus:
    return WideCorpus(rows={row["measure"]: row for row in rows},
                      source="synthetic")


def _only(monkeypatch, *pairs) -> None:
    """Replace the table with the given ``(measure, value)`` readings."""
    table = {measure: Adapter(measure, "b", (lambda v, value=value: value))
             for measure, value in pairs}
    monkeypatch.setattr(skeleton_eval, "adapters_by_measure", lambda: table)
    monkeypatch.setattr(skeleton_eval, "check_table", lambda wide: None)


def test_z_score_and_band_are_the_stated_arithmetic(monkeypatch, corpus) -> None:
    """A value two sd above a mean of 0.5 scores z = 2 exactly, and lands
    inside a range that contains it and outside one that does not."""
    wide = _synthetic([
        # Powers of two throughout, so the z-scores are exact in binary and
        # the test states the rule rather than a rounding.
        {"measure": "in_range", "verdict": "INVARIANT", "n": 10,
         "mean": 0.5, "sd": 0.25, "min": 0.2, "max": 1.2, "classes": {}},
        {"measure": "out_of_range", "verdict": "INVARIANT", "n": 10,
         "mean": 0.5, "sd": 0.25, "min": 0.2, "max": 0.9, "classes": {}},
    ])
    _only(monkeypatch, ("in_range", 1.0), ("out_of_range", 1.5))
    genome = api.load_genome("neutral-grotesque")
    report = evaluate(api.resolve(corpus, genome), wide,
                      style_class=genome.style_class, genome=genome.name)
    scored = {s.measure: s for s in report.scores}
    assert scored["in_range"].z == 2.0
    assert scored["in_range"].inside is True
    assert scored["in_range"].outlier is True        # inside, but two sd out
    assert scored["out_of_range"].z == 4.0
    assert scored["out_of_range"].inside is False
    assert report.headline == pytest.approx(0.5)
    assert [s.measure for s in report.outliers] == ["out_of_range", "in_range"]


def test_a_banded_row_is_judged_against_the_genome_class(monkeypatch,
                                                         corpus) -> None:
    """§6.4: a BANDED value is a class value.  The same reading passes as a
    grotesque and fails as a humanist, because the two classes drew it
    differently and the genome's ``class:`` picks which band binds."""
    wide = _synthetic([
        {"measure": "banded", "verdict": "BANDED", "n": 20,
         "mean": 0.5, "sd": 0.2, "min": 0.1, "max": 0.9,
         "classes": {"sans/grotesque": {"n": 10, "mean": 0.7, "sd": 0.05,
                                   "min": 0.65, "max": 0.75},
                     "sans/humanist": {"n": 10, "mean": 0.3, "sd": 0.05,
                                       "min": 0.25, "max": 0.35}}},
    ])
    _only(monkeypatch, ("banded", 0.70))
    genome = api.load_genome("neutral-grotesque")
    resolved = api.resolve(corpus, genome)
    as_grotesque = evaluate(resolved, wide, style_class="sans/grotesque")
    as_humanist = evaluate(resolved, wide, style_class="sans/humanist")
    unclassed = evaluate(resolved, wide)
    assert as_grotesque.scores[0].band == (0.65, 0.75)
    assert as_grotesque.scores[0].band_class == "sans/grotesque"
    assert as_grotesque.scores[0].inside is True
    assert as_humanist.scores[0].band == (0.25, 0.35)
    assert as_humanist.scores[0].inside is False
    # No class given: the band widens to the whole corpus, and the report says
    # so rather than pretending a class was chosen.
    assert unclassed.scores[0].band == (0.1, 0.9)
    assert unclassed.scores[0].band_class == ""
    assert any("no genome class" in note for note in unclassed.notes)


def test_a_degenerate_sd_reports_no_z_but_still_binds(monkeypatch,
                                                      corpus) -> None:
    """A row every face agrees on states a value, not a spread: no z-score,
    and the range still says the reading is outside it."""
    wide = _synthetic([
        {"measure": "agreed", "verdict": "INVARIANT", "n": 46,
         "mean": 3.9e-06, "sd": 3.0e-06, "min": 0.0, "max": 1.6e-05,
         "classes": {}},
    ])
    _only(monkeypatch, ("agreed", 0.05))
    genome = api.load_genome("neutral-grotesque")
    report = evaluate(api.resolve(corpus, genome), wide,
                      style_class=genome.style_class)
    assert report.scores[0].z is None
    assert report.scores[0].inside is False
    assert report.scores[0].outlier is True


def test_an_unread_measure_is_not_counted_in_the_headline(monkeypatch,
                                                          corpus) -> None:
    """A reading the corpus cannot supply is reported, never scored — the
    headline must not be improvable by reading less."""
    wide = _synthetic([
        {"measure": "read", "verdict": "INVARIANT", "n": 10, "mean": 0.5,
         "sd": 0.1, "min": 0.2, "max": 0.9, "classes": {}},
        {"measure": "unread", "verdict": "INVARIANT", "n": 10, "mean": 0.5,
         "sd": 0.1, "min": 0.2, "max": 0.9, "classes": {}},
    ])
    _only(monkeypatch, ("read", 0.5), ("unread", None))
    genome = api.load_genome("neutral-grotesque")
    report = evaluate(api.resolve(corpus, genome), wide,
                      style_class=genome.style_class)
    assert [s.measure for s in report.unread] == ["unread"]
    assert report.scores[1].unread
    assert report.headline == pytest.approx(1.0)
    assert any("unread" in note for note in report.notes)


# ---------------------------------------------------------------------------
# 3. the five shipped genomes
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name", SHIPPED)
def test_every_adapter_runs_on_every_shipped_genome(reports, name) -> None:
    """§2.2's "every adapter runs, on every genome, without error".

    A reading may legitimately come back unread — a single-storey a has no
    spur, and no adapter may invent one — but it must say so, and the great
    majority must read or the table is describing a corpus we do not have.
    """
    report = reports[name]
    assert len(report.scores) == len(ADAPTERS)
    assert len(report.read) >= len(ADAPTERS) - 4
    for score in report.unread:
        assert score.unread


@pytest.mark.parametrize("name", SHIPPED)
def test_the_report_is_well_formed(reports, name) -> None:
    report = reports[name]
    assert report.genome == name
    assert report.style_class in ("sans/grotesque", "sans/humanist")
    assert report.source.endswith("verdicts.json")
    assert 0.0 <= report.headline <= 1.0
    assert len(report.inside) + len([s for s in report.read if not s.inside]) \
        == len(report.read)
    for score in report.scores:
        assert score.verdict in ("INVARIANT", "BANDED"), score.measure
        assert score.glyph
        assert score.n > 0
        assert score.mean is not None and score.sd is not None
        assert score.band is not None
        if score.value is not None:
            assert score.inside is (score.band[0] <= score.value
                                    <= score.band[1])
    # Outliers are the named ones, worst first, and every one of them is read.
    assert all(s.value is not None for s in report.outliers)
    assert set(report.outliers) <= set(report.read)


@pytest.mark.parametrize("name", SHIPPED)
def test_the_banded_rows_use_the_genomes_own_class(reports, name) -> None:
    report = reports[name]
    for score in report.scores:
        if score.verdict != "BANDED":
            continue
        # Every shipped genome's class is measured in the wide corpus, so no
        # BANDED row may fall back to the whole-population range.
        assert score.band_class == report.style_class, score.measure


@pytest.mark.parametrize("name", SHIPPED)
def test_markdown_renders_the_sheet(reports, name) -> None:
    sheet = markdown(reports[name])
    assert sheet.startswith("# Tier 1")
    assert name in sheet
    assert "## Headline" in sheet
    assert "## Adapter coverage" in sheet
    assert "## Outliers" in sheet
    for score in reports[name].outliers:
        assert f"`{score.measure}`" in sheet


def test_two_runs_of_one_genome_agree(corpus, wide) -> None:
    """The resolver is seeded and the reading is pure geometry, so tier 1 is
    reproducible to the bit — anything else would make an outlier unciteable."""
    genome = api.load_genome("neutral-grotesque")
    first = evaluate(api.resolve(corpus, genome, seed=7), wide,
                     style_class=genome.style_class, genome=genome.name)
    second = evaluate(api.resolve(corpus, genome, seed=7), wide,
                      style_class=genome.style_class, genome=genome.name)
    assert first.scores == second.scores


# ---------------------------------------------------------------------------
# 4. the scanline model, and the rows that rest on it
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def grotesque(corpus):
    genome = api.load_genome("neutral-grotesque")
    return adapters.View(api.resolve(corpus, genome).glyphs)


def test_the_run_scan_agrees_with_the_counter_reading(grotesque) -> None:
    """``View.runs`` must be the same ink the rest of the table reads.

    Two ways to the same edge: o's counter box, walked as the description's
    own boundary and swept, and the white between o's two ink runs at mid
    x-height.  They agree to the unit, which is what lets a scanning probe be
    reproduced beside a boundary-walking one without a second ink model.
    """
    glyph = grotesque.glyph("o")
    runs = grotesque.runs("o", 0.5 * float(glyph.frame.x_height))
    box = grotesque.counter("o", "inner")
    assert len(runs) == 2
    assert runs[0][1] == pytest.approx(box[0], abs=1.0)
    assert runs[1][0] == pytest.approx(box[2], abs=1.0)


def test_a_reflection_preserves_every_scanline_run_count(grotesque) -> None:
    """The identity :data:`OUT_OF_SCOPE` names for the two mirror-mismatch
    rows, asserted rather than asserted-in-a-comment: reflecting a letter in
    x maps each scanline's runs one-to-one, so no scanline can disagree about
    how many there are and the row is 0 for any glyph."""
    for name in ("s", "S", "a", "R"):
        glyph = grotesque.glyph(name)
        low, high = glyph.frame.descender, glyph.frame.ascender
        for step in range(60):
            y = low + (high - low) * (step + 0.5) / 60
            here = grotesque.runs(name, y)
            axis = float(glyph.frame.body_left + glyph.frame.body_right)
            flipped = grotesque.runs(name, y, (-1.0, axis, 1.0, 0.0))
            assert len(here) == len(flipped), (name, y)


def test_a_sub_population_row_is_read_only_inside_its_population(
        reports) -> None:
    """``a@single_storey_vs_b_*`` is measured over the faces whose a is single-
    storey.  The one shipped genome that draws one reads it; the other four
    are outside the question and the report says which question, not that a
    counter is missing."""
    rows = ("a@single_storey_vs_b_bowl_floor_delta",
            "a@single_storey_vs_b_bowl_ceiling_delta")
    for name in SHIPPED:
        scored = {s.measure: s for s in reports[name].scores}
        for row in rows:
            score = scored[row]
            if name == "test-single-storey":
                assert score.value is not None, row
            else:
                assert score.value is None, row
                assert "single-storey" in score.unread, row


def test_the_congruence_residual_is_read_on_every_genome(reports) -> None:
    """n turned onto u: a scan-based row, and the one whose approximation was
    shown to cancel.  It must read everywhere — an unread congruence residual
    would mean the scan found no paired scanline at all."""
    for name in SHIPPED:
        scored = {s.measure: s for s in reports[name].scores}
        score = scored["n_vs_u_skeleton_rms_over_lc_stem"]
        assert score.value is not None, name
        assert score.value >= 0.0


def test_the_two_spur_rows_share_one_numerator(reports) -> None:
    """``a_spur_over_ink_width`` and ``a_spur_over_lc_stem`` are one reach over two
    normalisers, so their ratio is the glyph's width over the lowercase stem
    and nothing else.  Without this check the second row would read as an
    out-of-scope "stroke weight"."""
    for name in SHIPPED:
        scored = {s.measure: s for s in reports[name].scores}
        over_width = scored["a_spur_over_ink_width"].value
        over_stem = scored["a_spur_over_lc_stem"].value
        if over_width is None or over_stem is None:
            assert over_width is None and over_stem is None, name
            continue
        genome = api.load_genome(name)
        view = adapters.View(api.resolve(api.load_corpus(), genome).glyphs)
        assert over_stem / over_width == pytest.approx(
            view.width("a") / view.stem("a"))


def test_the_f_stem_row_reads_the_stems_own_axis(reports, grotesque) -> None:
    """``f_stem_centre_over_ink_width`` scans for the widest ink run at mid
    x-height, and the claim its adapter rests on is that a stem's run is
    symmetric about its centreline.  Checked the other way round: the run's
    midpoint is the stem segment's own axis, to a font unit."""
    glyph = grotesque.glyph("f")
    height = 0.5 * float(glyph.frame.x_height)
    runs = grotesque.runs("f", height)
    widest = max(runs, key=lambda run: run[1] - run[0])
    axes = {round(point[0], 3) for segment in grotesque.segments("f", "stem")
            for cubic in segment.centerline for point in cubic}
    assert len(axes) == 1                      # the stem is vertical
    assert 0.5 * (widest[0] + widest[1]) == pytest.approx(axes.pop(), abs=1.0)
    for name in SHIPPED:                       # and it reads everywhere
        scored = {s.measure: s for s in reports[name].scores}
        assert scored["f_stem_centre_over_ink_width"].value is not None, name


#: :data:`NOT_YET`'s exact membership, pinned so nothing joins it silently.
#:
#: The set is EMPTY: `_bowl_skeleton_widest` answers both coordinates of R's
#: bowl waypoint, `_bowl_skeleton_bottom` answers a's bowl floor, and the
#: twelve BANDED capital widths have their own adapters.  A CENTRELINE row a
#: ResolvedGlyph answers DIRECTLY can never take a waiver; what such a row
#: waits on is a willingness to move the tier-1 denominator on purpose and
#: re-record the bar under a stated rule.  The pin stays, and stays empty, so
#: a change that lets a row fall through still fails here.
WAITING: set[str] = set()


def test_what_is_waiting_is_exactly_the_pin_and_the_states_still_add_up(
        wide) -> None:
    """:data:`NOT_YET` is a state and not an absence: the three states must
    still partition the INVARIANT and BANDED rows, and what waits is pinned."""
    assert set(NOT_YET) == WAITING
    counts = coverage(wide)
    for verdict in ("INVARIANT", "BANDED"):
        row = counts[verdict]
        assert (row["adapted"] + row["out_of_scope"] + row["not_yet"]
                == row["total"])
    assert (counts["INVARIANT"]["not_yet"] + counts["BANDED"]["not_yet"]
            == len(WAITING))


def test_tier_one_never_touches_a_contour() -> None:
    """§0's construction claim, enforced: neither module may import the
    renderer, the rasteriser or anything that makes ink."""
    import phene_type.evaluate.skeleton_adapters as table
    import phene_type.evaluate.skeleton_eval as tier_one

    for module in (table, tier_one):
        source = open(module.__file__, encoding="utf-8").read()
        for banned in ("phene_type.render", "evaluate.raster",
                       "evaluate.shape", "fontTools"):
            assert f"import {banned}" not in source, (module.__name__, banned)
            assert f"from {banned}" not in source, (module.__name__, banned)


# ---------------------------------------------------------------------------
# 5. the fifteen width adapters, each validated against INK
# ---------------------------------------------------------------------------
#
# An adapter is a claim that a reading taken off the resolved skeleton is the
# same quantity the population's INK probe takes off a .ttf.  For the fifteen
# adapted rows the claim is CHECKED rather than asserted: each is
# recomputed from our own compiled outlines -- the ink the renderer actually
# makes -- by the population probe's own expression, and compared with the
# adapter's number.  The tolerance is stated per group and is a property of the
# reading, not a number chosen to make the test pass.

#: The ELEVEN adapted capitals, plus M, whose row rides along as the control:
#: if the recipe were wrong, M would fail too.
#:
#: `I` is the twelfth capital-width row and it is NOT here, because this test
#: is what found it out: I's frame body reads 0.1658 of cap where I's
#: compiled ink reads 0.1299 -- 24.9 font units, fifty times the largest miss
#: at any other capital.  A lone stem is placed at its body's CENTRE and not on
#: either limit, so ARCHITECTURE §4's "the frame IS the ink body" does not hold
#: for it.  The row is classified `OUT_OF_SCOPE` with that measurement, which
#: is a classification and so discharges the landed row's obligation.
CAP_WIDTH_GLYPHS = tuple("ADEFHKLMNRUV")

#: `View.width` takes the span from the FRAME (ARCHITECTURE §4 defines the
#: h-frame as the ink body), so the adapter and the compiled outline should
#: agree to the ROUNDING the charstring writer does, not to a modelling
#: tolerance.  One font unit per side.
_INK_WIDTH_TOL = 2.0


@pytest.fixture(scope="module")
def built_grotesque(corpus):
    """Our own shipped grotesque, compiled -- outlines and resolved glyphs."""
    return api.build(corpus, api.load_genome("neutral-grotesque"),
                     renderer="grotesque", seed=7)


#: Samples per compiled cubic when a contour is flattened.  A contour of
#: `BuildResult.outlines` is a tuple of CUBICS, each four control points, so a
#: reading taken off the control points alone would miss a curve's own extreme.
_FLATTEN = 24


def _polygon(result, name):
    """One glyph's compiled ink, as a flat list of points per contour."""
    from phene_type.resolver import geometry as geo

    out = []
    for contour in result.outlines[name]:
        points = []
        for cubic in contour:
            for step in range(_FLATTEN):
                points.append(geo.cubic_point(cubic, step / _FLATTEN))
        out.append(points)
    return out


def _ink_box(result, name):
    points = [point for contour in _polygon(result, name) for point in contour]
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return min(xs), min(ys), max(xs), max(ys)


def test_the_cap_width_adapters_read_what_the_ink_probe_reads(
        built_grotesque, grotesque) -> None:
    """`<X>_ink_width_over_cap_height`, ours against ours.

    The population probe is ``(x1 - x0) / cap``, where ``x0``/``x1`` are the
    glyph's own ink bounding box and ``cap`` is the H's ink top
    (``measure_cap_width.measure_face``).  Run here on OUR compiled outlines
    and set against the adapter's frame-span reading, which is what tier 1
    scores.  The two are the same quantity or the twelve capital-width
    adapters are not adapters.
    """
    table = adapters_by_measure()
    cap = _ink_box(built_grotesque, "H")[3]          # the H's own ink top
    assert cap > 0
    for name in CAP_WIDTH_GLYPHS:
        measure = (f"{name}_ink_width_over_cap_height"
                   if name != "M" else "M_width_over_cap_height")
        adapter = table[measure]
        skeleton = adapter.read(grotesque)
        assert skeleton is not None, measure
        x0, _y0, x1, _y1 = _ink_box(built_grotesque, name)
        ink = (x1 - x0) / cap
        assert skeleton * cap == pytest.approx(ink * cap, abs=_INK_WIDTH_TOL), (
            measure, skeleton, ink)


#: The three centreline rows carry NO pen sweep, so the thing to check is not
#: a sweep's fidelity but that the reading finds the feature the population's
#: own recovery finds: *the midpoint of an ink run is that stroke's
#: centreline*.  Recovered here from our own compiled ink by that
#: rule, exactly as the probe recovers it from a .ttf.  The tolerance is 0.02
#: of the frame the row stands in -- two per cent -- and it is the taper's, not
#: the model's: the renderer thins a stroke near a node and the ink midpoint
#: moves with it, which is a real difference between our ink and our centreline
#: and not an error in either.
_CENTRELINE_TOL = 0.02
#: The `v` half of R's waypoint needs its own, and the reason is measured and
#: named on the adapter: this row's denominator is the glyph's own INK HEIGHT,
#: for which there is no frame quantity as there is for the width, so the swept
#: box supplies it -- and the pen carries no overshoot (ARCHITECTURE §7.3), so
#: it reads 683.8 units where the compiled outline reads 704.0.  The reading
#: therefore runs about 0.021 of the frame high, by construction and not by
#: error.
_CENTRELINE_V_TOL = 0.03


def _runs_at(result, name, value, axis):
    """Our compiled ink's runs on a scanline, by the winding rule."""
    crossings = []
    for points in _polygon(result, name):
        for i, first in enumerate(points):
            second = points[(i + 1) % len(points)]
            a, b = first[axis], second[axis]
            if (a <= value < b) or (b <= value < a):
                t = (value - a) / (b - a)
                other = 1 - axis
                crossings.append((first[other] + t * (second[other]
                                                      - first[other]),
                                  1 if b > a else -1))
    crossings.sort()
    out, wind, start = [], 0, 0.0
    for position, direction in crossings:
        previous, wind = wind, wind + direction
        if previous == 0 and wind != 0:
            start = position
        elif previous != 0 and wind == 0:
            out.append((start, position))
    return [run for run in out if run[1] - run[0] > 1e-9]


def test_the_r_bowl_waypoint_adapter_reads_what_the_ink_recovers(
        built_grotesque, grotesque) -> None:
    """R's bowl waypoint, both coordinates, against the ink's own centreline.

    The population never sees a centreline; it recovers one as an ink run's
    midpoint.  Done here on our own compiled R: walk the horizontal runs over
    the bowl's height, take each one's RIGHT run's midpoint -- the bowl's
    flank, the stem being the left run -- and keep the rightmost.  That column
    and that height are the waypoint the two rows state, and the adapter reads
    them off the resolved bowl segment directly.
    """
    table = adapters_by_measure()
    x0, y0, x1, y1 = _ink_box(built_grotesque, "R")
    # The POPULATION PROBE's own band, copied rather than invented:
    # `measure_ledger_offsets.p_R_bowl_widest` and
    # `measure_seed_queue.p_R_bowl_right` both read
    # `[y0 + 0.52h, y1 - 0.02h]`.  Below it is R's LEG, whose foot reaches
    # further right than the bowl ever does; above it is the bowl's own
    # shoulder against the stem.
    low = y0 + 0.52 * (y1 - y0)
    high = y1 - 0.02 * (y1 - y0)
    best = None
    for step in range(1, 400):
        height = low + (high - low) * step / 400.0
        runs = _runs_at(built_grotesque, "R", height, 1)
        if len(runs) < 2:
            continue
        middle = 0.5 * (runs[-1][0] + runs[-1][1])
        if best is None or middle > best[0]:
            best = (middle, height)
    assert best is not None
    ink_h = (best[0] - x0) / (x1 - x0)
    ink_v = (best[1] - y0) / (y1 - y0)
    got_h = table["R_bowl_right_over_ink_width"].read(grotesque)
    got_v = table["R_bowl_skeleton_widest_v_over_ink_height"].read(grotesque)
    assert got_h == pytest.approx(ink_h, abs=_CENTRELINE_TOL), (got_h, ink_h)
    assert got_v == pytest.approx(ink_v, abs=_CENTRELINE_V_TOL), (got_v, ink_v)
    # ... and the direction of that difference is the overshoot's, stated
    # rather than absorbed: the swept denominator is SHORT, so the reading is
    # HIGH.  A sign flip here would mean the bias is not the one named.
    assert got_v > ink_v


def test_the_a_bowl_floor_adapter_reads_what_the_ink_recovers(
        built_grotesque, grotesque) -> None:
    """a's bowl floor, against the ink's own centreline.

    The bowl's floor runs left-right, so §2.2's rule takes the VERTICAL run at
    a column and its midpoint is the centreline's v; the lowest such midpoint
    over the bowl's own columns is the floor, and the column it happens at is
    the row.  The glyph's foot is excluded the way the adapter excludes it --
    by reading only below the bowl counter's own floor, which is where the
    stem's ink is not.
    """
    table = adapters_by_measure()
    x0, y0, x1, y1 = _ink_box(built_grotesque, "a")
    counter = grotesque.counter("a", "counter", "bowl")
    assert counter is not None
    best = None
    for step in range(1, 400):
        column = x0 + (x1 - x0) * step / 400.0
        runs = _runs_at(built_grotesque, "a", column, 0)
        below = [run for run in runs if 0.5 * (run[0] + run[1]) < counter[1]]
        if not below:
            continue
        middle = 0.5 * (below[0][0] + below[0][1])
        if best is None or middle < best[1]:
            best = (column, middle)
    assert best is not None
    ink_h = (best[0] - x0) / (x1 - x0)
    got = table["a_bowl_bottom_skeleton_centre_over_ink_width"].read(grotesque)
    assert got == pytest.approx(ink_h, abs=_CENTRELINE_TOL), (got, ink_h)


# ---------------------------------------------------------------------------
# 6. a renderer's reach past the body (the table's fourth model)
# ---------------------------------------------------------------------------
#
# A population row measures ink; a slab face's ink box holds its slabs.  On a
# genome whose renderer draws ink past the body, the ink box every row reads
# is the body widened by that reach on each side, the same reading
# (`phene_type.build.reach.reach_sides`) by which the genome's widths were
# narrowed to the body.

from pathlib import Path                                        # noqa: E402

from phene_type.build import reach as _reach                    # noqa: E402

_GENOMES = Path(__file__).resolve().parents[1] / "genomes"
#: Every genome the tree draws, shipped or draft, found by what it names
#: rather than by where it stands.
_DRAWN = sorted(str(path) for folder in ("shipped", "draft")
                for path in (_GENOMES / folder).glob("*.yaml"))
_PAST_BODY = [path for path in _DRAWN
              if _reach.draws_past_body(api.load_genome(path).renderer)]


def test_a_view_reads_the_box_widened_by_the_reach(corpus) -> None:
    """Hand arithmetic on one glyph: 30 units of reach left, 20 right.

    The width grows by both, a stem edge read from the ink's left edge moves
    by the left reach, the ink box's two sides move to the frame's edge
    plus the reach, and a glyph with no reach reads exactly as before.
    """
    genome = api.load_genome("neutral-grotesque")
    glyphs = api.resolve(corpus, genome, glyphs=["b", "d"]).glyphs
    bare = adapters.View(glyphs)
    widened = adapters.View(glyphs, {"b": (30.0, 20.0)})
    frame = glyphs["b"].frame
    assert widened.width("b") == bare.width("b") + 50.0
    assert widened.reach("d") == (0.0, 0.0)
    assert widened.width("d") == bare.width("d")
    assert widened.ink("d") == bare.ink("d")
    box = widened.ink("b")
    assert box[0] == float(frame.body_left) - 30.0
    assert box[2] == float(frame.body_right) + 20.0
    assert box[1::2] == bare.ink("b")[1::2], "the vertical extent is not reach"
    read = adapters.adapters_by_measure()["b_stem_edge_over_ink_width"].read
    edge = bare.stem_edge("b", "left")
    assert read(widened) == pytest.approx((edge + 30.0)
                                          / (bare.width("b") + 50.0))


@pytest.mark.parametrize("name", SHIPPED + ("demo-contrast",))
def test_a_genome_drawn_by_the_body_renderer_reads_no_reach(corpus,
                                                            name) -> None:
    """The body renderer draws the body: no reach, nothing drawn to find it,
    and the report is the one the bare skeleton gives."""
    genome = api.load_genome(name)
    assert not _reach.draws_past_body(genome.renderer)
    resolved = api.resolve(corpus, genome)
    assert _reach.reach_sides(resolved.glyphs, genome) == {}
    plain = evaluate(resolved, load_wide(), style_class=genome.style_class,
                     genome=genome.name)
    assert api.evaluate_skeleton(resolved, genome=genome).scores == \
        plain.scores


@pytest.mark.parametrize("path", _PAST_BODY,
                         ids=[Path(p).stem for p in _PAST_BODY])
def test_the_widened_box_is_the_ink_the_renderer_draws(corpus, path) -> None:
    """On every side with reach, the widened box's edge is the compiled
    ink's edge, to the charstring writer's rounding (one unit a side).

    Measured 2026-12-07 on both serif drafts: no side further than 0.5
    units.  The swept box widened by the reach missed by up to 27 units (the
    r's arm, the x's arms), which is why the box is read from the frame.
    """
    genome = api.load_genome(path)
    result = api.build(corpus, genome, renderer=genome.renderer, seed=7)
    sides = _reach.reach_sides(result.resolved, genome)
    assert sides, (f"{genome.name}: {genome.renderer} draws past the body "
                   f"and no reach was read")
    view = adapters.View(result.resolved, sides)
    for name, (left, right) in sorted(sides.items()):
        x0, _y0, x1, _y1 = _ink_box(result, name)
        box = view.ink(name)
        if left:
            assert box[0] == pytest.approx(x0, abs=_INK_WIDTH_TOL / 2), \
                (genome.name, name, "left")
        if right:
            assert box[2] == pytest.approx(x1, abs=_INK_WIDTH_TOL / 2), \
                (genome.name, name, "right")
