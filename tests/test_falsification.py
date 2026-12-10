"""TEST-PLAN §f2 (style-swap coherence) and §f3 (alternate independence).

The two falsification tests, plus the identity checks for two alternates
(l's ``tailed`` and y's ``straight_tail``).

Both are *falsification* tests, so every assertion here is written to be able
to fail: §f3 compares compiled charstrings byte for byte rather than eyeballing
a picture, and §f2 measures the four DESCRIPTION-SPEC §9 observables off the
built artifacts rather than reading them back out of the genome that set them.

Two rules the shipped TEST-PLAN states are **corrected** here, each with its
measurement (both corrections are recorded in TEST-PLAN §f2/§f3 themselves):

1. §f3's weak-warning assertion names ``{a: double_storey, g: binocular}``.
   That selection *satisfies* ``story-coherence-g-a`` (its ``implies`` is
   exactly ``a: double_storey``), so it emits nothing at all; and the only
   selection that fires the weak rule, ``{a: single_storey, g: double_storey}``,
   fires the STRONG rule too and never reaches a warning-only state.  The weak
   path is therefore exercised on ``tail-coherence-l-y``, which has a
   warning-only region by construction.
2. §f2's aperture rule compares ink throats *between the two genomes* against
   the ratio of their ``openness``.  That confounds the lever with everything
   else the genomes change: measured, a's ink throat moves by 1.481x between
   neutral and humanist where their openness ratio is 1.25, because the
   *authored neutral* throat itself moves with the width, the bowl
   squareness and the stroke weight.  The lever is therefore isolated the way
   §f5's causal tests isolate theirs -- humanist against humanist-with-
   ``openness: 1.0`` -- where the same measurement lands at 1.325-1.348 for
   the three unclamped apertures, inside the published +/-10%.
"""

from __future__ import annotations

import dataclasses
import hashlib
import math

import pytest
from fontTools.ttLib import TTFont

from phene_type import hygiene
from phene_type.build.driver import build
from phene_type.build.otf import save
from phene_type.evaluate.raster import rasterize_contours
from phene_type.model.errors import ValidationError
from phene_type.resolver.geometry import cubic_point
from phene_type.resolver.resolve import resolve_with_diagnostics
from phene_type.schema.loader import (
    corpus_root,
    genome_root,
    ledger_path,
    load_corpus,
    load_genome,
)
from phene_type.schema.validate import effective_alternates, validate

#: Every genome these tests build.  All of them render with `grotesque` so the
#: §f3 byte comparison is between builds that differ ONLY in `alternates`.
RENDERER = "grotesque"


# ---------------------------------------------------------------------------
# fixtures — one build per genome, shared by the whole module
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def corpus():
    return load_corpus()


@pytest.fixture(scope="session")
def genomes():
    names = ("neutral-grotesque", "test-single-storey", "test-double-storey",
             "humanist")
    return {name: load_genome(genome_root() / f"{name}.yaml") for name in names}


@pytest.fixture(scope="session")
def builds(corpus, genomes):
    return {name: build(corpus, genome, renderer=RENDERER, seed=genome.seed)
            for name, genome in genomes.items()}


@pytest.fixture(scope="session")
def fonts(builds, tmp_path_factory):
    """Compiled OTFs, written and re-read: charstrings only exist once saved."""
    directory = tmp_path_factory.mktemp("falsification")
    out = {}
    for name, result in builds.items():
        path = directory / f"{name}.otf"
        save(result.font, path)
        out[name] = TTFont(path)
    return out


def _charstrings(font: TTFont) -> dict[str, bytes]:
    cff = font["CFF "].cff
    top = cff[cff.fontNames[0]]
    return {name: top.CharStrings[name].bytecode for name in font.getGlyphOrder()}


def _hmtx(font: TTFont) -> dict[str, tuple[int, int]]:
    return dict(font["hmtx"].metrics)


