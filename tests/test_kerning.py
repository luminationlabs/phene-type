"""The kerning engine and its GPOS (ARCHITECTURE §9, TEST-PLAN §c/§e).

Every test iterates over **whatever glyphs the corpus currently holds**.  The
corpus is still being tuned while this file exists, so a test that named
letters, class members or coordinates would fail for the wrong reason; where a
specific pair is genuinely the subject the test derives it from the plan rather
than writing it down.
"""

from __future__ import annotations

import dataclasses
import math

import pytest

from phene_type.build import features
from phene_type.build.driver import build
from phene_type.build.otf import build_font
from phene_type.evaluate import spacing_eval
from phene_type.schema.loader import genome_root, load_corpus, load_genome
from phene_type.spacing import kerning as kn
from phene_type.spacing import sidebearings as sb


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
def plan(result):
    assert result.kerning is not None, (
        "the shipped genome states a kerning block, so the build must kern")
    return result.kerning


@pytest.fixture(scope="module")
def shaped(result):
    return spacing_eval.ShapedFont.from_ttfont(result.font, label="phene-type")


def _replan(result, genome, **overrides):
    """Re-plan the same build with a different :class:`KerningPolicy`."""
    policy = kn.KerningPolicy.from_genome(genome, **overrides)
    return kn.plan(
        result.outlines,
        {name: result.resolved[name].frame for name in result.spacing},
        result.spacing,
        upm=int(genome.metrics["upm"]),
        x_height=float(genome.metrics["x_height"]),
        policy=policy,
        spacing_policy=sb.SpacingPolicy.from_genome(genome),
        verticals={name: spacing.vertical
                   for name, spacing in result.spacing.items()},
    )


# ---------------------------------------------------------------------------
# the model
# ---------------------------------------------------------------------------

def test_every_side_class_in_the_plan_is_the_spacing_engines(plan, result, genome):
    """The plan classes sides with the spacing engine's classifier, never
    its own -- applied to the reading the plan measures its deficits from,
    the side's ink EXTREME.  The spacing solve reads the side's body line
    since 2026-10-06 (a serifed stem is flat there), and the kerning model's
    flat|flat identity holds only where the extreme is the flat run, so the
    two read one classifier on two profiles."""
    policy = sb.SpacingPolicy.from_genome(genome)
    for name, measured in result.spacing.items():
        left = plan.side_class(name, "left")
        right = plan.side_class(name, "right")
        if left is None:                      # a glyph the plan skipped
            continue
        frame = result.resolved[name].frame
        for side, got in (("left", left), ("right", right)):
            profile = sb.profile_of_side(result.outlines[name], frame,
                                         policy,
                                         measured.vertical, side)
            assert got == sb.classify_side(
                sb.side_features(profile, side, frame.x_height)), (name, side)
        assert left in sb.SIDE_CLASSES and right in sb.SIDE_CLASSES


def test_a_negative_residual_never_loosens_a_pair(plan, result):
    """§9's residual is an *excess* gap: the model can only ever tighten.

    The in-band reading is exactly zero or more for a pair read on one grid;
    a **mixed-frame** pair takes its two ink extremes from two bands whose row
    centres are offset by less than one row, so it can dip a fraction of a
    unit below zero.  The whole-extent reading can dip too, wherever a row
    outside the band reaches past the extreme a sidebearing was measured from
    -- a negative residual says some row already sits closer than the target.
    Either way the dip stays inside the dead zone on this build, and what must
    hold structurally is that it never becomes a kern: only the clearance
    guard ever writes a positive value, and only to open a collision.
    """
    assert plan.residuals, "no pair had a measurable gap"
    dead_zone = plan.policy.dead_zone_units(plan.x_height)
    for entry in plan.residuals.values():
        assert entry.achieved == pytest.approx(entry.target + entry.residual)
        if entry.residual >= -1e-9:
            continue
        assert abs(entry.residual) < dead_zone, (
            f"{entry.left}|{entry.right} residual {entry.residual:.3f} reaches "
            f"the dead zone {dead_zone:.3f}")
        kern = plan.kern(entry.left, entry.right)
        if kern > 0:
            assert entry.clearance < kn.CLEARANCE_MARGIN, (
                f"{entry.left}|{entry.right} was loosened by {kern} with "
                f"{entry.clearance:.1f} units of room")


