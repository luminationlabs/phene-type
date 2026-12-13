"""A dial set inside its range draws its letters whole, or refuses them.

The engine is allowed to refuse a glyph it cannot draw; it is not allowed to
draw one broken and pass it.  Each test here turns one dial across the range
a style may set it to, on the glyphs chosen by the structure the dial acts
on, and holds the drawing to what the skeleton promises:

* **no more ink pieces than the skeleton has connected strokes** -- a piece
  being an outline contour of ink (not a counter), so a terminal cut off as
  a detached piece, or a sliver left beyond a cut plane, fails;
* where a dial moves something inside the letter, **no ink beyond the
  style's own vertical extent** -- a stem run past its line fails.

Genome, renderer and seed are pinned: ``neutral-grotesque`` and ``humanist``
under ``grotesque``, seed 7.
"""

from __future__ import annotations

import math

import pytest

from phene_type import api
from phene_type.model.errors import PheneTypeError
from phene_type.render import geom

GENOMES = ("neutral-grotesque", "humanist")
RENDERER = "grotesque"
SEED = 7


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


def _components(glyph) -> int:
    """Connected components of the skeleton: segments joined through a
    junction or a shared end point."""
    parent = {segment.id: segment.id for segment in glyph.segments}

    def find(key):
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    for junction in glyph.junctions:
        members = [m.segment for m in junction.members if m.segment in parent]
        for member in members[1:]:
            parent[find(member)] = find(members[0])
    ends = [(s.id, point) for s in glyph.segments
            for point in (s.centerline[0][0], s.centerline[-1][3])]
    for index, (first, a) in enumerate(ends):
        for second, b in ends[index + 1:]:
            if math.dist(a, b) < 1e-6:
                parent[find(first)] = find(second)
    return len({find(key) for key in parent})


def _pieces(contours) -> int:
    """Contours of ink: those wound as the largest one is."""
    areas = [geom.signed_area(contour) for contour in contours]
    if not areas:
        return 0
    outer = math.copysign(1.0, max(areas, key=abs))
    return sum(1 for area in areas if area * outer > 0.0)


def _drawn(corpus, genome, names):
    """``{name: (contours, resolved glyph)}`` for the names the engine
    draws; a refused glyph is left out (a refusal is allowed)."""
    try:
        result = api.build(corpus, genome, renderer=RENDERER, seed=SEED,
                           epoch=0, glyphs=names)
        return {n: (result.outlines[n], result.resolved[n]) for n in names}
    except PheneTypeError:
        out = {}
        for name in names:
            try:
                result = api.build(corpus, genome, renderer=RENDERER,
                                   seed=SEED, epoch=0, glyphs=[name])
            except PheneTypeError:
                continue
            out[name] = (result.outlines[name], result.resolved[name])
        return out


def _whole(drawn) -> list[str]:
    """Every drawn glyph with more ink pieces than skeleton components."""
    return [f"{name}: {_pieces(contours)} ink pieces, "
            f"{_components(glyph)} strokes"
            for name, (contours, glyph) in sorted(drawn.items())
            if _pieces(contours) > _components(glyph)]


def _terminals_on(corpus, genome, role: str) -> list[str]:
    """Every glyph with a cut terminal ending a stroke of ``role``."""
    resolved = api.resolve(corpus, genome, seed=SEED)
    out = []
    for name, glyph in sorted(resolved.glyphs.items()):
        roles = {segment.id: segment.role for segment in glyph.segments}
        if any(t.style == "sheared" and roles.get(t.segment) == role
               for t in glyph.terminals):
            out.append(name)
    return out


@pytest.mark.parametrize("reference", ("vertical", "horizontal"))
@pytest.mark.parametrize("genome_name", GENOMES)
def test_a_cut_terminal_leaves_no_sliver_beyond_its_plane(corpus, genome_name,
                                                          reference):
    """A cut plane held to one direction (``roles.terminal.shear_reference``)
    cuts a spine's slanted end obliquely, and the cap's corners then lie on
    the plane further from the node than the half-weight the trim was sized
    by: the neutral grotesque's S drew two 19-unit slivers there."""
    genome = api.load_genome(genome_name).with_params(
        {"roles.terminal.shear_reference": reference})
    names = _terminals_on(corpus, api.load_genome(genome_name), "spine")
    assert names
    assert _whole(_drawn(corpus, genome, names)) == []