def _corpus_hash() -> str:
    """SHA-256 over the corpus directory's file names and bytes."""
    digest = hashlib.sha256()
    for path in sorted(corpus_root().rglob("*")):
        if not path.is_file():
            continue
        digest.update(str(path.relative_to(corpus_root())).encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()


# ---------------------------------------------------------------------------
# §f3 — alternate independence
# ---------------------------------------------------------------------------

def test_f3_the_alternate_genomes_differ_from_neutral_only_in_alternates(genomes):
    """The precondition every byte-identity assertion below rests on.

    Without this the §f3 toggles would prove nothing: two genomes that differ
    in a role parameter *as well as* a alternate would move other glyphs for a
    reason that has nothing to do with alternates.  Two genome files drifting
    apart in that way is what this guards against.
    """
    neutral = genomes["neutral-grotesque"]
    for name in ("test-single-storey", "test-double-storey"):
        other = genomes[name]
        for field in ("metrics", "weights", "widths", "roles", "cap_roles",
                      "counters", "spacing", "kerning", "renderer_params",
                      "seed", "renderer", "version"):
            assert getattr(other, field) == getattr(neutral, field), \
                f"{name}.{field} differs from neutral-grotesque"
        assert other.alternates != neutral.alternates
        # ...and `derivations` too (§14.2).
        assert other.derivations == neutral.derivations == "as-declared"


@pytest.mark.parametrize("genome,moved", [
    ("test-double-storey", "g"),        # toggle 1: g single_storey -> binocular
    ("test-single-storey", "a"),     # toggle 2: a double_storey -> single_storey
])
def test_f3_a_alternate_toggle_moves_exactly_one_glyph(fonts, genome, moved):
    """Charstrings AND advances are byte-identical outside the toggled letter.

    Exactly one letter: there is no tail/top coherence rule, so no
    shipped genome asserts `straight_tail` and every one of them draws y
    `plain`.  The assertion is the exact SET so any second mover fails.
    """
    expected = sorted({moved})
    base_cs, base_mx = _charstrings(fonts["neutral-grotesque"]), _hmtx(fonts["neutral-grotesque"])
    other_cs, other_mx = _charstrings(fonts[genome]), _hmtx(fonts[genome])
    assert set(base_cs) == set(other_cs)
    differing = sorted(name for name in base_cs if base_cs[name] != other_cs[name])
    assert differing == expected, f"{genome} moved {differing}"
    # y's two forms are the same width by construction (both run the full
    # frame), so it re-spaces nothing: the advance difference stays the
    # toggled letter alone.
    differing_metrics = sorted(name for name in base_mx if base_mx[name] != other_mx[name])
    assert differing_metrics == [moved], f"{genome} re-spaced {differing_metrics}"
    # the toggled glyph really did change — a toggle that moved nothing would
    # satisfy every assertion above
    assert base_cs[moved] != other_cs[moved]


@pytest.mark.parametrize("genome", ["test-double-storey", "test-single-storey"])
def test_f3_unrelated_pairs_keep_their_spacing(fonts, genome):
    """§f3's `no` / `mi` check, stated as advances since neither pair kerns."""
    base, other = _hmtx(fonts["neutral-grotesque"]), _hmtx(fonts[genome])
    for pair in ("no", "mi"):
        for glyph in pair:
            assert base[glyph] == other[glyph], f"{genome}/{glyph}"


def test_f3_the_illegal_story_mixture_is_now_inexpressible(corpus, genomes):
    """§14.4: the strong constraint is SUBSUMED, not relaxed.

    ``{a: single_storey, g: double_storey}`` used to be sayable and be caught by
    ``story-coherence-a-g``.  Under tag selection it cannot be said at all:
    a's two alternates carry ``single_storey`` and ``double_storey``, g's carry
    ``single_storey`` and ``double_storey`` too, so asserting both story tags
    gives **a** two candidates and the build fails before any constraint runs
    -- and asserting either one alone moves both letters together.  A rule
    that can no longer be broken is not a rule worth carrying, which is why
    alternate-conflicts.yaml is one line shorter by two constraints.
    """
    genome = dataclasses.replace(genomes["neutral-grotesque"],
                                 alternates=("single_storey", "double_storey"))
    with pytest.raises(ValidationError) as caught:
        build(corpus, genome, renderer=RENDERER)
    ambiguous = [d for d in caught.value.diagnostics
                 if d.code == "ambiguous-alternate-tags"]
    assert {d.message.split(":")[0] for d in ambiguous} == {"a", "g"}
    assert all(d.severity == "error" for d in ambiguous)
    assert "story-coherence" not in str(caught.value)
    assert [c.id for c in corpus.constraints] == ["tail-coherence-l-y"]


def test_f3_the_weak_path_warns_and_still_builds(corpus, genomes):
    """A weak constraint is a warning: it is reported and the build proceeds.

    §f3's warning-only region, re-pinned on the TAGS §14.4 spells it in:
    ``[tailed, straight_tail]``.  It survives the tag conversion precisely
    because the two tags are distinct -- unlike the story pair, which one
    assertion now moves together.
    """
    genome = dataclasses.replace(genomes["neutral-grotesque"],
                                 alternates=("tailed", "straight_tail"))
    diagnostics = validate(corpus, genome)
    weak = [d for d in diagnostics if d.code == "alternate-conflict"]
    assert [d.severity for d in weak] == ["warning"]
    assert "tail-coherence-l-y" in weak[0].message
    result = build(corpus, genome, renderer=RENDERER)
    assert result.compiled
    assert any("tail-coherence-l-y" in d.message for d in result.warnings)


def test_f3_one_tag_moves_both_story_letters(corpus, genomes):
    """§14.4: `[double_storey]` is a's double-storey AND g's binocular.

    This is what subsumed the story-coherence pair: the two letters share a
    tag vocabulary, so the coherence is in the *selection*, not in a rule
    bolted on beside it.  (It also records correction 1: the
    published `{a: double_storey, g: binocular}` example was always
    *satisfied*, and a test written to its wording would have passed
    vacuously forever.  There is now nothing left for it to assert.)
    """
    from phene_type.schema.validate import effective_alternates

    genome = genomes["test-double-storey"]
    assert genome.alternates == ("double_storey",)
    chosen = effective_alternates(corpus, genome)
    assert chosen["a"] == "double_storey" and chosen["g"] == "double_storey"
    assert [d for d in validate(corpus, genome) if d.code == "alternate-conflict"] == []


def test_f3_an_untagged_alternate_is_only_ever_the_letters_default(corpus, genomes):
    """§14.4's "none -> the letter's `default:`", checked where it bites.

    l's and y's ``plain`` carry no tag at all, and neither does any alternate of
    the other 63 letters.  No assertion can select an untagged alternate and
    none can deselect an untagged default -- which is what lets a corpus grow
    tags incrementally without every genome having to learn them.
    """
    from phene_type.schema.validate import effective_alternates, alternate_candidates

    assert corpus.characters["l"].alternates["plain"].tags == ()
    assert corpus.characters["y"].alternates["plain"].tags == ()
    every_tag = sorted({tag for letter in corpus.characters.values()
                        for alternate in letter.alternates.values()
                        for tag in alternate.tags})
    # The table is the committed one -- every tag the corpus declares, and no
    # other.  `open_top` and `pronged` are four's two extra alternates,
    # `crossed` is seven's, and `spurred` is U's optional stub, which is
    # deliberately optional and which no genome asserts.
    # `five_pointed` and `six_pointed` are the asterisk's two forms (Phase 8
    # batch 6); the five-pointed one is its default.  `barless` is G's jaw
    # without a bar, which the serif drafts assert by their class's census.
    # `long_tail` is the e's and c's tail run out to the right limit and cut
    # square (2026-12-05).  `round_bowl` is R's, P's and D's bowl whose level
    # runs end partway across the counter (2026-12-06).  `hanging_hook` is
    # the f's hook cut where its arc, continued, meets the right limit
    # (2026-12-06).
    assert every_tag == ["barless", "broken_bar", "crossed", "double_storey",
                         "five_pointed", "hanging_hook", "long_tail",
                         "open_top", "pronged", "round_bowl", "single_storey", "six_pointed",
                         "spurred", "straight_tail", "tailed", "through_bar"]
    for tag in every_tag:
        assert "plain" not in alternate_candidates(corpus.characters["l"], [tag]) \
            or tag == "tailed"
    # Asserting every tag a corpus knows is not a legal house (a and g would
    # each have two candidates), so the untagged-default claim is checked
    # against the widest set that IS legal.
    genome = dataclasses.replace(genomes["neutral-grotesque"],
                                 alternates=("double_storey", "tailed"))
    assert [d for d in validate(corpus, genome)
            if d.severity == "error"] == []
    chosen = effective_alternates(corpus, genome)
    assert chosen["y"] == "plain" and chosen["i"] == "plain"


def test_f3_a_tag_no_alternate_carries_is_an_error_not_a_silent_no_op(corpus,
                                                                    genomes):
    """A typo wearing a style's clothes selects nothing; say so."""
    genome = dataclasses.replace(genomes["neutral-grotesque"],
                                 alternates=("two_storey",))
    codes = [d.code for d in validate(corpus, genome)]
    assert "unknown-alternate-tag" in codes


# ---------------------------------------------------------------------------
# The two added alternates
# ---------------------------------------------------------------------------

M5_ALTERNATES = {"l": "tailed", "y": "straight_tail"}
#: §14.4: the same two forms, asserted as the tags they carry.
M5_TAGS = ("tailed", "straight_tail")


@pytest.fixture(scope="session")
def m5_alternate_genome(genomes):
    return dataclasses.replace(
        genomes["neutral-grotesque"], name="m5-alternates", alternates=M5_TAGS)


def _chord_bar(a, b, width: float = 6.0, extend: float = 5.0):
    """A thin counter-clockwise bar along a mouth chord, used to seal it."""
    from phene_type.evaluate.raster import polygon_contour

    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    ux, uy = dx / length, dy / length
    a = (a[0] - ux * extend, a[1] - uy * extend)
    b = (b[0] + ux * extend, b[1] + uy * extend)
    px, py = -uy * width / 2.0, ux * width / 2.0
    bar = polygon_contour([(a[0] + px, a[1] + py), (b[0] + px, b[1] + py),
                           (b[0] - px, b[1] - py), (a[0] - px, a[1] - py)])
    if hygiene.signed_area(bar) > 0.0:
        return bar
    return tuple((s[3], s[2], s[1], s[0]) for s in reversed(bar))


@pytest.mark.parametrize("renderer", ["monoline", "grotesque"])
def test_new_alternates_render_and_pass_f0(corpus, m5_alternate_genome, renderer):
    """§f0 for the tailed l and the straight-tailed y, on both renderers."""
    result = build(corpus, m5_alternate_genome, renderer=renderer)
    alternates = effective_alternates(corpus, m5_alternate_genome)
    for name, alternate in M5_ALTERNATES.items():
        assert alternates[name] == alternate
        row = corpus.identity[name][alternate]
        glyph = result.resolved[name]
        outlines = result.outlines[name]
        kinds = [counter.type for counter in glyph.counters]
        assert kinds.count("closed") == row.closed
        assert kinds.count("open") == row.open
        assert kinds.count("aperture") == row.aperture
        assert hygiene.count_enclosed_regions(outlines, height_px=512) == row.closed
        bars = [_chord_bar(*counter.opening_chord) for counter in glyph.counters
                if counter.opening_chord is not None]
        sealed = tuple(outlines) + tuple(bars)
        assert hygiene.count_enclosed_regions(sealed, height_px=512) == \
            row.closed + row.open + row.aperture
        assert len(glyph.terminals) == row.terminals
        edges = corpus.characters[name].alternates[alternate].edges
        assert sorted(edge.role for edge in edges.values()) == sorted(row.roles)


def test_a_alternate_may_override_its_letters_width(corpus, m5_alternate_genome,
                                                      genomes):
    """DESCRIPTION-SPEC decision 22: the tailed l is not one stem wide.

    The plain l's body IS one stem (`width: like(i)`); a tail needs room the
    plain l does not have, so the alternate states its own width -- and it
    states it as the RELATION the corpus comment always claimed: `like(j)`,
    because j's body is the measured width of exactly this device.
    """
    letter = corpus.characters["l"]
    assert letter.width.source == "like(i)"
    assert letter.width_of("plain").source == "like(i)"
    assert letter.width_of("tailed").source == "like(j)"
    assert letter.width_key_of("plain") == "i@width"
    assert letter.width_key_of("tailed") == "j@width"
    neutral = build(corpus, genomes["neutral-grotesque"], renderer=RENDERER)
    tailed = build(corpus, m5_alternate_genome, renderer=RENDERER)
    plain_body = neutral.resolved["l"].frame.body_right
    tailed_body = tailed.resolved["l"].frame.body_right
    assert tailed_body > plain_body * 2.0
    # and the tail actually uses the room: ink reaches the body's right edge
    xs = [p[0] for contour in tailed.outlines["l"] for cubic in contour for p in cubic]
    assert max(xs) == pytest.approx(tailed_body, abs=2.0)


#: y/straight_tail's authored ``tail.end.h`` as it stood before the row
#: retired: the retired row and the reference that read it, kept HERE rather
#: than in the corpus so the test can still build the description it is
#: supposed to falsify.
_PRE_BATCH20_Y = (
    "  y_straight_tail_cut:\n"
    # The row is retired, and FACT3-RETIREMENT §7.3 retired the KIND it was
    # written in, so the resurrection takes the one surviving kind an authored
    # number can honestly wear.  `control` is the apt one: the row was never a
    # measurement at all -- it
    # restated a DERIVATION, which `along(up)` now performs -- and the value
    # is untouched, which is all the falsification sees.
    "    kind: control\n"
    "    value: 0.325\n"
    "    aims_at: y_tail_terminal_tip_over_ink_width\n"
    "    reason: \"a fixture control: an authored h no expression over "
    "population rows produces\"\n")


def _corpus_copy(tmp_path, *edits):
    """A scratch copy of the shipped corpus with one or more strings changed."""
    import shutil

    root = tmp_path / "corpus"
    shutil.copytree(corpus_root(), root)
    for relative, old, new in edits:
        path = root / relative
        if relative == "observed.yaml" and not path.is_file():
            # BOUNDARIES §2.3: the ledger left the corpus, so the copytree
            # above no longer brings it.  Doctoring one takes the sandbox's
            # own copy, which ledger_path() then prefers (§2.2's swap seam).
            shutil.copy(ledger_path(), path)
        text = path.read_text()
        assert old in text, f"{old!r} not found in {relative}"
        path.write_text(text.replace(old, new, 1))
    return root


def _leg_points(corpus, genome):
    glyph = build(corpus, genome, renderer=RENDERER).resolved["y"]
    return glyph, [cubic_point(cubic, step / 8.0)
                   for segment in glyph.segments if segment.parent_edge == "up"
                   for cubic in segment.centerline for step in range(9)]


def _worst_deviation(points) -> float:
    (x0, y0), (x1, y1) = points[0], points[-1]
    length = math.hypot(x1 - x0, y1 - y0)
    return max(abs((x1 - x0) * (y - y0) - (y1 - y0) * (x - x0)) / length
               for x, y in points)


#: The one carrier move the test makes, said once: `ne` walks in to the centre
#: line, which swings the leg's carrier from the diagonal to the vertical.
#: Written with frame TOKENS, so the perturbed corpus still carries no
#: magnitude and still passes the F10 gate that `validate` runs (a fixture that
#: had to break another rule to test this one would prove less than it looks).
_MOVE_NE = ("lowercase/y.yaml",
            "      ne:       {at: {h: right, v: top}}\n"
            "      crotch:   {junction: tee",
            "      ne:       {at: {h: centre, v: top}}\n"
            "      crotch:   {junction: tee")


def test_the_straight_tail_y_follows_its_own_carrier(corpus, m5_alternate_genome,
                                                        tmp_path):
    """The structural claim, made falsifiable again.

    The predecessor of this test resolved y/straight_tail and asserted the
    leg's centreline points were collinear.  Under the authored form that could
    fail: ``tail.end.h`` was a written 0.325 and a bad edit made the leg bend.
    Under ``along(up)`` it CANNOT fail -- the point is constructed on the
    carrier, so collinearity is true by construction and the assertion asserts
    the constructor rather than the description.  *A claim that cannot fail is
    not a claim*, which is this project's own headline, and it applies to a
    structural claim exactly as it does to a measured one.

    So the claim is restated as the thing the construct actually buys: MOVE A
    CARRIER POINT AND THE TERMINAL FOLLOWS.  `ne` walks in to the centre line;
    the carrier swings from the diagonal to the vertical; and the tail terminal
    lands on the new carrier rather than where the old number said.  The third
    part is what makes it a falsification rather than a demonstration: the SAME
    perturbation, applied to the pre-retirement description (the retired
    row and the reference that read it, restored in the copy), leaves the
    terminal behind and bends the leg -- which is the drift `along()` abolishes,
    measured.
    """
    alternate = corpus.characters["y"].alternates["straight_tail"]
    assert sorted(alternate.edges) == ["down", "up"]
    leg = alternate.edges["up"]
    assert leg.form == "line"
    assert [t.node for t in leg.through] == ["crotch"]
    assert (leg.from_node, leg.to_node) == ("tail.end", "ne")
    assert alternate.nodes["tail.end"].at_h.source == "along(up)"

    # (1) as shipped: the terminal is the leg continued, and the numbers are
    #     the ones the retired row carried -- 0.325 of the width.
    #     Both coordinates are FRACTIONS OF THE FRAME and the frame is the
    #     population's -- y's body follows `widths.a@width`, its depth
    #     `metrics.descender` -- so whatever the frame is, 0.325 of the width
    #     is 0.325 of the width.  The claim this line makes is the
    #     derivation, not the number: (2) below is what tests it.
    glyph, points = _leg_points(corpus, m5_alternate_genome)
    placed = {node.id: node.position for node in glyph.junctions}
    placed.update({node.id: node.position for node in glyph.terminals})
    assert placed["tail.end"] == pytest.approx((153.92, -181.3), abs=1e-9)
    assert _worst_deviation(points) < 0.1 * glyph.style.stem_width

    # (2) move a carrier point: the derivation follows it, exactly.
    #     `ne`'s moved h is the frame's own centre, so the h halves follow
    #     y's width and v follows the x-height (518) and the descender (-207)
    #     exactly as (1) above -- the same derivation, still exact, just off a
    #     moved carrier point instead of the shipped one.
    moved = load_corpus(_corpus_copy(tmp_path / "moved", _MOVE_NE))
    glyph, points = _leg_points(moved, m5_alternate_genome)
    placed = {node.id: node.position for node in glyph.junctions}
    placed.update({node.id: node.position for node in glyph.terminals})
    assert placed["crotch"] == pytest.approx((236.8, 0.0), abs=1e-9)
    assert placed["ne"] == pytest.approx((236.8, 518.0), abs=1e-9)
    assert placed["tail.end"] == pytest.approx((236.8, -181.3), abs=1e-9)
    assert _worst_deviation(points) < 0.1 * glyph.style.stem_width

    # (3) the same move on the OLD description.  The terminal does NOT follow
    #     -- 0.325 is a number, and a number does not know the leg moved -- and
    #     the leg the description says is one straight line is not one: the
    #     crotch ends up 0.129 of the span off it, six times the validator's
    #     own tolerance.  Under `along(up)` there is nothing left to detect,
    #     which is the whole warrant for the construct: Rule Zero says a
    #     placement the declared structure determines must be written by
    #     REFERENCE, so drift is impossible rather than detectable.
    old = load_corpus(_corpus_copy(
        tmp_path / "old", _MOVE_NE,
        ("observed.yaml", "  y_tail_terminal_tip_over_ink_width:",
         _PRE_BATCH20_Y + "  y_tail_terminal_tip_over_ink_width:"),
        ("lowercase/y.yaml", "at: {h: 'along(up)', v: axis(dof(tail_terminal_depth))}",
         "at: {h: axis(control(y_straight_tail_cut)), v: axis(dof(tail_terminal_depth))}")))
    assert old.characters["y"].alternates["straight_tail"].nodes["tail.end"].at_h.number \
        == pytest.approx(0.325)
    with pytest.raises(ValidationError) as caught:
        build(old, m5_alternate_genome, renderer=RENDERER)
    drift = [d for d in caught.value.diagnostics
             if d.code == "non-collinear-through"]
    assert drift and drift[0].where == "y/straight_tail/edges/up/through[0]"
    # ...and the shipped description, given the same move, raises nothing.
    assert [d for d in validate(moved, m5_alternate_genome)
            if d.severity == "error"] == []


# ---------------------------------------------------------------------------
# §f2 — style-swap coherence
# ---------------------------------------------------------------------------

def _skeleton(corpus, genome):
    """Monoline-side truth: §f2 measures springs and entry angles here."""
    return dict(resolve_with_diagnostics(corpus, genome, genome.seed).glyphs)


@pytest.fixture(scope="session")
def skeletons(corpus, genomes):
    return {name: _skeleton(corpus, genome)
            for name, genome in genomes.items()
            if name in ("neutral-grotesque", "humanist")}


def _arch_departure_deg(glyph) -> float:
    """Angle between the arch's departure and the stem it leaves, in degrees."""
    arch = [s for s in glyph.segments if s.role == "shoulder"]
    first = min(arch, key=lambda s: math.hypot(*s.centerline[0][0]))
    (x0, y0), (x1, y1) = first.centerline[0][0], first.centerline[0][1]
    direction = math.degrees(math.atan2(y1 - y0, x1 - x0))
    return abs(90.0 - abs(direction))


def _ink_probe(contours):
    """`(x, y) -> is there ink here` for one glyph's cleaned outlines."""
    xs = [p[0] for contour in contours for cubic in contour for p in cubic]
    ys = [p[1] for contour in contours for cubic in contour for p in cubic]
    x0, y0 = min(xs) - 40.0, min(ys) - 40.0
    width, height = int(max(xs) - x0 + 40), int(max(ys) - y0 + 40)
    coverage = rasterize_contours(contours, width=width, height=height,
                                  tx=-x0, ty=-y0)

    def inked(x: float, y: float) -> bool:
        column = int(round(x - x0))
        row = height - 1 - int(round(y - y0))
        if not (0 <= column < width and 0 <= row < height):
            return False
        return bool(coverage[row, column] > 0.5)

    return inked


def _ink_throat(contours, chord, x_height: float) -> float | None:
    """White gap along a counter's mouth chord, in x-heights (refdata §4).

    The chord runs terminal -> throat point, both of which are *centerline*
    positions and therefore inside ink; walking in from each end until the ink
    stops cannot escape the glyph, which the midpoint-outward form could.
    """
    (ax, ay), (bx, by) = chord
    length = math.hypot(bx - ax, by - ay)
    ux, uy = (bx - ax) / length, (by - ay) / length
    inked = _ink_probe(contours)

    def exit_distance(px, py, sx, sy):
        travelled = 0.0
        while travelled <= length:
            if not inked(px + sx * travelled, py + sy * travelled):
                return travelled
            travelled += 0.25
        return None

    near = exit_distance(ax, ay, ux, uy)
    far = exit_distance(bx, by, -ux, -uy)
    if near is None or far is None:
        return None
    return (length - near - far) / x_height


def _apex_thickness(contours, glyph) -> int:
    """Vertical ink run through the arch crown, in font units."""
    points = [cubic_point(cubic, step / 40.0)
              for segment in glyph.segments if segment.role == "shoulder"
              for cubic in segment.centerline for step in range(41)]
    crown = max(points, key=lambda p: p[1])
    xs = [p[0] for contour in contours for cubic in contour for p in cubic]
    ys = [p[1] for contour in contours for cubic in contour for p in cubic]
    x0, y0 = min(xs) - 40.0, min(ys) - 40.0
    width, height = int(max(xs) - x0 + 40), int(max(ys) - y0 + 40)
    coverage = rasterize_contours(contours, width=width, height=height,
                                  tx=-x0, ty=-y0)
    column = coverage[:, int(round(crown[0] - x0))] > 0.5
    row = height - 1 - int(round(crown[1] - y0))
    run, index = 0, row
    while 0 <= index < height and column[index]:
        run += 1
        index -= 1
    index = row + 1
    while 0 <= index < height and column[index]:
        run += 1
        index += 1
    return run


def _cut_plane_deg(contours, terminal, stem: float):
    """Orientation (mod 180) of the straight outline face at a cut terminal."""
    best = None
    for contour in contours:
        for (x0, y0), (x1, y1), _, (x3, y3) in contour:
            length = math.hypot(x3 - x0, y3 - y0)
            if not 0.6 * stem <= length <= 2.2 * stem:
                continue
            bow = abs((x1 - x0) * (y3 - y0) - (y1 - y0) * (x3 - x0)) / max(length, 1e-9)
            if bow > 1.5:                      # not a straight face
                continue
            midpoint = ((x0 + x3) / 2.0, (y0 + y3) / 2.0)
            distance = math.hypot(midpoint[0] - terminal.position[0],
                                  midpoint[1] - terminal.position[1])
            if best is None or distance < best[0]:
                best = (distance, math.degrees(math.atan2(y3 - y0, x3 - x0)) % 180.0)
    return None if best is None else best[1]


def test_f2_building_both_genomes_does_not_touch_the_corpus(corpus, genomes):
    """The corpus is input, not state: its hash is the same before and after."""
    before = _corpus_hash()
    for name in ("neutral-grotesque", "humanist"):
        build(corpus, genomes[name], renderer=RENDERER)
    assert _corpus_hash() == before


def test_f2_the_spring_is_where_each_genome_puts_it(skeletons):
    """One `$shoulder.spring`, two designs, and u reads `1 - spring` (B4)."""
    for name, glyphs in skeletons.items():
        spring = float(glyphs["n"].style.params["shoulder"]["spring"])
        for letter, expected in (("n", spring), ("h", spring), ("m", spring),
                                 ("u", 1.0 - spring)):
            glyph = glyphs[letter]
            node = next(j for j in glyph.junctions if j.id == "spring")
            got = node.position[1] / glyph.frame.x_height
            assert got == pytest.approx(expected, abs=0.03), f"{name}/{letter}"


def test_f2_the_arch_departs_at_the_genomes_entry_angle(skeletons):
    """Skeleton departure angle at the branch = `$shoulder.entry_angle` +/- 3."""
    for name, glyphs in skeletons.items():
        expected = float(glyphs["n"].style.params["shoulder"]["entry_angle"])
        for letter in ("n", "h", "m", "u"):
            got = _arch_departure_deg(glyphs[letter])
            assert got == pytest.approx(expected, abs=3.0), \
                f"{name}/{letter}: {got:.1f} deg vs {expected} deg"


def test_f2_the_arch_apex_carries_the_genomes_taper(builds):
    """Arch apex ink = `$shoulder.taper` x stem, +/- 6% (§f2)."""
    for name in ("neutral-grotesque", "humanist"):
        result = builds[name]
        glyph = result.resolved["n"]
        taper = float(glyph.style.params["shoulder"]["taper"])
        got = _apex_thickness(result.outlines["n"], glyph) / glyph.style.stem_width
        assert got == pytest.approx(taper, rel=0.06), f"{name}: {got:.3f}"


def test_f2_terminal_cut_planes_follow_each_genomes_reference(builds):
    """s's terminals: vertical under the grotesque's `auto`, oblique under the
    humanist's `perpendicular` + 14 degrees.  +/- 4 degrees (§f2)."""
    for name in ("neutral-grotesque", "humanist"):
        result = builds[name]
        glyph = result.resolved["s"]
        for terminal in glyph.terminals:
            got = _cut_plane_deg(result.outlines["s"], terminal,
                                 glyph.style.stem_width)
            assert got is not None, f"{name}: no cut face found"
            if terminal.shear_reference == "vertical":
                expected = 90.0 + terminal.shear_angle_deg
            elif terminal.shear_reference == "horizontal":
                expected = terminal.shear_angle_deg
            else:                              # perpendicular to the stroke
                expected = terminal.direction_deg + 90.0 + terminal.shear_angle_deg
            difference = abs(got - expected % 180.0)
            difference = min(difference, 180.0 - difference)
            assert difference <= 4.0, \
                f"{name}/{terminal.id}: plane {got:.1f} vs {expected % 180.0:.1f}"


#: The one unclamped aperture whose ratio sat OUTSIDE the +/-10% band, once
#: pinned at its measured value instead of inside a widened one.
#:
#: **THE EXCEPTION IS GONE**, and the note is kept as the record of why it
#: existed.  ``docs/research/FACT3-RETIREMENT.md`` §7.1 puts six's mouth at
#: the 72-face population's 0.8172, and the mouth chord that opens off it read
#: 1.3766 against a band whose ceiling is 1.375.  The whole family already sat
#: at the top of that band (a 1.3374, nine 1.3506), so what the miss recorded
#: was the band's own headroom and not six: the mouth was visually where it
#: was, and no diagnostic, hash or other gate moved with it.  `six` sits in
#: this genome's `cap_medium`, stated at 0.453 -- the humanist class's own
#: mean for E and F, raised to the narrowest box the class's nine digits fit
#: in -- and six's mouth chord narrows with its body to **1.1476**, inside the
#: +-10% band (1.125-1.375) that every other unclamped aperture is judged by.
#: So there is no entry here, and six is covered by the general rule, which is
#: strictly the stronger claim.
_OPENNESS_MEASURED: dict[str, float] = {}


def test_f2_openness_scales_the_ink_throats_it_is_allowed_to_move(corpus, genomes):
    """`$aperture.openness` x1.25 widens every UNCLAMPED aperture's ink throat
    by 1.25 +/- 10%, and moves the clamped ones part of the way at most.

    The lever is isolated (module docstring, correction 2): the humanist genome
    against itself with the dial pulled to 1.25.  The genome itself ships at
    the identity: until 2026-11-23 it held an unmeasured 1.25 on top of its
    class's own aperture placements, which already carry the class's
    openness, and this test pulled it back to 1.0 instead.  The comparison is
    the same pair of builds the other way round; 1.25 here is the lever's
    test input, not a style value.
    """
    control = genomes["humanist"]
    assert float(control.roles["aperture"]["openness"]) == 1.0
    openness = 1.25
    roles = {role: dict(entries) for role, entries in control.roles.items()}
    roles["aperture"]["openness"] = openness
    humanist = dataclasses.replace(control, roles=roles)

    measured, chords, clamped = {}, {}, set()
    for tag, genome in (("open", humanist), ("control", control)):
        result = build(corpus, genome, renderer=RENDERER)
        if tag == "open":
            clamped = {d.where for d in result.warnings
                       if d.code == "aperture-clamp"}
        for name, glyph in result.resolved.items():
            for counter in glyph.counters:
                if counter.type != "aperture" or counter.opening_chord is None:
                    continue
                measured[(tag, f"{name}/{counter.id}")] = _ink_throat(
                    result.outlines[name], counter.opening_chord, glyph.frame.x_height)
                chords[(tag, f"{name}/{counter.id}")] = math.dist(
                    *counter.opening_chord)

    keys = sorted({key for _, key in measured})
    free = [key for key in keys if key not in clamped]
    assert free, "every aperture clamped — the test would be vacuous"
    for key in keys:
        control_throat = measured[("control", key)]
        open_throat = measured[("open", key)]
        assert control_throat and open_throat, key
        ratio = open_throat / control_throat
        if key in clamped:
            # "warning + best effort" (§5.1.4): a clamped aperture may move
            # PART of the way, never back -- but it must not reach the
            # target, or the clamp warning would be false.  The warning is
            # about the CENTRELINE throat the solver works in (the mouth
            # chord, terminal to throat point), and that is what is held
            # below the target here: s 1.16 and 1.18, S and $ upper 1.22 and
            # 1.21, nine and six 1.00.  The ink throat follows it only
            # roughly (the $'s upper reads 1.28 in ink at 1.21 on its
            # centreline), so the ink is held only to not closing.
            assert ratio >= 0.98, f"{key} is clamped but closed to {ratio:.3f}"
            centreline = chords[("open", key)] / chords[("control", key)]
            assert centreline < openness * 0.99, \
                f"{key} is clamped but its centreline throat moved by " \
                f"{centreline:.3f}"
        elif key in _OPENNESS_MEASURED:
            assert ratio == pytest.approx(_OPENNESS_MEASURED[key], abs=0.005), \
                f"{key}: ink throat ratio {ratio:.3f}"
        else:
            assert ratio == pytest.approx(openness, rel=0.10), \
                f"{key}: ink throat ratio {ratio:.3f} vs openness {openness}"


def test_f2_every_section_9_observable_moves_the_humanist_way(skeletons, builds,
                                                              genomes):
    """The whole point of §f2: all four §9 observables move TOGETHER.

    Any one of them moving the wrong way falsifies role-attachment, so this is
    written as four measured comparisons and not as a genome diff.
    """
    neutral_skeleton = skeletons["neutral-grotesque"]
    humanist_skeleton = skeletons["humanist"]
    # 1. the arch rises in a ROUNDER quadrant.  The population's humanist
    # arch springs from a slightly HIGHER centre than the grotesque's (0.609
    # against 0.566, `n_arch_spring_over_x_height`, 2026-09-28) -- the hand
    # values (0.6 against 0.72) had claimed the reverse -- and rises in a
    # quadrant of lower exponent (1.71 against 1.86, `n_arch_spring_exponent`):
    # what the eye reads as the humanist's more open shoulder is the rounder
    # quadrant, not a lower springing.  Both dials read their rows directly.
    neutral_spring = next(j for j in neutral_skeleton["n"].junctions if j.id == "spring")
    humanist_spring = next(j for j in humanist_skeleton["n"].junctions if j.id == "spring")
    assert (humanist_spring.position[1] / humanist_skeleton["n"].frame.x_height
            > neutral_spring.position[1] / neutral_skeleton["n"].frame.x_height)
    assert (float(humanist_skeleton["n"].style.params["shoulder"]["squareness"])
            < float(neutral_skeleton["n"].style.params["shoulder"]["squareness"]) < 0.0)
    # 2. and it leaves the stem along it, on both classes.  The entry angle
    # was solved against the ridge a fifth across on 2026-09-27 (51 and 25
    # degrees) and the solve straightened the springing run into a diagonal
    # with the crown's turn in one spike, and made the cap U a V; the
    # population's arch fits a superellipse quadrant whose tangent on the
    # stem's axis is the stem's (2026-09-28), so both dials read zero with
    # the ridge row as their check, and the departure is the quadrant's.
    for name in ("neutral-grotesque", "humanist"):
        lines = (genome_root() / f"{name}.yaml").read_text().splitlines()
        line = next(l for l in lines if l.strip().startswith("entry_angle:"))
        assert "row n_arch_ridge_at_fifth_over_x_height" in line, (name, line)
        assert line.split()[1] == "0", (name, line)
        for dial, row in (("spring:", "n_arch_spring_over_x_height"),
                          ("squareness:", "n_arch_spring_exponent"),
                          ("descent:", "n_arch_ridge_at_far_fifth_over_x_height")):
            shoulder = lines[next(i for i, l in enumerate(lines)
                                  if l.strip() == "shoulder:" and i > 0):]
            line = next(l for l in shoulder if l.strip().startswith(dial))
            assert row in line, (name, line)
    assert _arch_departure_deg(humanist_skeleton["n"]) == pytest.approx(
        _arch_departure_deg(neutral_skeleton["n"]), abs=3.0)
    # 3. the arch apex carries more modulation
    ratios = {}
    for name in ("neutral-grotesque", "humanist"):
        glyph = builds[name].resolved["n"]
        ratios[name] = _apex_thickness(builds[name].outlines["n"], glyph) \
            / glyph.style.stem_width
    assert ratios["humanist"] < ratios["neutral-grotesque"]
    # 4. the terminals are cut oblique instead of cardinal
    neutral_terminal = builds["neutral-grotesque"].resolved["s"].terminals[0]
    humanist_terminal = builds["humanist"].resolved["s"].terminals[0]
    assert neutral_terminal.shear_angle_deg == 0.0
    assert humanist_terminal.shear_angle_deg >= 10.0
    # 5. and the apertures are more open, measured on the built ink rather
    # than read off a dial: the population's humanist class opens a and e
    # wider than its grotesque class (`a_aperture_floor_over_x_height` 0.778
    # against 0.725, `e_aperture_over_x_height` 0.265 against 0.176), and
    # both genomes now place their mouths at their class's own means with
    # `$aperture.openness` at the identity
    for key in ("a/aperture", "e/aperture"):
        name, counter_id = key.split("/")
        throats = {}
        for genome in ("neutral-grotesque", "humanist"):
            glyph = builds[genome].resolved[name]
            counter = next(c for c in glyph.counters if c.id == counter_id)
            throats[genome] = _ink_throat(builds[genome].outlines[name],
                                          counter.opening_chord, glyph.frame.x_height)
        assert throats["humanist"] > throats["neutral-grotesque"], (key, throats)


# ---------------------------------------------------------------------------
# the digit variants
# ---------------------------------------------------------------------------
#
# The forms four/open, four/pronged and seven/crossed.  Six
# falsifications (a)-(f) are below, plus the three structural consequences the
# forms exist for: an open four encloses nothing, a pronged four's left limb
# is plumb, and a crossed seven carries more ink across its middle.
#
# The fixture genomes are INLINE (`dataclasses.replace`), not new YAML files.
# §f3's byte comparison is only meaningful when two builds differ in
# `alternates:` and in nothing else, and a hand-written sibling genome does
# not stay in sync by itself -- which is exactly what
# `test_f3_the_alternate_genomes_differ_from_neutral_only_in_alternates` exists
# to catch.  An inline replace cannot drift.

#: tag -> (letter, the alternate it selects).
B18_SELECTION = {"open_top": ("four", "open"),
                 "pronged": ("four", "pronged"),
                 "crossed": ("seven", "crossed")}


#: The two PARKED alternates -- `disabled: true`, because no face of the
#: reference population draws the form.
B18_PARKED = {"pronged", "crossed"}
#: and the three seed rows only they read, which left the `unmeasured` column
#: with them.
B18_PARKED_ROWS = ("four_prong_top_over_cap_height", "seven_crossbar_height",
                   "seven_crossbar_reach")


def _without_the_parking(corpus):
    """*corpus* as it would stand if a population drew these forms.

    The flag is about SHIPPING, not about drawing: the two descriptions are
    complete and must keep drawing the forms they describe, so the geometry
    below is read against a tree in which nothing is parked -- which is what
    a population with faces that draw a pronged four or a crossed seven would
    hand back.  In that tree the three seeds are measured
    rather than guessed, so they leave the ledger the way every closed seed
    leaves it; dropping them here is what keeps §8's committed ceiling (15,
    which counts no parked row) the right number to check against.  What the
    flag itself does is asserted by
    :func:`test_a_genome_may_not_select_a_parked_alternate`.
    """
    letters = dict(corpus.characters)
    for name in ("four", "seven"):
        letter = letters[name]
        letters[name] = dataclasses.replace(letter, alternates={
            alternate_name: dataclasses.replace(alternate, disabled=False,
                                                disabled_reason=None)
            for alternate_name, alternate in letter.alternates.items()})
    ledger = corpus.observations
    kept = {key: row for key, row in ledger.rows.items()
            if key not in B18_PARKED_ROWS}
    measured = type(ledger)(kept, ledger.source)
    measured.consumers = {key: list(sites) for key, sites
                          in ledger.consumers.items() if key in kept}
    return dataclasses.replace(corpus, characters=letters, observations=measured)


@pytest.fixture(scope="session")
def b18_corpus(corpus):
    return _without_the_parking(corpus)


@pytest.fixture(scope="session")
def b18_builds(b18_corpus, genomes):
    """One build per new tag, plus the untagged baseline they are read against."""
    out = {}
    for label, tags in (("plain", ()), ("open_top", ("open_top",)),
                        ("pronged", ("pronged",)), ("crossed", ("crossed",))):
        genome = dataclasses.replace(genomes["neutral-grotesque"],
                                     name=f"b18-{label}", alternates=tags)
        out[label] = build(b18_corpus, genome, renderer=RENDERER,
                           seed=genome.seed)
    return out


@pytest.fixture(scope="session")
def b18_fonts(b18_builds, tmp_path_factory):
    directory = tmp_path_factory.mktemp("b18")
    out = {}
    for label, result in b18_builds.items():
        path = directory / f"{label}.otf"
        save(result.font, path)
        out[label] = TTFont(path)
    return out


def _row_ink_fractions(outlines, height_px: int = 400):
    """Per-row ink width as a fraction of the glyph's own ink width.

    Row 0 is the visual top, exactly as `tools/measure_digit_variants.py`
    reads its rasters -- this is that probe's measurement, applied to our own
    drawing instead of to a reference face.
    """
    points = [p for contour in outlines for cubic in contour for p in cubic]
    x0, x1 = min(p[0] for p in points), max(p[0] for p in points)
    y0, y1 = min(p[1] for p in points), max(p[1] for p in points)
    scale = (height_px - 2) / (y1 - y0)
    width = max(8, int((x1 - x0) * scale) + 2)
    coverage = rasterize_contours(outlines, width=width, height=height_px,
                                  sx=scale, sy=scale,
                                  tx=1 - x0 * scale, ty=1 - y0 * scale)
    mask = coverage > 0.5
    return [float(row.sum()) / width for row in mask]


def _ink_at_height(outlines, height_frac: float, height_px: int = 400) -> float:
    rows = _row_ink_fractions(outlines, height_px)
    return rows[int((1.0 - height_frac) * (len(rows) - 1))]


@pytest.mark.parametrize("tag", sorted(B18_SELECTION))
def test_each_new_tag_selects_exactly_its_own_alternate(corpus, genomes, tag):
    """§14.4 selection, and the letter's `default:` everywhere else.

    Also the (a)-half nobody would think to check: asserting a tag must not
    make any OTHER letter ambiguous, which a tag reused by accident would.
    """
    letter, alternate = B18_SELECTION[tag]
    genome = dataclasses.replace(genomes["neutral-grotesque"],
                                 name="b18", alternates=(tag,))
    # Selection is tag arithmetic and is unchanged by the parking: a parked
    # alternate is still the one its tag names.  Validation then refuses the
    # pair, so the un-parked corpus is what the "no errors" half of this test
    # is read against.
    assert [d for d in validate(_without_the_parking(corpus), genome)
            if d.severity == "error"] == []
    chosen = effective_alternates(corpus, genome)
    assert chosen[letter] == alternate
    for name, other in sorted(corpus.characters.items()):
        if name != letter:
            assert chosen[name] == other.default, name


@pytest.mark.parametrize("tag", sorted(B18_PARKED))
def test_a_genome_may_not_select_a_parked_alternate(corpus, genomes, tag):
    """The `disabled: true` flag, enforced.

    The three forms no face in the population draws are marked disabled, and
    *no genome may select them*.  A
    genome whose tags reach one is an error naming the flag -- and, because
    `validate_or_raise` is on every build, resolve and eval path, it is an
    error the pipeline raises rather than a warning it prints.
    """
    letter, alternate = B18_SELECTION[tag]
    genome = dataclasses.replace(genomes["neutral-grotesque"],
                                 name="b18-parked", alternates=(tag,))
    errors = [d for d in validate(corpus, genome) if d.severity == "error"]
    assert [d.code for d in errors] == ["disabled-alternate"]
    assert f"{letter}/{alternate}" in errors[0].message
    assert "disabled: true" in errors[0].message
    # and the reason travels with it, so the refusal explains itself
    assert corpus.characters[letter].alternates[alternate].disabled_reason
    assert (corpus.characters[letter].alternates[alternate].disabled_reason.split()[0]
            in errors[0].message)
    with pytest.raises(Exception):
        build(corpus, genome, renderer=RENDERER, seed=genome.seed)


def test_no_shipped_genome_selects_a_parked_alternate(corpus):
    """The argument asserted, rather than asserted in prose."""
    import phene_type.api as _api

    for name in _api.shipped_genomes():
        genome = _api.load_genome(name)
        chosen = effective_alternates(corpus, genome)
        for letter, alternate in sorted(chosen.items()):
            form = corpus.characters[letter].alternates.get(alternate)
            if form is None:           # a metrics-only glyph has no alternates
                continue
            assert not form.disabled, \
                f"{name} selects the parked {letter}/{alternate}"


@pytest.mark.parametrize("tag", sorted(B18_SELECTION))
def test_a_new_tag_moves_exactly_one_glyph(b18_fonts, tag):
    """(a) and (d): the tag changes its own letter's rendering, and only its own.

    Charstrings AND advances, exactly as the other toggles are checked.
    """
    letter = B18_SELECTION[tag][0]
    base_cs, base_mx = _charstrings(b18_fonts["plain"]), _hmtx(b18_fonts["plain"])
    other_cs, other_mx = _charstrings(b18_fonts[tag]), _hmtx(b18_fonts[tag])
    assert set(base_cs) == set(other_cs)
    assert sorted(n for n in base_cs if base_cs[n] != other_cs[n]) == [letter]
    assert sorted(n for n in base_mx if base_mx[n] != other_mx[n]) == [letter]
    assert base_cs[letter] != other_cs[letter]


def test_the_open_four_has_no_closed_counter_and_plain_keeps_its_eye(
        corpus, b18_builds):
    """(b), asserted three ways: the description, identity.yaml, and the ink.

    The eye's ABSENCE is the whole alternate -- DIGIT-VARIANTS §2 calls it
    structural and demands it be asserted -- so it is not enough that the
    counters block is empty; the rendered outline must enclose nothing.
    """
    alternates = corpus.characters["four"].alternates
    assert [c.type for c in alternates["plain"].counters.values()] == ["closed"]
    assert "counter" in alternates["plain"].counters
    assert alternates["open"].counters == {}
    assert alternates["pronged"].counters == {}
    assert corpus.identity["four"]["plain"].closed == 1
    assert corpus.identity["four"]["open"].closed == 0
    assert corpus.identity["four"]["pronged"].closed == 0

    assert hygiene.count_enclosed_regions(
        b18_builds["plain"].outlines["four"], height_px=512) == 1
    for label in ("open_top", "pronged"):
        assert hygiene.count_enclosed_regions(
            b18_builds[label].outlines["four"], height_px=512) == 0, label


@pytest.mark.parametrize("tag,alternate", [("open_top", "open"),
                                         ("pronged", "pronged"),
                                         ("crossed", "crossed")])
def test_the_new_alternates_render_and_pass_f0(corpus, b18_builds, tag, alternate):
    """§f0 for all three: counters, terminals and roles against identity.yaml."""
    letter = B18_SELECTION[tag][0]
    row = corpus.identity[letter][alternate]
    result = b18_builds[tag]
    glyph = result.resolved[letter]
    kinds = [counter.type for counter in glyph.counters]
    assert kinds.count("closed") == row.closed
    assert kinds.count("open") == row.open
    assert kinds.count("aperture") == row.aperture
    assert hygiene.count_enclosed_regions(result.outlines[letter],
                                          height_px=512) == row.closed
    assert len(glyph.terminals) == row.terminals
    edges = corpus.characters[letter].alternates[alternate].edges
    assert sorted(edge.role for edge in edges.values()) == sorted(row.roles)


def test_the_pronged_fours_left_limb_is_plumb(b18_builds):
    """The pronged form's defining fact: the diagonal is no longer diagonal.

    Measured on the resolved centreline, not on the declaration -- an
    `angle: vertical` that the solver did not honour would still read as
    plumb in the YAML.
    """
    open_four = b18_builds["open_top"].resolved["four"]
    pronged = b18_builds["pronged"].resolved["four"]

    def limb_run(glyph):
        segments = [s for s in glyph.segments if s.parent_edge == "diagonal"]
        assert segments, "no diag segment"
        points = [p for s in segments for cubic in s.centerline for p in cubic]
        return min(p[0] for p in points), max(p[0] for p in points)

    lo, hi = limb_run(pronged)
    assert hi - lo < 1.0, f"the prong drifts {hi - lo:.3f} units off plumb"
    # and the open four's limb, drawn from the same file, is emphatically not
    # plumb -- so the assertion above is measuring something.
    olo, ohi = limb_run(open_four)
    assert ohi - olo > 50.0


def test_the_crossed_seven_carries_more_ink_across_its_middle(b18_builds):
    """(d): the crossbar detector's own measurement, run on our own drawing.

    `seven_crossbar_height`'s seed is 0.45, and the probe reads the widest run
    over 0.40-0.55 against the mean of the runs at 0.25 and 0.65 -- the same
    ratio that came back 1.095 at worst over 68 measured faces, i.e. no face
    draws a bar.  Ours must read like a bar.
    """
    plain = b18_builds["plain"].outlines["seven"]
    crossed = b18_builds["crossed"].outlines["seven"]

    def ratio(outlines):
        mid = max(_ink_at_height(outlines, v) for v in (0.40, 0.45, 0.50, 0.55))
        ref = (_ink_at_height(outlines, 0.65) + _ink_at_height(outlines, 0.25)) / 2
        return mid / ref

    assert ratio(plain) < 1.20
    assert ratio(crossed) > 2.0
    assert _ink_at_height(crossed, 0.45) > _ink_at_height(plain, 0.45) * 2.0


def test_a_free_top_delta_moves_the_open_four_and_nothing_under_plain(
        corpus, genomes):
    """(c): the DOF is real, and it is inert where nothing declares it.

    `stem_free_top` is declared only by four's two new alternates, so a genome
    that sets it while asserting no tag must produce a byte-identical font --
    which is the honest reading of "no shipped genome selects any new tag".
    The delta is inside the cited row's observed envelope [0.573, 0.853], so
    no `beyond-observed(...)` marker is owed (§13.1).
    """
    from phene_type.model.description import TunableSetting

    neutral = genomes["neutral-grotesque"]
    # The house's OWN deltas ride along: every shipped genome sets four
    # dot-family tunables, and replacing the whole mapping rather than
    # extending it would have compared a house build against a
    # population-neutral one and called the difference `stem_free_top`.
    setting = dict(neutral.tunables)
    setting["stem_free_top"] = TunableSetting(delta=0.10, source="+0.10")

    plain = build(corpus, dataclasses.replace(neutral, name="b18-p", alternates=()),
                  renderer=RENDERER, seed=neutral.seed)
    plain_tuned = build(
        corpus, dataclasses.replace(neutral, name="b18-pt", alternates=(),
                                    tunables=setting),
        renderer=RENDERER, seed=neutral.seed)
    assert plain_tuned.outlines == plain.outlines

    opened = build(corpus, dataclasses.replace(neutral, name="b18-o",
                                               alternates=("open_top",)),
                   renderer=RENDERER, seed=neutral.seed)
    opened_tuned = build(
        corpus, dataclasses.replace(neutral, name="b18-ot",
                                    alternates=("open_top",), tunables=setting),
        renderer=RENDERER, seed=neutral.seed)
    assert opened_tuned.outlines["four"] != opened.outlines["four"]
    # and it moved the free top UP, which is what the DOF means
    assert max(p[1] for s in opened_tuned.resolved["four"].segments
               if s.parent_edge == "stem"
               for cubic in s.centerline for p in cubic) > \
        max(p[1] for s in opened.resolved["four"].segments
            if s.parent_edge == "stem"
            for cubic in s.centerline for p in cubic)
    # every other glyph is untouched by the delta
    assert {name for name in opened.outlines
            if opened.outlines[name] != opened_tuned.outlines[name]} == {"four"}


def test_no_shipped_genome_asserts_any_new_tag():
    """(e), at grep level AND at load level: the shipped five select nothing new."""
    new = set(B18_SELECTION)
    for path in sorted(genome_root().glob("*.yaml")):
        text = path.read_text(encoding="utf-8")
        for tag in new:
            assert tag not in text, f"{path.name} names {tag}"
        assert not new.intersection(load_genome(path).alternates), path.name


def test_the_gates_stay_at_zero_and_the_ledger_census_is_the_committed_one(
        corpus):
    """(f): validate / lint / evidence at 0 findings, and the census recorded."""
    from phene_type.schema.evidence_check import check_evidence
    from phene_type.schema.ledger_check import (UNMEASURED_BASELINE, check_ledger,
                                              ledger_census)
    from phene_type.schema.lint import lint

    assert [d for d in validate(corpus) if d.severity == "error"] == []
    assert lint(corpus).findings == ()
    assert [d for d in check_evidence(corpus) if d.severity == "error"] == []
    assert [d for d in check_evidence(corpus) if d.severity == "warning"] == []
    assert [d for d in check_ledger(corpus) if d.severity != "info"] == []

    census = ledger_census(corpus.observations, corpus)
    # A row leaves the ledger only by losing its last consumer -- F11's orphan
    # rule -- and a SEED that closes is RE-KEYED to the measure it
    # pre-registered rather than deleted, so closing seeds moves `seed` and
    # `neutral` and never moves `rows`.
    # `unmeasured` is the marks debt, and the way a seed leaves it is by being
    # measured.  A seed that was measured and refused ON SPREAD still closes
    # on the row that measured it: a FREE row need only STATE its quantity,
    # not ISOLATE it.  A genome-settable
    # coordinate on a reflected axis closes too, because `Tunable.reflected`
    # folds it at RESOLVE, where the delta exists, rather than needing
    # `2c - (neutral + delta)` at load.  What stands open stands for a stated
    # reason: `y_tail_terminal_depth` (FRAME).  `r_arm_height` (the
    # POPULATION GATE) left with its last consumer on 2026-12-02.
    # `nine_terminal_height` (a MALFORMED GLYPH on the serif drafts) and
    # `six_aperture_height` closed on 2026-11-23, on the rows that read where
    # each free stroke ends.
    #
    # A second exit: a seed only a `disabled: true` alternate reads is
    # PARKED -- the row and its provenance stay, the debt does not, because a
    # form no face in the population draws cannot be measured.  Three left
    # that way and `seed` did NOT move with them.
    #
    # A third takes rows off the column without measuring anything: a number
    # that was never a degree of freedom.  Six meeting positions -- each a
    # point on a ring -- were stated in two numbers apiece, and the spare four
    # went with the `near:` construct that carried them.  The six that remain
    # are seeds still: the junction-angle probe ran and its own control
    # refused every closure, so what fell there is the over-statement, not the
    # debt.
    assert census["unmeasured"] == UNMEASURED_BASELINE
    # and the census with no corpus in hand is the raw ledger count, because
    # the parking is a fact of the corpus and the ledger alone cannot see it
    assert ledger_census(corpus.observations)["unmeasured"] == census["seed"]
    # Every neutral here is MEASURED -- keyed to a population row -- which is
    # what makes a growth of the observation layer legitimate, and why the two
    # assertions above, the ones this test is really about, do not move with
    # it.  Each row takes the disposition its population verdict earns, so a
    # FREE row becomes a row-read neutral and a BANDED one a class-indexed
    # `norm`.
    # `sample` is not a kind at all, so there is no column left to assert --
    # which is the assertion.
    assert "sample" not in census
    # the class tables that are norm rows.  `R_bowl_right_reach` is the one
    # seed whose row came back BANDED, so §1.5's ladder gives it the
    # class-table disposition: one column per style class from the population
    # row's own per-class means, and no grand mean anywhere.


def test_the_three_new_rows_are_free_and_bound(corpus):
    """The evidence half: the cited rows exist, FREE, about four.

    A `tunable` is legal only against a FREE row (§2.9's gate), so this is
    what makes the two new DOFs admissible at all -- and the subject binding
    is what stops four citing a row measured on something else.
    """
    from phene_type.schema.evidence_check import load_wide

    wide = load_wide()
    for measure, subject in (("four_apex_h_over_ink_width", "four"),
                             ("four_apex_offset_over_ink_width", "four"),
                             ("four_stem_free_top_over_ink_height", "four")):
        row = wide.row(measure)
        assert row is not None, measure
        assert row["verdict"] == "FREE"
        assert row["corpus"] == "wide2"
        assert row["batch"] == "18"
        assert "SUBSET-POPULATION" in row["flags"]
        assert wide.subjects[measure] == (subject,)
    # the two the corpus cites carry ledger neutrals; the offset row is landed
    # for the record and cited by nothing, which is legal for a verdicts row
    # and would be an orphan only in the LEDGER.
    for key in ("four_apex_h_over_ink_width", "four_stem_free_top_over_ink_height"):
        assert corpus.observations.get(key).kind == "neutral"
    assert corpus.observations.get("four_apex_offset_over_ink_width") is None
    # the three unmeasured forms name probes that do NOT exist -- a display /
    # handwriting population is not the bound one, by design.
    for key in ("four_prong_top_over_cap_height", "seven_crossbar_height",
                "seven_crossbar_reach"):
        row = corpus.observations.get(key)
        assert row.kind == "seed" and row.settles
        assert wide.row(row.settles) is None, key


# ---------------------------------------------------------------------------
# The render-review fixes
#
# Four items: two landed (comma, y) and two are BLOCKED, each by something
# below the description layer.  The blocked pair is pinned here rather than
# left as prose: each pin FAILS the day its blocker is fixed, which is the
# signal to land the fix that is waiting on it.
# ---------------------------------------------------------------------------

def _ink_mask(outlines, *, box, px=192):
    """Boolean ink mask of ``outlines`` over the design-space box ``box``."""
    x0, y0, x1, y1 = box
    scale = px / max(x1 - x0, y1 - y0)
    width = max(1, int(round((x1 - x0) * scale)))
    height = max(1, int(round((y1 - y0) * scale)))
    coverage = rasterize_contours(outlines, width=width, height=height,
                                  sx=scale, sy=scale,
                                  tx=-x0 * scale, ty=-y0 * scale)
    return coverage > 0.5


def test_rf_the_commas_head_is_the_periods_dot(builds):
    """The complaint, as a raster: a head inconsistent with the period.

    The comma is now the period's two dot nodes plus a tail, so everything at
    or above the baseline must be the period's mark to within rasterization.
    The single-arc comma this replaced failed the same assertion badly -- its
    head was an ARC's end cap, reaching to v 131 against the dot's 95.
    """
    outlines = builds["neutral-grotesque"].outlines

    def box(name):
        # baseline up, both marks' width, from the mark's own ink left at or
        # above the baseline: the comma's head stands on its body's right
        # limit and the period's dot on its centre, so the two are compared
        # as shapes, each where it stands
        left = min(point[0] for contour in outlines[name] for segment in contour
                   for point in segment if point[1] >= 0.0)
        return (left, 0.0, left + 110.0, 110.0)

    comma = _ink_mask(outlines["comma"], box=box("comma"))
    period = _ink_mask(outlines["period"], box=box("period"))
    union = int((comma | period).sum())
    intersection = int((comma & period).sum())
    assert union > 0
    assert intersection / union > 0.97, (
        f"above the baseline the comma and the period differ: "
        f"IoU {intersection / union:.4f}")


def test_rf_the_comma_says_the_dot_in_the_periods_own_words(corpus, genomes):
    """The structural half: same nodes, same role, same form -- and the same
    number by GENOME CHOICE rather than by one shared name.

    The comma's head is the period's dot written in the period's own words:
    two nodes, the ``tittle`` role, and one shared registry quantity.
    Measured over 72 faces the claim is NOT a population fact -- the comma's
    head IS the period's dot on 10 of them
    (``comma_head_over_period_ink_defect``) -- so the shared number is a dial
    per feature and the consistency lives where a taste decision belongs, in
    the genome.

    Both halves are asserted here: the STRUCTURE is the period's (same nodes,
    same role, same form), and every shipped genome lands the two marks on one
    number.  What is gone is the language's inability to draw them apart.
    """
    comma = corpus.characters["comma"].alternates["plain"]
    period = corpus.characters["period"].alternates["plain"]
    # The comma's head stands on its body's right limit, where every face's
    # does (`comma_head_right_over_ink_width`: its right edge is the mark's
    # rightmost ink, 0.934-1.000 over 72 faces, mean 0.992,
    # tools/measure_comma_tail.py); the period's dot is its whole body and
    # stands on the centre.  On a body one dot wide the two are one column.
    for node in ("dot.top", "dot.foot"):
        assert node in comma.nodes, node
        assert comma.nodes[node].at_h.source == "right"
        assert period.nodes[node].at_h.source == "centre"
    assert comma.nodes["dot.foot"].at_v.source == \
        period.nodes["dot.foot"].at_v.source
    assert comma.nodes["dot.top"].at_v.form.name == "head_size"
    assert period.nodes["dot.top"].at_v.form.name == "point_size"
    for name, genome in sorted(genomes.items()):
        head = comma.nodes["dot.top"].at_v.form.default \
            + genome.tunables["head_size"].delta
        point = period.nodes["dot.top"].at_v.form.default \
            + genome.tunables["point_size"].delta
        assert head == pytest.approx(point, abs=5e-4), name
    assert comma.edges["dot"].role == period.edges["dot"].role == "tittle"
    assert comma.edges["dot"].form == period.edges["dot"].form == "line"
    # and the identity row says so: the tittle role is asserted, and the
    # terminal count is unchanged -- a dot+tail comma has the same two ends.
    row = corpus.identity["comma"]["plain"]
    assert sorted(row.roles) == ["tail", "tittle"]
    assert row.terminals == 2


def test_rf_no_shipped_genome_selects_the_straight_tail(corpus, genomes):
    """§14.4 selection: the tag is asserted by NO shipped genome.

    There is no tail/top coherence rule -- it can go either way -- and
    fidelity decided against the tag: straight_tail measured -0.0368
    against all three references.  The corpus keeps both forms -- the tag is
    selectable, just unselected.
    """
    for name in ("neutral-grotesque", "humanist",
                 "test-single-storey", "test-double-storey"):
        assert "straight_tail" not in genomes[name].alternates, name
        assert effective_alternates(corpus, genomes[name])["y"] == "plain", name


def test_rf_nine_cannot_say_that_its_hook_joins_tangentially(corpus):
    """BLOCKED, and this is the falsification: the language refuses the word.

    Nine's proposed fix was "a one-word candidate (`branch` -> `tangent`)".
    It is not sayable.  `join` is a through-node of the loop
    (degree 2) plus the sweep's start (degree 1), and §3.1's degree table gives
    `tangent` degree 2 exactly, so the declaration is a `degree-mismatch`
    error.  The two degree-3 kinds -- `branch` and `tee` -- assert a fork, not
    a tangency, and the language has no third.  If this test ever stops
    failing to validate, the language grew the kind nine needs.
    """
    alternate = corpus.characters["nine"].alternates["plain"]
    assert alternate.degree("joint") == 3
    assert alternate.nodes["joint"].junction == "branch"

    node = dataclasses.replace(alternate.nodes["joint"], junction="tangent")
    moved = dataclasses.replace(
        alternate, nodes={**alternate.nodes, "joint": node})
    letter = dataclasses.replace(
        corpus.characters["nine"],
        alternates={**corpus.characters["nine"].alternates, "plain": moved})
    patched = dataclasses.replace(
        corpus, characters={**corpus.characters, "nine": letter})
    codes = {d.code for d in validate(patched) if d.severity == "error"}
    assert "degree-mismatch" in codes


def test_rf_a_tangent_junction_would_not_bend_the_stroke_anyway(corpus, genomes):
    """The second half of nine's finding: the kind steers ink, never geometry.

    Even with the degree rule suspended the fix would be a no-op for tangency:
    nothing in the resolver reads ``Node.junction`` except to copy it onto the
    resolved junction, so a member's departure direction is the CURVE's, from
    its own waypoints.  The renderer reads the kind in exactly three places --
    taper, symmetric taper, fillet -- and `tangent` is in none of the three
    lists, so the only rendered change would be MORE ink at the join and a
    harder corner: the opposite of what was asked for.
    """
    from phene_type.render.grotesque import (FILLETED_JUNCTIONS,
                                           SYMMETRIC_JUNCTIONS,
                                           TAPERED_JUNCTIONS)

    for table in (TAPERED_JUNCTIONS, SYMMETRIC_JUNCTIONS, FILLETED_JUNCTIONS):
        assert "tangent" not in table
    assert "branch" in TAPERED_JUNCTIONS and "branch" in FILLETED_JUNCTIONS


def test_rf_the_U_stub_is_gone_and_the_letter_has_two_free_ends(
        corpus, genomes):
    """LANDED: the U fix, once the renderer stopped blocking it.

    The blocker was the junction patch's anchoring, and re-anchoring the
    patch on each member's own foot removed it.  The fix is in the shipped
    corpus, so the claim is made about the
    corpus: `stem` runs to `spring` and stops, `stem.foot` and its seed
    are gone, `spring` is a degree-2 `tangent`, identity says two terminals,
    and it all renders in one contour with no enclosed region.
    """
    from phene_type.hygiene import HygieneError, count_enclosed_regions

    alternate = corpus.characters["U"].alternates["plain"]
    assert "stem.foot" not in alternate.nodes
    # U is symmetric: the right stem is `stem.r` and the left is `stem.l`,
    # the §4.2 mirror image.
    assert alternate.nodes["spring.r"].junction == "tangent"
    assert alternate.degree("spring.r") == 2
    assert alternate.edges["stem.r"].to_node == "spring.r"
    assert alternate.edges["stem.r"].through == ()
    assert corpus.identity["U"]["plain"].terminals == 2
    assert "U_foot_height" not in corpus.observations.rows

    result = build(corpus, genomes["neutral-grotesque"], renderer=RENDERER,
                   seed=genomes["neutral-grotesque"].seed)
    contours = result.rendered["U"].contours
    assert count_enclosed_regions(contours, height_px=512) == 0


def test_rf_a_junction_patch_is_anchored_on_each_member_s_own_foot(
        corpus, genomes, monkeypatch):
    """The mechanism that unblocked U, stated as an invariant.

    The GAP between ``junction.position`` and the arch's rail anchor is 3.7
    units -- the overshoot displacement that opens it is not a defect -- so
    the patch may not depend on the two being equal.  The claim worth pinning
    is therefore the invariant, not the gap:
    every vertex of a junction patch that is not a rail endpoint or a miter
    corner is one of the member feet, and the feet are ``centre(u)``, which is
    where :func:`_cap` puts each member's closing chord.
    """
    from phene_type.build.driver import inject_renderer_params
    from phene_type.render import base as render_base
    from phene_type.render import grotesque

    import dataclasses

    # the shipped cap arch springs with a zero entry angle since 2026-09-28,
    # so its foot and the stem's coincide; the case this test is about is
    # the oblique springing, imposed on the cap frame here
    genome = genomes["neutral-grotesque"]
    cap_roles = {role: dict(entries) for role, entries in genome.cap_roles.items()}
    cap_roles.setdefault("shoulder", {})["entry_angle"] = 18
    genome = dataclasses.replace(genome, cap_roles=cap_roles)
    resolved = resolve_with_diagnostics(corpus, genome)
    glyph = resolved.glyphs["U"]
    # U is symmetric, so the junction is `spring.r`.
    spring = next(j for j in glyph.junctions if j.id == "spring.r")

    seen = {}
    original = grotesque._junction_patches

    def capture(rendered_glyph, strokes):
        seen.update(strokes)
        return original(rendered_glyph, strokes)

    monkeypatch.setattr(grotesque, "_junction_patches", capture)
    render_base.get(RENDERER)().render(inject_renderer_params(
        glyph, genome, RENDERER))

    arch, stem = seen["U.arch"], seen["U.stem.r"]
    # the gap the old pin measured is still there, and is now harmless
    assert math.dist(arch.centre(0.0), spring.position) > 3.0
    # ... because both feet come from the members, not from the node
    foot_arch = grotesque._member_rails(arch, "start")[5]
    foot_stem = grotesque._member_rails(stem, "end")[5]
    assert foot_arch == pytest.approx(arch.centre(0.0), abs=1e-12)
    assert foot_stem == pytest.approx(stem.centre(1.0), abs=1e-12)