def test_the_achieved_gap_is_the_whole_extents_when_that_is_smaller(plan):
    """The residual reads every row both glyphs draw on: a pair's achieved
    gap is never more than its clearance over the whole ink band."""
    for entry in plan.residuals.values():
        if entry.clearance is not None:
            assert entry.achieved <= entry.clearance + 1e-9, (
                entry.left, entry.right)


def test_a_cap_bar_over_an_ascender_earns_no_kern(plan):
    """``T|h``: the bar and the ascender are both at their extremes on one
    row above the x band, so the pair already sits at its target there and
    earns no kern, however open the ``h``'s shoulder is inside the band; the
    ``o`` beside the same ``T`` reaches no such row and keeps its kern.  The
    references kern the first pair 0 and the second hard (module docstring).
    ``h|T`` is not the same case -- the h's right side ends at the x-height --
    and stays kerned."""
    for name in ("T", "h", "l", "o"):
        if plan.side_class(name, "left") is None:
            pytest.skip(f"no {name} in the corpus")
    assert plan.kern("T", "o") < 0
    for ascender in ("h", "l"):
        entry = plan.residuals[("T", ascender)]
        assert entry.residual <= plan.policy.dead_zone_units(plan.x_height)
        assert plan.kern("T", ascender) == 0, ascender
    # the mirror case: the l's ascender stands on its right as well
    assert plan.kern("l", "T") == 0


def test_no_kern_brings_two_extremes_closer_than_their_target(plan):
    """A pair's kern never closes its gap over the whole ink band below the
    target the sidebearings designed (or below where it already was, if a row
    was closer than that before kerning).  One unit is the rounding of the
    emitted value; a pair the guard opened is held to the margin instead,
    by the guard's own test."""
    for key, entry in plan.residuals.items():
        if entry.clearance is None or entry.clearance < kn.CLEARANCE_MARGIN:
            continue
        floor = min(entry.target, entry.clearance)
        after = entry.clearance + plan.kern(*key)
        assert after >= floor - 1.0, (
            f"{key[0]}|{key[1]}: kerned to {after:.1f} units over its whole "
            f"ink band against a target {entry.target:.1f}")


def test_a_pair_is_read_on_the_narrower_frames_grid(result, genome):
    """Mixed pairs meet on the x band, cap pairs on the cap.

    The grid choice is the whole reason a cap-frame glyph can be kerned against
    a lowercase one at all, and it is what keeps a lowercase pair reading
    exactly as it did before the band became per-frame.
    """
    policy = sb.SpacingPolicy.from_genome(genome)
    verticals = {name: spacing.vertical
                 for name, spacing in result.spacing.items()}
    table = kn.side_deficit_table(
        result.outlines,
        {name: result.resolved[name].frame for name in result.spacing},
        result.spacing, policy, verticals)
    assert table, "the plan measured nothing"
    for name, entry in table.items():
        assert entry.vertical == verticals[name], name
        assert set(entry.grids) == set(sb.FRAME_MULTIPLIERS), name
        # a glyph's own grid is the one its sidebearings were solved on
        assert entry.grids[entry.vertical] == (entry.left, entry.right), name
    for left in table.values():
        for right in table.values():
            expected = ("cap" if left.vertical == right.vertical == "cap"
                        else "x")
            assert kn.pair_grid(left, right) == expected