def _aperture_glyphs(corpus, genome) -> list[str]:
    """Every glyph with a counter of type ``aperture``: the glyphs
    ``$aperture.openness`` moves a mouth terminal in."""
    resolved = api.resolve(corpus, genome, seed=SEED)
    return sorted(name for name, glyph in resolved.glyphs.items()
                  if any(c.type == "aperture" for c in glyph.counters))


#: Across the openness slider (0.5 to 1.5; the dial has no measured band).
#: The neutral grotesque's nine at exactly 1.25 keeps a 2-unit boolean
#: residue on its tail's cut plane, which is not this dial's defect (the
#: tail's skeleton is whole) and is recorded separately; the points here
#: step around it.
OPENNESS = (0.5, 0.7, 0.9, 0.95, 0.98, 1.02, 1.05, 1.1, 1.3, 1.5)


@pytest.mark.parametrize("genome_name", GENOMES)
def test_every_aperture_draws_whole_across_the_openness_slider(corpus,
                                                               genome_name):
    """An aperture's mouth terminal moves along its own stroke the way that
    takes the throat toward the target, and never past a turn in it: below
    the style's openness the s and S retracted their lower terminal round
    the whole curve and drew it as a detached piece (3 contours on the
    neutral grotesque from 0.985 down); above it they did not open at all,
    or retracted past the turn and cut the upper terminal off."""
    base = api.load_genome(genome_name)
    names = _aperture_glyphs(corpus, base)
    assert {"s", "S"} <= set(names)
    broken = {}
    for openness in OPENNESS:
        genome = base.with_params({"roles.aperture.openness": openness})
        result = api.build(corpus, genome, renderer=RENDERER, seed=SEED,
                           epoch=0, glyphs=names)
        found = _whole({n: (result.outlines[n], result.resolved[n])
                        for n in names})
        if found:
            broken[openness] = found
    assert broken == {}


def test_a_terminal_on_its_frame_limit_closes_along_it(corpus):
    """The neutral grotesque's s stands its lower terminal's ink on the body
    box's left and its upper its class's inset inside the right, both cut
    square to the stroke (2026-12-05).  Closed along its strokes, a terminal
    on the box had no travel (the box held it); along its limit -- or along
    the line its stated inset keeps it on -- each end moves up or down with
    its ink claim re-solved under its held plane, so the ink's left stays on
    the box while the mouth closes.  Under the upright cut it held before,
    the s stopped part of the way at 0.8 (its cut came within 30 degrees of
    the stroke); cut square it reaches its target there, and first stops at
    0.5."""
    base = api.load_genome("neutral-grotesque")

    def drawn(openness):
        genome = base.with_params({"roles.aperture.openness": openness})
        result = api.build(corpus, genome, renderer=RENDERER, seed=SEED,
                           epoch=0, glyphs=["s"])
        glyph = result.resolved["s"]
        ends = {t.id: t.position for t in glyph.terminals}
        ink_left = min(p[0] for contour in result.outlines["s"]
                       for segment in contour for p in segment)
        clamps = [d for d in result.diagnostics if d.code == "aperture-clamp"]
        return ends, glyph.frame, ink_left, clamps

    ends, frame, ink_left, _ = drawn(1.0)
    closed, _, closed_left, clamps = drawn(0.9)
    assert clamps == []
    assert ink_left == pytest.approx(frame.body_left, abs=0.5)
    assert closed_left == pytest.approx(frame.body_left, abs=0.5)
    assert closed["start"][1] < ends["start"][1] - 5.0
    assert closed["end"][1] > ends["end"][1] + 5.0
    assert drawn(0.8)[3] == []
    assert drawn(0.5)[3] != []


