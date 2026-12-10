"""The dot family: the split dials, the re-placement, the form.

The three-part rule:

1. **re-place the dot family at population-informed sizes** -- the corpus drew
   the smallest dot in the measured population (1.4th percentile on both axes,
   and the comma's head below all 72 faces);
2. **split the one shared quantity into separate feature dials** -- the
   registry's ``$tittle.size`` was read by four marks at once and the
   population refuses the sharing, so ``point_size``, ``head_size``,
   ``tittle_size`` and ``tittle_gap`` are now four declared DOFs with
   population neutrals, and the visual consistency our genomes want is a
   genome-level CHOICE rather than a law of the language;
3. **dot shape becomes a device option and ours stays square** -- the census
   is round 54 / square 17 / lozenge 1 of 72, so ``$dot.shape`` admits
   ``round`` but **defaults to square**, and nothing shipped moves because of
   it.

What each block below pins.

* the four dials exist, are FEATURE-keyed (no glyph name anywhere on the
  channel), and each cites the row that admits it;
* the retired registry entries are gone -- ``$tittle.gap`` / ``$tittle.size``
  are not referenced by any description and not defined by the registry;
* the ledger grew by exactly four ``neutral`` rows and the unmeasured column
  did not move;
* the geometry that moved is the geometry the rule names, in the numbers it
  was measured at, and **only** in the four marks;
* the stack's two magnitudes are visible to the censuses -- a closed hole;
* ``round`` renders, in both renderers, at the census's own fill ratio, and
  it moves no extent.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pytest

from phene_type.build.driver import build
from phene_type.model.observations import Ledger
from phene_type.evaluate.shape import flatten_contours
from phene_type.resolver.resolve import resolve
from phene_type.schema.evidence_check import citations, load_wide
from phene_type.schema.loader import corpus_root, genome_root, load_corpus, load_genome
from phene_type.schema.validate_constructs import walk_placements

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from conftest import genome_path                                  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
#: The one line that makes the round-dot genome: `neutral-grotesque` with
#: its dot drawn round.  The corpus default is `square` and every shipped
#: genome draws it, so the genome built from this line is the only thing in the
#: tree that renders the round form.
ROUND_DOT_LINE = "  dot: {shape: round}\n"


@pytest.fixture(scope="module")
def round_dot_genome(tmp_path_factory) -> Path:
    """The shipped `neutral-grotesque` plus `roles.dot.shape: round`, built.

    Built from the shipped file at test time rather than kept as a copy: the
    shipped genomes are generated from the population, so a copy goes stale
    the moment anything upstream of them moves.  The line goes at the end of
    the `roles:` block, which `cap_roles:` follows.
    """
    shipped = (genome_root() / "neutral-grotesque.yaml").read_text(
        encoding="utf-8")
    assert shipped.count("\ncap_roles:\n") == 1
    assert shipped.count("\nname: neutral-grotesque\n") == 1
    text = (shipped.replace("\ncap_roles:\n", "\n" + ROUND_DOT_LINE
                            + "cap_roles:\n")
            .replace("\nname: neutral-grotesque\n",
                     "\nname: round-dot-fixture\n"))
    path = tmp_path_factory.mktemp("round-dot") / "round-dot.yaml"
    path.write_text(text, encoding="utf-8")
    return path

#: The four dials, with the row each is admitted by and the population neutral
#: that row's own 72-face mean puts on it.
DIALS = {
    "point_size": ("period_dot_ink_height_over_x_height", 0.242, "period"),
    "head_size": ("comma_ink_top_over_x_height", 0.226, "comma"),
    "tittle_size": ("i_tittle_ink_height_over_x_height", 0.223, "i"),
    "tittle_gap": ("i_tittle_gap_over_x_height", 0.216, "i"),
}

#: The value every shipped genome lands on: one size for the three sizes
#: (the consistency rule, kept as a genome-level choice) and the gap's own
#: optimum.
HOUSE = {"point_size": 0.205, "head_size": 0.205,
         "tittle_size": 0.205, "tittle_gap": 0.180}

# `reference-fit` is retired, so it is not among the genomes here.
GENOMES = ("neutral-grotesque", "humanist",
           "test-double-storey", "test-single-storey")

DOT_MARKS = ("period", "comma", "i", "j")
#: Every mark whose dot is a `role: tittle` edge, which is what `$dot.shape`
#: is keyed to.  The four above are the dot family proper; the colon, the
#: semicolon, the question mark and the exclamation mark draw the same device
#: and switch with it, which is the whole claim of "feature-keyed, never
#: letter-keyed".
DOT_SHAPE_MARKS = ("colon", "comma", "exclam", "i", "j", "period",
                   "question", "semicolon")


@pytest.fixture(scope="module")
def corpus():
    return load_corpus(corpus_root())


@pytest.fixture(scope="module")
def wide():
    return load_wide()


# ---------------------------------------------------------------------------
# 1. the dials: declared, feature-keyed, and admitted by their own row
# ---------------------------------------------------------------------------

def _tunables(corpus) -> dict[str, list]:
    """Every declared DOF in the corpus, by feature name."""
    found: dict[str, list] = {}
    for name, letter in sorted(corpus.characters.items()):
        for alternate_name, alternate in sorted(letter.alternates.items()):
            generated = tuple(alternate.generated)
            for where, value in walk_placements(alternate):
                if value.kind != "tunable":
                    continue
                if any(where.startswith(prefix) for prefix in generated):
                    continue          # §8.0: the census reads the authored body
                found.setdefault(value.form.name, []).append(
                    (name, f"{name}/{alternate_name}/{where}", value))
    return found


def test_four_dials_are_declared(corpus):
    found = _tunables(corpus)
    for dial in DIALS:
        assert dial in found, f"{dial} is declared by no description"


def test_each_dial_cites_its_own_punctuation_row(corpus, wide):
    found = _tunables(corpus)
    for dial, (measure, _neutral, subject) in DIALS.items():
        for glyph, where, value in found[dial]:
            assert glyph == subject, (
                f"{where}: {dial} is declared outside its subject {subject}")
            kinds = {tag.kind for tag in value.evidence}
            assert kinds == {"free"}, f"{where}: {dial} cites {kinds}"
            cited = {tag.measure for tag in value.evidence}
            assert cited == {measure}, f"{where}: {dial} cites {cited}"
            row = wide.row(measure)
            assert row is not None and row["verdict"] == "FREE"


def test_dial_names_carry_no_glyph_name(corpus):
    """§13.0.2: a dial is keyed by the FEATURE of the mark, never by a glyph.

    The four dials are named for what the mark IS -- a point, a head, a tittle
    -- so the colon, semicolon, question mark and exclamation mark can cite
    them without renaming anything.
    """
    glyphs = {name.lower() for name in corpus.characters}
    for dial in DIALS:
        parts = set(dial.split("_"))
        assert not (parts & glyphs), f"{dial} names a glyph"


def test_the_house_value_is_one_number_for_the_three_sizes():
    """The comma-consistency rule, kept where it belongs.

    It is a genome-level choice now, not a shared quantity in the language:
    every shipped genome states it, and a genome that wanted a smaller tittle than
    its period could simply say so.
    """
    for name in GENOMES:
        genome = load_genome(genome_root() / f"{name}.yaml")
        for dial, (_measure, neutral, _subject) in DIALS.items():
            setting = genome.tunables.get(dial)
            assert setting is not None, f"{name} does not set {dial}"
            landed = round(neutral + setting.delta, 4)
            assert landed == pytest.approx(HOUSE[dial], abs=5e-4), (
                f"{name}/{dial} lands at {landed}, not {HOUSE[dial]}")
            assert not setting.beyond_observed
        assert (genome.tunables["point_size"].delta + DIALS["point_size"][1]
                == pytest.approx(
                    genome.tunables["head_size"].delta + DIALS["head_size"][1],
                    abs=5e-4)), f"{name}: the point and the head disagree"


def test_every_house_value_is_inside_its_row_envelope(wide):
    for dial, (measure, _neutral, _subject) in DIALS.items():
        row = wide.row(measure)
        assert row["min"] <= HOUSE[dial] <= row["max"], (
            f"{dial} at {HOUSE[dial]} is outside {measure}'s observed range")


# ---------------------------------------------------------------------------
# 2. the retired registry entries
# ---------------------------------------------------------------------------

def test_the_shared_registry_quantity_is_gone(corpus):
    assert not corpus.registry.has("tittle", "size")
    assert not corpus.registry.has("tittle", "gap")
    assert "tittle" not in corpus.registry.params


def test_no_description_still_reads_the_retired_parameter():
    for path in sorted((corpus_root()).rglob("*.yaml")):
        text = path.read_text(encoding="utf-8")
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                continue          # the files' own history, deliberately kept
            assert "$tittle." not in stripped, f"{path.name}: {line}"


def test_the_dot_device_keeps_its_own_registry_entry(corpus):
    from phene_type.schema.loader import base_params

    spec = corpus.registry.params["dot"]["shape"]
    # the entry declares the device's form as a freedom with two words;
    # which word the corpus draws is the base genome's.
    assert tuple(spec.values) == ("square", "round")
    assert base_params()["dot"]["shape"] == "square"


# ---------------------------------------------------------------------------
# 3. the ledger
# ---------------------------------------------------------------------------

def test_the_four_neutrals_landed(corpus):
    ledger: Ledger = corpus.observations
    for dial, (measure, neutral, _subject) in DIALS.items():
        row = ledger.get(measure)
        assert row is not None, f"{measure} is not on the ledger"
        assert row.kind == "neutral"
        assert row.value == pytest.approx(neutral, abs=5e-4)
        assert ledger.consumers.get(measure), f"{measure} has no consumer"


def test_the_neutral_is_the_population_mean(wide):
    """"Population neutrals", literally: each is its row's own 72-face mean."""
    for dial, (measure, neutral, _subject) in DIALS.items():
        row = wide.row(measure)
        assert row["n"] == 72
        assert neutral == pytest.approx(row["mean"], abs=5e-4), (
            f"{dial}'s neutral {neutral} is not {measure}'s mean {row['mean']}")