def test_a_cap_frame_glyph_is_measured_from_ink_the_x_band_cannot_see(
        result, genome):
    """The defect the per-frame band fixes, stated as a property.

    A cap-frame glyph is sampled over its own band, so its ink extremes must
    reach at least as far as the x band's would — strictly further for any
    glyph whose widest ink sits above the x-height.  An engine that used the
    x band for everything gave ``T V W Y 7`` advances narrower than their own
    ink.
    """
    policy = sb.SpacingPolicy.from_genome(genome)
    cap_glyphs = [name for name, s in result.spacing.items()
                  if s.vertical == "cap"]
    if not cap_glyphs:
        pytest.skip("the corpus has no cap-frame glyph yet")
    #: The limiting case of the defect: a cap-frame glyph whose ink is
    #: entirely ABOVE the x band, so the narrow profile has no ink to report
    #: at all and raises rather than returning a deficit.  Two characters do
    #: it: the grave runs from 0.822 to 1.063 of cap height, and the low line
    #: sits entirely under the baseline.
    invisible = set()
    widened = 0
    for name in cap_glyphs:
        spacing = result.spacing[name]
        frame = result.resolved[name].frame
        try:
            narrow = sb.profile_of(result.outlines[name], frame, policy, "x")
            x_left, _ = sb.side_deficits(narrow, "left")
            x_right, _ = sb.side_deficits(narrow, "right")
        except ValueError:
            invisible.add(name)
            assert spacing.ink_right > spacing.ink_left, name
            assert spacing.left + spacing.right >= 0.0, name
            widened += 1
            continue
        # The two bands sample different rows, so a glyph whose extreme sits on
        # a steep edge can lose a sliver of it to the coarser grid; the slack
        # is one row of that grid, against the hundreds of units the defect was
        # worth.
        slack = (spacing.band[1] - spacing.band[0]) / narrow.rows
        assert spacing.ink_left <= x_left + slack, name
        assert spacing.ink_right >= x_right - slack, name
        if (x_right - x_left) - (spacing.ink_right - spacing.ink_left) < -slack:
            widened += 1
        # and the fix's headline: no cap-frame glyph's own ink leaves its own
        # advance any more (``T``: advance 235 against 560 units of ink)
        assert spacing.left + spacing.right >= 0.0, name
    assert widened, (
        "no cap-frame glyph gained ink from its own band — either the corpus "
        "has no glyph with ink above the x-height or the band is not per-frame")
    assert invisible == {"grave", "underscore"}


def test_two_flat_sides_meet_at_their_designed_gap(plan):
    """``flat|flat`` residuals are zero, so a stem pair is never kerned.

    This is the model's own consistency check: the target gap is the sum of
    the two sidebearings, and two flat sides sit at exactly that.
    """
    flat = [entry for entry in plan.residuals.values()
            if entry.left_class == "flat" and entry.right_class == "flat"]
    if not flat:
        pytest.skip("no flat|flat pair in the current corpus")
    worst = max(entry.residual for entry in flat)
    dead_zone = plan.policy.dead_zone_units(plan.x_height)
    assert worst < dead_zone, (
        f"flat|flat residual reached {worst:.3f} units, past the dead zone "
        f"{dead_zone:.3f} — the target gap no longer describes two flat sides")
    for entry in flat:
        assert plan.kern(entry.left, entry.right) == 0


def test_every_emitted_kern_respects_the_genome_cap(plan, genome):
    """§c: "kern values within ``genome.kerning.max``".

    The expected cap uses the ENGINE's own rounding (``kn._round``, half away
    from zero — ``build.otf``'s), not Python's ``round()``, which rounds half
    to EVEN.  The two rules part on a half unit: ``kerning.max`` is derived
    from the population at 0.1285, whose ``x upm`` is exactly 128.5, so the
    engine reads 129 and ``round()`` reads 128.  The engine is right, and
    restating its arithmetic with a different rule is what this avoids.
    """
    cap = plan.cap_units
    assert cap == kn._round(float(genome.kerning["max"])
                            * int(genome.metrics["upm"]))
    assert plan.over_cap() == ()
    for value in plan.values:
        assert abs(value) <= cap


def test_a_tiny_cap_clamps_every_rule(result, genome):
    """The clamp is real, not decorative: shrink it and every rule follows."""
    tight = _replan(result, genome)
    tight_policy = kn.KerningPolicy(model=tight.policy.model, maximum=0.005,
                                    dead_zone=tight.policy.dead_zone,
                                    response=tight.policy.response)
    clamped = kn.plan(
        result.outlines,
        {name: result.resolved[name].frame for name in result.spacing},
        result.spacing, upm=int(genome.metrics["upm"]),
        x_height=float(genome.metrics["x_height"]), policy=tight_policy,
        spacing_policy=sb.SpacingPolicy.from_genome(genome))
    cap = clamped.cap_units
    assert cap > 0
    assert clamped.over_cap() == ()
    for value in clamped.values:
        assert abs(value) <= cap


