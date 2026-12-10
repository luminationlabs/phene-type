"""``Tunable.reflected``: a settable coordinate keeps its meaning under a
reflection.

The gap these tests close is the one ``corpus/punctuation/quoteright.yaml``'s
header filed in terms: a ``dof()`` placement had **no image**
under ``mirror-h``, ``mirror-v`` or
``rotate180``, because the generator would have had to write
``2c - (neutral + delta)`` and it does not have the genome's delta at load.

The answer, and every one of these tests is a face of it: **it does not have
to**.  The freedom rides into the image unchanged -- same feature, same dial,
same neutral, same ledger row -- and the one reflection is RECORDED on the form
(``Tunable.reflected``, a tuple of axis centres) and APPLIED at resolve, where
the delta exists.  That is ``Camber.reflected``'s division of labour adopted
for a coordinate instead of a sense.

Three sites waited on it, and each is asserted here in the shape it has in the
corpus: ``s``'s ``side`` waypoint under a ``mirrored`` terminator (v axis of a
point symmetry), ``z``'s ``bot.left`` under ``symmetry: generates:`` (h axis of
a point symmetry), and ``quotedblleft``'s ``rotate180`` over
``quotedblright``'s controls (both axes, a ``construction:``).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from phene_type.model.constructs import Construction, Mirrored, Symmetry
from phene_type.model.description import Alternate, Edge, Node, Waypoint
from phene_type.model.errors import SchemaError
from phene_type.model.placement import PlacementValue
from phene_type.model.placement_constructs import (
    InkValue,
    Tunable,
    reflect_about,
    reflected_source,
    reflected_value,
)
from phene_type.schema.expand import (
    TRANSFORMED_FIELDS,
    expand_alternate,
    reflect_settable,
    transform_alternate,
)

TOOLS = str(Path(__file__).resolve().parent.parent / "tools")


def _number(value: float) -> PlacementValue:
    return PlacementValue("number", number=value, source=f"{value:g}",
                          domain="axis")


def _dial(name: str = "side_height", neutral: float = 0.70) -> PlacementValue:
    """What ``axis(dof(<feature>))`` parses to, once the binding makes it a DOF."""
    return PlacementValue("tunable", form=Tunable(name, neutral),
                          source=f"axis(dof({name}))", domain="axis")


def _construction(transform: str, **kwargs) -> Construction:
    return Construction(from_letter="src", from_alternate="plain",
                        transform=transform, strength="like", **kwargs)


def _image(alternate: Alternate, transform: str) -> Alternate:
    return transform_alternate(alternate, _construction(transform),
                               where="fixture/construction")


def _point_symmetry() -> Symmetry:
    return Symmetry(kind="point",
                    about={"h": PlacementValue("centre", source="centre"),
                           "v": PlacementValue("centre", source="centre")})


# ---------------------------------------------------------------------------
# the algebra -- one function owns 2c - v, and it is an involution
# ---------------------------------------------------------------------------

def test_the_fold_is_two_c_minus_v():
    assert reflected_value(0.70, (0.5,)) == pytest.approx(0.30)
    assert reflected_value(0.90, (0.5,)) == pytest.approx(0.10)
    assert reflected_value(0.70, ()) == pytest.approx(0.70)


def test_a_reflection_about_a_centre_that_is_not_a_half():
    """``about:`` admits a frame limit as well as the centre (§4.2/B1)."""
    assert reflected_value(0.70, (0.0,)) == pytest.approx(-0.70)
    assert reflected_value(0.70, (1.0,)) == pytest.approx(1.30)


def test_reflecting_twice_about_one_centre_is_the_identity():
    """The involution is CANCELLED, not folded: an image of an image is the
    declaration, and its ``source`` says so."""
    assert reflect_about((), 0.5) == (0.5,)
    assert reflect_about((0.5,), 0.5) == ()
    assert reflect_about((0.5,), 0.25) == (0.5, 0.25)
    assert reflected_value(reflected_value(0.7, (0.5,)), (0.5,)) \
        == pytest.approx(0.7)


def test_two_different_centres_compose_to_a_translation():
    """2c2 - (2c1 - v) == v + 2(c2 - c1), which the fold computes exactly."""
    assert reflected_value(0.70, (0.5, 0.25)) == pytest.approx(0.70 - 0.5)


def test_the_source_text_wraps_and_unwraps_exactly():
    source = "axis(dof(side_height))"
    once = reflected_source(source, 0.5)
    assert once == "reflected(axis(dof(side_height)), about: 0.5)"
    assert reflected_source(once, 0.5) == source
    assert reflected_source(once, 0.25).startswith("reflected(reflected(")


def test_the_head_is_derived_only_and_the_corpus_may_not_write_it():
    """``reflected()`` is spelled by a generator and refused at the surface,
    exactly as ``ledger()`` is."""
    from phene_type.model.placement import parse_placement

    with pytest.raises(SchemaError):
        parse_placement("reflected(dof(side_height), about: 0.5)",
                        axis="v", where="fixture", landmarks=frozenset())


# ---------------------------------------------------------------------------
# construction: -- both axes, and rotate180 which reflects both
# ---------------------------------------------------------------------------

def _two_node_alternate(h: PlacementValue, v: PlacementValue) -> Alternate:
    return Alternate(
        name="plain",
        nodes={"a": Node("a", h, v),
               "b": Node("b", _number(1.0), _number(1.0))},
        edges={"limb": Edge(id="limb", role="stem", form="line",
                            from_node="a", to_node="b")},
        counters={})


@pytest.mark.parametrize("transform,axes", [
    ("mirror-h", {"h"}),
    ("mirror-v", {"v"}),
    ("rotate180", {"h", "v"}),
])
def test_a_construction_reflects_the_settable_axis_and_only_that_axis(
        transform, axes):
    """The image is the same freedom; only the reflected axis records a centre.

    A construction reflects about the FRAME's own centre -- ``about: extent``
    is this same reflection plus ``resolve._turn_about_extent``'s rigid
    translation -- so the recorded centre is 0.5 on either axis.
    """
    source = _two_node_alternate(_dial("near_control", 0.155),
                                 _dial("top_control", 1.042))
    node = _image(source, transform).nodes["a"]
    for axis, value in (("h", node.at_h), ("v", node.at_v)):
        form = value.form
        assert isinstance(form, Tunable)
        assert form.name == source.nodes["a"].__getattribute__(
            f"at_{axis}").form.name
        assert form.default == source.nodes["a"].__getattribute__(
            f"at_{axis}").form.default
        if axis in axes:
            assert form.reflected == (0.5,)
            assert value.source.startswith("reflected(")
        else:
            assert form.reflected == ()
            assert value.source == f"axis(dof({form.name}))"
        assert value.domain == "axis"          # the axis domain still rides


def test_the_image_of_an_image_is_the_declaration():
    source = _two_node_alternate(_dial("near_control", 0.155), _number(0.5))
    once = _image(source, "mirror-h")
    twice = transform_alternate(once, _construction("mirror-h"),
                                where="fixture/construction")
    value = twice.nodes["a"].at_h
    assert value.form.reflected == ()
    assert value.source == "axis(dof(near_control))"


def test_an_ink_domain_dial_reflects_through_its_wrapper():
    """``ink(dof(x))`` is a claim about the OUTLINE, and the transform maps the
    wrapper's inner value -- so the freedom reflects and the domain survives."""
    inner = PlacementValue("tunable", form=Tunable("near_control", 0.155),
                           source="dof(near_control)")
    wrapped = PlacementValue("ink", form=InkValue(inner),
                             source="ink(dof(near_control))", domain="ink")
    node = _image(_two_node_alternate(wrapped, _number(0.5)), "mirror-h"
                  ).nodes["a"]
    assert node.at_h.kind == "ink" and node.at_h.domain == "ink"
    assert node.at_h.form.inner.form.reflected == (0.5,)


