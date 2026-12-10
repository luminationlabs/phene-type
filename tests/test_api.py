"""The public Python API: the stability contract, and a pipeline run through it.

Two things are gated here.

**The contract.**  ``docs/API.md`` §3 says a name is public if and only if it
is in ``phene_type.api.__all__``, and that a public name is never removed or
renamed silently.  :func:`test_api_surface_is_exactly_the_documented_set` pins
the set, so removing or renaming one fails this test and the removal has to be
argued rather than noticed later by a user.  Adding is always allowed — and
still has to come through here, deliberately.

**Sufficiency.**  Everything below imports ``phene_type.api`` and nothing else
from the project, runs from a temporary working directory the way an installed
user would, and takes the corpus all the way to a compiled OTF and a soft-IoU
measurement.  If this file can do it, a third party can.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from phene_type import api
from phene_type.schema.loader import corpus_root

#: Every public name, pinned.  See the module docstring: this list is the
#: contract of ``docs/API.md`` §3 turned into a test.
PUBLIC_SURFACE = {
    # loading -- strata 1-3 in
    "load_corpus", "load_genome", "load_axes", "shipped_genomes",
    "preview_genomes",
    # checking
    "validate", "format_diagnostics",
    # the pipeline -- a font out
    "resolve", "build", "save_font", "to_svg_path",
    # genomes -- what the dials are, and turning them
    "describe_genome", "Dial",
    # renderers -- the renderer tier, pluggable.  `renderers` is a callable
    # namespace: `renderers()` is the registry and `renderers.edge_profile`,
    # `.PROFILE_ROWS` and `.DEFAULT_BAND` are the renderer author's three.
    "Renderer", "register_renderer", "renderers",
    # measuring -- against the reference measurements
    "evaluate", "evaluate_skeleton", "glyph_shape", "compare_glyphs",
    # types
    "BuildResult", "Contour", "Corpus", "CubicSegment", "Diagnostic",
    "EdgeProfile", "GateReport", "Genome", "GlyphShape", "Point",
    "RenderedGlyph", "ResolveResult", "ResolvedGlyph", "ShapeComparison",
    "SkeletonReport",
    "PheneTypeError", "UnsupportedTerminal", "ContractError", "FrameError",
    "NotScoredError",
    # constants
    "__version__",
}


# ---------------------------------------------------------------------------
# 1. the stability contract
# ---------------------------------------------------------------------------

def test_api_surface_is_exactly_the_documented_set():
    """``__all__`` is the contract, so it may only change on purpose."""
    assert set(api.__all__) == PUBLIC_SURFACE
    assert len(api.__all__) == len(set(api.__all__)), "duplicate in __all__"


def test_every_exported_name_exists_and_is_documented():
    """A name in ``__all__`` that is not there, or has no docstring, is a lie."""
    for name in api.__all__:
        assert hasattr(api, name), f"{name} is exported but not defined"
        value = getattr(api, name)
        if callable(value) or isinstance(value, type):
            assert (value.__doc__ or "").strip(), f"{name} has no docstring"


@pytest.mark.release
def test_the_docs_list_the_same_surface():
    """``docs/API.md`` names every export; a doc that omits one is stale."""
    text = (Path(__file__).resolve().parents[1] / "docs" / "API.md").read_text(
        encoding="utf-8")
    missing = [name for name in PUBLIC_SURFACE if name not in text]
    assert not missing, f"docs/API.md does not mention {missing}"


def test_importing_phene_type_stays_cheap():
    """``import phene_type`` costs a version string, not the whole toolchain.

    ``src/phene_type/__init__.py`` deliberately imports nothing, so that a caller who
    only wants ``__version__`` does not pay for fontTools, numpy, Pillow and
    skia-pathops.  The check runs in a subprocess because this one has already
    imported everything.
    """
    code = ("import sys, phene_type; "
            "print(phene_type.__version__); "
            "print(sorted(m for m in ('fontTools', 'numpy', 'PIL', "
            "'pathops', 'yaml') if m in sys.modules))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True,
                         text=True, check=True).stdout.split("\n")
    assert out[0] == api.__version__
    assert out[1] == "[]", f"import phene_type pulled in {out[1]}"


def test_the_docstring_examples_actually_run():
    """The docstrings are the reference documentation, so they are executed."""
    import doctest

    result = doctest.testmod(api, verbose=False, raise_on_error=False)
    assert result.attempted > 0, "no doctests found in phene_type.api"
    assert result.failed == 0


def test_the_version_matches_the_packaging_metadata():
    """``docs/API.md`` §3 item 5: ``__version__`` and pyproject are one string."""
    pyproject = (Path(__file__).resolve().parents[1] / "pyproject.toml"
                 ).read_text(encoding="utf-8")
    assert f'version = "{api.__version__}"' in pyproject


def test_the_readme_states_the_version():
    """The README's opening names the version the tree carries, so it cannot
    describe an unreleased tree as the last release."""
    readme = (Path(__file__).resolve().parents[1] / "README.md"
              ).read_text(encoding="utf-8")
    lede = readme[:readme.index("## Install")]
    assert f"**{api.__version__}**" in lede
    if ".dev" in api.__version__:
        assert "unreleased" in lede


# ---------------------------------------------------------------------------
# 2. the whole pipeline, from a temporary directory, through the API alone
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """corpus -> genome -> resolved -> rendered -> compiled, once."""
    workdir = tmp_path_factory.mktemp("as-a-user")
    corpus = api.load_corpus()
    genome = api.load_genome("neutral-grotesque")
    return workdir, corpus, genome, api.build(corpus, genome,
                                              renderer="monoline", seed=7)


def test_the_public_surface_takes_a_corpus_to_a_font(built, monkeypatch):
    """The release-gate walk: descriptions in, an OTF on disk, a score out."""
    workdir, corpus, genome, result = built
    monkeypatch.chdir(workdir)

    # the corpus and the ledger -- the shipped corpus resolves with no
    # argument at all
    described = [path for path in corpus_root().rglob("*.yaml")
                 if path.parent != corpus_root()]
    assert len(corpus.characters) == len(described)
    # the genomes -- by name, with no knowledge of where genomes live
    assert genome.name == "neutral-grotesque"
    assert "neutral-grotesque" in api.shipped_genomes()

    # the rule set: no errors on the shipped corpus
    diagnostics = api.validate(corpus, genome)
    assert [d for d in diagnostics if d.severity == "error"] == []

    # resolved -- and the warnings are handed back, never swallowed
    resolved = api.resolve(corpus, genome, seed=7)
    assert set(resolved.advance_only) == {"space"}
    assert set(resolved.glyphs) == set(corpus.characters) - {"space"}
    assert isinstance(resolved.diagnostics, tuple)

    # rendered
    assert set(result.rendered) == set(resolved.glyphs)
    assert all(drawn.contours for name, drawn in result.rendered.items()
               if result.outlines[name])
    assert all(profile.rows == api.renderers.PROFILE_ROWS
               for profile in (d.profiles for d in result.rendered.values()))

    # compiled: every character, drawn or advance-only; .notdef is one more
    assert len(result.compiled) == len(corpus.characters)
    assert len(result.font.getGlyphOrder()) == len(corpus.characters) + 1
    assert result.font.getGlyphOrder()[0] == ".notdef"

    # written, as a user would, into the working directory
    written = api.save_font(result.font, Path("out") / "phene_type.otf")
    assert written.is_file()
    with open(written, "rb") as handle:
        assert handle.read(4) == b"OTTO", "not a CFF-flavoured OpenType file"

    # measured -- soft IoU, with no reference fonts anywhere near this directory
    n = api.glyph_shape(result, "n")
    assert api.compare_glyphs(n, n).iou == 1.0
    other = api.build(corpus, api.load_genome("humanist"),
                      renderer="monoline", seed=7)
    across = api.compare_glyphs(n, api.glyph_shape(other, "n"))
    assert 0.0 < across.iou < 1.0
    assert across.hd95 > 0.0


def test_evaluate_is_honest_when_the_reference_faces_are_absent(built,
                                                                monkeypatch):
    """§a needs the reference measurements, which are never distributed;
    §b runs regardless."""
    workdir, _corpus, _genome, result = built
    monkeypatch.chdir(workdir)
    report = api.evaluate(result)              # looks for ./refdata, finds none
    assert report.references == ()
    assert report.shape == {}
    assert report.junctions.get("count", 0) > 0
    assert report.genome == "neutral-grotesque"
    assert report.renderer == "monoline"


def test_load_genome_takes_a_path_as_well_as_a_name(built, tmp_path):
    """A genome of your own is a file path; the CLI's private helper, made public."""
    _workdir, _corpus, genome, _result = built
    # The shipped genomes are the style tier, `genomes/shipped/`, no longer
    # package data -- ask the loader where they are rather than assuming they
    # sit beside `api.py`.
    from phene_type.schema.loader import genome_root

    source = genome_root() / "humanist.yaml"
    copy = tmp_path / "mine.yaml"
    copy.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    assert api.load_genome(copy).name == api.load_genome("humanist").name
    # a name nobody ships is a missing FILE, and says so -- see docs/API.md §4
    with pytest.raises(FileNotFoundError):
        api.load_genome("no-such-genome")