# ---------------------------------------------------------------------------
# dead-band semantics
# ---------------------------------------------------------------------------

def test_a_residual_inside_the_dead_zone_is_not_kerned(plan):
    """The dead zone gates the residual, exactly as ARCHITECTURE §9 words it."""
    dead_zone = plan.policy.dead_zone_units(plan.x_height)
    assert dead_zone > 0
    for (left, right), entry in plan.residuals.items():
        if plan.clearances.get((left, right), kn.CLEARANCE_MARGIN) < kn.CLEARANCE_MARGIN:
            continue                       # a collision the guard opened
        if entry.residual <= dead_zone:
            assert plan.kern(left, right) == 0, (
                f"{left}|{right} residual {entry.residual:.3f} is inside the "
                f"dead zone {dead_zone:.3f} but took a kern")


def test_a_wider_dead_zone_never_adds_a_rule(result, genome, plan):
    """Monotone: raising the threshold can only remove kerns."""
    wider = _replan(result, genome, dead_zone=plan.policy.dead_zone * 2.0)
    for key in wider.residuals:
        if wider.kern(*key) != 0:
            assert plan.kern(*key) != 0, (
                f"{key} is kerned at the wider dead zone but not the narrower")


def test_an_infinite_dead_zone_kerns_nothing(result, genome):
    """The model can be switched off by threshold alone — the A/B control.

    What can be left is the clearance guard's, which is not the model: the
    pairs whose outlines collide with no kern, opened (none on this build).
    """
    off = _replan(result, genome, dead_zone=1e6)
    assert off.class_kerns == {}
    for key, value in off.pair_kerns.items():
        assert off.clearances[key] < kn.CLEARANCE_MARGIN and value > 0, key


def test_every_pair_rule_is_an_exception_to_its_class(plan):
    """A single-pair kern exists only beyond the dead zone from its class."""
    dead_zone = plan.policy.dead_zone_units(plan.x_height)
    threshold = plan.policy.exception_threshold(plan.x_height)
    assert threshold > 0 and threshold < dead_zone
    for (left, right), value in plan.pair_kerns.items():
        left_class = plan.side_class(left, "right")
        right_class = plan.side_class(right, "left")
        inherited = plan.class_kerns.get((left_class, right_class), 0)
        if plan.clearance_limited(left, right):
            continue                       # the guard, not the class, set this
        assert abs(value - inherited) > threshold, (
            f"{left}|{right}={value} does not differ from its class "
            f"{left_class}|{right_class}={inherited} by more than the "
            f"exception threshold {threshold:.2f}")


# ---------------------------------------------------------------------------
# determinism (TEST-PLAN §e)
# ---------------------------------------------------------------------------

def test_the_plan_is_deterministic(result, genome):
    """Same inputs, same plan — values, classes, rule order and all."""
    first = _replan(result, genome)
    second = _replan(result, genome)
    assert first.as_dict() == second.as_dict()
    assert first.residuals == second.residuals
    assert first.clearances == second.clearances
    assert features.feature_text(first) == features.feature_text(second)


def test_the_plan_does_not_depend_on_the_build_order(corpus, genome, result):
    """TEST-PLAN §e.4, extended to the kerning stage."""
    order = sorted(result.resolved, reverse=True)
    shuffled = build(corpus, genome, renderer="grotesque", order=order)
    assert shuffled.kerning is not None
    assert shuffled.kerning.as_dict() == result.kerning.as_dict()


def test_two_builds_produce_the_same_font_bytes(corpus, genome):
    """The kerned OTF is byte-reproducible (TEST-PLAN §e.1)."""
    import io

    def compile_once():
        stream = io.BytesIO()
        build(corpus, genome, renderer="grotesque").font.save(stream)
        return stream.getvalue()

    assert compile_once() == compile_once()


# ---------------------------------------------------------------------------
# the generated feature and its GPOS
# ---------------------------------------------------------------------------

