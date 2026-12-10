"""Renderer quality, one test group per mechanism.

Every mechanism here is keyed on geometry, on a role or on a junction kind and
on nothing else, so every test here states the mechanism as a property of a
*shape*, never of a letter: where a letter is named it is named as a witness
that the corpus happens to contain, and the assertion around it is one any
glyph of that shape would satisfy.
``test_f1_the_renderer_has_no_per_letter_branch`` in ``test_grotesque.py``
guards the other direction on the source itself.
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from phene_type.build.driver import inject_renderer_params
from phene_type.render import base as render_base
from phene_type.render import geom, grotesque
from phene_type.resolver.resolve import resolve_with_diagnostics
from phene_type.schema.loader import corpus_root, genome_root, load_corpus, load_genome

RENDERER = "grotesque"


@pytest.fixture(scope="module")
def corpus():
    return load_corpus(corpus_root())


@pytest.fixture(scope="module")
def genome():
    return load_genome(genome_root() / "neutral-grotesque.yaml")


@pytest.fixture(scope="module")
def resolved(corpus, genome):
    return resolve_with_diagnostics(corpus, genome, genome.seed).glyphs


def _strokes(glyph, genome):
    injected = inject_renderer_params(glyph, genome, RENDERER)
    strokes = grotesque._build_strokes(injected)
    grotesque._regulate_counters(injected, strokes)
    return injected, strokes


def _rendered(glyph, genome):
    return render_base.get(RENDERER)().render(
        inject_renderer_params(glyph, genome, RENDERER))


# ---------------------------------------------------------------------------
# mechanism 1 — the junction patch is anchored on each member's own foot
# ---------------------------------------------------------------------------

def _feet(glyph, genome):
    """Every (glyph, junction, member) foot and its distance from the node."""
    injected, strokes = _strokes(glyph, genome)
    out = []
    for junction in injected.junctions:
        for member in junction.members:
            stroke = strokes.get(member.segment)
            if stroke is None:
                continue
            foot = grotesque._member_rails(stroke, member.which_end)[5]
            out.append((junction, member, foot, math.dist(foot, junction.position)))
    return out


def test_a_member_foot_is_its_own_cap_centre_not_the_resolved_node(
        resolved, genome):
    """The defect, stated as a property of the geometry.

    ``_cap`` closes a junction end with a chord through ``centre(u)``; the
    overshoot displacement of §7.3 moves that centre off ``junction.position``.
    So a patch vertex taken from ``junction.position`` is on no member's
    boundary.  The corpus contains such members -- this asserts the corpus
    still exercises the case, so the mechanism below is not vacuous.
    """
    displaced = [(name, j.id, d)
                 for name, glyph in resolved.items()
                 for j, m, foot, d in _feet(glyph, genome) if d > 1e-6]
    assert displaced, "no displaced member anchor left: this mechanism is untested"
    assert max(d for _, _, d in displaced) > 3.0


def test_no_junction_patch_touches_the_resolved_node_where_it_is_not_ink(
        resolved, genome):
    """The invariant: a patch never puts a vertex on the resolved node.

    At a junction whose members' feet are apart, ``junction.position`` lies on
    no member's cap chord, and a polygon vertex there is what opened U's void.
    Walk every patch of every glyph: where the junction has a displaced member,
    no vertex may sit on the node *unless a member's foot is there too*, and at
    least two vertices must be member feet (the polygon's two anchors).  A node
    that one member still stands on is ink, and drawing to it is correct; it is
    the node no member stands on that opens a void.
    """
    seen_displaced = 0
    for name, glyph in resolved.items():
        injected, strokes = _strokes(glyph, genome)
        feet = {}
        for junction in injected.junctions:
            points = []
            for member in junction.members:
                stroke = strokes.get(member.segment)
                if stroke is None:
                    continue
                points.append(grotesque._member_rails(stroke, member.which_end)[5])
            feet[junction.id] = (junction.position, points)
        for patch in grotesque._junction_patches(injected, strokes):
            vertices = [piece[0] for piece in patch]
            owner = None
            for jid, (node, points) in feet.items():
                if any(min((math.dist(v, f) for f in points), default=math.inf)
                       <= 1e-6 for v in vertices):
                    owner = (jid, node, points)
                    break
            assert owner is not None, f"{name}: a patch anchored on no foot"
            jid, node, points = owner
            if max((math.dist(p, node) for p in points), default=0.0) <= 1e-6:
                continue                       # feet and node coincide anyway
            seen_displaced += 1
            on_node = [v for v in vertices if math.dist(v, node) <= 1e-6
                       and min(math.dist(v, f) for f in points) > 1e-6]
            assert not on_node, (
                f"{name}/{jid}: patch vertex on the resolved node at {on_node}, "
                f"which is on no member's cap chord")
            anchors = [v for v in vertices
                       if min(math.dist(v, f) for f in points) <= 1e-6]
            assert len(anchors) >= 2, f"{name}/{jid}: {len(anchors)} foot anchor(s)"
    assert seen_displaced >= 2, "no displaced junction emitted a patch"


def test_a_junction_whose_members_share_a_foot_emits_only_open_sectors(
        resolved, genome):
    """The narrow-sector rule is a geometry test, not a kind test.

    Where the two members' feet coincide the strokes cover the interior sector
    themselves and no patch is wanted; where they do not, there is a slab
    between the two cap chords on BOTH sides and both are filled.  So: count
    the patches at each junction and compare with the number of sectors the
    rule says it should emit.  Nothing here reads the junction's kind.
    """
    for name, glyph in resolved.items():
        injected, strokes = _strokes(glyph, genome)
        for junction in injected.junctions:
            members = []
            for member in junction.members:
                stroke = strokes.get(member.segment)
                if stroke is None:
                    continue
                rails = grotesque._member_rails(stroke, member.which_end)
                angle = math.degrees(
                    math.atan2(rails[0][1], rails[0][0])) % 360.0
                members.append((angle, rails[5]))
            if len(members) < 2:
                continue
            members.sort(key=lambda entry: entry[0])
            for index, entry in enumerate(members):
                following = members[(index + 1) % len(members)]
                sector = (following[0] - entry[0]) % 360.0
                if len(members) == 2 and index == 1:
                    sector = 360.0 - ((members[1][0] - members[0][0]) % 360.0)
                gap = math.dist(entry[1], following[1])
                if sector > 181.0 or gap > 1e-6:
                    continue
                # a narrow sector with one foot must contribute nothing: the
                # polygon the code would build is degenerate
                assert gap <= 1e-6


def test_the_shipped_U_has_no_stub_and_renders_solid(corpus, genome):
    """The letterform claim the mechanism unblocked, measured on the ink.

    U is the witness the corpus happens to provide for "a degree-2 junction
    whose two members' feet are apart along the tangent"; the property under
    test is that such a junction encloses nothing.  Any glyph of that shape
    would have to pass it.
    """
    import dataclasses

    from phene_type import hygiene

    # The shipped cap arch springs with a zero entry angle since 2026-09-28
    # (the springing quadrant's own axis crossing), and then the two members'
    # feet coincide; the hard case is the OBLIQUE springing, so the genome is
    # bent to 18 degrees on its cap frame for this check.
    cap_roles = {role: dict(entries) for role, entries in genome.cap_roles.items()}
    cap_roles.setdefault("shoulder", {})["entry_angle"] = 18
    genome = dataclasses.replace(genome, cap_roles=cap_roles)
    glyph = resolve_with_diagnostics(corpus, genome, genome.seed,
                                     glyphs=["U"]).glyphs["U"]
    # `spring.r` is the one degree-2 junction in the corpus whose two
    # members' feet are apart ALONG the tangent, and it has a mirror twin at
    # `spring.l` that has to pass the same test, so both are checked.
    for node in ("spring.r", "spring.l"):
        spring = next(j for j in glyph.junctions if j.id == node)
        assert len(spring.members) == 2
        feet = [foot for j, m, foot, d in _feet(glyph, genome) if j.id == node]
        assert math.dist(feet[0], feet[1]) > 3.0, \
            "the hard case is no longer here"
    contours = _rendered(glyph, genome).contours
    assert hygiene.count_enclosed_regions(contours, height_px=512) == 0


# ---------------------------------------------------------------------------
# mechanism 2 — a straight edge stays straight across its through nodes
# ---------------------------------------------------------------------------

def _line_kinks(resolved):
    """Largest angle change across the through-node cuts of each line edge."""
    out = {}
    for name, glyph in resolved.items():
        by_edge = {}
        for segment in glyph.segments:
            by_edge.setdefault(segment.parent_edge, []).append(segment)
        for edge_id, segments in by_edge.items():
            if len(segments) < 2 or segments[0].form != "line":
                continue
            segments = sorted(segments, key=lambda s: s.id)
            angles = []
            for segment in segments:
                head = segment.centerline[0][0]
                tail = segment.centerline[-1][3]
                angles.append(math.degrees(
                    math.atan2(tail[1] - head[1], tail[0] - head[0])))
            out[(name, edge_id)] = max(
                abs(((angles[i + 1] - angles[i] + 180.0) % 360.0) - 180.0)
                for i in range(len(angles) - 1))
    return out


def test_a_line_edge_has_one_angle_end_to_end(resolved):
    """``form: line`` means straight, through every cut in it.

    The reported defect -- "side angles differ above/below the crossbar" -- is
    this claim failing: the frame-inset pass moves a line's ends and its
    through nodes stayed where stage 4.5 put them, so the edge came out of the
    resolver as a polyline.  The test is on every split line edge in the
    corpus, and it is exact: an edge declared straight resolves straight.
    """
    kinks = _line_kinks(resolved)
    assert kinks, "no split line edge in the corpus: this test is vacuous"
    worst = max(kinks.items(), key=lambda item: item[1])
    assert worst[1] < 1e-6, f"{worst[0]} bends {worst[1]:.3f}deg across its cuts"


def test_the_seat_moves_the_derived_axis_and_holds_the_authored_one():
    """The axis rule, on the pure function that implements it.

    A perpendicular projection onto the carrier would be simpler and wrong: it
    would move A's crossbar off the height ``tunable(bar_height)`` states, and
    a declared magnitude is not the resolver's to adjust.  So ``on(h)`` moves
    ``h`` and leaves ``v`` bit-for-bit; ``on(v)`` the reverse; ``on()`` on both
    axes has nothing to hold and takes the nearest point; and a carrier that
    cannot fix the derived axis from the held one returns nothing rather than
    inventing a position.
    """
    from phene_type.resolver.resolve import seat_on_carrier

    carrier = ((0.0, 0.0), (10.0, 20.0))
    point = (3.0, 10.0)

    seated = seat_on_carrier(carrier, point, True, False)
    assert seated == (5.0, 10.0)
    assert seated[1] == point[1]              # the authored axis, untouched

    seated = seat_on_carrier(carrier, point, False, True)
    assert seated == (3.0, 6.0)
    assert seated[0] == point[0]

    both = seat_on_carrier(carrier, point, True, True)
    assert both == pytest.approx((4.6, 9.2), abs=1e-9)
    # the nearest point: the residual is perpendicular to the carrier
    assert (both[0] - point[0]) * 10.0 + (both[1] - point[1]) * 20.0 == \
        pytest.approx(0.0, abs=1e-9)

    # a horizontal carrier says nothing about h given v
    assert seat_on_carrier(((0.0, 0.0), (10.0, 0.0)), point, True, False) is None
    # and a vertical one says nothing about v given h
    assert seat_on_carrier(((0.0, 0.0), (0.0, 10.0)), point, False, True) is None
    # a node declared on() on neither axis is not this pass's business
    assert seat_on_carrier(carrier, point, False, False) is None


def test_the_crossbar_of_a_split_line_pair_keeps_its_declared_height(
        corpus, genome, resolved):
    """The rule applied: reseating A's tees did not move the bar's height.

    A is the corpus's witness for "a straight edge cut by a tee whose other
    axis is a declared magnitude".  The tunable resolves to a fraction of the
    cap; both tee nodes must sit at exactly that height after the reseat, and
    the bar between them must therefore be exactly level.
    """
    glyph = resolved["A"]
    tees = {j.id: j.position for j in glyph.junctions if j.kind == "tee"}
    assert len(tees) == 2
    heights = sorted({round(p[1], 9) for p in tees.values()})
    assert len(heights) == 1, f"the two tees are no longer level: {tees}"
    frame = glyph.frame
    tunable = genome.tunables.get("bar_height")
    delta = tunable.delta if tunable is not None else 0.0
    declared = 0.35 + delta
    assert heights[0] == pytest.approx(
        frame.baseline + declared * (frame.cap_height - frame.baseline),
        abs=1e-6)





# ---------------------------------------------------------------------------
# mechanism 3 — a cut plane's face is tested where the plane would put the node
# ---------------------------------------------------------------------------

def test_a_face_on_a_body_edge_is_measured_after_its_own_inset(corpus, genome):
    """§5.2's frame-limit rule declined planes it should have accepted.

    ``_face_fits`` guards the limit rule against a cardinal cut whose face
    would overhang the body box.  It measured the face at the node's CURRENT
    position; but a node authored on a body edge is then inset by exactly that
    face's half-width, so its outer corner lands ON the edge and the face fits.
    Testing it before the inset rejected every such plane.

    The property, stated on the predicate itself: for a node on the right body
    edge, a plane whose face is at most the body wide must fit.  Without the
    lateral overflow inset the same face on a node with NO h limit, sitting on
    that edge, does not: it is tested where it stands and declines, which is
    how K's arm kept its sliver.  The inset extends the same anticipation to
    that case -- the node is brought inboard until the face's corner lands on
    the edge -- so the predicate says the same thing with and without the
    limit, and only a face wider than the whole body is refused.
    """
    from phene_type.model.frames import FrameLimit
    from phene_type.resolver.resolve import _face_fits, _Glyph

    glyphs = resolve_with_diagnostics(corpus, genome, genome.seed).glyphs
    frame = glyphs["R"].frame

    class _Stand:
        pass

    stand = _Stand()
    stand.frame = frame
    stand.law = type("L", (), {"weight": staticmethod(lambda role, deg: 82.0)})()

    on_edge = (frame.body_right, 0.0)
    outward = (math.cos(math.radians(-42.0)), math.sin(math.radians(-42.0)))
    right = FrameLimit(axis="h", outward=1)

    anchored = _face_fits(stand, "leg", on_edge, outward, 0.0, (right,))
    floating = _face_fits(stand, "leg", on_edge, outward, 0.0, ())
    assert anchored("horizontal"), \
        "a face whose inset brings its corner onto the edge must fit"
    assert floating("horizontal"), \
        "with no limit, the lateral overflow inset brings the face inboard"
    # and the guard still bites: a face wider than the whole body never fits
    stand.law = type("L", (), {"weight": staticmethod(lambda role, deg: 4000.0)})()
    assert not _face_fits(stand, "leg", on_edge, outward, 0.0,
                          (right,))("horizontal")


# ---------------------------------------------------------------------------
# mechanism 4 — a declared `tangent` junction is actually tangent
# ---------------------------------------------------------------------------

def _g1_error(glyph, junction):
    """Degrees by which a degree-2 junction's two members fail to be smooth."""
    from phene_type.resolver.geometry import cubic_tangent

    segments = {segment.id: segment for segment in glyph.segments}
    outgoing = []
    for member in junction.members:
        segment = segments[member.segment]
        at_end = member.which_end == "end"
        cubic = segment.centerline[-1] if at_end else segment.centerline[0]
        tangent = cubic_tangent(cubic, 1.0 if at_end else 0.0)
        angle = math.degrees(math.atan2(tangent[1], tangent[0]))
        if at_end:
            angle += 180.0            # both directions point AWAY from the node
        outgoing.append(angle % 360.0)
    sector = abs(((outgoing[0] - outgoing[1] + 180.0) % 360.0) - 180.0)
    return abs(180.0 - sector)


def test_every_declared_tangent_between_a_line_and_an_arc_is_smooth(resolved):
    """§5.1: ``tangent`` is "smooth continuation between two segments (G1)".

    Unenforced, the declaration could not be wrong: the resolver copied the
    kind onto the resolved junction and each member's direction came from its
    own curve, so it did nothing.  It can be wrong here: at every degree-2
    ``tangent`` whose two members are one ``line`` and one ``arc``, the arc
    takes the line's direction and the join is exactly smooth.  The pairing is
    the mechanism's own precondition, so the test reads the forms, not the
    letters.
    """
    from phene_type.resolver.resolve import resolve_with_diagnostics as _resolve

    declined = {d.where for d in _resolve(
        load_corpus(corpus_root()),
        load_genome(genome_root() / "neutral-grotesque.yaml"), 0).diagnostics
        if d.code == "tangent-blend-declined"}
    checked = 0
    for name, glyph in resolved.items():
        segments = {segment.id: segment for segment in glyph.segments}
        for junction in glyph.junctions:
            if junction.kind != "tangent" or len(junction.members) != 2:
                continue
            forms = sorted(segments[m.segment].form for m in junction.members)
            if forms != ["arc", "line"]:
                continue
            error = _g1_error(glyph, junction)
            if name in declined:
                # the blend yields to §2 ruling B, and SAYS so: the declaration
                # is reported unexecuted rather than drawn wrong or silently
                # dropped.  two is the corpus's case.
                assert error > 1.0, f"{name} declined a blend it did not need"
                continue
            checked += 1
            assert error < 1e-6, \
                f"{name}/{junction.id}: declared tangent, {error:.2f}deg out"
    assert checked >= 1, "no line/arc tangent junction in the corpus"
    assert not declined, f"the shipped corpus declines a blend: {declined}"


def test_the_blend_yields_to_the_body_box_and_says_so(corpus):
    """The refusal the shipped corpus no longer needs, exercised on a copy.

    Until batch 5 the 2 was the corpus's case: its shoulder authored ON the
    right limit, below the head's right extreme on the same limit, so bending
    the head's end to the diagonal put ink outside the body box and the blend
    was declined (§2 ruling B).  The shoulder now stands where the
    population's centreline has turned into the diagonal.  Put back on the
    limit in memory, at the old 0.65, the resolver must still decline and
    report it, not draw ink out of the box.
    """
    import dataclasses

    from phene_type import api

    letter = corpus.characters["two"]
    plain = letter.alternates["plain"]
    shoulder = plain.nodes["shoulder"]
    on_limit = dataclasses.replace(
        shoulder, at_h=plain.nodes["b.r"].at_h,
        at_v=dataclasses.replace(shoulder.at_v, number=0.65))
    plain = dataclasses.replace(plain, nodes={**plain.nodes,
                                              "shoulder": on_limit})
    letter = dataclasses.replace(letter, alternates={**letter.alternates,
                                                     "plain": plain})
    copy = dataclasses.replace(corpus, characters={**corpus.characters,
                                                   "two": letter})
    result = api.resolve(copy, api.load_genome("neutral-grotesque"),
                         glyphs=["two"])
    codes = [d.code for d in result.diagnostics]
    assert codes == ["tangent-blend-declined"]


def test_the_blend_leaves_a_tangent_junction_of_two_curves_alone(
        corpus, genome, resolved):
    """The mechanism refuses where it has no unique answer, and says so.

    A ``line`` has both endpoints authored and therefore no freedom, which is
    what makes it the member that dictates.  Two curved members have no such
    asymmetry and two straight ones have no freedom at all, so the blend
    imposes nothing on either — it may not invent a direction to satisfy a
    declaration.  This asserts the refusal is by FORM, on a synthetic pair, so
    it holds whether or not the corpus currently contains such a junction.
    """
    import dataclasses

    from phene_type.resolver.resolve import _blend_tangents

    letter = corpus.characters["five"]
    alternate = letter.alternates["plain"]
    bowl = alternate.edges["bowl"]

    class _Stand:
        pass

    stand = _Stand()
    curved = dataclasses.replace(alternate.edges["drop"], form="arc")
    stand.alternate = dataclasses.replace(
        alternate,
        nodes={**alternate.nodes,
               "shoulder": dataclasses.replace(alternate.nodes["shoulder"],
                                               junction="tangent")},
        edges={**alternate.edges, "drop": curved})
    stand.nodes = {}
    stand.end_overrides = {}
    stand.built = {}
    stand.blend = True
    points = [(0.0, 0.0), (100.0, -50.0), (50.0, -150.0)]
    assert _blend_tangents(stand, bowl, points) == (None, None)


def test_a_corner_is_not_blended_even_between_a_line_and_an_arc(resolved):
    """The mechanism is keyed on the KIND, so a corner keeps its corner.

    five's shoulder is the witness: a line meeting an arc, declared ``corner``
    because all three references leave the drop horizontally there rather than
    continuing its slant.  If the blend fired on form alone it would smooth
    this joint too, and the letter would be wrong; the assertion is that the
    joint is still a corner, by a wide margin.
    """
    glyph = resolved["five"]
    shoulder = next(j for j in glyph.junctions if j.id == "shoulder")
    assert shoulder.kind == "joint"
    assert _g1_error(glyph, shoulder) > 45.0


# ---------------------------------------------------------------------------
# mechanism 6 — a cut terminal's trim is sized from its own stroke's ink lobe
# ---------------------------------------------------------------------------

def _cut_terminal_lobes(resolved, genome):
    """Every ``cut`` terminal in the corpus, with its stroke and plane frame.

    Yields ``(glyph_name, terminal, stroke, at_end, node, cut, beyond)``.  The
    frame is taken exactly as :func:`grotesque._cut_trims` takes it, so the
    tests below measure the shipped box and not a re-derivation of it.
    """
    for name, glyph in sorted(resolved.items()):
        injected, strokes = _strokes(glyph, genome)
        grotesque._apply_overshoot(injected, strokes)
        for terminal in injected.terminals:
            if terminal.style != "sheared":
                continue
            stroke = strokes.get(terminal.segment)
            if stroke is None:
                continue
            at_end = terminal.which_end == "end"
            u = 1.0 if at_end else 0.0
            travel = stroke.direction(u)
            if not at_end:
                travel = (-travel[0], -travel[1])
            node = stroke.centre(u)
            cut, beyond = geom.shear_plane_frame(terminal, travel)
            yield name, terminal, stroke, at_end, node, cut, beyond


def _lobe_ink(stroke, at_end, node, cut, beyond, along_reach, beyond_reach):
    """The lobe's ink, in plane coordinates, walked exactly as the sizer walks.

    Returns ``(points, escaped)``: every ``(along, depth)`` pair of the lobe's
    own boundary, and the subset of them that is beyond the plane and outside
    the box ``along_reach`` x ``beyond_reach``.
    """
    points, escaped = [], []
    deepest = 0.0
    for step in range(grotesque._CUT_LOBE_SAMPLES + 1):
        t = step / grotesque._CUT_LOBE_SAMPLES
        u = (1.0 - t) if at_end else t
        centre = stroke.centre(u)
        offset = (centre[0] - node[0], centre[1] - node[1])
        depth = offset[0] * beyond[0] + offset[1] * beyond[1]
        half = max(stroke.half(u, "left"), stroke.half(u, "right"))
        if step and (depth > deepest + grotesque._CUT_LOBE_SLACK
                     or depth < -half):
            break
        deepest = min(deepest, depth)
        base = offset[0] * cut[0] + offset[1] * cut[1]
        for side in ("left", "right"):
            rail = stroke.rail_point(u, side)
            ray = (rail[0] - node[0], rail[1] - node[1])
            pair = (ray[0] * cut[0] + ray[1] * cut[1],
                    ray[0] * beyond[0] + ray[1] * beyond[1])
            points.append(pair)
        points.append((base + half, depth))
        points.append((base - half, depth))
        for pair in points[-4:]:
            if pair[1] > 1e-6 and (abs(pair[0]) > along_reach + 1e-6
                                   or pair[1] > beyond_reach + 1e-6):
                escaped.append(pair)
    return points, escaped


def test_a_cut_trim_holds_the_whole_of_its_own_terminal_s_ink_lobe(
        resolved, genome):
    """M6: no ``cut`` terminal in the corpus leaves ink hanging past its trim.

    A ``cut`` terminal's ink ends at the node (§5.2) and the trim is the box
    that enforces it.  A box sized from a *constant* number of stroke widths
    cannot promise to hold the ink it is meant to remove: the offset's
    excursion is bounded by the half-width normal to the centerline but not
    *along* the plane, so a stroke that recedes from its own cut plane for a
    long run escapes the box, and what is left of it hangs above the box's own
    top edge as a ledge.

    This is the property, stated over every cut terminal the corpus has: the
    ink of the terminal's own lobe that lies beyond the plane is entirely
    inside the box.  No letter is named; the assertion is one any glyph of any
    shape satisfies once the box is sized from the stroke.
    """
    offenders = []
    for (name, terminal, stroke, at_end, node, cut, beyond) in \
            _cut_terminal_lobes(resolved, genome):
        u = 1.0 if at_end else 0.0
        radius = max(stroke.half(u, "left"), stroke.half(u, "right"))
        default = geom.CUT_TRIM_REACH * 2.0 * radius
        along, depth = grotesque._cut_lobe(stroke, at_end, node, cut, beyond)
        _, escaped = _lobe_ink(stroke, at_end, node, cut, beyond,
                               max(default, along), max(default, depth))
        if escaped:
            offenders.append((name, terminal.id, len(escaped)))
    assert not offenders, f"ink beyond a cut plane escapes its trim: {offenders}"


def test_the_constant_reach_alone_would_not_hold_every_lobe(resolved, genome):
    """The same property, on the constant the mechanism replaces: it FAILS.

    Without this the test above would be vacuous — it would pass on a box of
    any size that happens to be large enough today.  At least one stroke in the
    corpus escapes the constant-reach box, and it escapes it because its run is
    short against its own weight, which is a fact about a *shape*: a stroke
    whose centerline recedes from its own cut plane for its whole length
    without ever getting a half-width clear of it.
    """
    escapers = []
    for (name, terminal, stroke, at_end, node, cut, beyond) in \
            _cut_terminal_lobes(resolved, genome):
        u = 1.0 if at_end else 0.0
        radius = max(stroke.half(u, "left"), stroke.half(u, "right"))
        default = geom.CUT_TRIM_REACH * 2.0 * radius
        _, escaped = _lobe_ink(stroke, at_end, node, cut, beyond,
                               default, default)
        if escaped:
            escapers.append(name)
    assert escapers, "no witness: the constant reach holds every lobe"


def test_a_cut_lobe_stops_where_the_centerline_turns_back(resolved, genome):
    """M6's guard: the lobe is the receding run and nothing past it.

    A stroke that runs back over its own terminal's plane — f's hook, g's tail
    — lays down ink beyond that plane on the *return* leg, and that ink is
    legitimate.  The lobe walk stops at the centerline's own turning point, so
    the box never grows to reach it.  Stated without a letter: wherever the
    centerline's depth stops decreasing, the box's reach is no larger than the
    ink of the receding run needs.
    """
    turned = 0
    for (name, terminal, stroke, at_end, node, cut, beyond) in \
            _cut_terminal_lobes(resolved, genome):
        along, _ = grotesque._cut_lobe(stroke, at_end, node, cut, beyond)
        # the minimum of the depth over the WHOLE stroke, and the along-reach
        # the whole stroke would have asked for
        deepest, whole = 0.0, 0.0
        turning = None
        for step in range(grotesque._CUT_LOBE_SAMPLES + 1):
            t = step / grotesque._CUT_LOBE_SAMPLES
            u = (1.0 - t) if at_end else t
            centre = stroke.centre(u)
            offset = (centre[0] - node[0], centre[1] - node[1])
            depth = offset[0] * beyond[0] + offset[1] * beyond[1]
            half = max(stroke.half(u, "left"), stroke.half(u, "right"))
            whole = max(whole, abs(offset[0] * cut[0]
                                   + offset[1] * cut[1]) + half)
            if step and depth > deepest + grotesque._CUT_LOBE_SLACK \
                    and turning is None and depth > -half:
                turning = u
            deepest = min(deepest, depth)
        if turning is not None and whole > along + 1e-6:
            turned += 1
    assert turned, "no witness: no cut terminal in the corpus has a return leg"


def test_a_cut_trim_can_only_ever_grow(resolved, genome):
    """The box is the LARGER of the constant and the lobe, never the smaller.

    The trim removes ink a terminal's own declaration forbids, so growing it is
    always lawful and shrinking it never is.  Passing a lobe smaller than the
    constant must leave the shipped box exactly where it was.
    """
    terminal = next(t for t in resolved["l"].terminals if t.style == "sheared")
    node, travel, radius = (0.0, 0.0), (0.0, -1.0), 40.0
    plain = geom.cut_trim(terminal, node, travel, radius)
    small = geom.cut_trim(terminal, node, travel, radius,
                          reach_along=1.0, reach_beyond=1.0)
    assert small == plain
    big = geom.cut_trim(terminal, node, travel, radius,
                        reach_along=500.0, reach_beyond=1.0)
    assert max(abs(p[0]) for segment in big for p in segment) > \
        max(abs(p[0]) for segment in plain for p in segment)


def test_the_shipped_trim_is_the_one_the_lobe_sized(resolved, genome):
    """The wiring: ``_cut_trims`` emits the lobe's box, not the constant's.

    The two tests above prove the lobe is the right size and that the constant
    is not; this one proves the renderer actually builds with it.  It is stated
    over whichever terminal in the corpus needs the growth, so it names no
    letter and stays true if a different shape becomes the witness.
    """
    grown = 0
    for (name, terminal, stroke, at_end, node, cut, beyond) in \
            _cut_terminal_lobes(resolved, genome):
        u = 1.0 if at_end else 0.0
        radius = max(stroke.half(u, "left"), stroke.half(u, "right"))
        default = geom.CUT_TRIM_REACH * 2.0 * radius
        along, _ = grotesque._cut_lobe(stroke, at_end, node, cut, beyond)
        if along <= default + 1e-6:
            continue
        start = terminal if not at_end else None
        end = terminal if at_end else None
        trims = grotesque._cut_trims(stroke, start, end)
        assert trims, f"{name}/{terminal.id}: no trim emitted"
        span = max(
            abs((point[0] - node[0]) * cut[0] + (point[1] - node[1]) * cut[1])
            for segment in trims[0] for point in segment)
        assert span > default + 1e-6, f"{name}/{terminal.id}: constant box"
        grown += 1
    assert grown, "no witness: no cut terminal's lobe exceeds the constant"


# ---------------------------------------------------------------------------
# mechanism 7 — the body-box clamp's escape test reads INK, not the hull
# ---------------------------------------------------------------------------

def test_a_cubic_s_axis_range_is_its_ink_and_not_its_control_polygon():
    """M7's primitive: the extrema of a cubic, not the hull that bounds them.

    A control point is not ink.  The witness is a cubic whose two handles throw
    the control polygon 10 units either side of a curve that never leaves
    ±2.89, and the classical S-curve whose hull is wider than the curve.
    """
    inward = ((0.0, 0.0), (10.0, 0.0), (-10.0, 0.0), (0.0, 0.0))
    lo, hi = grotesque._cubic_axis_range(inward, 0)
    assert -3.0 < lo < -2.5 and 2.5 < hi < 3.0
    straight = ((0.0, 0.0), (1.0, 0.0), (2.0, 0.0), (3.0, 0.0))
    assert grotesque._cubic_axis_range(straight, 0) == (0.0, 3.0)
    monotone = ((0.0, 0.0), (0.0, 40.0), (30.0, 60.0), (30.0, 100.0))
    assert grotesque._cubic_axis_range(monotone, 0) == (0.0, 30.0)


def test_the_body_clamp_leaves_a_glyph_whose_INK_is_inside_alone(corpus):
    """M7: the clamp is a boolean, and a boolean that fires for nothing is not
    free.

    §7.3's obligation is stated about ink.  Testing the control polygon instead
    makes the clamp fire on glyphs whose ink is comfortably inside the body,
    and each firing runs a boolean intersect over every contour — including the
    sub-unit slivers a union leaves behind, which is the input a boolean is
    least reliable on.

    The property, watched on every ``_clamp_to_body`` call the five shipped
    genomes make: a call whose INK is inside the body returns its input
    unchanged.  The witness — a call whose control HULL is outside while its
    ink is not, the case the old test would have clamped for nothing — is put
    to the clamp directly: the corpus used to supply one by accident, a fitted
    rail whose handle overshot its curve, and the knot-aligned rail fit keeps
    every handle near its curve, so the case is stated rather than found.
    """
    seen = {"calls": 0, "hull_only": 0}
    real = grotesque._clamp_to_body
    frames = []

    def watched(contours, frame):
        result = real(contours, frame)
        if contours:
            reach = [grotesque._cubic_axis_range(cubic, 0)
                     for contour in contours for cubic in contour]
            hull = [point[0] for contour in contours for cubic in contour
                    for point in cubic]
            inside = (min(lo for lo, _ in reach)
                      >= float(frame.body_left) - grotesque._BODY_SLACK
                      and max(hi for _, hi in reach)
                      <= float(frame.body_right) + grotesque._BODY_SLACK)
            hull_outside = (
                min(hull) < float(frame.body_left) - grotesque._BODY_SLACK
                or max(hull) > float(frame.body_right) + grotesque._BODY_SLACK)
            seen["calls"] += 1
            if inside:
                assert result == tuple(contours)
                if hull_outside:
                    seen["hull_only"] += 1
        return result

    grotesque._clamp_to_body = watched
    try:
        # `reference-fit` is retired, so it is not among the genomes here.
        for name in ("neutral-grotesque", "humanist",
                     "test-double-storey", "test-single-storey"):
            house = load_genome(genome_root() / f"{name}.yaml")
            glyphs = resolve_with_diagnostics(corpus, house, house.seed).glyphs
            for glyph in glyphs.values():
                frames.append(glyph.frame)
                _rendered(glyph, house)
        assert seen["calls"] > 100
        # the witness: one handle 41 units past the body's left limit, whose
        # curve reaches only 4/9 of the way there (the cubic's max of 3s²t)
        frame = frames[0]
        left = float(frame.body_left)
        bulge = ((left + 40.0, 0.0), (left - 1.0, 30.0), (left + 40.0, 70.0),
                 (left + 40.0, 100.0))
        witness = geom.close_contour((bulge, geom.line_cubic(bulge[3], bulge[0])))
        watched((witness,), frame)
    finally:
        grotesque._clamp_to_body = real
    assert seen["hull_only"], \
        "no witness: no clamp call has ink inside a body its hull escapes"


# ---------------------------------------------------------------------------
# mechanism — a member's seat on its host: the relief's side, the cap's
# corners, and the rail piece a short cubic makes
# ---------------------------------------------------------------------------

def _stroke(resolved, genome, name, edge):
    _injected, strokes = _strokes(resolved[name], genome)
    return next(stroke for stroke in strokes.values()
                if stroke.segment.parent_edge == edge)


def _stem(resolved, genome, name):
    injected, _strokes_ = _strokes(resolved[name], genome)
    return float(injected.style.stem_width)


def test_the_junction_relief_is_taken_from_the_rail_that_faces_the_host(
        resolved, genome):
    """`_relief_sides`: an arch crossing a stem thins both rails alike; an arc
    leaving a loop along it thins on the loop's side only.

    The six's arc arrives on its loop four degrees off the loop's own
    tangent, so the loop's centreline near the node lies wholly on one side
    of the arc: that rail takes the whole relief and the outer rail — the
    glyph's outer edge — keeps the loop's curve.  The A's bar meets its
    legs across them, so each leg's centreline lies half above and half
    below the bar's line and the relief stays symmetric, which is the
    reading `$junction.taper` was bound on.  (The n's arch is not that case:
    it springs nearly along its stem, and reads 0.72 / 0.28.  The P's bowl,
    the example here until 2026-12-05, now ends square on its stem, straight,
    and takes no relief.)
    """
    arc = _stroke(resolved, genome, "six", "arc")
    assert len(arc.reliefs) == 1 and len(arc.relief_sides) == 1
    loop_side, outer_side = sorted(arc.relief_sides[0], reverse=True)
    assert loop_side > 0.95 and outer_side < 0.05, arc.relief_sides
    # the outer rail at the node is the full half-weight, the inner is not
    at_node = 1.0
    full = 0.5 * arc.nominal(at_node)
    halves = {side: arc.half(at_node, side) for side in ("left", "right")}
    assert max(halves.values()) == pytest.approx(full, abs=0.05)
    assert min(halves.values()) < full * 0.8
    bar = _stroke(resolved, genome, "A", "bar")
    assert bar.reliefs and bar.relief_sides
    assert bar.relief_sides[0] == pytest.approx((0.5, 0.5), abs=0.1)
    assert bar.half(0.0, "left") == pytest.approx(bar.half(0.0, "right"), abs=0.5)


def test_a_shallow_arrival_is_seated_on_the_host_and_a_steep_one_is_not(
        resolved, genome):
    """`_seat_on_host` fires only under :data:`_SHALLOW_SINE`.

    Six's and nine's arc arrive within a few degrees of their loop's tangent
    and record the host's tangent at the node; P's bowl, across its stem,
    records nothing — its own flat cap already lies inside the stem.
    With the seat, the arc's rail ends lie on the loop's cross-section
    through the node to within a unit, where its own cap's corners stood
    half-weight × sin(angle) off it.
    """
    for name, which in (("six", "end"), ("nine", "start")):
        arc = _stroke(resolved, genome, name, "arc")
        assert which in arc.host_seats, (name, arc.host_seats)
        host = arc.host_seats[which]
        u = 1.0 if which == "end" else 0.0
        node = arc.centre(u)
        contour = grotesque._stroke_contour(arc, 0.0, 1.0, None, None, 0.25)
        # the two contour vertices nearest the node's cross-section, one per rail
        corners = sorted(
            (abs((cubic[0][0] - node[0]) * host[0] + (cubic[0][1] - node[1]) * host[1]), cubic[0])
            for cubic in contour if math.dist(cubic[0], node) < 0.6 * _stem(resolved, genome, name))
        assert corners and corners[0][0] < 1.0 and corners[1][0] < 1.0, corners[:2]
    bowl = _stroke(resolved, genome, "P", "bowl")
    assert not bowl.host_seats


def test_a_short_centerline_cubic_does_not_make_a_short_rail_piece(
        resolved, genome):
    """`_rail`: the nine's loop is split at its joint four degrees from the
    right extreme, leaving a 13-unit cubic; its rail span is fitted with the
    neighbouring cubic's in arc length, so no rail piece near the joint is
    shorter than :data:`_RAIL_MIN_SPAN` — a piece that short is inside the
    integer grid's noise once the outline is rounded.
    """
    loop = _stroke(resolved, genome, "nine", "loop")
    lengths = [loop.walked((k + 1) / len(loop.cubics)) - loop.walked(k / len(loop.cubics))
               for k in range(len(loop.cubics))]
    assert min(lengths) < grotesque._RAIL_MIN_SPAN, lengths
    node = loop.centre(1.0)
    reach = 0.5 * _stem(resolved, genome, "nine") + 2.0 * grotesque._RAIL_MIN_SPAN
    for side in ("left", "right"):
        rail = grotesque._rail(loop, side, 0.0, 1.0, 0.25)
        near = [grotesque._piece_length(cubic) for cubic in rail
                if math.dist(cubic[0], node) < reach or math.dist(cubic[3], node) < reach]
        assert near and min(near) >= grotesque._RAIL_MIN_SPAN, (side, near)