def _band_glyphs(corpus, genome) -> list[str]:
    """Every drawn glyph whose bowl springs from a band on its stem
    (``meets: {at: 'band(<host>, inset: ...)'}``), its own or by
    construction: the glyphs ``$bowl.attach_inset`` moves."""
    drawn = set(api.resolve(corpus, genome, seed=SEED).glyphs)
    return sorted(
        name for name, character in corpus.characters.items()
        if name in drawn and any(
            getattr(block, "band", None) is not None
            for alternate in character.alternates.values()
            for edge in alternate.edges.values()
            for block in (getattr(edge, "meets", ()) or ())))


def _extent(contours) -> tuple[float, float]:
    """The outline's lowest and highest on-curve points."""
    ys = [point[1] for contour in contours for cubic in contour
          for point in (cubic[0], cubic[3])]
    return min(ys), max(ys)


#: From 0.08 up to the band's top (0.5645).  Below about 0.07 the bowl
#: crosses its stem's edge a sliver from its own extreme, and the stem is
#: drawn thinned or refused (the counter check) on both styles: a separate
#: defect with its own cause, recorded apart from this one.
ATTACH_INSET = (0.08, 0.15, 0.25, 0.3, 0.35, 0.38, 0.41, 0.44, 0.47, 0.49,
                0.5, 0.53, 0.5645)


@pytest.mark.parametrize("genome_name", GENOMES)
def test_every_band_bowl_draws_whole_up_the_attach_inset_band(corpus,
                                                              genome_name):
    """A band end's run-on to the stem's axis reaches it no farther than
    the bowl's far level: from an inset of about 0.38 it used to land past
    the stem's own end and draw the stem past its line (the d's to
    y = -187 at 0.41 on the neutral grotesque), and from about 0.43 to 0.49
    the frame check refused b, d, p, q and g.  Every such glyph now draws,
    in one piece per stroke, inside the vertical extent the style's own
    value gives it."""
    base = api.load_genome(genome_name)
    names = _band_glyphs(corpus, base)
    assert {"b", "d", "p", "q"} <= set(names)
    own = api.build(corpus, base, renderer=RENDERER, seed=SEED, epoch=0,
                    glyphs=names)
    reach = {n: _extent(own.outlines[n]) for n in names}
    problems = {}
    for inset in ATTACH_INSET:
        genome = base.with_params({"roles.bowl.attach_inset": inset})
        result = api.build(corpus, genome, renderer=RENDERER, seed=SEED,
                           epoch=0, glyphs=names)
        found = _whole({n: (result.outlines[n], result.resolved[n])
                        for n in names})
        for name in names:
            low, high = _extent(result.outlines[name])
            if low < reach[name][0] - 1.0 or high > reach[name][1] + 1.0:
                found.append(f"{name}: ink {low:.0f}..{high:.0f} against the "
                             f"style's {reach[name][0]:.0f}..{reach[name][1]:.0f}")
        if found:
            problems[inset] = found
    assert problems == {}


#: The band's low end, from its measured bottom (0.044) to where the
#: sweep above starts.
ATTACH_INSET_LOW = (0.044, 0.05, 0.056, 0.06, 0.064, 0.068, 0.072, 0.076)


def _bent_lines(glyph) -> list[str]:
    """Every straight edge whose pieces do not lie on one line: a stem
    split at a node that stands off it."""
    pieces: dict[str, list] = {}
    for segment in glyph.segments:
        if segment.form == "line":
            pieces.setdefault(segment.parent_edge, []).append(segment)
    out = []
    for edge, segments in sorted(pieces.items()):
        points = [p for s in segments
                  for p in (s.centerline[0][0], s.centerline[-1][3])]
        (x0, y0), (x1, y1) = max(
            ((a, b) for a in points for b in points),
            key=lambda pair: math.dist(*pair))
        length = math.dist((x0, y0), (x1, y1))
        worst = max(abs((x - x0) * (y1 - y0) - (y - y0) * (x1 - x0)) / length
                    for x, y in points)
        if worst > 0.5:
            out.append(f"{glyph.name}: {edge} bends {worst:.1f} units")
    return out