def test_the_feature_names_only_glyphs_the_font_has(plan, result):
    """No rule may reference a glyph that is not in the compiled font."""
    text = features.feature_text(plan)
    if not text:
        pytest.skip("the plan is empty")
    names = {glyph.name for glyph in result.compiled}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("position "):
            continue
        parts = stripped.rstrip(";").split()
        for token in parts[1:3]:
            if token.startswith("@"):
                continue
            assert token in names, f"{token} is not a glyph in this font"


def test_the_build_produced_a_gpos_table(result, plan):
    if not plan.class_kerns and not plan.pair_kerns:
        pytest.skip("the plan is empty, so there is nothing to compile")
    assert "GPOS" in result.font


def test_harfbuzz_applies_every_planned_kern(shaped, plan, result):
    """The compiled GPOS is what a shaper actually does — read back, not asserted.

    Every pair the plan kerns must move under HarfBuzz by exactly the planned
    value, and a sample of pairs the plan does not kern must not move.  This is
    the end-to-end proof for ARCHITECTURE §9's "compiled with feaLib into GPOS".
    """
    codepoint = {glyph.name: glyph.codepoint for glyph in result.compiled}
    chars = {name: chr(point) for name, point in codepoint.items()
             if point is not None and 0x21 <= point < 0x7F}

    kerned = [(left, right) for left, right in plan.residuals
              if plan.kern(left, right) != 0
              and left in chars and right in chars]
    assert kerned, "the plan kerns nothing, so GPOS cannot be verified"

    checked = 0
    for left, right in sorted(kerned)[:200]:
        applied = shaped.kern_of(chars[left] + chars[right])
        assert applied is not None
        assert applied == pytest.approx(plan.kern(left, right)), (
            f"{left}|{right}: GPOS applied {applied}, plan said "
            f"{plan.kern(left, right)}")
        checked += 1
    assert checked

    unkerned = [(left, right) for left, right in sorted(plan.residuals)
                if plan.kern(left, right) == 0
                and left in chars and right in chars][:50]
    for left, right in unkerned:
        assert shaped.kern_of(chars[left] + chars[right]) == 0.0


def test_a_font_built_without_a_plan_has_no_gpos(corpus, genome):
    """``genome.kerning`` is the switch: no plan, no GPOS, font unchanged."""
    control = build(corpus, genome, renderer="grotesque", kern=False)
    assert control.kerning is None
    assert "GPOS" not in control.font


# ---------------------------------------------------------------------------
# collisions (TEST-PLAN §c)
# ---------------------------------------------------------------------------

def test_kerning_introduces_no_new_collision(result, corpus, genome):
    """No kern pushes a pair into overlap.

    Both the §c gap (inside the spacing band) and the full ink extent are
    checked, over every ordered pair of the font's own characters — not only
    the corpus's adjacencies.  Pairs that already overlap **before** kerning
    are the next test's: the guard opens them.
    """
    kerned = spacing_eval.ShapedFont.from_ttfont(result.font, label="kerned")
    control = build(corpus, genome, renderer="grotesque", kern=False)
    plain = spacing_eval.ShapedFont.from_ttfont(control.font, label="kern-off")

    chars = sorted(kerned.characters - {" "})
    before = plain.full_extent_pair_gaps(chars, kern=False)
    after = kerned.full_extent_pair_gaps(chars, kern=True)
    new = sorted(key for key, gap in after.items()
                 if gap < 0.0 and before.get(key, 0.0) >= 0.0)
    assert not new, f"kerning created collisions on {new}"

    band_before = {}
    band_after = {}
    for left in chars:
        for right in chars:
            for source, sink, kern in ((plain, band_before, False),
                                       (kerned, band_after, True)):
                entry = source.pair_gaps(left + right, kern=kern).get(
                    (left, right))
                if entry is not None:
                    sink[(left, right)] = entry.gap
    new_band = sorted(key for key, gap in band_after.items()
                      if gap < 0.0 and band_before.get(key, 0.0) >= 0.0)
    assert not new_band, f"kerning created band collisions on {new_band}"


