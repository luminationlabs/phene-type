"""``meets: around:`` -- WHERE ROUND a ring host a member leaves it.

The construct that replaced the ten ``on(<ring>, near: {h:, v:})`` hints the
ledger carried as ``seed`` rows.  Three things are worth a test and are tested
here:

1. **the grammar** -- the block's own refusals, each by name;
2. **``meets:`` as a sequence** -- one block per END, keyed by ``at:``, which
   is what g's ``link`` needs;
3. **the geometry** -- the node lands ON the host's centreline at the declared
   angle, in the host's normalised frame, and that the angle read back off the
   resolved skeleton is the number the corpus declared.

The last one is the load-bearing assertion: the whole case for the construct is
that one number names one place on a ring whatever the ring's proportion, so a
test that only checked the loader would not have checked the claim.
"""
from __future__ import annotations

import math
from pathlib import Path

import pytest

from phene_type import api
from phene_type.model.errors import SchemaError
from phene_type.schema.loader_constructs import load_meets_blocks

REPO = Path(__file__).resolve().parents[1]

#: ``(glyph, node, host edge, feature)`` -- the six meetings, and the whole of
#: them: the corpus states no seventh.
SITES = (
    ("Q", "root", "bowl", "Q@tail_joint_angle"),
    ("g", "ear.root", "eye", "g@ear_root_angle"),
    ("g", "link.top", "eye", "g@link_top_angle"),
    ("g", "link.foot", "loop", "g@link_foot_angle"),
    ("six", "joint", "loop", "six@joint_angle"),
    ("nine", "joint", "loop", "nine@joint_angle"),
)

#: The genomes that draw each form.  A grotesque genome draws a single-storey
#: g and has no eye, no loop and no link.
HOUSES = ("neutral-grotesque", "humanist", "test-double-storey",
          "test-single-storey")


# ---------------------------------------------------------------------------
# 1. the grammar
# ---------------------------------------------------------------------------

def _blocks(data):
    return load_meets_blocks(data, where="t/meets", landmarks=frozenset())


def test_around_needs_a_host():
    with pytest.raises(SchemaError, match="meets-around-needs-a-host"):
        _blocks({"at": "root", "around": "dof(x)"})


def test_around_must_be_a_dof():
    with pytest.raises(SchemaError, match="meets-around-not-a-dof"):
        _blocks({"at": "root", "host": "bowl", "around": 301.0})


def test_around_is_the_axis_seat():
    with pytest.raises(SchemaError, match="meets-around-off-the-axis"):
        _blocks({"at": "root", "host": "bowl", "seat": "rail",
                 "around": "dof(x)"})


def test_around_is_not_a_band():
    with pytest.raises(SchemaError, match="meets-around-on-a-band"):
        _blocks({"at": "band(stem, inset: 0.2)", "around": "dof(x)"})


# ---------------------------------------------------------------------------
# 2. meets: as a sequence
# ---------------------------------------------------------------------------

def test_a_mapping_is_one_block():
    blocks = _blocks({"at": "root", "host": "bowl", "seat": "rail"})
    assert len(blocks) == 1
    assert blocks[0].at == "root"


def test_two_ends_are_two_blocks():
    blocks = _blocks([{"at": "a", "host": "eye", "seat": "rail"},
                      {"at": "b", "host": "loop", "seat": "rail"}])
    assert [block.at for block in blocks] == ["a", "b"]


def test_two_blocks_may_not_name_one_end():
    with pytest.raises(SchemaError, match="meets-blocks-not-keyed"):
        _blocks([{"at": "a", "host": "eye", "seat": "rail"},
                 {"at": "a", "host": "loop", "seat": "rail"}])


def test_an_empty_list_is_refused():
    with pytest.raises(SchemaError, match="meets-blocks-empty"):
        _blocks([])


def test_the_link_states_both_of_its_ends():
    """g's ``link`` is the reason ``meets:`` is a sequence at all."""
    corpus = api.load_corpus(REPO / "corpus")
    link = corpus.characters["g"].alternates["double_storey"].edges["link"]
    assert len(link.meets) == 2
    assert {block.at for block in link.meets} == {"link.top", "link.foot"}
    assert {block.host for block in link.meets} == {"eye", "loop"}
    assert all(block.around is not None for block in link.meets)
    # and the reader that means "the one block" refuses to answer about one of
    # two, rather than silently answering about the first.
    with pytest.raises(ValueError):
        _ = link.sole_meets


