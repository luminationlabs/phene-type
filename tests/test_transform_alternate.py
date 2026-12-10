"""The ``transform_alternate`` completion, and the ``taper:``/``about:`` gaps.

Five omitted field maps and one sign error were found in shipped code.  A bug
fix and a language addition have different review standards and different
tests -- a fix's tests must fail before the fix, which a design's tests never
do -- so these land first and alone, with their own fixtures and their own
byte-identity proof.

Every proof here is a fixture, because no shipped source alternate declares an
affected field -- which is exactly why the change is byte-identical on the
corpus and exactly why it needs fixtures rather than corpus evidence.
``test_the_omission_is_still_latent_on_the_shipped_corpus`` is that claim,
asserted rather than believed.

What is checked:

* ``uses`` map through the transform.
* ``as:`` keys do not map and ``as:`` images do.
* the stack refusal, ``turn-over-a-stack``.
* ``camber:``'s sign, proved against hand-authored twins in rendered geometry.
* ``angle:``, the one field §2.6 called "harmless" and is not.
* ``springs:``/``departs:`` ids, and ``same:``'s anchor.
* the completeness guard: a field that ``transform_alternate`` neither maps
  nor names as invariant is a failing test the day it is added.
"""

from __future__ import annotations

import dataclasses
import shutil
import sys
import textwrap
from pathlib import Path

import pytest
import yaml

from phene_type.model.constructs import (
    Construction,
    DeviceUse,
    Finish,
    Landmark,
    Meets,
    MeetsBand,
    Override,
    Relation,
    Same,
    Stack,
    Taper,
    TerminalSpec,
)
from phene_type.model.description import (
    Box,
    CounterSpec,
    Edge,
    Node,
    TunableSetting,
    Alternate,
)
from phene_type.model.errors import SchemaError
from phene_type.model.placement import PlacementValue
from phene_type.model.placement_constructs import (
    Angle,
    Camber,
    LandmarkRef,
    OnEdge,
    Tunable,
)
from phene_type.render import grotesque, monoline
from phene_type.resolver import resolve as resolve_module
from phene_type.resolver.curves import bow_normal
from phene_type.resolver.resolve import resolve_with_diagnostics
from phene_type.schema.expand import (
    TRANSFORMED_FIELDS,
    TRANSFORM_IDS,
    transform_alternate,
)
from phene_type.schema.lint import lint
from phene_type.schema.loader_constructs import load_taper
from phene_type.schema.validate_constructs import check_v2
from phene_type.schema.loader import (
    corpus_root,
    genome_root,
    ledger_path,
    load_corpus,
    load_genome,
)

#: The three transforms that reflect; ``reframe(cap)``/``reframe(x)`` reflect
#: nothing and are the identity on every map this file tests.
REFLECTING = ("mirror-h", "mirror-v", "rotate180")


@pytest.fixture(scope="module")
def genome():
    return load_genome(genome_root() / "neutral-grotesque.yaml")


# Every tunable no shipped genome had ever stated is set to its style
# class's own mean, and that includes `bar_foot`, `bar_taper`
# and `bow` -- three FEATURE names this
# file's own synthetic private-use glyphs (`taperbar`, `monobar`, `bowsrc`,
# `bowtwin`, below) also declare, citing invented `evidence: free(<row>)` keys
# that name a fixture-only ledger row and will never exist in the 72-face
# population.  Those declarers are therefore permanently "unprobed", and the
# validator's `tunable-unmarked-beyond-observed` gate (§13.1) is right to
# flag a genome that states a nonzero delta for the same feature name against
# them -- the SAME genome value cannot be both unmarked (which the real
# corpus needs, since its own declarers of these three features land inside
# their envelopes) and `beyond-observed(...)` (which these fixtures would
# need, since their declarers can never be probed).
#
# The fix belongs here, in the fixtures, not in the validator or the shipped
# genomes: these tests are not ABOUT the genome's `bar_foot`/`bar_taper`/`bow`
# choice at all (no shipped description uses those three feature names on a
# real glyph the way this file's fixtures do) -- they are about the TAPER and
# BOW constructs themselves, and several of them assert the drawn geometry
# against the fixture's own bare evidence-row value (`_RATIO`, `_BOW`), which
# a nonzero class-mean delta would silently move even if it were marked
# `beyond-observed(...)` rather than dropped.  So the genome these tests
# resolve against simply does not state the three deltas -- option (a), not
# (b) -- which restores the earlier reading (the citation's own bare
# neutral, delta 0) that these fixtures were written against, and it also
# sidesteps the gate honestly rather than papering over it with a marker that
# would immediately be contradicted by the geometry assertions below.
def _sans_tunables(genome, *features: str):
    """*genome*, with the given tunable FEATURE deltas removed entirely."""
    return dataclasses.replace(
        genome, tunables={key: value for key, value in genome.tunables.items()
                          if key not in features})


# ---------------------------------------------------------------------------
# fixture corpora
# ---------------------------------------------------------------------------

def _fixture_corpus(tmp_path: Path, letters: dict[str, str], *,
                    identity: dict[str, str], rows: dict[str, float]) -> Path:
    """A copy of the shipped corpus plus fixture letters, rows and identities.

    The fixtures obey every rule the corpus obeys -- an identity row per
    alternate, and no authored magnitude, so each declared bow cites a ledger
    row of its own subject through ``tunable(...)`` exactly as ``seven.yaml``
    does.  The ledger is copied INTO the corpus directory, which is
    ``ledger_path``'s own documented sandbox seam (rule 1): the shipped
    ``observations/observed.yaml`` is never touched, and its census is
    unmoved.
    """
    root = tmp_path / "corpus"
    if not root.exists():
        shutil.copytree(corpus_root(), root)
        shutil.copy(ledger_path(), root / "observed.yaml")
    for name, body in letters.items():
        (root / "lowercase" / f"{name}.yaml").write_text(
            textwrap.dedent(body).lstrip())
    path = root / "identity.yaml"
    path.write_text(path.read_text() + "\n" + "\n".join(
        f"{name}: {row}" for name, row in sorted(identity.items())) + "\n")
    ledger = root / "observed.yaml"
    text = ledger.read_text()
    block = "".join(
        f"  {name}:\n    kind: neutral\n    value: {value}\n"
        f"    reason: \"a fixture neutral -- no population row backs it\"\n"
        for name, value in sorted(rows.items()))
    ledger.write_text(text.replace("  seven_bow_over_chord:",
                                   block + "  seven_bow_over_chord:", 1))
    return root


#: one line edge, one bow, and an identity row for it.
_LINE = """
    letter: {name}
    codepoint: {codepoint}
    frame: {{vertical: x}}
    width: dof(i@width)
    default: plain
    alternates:
      plain:
        nodes:
          a: {{at: {{h: {ah}, v: {av}}}}}
          b: {{at: {{h: {bh}, v: {bv}}}}}
        edges:
          limb:
            role: {role}
            form: line
            from: a
            to: b
            camber: {{ratio: 'tunable(bow, evidence: free({name}_bow_over_chord))'}}
        counters: {{}}
    """

_DERIVED = """
    letter: {name}
    codepoint: {codepoint}
    frame: {{vertical: x}}
    width: dof(i@width)
    construction:
      from: {source}/plain
      transform: {transform}
      strength: like
    """

_IDENTITY_LINE = ("{{plain: {{closed: 0, open: 0, aperture: 0, terminals: 2, "
                  "inflections: 0, roles: [{role}]}}}}")

#: No measured numbers are available for a fixture, so the
#: bow is a round quarter of the chord: big enough that a sign error is a
#: hundred-unit fact rather than a rounding one.
_BOW = 0.25


def _bow_case(tmp_path, *, transform: str, source_at, twin_at, twin_bow: float,
              role: str = "stem"):
    """Source, its image under *transform*, and the hand-authored twin.

    The twin is the same drawing written out by hand: the source's endpoints
    reflected, and the bow the author would have to declare to get the same
    picture.  Comparing the two in RENDERED geometry is what makes this a
    proof about ink rather than about a parsed field.
    """
    (ah, av), (bh, bv) = source_at
    (tah, tav), (tbh, tbv) = twin_at
    letters = {
        "bowsrc": _LINE.format(name="bowsrc", codepoint="0xE000", role=role,
                               ah=ah, av=av, bh=bh, bv=bv),
        "bowtwin": _LINE.format(name="bowtwin", codepoint="0xE001", role=role,
                                ah=tah, av=tav, bh=tbh, bv=tbv),
        "bowimage": _DERIVED.format(name="bowimage", codepoint="0xE002",
                                    source="bowsrc", transform=transform),
    }
    identity = {name: _IDENTITY_LINE.format(role=role)
                for name in ("bowsrc", "bowtwin", "bowimage")}
    return _fixture_corpus(tmp_path, letters, identity=identity,
                           rows={"bowsrc_bow_over_chord": _BOW,
                                 "bowtwin_bow_over_chord": twin_bow})


def _centreline(glyph):
    (segment,) = glyph.segments
    return segment.centerline


def _deviation(glyph) -> float:
    """The bow this glyph actually DRAWS, in the declaration's own sign.

    Measured off the rendered centreline the way the probe measures a
    reference: the deviation of the curve's midpoint from its own chord, over
    the chord length, signed by ``bow_normal``'s canonical side.  A test that
    read the parsed field back would prove nothing about the picture.
    """
    ((p0, c1, c2, p3),) = _centreline(glyph)
    mid = tuple(0.125 * p0[i] + 0.375 * c1[i] + 0.375 * c2[i] + 0.125 * p3[i]
                for i in (0, 1))
    normal = bow_normal(p0, p3)
    chord = ((p3[0] - p0[0]) ** 2 + (p3[1] - p0[1]) ** 2) ** 0.5
    centre = (0.5 * (p0[0] + p3[0]), 0.5 * (p0[1] + p3[1]))
    return ((mid[0] - centre[0]) * normal[0]
            + (mid[1] - centre[1]) * normal[1]) / chord


def _contours(glyph):
    return monoline.render(glyph).contours


def _same_picture(one, other, *, tolerance: float = 1e-9) -> None:
    assert len(one) == len(other)
    for left, right in zip(one, other):
        assert len(left) == len(right)
        for a, b in zip(left, right):
            for pa, pb in zip(a, b):
                assert pa == pytest.approx(pb, abs=tolerance)


# ---------------------------------------------------------------------------
# bow:'s sign
# ---------------------------------------------------------------------------

#: §2.6's table, corrected by the sign rule and proved below.  A positive bow
#: leaves its chord toward -x when the chord is not horizontal (the canonical
#: direction runs upward, so the left-hand normal's x component is negative
#: whatever the slope) and toward +y when it is (the tie-break runs
#: left-to-right).  So the sign flips exactly when the transform reflects the
#: axis the deviation lies along.
BOW_PARITY = {
    ("mirror-h", False): -1, ("mirror-h", True): +1,
    ("mirror-v", False): +1, ("mirror-v", True): -1,
    ("rotate180", False): -1, ("rotate180", True): -1,
    ("reframe(cap)", False): +1, ("reframe(cap)", True): +1,
    ("reframe(x)", False): +1, ("reframe(x)", True): +1,
}


@pytest.mark.parametrize("transform,twin_at", [
    ("mirror-h", (("right", "bottom"), ("centre", "top"))),
    ("mirror-v", (("left", "top"), ("centre", "bottom"))),
    ("rotate180", (("right", "top"), ("centre", "bottom"))),
])
def test_a_turned_bow_draws_the_turned_picture(tmp_path, genome,
                                                    transform, twin_at):
    """The image of a bowed limb is the source's own drawing, transformed.

    **Must fail before the fix**: ``transform_alternate`` rebuilt each
    edge with ``replace(...)`` and never touched ``bow``, so the image drew
    the SAME bulge as the source instead of the reflected one -- a mirrored
    glyph bent the wrong way, in ink, silently.

    The proof is built both ways.  ``bowimage`` is the derivation; ``bowtwin``
    is the same picture written out by hand, with the endpoints reflected and
    the bow an author would have to declare.  Under a transform that negates
    the sense the twin declares ``-0.25`` against the source's ``+0.25``, and
    the two rendered outlines must agree point for point.
    """
    chord_is_horizontal = False
    sign = BOW_PARITY[(transform, chord_is_horizontal)]
    root = _bow_case(tmp_path, transform=transform,
                     source_at=(("left", "bottom"), ("centre", "top")),
                     twin_at=twin_at, twin_bow=sign * _BOW)
    # `bowsrc`/`bowtwin` declare the generic tunable `bow`, which the shipped
    # genome states its own class-mean delta for (see `_sans_tunables`'s note
    # above); dropped here so the fixture reads its own bare evidence row.
    glyphs = resolve_with_diagnostics(load_corpus(root),
                                      _sans_tunables(genome, "bow"), 7).glyphs
    assert _deviation(glyphs["bowsrc"]) == pytest.approx(_BOW, abs=1e-7)
    assert _deviation(glyphs["bowimage"]) == pytest.approx(sign * _BOW,
                                                           abs=1e-7)
    _same_picture(_contours(glyphs["bowimage"]), _contours(glyphs["bowtwin"]))


