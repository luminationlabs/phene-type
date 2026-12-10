"""The third-party renderer proof: build a font from a renderer nobody shipped.

Half of the release gate is "a third party can build **a new renderer** from
the documentation alone" (``docs/STATUS.md``, *the standing rules*).  This
file is that claim,
made falsifiable.

The renderer is not written here.  It is extracted from ``docs/RENDERERS.md``
§4 — the fenced ``python`` block after the ``<!-- renderer-example -->``
marker — and executed in a namespace whose only project import is
``phene_type.api``.  So the thing under test is **the documentation**: if the
published example stops building a font, or starts needing an internal import,
this file fails.  A worked example that is not executed is a worked example
that is wrong.

What the toy proves, in order: the contract can be met by an outsider
(``Renderer`` subclass, closed cubic contours, ``api.renderers.edge_profile``), all three
registration doors work, and the result is a real, differently-drawn font —
every character compiled and a soft IoU against ``monoline`` that is neither 1.0
(it would not be a new renderer) nor near 0 (it would not be the same letter).
"""

from __future__ import annotations

import math
import re
from pathlib import Path

import pytest

from phene_type import api

DOC = Path(__file__).resolve().parents[1] / "docs" / "RENDERERS.md"
MARKER = "<!-- renderer-example -->"


def _documented_renderer_source() -> str:
    """The one marked ``python`` block of ``docs/RENDERERS.md`` §4."""
    text = DOC.read_text(encoding="utf-8")
    assert MARKER in text, f"{DOC.name} has lost its {MARKER} marker"
    after = text.split(MARKER, 1)[1]
    match = re.search(r"```python\n(.*?)```", after, re.DOTALL)
    assert match, f"{DOC.name}: no python block after {MARKER}"
    return match.group(1)


@pytest.fixture(scope="module")
def documented():
    """Execute the documented renderer; return its module namespace.

    **It unregisters itself afterwards.**  Defining a ``Renderer`` subclass
    with a name registers it in a process-global registry -- which is door 1
    and the whole point of the first test below -- and leaving it there for
    the rest of the session contradicts
    ``tests/test_serif.py::test_serif_is_registered_and_the_shipped_names_are_untouched``,
    which asserts the registry holds exactly the shipped three.  The two
    claims collide whenever pytest-xdist puts them on the same worker; which
    worker gets which file depends on the file list, so the collision appears
    and disappears with unrelated changes.  Both claims stand as written; the
    toy just cleans up after itself.  There is no public unregister -- the
    registry is
    ``phene_type.render.base.registry`` and a test may reach for it; the
    DOCUMENTED example, which is the thing under test, still imports nothing
    but ``phene_type.api``.
    """
    from phene_type.render import base as _render_base

    before = set(_render_base.registry)
    source = _documented_renderer_source()
    # The gate that makes this a THIRD-PARTY proof: the published example may
    # not reach into the package.  `from phene_type import api` is the only
    # project import a reader is given, so it is the only one allowed here.
    for line in source.splitlines():
        if line.startswith(("import ", "from ")) and "phene_type" in line:
            assert line.strip() == "from phene_type import api", (
                f"docs/RENDERERS.md reaches past the public API: {line!r}")
    namespace: dict[str, object] = {}
    exec(compile(source, str(DOC), "exec"), namespace)   # noqa: S102
    yield namespace
    for name in set(_render_base.registry) - before:
        del _render_base.registry[name]


@pytest.fixture(scope="module")
def toy(documented):
    return documented["SkeletonBrushRenderer"]


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


@pytest.fixture(scope="module")
def genome():
    return api.load_genome("neutral-grotesque")


# ---------------------------------------------------------------------------
# 1. the renderer is reachable, three ways
# ---------------------------------------------------------------------------

def test_defining_the_class_registered_it(toy):
    """Door 1: a ``Renderer`` subclass with a name registers on definition."""
    assert toy.name == "skeleton-brush"
    assert issubclass(toy, api.Renderer)
    assert "skeleton-brush" in api.renderers()
    assert {"grotesque", "monoline"} <= set(api.renderers())


def test_register_renderer_is_idempotent_and_refuses_a_clash(toy):
    """Door 2: the explicit decorator; and a name may not be silently stolen."""
    assert api.register_renderer(toy) is toy          # re-registering is a no-op

    class Impostor(api.Renderer):                     # a DIFFERENT class ...
        name = ""                                     # ... registered by hand
        def render(self, glyph):                      # pragma: no cover
            raise NotImplementedError

    Impostor.name = "skeleton-brush"
    with pytest.raises(ValueError, match="already registered"):
        api.register_renderer(Impostor)


def test_a_renderer_instance_can_be_handed_to_build(corpus, genome, toy):
    """Door 3: pass the object, no global registry involved.

    This is the door that matters for a renderer under development or one
    that takes constructor options: the registry can only construct with no
    arguments.
    """
    by_name = api.build(corpus, genome, renderer="skeleton-brush", seed=7)
    by_instance = api.build(corpus, genome, renderer=toy(), seed=7)
    assert by_name.outlines == by_instance.outlines
    assert by_name.renderer_name == by_instance.renderer_name == "skeleton-brush"


# ---------------------------------------------------------------------------
# 2. it builds a real font
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def built(corpus, genome, toy):
    return api.build(corpus, genome, renderer=toy(), seed=7)