def test_the_unmeasured_column_did_not_grow(corpus):
    from phene_type.schema.ledger_check import UNMEASURED_BASELINE, unmeasured_rows

    assert len(unmeasured_rows(corpus.observations, corpus)) <= UNMEASURED_BASELINE


# ---------------------------------------------------------------------------
# 4. the census hole that is closed
# ---------------------------------------------------------------------------

def test_the_stack_magnitudes_are_visible_to_the_walk(corpus):
    """A DOF written inside ``stack:`` must be visible to the census.

    ``walk_placements`` stopped at the nodes the stack GENERATES, and the
    nesting rule does not enter a ``tittle_stack`` payload -- so F5, F6, F10
    and the beyond-observed gate all read a census of a subset, the A2 class
    of hole.  The authored site is the stack itself and the walk now reaches
    it.
    """
    alternate = corpus.characters["i"].alternates["plain"]
    sites = {where for where, _value in walk_placements(alternate)}
    assert "edges/dot/stack/gap" in sites
    assert "edges/dot/stack/size" in sites


def test_j_is_not_charged_for_the_device_it_borrows(corpus):
    """§8.0's counting rule, and §6.2 rule 5's subject binding.

    j's tittle IS i's, welded; under ``share: full`` the two magnitudes are
    i's own.  If the instantiated stack were counted as authored, j would be
    charged for placements it did not write AND would cite i's rows from
    outside their subject.
    """
    alternate = corpus.characters["j"].alternates["plain"]
    assert any(prefix == "edges/dot" for prefix in alternate.generated)
    for citation in citations(corpus):
        if citation.glyph == "j" and citation.evidence.measure in (
                "i_tittle_gap_over_x_height",
                "i_tittle_ink_height_over_x_height"):
            assert citation.generated, citation.where