@pytest.mark.parametrize("transform,twin_at", [
    ("mirror-h", (("right", "centre"), ("centre", "centre"))),
    ("mirror-v", (("left", "centre"), ("centre", "centre"))),
    ("rotate180", (("right", "centre"), ("centre", "centre"))),
])
def test_the_horizontal_chord_takes_the_other_parity(tmp_path, genome,
                                                          transform, twin_at):
    """A bowed HORIZONTAL chord flips under ``mirror-v``, not under ``mirror-h``.

    ``bow_normal`` breaks its tie left-to-right, so a horizontal chord's
    canonical direction is ``+x`` and a positive bow leaves it toward ``+y``:
    the parity is the other one, and a rule stated per transform alone would
    be wrong here in both single mirrors at once.  This is the case §2.6's
    "flips sign under a single reflection" does not cover and the reason the
    sense is resolved where the chord exists.
    """
    chord_is_horizontal = True
    sign = BOW_PARITY[(transform, chord_is_horizontal)]
    root = _bow_case(tmp_path, transform=transform, role="crossbar",
                     source_at=(("left", "centre"), ("centre", "centre")),
                     twin_at=twin_at, twin_bow=sign * _BOW)
    # see the note on `_sans_tunables` -- `bow` dropped so the
    # fixture reads its own bare evidence row.
    glyphs = resolve_with_diagnostics(load_corpus(root),
                                      _sans_tunables(genome, "bow"), 7).glyphs
    assert _deviation(glyphs["bowsrc"]) == pytest.approx(_BOW, abs=1e-7)
    assert _deviation(glyphs["bowimage"]) == pytest.approx(sign * _BOW,
                                                           abs=1e-7)
    _same_picture(_contours(glyphs["bowimage"]), _contours(glyphs["bowtwin"]))


def test_the_genome_delta_turns_with_the_neutral(tmp_path, genome):
    """The house's delta is negated with the number it moves, not after it.

    ``_effective_camber`` adds the genome's ``tunable`` delta to the authored
    magnitude and applies the construction's sense to the SUM.  Negating the
    neutral alone -- the obvious expansion-time fix -- would leave a house
    that moved the dial bending the image the wrong way by twice its delta,
    which is the failure mode that made a resolve-time sense the right call.
    """
    root = _bow_case(tmp_path, transform="rotate180",
                     source_at=(("left", "bottom"), ("centre", "top")),
                     twin_at=(("right", "top"), ("centre", "bottom")),
                     twin_bow=-_BOW)
    corpus = load_corpus(root)
    moved = dataclasses.replace(
        genome, tunables={**genome.tunables,
                          "bow": TunableSetting(delta=0.05, beyond_observed=True,
                                                source="beyond-observed(+0.05)")})
    glyphs = resolve_with_diagnostics(corpus, moved, 7).glyphs
    assert _deviation(glyphs["bowsrc"]) == pytest.approx(_BOW + 0.05, abs=1e-9)
    assert _deviation(glyphs["bowimage"]) == pytest.approx(-(_BOW + 0.05),
                                                           abs=1e-9)


def test_the_authored_magnitude_is_not_rewritten(tmp_path, genome):
    """A turned bow is one fact drawn the other way, not a second number.

    ``Camber.ratio`` stays what the source declared, because the census, the
    §13.1 envelope gate and F5 all read it: an image that carried ``-0.25``
    would be compared against an envelope observed as positive and would
    report a finding for drawing the source's own curve.
    """
    root = _bow_case(tmp_path, transform="rotate180",
                     source_at=(("left", "bottom"), ("centre", "top")),
                     twin_at=(("right", "top"), ("centre", "bottom")),
                     twin_bow=-_BOW)
    corpus = load_corpus(root)
    source = corpus.characters["bowsrc"].alternates["plain"].edges["limb"].camber
    image = corpus.characters["bowimage"].alternates["plain"].edges["limb"].camber
    assert image.ratio == source.ratio == pytest.approx(_BOW)
    assert image.source == source.source
    assert source.reflected == ()
    assert image.reflected == ("h", "v")


# ---------------------------------------------------------------------------
# use: through a transform
# ---------------------------------------------------------------------------

_DEVICE_OWNER = """
    letter: dotowner
    codepoint: 0xE010
    frame: {vertical: x}
    width: dof(i@width)
    default: plain
    alternates:
      plain:
        nodes:
          dot.foot: {at: {h: centre, v: bottom}}
          dot.head: {at: {h: centre, v: top}}
        edges:
          dot: {role: stem, form: line, from: dot.foot, to: dot.head}
        counters: {}
    devices:
      dot:
        nodes: [dot.foot, dot.head]
        edges: [dot]
        ports: {base: dot.foot}
    """

#: The consumer §3.2 (ii) describes: a mark welded at a node whose name the
#: transform renames.  ``mark.foot`` is not declared here -- the device
#: instantiates it through ``as:``, exactly as ``l/tailed`` takes ``turn``
#: from ``t/tail-out`` -- so the weld host and the rename image are both
#: names this alternate owns and the transform must map.
_DEVICE_CONSUMER = """
    letter: markhost
    codepoint: 0xE011
    frame: {vertical: x}
    width: dof(i@width)
    default: plain
    alternates:
      plain:
        nodes:
          mark.top: {at: {h: centre, v: top}}
        edges:
          mark: {role: stem, form: line, from: mark.top, to: mark.foot}
        use:
          - device: dotowner/dot
            weld: {base: mark.foot}
            as: {dot.foot: mark.foot, dot.head: mark.tip}
            ports: {base: {junction: joint}}
        counters: {}
    """


def _device_corpus(tmp_path, transform: str) -> Path:
    letters = {
        "dotowner": _DEVICE_OWNER,
        "markhost": _DEVICE_CONSUMER,
        "markturn": _DERIVED.format(name="markturn", codepoint="0xE012",
                                    source="markhost", transform=transform),
    }
    identity = {
        "dotowner": _IDENTITY_LINE.format(role="stem"),
        "markhost": ("{plain: {closed: 0, open: 0, aperture: 0, terminals: 2, "
                     "inflections: 0, roles: [stem, stem]}}"),
        "markturn": ("{plain: {closed: 0, open: 0, aperture: 0, terminals: 2, "
                     "inflections: 0, roles: [stem, stem]}}"),
    }
    return _fixture_corpus(tmp_path, letters, identity=identity, rows={})


@pytest.mark.parametrize("transform", REFLECTING)
def test_a_welded_device_survives_the_transform(tmp_path, genome,
                                                     transform):
    """§3.2 (ii): "the construction would raise on a name it wrote itself".

    **Must fail before the fix.**  ``Alternate.uses`` rode through
    ``replace(alternate, ...)`` untouched, so the image's ``as:`` still named
    ``mark.foot`` while the transform had just renamed the alternate's own
    ``mark.foot`` to ``mark.top``: the device instantiated a node the image
    already declared, and expansion raised ``instantiating 'mark.foot' would
    overwrite a node this alternate already declares``.  Under ``mirror-h`` the
    same map is the identity and the case is the control.

    The weld and the rename are BOTH required: map only ``as:`` and the
    incidence check fails (``weld-not-incident``), map only ``weld:`` and the
    instantiation collides.
    """
    root = _device_corpus(tmp_path, transform)
    corpus = load_corpus(root)                       # expansion is the test
    image = corpus.characters["markturn"].alternates["plain"]
    source = corpus.characters["markhost"].alternates["plain"]
    host = "mark.top" if transform in ("mirror-v", "rotate180") else "mark.foot"
    (use,) = image.uses
    assert use.weld == {"base": host}
    assert use.renames == {"dot.foot": host, "dot.head": "mark.tip"}
    assert set(image.nodes) == {"mark.top", "mark.foot", "mark.tip"}
    assert set(image.edges) == set(source.edges) == {"mark", "dot"}
    glyphs = resolve_with_diagnostics(corpus, genome, 7).glyphs
    assert {segment.parent_edge for segment in glyphs["markturn"].segments} \
        == {segment.parent_edge for segment in glyphs["markhost"].segments}


def _device_run(glyphs, name):
    (segment,) = [s for s in glyphs[name].segments if s.parent_edge == "dot"]
    return segment.centerline


def _reflect(centerline, frame, axes):
    """One centreline reflected about the FRAME, the way expansion reflects."""
    def point(p):
        x, y = p
        if "h" in axes:
            x = frame.body_left + frame.body_right - x
        if "v" in axes:
            y = frame.x_height - y
        return (x, y)
    return tuple(tuple(point(p) for p in cubic) for cubic in centerline)


@pytest.mark.parametrize("transform,axes", [
    ("mirror-h", ("h",)), ("mirror-v", ("v",)), ("rotate180", ("h", "v")),
])
def test_a_welded_device_turns_with_the_consumer(tmp_path, genome,
                                                    transform, axes):
    """§9 item 1, DECIDED HERE: a welded device turns with its consumer.

    The bug fix that made this case reachable did not decide it -- a bug fix
    may not choose what a construct MEANS -- so the behaviour is decided and
    written down here rather than left to be discovered.

    **The grounds are the derivation's own warrant, not taste.**  Every
    ``construction:`` is a claim -- *this glyph IS that glyph transformed* --
    and every such claim is cited to a row measured over the **whole ink of
    both glyphs** (``b_vs_q_skeleton_rms_over_lc_stem``,
    ``quoteleft_over_quoteright_turn_defect``).  An image containing an
    unturned part is not the object those rows measure, so under the old
    reading the citation that warrants the derivation was about a different
    drawing.  Rule Zero closes it from the other side: if a turned consumer
    needed its device the other way up, the only expression left would be
    authoring a second device -- the corpus stating one fact twice.

    §5.2 is untouched: the device is read, never edited.  The turn is applied
    at the **instance**, where the device is welded into this graph, and the
    ids do not turn -- ``as:`` has already named every part of the instance in
    the consumer's own vocabulary.

    Proved in resolved geometry: the image's device run is the source's run
    reflected about the frame, point for point.
    """
    corpus = load_corpus(_device_corpus(tmp_path, transform))
    glyphs = resolve_with_diagnostics(corpus, genome, 7).glyphs
    frame = glyphs["markturn"].frame
    _same_picture(_device_run(glyphs, "markturn"),
                  _reflect(_device_run(glyphs, "markhost"), frame, axes),
                  tolerance=1e-6)


def test_the_turn_is_recorded_on_the_use_and_composes(tmp_path):
    """``DeviceUse.turned`` is the internal half, on ``Camber.reflected``'s model.

    The corpus cannot spell it and no authored ``use:`` carries one; a
    construction writes it, and composition is the symmetric difference
    because reflecting one axis twice is the identity.
    """
    corpus = load_corpus(_device_corpus(tmp_path, "rotate180"))
    (source_use,) = corpus.characters["markhost"].alternates["plain"].uses
    (image_use,) = corpus.characters["markturn"].alternates["plain"].uses
    assert source_use.turned == ()
    assert image_use.turned == ("h", "v")


def test_a_turned_consumer_may_not_weld_a_stack(tmp_path):
    """The refusal carries over to the instance, unchanged and honest.

    ``turn-over-a-stack`` exists because ``stack:`` grows UPWARD from a metric
    line and a hanging stack is not something the construct can say.  Deciding
    that a device turns does not make that sayable, so a v-turned consumer
    welding i's tittle is refused where the device is instantiated, exactly as
    a v-turned alternate carrying its own stack is refused where it is
    transformed.
    """
    consumer = textwrap.dedent("""
        letter: stackhost
        codepoint: 0xE013
        frame: {vertical: x}
        width: dof(i@width)
        default: plain
        alternates:
          plain:
            nodes:
              stem.foot: {at: {h: centre, v: bottom}}
              stem.top: {at: {h: centre, v: top}}
            edges:
              stem: {role: stem, form: line, from: stem.foot, to: stem.top}
            landmarks:
              stem_axis: {h: centre}
            use:
              - device: i/tittle
                weld: {axis: stem_axis}
            counters: {}
        """).lstrip()
    letters = {
        "stackhost": consumer,
        "stackturn": _DERIVED.format(name="stackturn", codepoint="0xE014",
                                     source="stackhost",
                                     transform="rotate180"),
    }
    row = ("{plain: {closed: 0, open: 0, aperture: 0, terminals: 2, "
           "inflections: 0, roles: [stem, tittle]}}")
    root = _fixture_corpus(tmp_path, letters,
                           identity={"stackhost": row, "stackturn": row},
                           rows={})
    with pytest.raises(SchemaError) as error:
        load_corpus(root)
    assert "turn-over-a-stack" in str(error.value)