def test_diagnostics_render_without_reaching_into_the_package(built):
    """``format_diagnostics`` is public because every consumer would rewrite it."""
    _workdir, corpus, genome, _result = built
    assert api.format_diagnostics(()) == ""
    findings = api.validate(corpus, genome)
    rendered = api.format_diagnostics(findings)
    assert isinstance(rendered, str)


# ---------------------------------------------------------------------------
# 3. the CLI is written against the API -- the sufficiency proof, as a gate
# ---------------------------------------------------------------------------

def test_the_cli_reaches_the_pipeline_only_through_the_public_api():
    """``validate``/``build``/``eval``/``eval-skeletons`` go through the API.

    ``docs/API.md`` §2: the three curation subcommands (``lint``, ``evidence``,
    ``ledger``) import ``phene_type.schema`` on purpose and say so; the four
    pipeline subcommands may not.  The day one of them reaches past the API is
    the day the API stopped being sufficient, and that should fail here rather
    than be discovered by a user.
    """
    source = (Path(api.__file__).resolve().parent / "cli.py").read_text(
        encoding="utf-8")
    forbidden = (
        "from phene_type.build.driver import",
        "from phene_type.build.otf import",
        "from phene_type.resolver.resolve import",
        "from phene_type.schema.validate import",
        "from phene_type.schema.loader import load_corpus",
        "from phene_type.schema.loader import genome_root",
    )
    assert [line for line in forbidden if line in source] == []
    # the ONE documented internal import, kept for the --corpus help string
    assert "from phene_type.schema.loader import corpus_root" in source


