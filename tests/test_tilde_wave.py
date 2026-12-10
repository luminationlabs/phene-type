"""The tilde is one smooth wave (rule, 2026-12-10).

Its spine runs from its left end up to a measured crest, down to a measured
trough and up to its right end; the crest and the trough are the wave's
extremes and stand level.  The run between them is ONE span, so the wave
crosses its middle half-way between the crest's height and the trough's,
where the population's centreline crosses
(``asciitilde_centre_v_over_cap_height`` 0.4407 of cap height against a
crest of 0.4898 and a trough of 0.3899, whose half-way is 0.4398), and the
crossing is the run's steepest point.

Until 2026-12-10 a third node stood at the middle, on the maths axis (0.4285)
and at the s's spine slope.  The axis lies under the half-way height, so the
chord from the crest down to it was steeper than the slope the node was given
and the chord from it to the trough shallower: on four of the five sans
styles the crest's span ran back on itself (its last control stood left of
the crest), which drew a knob at the crest, a notch under it and a nearly
straight run to the trough; the humanist's kinked below the crest, and on the
two serif styles the run met the crest at a corner.

Both ends are cut square to the stroke (``finish: {plane: cross-stroke}``,
rule 2026-12-10), as the population cuts them
(``tools/measure_tilde_ends.py``).  Until then they stood on the body box's
edges and took its upright plane, at 43 to 54 degrees off square.

Held here, on every shipped style and the transitional draft:

* the centreline only ever runs rightward -- a wave never turns back;
* the run from crest to trough is steepest at its middle, at least as steep
  as its own chord, and crosses its middle half-way between the two heights;
* the drawn ink's upper and lower edges both fall all the way from the
  crest to the trough, with no knob or notch between;
* each end's face is square to the stroke there, within the style's own
  terminal angle and a few degrees, and no longer than the stroke is wide
  just behind it;
* under every renderer each style is built with, from each end's face to the
  crest or the trough both edges of the ink turn one way only, and the
  centreline turns no tighter than 1.5 times the stroke's half-width there.

The spans to the two ends are drawn as circular arcs (`ends: circular`,
rule 2026-12-10).  At the spine's own fullness, fitted on a full-height S,
each of those spans -- about one stroke width long once its end is inset for
its square cut -- gathered its turn into its middle, and the inner edge
dented on both serif styles.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from phene_type import api
from phene_type.evaluate.raster import flatten_contours
from phene_type.schema.loader import genome_root

STYLES = sorted(api.shipped_genomes()) + ["serif-transitional"]


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


def _genome(style: str):
    path = genome_root() / f"{style}.yaml"
    if not path.exists():
        path = genome_root().parent / "draft" / f"{style}.yaml"
    return api.load_genome(path)


def _cubic(c, t):
    p0, c1, c2, p3 = c
    u = 1.0 - t
    point = tuple(u**3 * p0[k] + 3 * u * u * t * c1[k] + 3 * u * t * t * c2[k]
                  + t**3 * p3[k] for k in (0, 1))
    slope = tuple(3 * u * u * (c1[k] - p0[k]) + 6 * u * t * (c2[k] - c1[k])
                  + 3 * t * t * (p3[k] - c2[k]) for k in (0, 1))
    return point, slope


def _spine(corpus, style):
    resolved = api.resolve(corpus, _genome(style), seed=7,
                           glyphs=["asciitilde"]).glyphs["asciitilde"]
    return [cubic for segment in resolved.segments
            for cubic in segment.centerline]


@pytest.mark.parametrize("style", STYLES)
def test_the_wave_never_turns_back(corpus, style):
    for cubic in _spine(corpus, style):
        for step in range(101):
            _, slope = _cubic(cubic, step / 100)
            assert slope[0] > 0.0, (style, cubic)


@pytest.mark.parametrize("style", STYLES)
def test_the_crossing_is_half_way_and_steepest(corpus, style):
    cubics = _spine(corpus, style)
    # the crest and the trough are the level interior knots
    knots = [cubic[3] for cubic in cubics[:-1]]
    assert len(knots) == 2, "crest and trough, and no node between them"
    (crest, trough), run = knots, cubics[1]
    chord = abs(trough[1] - crest[1]) / (trough[0] - crest[0])
    readings = [_cubic(run, step / 200) for step in range(201)]
    steepest = max(range(201), key=lambda k: abs(readings[k][1][1])
                   / readings[k][1][0])
    point, slope = readings[steepest]
    assert abs(slope[1]) / slope[0] >= chord
    assert point[1] == pytest.approx((crest[1] + trough[1]) / 2, abs=2.0)
    assert point[0] == pytest.approx((crest[0] + trough[0]) / 2, abs=4.0)


def _edges(contours, columns):
    """The ink's top and bottom at each column, over the outline's edges."""
    polygons = flatten_contours(contours, flatness=0.25)
    tops, bottoms = [], []
    for x in columns:
        ys = []
        for polygon in polygons:
            a = polygon
            b = np.roll(polygon, -1, axis=0)
            lo, hi = np.minimum(a[:, 0], b[:, 0]), np.maximum(a[:, 0], b[:, 0])
            hit = (lo <= x) & (x < hi)
            t = (x - a[hit, 0]) / (b[hit, 0] - a[hit, 0])
            ys.extend(a[hit, 1] + t * (b[hit, 1] - a[hit, 1]))
        tops.append(max(ys))
        bottoms.append(min(ys))
    return tops, bottoms


def _turns(profile, slack):
    """How many times a profile changes direction by more than ``slack``."""
    turns, direction, anchor = 0, 0, profile[0]
    for value in profile[1:]:
        if direction >= 0 and value < anchor - slack:
            turns += direction > 0
            direction, anchor = -1, value
        elif direction <= 0 and value > anchor + slack:
            turns += direction < 0
            direction, anchor = 1, value
        elif (direction > 0 and value > anchor) or (direction < 0 and value < anchor):
            anchor = value
    return turns


@pytest.mark.parametrize("style", STYLES)
def test_the_ink_edges_draw_one_crest_and_one_trough(corpus, style):
    genome = _genome(style)
    result = api.build(corpus, genome, renderer=genome.renderer, seed=7,
                       epoch=0, glyphs=["asciitilde"])
    contours = result.outlines["asciitilde"]
    crest, trough = [cubic[3] for cubic in _spine(corpus, style)[:-1]]
    columns = [crest[0] + (trough[0] - crest[0]) * k / 150 for k in range(151)]
    for edge in _edges(contours, columns):
        # from the crest down to the trough both edges only fall
        assert _turns(edge, slack=1.0) == 0, style
        assert edge[-1] < edge[0], style


#: How far a face may stand off square beyond the style's own terminal angle,
#: degrees: the outline's corners are read off a flattened curve.
FACE_SLACK_DEG = 4.0
#: How much longer than the stroke is wide just behind it a face may be.
FACE_OVER_WIDTH = 1.15


def _cross(polygons, origin, direction):
    """Where the line through ``origin`` along ``direction`` crosses the
    outline, as signed distances from ``origin``."""
    out = []
    for polygon in polygons:
        b = np.roll(polygon, -1, axis=0)
        for p, q in zip(polygon, b):
            e = q - p
            den = direction[0] * e[1] - direction[1] * e[0]
            if abs(den) < 1e-12:
                continue
            w = p - origin
            t = (w[0] * e[1] - w[1] * e[0]) / den
            s_ = (w[0] * direction[1] - w[1] * direction[0]) / den
            if 0.0 <= s_ < 1.0:
                out.append(t)
    return out


@pytest.mark.parametrize("style", STYLES)
def test_each_end_is_cut_square_to_its_stroke(corpus, style):
    genome = _genome(style)
    result = api.build(corpus, genome, renderer=genome.renderer, seed=7,
                       epoch=0, glyphs=["asciitilde"])
    glyph = result.resolved["asciitilde"]
    stem = glyph.style.stem_width
    polygons = flatten_contours(result.outlines["asciitilde"], flatness=0.1)
    points = np.vstack(polygons)
    assert len(glyph.terminals) == 2
    for terminal in glyph.terminals:
        angle = math.radians(terminal.direction_deg)
        u = np.array([math.cos(angle), math.sin(angle)])      # outward
        across = np.array([-u[1], u[0]])
        node = np.array(terminal.position)
        rel = points - node
        along, lateral = rel @ u, rel @ across
        near = (np.hypot(rel[:, 0], rel[:, 1]) < 1.5 * stem) & (along > -0.8 * stem)
        # the face's two corners: the farthest-out ink on each side of the
        # centreline
        corners = []
        for side in (lateral > 0, lateral < 0):
            pick = near & side
            assert pick.any(), (style, terminal.which_end)
            corners.append(points[pick][np.argmax(along[pick])])
        face = corners[0] - corners[1]
        tilt = math.degrees(math.acos(min(1.0, abs(float(
            face @ across)) / float(np.linalg.norm(face)))))
        assert tilt <= abs(terminal.shear_angle_deg) + FACE_SLACK_DEG, \
            (style, terminal.which_end, round(tilt, 1))
        # the stroke's width just behind the face, across the stroke
        behind = node - 0.5 * stem * u
        hits = sorted(_cross(polygons, behind, across), key=abs)[:2]
        assert len(hits) == 2 and hits[0] * hits[1] < 0, (style, terminal.which_end)
        width = abs(hits[0] - hits[1])
        assert float(np.linalg.norm(face)) <= FACE_OVER_WIDTH * width, \
            (style, terminal.which_end, round(float(np.linalg.norm(face)) / width, 2))


#: The renderers each style is built under: the two standard ones and its own.
BUILDS = [(style, renderer) for style in STYLES
          for renderer in sorted({"grotesque", "monoline", _genome(style).renderer})]
#: The end spans' tightest centreline radius over the stroke's half-width
#: there, read on the drawn ink: below 1 the inner edge folds.  At the
#: spine's own fullness it read 0.94 to 1.52 on every style but `humanist`
#: (2026-12-10).
RADIUS_OVER_HALF_WIDTH = 1.5
#: How far a rail's heading may come back from the farthest it has turned,
#: degrees: the outline's integer grid and joins, not a reversal.  At the
#: spine's own fullness the transitional draft's inner edge came back 57
#: degrees under `monoline`.
RAIL_BACKTRACK_DEG = 5.0


def _end_spans(corpus, style):
    """The two spans that run from a free end to the crest or the trough,
    each with its parameters from the end inward, clear of the face."""
    cubics = _spine(corpus, style)
    inward = [k / 40 for k in range(3, 38)]
    return [(cubics[0], inward), (cubics[-1], [1 - t for t in inward])]


@pytest.mark.parametrize("style,renderer", BUILDS)
def test_the_end_spans_turn_one_way_with_room_for_the_stroke(corpus, style,
                                                             renderer):
    """From each end's face to the crest or the trough both edges of the ink
    turn one way only, and the centreline turns no tighter than 1.5 times the
    stroke's half-width there: no dent, no kink, no fold."""
    genome = _genome(style)
    result = api.build(corpus, genome, renderer=renderer, seed=7, epoch=0,
                       glyphs=["asciitilde"])
    polygons = flatten_contours(result.outlines["asciitilde"], flatness=0.05)
    for cubic, ts in _end_spans(corpus, style):
        rails = ([], [])
        p0, c1, c2, p3 = (np.array(q) for q in cubic)
        for t in ts:
            point, slope = _cubic(cubic, t)
            point, slope = np.array(point), np.array(slope)
            speed = float(np.linalg.norm(slope))
            normal = np.array([-slope[1], slope[0]]) / speed
            hits = _cross(polygons, point, normal)
            left = min((h for h in hits if h > 0), default=None)
            right = max((h for h in hits if h < 0), default=None)
            assert left is not None and right is not None, (style, renderer, t)
            half = (left - right) / 2
            if np.linalg.norm(point - (p0 if ts[0] < 0.5 else p3)) < half:
                continue    # this cross-section reaches the cut face
            rails[0].append(point + left * normal)
            rails[1].append(point + right * normal)
            v = 1 - t
            second = 6 * v * (c2 - 2 * c1 + p0) + 6 * t * (p3 - 2 * c2 + c1)
            bend = abs(slope[0] * second[1] - slope[1] * second[0])
            radius = speed ** 3 / bend if bend > 1e-9 else math.inf
            assert radius >= RADIUS_OVER_HALF_WIDTH * half, \
                (style, renderer, round(t, 3), round(radius / half, 2))
        for rail in rails:
            # the rail's heading, sample to sample, unwrapped; a rail that
            # turns one way never comes back from the farthest it has turned
            rail = rail[::2]            # steps of a few units, above the grid
            headings = np.unwrap([math.atan2(*(b - a)[::-1])
                                  for a, b in zip(rail, rail[1:])])
            sense = math.copysign(1.0, headings[-1] - headings[0])
            reached = np.maximum.accumulate(sense * headings)
            back = math.degrees(float(np.max(reached - sense * headings)))
            assert back <= RAIL_BACKTRACK_DEG, (style, renderer, round(back, 1))