def test_the_evidence_audit_is_clean(corpus, wide):
    from phene_type.schema.evidence_check import check_evidence

    findings = [d for d in check_evidence(corpus, wide) if d.severity == "error"]
    assert findings == []


# ---------------------------------------------------------------------------
# 5. the geometry that moved -- and the geometry that did not
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def shipped():
    corpus = load_corpus(corpus_root())
    out = {}
    for name in GENOMES:
        genome = load_genome(genome_root() / f"{name}.yaml")
        out[name] = build(corpus, genome, renderer="grotesque", seed=7)
    return out


def _ink(outlines, name):
    points = [(p[0], p[1]) for contour in outlines[name]
              for cubic in contour for p in cubic]
    return (min(p[0] for p in points), max(p[0] for p in points),
            min(p[1] for p in points), max(p[1] for p in points))


#: The houses whose DOT is cut square.  In them the dot is a vertical line
#: with butt caps and the domain identity holds exactly: the authored frame
#: size and the rendered ink height are one number.  ``humanist`` is among
#: them: its terminal dial is scoped by stroke
#: role and the ``tittle`` role -- the dot device's own two ends -- reads
#: ``auto`` + ``angle: 0``, because every one of the build's 18 tittle
#: terminals is a cardinal +-90-degree stroke end and the population cuts
#: those square.  A genome still cuts 14 degrees where a stroke ends a curve,
#: so the caveat below is still a true statement about the language; it is no
#: longer a true statement about any shipped dot.
# `reference-fit` is retired, so it is not among the genomes here.
SQUARE_CUT = ("humanist", "neutral-grotesque",
              "test-double-storey", "test-single-storey")

