"""Loader and validator tests (DESCRIPTION-SPEC §10, TEST-PLAN §h).

Every negative case the spec lists as an acceptance criterion appears here —
missing counter, degree/kind mismatch, unknown key, duplicate key, budget
overflow, non-collinear through-node, two-mouth aperture, unknown genome
parameter and a strong alternate-conflict violation — each asserted to fail
with a *precise* error, not merely to fail.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest

from phene_type.model.errors import SchemaError, ValidationError
from phene_type.schema.loader import (
    corpus_root,
    genome_root,
    load_corpus,
    load_genome,
    load_letter,
)
from phene_type.schema.validate import (
    BUDGET_PER_ALTERNATE,
    BUDGET_ROUND_LETTER,
    BUDGET_TOTAL_DEFAULTS,
    count_structural_lines,
    validate,
    validate_or_raise,
)

#: The early development set; kept because several tests still name the
#: letters whose defects motivated a rule.  The corpus itself is a-z, so
#: anything that asserts *coverage* asserts over the shipped corpus.
HOSTILE_SIX = ("a", "e", "g", "n", "o", "s")
#: The letter corpus: a-z, A-Z, digits, period + comma + space.
M4_CORPUS_SIZE = 65
#: The twenty-six authored marks and symbols, beside the letter corpus.
PUNCTUATION_ROUND = (
    "colon", "semicolon", "question", "exclam", "hyphen", "endash", "emdash",
    "quoteright", "quoteleft", "quotedblright", "quotedblleft", "apostrophe",
    "parenleft", "parenright",
    # Phase 8 batches 1 and 2: the two straight marks off the apostrophe's own
    # device, and the four single-line symbols.
    "quotedbl", "grave",
    "underscore", "bar", "slash", "backslash",
    # Phase 8 batch 3: the maths operators, the circumflex and the tilde.
    "plus", "equal", "less", "greater", "asciicircum", "asciitilde",
    # Phase 8 batch 4: the two fences and their mirrors.
    "bracketleft", "bracketright", "braceleft", "braceright",
    # Phase 8 batch 5: the number sign and the percent sign.
    "numbersign", "percent",
    # Phase 8 batch 6: the asterisk, the dollar sign, the at sign and the
    # ampersand.
    "asterisk", "dollar", "at", "ampersand",
)
CORPUS_SIZE = M4_CORPUS_SIZE + len(PUNCTUATION_ROUND)


@pytest.fixture(scope="session")
def corpus():
    return load_corpus()


@pytest.fixture(scope="session")
def neutral():
    return load_genome(genome_root() / "neutral-grotesque.yaml")


@pytest.fixture()
def sandbox(tmp_path: Path) -> Path:
    """A writable copy of the shipped corpus."""
    target = tmp_path / "corpus"
    shutil.copytree(corpus_root(), target)
    return target


def _codes(diagnostics) -> set[str]:
    return {d.code for d in diagnostics}


# ---------------------------------------------------------------------------
# positive: the shipped corpus loads and validates
# ---------------------------------------------------------------------------

def test_all_six_letters_load(corpus):
    """The shipped corpus is a-z A-Z 0-9 plus punctuation."""
    digits = ["zero", "one", "two", "three", "four", "five", "six", "seven",
              "eight", "nine"]
    expected = sorted([chr(code) for code in range(ord("a"), ord("z") + 1)]
                      + [chr(code) for code in range(ord("A"), ord("Z") + 1)]
                      + digits + ["period", "comma", "space"]
                      + list(PUNCTUATION_ROUND))
    assert sorted(corpus.characters) == expected
    assert len(corpus.characters) == CORPUS_SIZE
    assert corpus.characters["space"].advance_only
    for name in corpus.characters:
        if corpus.characters[name].advance_only:
            continue
        letter = corpus.characters[name]
        assert letter.default in letter.alternates
        for alternate in letter.alternates.values():
            assert alternate.edges


def test_alternate_structures_are_complete(corpus):
    assert sorted(corpus.characters["a"].alternates) == ["double_storey", "single_storey"]
    assert sorted(corpus.characters["g"].alternates) == ["double_storey", "single_storey"]
    assert corpus.characters["o"].alternates["plain"].nodes == {}
    assert corpus.characters["s"].alternates["plain"].edges["spine"].form == "s_curve"
    assert corpus.characters["n"].alternates["plain"].edges["arch"].via == "up"


def test_registry_and_identity_load(corpus):
    assert corpus.registry.has("shoulder", "spring")
    # The registry declares the freedom and its closed word set; the
    # WORD a house takes is `genomes/base.yaml`'s.
    assert corpus.registry.params["terminal"]["shear_reference"].values == (
        "auto", "perpendicular", "horizontal", "vertical")
    assert corpus.identity["s"]["plain"].aperture == 2
    assert corpus.identity["g"]["double_storey"].closed == 2
    # §14.4: the two story-coherence constraints are gone -- structurally
    # subsumed by tag selection, not relaxed.  One weak, tag-keyed advisory
    # is all that tags cannot express by themselves.
    assert [c.id for c in corpus.constraints] == ["tail-coherence-l-y"]


def test_shipped_corpus_validates_clean(corpus, neutral):
    assert validate(corpus, neutral) == ()


@pytest.mark.parametrize("name", ["neutral-grotesque", "test-single-storey",
                                  "test-double-storey"])
def test_shipped_genomes_validate(corpus, name):
    genome = load_genome(genome_root() / f"{name}.yaml")
    assert [d for d in validate(corpus, genome) if d.severity == "error"] == []


def test_budget_caps_hold(corpus, neutral):
    counts = {name: count_structural_lines(letter, letter.default)
              for name, letter in corpus.characters.items()}
    assert counts["o"] <= BUDGET_ROUND_LETTER
    assert max(counts.values()) <= BUDGET_PER_ALTERNATE
    assert sum(counts.values()) <= BUDGET_TOTAL_DEFAULTS


# ---------------------------------------------------------------------------
# negative: strict loading
# ---------------------------------------------------------------------------

def test_unknown_key_is_an_error(sandbox):
    path = sandbox / "lowercase" / "n.yaml"
    path.write_text(path.read_text().replace("width: dof(n@width)",
                                             "width: dof(n@width)\nsquareness: 0.4"))
    with pytest.raises(SchemaError, match="unknown key"):
        load_letter(path)


def test_unknown_nested_key_is_an_error(sandbox):
    path = sandbox / "lowercase" / "n.yaml"
    path.write_text(path.read_text().replace("        via: up",
                                             "        via: up\n        tension: 0.4"))
    with pytest.raises(SchemaError, match="unknown key"):
        load_letter(path)


def test_duplicate_key_is_an_error(sandbox):
    """pyyaml keeps the last value silently; the loader must refuse."""
    path = sandbox / "lowercase" / "n.yaml"
    path.write_text(path.read_text().replace("width: dof(n@width)",
                                             "width: dof(n@width)\nwidth: dof(a@width)"))
    with pytest.raises(SchemaError, match="duplicate key"):
        load_letter(path)


def test_duplicate_node_key_is_an_error(sandbox):
    path = sandbox / "lowercase" / "n.yaml"
    path.write_text(path.read_text().replace(
        "      arch.foot: {at: {h: right, v: bottom}}",
        "      arch.foot: {at: {h: right, v: bottom}}\n"
        "      arch.foot: {at: {h: axis(0.9), v: bottom}}"))
    with pytest.raises(SchemaError, match="duplicate key"):
        load_letter(path)


def test_unknown_enum_value_is_an_error(sandbox):
    path = sandbox / "lowercase" / "n.yaml"
    path.write_text(path.read_text().replace("        form: arch", "        form: swash"))
    with pytest.raises(SchemaError, match="expected one of"):
        load_letter(path)


def test_unparseable_placement_is_an_error(sandbox):
    path = sandbox / "lowercase" / "n.yaml"
    path.write_text(path.read_text().replace("v: axis($shoulder.spring)",
                                             "v: middle"))
    with pytest.raises(SchemaError, match="unknown placement value"):
        load_letter(path)


def test_malformed_param_reference_is_an_error(sandbox):
    path = sandbox / "lowercase" / "n.yaml"
    path.write_text(path.read_text().replace("v: axis($shoulder.spring)",
                                             "v: axis($spring)"))
    with pytest.raises(SchemaError, match="malformed parameter reference"):
        load_letter(path)


# ---------------------------------------------------------------------------
# negative: validation rules
# ---------------------------------------------------------------------------

def _mutate(sandbox: Path, letter: str, old: str, new: str):
    path = next(candidate for candidate in sorted(sandbox.rglob(f"{letter}.yaml"))
                if candidate.stem == letter)
    text = path.read_text()
    assert old in text, old
    path.write_text(text.replace(old, new))
    return load_corpus(sandbox)


def test_missing_counter_fails_identity(sandbox):
    corpus = _mutate(sandbox, "n",
                     "    counters:\n"
                     "      inner: {type: open, bounds: [stem, arch], "
                     "opening: [stem.foot, arch.foot], faces: down}",
                     "    counters: {}")
    diagnostics = validate(corpus)
    assert "identity-counters" in _codes(diagnostics)


def test_degree_kind_mismatch_is_an_error(sandbox):
    corpus = _mutate(sandbox, "n", "spring:    {junction: branch",
                     "spring:    {junction: cross")
    diagnostics = validate(corpus)
    assert "degree-mismatch" in _codes(diagnostics)
    assert any("implies degree 4" in d.message for d in diagnostics)


def test_junction_on_a_terminal_is_an_error(sandbox):
    corpus = _mutate(sandbox, "n", "arch.foot: {at:",
                     "arch.foot: {junction: joint, at:")
    assert "junction-on-terminal" in _codes(validate(corpus))


def test_missing_junction_on_a_degree_two_node_is_an_error(sandbox):
    corpus = _mutate(sandbox, "e", "bar.right: {junction: joint, at:",
                     "bar.right: {at:")
    assert "missing-junction" in _codes(validate(corpus))


def test_non_collinear_through_node_is_an_error(sandbox):
    # located by its key, not by a copy of its coordinates: H's placements are
    # measured data and move whenever the corpus is re-measured.  H's
    # bar.l is chosen because it still AUTHORS both axes on its stem -- the
    # check is retired for derived values and retained here, which is exactly
    # the split the spec asks for.
    path = sandbox / "uppercase" / "H.yaml"
    line = next(l for l in path.read_text().splitlines()
                if l.strip().startswith("bar.l:"))
    corpus = _mutate(sandbox, "H", line,
                     "      bar.l:  {junction: tee, at: {h: centre, v: axis(0.53)}}")
    diagnostics = validate(corpus)
    assert "non-collinear-through" in _codes(diagnostics)


def test_collinearity_is_retired_for_a_derived_through_node(sandbox):
    """§3.1: a derivation makes drift impossible, so there is nothing to police."""
    path = sandbox / "uppercase" / "A.yaml"
    line = next(l for l in path.read_text().splitlines()
                if l.strip().startswith("bar.l:"))
    corpus = _mutate(sandbox, "A", line,
                     "      bar.l: {junction: tee, at: {h: on(down), v: axis(0.35)}}")
    assert "non-collinear-through" not in _codes(validate(corpus))


def test_two_mouth_aperture_is_an_error(sandbox):
    corpus = _mutate(sandbox, "s", "opening: [start], faces: right",
                     "opening: [start, end], faces: right")
    assert "aperture-arity" in _codes(validate(corpus))


def test_unknown_edge_in_bounds_is_an_error(sandbox):
    corpus = _mutate(sandbox, "o", "bounds: [bowl]", "bounds: [stem]")
    assert "unknown-edge" in _codes(validate(corpus))


def test_budget_overflow_is_an_error(sandbox):
    path = sandbox / "lowercase" / "n.yaml"
    padding = "\n".join(f"      pad{index}: {{at: {{h: centre, v: centre}}}}"
                        for index in range(BUDGET_PER_ALTERNATE))
    path.write_text(path.read_text().replace(
        "      arch.foot: {at: {h: right, v: bottom}}",
        "      arch.foot: {at: {h: right, v: bottom}}\n" + padding))
    corpus = load_corpus(sandbox)
    diagnostics = validate(corpus)
    assert "budget-overflow" in _codes(diagnostics)
    assert any("exceeds the cap" in d.message for d in diagnostics)


def test_unknown_genome_param_is_an_error(corpus, tmp_path):
    path = tmp_path / "bad.yaml"
    text = (genome_root() / "neutral-grotesque.yaml").read_text()
    # The shipped genomes are GENERATED, so a fixture
    # may not key on a hand-written line's exact spelling.  It renames the
    # dial by its KEY, one line at a time, which is what the test is about.
    path.write_text(_rename_dial(text, "squareness", "roundness"))
    genome = load_genome(path)
    diagnostics = validate(corpus, genome)
    assert "unknown-genome-param" in _codes(diagnostics)
    assert any("$bowl.roundness" in d.message for d in diagnostics)


def _with_terminal_roles(tmp_path, filename: str, block: str):
    """neutral-grotesque plus entries in its `terminal_roles:` block, for the
    negatives (the block already holds the s's square cut on `spine`)."""
    path = tmp_path / filename
    text = (genome_root() / "neutral-grotesque.yaml").read_text()
    header, _, entries = block.partition("\n")
    assert header == "terminal_roles:" and text.count("\nterminal_roles:\n") == 1
    path.write_text(text.replace("\nterminal_roles:\n",
                                 "\nterminal_roles:\n" + entries + "\n", 1))
    return path


def test_terminal_roles_rejects_a_role_no_stroke_can_carry(tmp_path):
    """The KEY set is the 13 anatomy roles, closed by the loader.

    A role name a segment cannot carry would overlay nothing at all,
    which is a typo wearing a scope's clothes."""
    path = _with_terminal_roles(tmp_path, "bad-role.yaml",
                                "terminal_roles:\n"
                                "  aperture: {angle: 0}")
    with pytest.raises(SchemaError, match="unknown stroke role"):
        load_genome(path)


def test_terminal_roles_rejects_a_param_the_registry_does_not_define(
        corpus, tmp_path):
    """...and the VALUE set is `terminal`'s own registry entries, so
    corpus/params.yaml stays the only place a parameter name lives."""
    path = _with_terminal_roles(tmp_path, "bad-param.yaml",
                                "terminal_roles:\n"
                                "  stem: {cut_refernce: auto}")
    genome = load_genome(path)                       # the KEY is fine
    diagnostics = validate(corpus, genome)
    assert "unknown-genome-param" in _codes(diagnostics)
    assert any("$terminal.cut_refernce" in d.message for d in diagnostics)
    from phene_type.model.errors import ResolveError
    from phene_type.resolver.params import terminal_role_overlays
    with pytest.raises(ResolveError, match="terminal_roles.stem"):
        terminal_role_overlays(corpus.registry, genome)


def test_terminal_roles_rejects_a_value_outside_the_enum(corpus, tmp_path):
    path = _with_terminal_roles(tmp_path, "bad-value.yaml",
                                "terminal_roles:\n"
                                "  stem: {shear_reference: sideways}")
    diagnostics = validate(corpus, load_genome(path))
    assert "bad-genome-param" in _codes(diagnostics)


def test_a_genome_without_terminal_roles_carries_an_empty_overlay():
    """The fallback, as a fact about the type rather than about one file:
    every sans genome but the humanist declares one role only, the
    lowercase s's spine cut square (2026-12-05), with the cap-frame spines
    put back on the face-level cut, and an empty overlay is what leaves
    every other role byte-free for them.

    `reference-fit` is retired, so the list is three and not four.  It is
    written from every genome in the tree, shipped or draft, read by name
    through the loader and kept by its own `serif:` flag, rather than by
    hand or by directory, so the next retirement or promotion does not need
    this line edited again.  A serif genome states its own terminal forms.
    """
    from conftest import every_genome, genome_path

    sans = [name for name in every_genome()
            if not load_genome(genome_path(name)).serif]
    assert "humanist" in sans and len(sans) >= 2, sans
    for name in sans:
        if name == "humanist":
            continue
        genome = load_genome(genome_path(name))
        assert genome.terminal_roles == {
            "spine": {"shear_reference": "perpendicular", "angle": 0}}
        assert genome.cap_terminal_roles == {
            "spine": {"shear_reference": "auto", "angle": 0}}
    humanist = load_genome(genome_path("humanist"))
    assert humanist.terminal_roles["stem"] == {"shear_reference": "auto",
                                               "angle": 0}
    assert humanist.terminal_roles["bowl"] == {"shear_reference": "perpendicular",
                                               "angle": 14}


def _rename_dial(text: str, old: str, new: str) -> str:
    """Rename one dial KEY in a genome file, leaving its value and comment.

    The generated genomes carry a derivation comment
    after every dial, so a fixture that wants "the same genome with one key
    misspelled" has to say so by key rather than by matching a whole line.
    """
    out = []
    done = False
    for line in text.splitlines(keepends=True):
        head = line.split(":", 1)[0]
        if not done and head.strip() == old and not head.lstrip().startswith("#"):
            line = line.replace(f"{old}:", f"{new}:", 1)
            done = True
        out.append(line)
    assert done, f"no dial named {old!r} in the genome"
    return "".join(out)


def test_unknown_width_name_is_an_error(corpus, tmp_path):
    path = tmp_path / "bad.yaml"
    text = (genome_root() / "neutral-grotesque.yaml").read_text()
    # `o@width` is o's own width dof.
    path.write_text(_rename_dial(text, "o@width", "circular"))
    assert "unknown-width" in _codes(validate(corpus, load_genome(path)))


def test_proportion_is_a_load_error_naming_width(sandbox):
    """The retired key refuses by name rather than as an unknown key."""
    path = sandbox / "lowercase" / "n.yaml"
    path.write_text(path.read_text().replace("width: dof(n@width)",
                                             "proportion: body_13"))
    with pytest.raises(SchemaError, match="GR-7 retired"):
        load_letter(path)


def _with_alternates(tmp_path, filename: str, block: str) -> object:
    """neutral-grotesque with its `alternates:` line swapped for ``block``.

    Written as a line rewrite rather than a literal swap of `alternates: []`:
    a render review had that genome assert
    `[straight_tail]`, and three §14.4 tests below were silently
    replacing a string that no longer existed -- they would have gone on
    "passing" against an unmodified genome.
    """
    path = tmp_path / filename
    text = (genome_root() / "neutral-grotesque.yaml").read_text()
    swapped, count = re.subn(r"^alternates: .*$", block, text, count=1,
                             flags=re.MULTILINE)
    assert count == 1, "neutral-grotesque has no `alternates:` line to swap"
    path.write_text(swapped)
    return path


def test_the_weak_advisory_still_warns_on_its_tags(corpus, tmp_path):
    """§14.4: tail-coherence-l-y, re-pinned on `[tailed, straight_tail]`."""
    genome = load_genome(_with_alternates(tmp_path, "clash.yaml",
                                        "alternates: [tailed, straight_tail]"))
    diagnostics = validate(corpus, genome)
    assert "alternate-conflict" in _codes(diagnostics)
    weak = [d for d in diagnostics if d.code == "alternate-conflict"]
    assert [d.severity for d in weak] == ["warning"]
    assert "tail-coherence-l-y" in weak[0].message
    # weak means it BUILDS: a taste failure is not a topology failure
    validate_or_raise(corpus, genome)


def test_a_letter_keyed_alternates_map_is_refused_outright(tmp_path):
    """§14.4/§13.0.2: the genome schema admits no glyph-named key (F9c)."""
    path = _with_alternates(tmp_path, "identity-keyed.yaml",
                          "alternates:\n  a: single_storey")
    with pytest.raises(SchemaError, match="LIST of style tags"):
        load_genome(path)


def test_the_illegal_story_mixture_cannot_be_expressed(corpus, tmp_path):
    """The strong constraint's replacement: ambiguity, caught before it runs."""
    genome = load_genome(_with_alternates(
        tmp_path, "both.yaml", "alternates: [single_storey, double_storey]"))
    codes = _codes(validate(corpus, genome))
    assert "ambiguous-alternate-tags" in codes
    with pytest.raises(ValidationError, match="ambiguous"):
        validate_or_raise(corpus, genome)


def test_weak_alternate_conflict_violation_is_a_warning(corpus, tmp_path):
    path = tmp_path / "weak.yaml"
    text = (genome_root() / "neutral-grotesque.yaml").read_text()
    path.write_text(text.replace("  g: single_storey", "  g: binocular"))
    genome = load_genome(path)
    diagnostics = validate(corpus, genome)
    weak = [d for d in diagnostics if d.code == "alternate-conflict"]
    assert weak == [] or all(d.severity == "warning" for d in weak)
    validate_or_raise(corpus, genome)


def test_unsolvable_spacing_is_an_error(corpus, tmp_path):
    path = tmp_path / "bad.yaml"
    text = (genome_root() / "neutral-grotesque.yaml").read_text()
    path.write_text(text.replace("  area: 0.14  ", "  area: 0.99  "))
    assert "spacing-unsolvable" in _codes(validate(corpus, load_genome(path)))


def test_loop_edge_with_endpoints_is_an_error(sandbox):
    corpus = _mutate(sandbox, "o", "bowl: {role: bowl, form: ring}",
                     "bowl: {role: bowl, form: ring, from: x, to: y}")
    assert "loop-endpoints" in _codes(validate(corpus))


# ---------------------------------------------------------------------------
# v2.1.1 -- frame tokens (the five-word vocabulary)
# ---------------------------------------------------------------------------

def test_frame_tokens_parse_to_their_frame_numbers():
    """v2.1.1: a token is the numeral's exact synonym -- same kind, same
    number -- with the authored word kept as the source."""
    from phene_type.model.placement import parse_placement

    for text, axis, number in (("left", "h", 0.0), ("right", "h", 1.0),
                               ("bottom", "v", 0.0), ("top", "v", 1.0)):
        value = parse_placement(text, axis=axis, where="test")
        assert value.kind == "number"
        assert value.number == number
        assert value.source == text
    centre = parse_placement("centre", axis="h", where="test")
    assert centre.kind == "centre" and centre.number == 0.5


def test_a_frame_token_on_the_wrong_axis_is_refused():
    """`left` names an h position; writing it on v is always a mistake."""
    from phene_type.model.placement import parse_placement

    for text, axis in (("left", "v"), ("right", "v"),
                       ("top", "h"), ("bottom", "h"),
                       ("left", "tangent")):
        with pytest.raises(SchemaError, match="cannot be used on"):
            parse_placement(text, axis=axis, where="test")


def test_a_landmark_may_not_take_a_frame_token_name():
    """The tokens joined RESERVED_NAMES: a landmark called `top` would shadow
    a word that already places."""
    from phene_type.schema.loader_constructs import load_landmarks

    with pytest.raises(SchemaError, match="already names a placement"):
        load_landmarks({"top": {"v": 0.85}}, where="landmarks")


def test_a_star_is_the_one_kind_stated_as_a_minimum(sandbox):
    """`star` means five or more strokes at one point (ARCHITECTURE §5.1).

    Every other kind implies an exact degree; a star's sentence is a count,
    so x's crossing declared a star is still a `degree-mismatch` (four is
    not five or more), and the message says so as a minimum.
    """
    corpus = _mutate(sandbox, "x", "cross: {junction: cross",
                     "cross: {junction: star")
    diagnostics = validate(corpus)
    assert "degree-mismatch" in _codes(diagnostics)
    assert any("degree 5 or more, node has 4" in d.message for d in diagnostics)
