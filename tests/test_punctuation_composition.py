"""The authored punctuation and symbols: §7's construction sketches, built.

Twenty marks, the dot device's own width, and the digit 1's taper adoption.

What this module pins is what the descriptions CLAIM -- not the geometry a
later change is free to improve.  Three kinds of assertion:

* **composition** -- that a mark is another mark, said structurally.  The
  colon's two dots ARE the period's dot, the semicolon's lower element IS the
  comma, the three dashes are one device, the doubles are the single twice, and
  `quoteleft` / `quotedblleft` / `parenright` are turns and a mirror.  Each is
  checked by reading the graph, never by comparing numbers, because the
  language's whole claim is that the relation is in the description.
* **census** -- that every magnitude the marks needed entered through the
  ledger and that every declared DOF is seen by every census.  The taper
  construct's own census hole is closed here and pinned here.
* **honest residual** -- three things measured and NOT fixed, each recorded as
  a SNAPSHOT of the value it actually has, so that a later change improving it
  shows up as a diff here (see `tests/snapshot.py`).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from phene_type.build.driver import build
from phene_type.schema.envelopes import declarations
from phene_type.schema.lint import lint
from phene_type.schema.loader import (
    base_params,
    corpus_root,
    genome_root,
    load_corpus,
    load_genome,
)
from snapshot import snapshot

# `reference-fit` is retired, so it is not among the built genomes.
GENOMES = ("neutral-grotesque", "humanist", "test-double-storey",
           "test-single-storey")

#: The fourteen marks, with the codepoint each is reached by.  `apostrophe` is
#: named for its ROWS and not for its AGL name (`quotesingle`): every measured
#: row for it is keyed `apostrophe_*`, and §6.2 rule 5 binds a row to the glyph
#: its own name prefixes.
AUTHORED = {
    "colon": 0x3A, "semicolon": 0x3B, "question": 0x3F, "exclam": 0x21,
    "hyphen": 0x2D, "endash": 0x2013, "emdash": 0x2014,
    "quoteright": 0x2019, "quoteleft": 0x2018,
    "quotedblright": 0x201D, "quotedblleft": 0x201C,
    "apostrophe": 0x27, "parenleft": 0x28, "parenright": 0x29,
    # Phase 8 batches 1 and 2: the two straight marks built from the
    # apostrophe's own device, and the four single-line symbols.
    "quotedbl": 0x22, "grave": 0x60,
    "underscore": 0x5F, "bar": 0x7C, "slash": 0x2F, "backslash": 0x5C,
}


@pytest.fixture(scope="module")
def corpus():
    return load_corpus(corpus_root())


@pytest.fixture(scope="module")
def built():
    out = {}
    for name in GENOMES:
        genome = load_genome(genome_root() / f"{name}.yaml")
        out[name] = build(load_corpus(corpus_root()), genome,
                          renderer="grotesque", seed=7)
    return out


def _ink(outlines, name):
    points = [p for contour in outlines[name] for cubic in contour
              for p in cubic]
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), max(xs), min(ys), max(ys)


# ---------------------------------------------------------------------------
# the set
# ---------------------------------------------------------------------------

def test_the_twenty_marks_are_here_and_reachable(corpus):
    assert len(corpus.characters) == 101
    for name, codepoint in sorted(AUTHORED.items()):
        assert name in corpus.characters, name
        assert corpus.characters[name].codepoint == codepoint, name
        assert corpus.identity.get(name), name


def test_every_new_mark_renders_sensible_prose():
    """The expert-designer test, applied to punctuation.

    `describe.py`'s braced marks are placements the language could not state as
    a REASON and had to state as a raw fraction.  A new glyph with one is a
    glyph the corpus cannot explain, whatever it scores.
    """
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import describe as describe_tool

    for name in sorted(AUTHORED):
        for folder in ("punctuation", "lowercase", "symbols"):
            path = corpus_root() / folder / f"{name}.yaml"
            if path.exists():
                break
        text, marks = describe_tool.describe(path)
        assert marks.count == 0, (name, text)
        assert text.strip(), name


# ---------------------------------------------------------------------------
# composition -- the relation is in the description
# ---------------------------------------------------------------------------

def test_the_dot_is_one_device_and_four_marks_instantiate_it(corpus):
    """§7.1: "everything in §3 says there is ONE dot, instantiated repeatedly"."""
    assert set(corpus.characters["period"].devices) == {"dot"}
    device = corpus.characters["period"].devices["dot"]
    assert set(device.ports) == {"foot", "top"}
    consumers = {name for name, letter in corpus.characters.items()
                 for alternate in letter.alternates.values()
                 for use in alternate.uses
                 if (use.letter, use.device) == ("period", "dot")}
    assert consumers == {"colon", "semicolon", "exclam", "question"}
    # ...and the colon takes it TWICE, which is what `as:` exists for.
    colon = corpus.characters["colon"].alternates["plain"]
    assert len(colon.uses) == 2
    assert [sorted(u.renames.values()) for u in colon.uses] == [
        ["lower", "lower.foot", "lower.top"],
        ["upper", "upper.foot", "upper.top"]]
    # The lower instance is the period outright and says so with `is`.
    assert colon.uses[0].strength == "is"
    assert colon.uses[0].overrides == {}


def test_the_semicolon_is_the_comma_entire_plus_the_colons_dot(corpus):
    """§7.3: "zero new quantities" -- the glyph declares no edge of its own."""
    alternate = corpus.characters["semicolon"].alternates["plain"]
    assert [(u.letter, u.device) for u in alternate.uses] == [
        ("comma", "mark"), ("period", "dot")]
    assert alternate.uses[0].strength == "is"
    # the two dials it declares are the COLON's, read against its own rows
    features = {d.feature for d in declarations(corpus) if d.glyph == "semicolon"}
    assert features == {"dot_stack_gap", "dot_stack_top"}
    assert features == {d.feature for d in declarations(corpus)
                        if d.glyph == "colon"}


def test_the_three_dashes_are_one_device_and_three_widths(corpus, built):
    """§7.6: "one device, three lengths"."""
    for name in ("endash", "emdash"):
        alternate = corpus.characters[name].alternates["plain"]
        # not one edge of its own: every edge in the expanded graph is an
        # instantiated one, which `generated` is what records (§8.0's counting
        # rule -- the same set the censuses read).
        assert set(alternate.edges) == {"dash"}, name
        assert "edges/dash" in alternate.generated, name
        assert [(u.letter, u.device) for u in alternate.uses] == [
            ("hyphen", "dash")]
        assert alternate.uses[0].share == "full"
    # one HEIGHT, three lengths, and the lengths are the width classes
    for genome_name, result in built.items():
        heights = {}
        widths = {}
        for name in ("hyphen", "endash", "emdash"):
            x0, x1, y0, y1 = _ink(result.outlines, name)
            heights[name] = round(0.5 * (y0 + y1), 4)
            widths[name] = round(x1 - x0)
        assert len(set(heights.values())) == 1, (genome_name, heights)
        assert widths["hyphen"] < widths["endash"] < widths["emdash"]
        genome = load_genome(genome_root() / f"{genome_name}.yaml")
        upm = float(genome.metrics["upm"])
        # Each dash is its OWN width dof -- three marks the population
        # measures separately (`hyphen_ink_width_over_em`, `endash_...`,
        # `emdash_...`), each one letter, each derived rather than held.
        # "One device, three widths" is exactly what the grammar says: one
        # `use:` and three `dof()`s.
        for name, cls in (("hyphen", "hyphen@width"),
                          ("endash", "endash@width"),
                          ("emdash", "emdash@width")):
            expected = float(genome.widths[cls]) * upm
            assert widths[name] == pytest.approx(expected, abs=1.5), name


def test_the_doubles_are_the_single_twice(corpus, built):
    """§7.7/§4.4, and the ratio the population measures for it."""
    alternate = corpus.characters["quotedblright"].alternates["plain"]
    assert set(alternate.edges) == {"left", "right"}
    assert {"edges/left", "edges/right"} <= set(alternate.generated)
    assert [(u.letter, u.device) for u in alternate.uses] == [
        ("quoteright", "quote"), ("quoteright", "quote")]
    for name, result in built.items():
        single = _ink(result.outlines, "quoteright")
        double = _ink(result.outlines, "quotedblright")
        ratio = (double[1] - double[0]) / (single[1] - single[0])
        # the double is the single twice over, and the population's own ratio
        # (`quotedblright_over_single_width_ratio`) is what it is measured
        # against; the value itself is a snapshot, per genome.
        snapshot(f"{name}: quotedbl over single width ratio",
                 round(ratio, 4), tol=1e-3)


def test_the_turned_marks_are_turns_and_not_second_drawings(corpus):
    """`quoteleft`, `quotedblleft` and `parenright` declare no graph at all."""
    for name, source, transform in (("quoteleft", "quoteright", "rotate180"),
                                    ("quotedblleft", "quotedblright",
                                     "rotate180"),
                                    ("parenright", "parenleft", "mirror-h")):
        construction = corpus.characters[name].construction
        assert construction is not None, name
        assert construction.from_letter == source
        assert construction.transform == transform
    # the two 180-degree turns are about the mark's own EXTENT and the mirror
    # is about the frame -- the paren's ink fills its body and the quote's
    # does not
    assert corpus.characters["quoteleft"].construction.about == "extent"
    assert corpus.characters["quotedblleft"].construction.about == "extent"
    assert corpus.characters["parenright"].construction.about == "frame"


def test_the_turned_quote_is_the_source_reflected_in_its_own_body(built):
    """The `about: extent` claim, measured on the ink rather than argued.

    The mark's centreline band is CENTRED in its body by construction (the two
    h controls are complementary), so the turn reflects it into its own body
    and the image's ink is the source's, the same size, the same height.  It
    was not always so: with the tip on the body's left limit the turned mark
    came out 89 units wide against the source's 134, clipped by the box.
    """
    for name, result in built.items():
        right = _ink(result.outlines, "quoteright")
        left = _ink(result.outlines, "quoteleft")
        assert (left[1] - left[0]) == pytest.approx(right[1] - right[0],
                                                    abs=0.5), name
        assert (left[3] - left[2]) == pytest.approx(right[3] - right[2],
                                                    abs=2.5), name


# ---------------------------------------------------------------------------
# $dot.width -- the re-placement, and the body that stops it
# ---------------------------------------------------------------------------

def test_the_dot_is_wider_and_the_body_is_what_stops_it(built):
    """The dot width's placement, and its own honest limit.

    A dot is drawn at `$dot.width` lowercase stems OR as wide as its own body
    leaves room for, whichever is less.  That second clause is not a
    workaround: it is ARCHITECTURE §7.3's frame obligation stated at the
    device instead of left to the clamp, which would have cut the overreach
    off ONE side and left a lopsided dot.

    The `stem` and `xxnarrow` classes are widened to the dot's own width, so
    the clause fires on no shipped mark: i's dot FILLS its body, which is
    what the second assertion says.  Its tolerance is a whole unit because
    the compiled outline is on integer units.
    """
    for name, result in built.items():
        genome = load_genome(genome_root() / f"{name}.yaml")
        stem = float(genome.weights["stem"])
        period = _ink(result.outlines, "period")
        tittle_body = float(genome.widths["i@width"]) * float(
            genome.metrics["upm"])
        dot_width = float(base_params()["dot"]["width"])
        snapshot(f"{name}: period dot width over lc stem",
                 round((period[1] - period[0]) / stem, 4), tol=1e-3)
        # i's dot fills its body and goes no further
        i_top = [p for contour in result.outlines["i"] for cubic in contour
                 for p in cubic if p[1] > float(genome.metrics["x_height"])]
        width = max(p[0] for p in i_top) - min(p[0] for p in i_top)
        assert width == pytest.approx(min(dot_width * stem, tittle_body),
                                      abs=1.0), name


def test_the_dot_width_is_a_registry_carrier_with_a_bound_envelope(corpus):
    # Three files say this, one fact each -- the registry that the freedom
    # exists, the base genome what it is set to, and the envelope table which
    # population row it is judged against.
    assert corpus.registry.has("dot", "width")
    snapshot("dot.width base parameter", float(base_params()["dot"]["width"]))
    envelope = corpus.envelopes["dot.width"]
    assert envelope.measure == "period_dot_width_over_lc_stem"


# ---------------------------------------------------------------------------
# the digit 1's taper -- the one letter-side adopter
# ---------------------------------------------------------------------------

def test_the_digit_one_adopts_the_taper_at_its_measured_neutral(corpus):
    """The taper is adopted only where a measured row licenses it."""
    edge = corpus.characters["one"].alternates["plain"].edges["arm"]
    assert edge.taper is not None
    assert edge.taper.at == ("arm.end",)
    assert edge.taper.tunable is not None
    assert edge.taper.tunable.name == "flag_taper"
    assert [tag.measure for tag in edge.taper.tunable.evidence] == [
        "one_arm_taper_ratio"]
    # the neutral IS the row's own population mean
    row = corpus.observations.get("one_arm_taper_ratio")
    assert row is not None and row.kind == "neutral"
    snapshot("one_arm_taper_ratio neutral", float(row.value))
    assert edge.taper.ratio == pytest.approx(float(row.value))
    # the narrow end is a free end, which is the boundary between `taper:` and
    # `$junction.taper` (`taper-into-a-junction`)
    alternate = corpus.characters["one"].alternates["plain"]
    assert alternate.degree("arm.end") == 1
    assert alternate.degree("top") == 2


# ---------------------------------------------------------------------------
# census -- every declaration site, seen by every census
# ---------------------------------------------------------------------------

def test_the_taper_census_hole_is_closed(corpus):
    """`taper:`'s ratio is a declared DOF, and every census must see it.

    A construct that lands with no adopter is counted by nothing and goes red
    nowhere.  The consequence of a census missing this one is concrete -- a
    genome could not address `bar_taper` at all (`tunable-undeclared`), and
    §13.1's envelope gate would never have checked where a genome put it.
    """
    taper_dofs = {(d.glyph, d.feature) for d in declarations(corpus)
                  if d.where.endswith("/taper")}
    assert taper_dofs == {("exclam", "bar_taper"), ("one", "flag_taper"),
                          ("parenleft", "paren_taper"),
                          ("question", "tail_taper")}
    assert len(declarations(corpus)) == lint(corpus).tunables


def test_every_new_dof_cites_a_free_row_of_the_bound_artifact(corpus):
    """Every DOF the fourteen authored marks declare stands on a FREE row.

    Five of the set are the question mark's tail: the two coordinates of its
    waist, the two of the lower waypoint its plumb foot needs, and the waist's
    own tangent -- the lean MAXIMUM the constructor's Catmull-Rom fall-back
    cannot express.  Four more are the double quote's ends in its own body,
    authored as CORRECTED CONTROLS: the reflection supplies the image a turned
    mark's settable coordinate needs, and each cites the FREE population row
    inside its own `derive:`.

    So `unprobed_tunables` is 0, which is the claim this test is making.
    """
    report = lint(corpus)
    assert report.unprobed_tunables == 0
    new = {d.feature for d in declarations(corpus)
           if d.glyph in AUTHORED or d.feature == "flag_taper"}
    assert new == {
        "arch_end", "bar_foot", "bar_taper", "bar_top", "dash_height",
        "dot_stack_gap", "dot_stack_top", "dot_top", "far_control",
        "flag_taper", "hook_top", "near_control",
        "paren_foot", "paren_taper", "paren_top", "reach_control",
        "start_control", "straight_top", "tail_foot",
        "tail_lower_height", "tail_lower_reach", "tail_reach", "tail_taper",
        "tail_waist_height", "tail_waist_lean", "tail_waist_reach",
        # batches 1 and 2: each new mark's own frame reach, glyph-scoped
        # because no two of them are the same freedom
        "quotedbl@top", "quotedbl@foot", "grave@top", "grave@foot",
        "underscore@depth", "bar@top", "bar@foot", "slash@top", "slash@foot"}
    for declaration in declarations(corpus):
        if declaration.glyph in AUTHORED:
            assert any(tag.kind == "free" for tag in declaration.evidence), \
                declaration.where


def test_no_dial_name_carries_a_glyph_name(corpus):
    """The dot family's own rule, applied to the new marks.

    A dial names what the mark IS, never which glyph draws it -- which is what
    lets the colon and the semicolon share `dot_stack_gap`, and the exclamation
    mark and the question mark share `dot_top`.
    """
    # The check is on WORDS, not substrings: `bar_height` contains "eight" and
    # names no glyph, and a rule that could not tell those apart would be a
    # grep rather than a check.
    glyphs = {name.lower() for name in corpus.characters if len(name) > 2}
    # `bar` is the one word that is BOTH a piece of anatomy and a character:
    # A's crossbar and the exclamation mark's upright are "the bar" in the
    # trade, and `|` is `bar` in the glyph-name convention.  The four dials
    # that carry it (`bar_height`, `bar_top`, `bar_foot`, `bar_taper`) name
    # the anatomy and predate the character; `|`'s own two dials are
    # glyph-scoped (`bar@top`, `bar@foot`) and so name the glyph on purpose,
    # which the scope is for.
    glyphs -= {"bar"}
    for declaration in declarations(corpus):
        words = set(declaration.feature.lower().split("_"))
        assert not (words & glyphs), (declaration.feature, words & glyphs)


def test_the_unmeasured_column_did_not_grow(corpus):
    """The ledger law's own ratchet: the marks debt is conserved.

    Twenty-four rows arrived with the fourteen marks and the digit 1, and not
    one of them is a SEED.  Every magnitude the marks needed was either a
    measured neutral or an authored control rendering a measured fact.
    """
    census = {}
    for row in corpus.observations.rows.values():
        census[row.kind] = census.get(row.kind, 0) + 1
    snapshot("ledger seed rows", census["seed"])
    snapshot("ledger rows", sum(census.values()))


# ---------------------------------------------------------------------------
# spacing -- the six classes, wired
# ---------------------------------------------------------------------------

def test_every_genome_carries_the_punctuation_widths():
    # Each of the fourteen is a per-glyph width dof, named for the mark whose
    # width it is, and the marks that share a width say so as a relation
    # rather than by sharing a rung (comma `like(period)`, exclam and
    # semicolon `like(colon)`, quoteleft `like(quoteright)`, quotedblleft
    # `like(quotedblright)`, parenright `like(parenleft)`, backslash
    # `like(slash)`, bar `like(l)`).  FOURTEEN NAMES, FOURTEEN
    # GROUPS -- the period/comma dot, the colon/exclam/semicolon stack, the
    # hyphen, the en and em dashes, the single and double quotes, the straight
    # quote and the straight double, the grave, the parentheses, the question
    # mark, the low line, the bar and the two slashes.
    wanted = {"period@width", "colon@width", "hyphen@width", "endash@width",
              "emdash@width", "quoteright@width", "quotedblright@width",
              "apostrophe@width", "parenleft@width", "question@width",
              # and five more with batches 1 and 2: the straight double
              # quote (the straight single's body through the population's
              # own ratio), the grave, the low line, the bar and the
              # solidus, with `backslash` `like(slash)`
              "quotedbl@width", "grave@width", "underscore@width",
              "slash@width"}
    for name in GENOMES:
        genome = load_genome(genome_root() / f"{name}.yaml")
        assert wanted <= set(genome.widths), name


def test_every_new_mark_is_spaced_and_kerned_by_the_shipped_machinery(built):
    """No per-letter table: the marks join the geometric side classes.

    ARCHITECTURE §9 forbids a per-letter spacing table, so the six classes
    PUNCTUATION §7.9 groups the marks into are ink-width classes in the
    genome's own widths table and nothing else.  What this asserts is
    that the engine reached every new glyph: an advance, and a side class on
    each side.
    """
    for name, result in built.items():
        for glyph in sorted(AUTHORED):
            spacing = result.spacing[glyph]
            assert spacing.left_class and spacing.right_class, (name, glyph)
            compiled = {g.name: g for g in result.compiled}
            assert compiled[glyph].advance > 0, (name, glyph)


# ---------------------------------------------------------------------------
# the honest residuals -- measured, recorded, and NOT fixed
# ---------------------------------------------------------------------------

def test_the_exclamation_bar_is_twelve_percent_light_and_says_so(built):
    """The bar is measurably light, and that is recorded rather than patched.

    The population draws the bar wider at the top than the weight law's
    `stem`-role vertical gives it.  `taper:` took most of the error out and
    the residual belongs to a per-edge weight SCALE, which is deliberately not
    opened.  Snapshotted so a later fix shows a diff here.
    """
    for name, result in built.items():
        genome = load_genome(genome_root() / f"{name}.yaml")
        stem = float(genome.weights["stem"])
        x0, x1, _y0, _y1 = _ink(result.outlines, "exclam")
        snapshot(f"{name}: exclam bar width over lc stem",
                 round((x1 - x0) / stem, 4), tol=1e-3)


def test_the_parenthesis_pair_is_no_longer_set_too_tight(built):
    """The marks' largest §c deviation, CLOSED — and how.

    The defect this test used to assert: ``parenleft``'s right side came out
    with a NEGATIVE sidebearing, the ink reached past the advance and the
    pair's two tips touched in text.  The engine solved each side over the
    SPACING BAND, and the paren's widest ink is outside it -- the sampler
    solving a side against an extreme the glyph does not have, rather than a
    per-category factor waiting to be invented (ARCHITECTURE §9 forbids one).

    It is fixed generally: each side is solved over a band extended, if it
    has to be, until it holds that side's own horizontal extreme
    (``sidebearings.spacing_band``).  What is asserted is the rule: both
    sidebearings are positive in every genome.
    """
    from fontTools.pens.boundsPen import BoundsPen

    for name, result in built.items():
        glyphs = result.font.getGlyphSet()
        for mark in ("parenleft", "parenright"):
            pen = BoundsPen(glyphs)
            glyphs[mark].draw(pen)
            x0, _, x1, _ = pen.bounds
            advance = result.font["hmtx"][mark][0]
            assert x0 > 0, (name, mark, "lsb", x0)
            assert advance - x1 > 0, (name, mark, "rsb", advance - x1)