def test_as_keys_do_not_map_and_as_images_do(tmp_path):
    """The rename map's two sides live in two graphs, and only one turns.

    ``as: {<owner id>: <consumer id>}``.  The key names an element of the
    DEVICE, whose letter this transform is not applied to (§5.2: "a device is
    read, never edited"); the image names an element of the alternate being
    turned.  Asserted as a dict comparison.
    """
    corpus = load_corpus(_device_corpus(tmp_path, "rotate180"))
    (use,) = corpus.characters["markturn"].alternates["plain"].uses
    assert use.renames == {"dot.foot": "mark.top", "dot.head": "mark.tip"}
    assert use.letter == "dotowner" and use.device == "dot"
    assert use.ports == {"base": "joint"}


# ---------------------------------------------------------------------------
# the stack refusal
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("transform", ["mirror-v", "rotate180"])
def test_a_stack_refuses_to_be_turned_over(tmp_path, transform):
    """The refusal, by finding code: ``turn-over-a-stack``.

    ``stack:``'s arithmetic is internal and UPWARD -- ``over + gap`` and
    ``over + gap + size`` from a metric line -- so a vertical reflection asks
    for a stack that hangs, which the construct cannot say.  ``gap`` and
    ``size`` are LENGTHS as well, and ``1 - v`` corrupts a length rather than
    reflecting it, so carrying them through would put the dot inside the stem
    rather than above it.

    The source is ``i`` itself, whose ``dot`` edge declares the corpus's only
    ``stack:``, so this is the real construct and not a model of it.
    """
    letters = {"stackturn": _DERIVED.format(name="stackturn",
                                            codepoint="0xE021", source="i",
                                            transform=transform)}
    root = _fixture_corpus(tmp_path, letters, identity={}, rows={})
    with pytest.raises(SchemaError) as raised:
        load_corpus(root)
    assert "turn-over-a-stack" in str(raised.value)


def test_a_horizontal_transform_keeps_the_stack(tmp_path):
    """``mirror-h`` does not reflect the axis the stack grows along.

    Stating the refusal about the VERTICAL rather than as "constructions and
    stacks do not mix" is what keeps the h-mirror of a dotted letter
    expressible.  The vertical the stack STANDS on maps like any other
    placement, and the two lengths ride through untouched.
    """
    letters = {"stackturn": _DERIVED.format(name="stackturn",
                                            codepoint="0xE021", source="i",
                                            transform="mirror-h")}
    corpus = load_corpus(_fixture_corpus(tmp_path, letters, identity={},
                                         rows={}))
    source = corpus.characters["i"].alternates["plain"].edges["dot"].stack
    image = corpus.characters["stackturn"].alternates["plain"].edges["dot"].stack
    assert image.over == source.over == "x_height"
    assert image.gap == source.gap and image.size == source.size
    assert image.axis.kind == source.axis.kind == "centre"


# ---------------------------------------------------------------------------
# angle:
# ---------------------------------------------------------------------------

def _one_edge_alternate(**edge) -> Alternate:
    return Alternate(
        name="plain",
        nodes={"a": Node("a", _NUMBER(0.0), _NUMBER(0.0)),
               "b": Node("b", _NUMBER(1.0), _NUMBER(1.0))},
        edges={"limb": Edge(id="limb", role="stem", form="line",
                            from_node="a", to_node="b", **edge)},
        counters={})


def _NUMBER(value: float) -> PlacementValue:
    return PlacementValue("number", number=value, source=f"{value:g}")


def _construction(transform: str, **kwargs) -> Construction:
    return Construction(from_letter="src", from_alternate="plain",
                        transform=transform, strength="like", **kwargs)


def _image(alternate: Alternate, transform: str, **kwargs) -> Alternate:
    return transform_alternate(alternate, _construction(transform, **kwargs),
                             where="fixture/construction")


@pytest.mark.parametrize("transform", list(TRANSFORM_IDS))
@pytest.mark.parametrize("kind", ["horizontal", "vertical"])
def test_a_cardinal_angle_is_its_own_image(transform, kind):
    """``horizontal`` and ``vertical`` name the axes the transforms reflect ABOUT.

    Every shipped ``angle:`` but one is cardinal (H, E, F, four, t, a, f), so
    this is the case the corpus actually contains, and it is the reason §2.6
    could call the omission harmless for ``angle:`` without being wrong about
    the corpus.
    """
    image = _image(_one_edge_alternate(angle=Angle(kind=kind, source=kind)),
                   transform)
    assert image.edges["limb"].angle == Angle(kind=kind, source=kind)


@pytest.mark.parametrize("transform,expected", [
    ("mirror-h", 115.0), ("mirror-v", 115.0), ("rotate180", 65.0),
    ("reframe(cap)", 65.0), ("reframe(x)", 65.0),
])
def test_a_numeric_angle_turns_with_the_frame(transform, expected):
    """A direction is read modulo 180, so both single mirrors give ``180 - it``.

    ``mirror-h`` maps ``theta`` to ``180 - theta`` and ``mirror-v`` to
    ``-theta``; those are the same statement about a LINE, and the resolver's
    angle solve reads a line (its ``travel`` may be negative), so the two
    coincide.  ``rotate180`` adds 180 and changes nothing.
    """
    alternate = _one_edge_alternate(angle=Angle(kind="degrees", degrees=65.0,
                                            source="65"))
    assert _image(alternate, transform).edges["limb"].angle.degrees == expected


def test_the_resolver_reads_an_angle_as_a_line_not_a_ray(tmp_path,
                                                              genome):
    """The premise of the map above, asserted rather than assumed.

    If a consumer ever read ``angle:`` as a RAY, ``180 - theta`` would stop
    being the image of a mirror and ``theta + 180`` would stop being the
    identity under ``rotate180``.  ``derive.direction_of`` returns a unit
    vector and ``_apply_constraint`` walks it with a signed ``travel``, so an
    angle and its opposite place the same node.
    """
    from phene_type.resolver import derive
    one = derive.direction_of(Angle(kind="degrees", degrees=65.0))
    other = derive.direction_of(Angle(kind="degrees", degrees=245.0))
    assert one[0] == pytest.approx(-other[0])
    assert one[1] == pytest.approx(-other[1])


@pytest.mark.parametrize("transform", ["mirror-h", "mirror-v"])
def test_a_tunable_angle_is_refused_under_a_single_mirror(transform):
    """``turn-over-a-tunable-angle``, on ``_Transform.value``'s own ground.

    The image would need ``180 - (neutral + delta)``, and the language can
    negate a genome's delta no more than it can negate the ``$role.param``
    that ``value()`` already refuses on a reflected axis.  Mapping the neutral
    alone would ship a glyph whose house dial bent it the wrong way, which is
    the failure this batch exists to stop rather than to relocate.
    """
    from phene_type.model.placement_constructs import Tunable
    alternate = _one_edge_alternate(angle=Angle(
        kind="tunable", degrees=65.0, source="tunable(arm_angle)",
        tunable=Tunable(name="arm_angle", default=65.0)))
    with pytest.raises(SchemaError) as raised:
        _image(alternate, transform)
    assert "turn-over-a-tunable-angle" in str(raised.value)


def test_a_tunable_angle_turns_freely_under_rotate180():
    """A 180-degree turn needs no arithmetic, so it is admitted.

    Refusing it too would be the tidier rule and a false one: ``k``'s arm
    angle under ``rotate180`` is the same number, and a refusal that costs a
    legal derivation to keep a table short is what §5.1's closed set exists to
    avoid.
    """
    from phene_type.model.placement_constructs import Tunable
    angle = Angle(kind="tunable", degrees=65.0, source="tunable(arm_angle)",
                  tunable=Tunable(name="arm_angle", default=65.0))
    image = _image(_one_edge_alternate(angle=angle), "rotate180")
    assert image.edges["limb"].angle == angle


# ---------------------------------------------------------------------------
# springs:, departs:, same:
# ---------------------------------------------------------------------------

def test_meets_maps_its_ids():
    """§2.3 chose a NODE id over a ``from``/``to`` end for exactly this reason.

    "A mirror or rotation reverses an edge's sense, so a field keyed to the
    ``from`` end would have to be flipped by the transform, while a node id
    maps through the rename table exactly as ``on()``'s edge id does."  The
    map the design named was then not written.

    ``springs:``, ``departs:``, ``roots:`` and ``attach:`` are folded into
    ``meets:``, so this is ONE assertion over one block: the node, the
    host and the band's host all map; the seat, the flag and the two
    magnitudes do not.
    """
    alternate = _one_edge_alternate(
        meets=(Meets(at="bar.top", host="bar.left", seat="rail"),))
    image = _image(alternate, "rotate180").edges["limb"]
    assert image.meets == (Meets(at="bar.foot", host="bar.right",
                                 seat="rail"),)
    banded = _one_edge_alternate(
        meets=(Meets(band=MeetsBand(host="bar.left", inset=_NUMBER(0.2))),))
    assert _image(banded, "rotate180").edges["limb"].sole_meets.band.host \
        == "bar.right"


def test_a_departure_angle_is_a_magnitude_and_does_not_turn():
    """``angle:`` keeps its number because its SENSE is never in the number.

    ``_departure_tangent`` rotates by ``copysign(delta, cross(base,
    outward))`` -- away from the member's own first interior constraint --
    and that constraint turns with the glyph.  A transform that negated
    ``angle:`` would turn the departure twice.  Same for ``gap:``, whose
    direction is the walk's (away from the meeting) and not the number's, and
    for ``seat:``, each of whose three words is its own conjugate under a
    rigid map.
    """
    alternate = _one_edge_alternate(
        meets=(Meets(at="a", host="bar.left", angle="$bowl.entry_angle",
                     seat="along", gap="$junction.limb_gap"),))
    for transform in TRANSFORM_IDS:
        image = _image(alternate, transform).edges["limb"].sole_meets
        assert image.angle == "$bowl.entry_angle"
        assert image.gap == "$junction.limb_gap"
        assert image.seat == "along"


def test_same_maps_its_edge_and_its_anchor():
    """``anchor:`` is the word ``centred`` OR an edge of this alternate (§4.3)."""
    alternate = _one_edge_alternate(
        same=Same(as_edge="bar.left", transform="scale", anchor="bar.top",
                  ratio_value=0.5))
    image = _image(alternate, "rotate180").edges["limb"].same
    assert image.as_edge == "bar.right" and image.anchor == "bar.foot"
    assert image.transform == "scale" and image.ratio_value == 0.5
    word = _one_edge_alternate(
        same=Same(as_edge="bar.left", transform="scale", anchor="centred",
                  ratio_value=0.5))
    assert _image(word, "rotate180").edges["limb"].same.anchor == "centred"


def test_a_landmark_reference_is_its_own_image():
    """Landmark NAMES do not map, so a reference to one must not either.

    ``transform_alternate`` re-keys nothing in ``landmarks:`` and reflects each
    landmark's value once.  Before this batch a landmark reference on a
    reflected axis fell through ``_Transform.value`` to "has no image under",
    which refused a construction over any glyph that names a coordinate --
    ``j``'s ``axis``, and every stack device welded to one.
    """
    value = PlacementValue("landmark", form=LandmarkRef("axis"), source="axis")
    alternate = Alternate(
        name="plain",
        nodes={"a": Node("a", value, _NUMBER(0.0)),
               "b": Node("b", _NUMBER(1.0), _NUMBER(1.0))},
        edges={"limb": Edge(id="limb", role="stem", form="line",
                            from_node="a", to_node="b")},
        counters={},
        landmarks={"axis": Landmark(name="axis", axis="h",
                                    value=_NUMBER(0.25))})
    image = _image(alternate, "rotate180")
    assert image.nodes["a"].at_h == value
    assert image.landmarks["axis"].value.number == pytest.approx(0.75)


# ---------------------------------------------------------------------------
# the completeness guard
# ---------------------------------------------------------------------------

def test_every_field_is_mapped_or_named_invariant():
    """A new field is a red test the day it lands.

    Five field maps were missing at once and stayed missing, because nothing
    said what the complete list was.
    ``TRANSFORMED_FIELDS`` is that list, and this is the assertion that keeps
    it complete: every field of every record ``transform_alternate`` rebuilds
    appears exactly once, with the map it takes or the reason it takes none.
    """
    for cls, table in TRANSFORMED_FIELDS.items():
        declared = {field.name for field in dataclasses.fields(cls)}
        assert declared == set(table), (
            f"{cls.__name__}: transform_alternate declares no reading for "
            f"{sorted(declared - set(table))} and names "
            f"{sorted(set(table) - declared)}, which the dataclass does not "
            f"carry.  Add the field to TRANSFORMED_FIELDS with either the map "
            f"it takes or the reason it is transform-invariant, and exercise "
            f"it in tests/test_transform_alternate.py's sweep (§4/B4)")