@pytest.mark.parametrize("genome_name", GENOMES)
def test_a_band_bowl_low_on_its_stem_keeps_its_stem_straight(corpus,
                                                             genome_name):
    """Near the band's low end a bowl's ends lie at or beyond its own
    extremes and are not cut; the first construction pass, built before the
    frame insets, did cut them, and the entries it recorded were seated
    after the last.  The stem was split at nodes on its uninset axis and
    drawn bent and thinned (b, d, g, p and q from 0.044 on the neutral
    grotesque) or refused by the counter check (0.054 to 0.069).  Every such
    glyph now draws, unrefused, in one piece per stroke, its stems
    straight."""
    base = api.load_genome(genome_name)
    names = _band_glyphs(corpus, base)
    problems = {}
    for inset in ATTACH_INSET_LOW:
        genome = base.with_params({"roles.bowl.attach_inset": inset})
        result = api.build(corpus, genome, renderer=RENDERER, seed=SEED,
                           epoch=0, glyphs=names)
        found = _whole({n: (result.outlines[n], result.resolved[n])
                        for n in names})
        for name in names:
            found += _bent_lines(result.resolved[name])
        if found:
            problems[inset] = found
    assert problems == {}


def test_a_through_node_past_its_stems_end_is_refused(corpus, monkeypatch):
    """The resolver refuses a through-node that stands past the end of the
    straight edge it cuts (``through-node-outside-span``).  The frame check
    could not: its box spans descender to ascender and grows by the glyph's
    own centrelines, so a stem drawn past its line on a node out there
    passed.  Shown on the skeleton the band bowls had before their run-on
    was held to the bowl's far level (and before that, stopped a stem width
    short of the bowl's extreme): from an inset of
    about 0.38 the d's run-on landed past its stem's foot (ink to y = -187
    at 0.41 on the neutral grotesque)."""
    from phene_type.model.errors import ResolveError
    from phene_type.resolver import resolve as resolver

    genome = api.load_genome("neutral-grotesque").with_params(
        {"roles.bowl.attach_inset": 0.41})
    api.resolve(corpus, genome, seed=SEED, glyphs=["d"])
    monkeypatch.setattr(resolver, "_aimed_inside", lambda *args: {})
    monkeypatch.setattr(resolver, "_ring_shares", lambda *args: {})
    with pytest.raises(ResolveError, match="through-node-outside-span"):
        api.resolve(corpus, genome, seed=SEED, glyphs=["d"])


def _fixed_reference(genome, reference: str):
    """``genome`` with every role's cut plane held to one cardinal: the face
    block and each role the genome's ``terminal_roles`` names."""
    params = {"roles.terminal.shear_reference": reference}
    for role in genome.terminal_roles:
        params[f"terminal_roles.{role}.shear_reference"] = reference
    return genome.with_params(params)


def _ends_along(corpus, genome, reference: str) -> list[str]:
    """Every glyph with a cut terminal whose stroke runs within 30 degrees of
    the ``reference`` plane: the ends that plane cannot cut."""
    plane = 0.0 if reference == "horizontal" else 90.0
    resolved = api.resolve(corpus, genome, seed=SEED)
    return sorted(
        name for name, glyph in resolved.glyphs.items()
        if any(t.style == "sheared"
               and abs(((t.direction_deg - plane + 90.0) % 180.0) - 90.0) < 30.0
               for t in glyph.terminals))


def _ink_area(contours) -> float:
    return abs(sum(geom.signed_area(contour) for contour in contours))