# ---------------------------------------------------------------------------
# symmetry: -- the generates: path (z) and the `mirrored` terminator (s)
# ---------------------------------------------------------------------------

def test_a_generated_node_carries_the_reflected_dial():
    """``z``'s own shape: ``generates: {bot.left: top.right}`` over an
    ``axis(dof(top_corner_inboard))`` on the h axis of a point symmetry."""
    alternate = Alternate(
        name="plain",
        nodes={"top.left": Node("top.left", _number(0.0), _number(1.0)),
               "top.right": Node("top.right", _dial("top_corner_inboard", 0.90),
                                 _number(1.0))},
        edges={"top": Edge(id="top", role="arm", form="line",
                           from_node="top.left", to_node="top.right")},
        counters={},
        symmetry=Symmetry(
            kind="point",
            about={"h": PlacementValue("centre", source="centre"),
                   "v": PlacementValue("centre", source="centre")},
            maps={"top": "bottom"},
            generates={"bot.left": "top.right", "bot.right": "top.left"}))
    image = expand_alternate(alternate, where="fixture")
    made = image.nodes["bot.left"]
    assert made.at_h.form.name == "top_corner_inboard"
    assert made.at_h.form.default == pytest.approx(0.90)
    assert made.at_h.form.reflected == (0.5,)
    assert made.at_v.number == pytest.approx(0.0)     # v: top -> foot, as before


