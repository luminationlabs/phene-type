"""Fewer, longer curves: ``hygiene.refit_curves`` (ARCHITECTURE §8 pass 4b).

Each smooth run of curve pieces is refitted as the fewest cubics that stand
within ``REFIT_TOLERANCE`` (0.25 units) of it, read both ways on dense
samples.  A run ends at every corner (a tangent break over
``CORNER_DEGREES``, 1 degree), at every line and at every horizontal or
vertical extreme, and each of those keeps its node and its tangents; the
refitted cubics share one tangent at every node inside a run and hold the
pieces' area.  Read 2026-12-10 on ``serif-slab`` (renderer ``serif``) and
``neutral-grotesque`` (renderer ``grotesque``), seed 7: the o falls from 98
to 38 coordinate pairs and from 74 to 38, the whole font from 7122 to about
4700 and from 5848 to about 3600.
"""
from __future__ import annotations

import math
from functools import lru_cache

import pytest

from phene_type import api, hygiene


def _arc(centre, radius: float, start: float, end: float, pieces: int):
    """A counter-clockwise arc from angle ``start`` to ``end`` (radians) in
    ``pieces`` cubics."""
    cx, cy = centre
    step = (end - start) / pieces
    k = 4.0 / 3.0 * math.tan(step / 4.0) * radius
    out = []
    for i in range(pieces):
        a0, a1 = start + i * step, start + (i + 1) * step
        p0 = (cx + radius * math.cos(a0), cy + radius * math.sin(a0))
        p3 = (cx + radius * math.cos(a1), cy + radius * math.sin(a1))
        c1 = (p0[0] - k * math.sin(a0), p0[1] + k * math.cos(a0))
        c2 = (p3[0] + k * math.sin(a1), p3[1] - k * math.cos(a1))
        out.append((p0, c1, c2, p3))
    return out


def _joined(*parts):
    """Pieces end to end, each start set on the previous end."""
    pieces = [piece for part in parts for piece in part]
    out = []
    for index, piece in enumerate(pieces):
        start = pieces[index - 1][3]
        out.append((start, piece[1], piece[2], piece[3]))
    return tuple(out)


def _circle(radius: float, pieces: int, centre=(0.0, 0.0)):
    return _joined(_arc(centre, radius, 0.0, 2.0 * math.pi, pieces))


def _dense(contour):
    return hygiene._bezier_points(
        contour, [max(8, 2 * hygiene._sample_count(c)) for c in contour])


def _deviation(a, b) -> float:
    """Hausdorff distance, both ways, on dense samples."""
    pa, pb = _dense(a), _dense(b)
    return max(hygiene._distance_to_polyline(pa, pb),
               hygiene._distance_to_polyline(pb, pa))


def _angle(u, v) -> float:
    return math.degrees(math.acos(max(-1.0, min(1.0, u[0] * v[0] + u[1] * v[1]))))


def test_a_circle_of_sixteen_arcs_is_drawn_as_four():
    circle = _circle(300.0, 16)
    (out,) = hygiene.refit_curves((circle,))
    assert len(out) == 4
    assert _deviation(circle, out) <= hygiene.REFIT_TOLERANCE
    for piece in out:
        # every node is an extreme with its handle on the axis
        leaving = hygiene._leaving(piece)
        assert min(abs(leaving[0]), abs(leaving[1])) == 0.0


def test_the_pass_is_a_no_op_on_its_own_output_and_deterministic():
    circle = _circle(250.0, 24, centre=(10.3, -7.1))
    once = hygiene.refit_curves((circle,))
    assert hygiene.refit_curves(once) == once
    assert hygiene.refit_curves((circle,)) == once


def test_a_corner_keeps_its_node_and_both_tangents():
    """A lens: two arcs of eight pieces each, meeting at two corners."""
    theta = math.asin(120.0 / 200.0)
    lens = _joined(_arc((0.0, -120.0), 200.0, theta, math.pi - theta, 8),
                   _arc((0.0, 120.0), 200.0, math.pi + theta,
                        2.0 * math.pi - theta, 8))
    corners = (lens[0][0], lens[8][0])
    (out,) = hygiene.refit_curves((lens,))
    assert len(out) < len(lens)
    assert _deviation(lens, out) <= hygiene.REFIT_TOLERANCE
    for corner in corners:
        index = next(i for i, piece in enumerate(out) if piece[0] == corner)
        before = next(p for p in lens if p[3] == corner)
        after = next(p for p in lens if p[0] == corner)
        assert _angle(hygiene._arriving(before),
                      hygiene._leaving(after)) > 30.0
        assert _angle(hygiene._arriving(out[index - 1]),
                      hygiene._arriving(before)) < 1e-6
        assert _angle(hygiene._leaving(out[index]),
                      hygiene._leaving(after)) < 1e-6