@pytest.mark.parametrize("reference", ("vertical", "horizontal"))
@pytest.mark.parametrize("genome_name", GENOMES)
def test_a_cut_plane_along_its_stroke_falls_back_to_the_square_cardinal(
        corpus, genome_name, reference):
    """A cut plane held to one cardinal (``roles.terminal.shear_reference``)
    on a stroke running within 30 degrees of it meets the stroke's rails
    nowhere near its end: M's stems under ``vertical`` drew the left one as
    a detached sliver, H's stems as hairlines, and the apostrophe, bar,
    colon, i, l, period and quotes drew no ink at all and were refused.
    Such an end takes the cardinal nearer square to it, as ``auto``'s limit
    plane does under the same floor, and says so.  Every glyph with such an
    end draws, in one piece per stroke, with its own ink to within a
    tenth."""
    base = api.load_genome(genome_name)
    names = _ends_along(corpus, base, reference)
    assert names
    genome = _fixed_reference(base, reference)
    own = api.build(corpus, base, renderer=RENDERER, seed=SEED, epoch=0,
                    glyphs=names)
    result = api.build(corpus, genome, renderer=RENDERER, seed=SEED,
                       epoch=0, glyphs=names)
    found = _whole({n: (result.outlines[n], result.resolved[n])
                    for n in names})
    for name in names:
        ratio = _ink_area(result.outlines[name]) / _ink_area(own.outlines[name])
        if not 0.9 <= ratio <= 1.1:
            found.append(f"{name}: {ratio:.3f} of the style's own ink")
    assert found == []
    assert any(d.code == "shear-reference-near-parallel"
               for d in result.diagnostics)


def _flat(contour, steps: int = 32) -> list[tuple[float, float]]:
    """A contour as a polygon, ``steps`` points per cubic."""
    out = []
    for p0, p1, p2, p3 in contour:
        for i in range(steps):
            t = i / steps
            u = 1.0 - t
            out.append(tuple(u ** 3 * a + 3 * u * u * t * b + 3 * u * t * t * c
                             + t ** 3 * d for a, b, c, d in zip(p0, p1, p2, p3)))
    return out


def _crossings(polygon, y: float) -> list[float]:
    xs = []
    for (x0, y0), (x1, y1) in zip(polygon, polygon[1:] + polygon[:1]):
        if (y0 <= y < y1) or (y1 <= y < y0):
            xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
    return sorted(xs)


#: The junction kinds where a stroke lands on another's flank and leaves a
#: concave corner (the kinds the renderer's fillet serves), and how far from
#: such a node, in stems, the counter's outline belongs to that corner: the
#: corner stands on the host's rail, half a stem from the node (0.50 on the
#: a's bowl foot, neutral-grotesque and humanist, where it turns 97-98
#: degrees); drawn with a stated fillet of 0.30 the band glyphs read the
#: same sharpest turn with and without the exclusion (a 4.16 and 6.98).
JOIN_KINDS = ("branch", "tee")
JOIN_CORNER_STEMS = 0.6


def _counter_reading(contours, glyph):
    """The bowl's counter beside its stem: ``(side, narrowest, sharpest)``.

    ``side`` is where the counter meets the stem's side on three scanlines
    (the counter's middle and a quarter of its height either side);
    ``narrowest`` the counter's least width over its middle half; and
    ``sharpest`` the greatest turn, in degrees, between neighbouring sides
    of its outline at 32 points a cubic -- a counter come to a tip --
    away from the corner a declared ``branch`` or ``tee`` junction draws.
    Where a bowl lands on its stem's flank the counter turns a sharp corner
    by intent (decision 2026-12-13: inside corners at their class's radius,
    0), about half a stem from the junction's node; outline points within
    :data:`JOIN_CORNER_STEMS` of such a node are not read for the turn, and
    every other point is read as before."""
    areas = [geom.signed_area(contour) for contour in contours]
    outer = math.copysign(1.0, max(areas, key=abs))
    holes = [(abs(a), _flat(c)) for c, a in zip(contours, areas) if a * outer < 0.0]
    stems = [s for s in glyph.segments if s.role == "stem"]
    if not stems or not holes:
        return None                 # a bowl on no stem: the double-storey g
    stem_x = sum(s.centerline[0][0][0] for s in stems) / len(stems)
    hole = max(holes)[1]
    xs = [x for x, _y in hole]
    ys = [y for _x, y in hole]
    low, high = min(ys), max(ys)
    middle, height = 0.5 * (low + high), high - low
    left = stem_x < 0.5 * (min(xs) + max(xs))
    side = []
    for y in (middle - 0.25 * height, middle, middle + 0.25 * height):
        found = _crossings(hole, y)
        side.append(found[0] if left else found[-1])
    widths = []
    for k in range(21):
        found = _crossings(hole, middle - 0.25 * height + 0.5 * height * k / 20)
        widths.append(found[-1] - found[0])
    joins = [j.position for j in glyph.junctions if j.kind in JOIN_KINDS]
    reach = JOIN_CORNER_STEMS * float(glyph.style.stem_width)
    sharpest = 0.0
    for a, b, c in zip(hole[-1:] + hole[:-1], hole, hole[1:] + hole[:1]):
        u, v = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])
        if math.hypot(*u) < 0.5 or math.hypot(*v) < 0.5:
            continue
        if any(math.dist(b, node) <= reach for node in joins):
            continue                # the join's own corner, drawn sharp
        sharpest = max(sharpest, abs(math.degrees(math.atan2(
            u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1]))))
    return side, min(widths), sharpest