# ---------------------------------------------------------------------------
# 3. validation levels — building from descriptions that are not this project's
# ---------------------------------------------------------------------------
#
# `validate=` splits the rule set in two.  The STRUCTURAL rules say a
# description is well formed — known keys, nodes and edges resolve, the
# placement grammar parses, counters are bounded, the genome names
# registry-known parameters — and without them the resolver crashes or draws
# nonsense.  The AUTHORSHIP rules are this project's own discipline: no
# authored magnitude, an evidence row behind every degree of freedom, ledger
# integrity, identity purity, the coarse-literal lint, the line budget.  A
# third party with hand-written letters keeps the first set and drops the
# second; the shipped corpus passes both, and must build the same either way.

#: One hand-written letter: l's stem, with its top placed by a numeral.  It is
#: a well-formed description — the grammar parses it, the graph resolves, the
#: resolver draws it — and an authorship violation, because a description of
#: this project's carries no magnitudes.
HAND_WRITTEN_TOP = "top:  {at: {h: centre, v: 'axis(0.93)'}}"
SHIPPED_TOP = "top:  {at: {h: centre, v: ascender}}"


@pytest.fixture(scope="module")
def own_descriptions(tmp_path_factory):
    """A corpus directory of our own, with one letter written by hand."""
    import shutil

    shipped = api.load_corpus()
    root = Path(shipped.characters["l"].source_path).parent.parent
    mine = tmp_path_factory.mktemp("own-descriptions") / "corpus"
    shutil.copytree(root, mine)
    letter = mine / "lowercase" / "l.yaml"
    text = letter.read_text(encoding="utf-8")
    assert SHIPPED_TOP in text
    letter.write_text(text.replace(SHIPPED_TOP, HAND_WRITTEN_TOP),
                      encoding="utf-8")
    return mine