#: humanist is the exception and it is worth pinning rather than excusing.
#: It cut every terminal at ``$terminal.angle`` 14 degrees, and an oblique cut
#: on a stem-wide vertical adds (w/2)*tan(14) = 10.5 units at EACH end -- so
#: its dot's INK was taller than the number that placed it.  The dial is a
#: skeleton quantity and the row it cites is an ink one; they coincide under a
#: perpendicular cut and not otherwise, which is exactly the domain caveat the
#: five-corner diagnosis taught the corpus to state instead of discover.  And
#: `w` is not the stem: `$dot.width` draws the point at 1.175 lowercase stems,
#: so a wider mark carries a wider cut face and gains more.  i's tittle is the
#: full 1.175 x 84 = 98.7 units, because the population reads i's ink box AS
#: its dot's box on 38 of the 38 sans faces.
#: These three numbers are HISTORICAL: the humanist dot is cut square and
#: reads its dial exactly, like the other four houses.  They are what it read
#: while the oblique reached the dot, and they are kept because
#: ``test_the_oblique_house_no_longer_cuts_its_dot_oblique`` asserts the SIZE
#: of the move away from them.
HUMANIST_INK = {"period": 0.2294, "comma": 0.2294, "i_top": 1.4098}


def test_the_family_landed_at_the_house_value(shipped):
    """The dials are frame numbers; these are the INK readings they produce."""
    for name in SQUARE_CUT:
        result = shipped[name]
        genome = load_genome(genome_root() / f"{name}.yaml")
        x_height = float(genome.metrics["x_height"])
        _l, _r, bottom, top = _ink(result.outlines, "period")
        assert (top - bottom) / x_height == pytest.approx(0.205, abs=0.002)
        assert bottom == pytest.approx(0.0, abs=0.5)
        _l, _r, _b, comma_top = _ink(result.outlines, "comma")
        assert comma_top / x_height == pytest.approx(0.205, abs=0.002)
        _l, _r, _b, i_top = _ink(result.outlines, "i")
        assert i_top / x_height == pytest.approx(1.0 + 0.180 + 0.205, abs=0.003)


def test_the_oblique_house_no_longer_cuts_its_dot_oblique(shipped):
    """The one house where the domain identity did not hold, and its flip.

    The humanist cut every terminal at 14 degrees, so its dot's INK
    stood (w/2)*tan(14) taller at each end than the number that placed it --
    0.2294 against a dial of 0.205.  ``terminal_roles:`` scopes the dial by
    stroke role and puts the ``tittle`` role, whose 18 terminals are all
    cardinal, back on the square cardinal the population draws.  The house's
    dot now reads its dial exactly, which is why ``humanist`` is in
    ``SQUARE_CUT`` above and this test asserts the *shape of the flip*: the
    face still declares 14, the dot no longer takes it, and the ink lands on
    the dial to within a rounding unit.
    """
    genome = load_genome(genome_root() / "humanist.yaml")
    assert float(genome.roles["terminal"]["angle"]) == 14      # still declared
    assert genome.terminal_roles["tittle"] == {"shear_reference": "auto",
                                               "angle": 0}    # ...not by the dot
    result = shipped["humanist"]
    x_height = float(genome.metrics["x_height"])
    _l, _r, bottom, top = _ink(result.outlines, "period")
    height = (top - bottom) / x_height
    assert height == pytest.approx(0.205, abs=0.002)
    # the oblique reading is what it moved FROM, and the difference is the
    # cut face's own (w/2)*tan(14) at each end, twice over
    assert HUMANIST_INK["period"] - height == pytest.approx(0.0235, abs=0.003)
    _l, _r, _b, comma_top = _ink(result.outlines, "comma")
    assert comma_top / x_height == pytest.approx(0.205, abs=0.002)
    _l, _r, _b, i_top = _ink(result.outlines, "i")
    assert i_top / x_height == pytest.approx(1.0 + 0.180 + 0.205, abs=0.003)