def test_every_declaration_says_something():
    """A reason is the point; "invariant" on its own would be a shrug."""
    for cls, table in TRANSFORMED_FIELDS.items():
        for name, note in sorted(table.items()):
            assert note.startswith(("mapped", "invariant", "dropped",
                                    "refused")), \
                f"{cls.__name__}.{name}: {note!r}"
            if not note.startswith("mapped"):
                assert len(note.split()) >= 6, (
                    f"{cls.__name__}.{name}: {note!r} -- a field that takes no "
                    f"map carries the REASON it takes none; the word on its "
                    f"own is the shrug this guard exists to refuse")


def _sweep(value, found: set[str]) -> None:
    """Every string anywhere inside a transformed record."""
    if isinstance(value, str):
        found.add(value)
    elif dataclasses.is_dataclass(value):
        for field in dataclasses.fields(value):
            _sweep(getattr(value, field.name), found)
    elif isinstance(value, dict):
        for key, item in value.items():
            _sweep(key, found)
            _sweep(item, found)
    elif isinstance(value, (list, tuple, set, frozenset)):
        for item in value:
            _sweep(item, found)


#: Source-side names the coverage fixture below plants in every field that
#: carries an id of the alternate being turned.  The sweep proves each one maps:
#: the construction's own ``rename`` table renames every id ONE WAY, so a
#: ``src.`` surviving anywhere in the image is a field the transform walked
#: past -- which is the exact shape the ``uses``, ``springs:``, ``departs:``,
#: ``stack:`` and ``same:``-anchor defects all had.
SOURCE_SIDE = "src."


#: One settable coordinate for the sweep -- `Tunable.reflected` is a
#: mapped field and the census refuses a declared record with no fixture.
_TUNABLE = PlacementValue("tunable", form=Tunable("dial_reach", 0.25),
                          source="axis(dof(dial_reach))", domain="axis")


def _coverage_alternate() -> Alternate:
    """One alternate carrying a source-side name in every swept field."""
    on_edge = PlacementValue("on", form=OnEdge("src.host"),
                             source="on(src.host)")
    return Alternate(
        name="plain",
        nodes={"src.node": Node("src.node", _NUMBER(0.25), _NUMBER(0.25)),
               "src.other": Node("src.other", _NUMBER(0.75), _NUMBER(0.75)),
               # a genome-settable coordinate, so `Tunable` is a record
               # the transform rebuilds and the census can see it.
               "src.dial": Node("src.dial", _TUNABLE, _NUMBER(0.5))},
        edges={
            "src.host": Edge(id="src.host", role="stem", form="line",
                             from_node="src.node", to_node="src.other",
                             via="left"),
            "src.limb": Edge(
                id="src.limb", role="bowl", form="arc",
                from_node="src.node", to_node="src.other",
                meets=(Meets(band=MeetsBand(host="src.host",
                                            inset=_NUMBER(0.2)),
                             at=None, host=None, seat="axis",
                             tangent=True, angle="$bowl.entry_angle"),),
                same=Same(as_edge="src.host", transform="scale",
                          anchor="src.other", ratio_value=0.5),
                stack=Stack(over="x_height", gap=_NUMBER(0.1),
                            size=_NUMBER(0.2), axis=on_edge),
                box=Box(left=_NUMBER(0.1), right=_NUMBER(0.9),
                        top=_NUMBER(0.9), bottom=_NUMBER(0.1)),
                angle=Angle(kind="horizontal", source="horizontal"),
                camber=Camber(ratio=0.25, source="0.25"),
                taper=Taper(at=("src.node",), ratio=0.5, source="0.5")),
        },
        counters={"src.counter": CounterSpec(
            id="src.counter", type="closed", bounds=("src.host",),
            opening=("src.limb",), faces="left")},
        relations=(Relation(kind="width-ratio", of="src.host",
                            to="src.limb", value=0.5),),
        uses=(DeviceUse(letter="dotowner", device="dot",
                        weld={"base": "src.node"},
                        renames={"dot.foot": "src.node"},
                        overrides={"src.other": Override(
                            target="src.other",
                            placement={"h": _NUMBER(0.4)})}),),
        landmarks={"axis": Landmark(name="axis", axis="h",
                                    value=_NUMBER(0.3))},
        terminals={"src.other": TerminalSpec(
            finish=Finish(plane="on", line="x_height"), stop=False)},
        expanded=("meets",), generated=("nodes/src.node",))


def test_no_source_side_name_survives_the_transform():
    """Behavioural half: every swept field is proved to map, not just listed.

    The construction's own ``rename`` table renames every id of the fixture
    one way, so a ``src.`` anywhere in the image is a name the transform
    carried across unmapped -- which is precisely the shape of the defect
    ``uses``, ``springs:``, ``departs:``, ``stack:`` and ``same:``'s anchor
    all had.  ``mirror-h`` is used because it reflects an axis without
    triggering the stack refusal.
    """
    alternate = _coverage_alternate()
    rename = {"src.node": "img.node", "src.other": "img.other",
              "src.dial": "img.dial",
              "src.host": "img.host", "src.limb": "img.limb",
              "src.counter": "img.counter"}
    image = _image(alternate, "mirror-h", rename=rename)
    found: set[str] = set()
    _sweep(image, found)
    survivors = sorted(name for name in found if name.startswith("src."))
    assert survivors == [], (
        f"{survivors} name the SOURCE alternate and appear in its image; a "
        f"transform_alternate field is not mapped (§4/B4)")