def test_full_validation_refuses_a_hand_written_magnitude(own_descriptions):
    corpus = api.load_corpus(own_descriptions)
    genome = api.load_genome("neutral-grotesque")

    with pytest.raises(Exception) as caught:
        api.build(corpus, genome, renderer="monoline")
    errors = [d for d in getattr(caught.value, "diagnostics", ())
              if d.severity == "error"]
    assert errors, "the default level reports the magnitude as an error"
    # both halves of the no-magnitudes gate see it: the walk of the loaded
    # model, and the corpus-wide textual sweep
    assert {"description-magnitude", "residual-numeric"} <= {d.code for d in errors}


@pytest.mark.parametrize("level", ["structural", "none"])
def test_a_hand_written_corpus_builds_below_full(own_descriptions, level):
    corpus = api.load_corpus(own_descriptions)
    genome = api.load_genome("neutral-grotesque")

    result = api.build(corpus, genome, renderer="monoline", validate=level)

    assert len(result.compiled) == len(corpus.characters)
    assert result.outlines["l"], "the hand-written letter draws"


def test_the_levels_agree_on_the_shipped_corpus(built):
    """Relaxing validation changes what is CHECKED and never what is DRAWN."""
    _, corpus, genome, _ = built
    reference = api.build(corpus, genome, renderer="monoline", seed=7,
                          validate="full")
    sample = ("a", "e", "o", "l", "M")

    for level in ("structural", "none"):
        other = api.build(corpus, genome, renderer="monoline", seed=7,
                          validate=level)
        for name in sample:
            assert other.outlines[name] == reference.outlines[name], name
        assert ([g.advance for g in other.compiled]
                == [g.advance for g in reference.compiled])


def test_an_unknown_validation_level_is_refused(built):
    _, corpus, genome, _ = built

    with pytest.raises(ValueError, match="validate must be one of"):
        api.build(corpus, genome, renderer="monoline", validate="lenient")


def test_structural_still_refuses_a_broken_description(own_descriptions,
                                                       tmp_path):
    """"structural" is not "none": a dangling edge is still an error."""
    import shutil

    broken = tmp_path / "corpus"
    shutil.copytree(own_descriptions, broken)
    letter = broken / "lowercase" / "l.yaml"
    letter.write_text(
        letter.read_text(encoding="utf-8")
        .replace("stem: {role: stem, form: line, from: top, to: foot}",
                 "stem: {role: stem, form: line, from: top, to: nowhere}"),
        encoding="utf-8")
    corpus = api.load_corpus(broken)
    genome = api.load_genome("neutral-grotesque")

    with pytest.raises(Exception) as caught:
        api.build(corpus, genome, renderer="monoline", validate="structural")
    assert any(d.code == "unknown-node"
               for d in getattr(caught.value, "diagnostics", ()))


# ---------------------------------------------------------------------------
# 4. a glyph subset, an SVG path, a genome's dials
# ---------------------------------------------------------------------------

def test_one_glyph_builds_on_its_own_and_quickly(built):
    """``glyphs=`` is what makes the API usable while you are drawing.

    One character resolves, renders, spaces and compiles by itself, and the
    OTF that comes out opens as a font -- the whole point being that you do
    not pay for seventy-eight others to look at one.
    """
    import io
    import time

    from fontTools.ttLib import TTFont

    _, corpus, genome, _ = built

    start = time.perf_counter()
    result = api.build(corpus, genome, renderer="monoline", seed=7,
                       glyphs=["a"])
    elapsed = time.perf_counter() - start

    assert sorted(result.outlines) == ["a"]
    assert sorted(result.resolved) == ["a"]
    assert result.outlines["a"], "the one glyph asked for has ink"
    # Against the whole font built here and now, not against a stopwatch: a
    # fixed limit measures the machine (a shared CI runner took 1.12s where a
    # desktop takes 0.22s), and the claim is the saving.
    start = time.perf_counter()
    api.build(corpus, genome, renderer="monoline", seed=7)
    whole = time.perf_counter() - start
    assert elapsed < whole / 4, (
        f"a one-glyph build took {elapsed:.2f}s against {whole:.2f}s for "
        f"the whole font")

    stream = io.BytesIO()
    result.font.save(stream)
    stream.seek(0)
    reopened = TTFont(stream)
    assert "a" in reopened.getGlyphOrder()
    assert reopened["hmtx"]["a"][0] > 0


