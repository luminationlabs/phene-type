"""The e's and the c's `long_tail`: the tail run out to the right limit,
arriving at a stated direction and cut square to its stroke.

``tools/measure_open_tail.py`` reads the tail on every face: its rightmost
ink below the throat and that ink's height, and the direction its outer edge
arrives in.  The corpus describes both forms -- ``plain`` (the default: the
e's tail cut where the aperture is as open as the genome says, the c's lower
terminal arriving upright) and ``long_tail``.  No style that does not assert
the tag draws anything differently; the construction rule it needs (an end
whose direction is stated is no extreme of its arc) reads the same limit as
before wherever the stated end stands inside the arc's other points.
"""
from __future__ import annotations

import math

from phene_type import api
from phene_type.resolver import curves

from conftest import every_genome, genome_path


def test_the_corpus_states_the_long_tail_and_keeps_the_plain_default():
    corpus = api.load_corpus()
    for name in ("e", "c"):
        letter = corpus.characters[name]
        assert letter.default == "plain"
        assert set(letter.alternates) == {"plain", "long_tail"}
        assert letter.alternates["long_tail"].tags == ("long_tail",)


def test_no_sans_genome_asserts_the_long_tail():
    """The long tail is the serif class's end (tools/measure_open_tail.py);
    every sans genome, shipped or draft, keeps `plain`, wherever it stands."""
    sans = [name for name in every_genome()
            if not api.load_genome(genome_path(name)).serif]
    assert sans, "no sans genome found"
    for name in sans:
        assert "long_tail" not in api.load_genome(
            genome_path(name)).alternates, name


def _leaves(cubics):
    (p0, c1, _c2, _p3) = cubics[0]
    return math.degrees(math.atan2(c1[1] - p0[1], c1[0] - p0[0]))


def test_an_end_with_a_stated_direction_is_no_extreme_of_its_arc():
    """A ring's right side at the bar, over the top and the left side to the
    bottom, and on to a tail end standing RIGHT of the side: with the tail's
    direction stated the side keeps its upright tangent, because the tail is
    cut there and is not the arc's extreme."""
    side, top, left, bottom = (400.0, 280.0), (228.0, 490.0), (51.0, 280.0), (228.0, 34.0)
    tail = (420.0, 116.0)
    angle = math.radians(47.0)
    built = curves.construct_arc(
        [side, top, left, bottom, tail], ["a", "b", "c", "d", "e"], 2.16,
        end_tangent=(math.cos(angle), math.sin(angle)))
    assert abs(_leaves(built.cubics) - 90.0) < 1e-6


def test_the_rule_reads_the_same_limit_where_the_end_stands_inside():
    """Where the stated end stands inside the other points' extent the far
    end's limit is what it always was: the curve is the same one."""
    side, top, left, bottom = (400.0, 280.0), (228.0, 490.0), (51.0, 280.0), (228.0, 34.0)
    tail = (380.0, 116.0)
    angle = math.radians(60.0)
    tangent = (math.cos(angle), math.sin(angle))
    built = curves.construct_arc([side, top, left, bottom, tail],
                                 ["a", "b", "c", "d", "e"], 2.16,
                                 end_tangent=tangent)
    assert abs(_leaves(built.cubics) - 90.0) < 1e-6
