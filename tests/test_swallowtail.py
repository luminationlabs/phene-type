"""A folded rail is cut back to the offset's envelope (rule, 2026-12-09).

Where a stroke's centreline curls tighter than its half-width, the offset
rail on the inside folds: it runs backwards over the fold and its two wings
cross.  ``grotesque._rail_span`` drops the backward stretch and bridges it by
a chord, and ``grotesque._without_swallowtails`` then cuts the stroke's
closed outline where it crosses itself, dropping the loop between -- a loop
that holds a dropped stretch, is wound against the outline and encloses
only the stroke's own ink.  Left in, that loop is a hole the union keeps: at
weight 1.4 with the shortest x-height the s enclosed one or two of them on
every shipped style and the slab's a one at its hook, and at the styles' own
settings demo-contrast's tilde carried a 2-unit speck.

Held here:

* the cut itself, on an outline drawn by hand: a swallowtail is cut at its
  crossing; a loop around white (a counter) and a loop wound with the
  outline are kept;
* every stroke of the s, drawn at the playground's heaviest weight with its
  shortest x-height, encloses nothing on its own;
* the a keeps its bowl's counter there and at its own settings;
* demo-contrast's tilde is one contour at its own settings.
"""

from __future__ import annotations

import importlib.util
import math
from pathlib import Path

import pytest

from phene_type import api, hygiene
from phene_type.build.driver import inject_renderer_params, renderer_engine
from phene_type.render import geom, grotesque
from phene_type.resolver.geometry import cubic_point

SITE_PY = Path(__file__).resolve().parents[1] / "site" / "py"