def test_the_guard_opens_what_the_sidebearings_collide(plan):
    """A pair whose outlines overlap with no kern is opened to the margin.

    Every measured pair ends at least CLEARANCE_MARGIN apart over the full
    ink band, or at the genome cap; and on this build the cap stops none.
    (`[]` was the case that brought the rule in; since the brackets are
    spaced from both their arms it no longer collides at all.)
    """
    cap = plan.cap_units
    short = []
    for key, room in sorted(plan.clearances.items()):
        kern = plan.kern(*key)
        if room + kern < kn.CLEARANCE_MARGIN - 1e-9:
            assert kern == cap, (key, room, kern)
            short.append(key)
        if room < kn.CLEARANCE_MARGIN:
            assert plan.clearance_limited(*key), key
    assert short == []


def _line(a, b):
    """A straight segment as the cubic the outlines carry."""
    return (a, (a[0] + (b[0] - a[0]) / 3, a[1] + (b[1] - a[1]) / 3),
            (a[0] + 2 * (b[0] - a[0]) / 3, a[1] + 2 * (b[1] - a[1]) / 3), b)


def _polygon(*points):
    return tuple(_line(points[i], points[(i + 1) % len(points)])
                 for i in range(len(points)))


def _least_distance(left, right, dx):
    """Exact least distance between two outlines of straight edges, the right
    one moved ``dx``: zero where two edges cross, else the nearest of each
    edge's ends to the other edge."""
    def to_edge(p, a, b):
        ax, ay = b[0] - a[0], b[1] - a[1]
        t = max(0.0, min(1.0, ((p[0] - a[0]) * ax + (p[1] - a[1]) * ay)
                         / (ax * ax + ay * ay)))
        return math.dist(p, (a[0] + t * ax, a[1] + t * ay))

    def side(a, b, p):
        return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])

    def edges(contours, shift):
        return [((a[0] + shift, a[1]), (b[0] + shift, b[1]))
                for contour in contours for a, _, _, b in contour]

    best = math.inf
    for a, b in edges(left, 0.0):
        for c, d in edges(right, dx):
            if (side(a, b, c) * side(a, b, d) < 0
                    and side(c, d, a) * side(c, d, b) < 0):
                return 0.0
            best = min(best, to_edge(a, c, d), to_edge(b, c, d),
                       to_edge(c, a, b), to_edge(d, a, b))
    return best


def test_a_corner_between_two_rows_is_kept_off(result, genome):
    """The guard reads the two inks' least distance in two dimensions, not
    only on its rows (2026-12-11).

    A spur whose point (x 140, y 600) falls between two of the whole-extent
    rows (centres 596 and 604 on this 0-1024 grid) is read on them 24 units
    short of its reach, so the row reading finds room where the inks
    overlap; the kern must leave the point the margin clear of the next
    glyph's stem, and be the least kern that does.
    """
    frame = result.resolved["l"].frame
    policy = sb.SpacingPolicy.from_genome(genome)
    stem = _polygon((0.0, 0.0), (0.0, 1024.0), (80.0, 1024.0), (80.0, 0.0))
    spur = _polygon((80.0, 590.0), (80.0, 610.0), (140.0, 600.0))
    outlines = {"spur": (stem, spur), "post": (stem,)}
    spacing = {name: sb.glyph_spacing(name, contours, frame, policy, "x")
               for name, contours in outlines.items()}
    # one unit each side, so the point runs into the stem with no kern
    spacing = {name: dataclasses.replace(entry, left=1.0, right=1.0)
               for name, entry in spacing.items()}
    plan = kn.plan(outlines, {name: frame for name in outlines}, spacing,
                   upm=int(genome.metrics["upm"]),
                   x_height=float(genome.metrics["x_height"]),
                   policy=kn.KerningPolicy.from_genome(genome),
                   spacing_policy=policy)
    advance = spacing["spur"].ink_right + 2.0 - spacing["post"].ink_left
    assert _least_distance(outlines["spur"], outlines["post"], advance) < 1.0, (
        "the example must overlap with no kern")
    rows = plan.residuals[("spur", "post")].clearance
    assert rows > 0.0, "the rows must miss the point for the example to hold"
    kern = plan.kern("spur", "post")
    assert _least_distance(outlines["spur"], outlines["post"], advance + kern) >= (
        kn.CLEARANCE_MARGIN)
    assert _least_distance(outlines["spur"], outlines["post"], advance + kern - 1) < (
        kn.CLEARANCE_MARGIN)
    assert plan.clearance_limited("spur", "post")