def test_a_mirrored_waypoint_carries_the_reflected_dial():
    """``s``'s own shape: a ``through:`` waypoint under the ``mirrored``
    terminator, with the dial on the **v** axis of a point symmetry."""
    alternate = Alternate(
        name="plain",
        nodes={"start": Node("start", _number(1.0), _number(0.1)),
               "end": Node("end", _number(0.0), _number(0.9))},
        edges={"spine": Edge(
            id="spine", role="spine", form="s_curve",
            from_node="start", to_node="end",
            through=(Waypoint(id="side", h=_number(0.2),
                              v=_dial("side_height", 0.70)),
                     Mirrored()))},
        counters={},
        symmetry=_point_symmetry())
    image = expand_alternate(alternate, where="fixture")
    made = [item for item in image.edges["spine"].through
            if isinstance(item, Waypoint) and item.id == "mirror(side)"]
    assert len(made) == 1
    form = made[0].v.form
    assert isinstance(form, Tunable)
    assert form.name == "side_height" and form.default == pytest.approx(0.70)
    assert form.reflected == (0.5,)
    assert made[0].h.number == pytest.approx(0.8)


def test_a_symmetry_about_a_frame_limit_records_that_centre():
    """``about:`` admits a structural centre that is not 0.5, and the centre
    the image records is the symmetry's own -- not the frame's."""
    alternate = Alternate(
        name="plain",
        nodes={"a": Node("a", _dial("reach", 0.3), _number(0.5)),
               "b": Node("b", _number(1.0), _number(1.0))},
        edges={"limb": Edge(id="limb", role="stem", form="line",
                            from_node="a", to_node="b")},
        counters={},
        symmetry=Symmetry(
            kind="mirror",
            about={"h": PlacementValue("number", number=0.0, source="0")},
            generates={"c": "a"}))
    image = expand_alternate(alternate, where="fixture")
    assert image.nodes["c"].at_h.form.reflected == (0.0,)


def test_an_unreflected_axis_is_untouched_by_a_symmetry():
    alternate = Alternate(
        name="plain",
        nodes={"a": Node("a", _number(0.3), _dial("depth", 0.4)),
               "b": Node("b", _number(1.0), _number(1.0))},
        edges={"limb": Edge(id="limb", role="stem", form="line",
                            from_node="a", to_node="b")},
        counters={},
        symmetry=Symmetry(
            kind="mirror",
            about={"h": PlacementValue("centre", source="centre")},
            generates={"c": "a"}))
    image = expand_alternate(alternate, where="fixture")
    assert image.nodes["c"].at_v.form.reflected == ()
    assert image.nodes["c"].at_v.source == "axis(dof(depth))"


# ---------------------------------------------------------------------------
# the resolver -- the delta is added first, and the sum is reflected
# ---------------------------------------------------------------------------

class _FakeGlyph:
    def __init__(self, tunables):
        self.tunables = tunables


def test_the_delta_is_dialled_before_the_reflection():
    """The point of the construct: a genome that moves the dial moves BOTH
    readings, and they stay mirror images to the unit."""
    from phene_type.resolver.resolve import _describe

    glyph = _FakeGlyph({"side_height": 0.034})
    declared = _dial("side_height", 0.70)
    image = reflect_settable(declared, 0.5, "fixture")
    here = _describe(glyph, declared, "v", "fixture")
    there = _describe(glyph, image, "v", "fixture")
    assert here == pytest.approx(0.734)
    assert there == pytest.approx(1.0 - 0.734)
    assert here + there == pytest.approx(2.0 * 0.5)


def test_an_unreflected_dial_resolves_exactly_as_before():
    """F7's warrant, asserted: the fold is the identity on an empty tuple."""
    from phene_type.resolver.resolve import _describe

    glyph = _FakeGlyph({"side_height": 0.034})
    assert _describe(glyph, _dial("side_height", 0.70), "v", "fixture") \
        == pytest.approx(0.734)


# ---------------------------------------------------------------------------
# the prose, and the census
# ---------------------------------------------------------------------------

def test_the_prose_says_the_freedom_is_the_same_one_mirrored():
    if TOOLS not in sys.path:
        sys.path.insert(0, TOOLS)
    from phene_type.schema.loader import load_corpus

    import describe as describe_tool

    load_corpus()
    said = describe_tool.say_construct(
        "reflected(dof(side_height), about: 0.5)", [], "s/spine", "v")
    assert said is not None
    assert said.startswith("at the mirror image, about the horizontal centre "
                           "line, of ")
    assert "side" in said


def test_the_census_declares_every_field_of_the_form():
    """``TRANSFORMED_FIELDS`` is the guard that stops the next field being
    forgotten, and ``Tunable`` is now a record the transform rebuilds."""
    assert TRANSFORMED_FIELDS[Tunable]["reflected"].startswith("mapped")
    assert TRANSFORMED_FIELDS[Tunable]["name"].startswith("invariant")