def _load_playground():
    spec = importlib.util.spec_from_file_location(
        "swallowtail_playground", SITE_PY / "playground.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


playground = _load_playground()


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


# ---------------------------------------------------------------------------
# the cut, on an outline drawn by hand
# ---------------------------------------------------------------------------

def _outline(points):
    """A closed outline of straight segments through ``points``."""
    return [geom.line_cubic(a, b)
            for a, b in zip(points, points[1:] + points[:1])]


def _flat(contour, samples=8):
    return [cubic_point(piece, step / samples)
            for piece in contour for step in range(samples)]


def _crosses_itself(contour) -> bool:
    points = _flat(contour)
    n = len(points)
    segments = [(points[i], points[(i + 1) % n]) for i in range(n)]

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    for i in range(n):
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue                                # neighbours
            (p, q), (r, s) = segments[i], segments[j]
            d1, d2 = cross(r, s, p), cross(r, s, q)
            d3, d4 = cross(p, q, r), cross(p, q, s)
            if d1 * d2 < 0 and d3 * d4 < 0:
                return True
    return False


#: An outline wound clockwise whose bottom edge, run right to left, folds:
#: the first wing runs on to (30, -5), the chord bridging the dropped stretch
#: runs back to (70, -5), and the second wing crosses the first on its way
#: left -- the triangle between is a swallowtail, wound anticlockwise.
SWALLOWTAIL = [(100.0, 10.0), (30.0, -5.0), (70.0, -5.0), (0.0, 10.0),
               (0.0, 100.0), (100.0, 100.0)]
FOLDS = [(30.0, -5.0), (70.0, -5.0)]


def test_a_swallowtail_is_cut_at_its_crossing():
    contour = _outline(SWALLOWTAIL)
    assert _crosses_itself(contour)
    out = grotesque._without_swallowtails(contour, FOLDS, lambda p: True)
    assert not _crosses_itself(out)
    corners = {piece[0] for piece in out}
    assert not corners & set(FOLDS), "the loop's corners are dropped"
    # the crossing is where the two wings meet: on both lines
    crossing = next(piece[0] for piece in out
                    if piece[0] not in SWALLOWTAIL)
    for (x0, y0), (x1, y1) in ((SWALLOWTAIL[0], SWALLOWTAIL[1]),
                               (SWALLOWTAIL[2], SWALLOWTAIL[3])):
        cross = ((x1 - x0) * (crossing[1] - y0)
                 - (y1 - y0) * (crossing[0] - x0))
        assert abs(cross) < 1e-6 * math.hypot(x1 - x0, y1 - y0)


def test_a_loop_around_white_is_kept():
    """A loop whose centre is not the stroke's ink is the rail going round a
    counter, and keeps its crossing."""
    contour = _outline(SWALLOWTAIL)
    out = grotesque._without_swallowtails(contour, FOLDS, lambda p: False)
    assert list(out) == list(contour)


#: The same clockwise outline with a curl on its bottom edge that turns
#: clockwise too -- left, up, right and down across itself -- as a rail
#: running round a counter does.
CURL = [(100.0, 0.0), (30.0, 0.0), (30.0, 15.0), (50.0, 15.0), (50.0, -10.0),
        (0.0, -10.0), (0.0, 100.0), (100.0, 100.0)]


def test_a_loop_wound_with_the_outline_is_kept():
    contour = _outline(CURL)
    assert _crosses_itself(contour)
    out = grotesque._without_swallowtails(contour, [(30.0, 15.0)],
                                          lambda p: True)
    assert list(out) == list(contour)


#: A clockwise outline whose right-hand wall runs down to a fold at
#: (50, 10), where the chord bridging the dropped stretch runs out to
#: (10, 0) and the far wing runs back right, passing 6.4 units under the
#: fold without crossing the near wing: the chord and the wing cut a notch
#: 41 units deep into the ink, wound against the outline.
NOTCH = [(50.0, 100.0), (50.0, 10.0), (10.0, 0.0), (100.0, 8.0),
         (100.0, -50.0), (-20.0, -50.0), (-20.0, 100.0)]


def test_a_notch_whose_wings_do_not_cross_is_bridged():
    """Rule, 2026-12-11: the near wing's end joins the far wing where it
    passes nearest, when the notch runs deeper than a nick and its mouth
    is no wider than one."""
    contour = _outline(NOTCH)
    out = grotesque._without_swallowtails(contour, [NOTCH[1]],
                                          lambda p: True, 12.0)
    starts = [piece[0] for piece in out]
    assert NOTCH[2] not in starts, "the notch's tip is cut away"
    assert NOTCH[1] in starts, "the near wing keeps its end"
    # the bridge lands on the far wing, at its nearest pass to the fold
    landing = starts[starts.index(NOTCH[1]) + 1]
    (x0, y0), (x1, y1) = NOTCH[2], NOTCH[3]
    run = math.hypot(x1 - x0, y1 - y0)
    assert abs((x1 - x0) * (landing[1] - y0)
               - (y1 - y0) * (landing[0] - x0)) < 1e-6 * run
    share = ((NOTCH[1][0] - x0) * (x1 - x0)
             + (NOTCH[1][1] - y0) * (y1 - y0)) / run ** 2
    nearest = (x0 + share * (x1 - x0), y0 + share * (y1 - y0))
    assert math.dist(landing, nearest) < 1e-3
    assert not _crosses_itself(out)


@pytest.mark.parametrize("nick", [50.0, 5.0])
def test_a_nick_or_a_wide_mouth_is_not_bridged(nick):
    """A notch no deeper than a nick is the union's nick pass's to fill,
    and a pass wider than a nick is no notch's mouth: both are kept."""
    contour = _outline(NOTCH)
    out = grotesque._without_swallowtails(contour, [NOTCH[1]],
                                          lambda p: True, nick)
    assert list(out) == list(contour)


def test_an_outline_that_never_folds_is_returned_as_it_is():
    contour = _outline([(0.0, 0.0), (0.0, 50.0), (50.0, 50.0), (50.0, 0.0)])
    assert list(grotesque._without_swallowtails(
        contour, [(500.0, 500.0)], lambda p: True)) == list(contour)


# ---------------------------------------------------------------------------
# the s and the a at the heaviest weight with the shortest x-height
# ---------------------------------------------------------------------------

def _shortest(style: str) -> dict:
    knob = next(k for k in playground.describe(style)["knobs"]
                if k["path"] == "metrics.x_height")
    return {playground.WEIGHT: playground.WEIGHT_RANGE[1],
            "metrics.x_height": knob["min"]}


def _stroke_contours(corpus, genome, glyph):
    """Every closed stroke outline the renderer hands its union."""
    resolved = api.resolve(corpus, genome, seed=genome.seed, glyphs=[glyph],
                           validate="none")
    drawn = inject_renderer_params(resolved.glyphs[glyph], genome,
                                   genome.renderer)
    captured = []
    real = grotesque._stroke_contour

    def capture(*args, **kwargs):
        contour = real(*args, **kwargs)
        captured.append(contour)
        return contour

    grotesque._stroke_contour = capture
    try:
        renderer_engine(genome.renderer).render(drawn)
    finally:
        grotesque._stroke_contour = real
    return captured


@pytest.mark.parametrize("style", sorted(playground.styles()))
@pytest.mark.parametrize("width", [0.7, 1.3])
def test_no_stroke_of_the_s_encloses_anything_at_the_heaviest_shortest(
        corpus, style, width):
    params = {**_shortest(style), "widths.scale": width}
    genome = playground._genome(style, playground._key(params))
    contours = _stroke_contours(corpus, genome, "s")
    assert contours
    for contour in contours:
        alone = grotesque._substantial(
            hygiene.normalize_directions(hygiene.union((contour,))))
        holes = [c for c in alone if hygiene.signed_area(c) < 0]
        assert holes == [], (
            f"{style} (renderer {genome.renderer}, seed {genome.seed}) at "
            f"{params}: a stroke of the s encloses {len(holes)} hole(s), "
            f"{[round(hygiene.signed_area(c)) for c in holes]} units²")


@pytest.mark.parametrize("style", sorted(playground.styles()))
@pytest.mark.parametrize("width", [None, 0.7, 1.3])
def test_the_a_keeps_its_bowl_counter(corpus, style, width):
    params = {} if width is None else {**_shortest(style),
                                       "widths.scale": width}
    genome = playground._genome(style, playground._key(params))
    result = api.build(corpus, genome, renderer=genome.renderer,
                       seed=genome.seed, epoch=0, glyphs=["a"])
    outline = result.outlines["a"]
    holes = [c for c in outline if hygiene.signed_area(c) < 0]
    assert len(holes) == 1, (
        f"{style} (renderer {genome.renderer}, seed {genome.seed}) at "
        f"{params or 'its own settings'}: the a draws {len(holes)} counters")
    assert hygiene.count_enclosed_regions(outline) == 1


# ---------------------------------------------------------------------------
# the specks at the styles' own settings
# ---------------------------------------------------------------------------

def test_demo_contrasts_tilde_is_one_contour(corpus):
    """A 2-unit swallowtail hole stood in the tilde's curl until 2026-12-09."""
    genome = api.load_genome("demo-contrast")
    for seed in (genome.seed, 7):
        result = api.build(corpus, genome, renderer="grotesque", seed=seed,
                           epoch=0, glyphs=["asciitilde"])
        assert len(result.outlines["asciitilde"]) == 1


@pytest.mark.parametrize("renderer", ["serif", "grotesque"])
@pytest.mark.parametrize("style", ["serif-slab", "serif-transitional"])
def test_the_serif_at_sign_is_one_outline_and_one_counter(corpus, style,
                                                          renderer):
    """The transitional draft's at sign drew two swallowtail specks at its
    inner a's stem, four contours, until 2026-12-09; the slab's is held with
    it."""
    from phene_type.schema.loader import genome_root, load_genome
    path = genome_root() / f"{style}.yaml"
    if not path.exists():
        path = genome_root().parent / "draft" / f"{style}.yaml"
    genome = load_genome(path)
    result = api.build(corpus, genome, renderer=renderer, seed=7, epoch=0,
                       glyphs=["at"])
    outline = result.outlines["at"]
    assert len(outline) == 2
    assert sum(1 for c in outline if hygiene.signed_area(c) < 0) == 1