def test_a_line_is_kept_and_a_tangent_join_stays_tangent():
    """A stadium: two straight sides and two half circles of eight pieces."""
    right = _arc((300.0, 0.0), 100.0, -0.5 * math.pi, 0.5 * math.pi, 8)
    left = _arc((0.0, 0.0), 100.0, 0.5 * math.pi, 1.5 * math.pi, 8)
    top = hygiene._line((300.0, 100.0), (0.0, 100.0))
    bottom = hygiene._line((0.0, -100.0), (300.0, -100.0))
    stadium = _joined(right, [top], left, [bottom])
    (out,) = hygiene.refit_curves((stadium,))
    assert stadium[8] in out and stadium[17] in out      # the two sides
    assert len(out) == 2 + 2 * 2                # each half circle: two quadrants
    assert _deviation(stadium, out) <= hygiene.REFIT_TOLERANCE
    for index, piece in enumerate(out):
        assert _angle(hygiene._arriving(out[index - 1]),
                      hygiene._leaving(piece)) < 1e-4


@lru_cache(maxsize=None)
def _built(genome: str, glyph: str):
    style = api.load_genome(genome)
    result = api.build(api.load_corpus(), style, renderer=style.renderer,
                       seed=7, epoch=0, glyphs=[glyph])
    raw = result.rendered[glyph].contours
    stage = hygiene.reduce_points(hygiene.insert_extrema(
        hygiene.normalize_directions(hygiene.union(raw))))
    return stage, hygiene.refit_curves(stage), result.outlines[glyph]


def _points(contours) -> int:
    """Coordinate pairs as the charstring carries them."""
    return sum(1 if hygiene._is_line(piece, 1e-6) else 3
               for contour in contours for piece in contour) + len(contours)


#: The coordinate pairs each glyph's built outline may carry, read
#: 2026-12-10 (seed 7) with some room: before the pass the slab's o, n and a
#: carried 98, 84 and 180, the grotesque's 74, 58 and 151.
CEILING = {("serif-slab", "o"): 44, ("serif-slab", "n"): 60,
           ("serif-slab", "a"): 105,
           ("neutral-grotesque", "o"): 44, ("neutral-grotesque", "n"): 36,
           ("neutral-grotesque", "a"): 90}


@pytest.mark.parametrize("genome,glyph", sorted(CEILING))
def test_a_built_outline_carries_fewer_points(genome, glyph):
    _, _, outline = _built(genome, glyph)
    assert _points(outline) <= CEILING[genome, glyph]


@pytest.mark.parametrize("genome,glyph", sorted(CEILING))
def test_the_refit_holds_the_outline_its_corners_and_its_extremes(genome, glyph):
    stage, refitted, _ = _built(genome, glyph)
    assert len(refitted) == len(stage)
    for before, after in zip(stage, refitted):
        assert _deviation(before, after) <= hygiene.REFIT_TOLERANCE + 1e-9
        assert (hygiene.signed_area(before) > 0) == (hygiene.signed_area(after) > 0)
        kept = {piece[0]: index for index, piece in enumerate(after)}
        corners = set()
        for index, piece in enumerate(before):
            previous = before[index - 1]
            arriving, leaving = hygiene._arriving(previous), hygiene._leaving(piece)
            node = piece[0]
            flat = hygiene._is_flat(previous) or hygiene._is_flat(piece)
            corner = flat or _angle(arriving, leaving) > hygiene.CORNER_DEGREES
            axis = (min(abs(leaving[0]), abs(leaving[1]))
                    <= hygiene._AXIS_SINE)
            if corner:
                corners.add(node)
            if not (corner or axis):
                continue
            assert node in kept, f"{genome} {glyph}: node {node} dropped"
            at = kept[node]
            if corner:
                assert _angle(hygiene._arriving(after[at - 1]), arriving) < 0.06
                assert _angle(hygiene._leaving(after[at]), leaving) < 0.06
            else:
                out = hygiene._leaving(after[at])
                exact = 0.0 if after[at] not in set(before) \
                    else hygiene._AXIS_SINE
                assert min(abs(out[0]), abs(out[1])) <= exact
        # a smooth node inside a refitted run is G1 between the cubics
        # that meet it
        pieces = set(before)
        for index, piece in enumerate(after):
            previous = after[index - 1]
            if piece in pieces or previous in pieces or piece[0] in corners:
                continue
            assert _angle(hygiene._arriving(previous),
                          hygiene._leaving(piece)) < 1e-4


def test_a_build_is_byte_identical_run_to_run():
    style = api.load_genome("serif-slab")
    first = api.build(api.load_corpus(), style, renderer="serif", seed=7,
                      epoch=0, glyphs=["S", "ampersand"])
    second = api.build(api.load_corpus(), style, renderer="serif", seed=7,
                       epoch=0, glyphs=["S", "ampersand"])
    assert first.outlines == second.outlines