_WORD_HEADER = """\
letter: asciitilde
codepoint: 0x7E
frame: {vertical: cap}
width: dof(asciitilde@width)
default: plain
alternates:
  plain:
"""


def _graph_codes(body, tmp_path):
    import textwrap
    from phene_type.schema.loader import load_letter
    from phene_type.schema.validate import _check_graph
    path = tmp_path / "letter.yaml"
    path.write_text(_WORD_HEADER + textwrap.indent(textwrap.dedent(body), " " * 4))
    letter = load_letter(path)
    out = []
    _check_graph(letter, letter.alternates["plain"], out)
    return {d.code for d in out}


_TWO_NODES = """\
nodes:
  a: {at: {h: left, v: bottom}}
  b: {at: {h: right, v: top}}
"""


def test_ends_circular_is_an_s_curve_word_about_its_free_ends(tmp_path):
    """`ends: circular` loads on an s_curve with a free end, is refused on
    any other form and on an s_curve whose both ends meet other strokes,
    and is no word but `circular`."""
    from phene_type.model.errors import SchemaError
    ok = _TWO_NODES + """\
edges:
  spine: {role: spine, form: s_curve, from: a, to: b, ends: circular}
counters: {}
"""
    assert not {"ends-not-an-s-curve", "ends-without-a-free-end"} & \
        _graph_codes(ok, tmp_path)
    line = _TWO_NODES + """\
edges:
  bar: {role: stem, form: line, from: a, to: b, ends: circular}
counters: {}
"""
    assert "ends-not-an-s-curve" in _graph_codes(line, tmp_path)
    closed = """\
nodes:
  a: {at: {h: left, v: bottom}, junction: joint}
  b: {at: {h: right, v: top}, junction: joint}
edges:
  spine: {role: spine, form: s_curve, from: a, to: b, ends: circular}
  back: {role: stem, form: line, from: b, to: a}
counters: {}
"""
    assert "ends-without-a-free-end" in _graph_codes(closed, tmp_path)
    with pytest.raises(SchemaError):
        _graph_codes(ok.replace("ends: circular", "ends: round"), tmp_path)


def test_only_the_tilde_states_circular_ends(corpus):
    stated = sorted(name for name, letter in corpus.characters.items()
                    for alternate in letter.alternates.values()
                    for edge in alternate.edges.values()
                    if edge.ends is not None)
    assert stated == ["asciitilde"]
    from phene_type.schema.lint import lint
    assert lint(corpus).circular_ends == 1
