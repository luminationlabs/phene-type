"""The spacing engine and its harnesses (ARCHITECTURE §9, TEST-PLAN §c/§d).

Every test here iterates over **whatever glyphs the corpus currently holds**
rather than a written letter list: the corpus grows while this file exists, and
a test that names letters would fail for the wrong reason.  Where a
specific letter is genuinely the subject (``n`` is the only flat/flat glyph
whose sidebearings the reference band is stated against) the test skips itself
when that letter is absent instead of asserting on a corpus it does not have.
"""

from __future__ import annotations

import math

import pytest

from phene_type.build.driver import build
from phene_type.evaluate import rhythm, spacing_eval
from phene_type.model.errors import PheneTypeError
from phene_type.schema.loader import genome_root, load_corpus, load_genome
from phene_type.spacing import sidebearings as sb

from tests.conftest import requires_replication_set


@pytest.fixture(scope="module")
def corpus():
    return load_corpus()


@pytest.fixture(scope="module")
def genome():
    return load_genome(genome_root() / "neutral-grotesque.yaml")


@pytest.fixture(scope="module")
def result(corpus, genome):
    return build(corpus, genome, renderer="grotesque")


@pytest.fixture(scope="module")
def policy(genome):
    return sb.SpacingPolicy.from_genome(genome)


@pytest.fixture(scope="module")
def shaped(result):
    return spacing_eval.ShapedFont.from_ttfont(result.font, label="phene-type")


# ---------------------------------------------------------------------------
# the solve
# ---------------------------------------------------------------------------

def test_the_solve_hits_the_target_area_exactly(result, policy):
    """The returned s reproduces ARCHITECTURE §9's integral, to a rounding.

    The integral runs over the glyph's **ink** rows only,
    against a target carrying the ink-row fraction and the span of the band
    that side was solved on (:func:`sidebearings.spacing_band`, which is the
    glyph's own frame band unless the side's extreme falls outside it); a
    spanning side over its whole height, against ``spacing.spanning``.
    """
    assert result.spacing, "the engine spaced nothing"
    spanning = _spanning_sides(result, policy)
    for name, spacing in result.spacing.items():
        frame = result.resolved[name].frame
        cap = policy.cap(frame.x_height)
        for side, value, side_class in (
                ("left", spacing.left, spacing.left_class),
                ("right", spacing.right, spacing.right_class)):
            spans = (name, side) in spanning
            profile = (sb.spanning_profile(result.outlines[name], frame) if spans
                       else sb.profile_of_side(result.outlines[name], frame,
                                               policy, spacing.vertical, side))
            span = (profile.band[1] - profile.band[0]) / policy.band_height
            _, deficits = sb.side_deficits(profile, side)
            inked = [d for d in deficits if math.isfinite(d)]
            integral = profile.row_height * sum(
                min(value + d, cap) for d in inked)
            target = (policy.target(frame.x_height, side_class, span,
                                    spacing.vertical, spanning=spans)
                      * len(inked) / len(deficits))
            assert integral == pytest.approx(target, rel=1e-9), f"{name}.{side}"


def test_the_band_follows_the_glyphs_own_frame(result, corpus, policy):
    """ARCHITECTURE §9: the band is ``band × frame span``.

    True of every glyph that reaches its widest inside that band, which is
    every glyph but the handful :func:`sidebearings.spacing_band` extends —
    and those are checked, side by side, in the M8 group at the end of this
    file.
    """
    assert result.spacing, "the engine spaced nothing"
    seen = set()
    for name, spacing in result.spacing.items():
        frame = result.resolved[name].frame
        span = sb.frame_span(frame, spacing.vertical)
        contours = result.outlines[name]
        vertical = corpus.characters[name].vertical
        if all(sb.spacing_band(contours, frame, policy, vertical, side)
               == pytest.approx((policy.band[0] * span, policy.band[1] * span))
               for side in ("left", "right")):
            assert spacing.band == pytest.approx(
                (policy.band[0] * span, policy.band[1] * span)), name
        seen.add(spacing.vertical)
    assert seen, "no glyph reported a frame"
    if seen == {"x"}:
        pytest.skip("the corpus has no cap-frame glyph yet")
    assert "cap" in seen and "x" in seen, (
        "both frames must be exercised for this test to mean anything")