def test_a_hook_outside_the_band_is_measured_where_it_is(plan, shaped):
    """j's sidebearing is set from its hook, below the x band; the guard
    measures from the same point, so `[j` -- clear without a kern -- is the
    model's to kern and not the guard's (it opened it by 125 units on a
    phantom 131-unit overlap until 2026-11)."""
    if not (shaped.has_char("[") and shaped.has_char("j")):
        pytest.skip("need '[' and 'j'")
    assert shaped.full_extent_pair_gaps(["[", "j"], kern=False)[("[", "j")] > 0.0
    assert plan.clearances[("bracketleft", "j")] >= kn.CLEARANCE_MARGIN
    assert plan.kern("bracketleft", "j") <= 0


def test_an_empty_bracket_pair_does_not_overlap(shaped):
    """The first sign-off sheets showed `[]` overlapping by seven units."""
    if not (shaped.has_char("[") and shaped.has_char("]")):
        pytest.skip("need both brackets")
    gaps = shaped.full_extent_pair_gaps(["[", "]"], kern=True)
    assert gaps[("[", "]")] >= 0.0


# ---------------------------------------------------------------------------
# corpus-size agnosticism
# ---------------------------------------------------------------------------

def test_the_plan_covers_exactly_the_spaced_glyphs(plan, result):
    """Grow or shrink the corpus and the plan follows it, with no letter list."""
    spaced = set(result.spacing)
    planned = set().union(*(set(members)
                            for members in plan.right_classes.values())) \
        if plan.right_classes else set()
    assert planned <= spaced
    assert planned  # the corpus is not empty
    for left, right in plan.residuals:
        assert left in spaced and right in spaced


def test_the_engine_survives_a_two_glyph_corpus(result, genome):
    """No part of the model needs a full alphabet to be well defined."""
    names = sorted(result.spacing)[:2]
    if len(names) < 2:
        pytest.skip("fewer than two spaced glyphs")
    small = kn.plan(
        {name: result.outlines[name] for name in names},
        {name: result.resolved[name].frame for name in names},
        {name: result.spacing[name] for name in names},
        upm=int(genome.metrics["upm"]),
        x_height=float(genome.metrics["x_height"]),
        policy=kn.KerningPolicy.from_genome(genome),
        spacing_policy=sb.SpacingPolicy.from_genome(genome))
    assert set(small.residuals) <= {(a, b) for a in names for b in names}
    assert small.over_cap() == ()
    text = features.feature_text(small)
    if text:
        font = build_font(
            tuple(glyph for glyph in result.compiled if glyph.name in names),
            genome=genome, kerning=small)
        assert "GPOS" in font


def test_an_unknown_kerning_model_is_refused():
    with pytest.raises(ValueError):
        kn.KerningPolicy(model="hand-tuned")


# ---------------------------------------------------------------------------
# the §c kerned tier reports what it should
# ---------------------------------------------------------------------------

def test_the_kerned_tier_scores_the_probe_list(result, genome, plan):
    """§c's kerned column runs, uses the kerned gates, and covers the probe
    list."""
    report = spacing_eval.evaluate(
        result.font, genome=genome.name, renderer="grotesque",
        references=[], kern=True, kern_cap_units=plan.cap_units)
    assert report.tier == "kerned"
    assert report.gates == spacing_eval.KERNED_GATES
    probes = {f"{probe[0]}|{probe[1]}" for probe in spacing_eval.KERN_PROBES
              if all(char in result.font.getBestCmap().values() or True
                     for char in probe)}
    measured = set(report.pairs)
    available = {f"{probe[0]}|{probe[1]}"
                 for probe in spacing_eval.KERN_PROBES
                 if all(ord(char) in result.font.getBestCmap()
                        for char in probe)}
    assert available <= measured, sorted(available - measured)
    assert probes  # the list is not empty
    assert report.kerns
    for row in report.kerns.values():
        assert abs(float(row["ours_units"])) <= plan.cap_units