# ---------------------------------------------------------------------------
# 3. the geometry -- the claim the construct rests on
# ---------------------------------------------------------------------------

def _bezier(cubic, t):
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = cubic
    m = 1.0 - t
    return (m * m * m * x0 + 3 * m * m * t * x1 + 3 * m * t * t * x2 + t ** 3 * x3,
            m * m * m * y0 + 3 * m * m * t * y1 + 3 * m * t * t * y2 + t ** 3 * y3)


def _ring_points(glyph, host):
    out = []
    for segment in glyph.segments:
        if segment.parent_edge != host:
            continue
        for cubic in segment.centerline:
            out.extend(_bezier(cubic, i / 400.0) for i in range(401))
    return out


@pytest.fixture(scope="module")
def resolved():
    corpus = api.load_corpus(REPO / "corpus")
    return {house: dict(api.resolve(corpus, api.load_genome(house),
                                    seed=7).glyphs)
            for house in HOUSES}


@pytest.fixture(scope="module")
def neutrals():
    """The declared angle of each site, off the corpus itself."""
    corpus = api.load_corpus(REPO / "corpus")
    out = {}
    for glyph, node, _host, feature in SITES:
        for alternate in corpus.characters[glyph].alternates.values():
            for edge in alternate.edges.values():
                block = edge.meets_at(node)
                if block is None or block.around is None:
                    continue
                value = block.around
                form = getattr(value, "form", None)
                out[(glyph, node)] = (float(form.default) if form is not None
                                      else float(value.number))
    return out


@pytest.mark.parametrize("glyph,node,host,feature", SITES)
def test_the_node_lands_at_the_declared_angle(resolved, neutrals,
                                              glyph, node, host, feature):
    """The resolved node's ring angle IS the corpus's declared number.

    Read back the way the population probe reads it -- off the host's resolved
    centreline, in that ring's own normalised frame -- so this test and
    ``tools/measure_junction_angle.py`` are asking the same question of the
    same geometry.  A genome that does not draw the form is skipped, and at
    least one must.
    """
    declared = neutrals[(glyph, node)]
    seen = 0
    for house, glyphs in resolved.items():
        shape = glyphs.get(glyph)
        if shape is None:
            continue
        junctions = {j.id: j for j in shape.junctions}
        if node not in junctions:
            continue
        points = _ring_points(shape, host)
        if not points:
            continue
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        left, right, bottom, top = min(xs), max(xs), min(ys), max(ys)
        cx, cy = 0.5 * (left + right), 0.5 * (bottom + top)
        ax, ay = 0.5 * (right - left), 0.5 * (top - bottom)
        px, py = junctions[node].position
        angle = math.degrees(math.atan2((py - cy) / ay, (px - cx) / ax)) % 360.0
        assert abs((angle - declared + 180.0) % 360.0 - 180.0) < 0.05, (
            f"{house}/{glyph}.{node}: read {angle:.4f}, declared {declared}")
        # and it is ON the ring, not near it
        assert min(math.dist((px, py), p) for p in points) < 1.0
        seen += 1
    assert seen, f"no shipped house draws {glyph}.{node}"


def test_the_angle_is_the_same_number_in_every_house(neutrals, resolved):
    """One declared number, one place on the ring, whatever the proportion.

    This is the property the normalised frame buys and the reason the quantity
    is stated as an angle rather than as a coordinate pair: the genomes differ
    in ink width, in cap height and in the superellipse exponent their `bowl`
    role resolves to, and the six angles do not move between them.
    """
    for glyph, node, host, _feature in SITES:
        angles = []
        for glyphs in resolved.values():
            shape = glyphs.get(glyph)
            if shape is None:
                continue
            junctions = {j.id: j for j in shape.junctions}
            if node not in junctions:
                continue
            points = _ring_points(shape, host)
            xs = [p[0] for p in points]
            ys = [p[1] for p in points]
            cx, cy = 0.5 * (min(xs) + max(xs)), 0.5 * (min(ys) + max(ys))
            ax, ay = 0.5 * (max(xs) - min(xs)), 0.5 * (max(ys) - min(ys))
            px, py = junctions[node].position
            angles.append(math.degrees(
                math.atan2((py - cy) / ay, (px - cx) / ax)) % 360.0)
        assert angles
        assert max(angles) - min(angles) < 0.05, f"{glyph}.{node}: {angles}"