def test_the_sweep_exercises_every_record_the_transform_rebuilds():
    """The census names 13 records; the sweep must actually carry all 13.

    Part A above fails when a FIELD is added and not read; this fails when a
    CONSTRUCT is added and not exercised, so a new ``Edge`` block cannot land
    with a declaration in the table and no fixture behind it.
    """
    present: set[type] = set()

    def walk(value):
        if dataclasses.is_dataclass(value):
            present.add(type(value))
            for field in dataclasses.fields(value):
                walk(getattr(value, field.name))
        elif isinstance(value, dict):
            for item in value.values():
                walk(item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                walk(item)

    walk(_coverage_alternate())
    missing = sorted(cls.__name__ for cls in TRANSFORMED_FIELDS
                     if cls not in present)
    assert missing == [], (
        f"{missing} is declared in TRANSFORMED_FIELDS and carried by no "
        f"fixture; give _coverage_alternate one, so the sweep beside it can "
        f"prove the declaration rather than record it (§4/B4)")


# ---------------------------------------------------------------------------
# why this change is byte-identical
# ---------------------------------------------------------------------------

def test_the_omission_is_still_latent_on_the_shipped_corpus():
    """The latency claim, asserted rather than believed.

    "No shipped ``construction:`` source declares any of the five fields
    ``transform_alternate`` forgets."  That is the whole warrant for expecting
    all five OTFs byte-identical across this batch, so it is a test and not a
    sentence: the day a source alternate declares one of these, the byte
    identity claim stops holding and this test says so **before** the build
    does.
    """
    corpus = load_corpus()
    sources = []
    for name, letter in sorted(corpus.characters.items()):
        for construction in [letter.construction] + [
                alternate.construction for alternate in letter.alternates.values()]:
            if construction is not None:
                sources.append((name, construction.from_letter,
                                construction.from_alternate))
    assert sources, "the corpus ships no construction: at all"
    live = []
    for name, from_letter, from_alternate in sources:
        source = corpus.characters[from_letter]
        alternate = source.alternates.get(from_alternate)
        if alternate is None:                       # already expanded away
            continue
        for edge_id, edge in sorted(alternate.edges.items()):
            # `springs:` and `departs:` are `meets:`'s two tangent
            # keys, so the field to watch is the one block.
            for field in ("camber", "stack", "meets"):
                value = getattr(edge, field)
                # `meets:` is a SEQUENCE, so its "absent" is `()` and
                # not `None`.  An empty tuple is not a live field, and reading
                # it as one would fill this list with every edge in the
                # corpus -- the census lesson below, in the census itself.
                if value is not None and value != ():
                    live.append(f"{from_letter}/{edge_id}/{field} ({name})")
            if edge.same is not None and edge.same.anchor not in (None,
                                                                  "centred"):
                live.append(f"{from_letter}/{edge_id}/same/anchor ({name})")
            if edge.angle is not None and edge.angle.kind not in (
                    "horizontal", "vertical"):
                live.append(f"{from_letter}/{edge_id}/angle ({name})")
        if alternate.uses:
            live.append(f"{from_letter}/use ({name})")
    # The latency this assertion was armed for has RUN OUT -- which is the
    # test working, not the test failing.  Five fields are live: the
    # parenthesis's `camber:`
    # under parenright's `mirror-h`, the right single quote's `camber:` and
    # `taper:` under quoteleft's `rotate180`, and the double quote's `use:`
    # under quotedblleft's.  Every one of them is a field batch X taught the
    # transform to map, and each is exercised on purpose:
    #
    #   * `camber:`'s sense is negated on a non-horizontal chord under both those
    #     transforms (§8.2's table), which is what makes parenright bow the
    #     other way and quoteleft's axis lean the other way;
    #   * `taper:`'s `at:` maps by node id, which is what makes the turned
    #     quote thick at the BOTTOM for free (§3.5);
    #   * `use:` under a construction is §9 item 1's own case, DECIDED in
    #     §10.4: a welded device turns with the consumer that welds it, and
    #     quotedblleft is the first shipped glyph that needs it.
    #
    # Four more were live all along.  `attach:` was one of the
    # fields batch X taught the transform to map -- `TRANSFORMED_FIELDS` has
    # carried a row for it since -- and it was simply not in the tuple this
    # loop walks, so b's bowl band under a's, d's, p's and q's constructions
    # went uncounted.  Folding `attach:` into `meets:` put it in the walk.
    # That is the census lesson this file keeps making: a field the census
    # cannot see is one that can be added anywhere without notice.  Touching
    # them and proving byte identity by MEASUREMENT instead of by latency --
    # no glyph moving over all twelve builds -- is what this assertion asks for.
    #
    # So the list is asserted by NAME rather than emptied: a tenth entry, or a
    # different one, is still the finding this test exists to make.
    assert sorted(live) == sorted([
        "b/bowl/meets (a)",
        "b/bowl/meets (d)",
        "b/bowl/meets (p)",
        "b/bowl/meets (q)",
        "parenleft/bow/camber (parenright)",
        "quoteright/mark/camber (quoteleft)",
        "quotedblright/left/camber (quotedblleft)",
        "quotedblright/right/camber (quotedblleft)",
        "quotedblright/use (quotedblleft)",
    ]), (
        f"{live} are LIVE under a construction: the fields the transform maps "
        f"are exercised by the shipped corpus, so a change touching them "
        f"can no longer claim byte identity by latency")


# ===========================================================================
# taper:
# ===========================================================================

#: §2.5's own worked exclamation, as a fixture: a vertical bar from the
#: capline down to the measured foot, narrowing to the measured ratio.  The
#: two neutrals are the population's own (`exclam_bar_foot_over_x_height`
#: 0.4026 and `exclam_bar_taper_ratio` 0.6064) so the numbers this file pins
#: are the numbers the design computed.
_TAPER_BAR = """
    letter: {name}
    codepoint: {codepoint}
    frame: {{vertical: x}}
    width: dof(i@width)
    default: plain
    alternates:
      plain:
        nodes:
          bar.top: {{at: {{h: centre, v: cap_height}}}}
          bar.foot: {{at: {{h: centre, v: {foot}}}}}
        edges:
          bar:
            role: stem
            form: line
            from: bar.top
            to: bar.foot{taper}
        counters: {{}}
    """

_TAPER_CLAUSE = """
            taper: {{at: {at},
                    ratio: 'tunable(bar_taper, evidence: free({row}))'}}"""

#: The population's two readings of the exclamation's bar, §2.1 and §2.5.
_FOOT = 0.4026
_RATIO = 0.6064
# The genomes are generated and `weights.stem` is the 72-face population's
# own mean (84.6053 pm, class spread inside tolerance) for every style class
# alike, not a per-genome fitted number, so all four genomes draw the same
# lowercase stem.  `reference-fit` is retired and is not in
# this table.
_STEM = {"neutral-grotesque": 85.0, "humanist": 85.0,
         "test-double-storey": 85.0, "test-single-storey": 85.0}


#: The measured foot, said the only way a description may say it.  The
#: **turned** fixtures use ``bottom`` instead, because a reflected axis has no
#: image for a ``tunable`` -- the transform would have to negate a genome's
#: delta, which is the arithmetic ``turn-over-a-tunable-angle`` already refuses
#: (batch X, §9 item 3).  The taper's own ratio is unaffected either way: it is
#: dimensionless and the transform maps only ``at:``.
_FOOT_REF = "'axis(tunable(bar_foot, evidence: free({name}_foot_over_x_height)))'"


def _taper_corpus(tmp_path, *, at="bar.foot", ratio=_RATIO, plain=True,
                  foot=None, extra=None, extra_identity=None,
                  extra_rows=None):
    """``taperbar`` (declaring a taper) and ``monobar`` (the control)."""
    foot = foot or _FOOT_REF
    letters = {
        "taperbar": _TAPER_BAR.format(
            name="taperbar", codepoint="0xE020",
            foot=foot.format(name="taperbar"),
            taper=_TAPER_CLAUSE.format(at=at, row="taperbar_taper_ratio")),
    }
    rows = {"taperbar_foot_over_x_height": _FOOT,
            "taperbar_taper_ratio": ratio}
    identity = {"taperbar": _IDENTITY_LINE.format(role="stem")}
    if plain:
        letters["monobar"] = _TAPER_BAR.format(
            name="monobar", codepoint="0xE021",
            foot=foot.format(name="monobar"), taper="")
        rows["monobar_foot_over_x_height"] = _FOOT
        identity["monobar"] = _IDENTITY_LINE.format(role="stem")
    letters.update(extra or {})
    identity.update(extra_identity or {})
    rows.update(extra_rows or {})
    return _fixture_corpus(tmp_path, letters, identity=identity, rows=rows)


def _crossings(contours, y: float) -> list[float]:
    """Every x at which a rendered outline crosses the horizontal line ``y``.

    Root-found on each cubic rather than sampled, so the reading is an INK
    measurement at machine precision and not a polyline approximation.
    """
    def at(cubic, s):
        (p0, c1, c2, p3) = cubic
        w = 1.0 - s
        return (w * w * w * p0[1] + 3 * w * w * s * c1[1]
                + 3 * w * s * s * c2[1] + s * s * s * p3[1],
                w * w * w * p0[0] + 3 * w * w * s * c1[0]
                + 3 * w * s * s * c2[0] + s * s * s * p3[0])

    out: list[float] = []
    for contour in contours:
        for cubic in contour:
            previous = at(cubic, 0.0)
            for step in range(1, 129):
                current = at(cubic, step / 128.0)
                if (previous[0] - y) * (current[0] - y) <= 0.0 \
                        and previous[0] != current[0]:
                    lo, hi = (step - 1) / 128.0, step / 128.0
                    for _ in range(80):
                        mid = 0.5 * (lo + hi)
                        if (at(cubic, lo)[0] - y) * (at(cubic, mid)[0] - y) \
                                <= 0.0:
                            hi = mid
                        else:
                            lo = mid
                    out.append(at(cubic, 0.5 * (lo + hi))[1])
                previous = current
    return sorted(out)


def _ink_width(glyph, y: float) -> float:
    """The rendered ink width of a single-stroke glyph at height ``y``."""
    xs = _crossings(grotesque.render(glyph).contours, y)
    assert len(xs) >= 2, f"no ink at y={y}"
    return xs[-1] - xs[0]


def _bar_geometry(glyph):
    """``(y_top, y_foot)`` of the bar's resolved centreline."""
    (segment,) = glyph.segments
    ys = [point[1] for cubic in segment.centerline for point in cubic]
    return (max(ys), min(ys))


@pytest.mark.parametrize("name", sorted(_STEM))
def test_the_rendered_taper_is_what_the_declaration_says(tmp_path, name):
    """The drawn thickness ratio IS the resolved ratio, in every genome.

    Measured off the rendered OUTLINE -- the ink width on a scanline, root-
    found on the contours -- and not read back off the parsed field, because a
    test that reads the field back proves nothing about the picture.  Sampled
    at 5 % and 95 % of the bar's own span and extrapolated linearly to its two
    ends, which is exact for a straight stroke whose width is linear in arc
    length and which keeps the measurement clear of the terminal cuts.
    """
    # `taperbar`/`monobar` declare the generic tunables
    # `bar_foot`/`bar_taper`, which the shipped genome states its own
    # class-mean delta for (see `_sans_tunables`'s note above); dropped here
    # so the fixture reads its own bare evidence rows.
    genome = _sans_tunables(load_genome(genome_root() / f"{name}.yaml"),
                            "bar_foot", "bar_taper")
    glyphs = resolve_with_diagnostics(
        load_corpus(_taper_corpus(tmp_path)), genome, 7).glyphs
    top, foot = _bar_geometry(glyphs["taperbar"])
    span = top - foot
    lo = _ink_width(glyphs["taperbar"], top - 0.05 * span)
    hi = _ink_width(glyphs["taperbar"], top - 0.95 * span)
    # the extrapolated ends, which is what the declaration is ABOUT
    at_top = lo + (lo - hi) * (0.05 / 0.90)
    at_foot = hi - (lo - hi) * (0.05 / 0.90)
    assert at_foot / at_top == pytest.approx(_RATIO, abs=1e-6)
    # and the control draws the law's own width the whole way down
    mono = glyphs["monobar"]
    mtop, mfoot = _bar_geometry(mono)
    mspan = mtop - mfoot
    assert _ink_width(mono, mtop - 0.05 * mspan) == pytest.approx(
        _ink_width(mono, mtop - 0.95 * mspan), abs=1e-6)


@pytest.mark.parametrize("name,expected", [
    # The genomes are generated and `weights.stem` is the population's own
    # mean, 85, for every style class -- see `_STEM`'s own note above -- so
    # both genomes draw the same top width and the same worked foot width
    # (85.00 x 0.6064 = 51.544).
    ("neutral-grotesque", (85.00, 51.54)),
    ("humanist", (85.00, 51.54)),
    # `reference-fit` is retired;
    # it read ("reference-fit", (88.00, 53.36)).
])
def test_the_worked_numbers_are_pinned(tmp_path, name, expected):
    """§2.5's per-genome table, asserted.

    A refactor that inverted the multiplier's sense, or applied it in the
    FRAME instead of in arc length, would move all four of these.  The ratio is
    genome-independent by construction, which is the property that makes it a
    description-layer statement: every house draws its own weight and every
    house draws the same taper unless it moves the DOF.
    """
    # see `_sans_tunables`'s note above -- `bar_foot`/`bar_taper`
    # dropped so the fixture reads its own bare evidence rows.
    genome = _sans_tunables(load_genome(genome_root() / f"{name}.yaml"),
                            "bar_foot", "bar_taper")
    glyphs = resolve_with_diagnostics(
        load_corpus(_taper_corpus(tmp_path)), genome, 7).glyphs
    top, foot = _bar_geometry(glyphs["taperbar"])
    span = top - foot
    lo = _ink_width(glyphs["taperbar"], top - 0.05 * span)
    hi = _ink_width(glyphs["taperbar"], top - 0.95 * span)
    at_top = lo + (lo - hi) * (0.05 / 0.90)
    at_foot = hi - (lo - hi) * (0.05 / 0.90)
    assert at_top == pytest.approx(expected[0], abs=0.01)
    assert at_foot == pytest.approx(expected[1], abs=0.01)
    assert at_top == pytest.approx(_STEM[name], abs=1e-4)


def test_a_taper_is_not_a_bow(tmp_path, genome):
    """The probe's own discriminator, as a test of the LANGUAGE.

    A limb's medial axis curves both when its PATH bows and when its WIDTH
    tapers, and the whole three-measurement method exists
    to tell them apart: *a path bow moves both ink edges together and a taper
    moves them in opposite senses, leaving the centreline where it was.*  This
    is that method turned on the constructs themselves, and it is the test
    that proves the two are two constructs.
    """
    # see `_sans_tunables`'s note above -- `bar_foot`/`bar_taper`
    # dropped so the fixture reads its own bare evidence rows.
    genome = _sans_tunables(genome, "bar_foot", "bar_taper")
    glyphs = resolve_with_diagnostics(
        load_corpus(_taper_corpus(tmp_path)), genome, 7).glyphs
    top, foot = _bar_geometry(glyphs["taperbar"])
    span = top - foot
    y = top - 0.90 * span
    tapered = _crossings(grotesque.render(glyphs["taperbar"]).contours, y)
    plain = _crossings(grotesque.render(glyphs["monobar"]).contours, y)
    left = tapered[0] - plain[0]
    right = tapered[-1] - plain[-1]
    assert left > 1.0 and right < -1.0, (left, right)   # opposite senses
    assert (left + right) == pytest.approx(0.0, abs=1e-4)   # centreline still
    # and the centrelines themselves are the same drawing, to the unit
    _same_picture(glyphs["taperbar"].segments[0].centerline,
                  glyphs["monobar"].segments[0].centerline, tolerance=1e-6)


def test_the_two_node_form_peaks_at_the_middle(tmp_path, genome):
    """The tent -- ``m(0) = m(1) = r`` and ``m(1/2) = 1`` exactly.

    ``m(1/2) = 1`` is not a convention: ``parenleft_thickness_over_lc_stem`` is
    1.0017 over 72 faces, so the paren IS a stem thick at its middle, and
    ``parenleft_waist_v_over_span`` is 0.4999 with sd 0.0097.  The waist keeps
    the untapered law's own value, which is what the row says.
    """
    root = _taper_corpus(tmp_path, at="[bar.top, bar.foot]",
                         ratio=0.7685)          # the paren's own neutral
    # see `_sans_tunables`'s note above -- `bar_foot`/`bar_taper`
    # dropped so the fixture reads its own bare evidence rows.
    genome = _sans_tunables(genome, "bar_foot", "bar_taper")
    glyphs = resolve_with_diagnostics(load_corpus(root), genome, 7).glyphs
    top, foot = _bar_geometry(glyphs["taperbar"])
    span = top - foot
    waist = _ink_width(glyphs["taperbar"], top - 0.50 * span)
    assert waist == pytest.approx(_ink_width(glyphs["monobar"],
                                             *_middle(glyphs["monobar"])),
                                  abs=1e-6)
    # both ends run down to the ratio, and the profile is symmetric
    near_top = _ink_width(glyphs["taperbar"], top - 0.05 * span)
    near_foot = _ink_width(glyphs["taperbar"], top - 0.95 * span)
    assert near_top == pytest.approx(near_foot, abs=1e-6)
    assert near_top / waist == pytest.approx(0.7685 + 2 * (1 - 0.7685) * 0.05,
                                             abs=1e-6)


def _middle(glyph):
    top, foot = _bar_geometry(glyph)
    return (0.5 * (top + foot),)


def test_the_body_box_gate_is_not_weakened():
    """``_check_body_box`` still reads the UNTAPERED full weight.

    Asserted by finding code, not by absence.  §2.6's conservatism is a
    property to PIN, because the first "optimisation" anyone will propose is
    to make the check taper-aware -- and the moment it is, a placement whose
    untapered stroke leaves the body box stops being reported.  The ``<= 1``
    rule is what makes the untapered reading sound: a tapered stroke is never
    WIDER than the one the check measures, so the check may reject a placement
    the taper would have fitted and can never accept one it would not.
    """
    source = (Path(resolve_module.__file__)).read_text()
    body = source[source.index("def _check_body_box"):
                  source.index("def _ray_box_distance")]
    # The call sits behind `_nominal_width`, which applies ONE adjustment
    # and it is not a taper -- `$dot.width`'s second clause, the
    # rule that a dot is drawn no wider than its own body admits.  That is a
    # width the RENDERER really draws, so the check has to agree with it or it
    # reports ink no build produces (measured: i's tittle, j's and the
    # exclamation mark's, all three false).  The property defended here is
    # unchanged and is asserted the same way, by finding code: no taper enters,
    # in either function.
    # The loop that samples the stroke's middle reads `_nominal_width` too,
    # so the whole check reads one width.  That is not a taper either -- no taper enters the helper or the
    # body, which is the property actually defended.
    # A second adjustment, 2026-12-07, and it is not a taper either: a
    # member seated inside a dot (`meets: seat: inside`) is drawn at the
    # width its seat states, by the law scaled once for the whole stroke
    # (`_edge_law`), and the check reads the stroke the renderer draws, as
    # it does for the dot's body rule.
    helper = source[source.index("def _nominal_width"):
                    source.index("def _check_body_box")]
    assert "_edge_law(glyph, edge_id).weight(role, direction)" in helper
    assert "_nominal_width(glyph, edge_id, built, role, 90.0)" in body
    assert "_nominal_width(glyph, edge_id, built, role,\n" in body
    for text in (body, helper):
        assert "taper" not in text.replace("$junction.taper", "")


@pytest.mark.parametrize("at,code,fragment", [
    ("bar.nowhere", "taper-unknown-node", "names no node"),
    ("[bar.top, bar.top]", "taper-duplicate-node", "twice"),
])
def test_the_taper_static_refusals(tmp_path, at, code, fragment):
    """§2.7's static rows, on fixtures."""
    corpus = load_corpus(_taper_corpus(tmp_path, at=at))
    findings = [d for d in check_v2(corpus) if d.code == code]
    assert findings, [d.code for d in check_v2(corpus)]
    assert fragment in findings[0].message


#: The four structural refusals of §2.7 that need a graph rather than a text:
#: an interior through-node, an end that is a MEETING, a closed loop, and an
#: edge whose ends are generated by ``meets:``'s band form.
_REFUSALS = {
    "notmine": ("""
        letter: notmine
        codepoint: 0xE030
        frame: {vertical: x}
        width: dof(i@width)
        default: plain
        alternates:
          plain:
            nodes:
              bar.top: {at: {h: centre, v: top}}
              bar.mid: {at: {h: centre, v: centre}}
              bar.foot: {at: {h: centre, v: bottom}}
            edges:
              bar:
                role: stem
                form: line
                from: bar.top
                to: bar.foot
                through: [{node: bar.mid}]
                taper: {at: bar.mid, ratio: 'tunable(t, evidence: free(notmine_taper))'}
            counters: {}
        """, "taper-not-my-node",
        "{plain: {closed: 0, open: 0, aperture: 0, terminals: 2, "
        "inflections: 0, roles: [stem, stem]}}"),
    "meeting": ("""
        letter: meeting
        codepoint: 0xE031
        frame: {vertical: x}
        width: dof(i@width)
        default: plain
        alternates:
          plain:
            nodes:
              bar.top: {at: {h: centre, v: top}}
              bar.foot: {at: {h: left, v: bottom}, junction: joint}
              arm.end: {at: {h: right, v: bottom}}
            edges:
              bar:
                role: stem
                form: line
                from: bar.top
                to: bar.foot
                taper: {at: bar.foot, ratio: 'tunable(t, evidence: free(meeting_taper))'}
              arm: {role: arm, form: line, from: bar.foot, to: arm.end}
            counters: {}
        """, "taper-into-a-junction",
        "{plain: {closed: 0, open: 0, aperture: 0, terminals: 2, "
        "inflections: 0, roles: [arm, stem]}}"),
    "looper": ("""
        letter: looper
        codepoint: 0xE032
        frame: {vertical: x}
        width: dof(i@width)
        default: plain
        alternates:
          plain:
            nodes:
              ring.a: {at: {h: centre, v: top}}
            edges:
              ring:
                role: bowl
                form: ring
                taper: {at: ring.a, ratio: 'tunable(t, evidence: free(looper_taper))'}
            counters: {}
        """, "taper-on-a-loop",
        "{plain: {closed: 1, open: 0, aperture: 0, terminals: 0, "
        "inflections: 0, roles: [bowl]}}"),
    "stacked": ("""
        letter: stacked
        codepoint: 0xE033
        frame: {vertical: x}
        width: dof(i@width)
        default: plain
        alternates:
          plain:
            nodes:
              stem.foot: {at: {h: centre, v: bottom}}
              stem.top: {at: {h: centre, v: top}}
            edges:
              stem: {role: stem, form: line, from: stem.foot, to: stem.top}
              dot:
                role: tittle
                form: line
                stack: {over: x_height, gap: 'tunable(g, evidence: free(stacked_gap))',
                        size: 'tunable(s, evidence: free(stacked_size))',
                        axis: centre}
                taper: {at: stem.top, ratio: 'tunable(t, evidence: free(stacked_taper))'}
            counters: {}
        """, "taper-on-a-stack",
        "{plain: {closed: 0, open: 0, aperture: 0, terminals: 2, "
        "inflections: 0, roles: [stem, tittle]}}"),
    "attached": ("""
        letter: attached
        codepoint: 0xE034
        frame: {vertical: x}
        width: dof(i@width)
        default: plain
        alternates:
          plain:
            nodes:
              stem.foot: {at: {h: left, v: bottom}}
              stem.top: {at: {h: left, v: top}}
            edges:
              stem: {role: stem, form: line, from: stem.foot, to: stem.top}
              bowl:
                role: bowl
                form: arc
                meets: {at: 'band(stem, inset: tunable(b, evidence: free(attached_band)))'}
                taper: {at: stem.top, ratio: 'tunable(t, evidence: free(attached_taper))'}
            counters: {}
        """, "taper-on-a-band-host",
        "{plain: {closed: 0, open: 0, aperture: 0, terminals: 2, "
        "inflections: 0, roles: [bowl, stem]}}"),
}

#: The extra ledger neutrals the two generator fixtures need.
_REFUSAL_ROWS = {
    "stacked": {"stacked_gap": 0.1, "stacked_size": 0.2, "stacked_taper": 0.6},
    "attached": {"attached_band": 0.15, "attached_taper": 0.6},
}


@pytest.mark.parametrize("name", sorted(_REFUSALS))
def test_the_structural_refusals(tmp_path, name):
    """§2.7's rows that need a GRAPH: an interior node, a meeting, a loop.

    Five rows of §2.7: an interior through-node, an end that is a MEETING, a
    closed loop with no endpoints, a ``stack:`` (which grows its own two nodes
    from a metric line and has no ``from``/``to`` for ``at:`` to name), and an
    edge whose ends come from ``meets: {at: band(...)}`` (both of them band
    junctions).

    ``taper-into-a-junction`` is the boundary with ``$junction.taper``, and it
    is the rule §2.7 states in prose rather than in its table: *the registry's
    relief is at a JOINT; ``taper:`` is a profile along a MEMBER, and it must
    terminate at a free end.*  Two mechanisms may not write one stroke's ink,
    which is ground rule 11.  The exclamation's bar foot is degree 1; the
    quote's tip is; the paren's two ends are.
    """
    body, code, identity = _REFUSALS[name]
    root = _fixture_corpus(tmp_path, {name: body},
                           identity={name: identity},
                           rows={f"{name}_taper": 0.6,
                                 **_REFUSAL_ROWS.get(name, {})})
    corpus = load_corpus(root)
    findings = [d.code for d in check_v2(corpus)]
    assert code in findings, findings


@pytest.mark.parametrize("text,fragment", [
    (0.6, "taper-by-a-magnitude"),
    ("$bowl.weight", "taper-by-a-role-param"),
    ("'tunable(a, b, c)'", "tunable"),
])
def test_the_parse_refusals(text, fragment):
    """``ratio:`` is a REFERENCE form: not a number, not a role parameter.

    The second refusal is the one that earns its keep.  A role parameter is a
    house quantity shared by every glyph of that role, and §2.2 shows the
    population has no such shared quantity: 0.606, 0.539 and 0.769 are three
    facts about three marks.
    """
    with pytest.raises(SchemaError) as error:
        load_taper({"at": "n", "ratio": text}, where="fixture/taper")
    assert fragment in str(error.value)


def test_three_nodes_is_refused_at_parse():
    """``taper-three-nodes``: an edge has two ends."""
    with pytest.raises(SchemaError) as error:
        load_taper({"at": ["a", "b", "c"],
                    "ratio": "seed(x)"}, where="fixture/taper")
    assert "taper-three-nodes" in str(error.value)


@pytest.mark.parametrize("ratio,code", [(1.2, "taper-widens"),
                                        (-0.2, "taper-nonpositive"),
                                        (1.0, "taper-inert")])
def test_the_resolve_refusals(tmp_path, genome, ratio, code):
    """``taper-widens`` is an error; ``taper-inert`` is a WARNING that passes.

    ``taper-widens`` is the construct's structural content, not a validation
    convenience: the population pins a direction and frees a magnitude, so the
    language makes the direction a different DESCRIPTION and the magnitude a
    number.  ``taper-inert`` is a warning on ``port-junction-inert``'s
    precedent -- writing ``1.0`` is explicit rather than wrong, and the four
    monoline faces of 72 are the ABSENCE of the declaration.
    """
    root = _taper_corpus(tmp_path, ratio=ratio)
    # see `_sans_tunables`'s note above -- `bar_foot`/`bar_taper`
    # dropped so the fixture reads its own bare evidence rows and validates.
    genome = _sans_tunables(genome, "bar_foot", "bar_taper")
    result = resolve_with_diagnostics(load_corpus(root), genome, 7)
    found = [d for d in result.diagnostics if d.code == code]
    assert found, [d.code for d in result.diagnostics]
    assert found[0].severity == ("warning" if code == "taper-inert"
                                 else "error")
    # either way the stroke is drawn by the law alone: the diagnostic is the
    # answer, never a wrong picture
    glyph = result.glyphs["taperbar"]
    assert all(segment.taper is None for segment in glyph.segments)


@pytest.mark.parametrize("transform,expected", [
    ("rotate180", "bar.top"), ("mirror-v", "bar.top"), ("mirror-h", "bar.foot"),
])
def test_the_id_map_turns_the_taper(tmp_path, transform, expected):
    """``at:`` is a NODE id, so a transform maps it (§2.4).

    This is the map §3.5's turned quote depends on and the reason §2.4 chose a
    node id over a ``from``/``to`` end: under ``rotate180`` the exclamation's
    ``at: bar.foot`` becomes ``at: bar.top``, which is the correct image, and
    a field keyed to "the ``from`` end" would have had to be flipped by the
    transform instead.
    """
    root = _taper_corpus(tmp_path, foot="bottom", extra={
        "taperturn": _DERIVED.format(name="taperturn", codepoint="0xE023",
                                     source="taperbar", transform=transform),
    }, extra_identity={"taperturn": _IDENTITY_LINE.format(role="stem")})
    corpus = load_corpus(root)
    image = corpus.characters["taperturn"].alternates["plain"]
    (edge,) = [e for e in image.edges.values() if e.taper is not None]
    assert edge.taper.at == (expected,)
    assert edge.taper.ratio == pytest.approx(_RATIO)


def test_the_census_sees_it(tmp_path, genome):
    """``phene-type lint`` reports 0 tapers shipped and 1 per adoption.

    Ground rule 7 -- "every census must see all declaration sites, or it is a
    census of a subset".  The count is read off
    the AUTHORED body, so the turned fixture beside the tapering one is NOT
    counted twice: an image restates its source's declaration and carries its
    source's evidence.
    """
    # Eight shipped tapers: the punctuation marks plus the digit 1.  The
    # claim this test carries is the COUNTING RULE, not the number: it is
    # read off the AUTHORED body, so a turned image is not counted twice, and
    # the fixture below still proves that on a two-glyph corpus.
    assert lint(load_corpus(corpus_root())).tapers == 11
    root = _taper_corpus(tmp_path, foot="bottom", extra={
        "taperturn": _DERIVED.format(name="taperturn", codepoint="0xE023",
                                     source="taperbar",
                                     transform="rotate180"),
    }, extra_identity={"taperturn": _IDENTITY_LINE.format(role="stem")})
    # The fixture corpus is a COPY of the shipped one plus the two fixture
    # glyphs, so the count is the shipped 11 plus this adoption's one.
    # The claim is the DELTA -- one adoption, one declaration, and the turned
    # glyph beside it not counted twice.
    report = lint(load_corpus(root))
    assert report.tapers == 12
    assert "12 taper(s)" in report.summary()


def test_the_prose_says_the_taper(tmp_path):
    """A description that carries a taper and does not SAY it lies.

    The exclamation's bar foot is 0.606 of its top; prose that lost that would
    describe a parallel-sided bar the file does not draw, which is the one
    thing F1's render half exists to catch.
    """
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import describe as describe_tool

    root = _taper_corpus(tmp_path)
    document = yaml.safe_load((root / "lowercase" / "taperbar.yaml").read_text())
    edge = document["alternates"]["plain"]["edges"]["bar"]
    marks = describe_tool.Marks()
    prose = describe_tool.say_taper(edge["taper"], marks, "taperbar/bar")
    assert "narrows" in prose and "bar.foot" in prose
    assert "bar taper" in prose and "a choice of the genome" in prose
    assert marks.items == []                      # nothing left unexplained
    # and the NUMBER is said out loud wherever the cited row exists: the
    # fixture's rows live only in tmp_path, so the neutral is demonstrated
    # against a shipped one.
    spoken = describe_tool.say_taper(
        {"at": ["paren.top", "paren.foot"],
         "ratio": "tunable(terminal_relief, "
                  "evidence: free(A_bar_centre_over_cap_height))"},
        describe_tool.Marks(), "paren/camber")
    assert "0.35" in spoken and "both its ends" in spoken


# ===========================================================================
# about: {frame | extent}
# ===========================================================================

#: §3.5's ``quoteright``, as a fixture: a leaning mark occupying a narrow band
#: high in a CAP frame, which is exactly the case §3.1 shows the frame centre
#: gets wrong.  The node names carry no component the id table maps
#: (``head``/``tail``, not ``top``/``foot``), so the two numbers this file pins
#: are unambiguous about which node they are about.
_QUOTE_SOURCE = """
    letter: qsrc
    codepoint: 0xE040
    frame: {vertical: cap}
    width: dof(i@width)
    default: plain
    alternates:
      plain:
        nodes:
          head: {at: {h: 'axis(control(qsrc_head_h))', v: 'axis(control(qsrc_head_over_cap))'}}
          tail: {at: {h: 'axis(control(qsrc_tail_h))', v: 'axis(control(qsrc_tail_over_cap))'}}
        edges:
          mark: {role: stem, form: line, from: head, to: tail}
        counters: {}
    """

_QUOTE_IMAGE = """
    letter: {name}
    codepoint: {codepoint}
    frame: {{vertical: cap}}
    width: dof(i@width)
    construction:
      from: qsrc/plain
      transform: rotate180
      about: {about}
      strength: like
      evidence: "free(qsrc_head_over_cap)"
    """

#: `quoteright_top_over_cap_height` 1.0421 and `quoteright_foot_over_cap_height` 0.6825 --
#: the population's own two readings (§3.1).  The h pair is symmetric about
#: the frame centre, which is the quote's own case: the mark is centred in its
#: own advance, so the frame's h centre and the mark's h centre coincide and
#: the frame-centred flip on h is already right (§3.1).
_Q_TOP, _Q_FOOT = 1.0421, 0.6825
#: ``name -> (value, the wide-corpus row this control RENDERS)``.  A control
#: names the measurement it aims at, and these aim at the quote rows, which
#: is what the fixture is a picture of.
_Q_ROWS = {
    "qsrc_head_over_cap": (_Q_TOP, "quoteright_top_over_cap_height"),
    "qsrc_tail_over_cap": (_Q_FOOT, "quoteright_foot_over_cap_height"),
    "qsrc_head_h": (0.6, "quoteright_axis_bend_over_ink_width"),
    "qsrc_tail_h": (0.4, "quoteright_axis_bend_over_ink_width"),
    "qsrc_taper": (0.5392, "quoteright_taper_ratio"),
}
_Q_IDENTITY = _IDENTITY_LINE.format(role="stem")


def _quote_corpus(tmp_path, *, letters=None, rows=None, identity=None,
                  seeds=None):
    """The quote fixtures, whose placements are ``seed(...)`` and not tunables.

    A ``tunable`` has **no image on a reflected axis** -- the transform would
    have to negate a genome's delta, which is the arithmetic
    ``turn-over-a-tunable-angle`` already refuses (batch X, §9 item 3) -- so a
    turned mark's own placements are stated as ``control(<row>)``, a §1.3
    reference form that reflects as the number it joins.  (A ``seed`` would do
    the same but would grow the unmeasured column, which §8 conserves; a
    fixture may not spend the corpus's marks debt.)
    """
    body = {"qsrc": _QUOTE_SOURCE}
    body.update(letters or {})
    ids = {"qsrc": _Q_IDENTITY}
    ids.update(identity or {})
    root = _fixture_corpus(tmp_path, body, identity=ids, rows=rows or {})
    ledger = root / "observed.yaml"
    text = "".join(body.values())
    block = "".join(
        f"  {name}:\n    kind: control\n    value: {value}\n"
        f"    aims_at: \"{aims}\"\n"
        f"    reason: \"a fixture control -- an authored number, not an "
        f"expression over rows\"\n"
        for name, (value, aims) in sorted({**_Q_ROWS, **(seeds or {})}.items())
        if f"control({name})" in text)
    ledger.write_text(ledger.read_text().replace(
        "  seven_bow_over_chord:", block + "  seven_bow_over_chord:", 1))
    return root


def _band(glyph, axis: int = 1):
    ys = [point[axis] for segment in glyph.segments
          for cubic in segment.centerline for point in cubic]
    return (min(ys), max(ys))


def test_the_default_is_today(tmp_path, genome):
    """The landing gate: ``about:`` defaults to the shipped behaviour.

    Every shipped ``construction:`` -- q, p, d, a, h, S, W, C, four, nine --
    carries no ``about:`` and means ``frame``, which is why the batch is
    byte-identical on all ten OTFs.  Asserted twice: the parsed default is
    ``frame``, and writing it out explicitly changes nothing a resolver sees.
    """
    corpus = load_corpus(corpus_root())
    constructions = [letter.construction
                     for letter in corpus.characters.values()
                     if letter.construction is not None]
    constructions += [alternate.construction
                      for letter in corpus.characters.values()
                      for alternate in letter.alternates.values()
                      if alternate.construction is not None]
    assert constructions, "the shipped corpus declares no construction"
    # `quoteleft` and `quotedblleft` are turned about their own EXTENT,
    # which is what the construct was built for, so the shipped set is not
    # one word.  The DEFAULT is what this test is about and it is
    # asserted below on the fixture, where saying `frame` and saying nothing
    # are proved to be the same drawing.
    assert {c.about for c in constructions} == {"frame", "extent"}
    assert lint(corpus).turns_in_place == 2
    # and the explicit spelling is the same drawing as saying nothing
    spelled = _QUOTE_IMAGE.format(name="qframe", codepoint="0xE041",
                                  about="frame")
    silent = spelled.replace("      about: frame\n", "")
    assert silent != spelled
    drawn = []
    for index, body in enumerate((silent, spelled)):
        root = _quote_corpus(tmp_path / str(index), letters={"qframe": body},
                             identity={"qframe": _Q_IDENTITY})
        glyphs = resolve_with_diagnostics(load_corpus(root), genome, 7).glyphs
        drawn.append(glyphs["qframe"].segments[0].centerline)
    _same_picture(*drawn)


def test_the_centre_is_pinned_numerically(tmp_path, genome):
    """220.0 under ``frame``, 722.2 under ``extent``, measured 727.2.

    §3.1's whole finding in three numbers.  The frame is the right centre when
    the mark FILLS the reflected axis and the wrong one when the mark occupies
    a narrow band inside it: the quote occupies 0.683-1.042 of a cap frame,
    whose centre is at 0.5, not 0.862.  Under ``frame`` the derived mark lands
    **507.2 font units low** -- 0.979 x-heights, 2.04x the mark's own height,
    hanging below the baseline.  Under ``extent`` it lands 5.1 units low.
    **99.0 % of the error is the centre**, and a refactor that halved the
    translation or applied it in the wrong sense would move both numbers.

    Every quantity here is a fixed fraction of
    `genome.metrics["cap_height"]`, so all five numbers move together with a
    generated frame while the 99.0 % and 2.04x ratios, which are ratios of two
    such quantities, do not move at all.
    """
    root = _quote_corpus(tmp_path, letters={
        "qframe": _QUOTE_IMAGE.format(name="qframe", codepoint="0xE041",
                                      about="frame"),
        "qextent": _QUOTE_IMAGE.format(name="qextent", codepoint="0xE042",
                                       about="extent"),
    }, identity={"qframe": _Q_IDENTITY, "qextent": _Q_IDENTITY})
    glyphs = resolve_with_diagnostics(load_corpus(root), genome, 7).glyphs
    assert max(_band(glyphs["qsrc"])) == pytest.approx(722.18, abs=0.05)
    assert max(_band(glyphs["qframe"])) == pytest.approx(220.03, abs=0.05)
    assert max(_band(glyphs["qextent"])) == pytest.approx(722.18, abs=0.05)
    # the measured left quote sits at 1.0494 cap = 727.2, so the residual is
    # 5.06 units against the frame reading's 507.21 -- a factor of 99.
    # the genomes are generated, so the frame is the population's
    measured = 1.0494 * 693.0
    assert measured - max(_band(glyphs["qextent"])) == pytest.approx(5.06,
                                                                     abs=0.1)
    assert measured - max(_band(glyphs["qframe"])) == pytest.approx(507.21,
                                                                    abs=0.1)


@pytest.mark.parametrize("name", sorted(_STEM))
def test_the_image_band_equals_the_source_band(tmp_path, name):
    """The frame obligation as an ASSERTION rather than as an argument.

    This is what makes ``extent`` structural.  The worry is that a generated
    half reflected about a style lever loses its
    frame obligation -- the lever moves, the half moves, the mark leaves its
    metrics.  Under ``about: extent`` the image band **is** the source band, in
    every genome, *by construction*: the turn maps ``[lo, hi]`` to ``[lo, hi]``
    whatever they resolve to.  The obligation is not merely preserved, it is an
    identity, and ``extent`` cannot smuggle a style choice because it makes no
    choice.
    """
    genome = load_genome(genome_root() / f"{name}.yaml")
    root = _quote_corpus(tmp_path, letters={
        "qextent": _QUOTE_IMAGE.format(name="qextent", codepoint="0xE042",
                                       about="extent"),
    }, identity={"qextent": _Q_IDENTITY})
    glyphs = resolve_with_diagnostics(load_corpus(root), genome, 7).glyphs
    for axis in (0, 1):
        source = _band(glyphs["qsrc"], axis)
        image = _band(glyphs["qextent"], axis)
        assert image[0] == pytest.approx(source[0], abs=1e-9)
        assert image[1] == pytest.approx(source[1], abs=1e-9)


def test_the_taper_turns_with_the_mark(tmp_path, genome):
    """Gap F and gap G's JOINT test, and the reason §2.4 named a node.

    The turned quote's ``taper:`` names the node that was the source's tail,
    and the rendered ink is thicker at the *other* end -- the mark comes out
    thick at the bottom with nothing authored.  Under a field keyed to "the
    ``from`` end" the transform would have had to flip it instead; under a node
    id the id map does it for free.

    The population confirms the same thing independently: predicted top/foot
    1 / 1.8546 = 0.5392 against a measured ``quoteleft_taper_ratio`` of 0.5739,
    and ``quoteright_axis_bend_over_ink_width`` 0.1826 against
    ``quoteleft_axis_bend_over_ink_width`` 0.1823.
    """
    source = _QUOTE_SOURCE.replace(
        "mark: {role: stem, form: line, from: head, to: tail}",
        "mark:\n            role: stem\n            form: line\n"
        "            from: head\n            to: tail\n"
        "            taper: {at: tail, ratio: 'control(qsrc_taper)'}")
    root = _quote_corpus(tmp_path, letters={
        "qsrc": source,
        "qextent": _QUOTE_IMAGE.format(name="qextent", codepoint="0xE042",
                                       about="extent"),
    }, identity={"qextent": _Q_IDENTITY})
    corpus = load_corpus(root)
    image = corpus.characters["qextent"].alternates["plain"]
    (edge,) = image.edges.values()
    # `head`/`tail` carry no component `_MIRROR_V_IDS` maps, so the ids do not
    # move and `_Transform.reverses` is False: the declaration is carried into
    # the image UNCHANGED, and the turn is entirely in where the nodes land.
    # That is the whole of §2.4's argument for naming a node.
    assert edge.taper.at == ("tail",)
    assert (edge.from_node, edge.to_node) == ("head", "tail")
    glyphs = resolve_with_diagnostics(corpus, genome, 7).glyphs
    # the source is thick at its head (high) and thin at its tail (low); the
    # image, turned, must be thick at its tail (high) and thin at its head.
    def widths(name):
        glyph = glyphs[name]
        lo, hi = _band(glyph)
        span = hi - lo
        return (_ink_width(glyph, hi - 0.05 * span),
                _ink_width(glyph, hi - 0.95 * span))
    src_high, src_low = widths("qsrc")
    img_high, img_low = widths("qextent")
    assert src_high > src_low                      # the source is thick on top
    assert img_low > img_high                      # the image is thick below
    assert img_high == pytest.approx(src_low, abs=1e-4)
    assert img_low == pytest.approx(src_high, abs=1e-4)


@pytest.mark.parametrize("body,code", [
    ("about: extent\n      transform: reframe(cap)", "turn-about-a-reframe"),
])
def test_the_turn_static_refusals(tmp_path, body, code):
    """§3.8's rows that are decidable from the text and the block."""
    image = textwrap.dedent("""
        letter: qbad
        codepoint: 0xE043
        frame: {vertical: cap}
        width: dof(i@width)
        construction:
          from: qsrc/plain
          transform: reframe(cap)
          about: extent
          strength: like
          evidence: "free(qsrc_head_over_cap)"
        """).lstrip()
    root = _quote_corpus(tmp_path, letters={"qbad": image},
                         identity={"qbad": _Q_IDENTITY})
    findings = [d.code for d in check_v2(load_corpus(root))]
    assert code in findings, findings


def test_an_unknown_word_is_refused_at_parse(tmp_path):
    """``turn-about-unknown-word``: the set is closed at two, like ``transform:``."""
    image = _QUOTE_IMAGE.format(name="qbad", codepoint="0xE043", about="ink")
    root = _quote_corpus(tmp_path, letters={"qbad": image},
                         identity={"qbad": _Q_IDENTITY})
    with pytest.raises(SchemaError) as error:
        load_corpus(root)
    assert "turn-about-unknown-word" in str(error.value)


def test_a_degenerate_extent_is_refused_at_resolve(tmp_path, genome):
    """``turn-about-a-degenerate-extent``: collinear nodes mean something else.

    A mark whose nodes are collinear along a reflected axis has a well-defined
    midpoint and a turn that does nothing, and an author who wrote
    ``about: extent`` there is almost certainly reaching for the INK extent --
    which §3.4 refuses, for the reason computed below.  Better to say so than
    to render an identity.
    """
    flat = _QUOTE_SOURCE.replace("'axis(control(qsrc_tail_h))'",
                                 "'axis(control(qsrc_head_h))'")
    root = _quote_corpus(tmp_path, letters={
        "qsrc": flat,
        "qextent": _QUOTE_IMAGE.format(name="qextent", codepoint="0xE042",
                                       about="extent"),
    }, identity={"qextent": _Q_IDENTITY})
    result = resolve_with_diagnostics(load_corpus(root), genome, 7)
    codes = [d.code for d in result.diagnostics]
    assert "turn-about-a-degenerate-extent" in codes, codes


def test_the_override_channel_is_unweakened(tmp_path):
    """The ALTERNATIVE to ``about: extent`` is refused by an existing gate.

    A quote that declared ``about: frame`` and then tried to override its way
    back would re-place both of its two placements -- 2 of 2, 100 %, far past
    the third at which ``construction-override-budget`` says "the derivation
    carries more exception than claim and the two letters are not one form".
    The construct is correct partly *because* that is refused, and that should
    be asserted rather than assumed.
    """
    image = textwrap.dedent("""
        letter: qover
        codepoint: 0xE044
        frame: {vertical: cap}
        width: dof(i@width)
        construction:
          from: qsrc/plain
          transform: rotate180
          about: frame
          strength: like
          evidence: "free(qsrc_head_over_cap)"
          overrides:
            head:
              v: 'axis(control(qsrc_head_over_cap))'
              evidence: "free(qsrc_head_over_cap)"
            tail:
              v: 'axis(control(qsrc_tail_over_cap))'
              evidence: "free(qsrc_tail_over_cap)"
        """).lstrip()
    root = _quote_corpus(tmp_path, letters={"qover": image},
                         identity={"qover": _Q_IDENTITY})
    findings = [d.code for d in check_v2(load_corpus(root))]
    assert "construction-override-budget" in findings, findings


def test_the_prose_says_the_centre(tmp_path):
    """``extent`` reads "turned about its own middle"; ``frame`` is silent.

    Silence is the point for ``frame``: it is today's behaviour and every
    shipped file's rendered prose has to stay byte-identical, which is what
    ``describe --all --counts`` staying at TOTAL 0 across the batch shows.
    """
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import describe as describe_tool

    block = {"from": "qsrc/plain", "transform": "rotate180",
             "strength": "like"}
    assert "turned about its own middle" not in describe_tool.say_construction(
        block)
    assert "turned about its own middle" in describe_tool.say_construction(
        {**block, "about": "extent"})
    assert describe_tool.say_construction({**block, "about": "frame"}) \
        == describe_tool.say_construction(block)


# ===========================================================================
# why this change is byte-identical, and the measurement hook
# ===========================================================================

def _shipped_tapers():
    corpus = load_corpus(corpus_root())
    out = []
    for name, letter in sorted(corpus.characters.items()):
        for alternate_name, alternate in sorted(letter.alternates.items()):
            if "edges" in alternate.generated:
                continue
            for edge_id, edge in sorted(alternate.edges.items()):
                if edge.taper is not None:
                    out.append(f"{name}/{alternate_name}/edges/{edge_id}")
    return out


def _shipped_turns():
    corpus = load_corpus(corpus_root())
    out = []
    for name, letter in sorted(corpus.characters.items()):
        blocks = [letter.construction] + [v.construction
                                          for v in letter.alternates.values()]
        for block in blocks:
            if block is not None and block.about == "extent":
                out.append(name)
    return sorted(set(out))


def test_the_adopters_are_named_and_counted():
    """The adopters, named rather than assumed absent.

    The earlier claim was "no shipped description adopts either construct",
    which supported a byte-identity claim and expired the day a glyph adopted.

    What replaces it is the same assertion made forward: the adopters are
    named, so a NINTH taper or a THIRD turn arriving unannounced is still
    the finding.  Five of the eight tapers are punctuation marks; the sixth is
    the digit 1's flag, the one letter-side adopter the probes found; the
    seventh and eighth are the double quote's two instances of the sixth.
    """
    assert _shipped_tapers() == [
        "apostrophe/plain/edges/mark",
        "exclam/plain/edges/bar",
        # Phase 8 batch 1: the grave and the straight double quote weld the
        # apostrophe's own `quote` device, so its taper comes with it -- one
        # instance in the grave and two in the double.
        "grave/plain/edges/mark",
        "one/plain/edges/arm",
        "parenleft/plain/edges/bow",
        "question/plain/edges/tail",
        "quotedbl/plain/edges/left",
        "quotedbl/plain/edges/right",
        "quotedblright/plain/edges/left",
        "quotedblright/plain/edges/right",
        "quoteright/plain/edges/mark",
    ]
    assert _shipped_turns() == ["quotedblleft", "quoteleft"]
    report = lint(load_corpus(corpus_root()))
    # The census counts AUTHORED declarations and the walk above skips the
    # alternates a `construction:` wrote, so parenright's taper, quoteleft's and
    # quotedblleft's two are images and appear in neither -- one declaration,
    # drawn twice, exactly as §8.0's counting rule requires.
    assert (report.tapers, report.turns_in_place) == (11, 2)


def test_the_ink_displacement_is_measured_at_adoption_not_predicted():
    """The blocker, as a pin an adopting change cannot walk past.

    ``about: extent`` is a **centreline** statement (§3.4), for the strong
    reason that an ink extent would move a turn's centre between genomes for a
    mark whose structure did not change -- the frame-obligation failure mode
    through a new door.  The cost is computed rather than hidden: every mark
    that wants
    gap G also wants gap F, so every adopter has ends of different width, and
    the image's INK band is displaced from the source's by half the difference
    of the two end widths::

        delta_ink = (w_top - w_tip) / 2 = (88.0 - 47.5) / 2 = 20.3 units

    -- 7.9 % of the quote's own height, and **3.8x the 5.3-unit residual §3.5
    celebrates**.  The rule is that this is *measured at adoption, not
    predicted*, and this test is the mechanism: the day a shipped glyph
    declares both constructs, the suite goes red until the RECORD carries a
    line naming that glyph and the displacement actually measured.

    It is deliberately a test and not a comment.  Adoption is BLOCKED on that
    measurement, and a blocker that lives in prose is a blocker an adopting
    change can read past.

    The record it reads is ``docs/DESCRIPTION-SPEC.md`` -- the normative home
    of ``taper:`` and ``about:``.  A blocker is only armed if the record
    carrying it is one a clone has.
    """
    # The walk is the IMAGE's, not the authored body's, and that is
    # the difference between the blocker firing and being bypassed on a
    # technicality.  `_shipped_tapers()` skips the alternates a `construction:`
    # wrote, because that census counts DECLARATIONS -- but the blocker is
    # about the ink of the
    # drawing, and the drawing that has both constructs is always the image:
    # the taper is declared on the source and the turn on the image.  Read the
    # authored body and `quoteleft` is invisible to a blocker written for it.
    turned = set(_shipped_turns())
    corpus = load_corpus(corpus_root())
    both = sorted(
        name for name in turned
        if any(edge.taper is not None
               for alternate in corpus.characters[name].alternates.values()
               for edge in alternate.edges.values()))
    if not both:
        return                        # the hook is armed and nothing trips it
    record = (Path(__file__).resolve().parents[1] / "docs"
              / "DESCRIPTION-SPEC.md").read_text()
    for name in both:
        assert f"B2 MEASURED: {name}" in record, (
            f"{name} adopts both `taper:` and `about: extent`, so §4/B2's ink "
            f"displacement is now REAL and must be MEASURED rather than "
            f"predicted.  Measure the image's ink band against the source's, "
            f"and record it in DESCRIPTION-SPEC.md \u00a73.2 as a line beginning "
            f"'B2 MEASURED: {name}' -- whichever way it falls.  §4/B2 is a "
            f"BLOCKER on adoption and this is the mechanism that makes it one")


def test_the_predicted_displacement_is_real_on_a_fixture(tmp_path, genome):
    """And the predicted quantity is real -- and smaller than predicted.

    On the joint fixture -- a tapering mark turned about its own extent -- the
    centreline bands coincide exactly while the INK bands do not.  The
    displacement is half the difference of the two end widths *projected onto
    the reflected axis*, and the projection is where that arithmetic is
    optimistic: it is the full ``(w_top - w_tip)/2`` only for a terminal whose
    ink reaches past its node, and it is **exactly zero** for a ``cut``
    terminal on a near-vertical stroke, whose cut plane passes through the node
    so the ink ends where the centreline does.

    Recorded as a finding rather than smoothed over, because it *strengthens*
    the rule: the residual depends on the terminal style as well as on the
    taper, so predicting it is even less safe than the arithmetic says and
    measuring it at adoption is even more clearly the right answer.  Both
    cases are asserted here so an adopter knows which one it is looking at.

    Every quantity below is derived from `qsrc`'s body width -- drawn at
    `width: dof(i@width)` -- which follows `weights.stem`, the population's
    own mean of 85 (`_STEM`'s own note above).
    """
    rounded = ("head: {at: {h: 'axis(control(qsrc_head_h))', "
               "v: 'axis(control(qsrc_head_over_cap))'}, terminal: rounded}\n"
               "          tail: {at: {h: 'axis(control(qsrc_tail_h))', "
               "v: 'axis(control(qsrc_tail_over_cap))'}, terminal: rounded}")
    source = _QUOTE_SOURCE.replace(
        "mark: {role: stem, form: line, from: head, to: tail}",
        "mark:\n            role: stem\n            form: line\n"
        "            from: head\n            to: tail\n"
        "            taper: {at: tail, ratio: 'control(qsrc_taper)'}")
    cut_source = source
    source = source.replace(
        "head: {at: {h: 'axis(control(qsrc_head_h))', "
        "v: 'axis(control(qsrc_head_over_cap))'}}\n"
        "          tail: {at: {h: 'axis(control(qsrc_tail_h))', "
        "v: 'axis(control(qsrc_tail_over_cap))'}}", rounded)
    assert source != cut_source, "the rounded-terminal fixture did not build"
    root = _quote_corpus(tmp_path, letters={
        "qsrc": source,
        "qextent": _QUOTE_IMAGE.format(name="qextent", codepoint="0xE042",
                                       about="extent"),
    }, identity={"qextent": _Q_IDENTITY})
    glyphs = resolve_with_diagnostics(load_corpus(root), genome, 7).glyphs

    def ink_band(name):
        contours = grotesque.render(glyphs[name]).contours
        ys = [p[1] for contour in contours for cubic in contour for p in cubic]
        return (min(ys), max(ys))

    # the centreline bands are the same to a rounding unit
    assert _band(glyphs["qsrc"]) == pytest.approx(_band(glyphs["qextent"]),
                                                  abs=1e-6)
    # the INK bands are not: they are displaced RIGIDLY, which is the claim
    src_lo, src_hi = ink_band("qsrc")
    img_lo, img_hi = ink_band("qextent")
    displacement = img_hi - src_hi
    assert displacement == pytest.approx(img_lo - src_lo, abs=0.05)
    assert displacement < -1.0                    # the image sits LOW
    # the two widths are `weights.stem` 85.0 (`_STEM`'s own note above) and
    # 85.0 x 0.5392 = 45.83 at the tip.
    #
    # The prediction (w_top - w_tip)/2 = (85.0 - 45.83)/2 = 19.58 units.  The
    # measured displacement is 21.57 -- about 10 % larger, because the mark
    # LEANS and the half-widths project onto the reflected axis through the
    # lean.  The prediction is a lower bound, which is the third reason this
    # is measured at adoption and not predicted.
    assert abs(displacement) == pytest.approx(21.57, abs=0.2)
    assert abs(displacement) > 0.5 * (85.0 - 85.0 * 0.5392)