def test_the_family_left_the_first_percentile(shipped, wide):
    """The ruling's own motivation, checked against the population it cites."""
    result = shipped["neutral-grotesque"]
    genome = load_genome(genome_root() / "neutral-grotesque.yaml")
    x_height = float(genome.metrics["x_height"])
    _l, _r, bottom, top = _ink(result.outlines, "period")
    height = (top - bottom) / x_height
    row = wide.row("period_dot_ink_height_over_x_height")
    assert height > row["min"], "our point is still below every measured face"
    _l, _r, _b, comma_top = _ink(result.outlines, "comma")
    head = comma_top / x_height
    head_row = wide.row("comma_ink_top_over_x_height")
    assert head > head_row["min"], (
        "the comma's head was the one row outside the population's whole "
        "observed range; it must not still be")


# ---------------------------------------------------------------------------
# 6. the dot device's `round` form
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("renderer", ["grotesque", "monoline"])
def test_round_moves_no_extent(renderer, round_dot_genome):
    """A form is not a size: the round dot fills the square dot's own box."""
    corpus = load_corpus(corpus_root())
    square = build(corpus, load_genome(genome_root() / "neutral-grotesque.yaml"),
                   renderer=renderer, seed=7)
    round_ = build(corpus, load_genome(round_dot_genome),
                   renderer=renderer, seed=7)
    for mark in DOT_MARKS:
        a = _ink(square.outlines, mark)
        b = _ink(round_.outlines, mark)
        assert a == pytest.approx(b, abs=1.0), mark


@pytest.mark.parametrize("renderer", ["grotesque", "monoline"])
def test_round_draws_the_censuss_own_fill_ratio(renderer, round_dot_genome):
    """§4.1 defines the two forms by fill ratio: a rectangle 1.0, a circle pi/4.

    The period IS its dot, so the glyph's fill ratio is the dot's.
    """
    corpus = load_corpus(corpus_root())
    for genome_path, expected in (
            (genome_root() / "neutral-grotesque.yaml", 1.0),
            (round_dot_genome, math.pi / 4.0)):
        result = build(corpus, load_genome(genome_path), renderer=renderer,
                       seed=7)
        left, right, bottom, top = _ink(result.outlines, "period")
        area = 0.0
        for polygon in flatten_contours(result.outlines["period"], sx=1.0,
                                        sy=1.0, flatness=1e-4):
            running = 0.0
            for index in range(len(polygon)):
                x0, y0 = polygon[index]
                x1, y1 = polygon[(index + 1) % len(polygon)]
                running += x0 * y1 - x1 * y0
            area += abs(running) / 2.0
        fill = area / ((right - left) * (top - bottom))
        assert fill == pytest.approx(expected, abs=0.02), genome_path.name