def test_a_glyph_subset_kerns_only_over_the_pairs_it_has(built):
    """Spacing and kerning follow the subset; one glyph has no pairs."""
    _, corpus, genome, _ = built

    one = api.build(corpus, genome, renderer="monoline", seed=7, glyphs=["a"])
    two = api.build(corpus, genome, renderer="monoline", seed=7,
                    glyphs=["a", "v"])

    assert set(one.spacing) == {"a"}
    assert one.kerning is None or not one.kerning.pair_kerns
    assert set(two.spacing) == {"a", "v"}


def test_resolve_takes_the_same_filter_and_refuses_an_unknown_name(built):
    _, corpus, genome, _ = built

    assert sorted(api.resolve(corpus, genome, glyphs=["a", "question"]).glyphs) \
        == ["a", "question"]
    with pytest.raises(Exception, match="the corpus does not describe"):
        api.resolve(corpus, genome, glyphs=["not-a-character"])


def test_the_whole_build_is_what_it_was_before_the_filter_existed(built):
    """``glyphs=None`` is the old path exactly, charstring for charstring."""
    _, corpus, genome, result = built

    same = api.build(corpus, genome, renderer="monoline", seed=7, glyphs=None)

    assert set(same.outlines) == set(result.outlines)
    for name in sorted(same.outlines):
        assert same.outlines[name] == result.outlines[name], name
    assert ([g.advance for g in same.compiled]
            == [g.advance for g in result.compiled])


def test_to_svg_path_round_trips_a_square_and_a_circle(built):
    """M/C/Z, y-up font units, one subpath per contour."""
    square = (((0.0, 0.0), (0.0, 0.0), (10.0, 0.0), (10.0, 0.0)),
              ((10.0, 0.0), (10.0, 0.0), (10.0, 10.0), (10.0, 10.0)),
              ((10.0, 10.0), (10.0, 10.0), (0.0, 10.0), (0.0, 10.0)),
              ((0.0, 10.0), (0.0, 10.0), (0.0, 0.0), (0.0, 0.0)))
    k = 0.5523
    circle = (((1.0, 0.0), (1.0, k), (k, 1.0), (0.0, 1.0)),
              ((0.0, 1.0), (-k, 1.0), (-1.0, k), (-1.0, 0.0)),
              ((-1.0, 0.0), (-1.0, -k), (-k, -1.0), (0.0, -1.0)),
              ((0.0, -1.0), (k, -1.0), (1.0, -k), (1.0, 0.0)))

    drawn = api.to_svg_path([square])
    assert drawn.startswith("M 0 0 ")
    assert drawn.endswith(" Z")
    assert drawn.count("C ") == 4
    assert drawn.count("M ") == drawn.count("Z") == 1

    rounded = api.to_svg_path([circle], precision=3)
    assert rounded.count("C ") == 4
    assert "0.552" in rounded and "-0.552" in rounded

    both = api.to_svg_path([square, circle])
    assert both.count("M ") == both.count("Z") == 2

    # and the real thing: a built glyph's outlines serialise whole
    _, _corpus, _genome, result = built
    path = api.to_svg_path(result.outlines["o"])
    assert path.count("M ") == len(result.outlines["o"]) >= 2   # ring + counter
    assert set(part[0] for part in path.split() if part[0].isalpha()) <= {
        "M", "C", "Z"}


def test_describe_genome_reports_every_dial_and_the_bands_it_has(built):
    _, corpus, genome, _ = built

    dials = api.describe_genome(genome, corpus=corpus)

    paths = {dial.path for dial in dials}
    assert paths == set(genome.paths())
    assert "metrics.x_height" in paths
    assert any(path.startswith("tunables.") for path in paths)

    x_height = next(d for d in dials if d.path == "metrics.x_height")
    assert x_height.kind == "metrics"
    assert x_height.value == genome.metrics["x_height"]

    banded = [d for d in dials if d.low is not None]
    assert banded, "the shipped corpus binds bands to at least some dials"
    for dial in banded:
        assert dial.low <= dial.high
    tunable = next(d for d in banded if d.kind == "tunables")
    assert tunable.neutral is not None
    assert dial_is_within(tunable)