def test_a_flat_side_holds_the_same_white_whatever_the_glyph(policy):
    """The average-margin invariant both spacing rules exist to give.

    A perfectly flat side gets one sidebearing — ``area × x_height / |band|`` —
    whatever the frame span is and whatever fraction of the band it inks.  That
    single identity is the blank-row rule and the per-frame band in one line,
    and it is what makes ``H``, ``n`` and ``period`` agree.
    """
    x_height, rows = 525.0, 64
    expected = policy.area * policy.factor("flat") * x_height / policy.band_height
    for span in (x_height, 718.0, 2.5 * x_height):
        height = policy.band_height * span / rows
        for inked in (rows, rows // 2, 7, 1):
            deficits = [0.0] * inked + [math.inf] * (rows - inked)
            value = sb.solve_sidebearing(
                deficits, row_height=height, cap=policy.cap(x_height),
                target=policy.target(x_height, "flat", span))
            assert value == pytest.approx(expected), f"span {span}, {inked} rows"


def test_the_blank_row_rule_leaves_a_full_height_side_untouched(policy):
    """``ρ`` cancels when the glyph inks every row — the answers are preserved.

    The check that matters for the calibration: with no blank row the new
    equation *is* the old one, so any deficit sequence solves to the value the
    plain (unnormalised) integral asks for.
    """
    deficits = [0.0, 3.0, 12.0, 40.0, 90.0, 7.0, 0.0, 1.5]
    x_height = 525.0
    cap = policy.cap(x_height)
    height = policy.band_height * x_height / len(deficits)
    target = policy.target(x_height, "round")
    value = sb.solve_sidebearing(deficits, row_height=height, cap=cap,
                                 target=target)
    integral = height * sum(min(value + d, cap) for d in deficits)
    assert integral == pytest.approx(target, rel=1e-12)


def test_every_class_and_frame_combination_is_solvable(policy):
    """Every class and frame must be solvable: the build refuses a genome
    that is not."""
    assert sb.check_solvable(policy) == ()
    for vertical in sb.FRAME_MULTIPLIERS:
        for side_class in sb.SIDE_CLASSES:
            assert policy.solvable(side_class, vertical), (side_class, vertical)
    # ... and the check is span-free: it must not depend on which frame's
    # numbers are handed to it, only on the multipliers.
    starved = sb.SpacingPolicy(area=policy.depth * policy.band_height,
                               depth=policy.depth, band=policy.band)
    assert set(sb.check_solvable(starved))


def test_the_solve_is_monotone_in_the_target(policy):
    """More target area is always more sidebearing — the solve is invertible."""
    deficits = [0.0, 5.0, 40.0, 90.0, math.inf, 12.0, 3.0, 0.0]
    cap = policy.cap(525.0)
    previous = -math.inf
    for scale in (0.4, 0.6, 0.8, 1.0, 1.2):
        # 8 rows x 8.2 units x cap 78.75 tops out at 5166 sq units
        value = sb.solve_sidebearing(deficits, row_height=8.2, cap=cap,
                                     target=scale * 3000.0)
        assert value > previous
        previous = value


def test_an_unreachable_target_is_refused_not_fudged():
    """The unsatisfiable case must raise, never return junk."""
    deficits = [0.0] * 64
    with pytest.raises(ValueError, match="unreachable"):
        # cap x |band| = 78.75 x 546 = 43,000; ask for 63,544
        sb.solve_sidebearing(deficits, row_height=546.0 / 64, cap=78.75,
                             target=0.235 * 520.0 ** 2)


def test_every_current_glyph_and_class_is_solvable(result, policy, genome):
    """Regression: the shipped genome solves for every side."""
    assert sb.check_solvable(policy) == ()
    x_height = float(genome.metrics["x_height"])
    for side_class in sb.SIDE_CLASSES:
        assert policy.target(x_height, side_class) < \
            policy.cap(x_height) * policy.band_height * x_height
    # and every glyph actually came out of the engine rather than the fallback
    inked = {name for name, contours in result.outlines.items() if contours}
    assert inked <= set(result.spacing), \
        f"not spaced by the engine: {sorted(inked - set(result.spacing))}"
    assert not [d for d in result.warnings if d.code == "spacing-fallback"]


def test_an_unsatisfiable_genome_stops_the_build(corpus, genome):
    """The failure mode is a refusal to compile, not a silently odd font."""
    from dataclasses import replace

    broken = replace(genome, spacing={**genome.spacing, "area": 0.235})
    # 0.235 > 0.15 x 1.04, so the target is unreachable.  The genome validator
    # catches it first and the driver's own check is the backstop; either way
    # the build refuses rather than compiling something arbitrary.
    with pytest.raises(PheneTypeError, match="unsolvable|unsatisfiable"):
        build(corpus, broken, renderer="grotesque")


def test_the_build_check_reads_the_spanning_multiplier(corpus, genome, policy):
    """A spanning side solves only while ``area x spanning < depth x
    |band|``, the condition the solver refuses a bracket's open side under
    (:func:`sidebearings.solve_sidebearing`).  The build's own check reads
    it: a spanning multiplier just past it is refused before any glyph is
    spaced, in words that name it, and one just inside passes."""
    from dataclasses import replace

    ceiling = policy.depth * policy.band_height / policy.area
    inside = replace(policy, spanning=0.999 * ceiling)
    past = replace(policy, spanning=1.001 * ceiling)
    assert sb.check_solvable(inside) == ()
    assert sb.check_solvable(past) == ("spanning (a bracket's open side)",)
    broken = replace(genome, spacing={**genome.spacing,
                                      "spanning": 1.001 * ceiling})
    with pytest.raises(PheneTypeError,
                       match=r"unsatisfiable for side class\(es\) spanning "
                             r"\(a bracket's open side\)"):
        build(corpus, broken, renderer="grotesque", glyphs=["parenleft"])


# ---------------------------------------------------------------------------
# determinism
# ---------------------------------------------------------------------------

def test_sidebearings_are_deterministic(corpus, genome, result):
    """TEST-PLAN §e: the same inputs give bit-identical spacing, twice."""
    again = build(corpus, genome, renderer="grotesque")
    assert set(again.spacing) == set(result.spacing)
    for name, spacing in result.spacing.items():
        other = again.spacing[name]
        assert other.left == spacing.left, name
        assert other.right == spacing.right, name
        assert other.left_class == spacing.left_class, name
        assert other.right_class == spacing.right_class, name
    assert ([(g.name, g.advance, g.left_sidebearing) for g in again.compiled]
            == [(g.name, g.advance, g.left_sidebearing) for g in result.compiled])


def test_the_build_order_does_not_move_a_sidebearing(corpus, genome, result):
    """Spacing is per glyph, so shuffling the visit order changes nothing."""
    import random

    order = sorted(result.resolved)
    random.Random(11).shuffle(order)
    shuffled = build(corpus, genome, renderer="grotesque", order=order)
    for name, spacing in result.spacing.items():
        assert shuffled.spacing[name].left == spacing.left, name
        assert shuffled.spacing[name].right == spacing.right, name


# ---------------------------------------------------------------------------
# classification
# ---------------------------------------------------------------------------

def _classes(result, policy) -> dict[str, tuple[str, str]]:
    return {name: (s.left_class, s.right_class)
            for name, s in result.spacing.items()}


def test_every_side_lands_in_the_closed_class_set(result, policy):
    for name, (left, right) in _classes(result, policy).items():
        assert left in sb.SIDE_CLASSES, name
        assert right in sb.SIDE_CLASSES, name


def test_a_stem_side_is_flat(result, policy):
    """`n`'s left side is a bare stem — the definition of the flat class."""
    classes = _classes(result, policy)
    if "n" not in classes:
        pytest.skip("no 'n' in the corpus yet")
    assert classes["n"][0] == "flat"
    # every glyph the genome gives a full-height stem on the left: same answer
    for name in ("h", "i", "l", "m", "b", "p", "k", "r"):
        if name in classes:
            assert classes[name][0] == "flat", name


def test_a_bowl_side_is_round(result, policy):
    """`o` is a bowl on both sides; `b`/`d`/`p`/`q` on exactly one."""
    classes = _classes(result, policy)
    if "o" not in classes:
        pytest.skip("no 'o' in the corpus yet")
    assert classes["o"] == ("round", "round")
    for name, side in (("b", 1), ("p", 1), ("d", 0), ("q", 0)):
        if name in classes:
            assert classes[name][side] == "round", f"{name}[{side}]"


def test_an_s_side_is_neither_flat_nor_round(result, policy):
    """`s` recedes deep inside the band on both sides.

    TEST-PLAN and ARCHITECTURE do not fix which of ``diagonal`` / ``open`` an
    ``s`` side is, and the geometry does not answer it either: measured over
    the v1 fit set, all three of its faces put ``s`` in ``open``, but the
    descriptor sits near the boundary (interior 0.29–0.38 against a 0.20
    threshold).  What *is* structural — and what the spacing depends on — is
    that neither side is a stem or a bowl.
    """
    classes = _classes(result, policy)
    if "s" not in classes:
        pytest.skip("no 's' in the corpus yet")
    for side in classes["s"]:
        assert side in ("diagonal", "open")


def test_classification_reads_geometry_not_the_glyph_name(result, policy):
    """The same profile must classify the same whatever it is called."""
    for name, spacing in result.spacing.items():
        frame = result.resolved[name].frame
        for side, expected in (("left", spacing.left_class),
                               ("right", spacing.right_class)):
            profile = sb.profile_of_side(result.outlines[name], frame, policy,
                                         spacing.vertical, side)
            # the engine classifies a side on its BODY profile (2026-10-06)
            span = sb.frame_span(frame, spacing.vertical)
            zone = (frame.baseline + sb.BODY_ZONE[0] * span,
                    frame.baseline + sb.BODY_ZONE[1] * span)
            _, _, _, body_profile = sb.side_body(profile, side, zone)
            features = sb.side_features(body_profile, side, frame.x_height)
            assert sb.classify_side(features) == expected, f"{name}.{side}"


def test_a_mirrored_glyph_mirrors_its_classes(result, policy):
    """`b`/`d` and `p`/`q` are reflections, so their side classes swap."""
    classes = _classes(result, policy)
    for left, right in (("b", "d"), ("p", "q")):
        if left in classes and right in classes:
            assert classes[left] == tuple(reversed(classes[right])), \
                f"{left}/{right}"


# ---------------------------------------------------------------------------
# the pair-gap harness
# ---------------------------------------------------------------------------

def test_the_nn_gap_is_the_advance_minus_the_ink_width(shaped):
    """The §c identity: two flat stems, so the gap is advance − ink width.

    This is the same self-check ``tools/measure_pair_gaps.py`` runs on each
    reference (``nn_gap_residual_units`` = 0 for all three); it proves the
    harness measures the gap and not something adjacent to it.
    """
    if not shaped.has_char("n"):
        pytest.skip("no 'n' in the corpus yet")
    gaps = shaped.pair_gaps("nn")
    assert ("n", "n") in gaps
    from fontTools.pens.boundsPen import BoundsPen

    name = shaped.cmap[ord("n")]
    pen = BoundsPen(shaped.glyph_set)
    shaped.glyph_set[name].draw(pen)
    advance = float(shaped.hmtx[name][0])
    expected = advance - (pen.bounds[2] - pen.bounds[0])
    assert gaps[("n", "n")].gap_units == pytest.approx(expected, abs=0.5)


def test_a_pair_gap_does_not_depend_on_its_context(shaped):
    """Kerning is off, so a pair's gap is a property of the two outlines."""
    if not (shaped.has_char("n") and shaped.has_char("o")):
        pytest.skip("need 'n' and 'o'")
    alone = shaped.pair_gaps("no")[("n", "o")].gap_units
    for context in ("nono", "anon no", "onno"):
        text = "".join(c for c in context
                       if c == " " or shaped.has_char(c))
        gaps = shaped.pair_gaps(text)
        if ("n", "o") in gaps:
            assert gaps[("n", "o")].gap_units == pytest.approx(alone, abs=1e-6)


def test_no_pair_in_the_corpus_collides(result, genome):
    """§c asserts structurally: no negative pair gap at default tracking."""
    report = spacing_eval.evaluate(result.font, genome=genome.name,
                                   renderer="grotesque", references=[],
                                   stem=float(genome.weights["stem"]))
    assert report.collisions == []


def test_the_structural_bands_are_measured_and_held(result, genome):
    """§c's five measured bands are hard gates (refdata §5)."""
    report = spacing_eval.evaluate(result.font, genome=genome.name,
                                   renderer="grotesque", references=[],
                                   stem=float(genome.weights["stem"]))
    measured = [name for name in spacing_eval.STRUCTURAL_BANDS
                if name in report.structural]
    if not measured:
        pytest.skip("neither 'n' nor 'o' exists yet")
    for name in measured:
        low, high = spacing_eval.STRUCTURAL_BANDS[name]
        assert low <= report.structural[name] <= high, name
    assert [f for f in report.failures if "structural band" in f] == []


def test_the_corpus_filter_keeps_only_glyphs_we_have(shaped):
    available = shaped.characters
    filtered = spacing_eval.filter_text("sphinx of black quartz", available)
    assert all(c == " " or c in available for c in filtered)
    assert "  " not in filtered
    assert spacing_eval.filter_text("nnn", frozenset("n")) == "nnn"
    assert spacing_eval.filter_text("a b", frozenset()) == ""


@pytest.mark.slow
@requires_replication_set
def test_the_gap_math_matches_the_refdata_tool(a_reference_path):
    """The measuring tool and this harness must not have drifted apart.

    ``tools/measure_pair_gaps.py`` produced the band the gates are anchored
    to; if its gap differs from ours the gates are being read against a
    different quantity than they were written against.  Any real face settles
    it -- the two implementations must agree on whatever they are both given,
    so the face is whichever one the selection rule hands over.
    """
    import importlib.util
    from pathlib import Path

    tool_path = Path(__file__).resolve().parents[1] / "tools" / \
        "measure_pair_gaps.py"
    spec = importlib.util.spec_from_file_location("_measure_pair_gaps",
                                                  tool_path)
    tool = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(tool)

    theirs = tool.FontPairGaps(a_reference_path, "fit-set-face",
                               "fit-set-face", rows=64,
                               corpus=("nn no on oo nono anon",))
    ours = spacing_eval.ShapedFont.from_path(a_reference_path,
                                             label="fit-set-face",
                                             x_height=theirs.x_height)
    mine = ours.pair_gaps("nn no on oo nono anon")
    measured = theirs.measure(corpus=("nn no on oo nono anon",),
                              structural=False)["kern_off"]["pairs"]
    assert mine, "no pairs measured"
    for (left, right), entry in mine.items():
        key = f"{left}|{right}"
        assert key in measured, key
        assert entry.gap_units == pytest.approx(measured[key]["gap_units"],
                                                abs=0.01), key


# ---------------------------------------------------------------------------
# §d rhythm
# ---------------------------------------------------------------------------

def test_the_stem_cv_is_computable(result, genome):
    """§d's CV must come out of the raster as a finite number."""
    report = rhythm.evaluate(result.font, genome=genome.name,
                             renderer="grotesque", references=[])
    measured = [row for row in report.stems.values()
                if row.get("ours") is not None]
    if not measured:
        pytest.skip("no §d string survives the current glyph set")
    for row in measured:
        assert math.isfinite(row["ours"])
        assert row["ours"] >= 0.0
        assert row["ours_stems"] >= 2


def test_the_nn_stem_pitch_is_the_n_advance(result, genome):
    """§d's pitch is the period of the pattern, so it is `n`'s advance."""
    report = rhythm.evaluate(result.font, genome=genome.name,
                             renderer="grotesque", references=[])
    if not report.pitch:
        pytest.skip("no 'n' in the corpus yet")
    assert report.pitch["stem_pitch_units"] == pytest.approx(
        report.pitch["n_advance_units"], abs=1.0)
    low, high = rhythm.STEM_PITCH_BAND
    assert low <= report.pitch["stem_pitch_per_mille"] <= high


def test_stem_detection_finds_the_stems_it_should(result, genome):
    """A pure-`n` line has exactly two detected stems per `n`."""
    shaped = spacing_eval.ShapedFont.from_ttfont(result.font, label="phene-type")
    if not shaped.has_char("n"):
        pytest.skip("no 'n' in the corpus yet")
    coverage = rhythm.line_coverage(shaped, "nnnn", x_height_px=256)
    profile = rhythm.column_profile(coverage, x_height_px=256)
    positions = rhythm.stem_positions(profile)
    assert len(positions) == 8
    assert positions == sorted(positions)


def test_colour_evenness_is_computable(result, genome):
    report = rhythm.evaluate(result.font, genome=genome.name,
                             renderer="grotesque", references=[])
    measured = [row for row in report.evenness.values()
                if row["scores"].get("phene-type") is not None]
    if not measured:
        pytest.skip("no pangram survives the current glyph set")
    for row in measured:
        assert 0.0 < row["scores"]["phene-type"] < 1.0


# ---------------------------------------------------------------------------
# the band a side is solved on holds that side's own extreme
# ---------------------------------------------------------------------------

def _extreme_rows(contours):
    return sb._side_extreme_rows(contours)


def test_every_side_is_solved_on_a_band_that_holds_its_own_extreme(
        corpus, result, policy):
    """A sidebearing measured from an extreme the band never sees is wrong.

    ARCHITECTURE §9 solves each side against ``R = max r(y)`` over the sampled
    band.  If the glyph's real widest point on that side is outside the band,
    ``R`` is not the glyph's extreme, and the advance the solve returns can sit
    inside the ink — which is the defect fixed for ``T V W Y`` by moving them
    onto their own frame band, and which a frame band cannot fix for a
    mark drawn past every frame.  The property, over every glyph the corpus
    draws: the band each side is solved on contains a row where that side
    reaches its own extreme.
    """
    offenders = []
    for name, contours in sorted(result.outlines.items()):
        if name not in corpus.characters or not contours:
            continue
        frame = result.resolved[name].frame
        vertical = corpus.characters[name].vertical
        for side, rows in zip(("left", "right"), _extreme_rows(contours)):
            low, high = sb.spacing_band(contours, frame, policy, vertical, side)
            if rows and not any(low <= y <= high for y in rows):
                offenders.append((name, side))
    assert not offenders, f"side solved off its own extreme: {offenders}"


def test_the_frame_band_alone_does_not_hold_every_side_s_extreme(
        corpus, result, policy):
    """The same property on the band the mechanism replaces: it FAILS.

    Without this the test above would pass on any band large enough today.
    The witnesses are shapes, not letters: a mark whose widest point is a tip
    drawn past every frame limit, and a letter whose widest point is a hook
    above its own x-band.
    """
    from phene_type.render.profiles import band_bounds

    escapers = []
    for name, contours in sorted(result.outlines.items()):
        if name not in corpus.characters or not contours:
            continue
        frame = result.resolved[name].frame
        vertical = corpus.characters[name].vertical
        low, high = band_bounds(frame, policy.band_for(frame, vertical))
        for side, rows in zip(("left", "right"), _extreme_rows(contours)):
            if rows and not any(low <= y <= high for y in rows):
                escapers.append((name, side))
    assert escapers, "no witness: the frame band holds every side's extreme"


def test_a_band_grows_for_one_side_without_growing_for_the_other(
        corpus, result, policy):
    """M8's per-side half, and why it is per side.

    A glyph can reach its widest inside the band on one side and outside it on
    the other.  Growing both bands together would hand the settled side the
    other side's deep recession as free white — measured, that pulled one
    letter's settled sidebearing from +0.019 x-heights to −0.008 and opened a
    pair collision.  The band is therefore solved per side, and the corpus has
    a witness where the two differ.
    """
    split = 0
    for name, contours in sorted(result.outlines.items()):
        if name not in corpus.characters or not contours:
            continue
        frame = result.resolved[name].frame
        vertical = corpus.characters[name].vertical
        left = sb.spacing_band(contours, frame, policy, vertical, "left")
        right = sb.spacing_band(contours, frame, policy, vertical, "right")
        if left != right:
            split += 1
    assert split, "no witness: no glyph's two sides want different bands"


def test_a_glyph_whose_extremes_are_inside_its_frame_band_is_untouched(
        corpus, result, policy):
    """The band only ever grows, and only where the criterion says so.

    Stated over the corpus so it stays true as the corpus changes: wherever a
    side's extreme is already inside the frame band, that side's band IS the
    frame band — ascenders and descenders included.  ``b``'s widest ink is its
    stem and its bowl, both inside the x-band, and the band does not grow to
    swallow its ascender.
    """
    from phene_type.render.profiles import band_bounds

    untouched = 0
    for name, contours in sorted(result.outlines.items()):
        if name not in corpus.characters or not contours:
            continue
        frame = result.resolved[name].frame
        vertical = corpus.characters[name].vertical
        base = band_bounds(frame, policy.band_for(frame, vertical))
        for side, rows in zip(("left", "right"), _extreme_rows(contours)):
            if not rows or not any(base[0] <= y <= base[1] for y in rows):
                continue
            assert sb.spacing_band(
                contours, frame, policy, vertical, side) == base, (name, side)
            untouched += 1
    assert untouched > 100


def _spanning_sides(result, policy):
    out = set()
    for name, spacing in sorted(result.spacing.items()):
        contours, frame = result.outlines[name], result.resolved[name].frame
        frame_units = sb.frame_span(frame, spacing.vertical)
        zone = (frame.baseline + sb.BODY_ZONE[0] * frame_units,
                frame.baseline + sb.BODY_ZONE[1] * frame_units)
        for side in ("left", "right"):
            profile = sb.profile_of_side(contours, frame, policy,
                                         spacing.vertical, side)
            extreme, body, _, _ = sb.side_body(profile, side, zone)
            if sb.spans_frame(contours, frame, policy, spacing.vertical, side,
                              body, extreme):
                out.add((name, side))
    return out


def test_the_spanning_sides_are_the_delimiters_open_sides(result, policy):
    """spans_frame reads no name, and finds exactly the six open sides: not a
    stem's outer side (its body is its widest ink), not j's or f's hook (one
    end only), not the bar."""
    assert _spanning_sides(result, policy) == {
        ("bracketleft", "right"), ("bracketright", "left"),
        ("parenleft", "right"), ("parenright", "left"),
        ("braceleft", "right"), ("braceright", "left")}


def test_a_bracket_is_spaced_from_both_its_arms(result, genome):
    """Read over its whole height and at `spacing.spanning`, a bracket's open
    side stands off a lowercase stem as the population's do (0.42 x-heights
    stem to stem, against the 0.26 the frame band gave it, which saw one arm)."""
    assert genome.spacing.get("spanning") is not None
    shaped = spacing_eval.ShapedFont.from_ttfont(result.font, label="spanning")
    gap = shaped.pair_gaps("[n", kern=True)[("[", "n")].gap
    assert 0.33 <= gap <= 0.47, gap