def test_no_shipped_body_shaves_the_dot_it_holds():
    """`$dot.width`'s body clause is a guarantee, never a policy.

    Its second clause -- a dot is drawn at the ratio OR as wide as its own
    body leaves room for, whichever is less -- is ARCHITECTURE §7.3's frame
    obligation, and it must never be the thing that decides a mark's width.
    While i's and j's bodies were stated too narrow it was: the clause shaved
    15.4 and 7.7 units off their dots in every build, and the corpus recorded
    the result as a design fact.  The population says otherwise, so this is
    the assertion that keeps the clause a guarantee: for every shipped genome
    and every mark that carries a `role: tittle` edge, the body admits the dot
    the genome asks for.

    Stated on the resolved skeleton, in the resolver's own terms (the dot's
    centreline axis, its body, and `$dot.width x stem`), so it fails for the
    reason it is about rather than for a rounding of the compiled outline.

    There is no exception for the exclamation mark.  It is CAP-framed (its own
    header says why -- the spacing engine samples the glyph over its frame's
    band), so while `$dot.width` multiplied the CAP stem its dot asked 1.0795
    of the point's, of which the body clause then trimmed 6.6 units back off.
    The population says the two marks are one size
    (`exclam_over_period_dot_width_ratio` 0.9894 over 72 faces, median exactly
    1.0000), so the number that was wrong there was the WEIGHT and not the
    box.  The dot device resolves its width from the LOWERCASE stem in every
    frame: one stem, one rule, every mark.

    Drawing the stacked tittle narrower than the point -- `$dot.tittle_ratio`
    on `i_tittle_over_period_width_ratio`'s 0.9245 -- is HELD and not in this
    tree, refused by the tier-2 population ratchet.  So there is exactly ONE
    width here, the point's, and the assertion says so: every dot in every
    shipped genome is `$dot.width x the LOWERCASE stem`, and every body
    admits it.
    """
    corpus = load_corpus(corpus_root())
    checked = 0
    for name in GENOMES:
        genome = load_genome(genome_root() / f"{name}.yaml")
        lc_stem = float(genome.weights["stem"])
        glyphs = resolve(corpus, genome, genome.seed)
        for glyph_name, glyph in sorted(glyphs.items()):
            # the dot device is measured in LOWERCASE stems in every frame
            assert float(glyph.style.dot_stem) == lc_stem, glyph_name
            for segment in glyph.segments:
                if segment.role != "tittle" or not segment.centerline:
                    continue
                xs = [point[0] for cubic in segment.centerline
                      for point in cubic]
                room = min(min(xs) - glyph.frame.body_left,
                           glyph.frame.body_right - max(xs))
                ratio = float(glyph.style.params["dot"]["width"])
                checked += 1
                assert 2.0 * room >= lc_stem * ratio - 1e-6, (
                    f"{name}/{glyph_name}/{segment.id}: the body leaves "
                    f"{2.0 * room:.2f} units for a dot of "
                    f"{lc_stem * ratio:.2f}")
    assert checked >= 5 * len(DOT_SHAPE_MARKS)


def test_the_cap_framed_marks_dot_is_the_periods_dot(shipped):
    """A cap-framed mark's dot is the point's dot, as an identity.

    A cap-framed host (the exclamation and question marks) draws its own
    strokes at `weights.cap_stem`, and while its dot went with them it was
    1.0795 of the point's on every grotesque house.  The population
    reads the two as one mark: `exclam_over_period_dot_width_ratio` 0.9894
    over 72 faces, median 1.0000.  The assertion is that identity, on the
    rendered ink, and it is stated for the CAP-framed marks specifically
    because they are the ones the frame used to move.
    """
    for name in GENOMES:
        genome = load_genome(genome_root() / f"{name}.yaml")
        result = shipped[name]
        left, right, _b, _t = _ink(result.outlines, "period")
        point = right - left
        # both marks carry their dot at the BASELINE and everything else well
        # above it, so the low band is the dot and nothing but the dot
        floor = 0.30 * float(genome.metrics["x_height"])
        for mark in ("exclam", "question"):
            xs = [p[0] for contour in result.outlines[mark] for cubic in contour
                  for p in cubic if p[1] < floor]
            width = max(xs) - min(xs)
            assert width == pytest.approx(point, abs=1.0), f"{name}/{mark}"
        assert float(genome.weights["cap_stem"]) > float(genome.weights["stem"])


def test_round_is_not_the_default(corpus):
    """Ruling 3's own condition: the form moves nothing that ships."""
    for name in GENOMES:
        genome = load_genome(genome_root() / f"{name}.yaml")
        assert "dot" not in genome.roles or "shape" not in genome.roles["dot"]
    from phene_type.schema.loader import base_params

    assert base_params()["dot"]["shape"] == "square"   # the base, not the registry