def test_a_converted_binding_reports_its_band_in_the_dials_own_units(built):
    """``as:`` is a conversion, so the band is the dial's, not the row's.

    ``roles.spine.slope`` is a ``tangent:`` -- degrees counter-clockwise from
    the horizontal, so a back-leaning spine is a small NEGATIVE -- while
    ``s_spine_centreline_angle_deg`` reads the same line travelling upwards,
    between 90 and 180.  Reported raw, a dial of -18 stood against a band of 140 to 160,
    which is not a band it could ever land in.  The same applies to
    ``roles.junction.taper``, where the row measures the ink that survives and
    the dial is the relief.
    """
    _, corpus, genome, _ = built
    dials = {dial.path: dial for dial in api.describe_genome(genome,
                                                             corpus=corpus)}

    slope = dials["roles.spine.slope"]
    assert slope.low is not None and slope.high is not None
    assert -90.0 < slope.low <= slope.high < 0.0, (slope.low, slope.high)

    relief = dials["roles.junction.taper"]
    assert relief.low is not None
    assert 0.0 < relief.low <= relief.value <= relief.high < 1.0


def test_an_as_that_does_not_convert_its_own_row_is_refused(tmp_path):
    """The conversion is checked at load, or it is prose again."""
    from phene_type.model.errors import SchemaError
    from phene_type.schema.loader import load_envelopes

    for body, complaint in (
            ("    as: 'the relief is one minus the row'\n", "arithmetic"),
            ("    as: 1 - row(some_other_row)\n", "row(some_other_row)")):
        path = tmp_path / "envelopes.yaml"
        path.write_text("envelopes:\n  bowl.weight:\n"
                        "    measure: o_thick_over_lc_stem\n" + body,
                        encoding="utf-8")
        with pytest.raises(SchemaError) as caught:
            load_envelopes(path)
        assert complaint in str(caught.value)


def dial_is_within(dial) -> bool:
    """A tunable's landing is its neutral plus the genome's delta."""
    landed = dial.neutral + dial.value
    return dial.low - 1e-9 <= landed <= dial.high + 1e-9


def test_with_params_copies_a_genome_and_the_copy_builds(built):
    _, corpus, genome, _ = built

    turned = genome.with_params({"metrics.x_height": 540.0,
                                 "tunables.aperture_floor": 0.02})

    assert genome.metrics["x_height"] != 540.0, "the original is untouched"
    assert turned.metrics["x_height"] == 540.0
    assert turned.tunables["aperture_floor"].delta == 0.02
    # every other dial came across unchanged
    unchanged = [p for p in genome.paths()
                 if p not in ("metrics.x_height", "tunables.aperture_floor")]
    before = {p: d.value for p, d in
              ((d.path, d) for d in api.describe_genome(genome, corpus=corpus))}
    after = {p: d.value for p, d in
             ((d.path, d) for d in api.describe_genome(turned, corpus=corpus))}
    assert all(before[p] == after[p] for p in unchanged)

    result = api.build(corpus, turned, renderer="monoline", seed=7,
                       glyphs=["a", "o"])
    assert sorted(result.outlines) == ["a", "o"]
    assert result.outlines["o"]


def test_with_params_names_the_nearest_dial_for_a_typo(built):
    _, _corpus, genome, _ = built

    with pytest.raises(Exception) as caught:
        genome.with_params({"metrics.xheight": 500})
    assert "metrics.x_height" in str(caught.value)


def test_the_renderer_author_names_live_under_renderers(built):
    """§4: the three names only a renderer author uses moved, with a warning."""
    import warnings

    assert api.renderers.PROFILE_ROWS == 64
    assert len(api.renderers.DEFAULT_BAND) == 2
    assert callable(api.renderers.edge_profile)
    assert "monoline" in api.renderers()

    for name in ("PROFILE_ROWS", "DEFAULT_BAND", "edge_profile"):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            moved = getattr(api, name)
        assert moved is getattr(api.renderers, name)
        assert caught and issubclass(caught[0].category, DeprecationWarning)
        assert f"renderers.{name}" in str(caught[0].message)


def test_the_corpus_describes_characters_and_letters_is_deprecated(built):
    """§5: the corpus's entries are characters, not all of them letters."""
    import warnings

    _, corpus, _genome, _ = built

    assert {"five", "question", "comma"} <= set(corpus.characters)

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        old = corpus.letters
    assert old is corpus.characters
    assert caught and issubclass(caught[0].category, DeprecationWarning)

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        from phene_type.model.description import Letter
    from phene_type.model.description import Character
    assert Letter is Character
    assert caught and issubclass(caught[0].category, DeprecationWarning)