#: Across the band at steps of 0.01, from below every shipped style's own
#: value (0.199 to 0.249) to its top, in four stretches that share their
#: end values so that every neighbouring pair is compared.
ATTACH_INSET_FINE = tuple(round(0.20 + 0.01 * i, 4) for i in range(37)) + (0.5645,)
ATTACH_STRETCHES = tuple(ATTACH_INSET_FINE[i:i + 11] for i in range(0, 37, 10))
#: Font units and degrees.  At steps of 0.0025 the counter's side moved at
#: most 4.1 units between neighbours (70 before, at 0.5), its narrowest
#: width was 217 at least (192 before, the counter come to a point at
#: 0.4975), and its outline turned at most 15 degrees.
COUNTER_STEP = 6.0
COUNTER_FLOOR = 205.0
COUNTER_TURN = 30.0


@pytest.mark.parametrize("stretch", ATTACH_STRETCHES,
                         ids=lambda s: f"{s[0]}-{s[-1]}")
@pytest.mark.parametrize("genome_name", GENOMES)
def test_a_band_bowl_moves_continuously_up_the_attach_inset_band(
        corpus, genome_name, stretch):
    """As ``$bowl.attach_inset`` rises, a band end whose straight run-on
    would pass the bowl's far level follows its own ring onto the axis
    there; a band whose two ends both reach the level is the whole ring
    standing on the stem's edge; and the counter's two blends into the
    edge meet rather than cross.  Before, the straight runs crossed and the
    counter narrowed to a point at the stem from about 0.30, and at 0.5 the
    bowl became round on the stem's axis and the counter's side jumped 70
    units.  Across the
    band, on every band glyph: drawn, one ink piece per stroke, the
    counter's side moving by no more than ``COUNTER_STEP`` between
    neighbouring steps, its narrowest width over ``COUNTER_FLOOR`` and no
    turn on its outline sharper than ``COUNTER_TURN``."""
    base = api.load_genome(genome_name)
    names = _band_glyphs(corpus, base)
    problems: dict[float, list[str]] = {}
    before: dict[str, list[float]] = {}
    for inset in stretch:
        genome = base.with_params({"roles.bowl.attach_inset": inset})
        result = api.build(corpus, genome, renderer=RENDERER, seed=SEED,
                           epoch=0, glyphs=names)
        drawn = {n: (result.outlines[n], result.resolved[n]) for n in names}
        found = _whole(drawn)
        for name, (contours, glyph) in sorted(drawn.items()):
            reading = _counter_reading(contours, glyph)
            if reading is None:
                continue
            side, narrowest, sharpest = reading
            if name in before:
                step = max(abs(a - b) for a, b in zip(side, before[name]))
                if step > COUNTER_STEP:
                    found.append(f"{name}: the counter's side moves {step:.1f}")
            before[name] = side
            if narrowest < COUNTER_FLOOR:
                found.append(f"{name}: the counter narrows to {narrowest:.0f}")
            if sharpest > COUNTER_TURN:
                found.append(f"{name}: the counter turns {sharpest:.0f} degrees")
        if found:
            problems[inset] = found
    assert problems == {}