def test_the_toy_renderer_compiles_the_whole_corpus(built, corpus,
                                                   tmp_path_factory):
    """Every letter, an OTF on disk, and hygiene satisfied throughout.

    Hygiene's sanity pass is not a formality here: it compares the rasterized
    outline's enclosed regions against the *description's* declared closed
    counters, so a join that seals off a counter fails the build.  Getting
    through it for all 78 drawn letters is the substance of the claim.
    """
    assert len(built.compiled) == len(corpus.characters)
    assert len(built.font.getGlyphOrder()) == len(corpus.characters) + 1
    assert all(built.outlines[name] for name in built.resolved
               if built.resolved[name].segments)
    out = tmp_path_factory.mktemp("toy") / "skeleton-brush.otf"
    api.save_font(built.font, out)
    with open(out, "rb") as handle:
        assert handle.read(4) == b"OTTO"


# `reference-fit` is retired.
@pytest.mark.parametrize("name", ["humanist", "neutral-grotesque",
                                  "test-double-storey", "test-single-storey"])
def test_the_toy_renderer_survives_every_shipped_genome(corpus, toy, name):
    """``docs/RENDERERS.md`` §6's first checklist item, made a gate.

    One genome is not a generalization test.  A renderer that only works on
    the genome it was developed against has not met the contract's fourth
    obligation -- never fail on a valid corpus letter -- it has merely not
    been asked yet.  Parametrized so the four run in parallel.
    """
    result = api.build(corpus, api.load_genome(name), renderer=toy(), seed=7)
    assert len(result.compiled) == len(corpus.characters)
    assert len(result.font.getGlyphOrder()) == len(corpus.characters) + 1


def test_every_contour_meets_the_documented_contract(built):
    """Closed cubic contours, and an ARCHITECTURE §10 profile on every glyph."""
    for name, drawn in built.rendered.items():
        assert drawn.name == name
        assert drawn.advance > 0
        assert drawn.profiles.rows == api.renderers.PROFILE_ROWS
        for contour in drawn.contours:
            assert contour, f"{name}: empty contour"
            assert contour[-1][3] == contour[0][0], f"{name}: contour not closed"
            for previous, following in zip(contour, contour[1:]):
                assert previous[3] == following[0], f"{name}: broken contour"
            for cubic in contour:
                assert len(cubic) == 4 and all(len(p) == 2 for p in cubic)


def _iou_on_the_frame(a, b) -> float:
    """Soft IoU of two drawings of one resolved glyph, registered on its frame.

    ``api.compare_glyphs`` registers each shape at its own ink's left edge,
    which is TEST-PLAN §0's rule for a build against a reference face, where
    nothing else is shared.  Two renderers drawing the same skeleton share
    the frame itself, so here both are rasterized in the frame's own
    coordinates (font units, the body's left edge where it stands) at the
    font's x-height: a stray extreme -- a speck, a round end further out --
    then costs its own area and does not slide the whole letter."""
    from phene_type.evaluate.raster import (DEFAULT_X_HEIGHT_PX,
                                            flatten_contours, polygon_bounds,
                                            rasterize_contours)
    from phene_type.evaluate.shape import soft_iou

    scale = DEFAULT_X_HEIGHT_PX / a.x_height
    xmin, ymin, xmax, ymax = polygon_bounds(
        flatten_contours(a.contours + b.contours))
    width = math.ceil((xmax - xmin) * scale) + 2
    height = math.ceil((ymax - ymin) * scale) + 2
    canvas = dict(width=width, height=height, sx=scale, sy=scale,
                  tx=1.0 - xmin * scale, ty=1.0 - ymin * scale)
    return soft_iou(rasterize_contours(a.contours, **canvas),
                    rasterize_contours(b.contours, **canvas))


def test_it_draws_the_same_letters_a_different_way(built, corpus, genome):
    """Distinct from monoline, but still recognisably the corpus's letters.

    Registered on the frame both drawings share, not on each one's leftmost
    ink: the s compared at its ink's left edge scored 0.58 once ``monoline``
    stopped leaving specks beyond its cut planes (2026-12-02), because its
    letter had only reached as far left as the toy's round end through the
    lower speck.  On the frame it reads 0.932 with or without the speck."""
    reference = api.build(corpus, genome, renderer="monoline", seed=7)
    scores = {name: _iou_on_the_frame(api.glyph_shape(reference, name),
                                      api.glyph_shape(built, name))
              for name in ("a", "e", "n", "o", "s", "A", "R", "eight")}
    assert all(0.75 < iou < 0.995 for iou in scores.values()), scores
    # the headline number docs/RENDERERS.md quotes, to its three places
    quoted = re.search(r"`n` scores a soft IoU of \*\*([0-9.]+)\*\*",
                       DOC.read_text(encoding="utf-8"))
    assert quoted, f"{DOC.name} no longer quotes the n's soft IoU"
    assert round(scores["n"], 3) == float(quoted.group(1)), scores["n"]


def test_the_renderer_is_deterministic(corpus, genome, toy):
    """Same glyph in, same contours out — the contract's first obligation."""
    resolved = api.resolve(corpus, genome, seed=7).glyphs["g"]
    first, second = toy().render(resolved), toy().render(resolved)
    assert first.contours == second.contours
    assert first.profiles == second.profiles


def test_the_gates_run_against_a_third_party_renderer(built, tmp_path,
                                                      monkeypatch):
    """``api.evaluate`` scores §b for a renderer it has never heard of."""
    monkeypatch.chdir(tmp_path)                 # no refdata: §a is skipped
    report = api.evaluate(built)
    assert report.renderer == "skeleton-brush"
    assert report.shape == {}
    assert report.junctions.get("count", 0) > 0
