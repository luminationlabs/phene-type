"""``crossing(<edge>, <edge>)`` -- a node the RESOLVER finds, not the author.

Every other placement in the language says where a node IS.  This one says
what the node is FOR: the place two members cross.  Where that falls is a
property of the two finished centrelines and of nothing else, so it cannot be
authored without authoring the answer, and it cannot be derived by stage 4.5,
which solves a node against an edge that is expecting it.

The letter that needs it crosses itself and closes a counter there.  A closed
counter's boundary must cycle through declared nodes, so the crossing has to
BE a node; but a node either member goes through is a node either member
BENDS to reach, and the shape is then not the one the population draws.  The
construct exists to give a node those two properties at once -- present in
the graph, absent from the geometry -- and the test that matters here is
:func:`test_a_crossing_does_not_move_the_members_it_crosses`, because that is
the property the whole thing is for.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from phene_type.model.errors import ResolveError, SchemaError
from phene_type.model.placement import parse_placement
from phene_type.model.placement_constructs import (Crossing, DERIVED_KINDS,
                                                   LATE_DERIVED_KINDS)
from phene_type.resolver.geometry import intersect_cubics
from phene_type.schema import validate_constructs as constructs

from test_constructs_on_letters import _alternate, _resolve_one


#: A diagonal and a bowl that share ONE end and cross once on the way round:
#: the ampersand's lower counter, in miniature.
CROSSED = """\
nodes:
  pinch:   {junction: tangent, at: {h: centre, v: top}}
  leg.end: {at: {h: right, v: bottom}}
  arm.end: {at: {h: right, v: centre}}
  join:    {junction: cross, at: 'crossing(diagonal, bowl)'}
edges:
  diagonal: {role: leg, form: line, from: leg.end, to: pinch}
  bowl:
    role: bowl
    form: arc
    from: pinch
    to: arm.end
    through:
      - {h: left,   v: centre}
      - {h: centre, v: bottom}
counters:
  lower: {type: closed, bounds: [bowl, diagonal]}