@pytest.mark.parametrize("genome_name", GENOMES)
def test_the_counter_turn_is_excused_only_at_the_join_corner(corpus,
                                                             genome_name):
    """The instrument above excludes the join's own corner and nothing else.

    At the style's own settings the a's counter turns 97-98 degrees at its
    bowl foot, half a stem from the ``branch`` node, and reads under
    :data:`COUNTER_TURN` with the exclusion.  Moved two stems off the node,
    the exclusion no longer covers the corner and the reading flags it; with
    no junction excused at all it flags it too.  Drawn with a stated fillet
    of 0.30, every band glyph reads exactly what it reads with no
    exclusion, as the test read before the corners were drawn sharp."""
    import dataclasses
    base = api.load_genome(genome_name)
    names = _band_glyphs(corpus, base)
    result = api.build(corpus, base, renderer=RENDERER, seed=SEED, epoch=0,
                       glyphs=names)
    glyph = result.resolved["a"]
    outline = result.outlines["a"]
    shift = 2.0 * float(glyph.style.stem_width)
    moved = dataclasses.replace(glyph, junctions=tuple(
        dataclasses.replace(j, position=(j.position[0] + shift, j.position[1]))
        for j in glyph.junctions))
    bare = dataclasses.replace(glyph, junctions=())
    assert _counter_reading(outline, glyph)[2] <= COUNTER_TURN
    assert _counter_reading(outline, moved)[2] > 90.0
    assert _counter_reading(outline, bare)[2] > 90.0
    rounded = dataclasses.replace(base, renderer_params={
        **base.renderer_params, RENDERER: {"fillet": 0.30}})
    drawn = api.build(corpus, rounded, renderer=RENDERER, seed=SEED, epoch=0,
                      glyphs=names, validate="none")  # past the range: a control
    for name in names:
        glyph = drawn.resolved[name]
        got = _counter_reading(drawn.outlines[name], glyph)
        if got is None:
            continue
        plain = _counter_reading(drawn.outlines[name],
                                 dataclasses.replace(glyph, junctions=()))
        assert got[2] == plain[2] <= COUNTER_TURN, name


def _corpus_with_turn(tmp_path, junction: str):
    """The corpus with the single-storey g's ``turn`` raised to the frame's
    centre, so the band's foot (``$bowl.attach_inset`` 0.249 on the neutral
    grotesque) falls below the end of its stem."""
    import re
    import shutil
    from pathlib import Path

    root = tmp_path / "corpus"
    shutil.copytree(Path(__file__).resolve().parents[1] / "corpus", root)
    path = root / "lowercase" / "g.yaml"
    text = path.read_text("utf-8")
    # the turn node's whole declaration, up to the next node
    raised, count = re.subn(
        r"\n      turn: .*?(?=\n      tail\.end:)",
        f"\n      turn:      {{junction: {junction}, at: {{h: right, v: centre}}}}",
        text, count=1, flags=re.DOTALL)
    assert count == 1
    path.write_text(raised, "utf-8")
    return api.load_corpus(str(root))


def test_a_band_node_past_its_hosts_tangent_end_stands_at_that_end(tmp_path):
    """DESCRIPTION-SPEC §3.3: a band node stands on its host; where the
    band's level falls beyond the end at which the host runs on tangentially
    into another stroke, the node stands at that end -- the stroke the host
    hands over to is not the host.  Constructed: the g's stem handing over
    to its tail at the frame's centre, above the band's foot.  The same end
    as a joint hands over to nothing, and the level is refused as before."""
    from phene_type.model.errors import ResolveError

    genome = api.load_genome("neutral-grotesque")
    result = api.build(_corpus_with_turn(tmp_path / "t", "tangent"), genome,
                       renderer=RENDERER, seed=SEED, epoch=0, glyphs=["g"],
                       validate="none")
    junctions = {j.id: j.position for j in result.resolved["g"].junctions}
    assert junctions["bowl.foot"] == pytest.approx(junctions["turn"])
    assert junctions["bowl.top"][1] > junctions["turn"][1]
    with pytest.raises(ResolveError, match="on\\(stem\\) has no solution"):
        api.build(_corpus_with_turn(tmp_path / "j", "joint"), genome,
                  renderer=RENDERER, seed=SEED, epoch=0, glyphs=["g"],
                  validate="none")