@pytest.mark.parametrize("renderer", ["grotesque", "monoline"])
def test_round_moves_only_the_dot_marks(renderer, round_dot_genome):
    """The round-dot genome proves the option without touching anything else."""
    corpus = load_corpus(corpus_root())
    square = build(corpus, load_genome(genome_root() / "neutral-grotesque.yaml"),
                   renderer=renderer, seed=7)
    round_ = build(corpus, load_genome(round_dot_genome),
                   renderer=renderer, seed=7)
    a = {glyph.name: glyph.contours for glyph in square.compiled}
    b = {glyph.name: glyph.contours for glyph in round_.compiled}
    moved = sorted(name for name in a if a[name] != b.get(name))
    assert moved == sorted(DOT_SHAPE_MARKS)


def test_the_round_dot_genome_is_the_shipped_genome_plus_one_line(
        round_dot_genome):
    """The built line lands as `roles.dot.shape` and changes nothing else."""
    import yaml

    shipped = yaml.safe_load((genome_root() / "neutral-grotesque.yaml")
                             .read_text(encoding="utf-8"))
    round_ = yaml.safe_load(round_dot_genome.read_text(encoding="utf-8"))
    assert "dot" not in shipped["roles"]
    assert round_["roles"].pop("dot") == {"shape": "round"}
    assert round_.pop("name") == "round-dot-fixture"
    shipped.pop("name")
    assert round_ == shipped


#: The genomes whose dot form follows its class's reading of
#: `period_dot_fill_ratio`, and the one that does not yet.  The humanist
#: class reads round (0.8616) and the shipped humanist draws square: its
#: builds await sign-off, and the change is not this rule's to
#: make silently -- it is recorded in docs/PLAN.md.
DOT_BY_CLASS = {"serif-slab": "serif", "serif-transitional": "serif",
                "neutral-grotesque": "sans/grotesque"}
DOT_HELD = {"humanist": "sans/humanist"}


def _class_dot_form(wide, klass):
    import measure_punctuation as mp

    verdicts = json.loads((Path(__file__).resolve().parents[1] / "refdata" / "wide"
                           / "verdicts.json").read_text(encoding="utf-8"))
    rows = verdicts["rows"] if isinstance(verdicts, dict) else verdicts
    row = next(r for r in rows if r["measure"] == "period_dot_fill_ratio")
    mean = row["classes"][klass]["mean"]
    if mp.FILL_ROUND[0] <= mean <= mp.FILL_ROUND[1]:
        return "round"
    if mean >= mp.FILL_SQUARE:
        return "square"
    return None


@pytest.mark.parametrize("name", sorted(DOT_BY_CLASS))
def test_the_dot_form_is_the_class_reading(wide, name):
    """`$dot.shape` is read off its class's mean `period_dot_fill_ratio`
    by the census's own fill bands (round 0.74-0.87, square >= 0.90): serif
    0.800 is round, grotesque 0.904 is square."""
    genome = load_genome(genome_path(name))
    form = _class_dot_form(wide, DOT_BY_CLASS[name])
    assert form is not None
    assert str((genome.roles.get("dot") or {}).get("shape", "square")) == form, name


def test_the_held_dot_form_is_still_held(wide):
    """The divergence stays visible: when the humanist takes its class's
    form this test goes red and moves the genome into DOT_BY_CLASS."""
    for name, klass in DOT_HELD.items():
        genome = load_genome(genome_root() / f"{name}.yaml")
        assert _class_dot_form(wide, klass) == "round"
        assert (genome.roles.get("dot") or {}).get("shape", "square") == "square", name


def test_the_serif_draft_period_measures_round(tmp_path):
    """Measured, not declared: the serif-slab build's period, read with the
    census's own instrument, lands in the round band its class reads."""
    import measure_punctuation as mp
    import measure_wide as mw
    from phene_type import api

    result = api.build(api.load_corpus(),
                       api.load_genome(genome_path("serif-slab")),
                       renderer="serif", seed=7, epoch=0)
    path = tmp_path / "serif-slab.otf"
    api.save_font(result.font, path)
    profile = mw.WideProfile(str(path), "ours", "serif", None)
    g = profile.g(".")
    ratio = mp.fill_ratio(g, g.bounds)
    assert mp.FILL_ROUND[0] <= ratio <= mp.FILL_ROUND[1], ratio