"""

#: The same two members with no crossing node and no counter: the control.
UNCROSSED = CROSSED.replace(
    "  join:    {junction: cross, at: 'crossing(diagonal, bowl)'}\n", "").replace(
    "counters:\n  lower: {type: closed, bounds: [bowl, diagonal]}\n",
    "counters: {}\n")


def _resolve(body: str):
    return _resolve_one(_alternate(body, Path(tempfile.mkdtemp())), "b")


def _as_fitted(body: str, monkeypatch) -> dict:
    """Every edge's centreline AS CONSTRUCTED -- before stage 6 cuts it.

    The comparison has to be taken here and not on the finished segments,
    because splitting a cubic re-parameterises it: the two halves are the
    same curve through different control points, so equal geometry would
    compare unequal and a sampled tolerance would only be measuring the
    sampler.  ``glyph.built`` is the curve the constructor fitted, which is
    the thing the claim is about.
    """
    from phene_type.resolver import resolve as resolver

    seen: dict = {}
    original = resolver._split_edges

    def spy(glyph):
        seen.update({edge_id: construction.cubics
                     for edge_id, construction in glyph.built.items()})
        return original(glyph)

    monkeypatch.setattr(resolver, "_split_edges", spy)
    _resolve(body)
    return seen


def _codes(body: str) -> set[str]:
    alternate = _alternate(body, Path(tempfile.mkdtemp()))
    out: list = []
    constructs._check_references(type("L", (), {"letter": "b"})(), alternate, out)
    return {diagnostic.code for diagnostic in out}


# ---------------------------------------------------------------------------
# the property the construct exists for
# ---------------------------------------------------------------------------

def test_a_crossing_does_not_move_the_members_it_crosses(monkeypatch):
    """The whole argument, as an identity: declaring the crossing is free.

    The two members are constructed twice, once with the crossing node and
    its counter and once without either, and every control point of both
    centrelines is the same to the last bit.  This is what a node placed
    ``on()`` an edge could never promise -- it enters the edge's own
    constraint set and the curve is re-fitted to reach it -- and it is why
    the ampersand's bowl can be one simple arc through its own extremes
    while still bounding a counter at a place none of them names.
    """
    crossed = _as_fitted(CROSSED, monkeypatch)
    control = _as_fitted(UNCROSSED, monkeypatch)
    assert set(crossed) == set(control) == {"diagonal", "bowl"}
    for edge_id in sorted(control):
        assert crossed[edge_id] == control[edge_id], edge_id


def test_the_crossing_node_lies_on_both_centrelines(monkeypatch):
    """It is the intersection itself, not a number that lands near one."""
    from phene_type.resolver.geometry import nearest_on_cubics

    fitted = _as_fitted(CROSSED, monkeypatch)
    join = next(node for node in _resolve(CROSSED).junctions if node.id == "join")
    for edge_id in ("diagonal", "bowl"):
        _index, _t, gap = nearest_on_cubics(fitted[edge_id], join.position)
        assert gap < 0.01, (edge_id, gap)


def test_the_crossing_is_a_cross_junction_of_degree_four():
    glyph = _resolve(CROSSED)
    join = next(node for node in glyph.junctions if node.id == "join")
    assert join.kind == "cross"
    assert len(join.members) == 4


def test_both_crossed_edges_are_split_so_the_counter_can_walk():
    """A crossing that cut one edge would leave the walk no way across."""
    glyph = _resolve(CROSSED)
    assert sorted(piece.id for piece in glyph.segments) == [
        "b.bowl#0", "b.bowl#1", "b.diagonal#0", "b.diagonal#1"]
    counter = next(k for k in glyph.counters if k.id == "lower")
    assert counter.type == "closed"
    assert [span.segment for span in counter.boundary] == [
        "b.bowl#0", "b.diagonal#1"]


# ---------------------------------------------------------------------------
# what it refuses
# ---------------------------------------------------------------------------

def test_a_node_of_the_edge_it_crosses_is_refused():
    """The negative rule that keeps the constraint graph acyclic."""
    as_endpoint = CROSSED.replace("to: arm.end", "to: join")
    through = CROSSED.replace(
        "diagonal: {role: leg, form: line, from: leg.end, to: pinch}",
        "diagonal: {role: leg, form: line, from: leg.end, to: pinch,\n"
        "              through: [{node: join}]}")
    for body in (as_endpoint, through):
        assert "crossing-node-of-its-own-edge" in _codes(body)


def test_an_unknown_edge_is_refused():
    assert "crossing-unknown-edge" in _codes(
        CROSSED.replace("crossing(diagonal, bowl)", "crossing(diagonal, nosuch)"))


def test_the_clean_description_raises_nothing():
    assert _codes(CROSSED) == set()


@pytest.mark.parametrize("text", ["crossing(a)", "crossing(a, b, c)",
                                  "crossing(a, a)"])
def test_malformed_crossings_are_refused_at_parse(text):
    with pytest.raises(SchemaError):
        parse_placement(text, axis="h", where="t", landmarks=frozenset())


def test_members_that_only_meet_do_not_cross():
    """Two members sharing their ends TOUCH there; that is not a crossing.

    The distinction is the reason the finder tests the path parameter rather
    than the flattening's segment parameter, and the reason this is an error
    rather than a silent answer at the shared end.
    """
    apart = CROSSED.replace("""    from: pinch
    to: arm.end
    through:
      - {h: left,   v: centre}
      - {h: centre, v: bottom}""", """    from: pinch
    to: leg.end
    through:
      - {h: left, v: centre}""").replace(
        "  arm.end: {at: {h: right, v: centre}}\n", "")
    with pytest.raises(ResolveError, match="has no solution"):
        _resolve(apart)


# ---------------------------------------------------------------------------
# the finder itself
# ---------------------------------------------------------------------------

_RISE = (((0.0, 0.0), (0.33, 0.33), (0.67, 0.67), (1.0, 1.0)),)
_FALL = (((0.0, 1.0), (0.33, 0.67), (0.67, 0.33), (1.0, 0.0)),)


def test_the_finder_is_symmetric_in_its_arguments():
    forward = intersect_cubics(_RISE, _FALL)
    backward = intersect_cubics(_FALL, _RISE)
    assert len(forward) == len(backward) == 1
    assert forward[0][2] == backward[0][2] == (0.5, 0.5)


def test_the_finder_reports_a_shared_end_as_no_crossing():
    touching = (((1.0, 1.0), (1.3, 1.0), (1.7, 1.0), (2.0, 1.0)),)
    assert intersect_cubics(_RISE, touching) == []


def test_the_finder_reports_a_parallel_run_as_no_crossing():
    parallel = (((0.0, 0.5), (0.33, 0.83), (0.67, 1.17), (1.0, 1.5)),)
    assert intersect_cubics(_RISE, parallel) == []


def test_the_finder_reports_every_crossing_in_order():
    """A caller that needs exactly one has to be able to see that it has two."""
    loop = (((0.0, 0.0), (2.0, 2.0), (2.0, -2.0), (0.0, 0.0)),)
    line = (((-1.0, 0.3), (0.0, 0.3), (1.0, 0.3), (2.0, 0.3)),)
    hits = intersect_cubics(line, loop)
    assert len(hits) == 2
    assert hits[0][0] < hits[1][0]


def test_a_crossing_is_derived_but_not_by_stage_four_point_five():
    """The two lists say different things and the difference is the point."""
    assert "crossing" in DERIVED_KINDS
    assert "crossing" in LATE_DERIVED_KINDS
    assert set(LATE_DERIVED_KINDS) <= set(DERIVED_KINDS)


def test_the_construct_parses_to_its_two_edges():
    value = parse_placement("crossing(diagonal, bowl)", axis="h", where="t",
                            landmarks=frozenset())
    assert value.kind == "crossing"
    assert value.form == Crossing("diagonal", "bowl")
    assert value.domain == "derived"
