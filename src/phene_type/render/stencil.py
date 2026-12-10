"""The stencil renderer: the grotesque letter, every closed counter cut open.

A showcase renderer (``docs/RENDERERS.md`` §8 and §11).  A physical stencil
cannot hold an island, so this draws the standard filled sans letter that
:mod:`phene_type.render.grotesque` draws and then cuts **bridges** -- narrow
vertical slots -- through the ink that walls each closed counter in, until the
outline encloses nothing at all.

The rule it draws by, read from geometry alone:

1. **Body.**  The grotesque outline, unchanged.  A glyph whose description
   declares no closed counter is returned exactly as grotesque draws it.
2. **Which hole.**  Every closed counter is a hole in that outline (hygiene
   holds grotesque to it).  A counter's own record finds it: the boundary
   walk (``Counter.boundary``, the stretches of centreline that line the
   counter) is a polygon round the hole, and the hole it holds is the one the
   counter owns.  A hole no walk claims -- a description whose walk does not
   close round its own counter -- is still opened, because the claim this
   renderer makes is that nothing is enclosed.
3. **Where the slot goes.**  At the hole's horizontal middle: the ink straight
   above the hole there is its top wall, the ink straight below its bottom
   wall, which on a bowl are its highest and lowest points.  ``bridges``
   chooses which walls are cut.
4. **How long.**  From the local wall, never a blanket reach: the slot runs
   from inside the hole, through the wall, and a quarter stem past the wall's
   far face (less where the next stroke out is nearer), so it cuts clean
   through the wall it targets and never nicks a stroke further out.  Its
   ends are read at five verticals across its width, so a wall that slopes or
   bends inside the slot is still cut through.
5. **Shared walls.**  When the far side of a wall is another closed counter --
   the waist of a two-storey letter -- the two counters share that wall and
   it is cut once, at the middle of the stretch the two holes have in
   common, not twice.
6. **How wide.**  ``bridge`` × the stem width (default 0.45), narrowed to
   half the hole's own width where the hole is narrower than that, so a slot
   never bites into the walls beside it.
7. **Not on a junction.**  A slot on or within half a stem of a junction
   where strokes meet (any kind but ``tangent``, a smooth continuation) would
   split the join -- an apex, a tee, a crossing -- into slivers.  It is left
   uncut wherever every hole still reaches the outside through the slots that
   remain.  Both cases occur: A's top slot, narrowed to the apex's own width,
   runs up through the apex node itself, so A keeps only its bar cut; B's and
   R's waist slots, and the ampersand's, pass a junction a quarter stem or
   less to one side, so those waists stay whole.

Each counter is then open to the outside or to a counter that is, so the
renderer states ``closed_counters=0`` on every glyph under
``Relaxations(topology="declared")`` and hygiene's raster count verifies it
independently.  The renderer only removes ink, so it reaches no further than
grotesque does and declares no ``ink_reach`` (measured: the cut outline's
reach past the frame equals grotesque's on every shipped genome).

Options, from ``renderer_params`` keyed ``stencil`` or the constructor (the
constructor wins; :mod:`phene_type.render.options`): ``bridge`` (slot width
in stems, default 0.45, at least :data:`BRIDGE_MIN_STEMS`) and ``bridges``
(``"both"``, ``"top"`` or ``"bottom"``: which walls of each counter are cut).
"""

from __future__ import annotations

from typing import Mapping, Sequence

import numpy as np

from phene_type.evaluate.raster import flatten_contours
from phene_type.model.resolved import Counter, ResolvedGlyph, Segment
from phene_type.render import geom, grotesque
from phene_type.render import options as _options
from phene_type.render.base import (
    Contour, Point, Relaxations, RenderedGlyph, Renderer,
)
from phene_type.render.profiles import DEFAULT_BAND, from_contours
from phene_type.resolver.geometry import cubic_point

__all__ = ["BRIDGE_MIN_STEMS", "BRIDGE_STEMS", "BRIDGES", "OPTIONS",
           "StencilRenderer", "render", "slots"]

#: Slot width as a fraction of the stem width.
BRIDGE_STEMS = 0.45
#: The narrowest ``bridge`` accepted, in stems.  A slot is dropped when it
#: is a unit wide or less, which at a 80-unit stem is about 0.012 stems, and
#: one just above that is too narrow for the raster count to see through:
#: 0.02 leaves counters closed on every shipped genome, 0.05 opens them all.
BRIDGE_MIN_STEMS = 0.05
#: The options, constructor keywords and ``renderer_params`` keys alike.
OPTIONS = ("bridge", "bridges")
#: The values ``bridges`` may take: which walls of each counter are cut.
BRIDGES = ("both", "top", "bottom")
#: How far past a wall's far face the slot runs, in stems (§4 of the rule).
_OVERRUN_STEMS = 0.25
#: How far into the hole the slot starts, in stems.
_INSET_STEMS = 0.15
#: The widest a slot may be, as a fraction of the hole's width.
_HOLE_SHARE = 0.5
#: Verticals read across a slot's width.
_PROBES = 5
#: How near a junction a slot may come before it counts as landing on it,
#: in stems (§7 of the rule).
_JUNCTION_STEMS = 0.5
#: Junction kinds that are a smooth continuation of one stroke, not a meeting.
_SMOOTH_JUNCTIONS = ("tangent",)
#: Samples per counter boundary span.
_WALK_SAMPLES = 24


# ---------------------------------------------------------------------------
# geometry
# ---------------------------------------------------------------------------

def _centre_point(segment: Segment, u: float) -> Point:
    """The resolved centreline at parameter ``u`` over its whole length."""
    cubics = segment.centerline
    count = len(cubics)
    scaled = min(max(u, 0.0), 1.0) * count
    index = min(int(scaled), count - 1)
    return cubic_point(cubics[index], scaled - index)


def _walk(counter: Counter, segments: Mapping[str, Segment]) -> np.ndarray:
    """The counter's boundary walk on the centreline, as a polygon."""
    points: list[Point] = []
    for span in counter.boundary:
        segment = segments.get(span.segment)
        if segment is None or not segment.centerline:
            continue
        for step in range(_WALK_SAMPLES + 1):
            u = span.t0 + (span.t1 - span.t0) * step / _WALK_SAMPLES
            points.append(_centre_point(segment, u))
    return np.asarray(points, dtype=float).reshape(-1, 2)


def _inside(polygon: np.ndarray, point: Point) -> bool:
    """Even-odd point-in-polygon test."""
    if len(polygon) < 3:
        return False
    x, y = point
    xs, ys = polygon[:, 0], polygon[:, 1]
    xn, yn = np.roll(xs, -1), np.roll(ys, -1)
    straddle = (ys > y) != (yn > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        cross = xs + (y - ys) * (xn - xs) / (yn - ys)
    return bool(np.count_nonzero(straddle & (x < cross)) % 2)


def _crossings(polygons: Sequence[np.ndarray], x: float) -> list[float]:
    """Sorted heights where the vertical line ``x`` crosses the polygons."""
    found: list[float] = []
    for polygon in polygons:
        xs, ys = polygon[:, 0], polygon[:, 1]
        xn, yn = np.roll(xs, -1), np.roll(ys, -1)
        straddle = (xs > x) != (xn > x)
        if not np.any(straddle):
            continue
        t = (x - xs[straddle]) / (xn[straddle] - xs[straddle])
        found.extend((ys[straddle] + t * (yn[straddle] - ys[straddle])).tolist())
    return sorted(found)


def _interior_point(polygon: np.ndarray) -> Point:
    """A point inside a simple polygon: the middle of its widest chord
    on the horizontal through its vertical middle."""
    y = 0.5 * (float(polygon[:, 1].min()) + float(polygon[:, 1].max()))
    xs = sorted(_crossings([polygon[:, ::-1]], y))
    best = (0.0, float(polygon[:, 0].mean()))
    for a, b in zip(xs[0::2], xs[1::2]):
        if b - a > best[0]:
            best = (b - a, 0.5 * (a + b))
    return (best[1], y)


class _Hole:
    """One hole of the body outline, with what the slots need to read."""

    def __init__(self, polygon: np.ndarray) -> None:
        self.polygon = polygon
        self.left = float(polygon[:, 0].min())
        self.right = float(polygon[:, 0].max())
        self.point = _interior_point(polygon)

    def span_at(self, x: float) -> tuple[float, float] | None:
        """The hole's lowest and highest point on the vertical ``x``."""
        ys = _crossings([self.polygon], x)
        if len(ys) < 2:
            return None
        return ys[0], ys[-1]

    def width_at(self, y: float) -> float:
        xs = _crossings([self.polygon[:, ::-1]], y)
        return xs[-1] - xs[0] if len(xs) >= 2 else 0.0


def _wall(ink: Sequence[np.ndarray], x: float, face: float, up: bool
          ) -> tuple[float, float | None] | None:
    """The wall that starts at ``face`` on the vertical ``x``, read outward.

    Returns the far face of that wall and where the next ink beyond it starts
    (``None`` when nothing does).
    """
    ys = _crossings(ink, x)
    if not ys:
        return None
    if up:
        beyond = [y for y in ys if y > face + 1e-6]
        if not beyond:
            return None
        return beyond[0], (beyond[1] if len(beyond) > 1 else None)
    below = [y for y in ys if y < face - 1e-6]
    if not below:
        return None
    return below[-1], (below[-2] if len(below) > 1 else None)


def _rectangle(x0: float, x1: float, y0: float, y1: float) -> Contour:
    corners = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    return geom.orient_ccw(tuple(
        geom.line_cubic(corners[i], corners[(i + 1) % 4]) for i in range(4)))


def _slot(hole: _Hole, ink: Sequence[np.ndarray], x: float, half: float,
          up: bool, stem: float) -> tuple[Contour, float, float] | None:
    """The slot through ``hole``'s top (``up``) or bottom wall at ``x``.

    Returns the slot and the height range it spans; ``None`` when the hole
    does not reach the vertical.
    """
    centre = hole.span_at(x)
    if centre is None:
        return None
    # narrow the slot to the hole where the hole is the narrower: read the
    # hole's width a little inside the face the slot leaves through
    face = centre[1] if up else centre[0]
    inward = -1.0 if up else 1.0
    probe_y = face + inward * _INSET_STEMS * stem
    half = min(half, 0.5 * _HOLE_SHARE * max(hole.width_at(probe_y), 0.0))
    if half <= 0.5:
        return None
    inner: list[float] = []
    outer: list[float] = []
    limits: list[float] = []
    for index in range(_PROBES):
        px = x - half + 2.0 * half * index / (_PROBES - 1)
        span = hole.span_at(px)
        if span is None:
            continue
        hole_face = span[1] if up else span[0]
        wall = _wall(ink, px, hole_face, up)
        if wall is None:
            continue
        far, next_ink = wall
        inner.append(hole_face)
        outer.append(far)
        if next_ink is not None:
            limits.append(next_ink)
    if not outer:
        return None
    overrun = _OVERRUN_STEMS * stem
    if up:
        start = min(inner) - _INSET_STEMS * stem
        end = max(outer) + overrun
        if limits:
            end = max(min(end, 0.5 * (max(outer) + min(limits))),
                      max(outer) + 1.0)
        lo, hi = start, end
    else:
        start = max(inner) + _INSET_STEMS * stem
        end = min(outer) - overrun
        if limits:
            end = min(max(end, 0.5 * (min(outer) + max(limits))),
                      min(outer) - 1.0)
        lo, hi = end, start
    return _rectangle(x - half, x + half, lo, hi), lo, hi


def _holes(contours: Sequence[Contour]) -> list[tuple[Contour, _Hole]]:
    """The body's holes: its clockwise contours (hygiene's direction rule)."""
    out: list[tuple[Contour, _Hole]] = []
    for contour in contours:
        if geom.signed_area(contour) >= 0.0:
            continue
        polygons = flatten_contours([contour], flatness=0.25)
        if polygons:
            out.append((contour, _Hole(np.asarray(polygons[0], dtype=float))))
    return out


def _owner(holes: Sequence[_Hole], point: Point) -> int | None:
    for index, hole in enumerate(holes):
        if _inside(hole.polygon, point):
            return index
    return None


# ---------------------------------------------------------------------------
# the rule
# ---------------------------------------------------------------------------

def slots(glyph: ResolvedGlyph, body: Sequence[Contour], *,
          bridge: float = BRIDGE_STEMS, bridges: str = "both"
          ) -> tuple[Contour, ...]:
    """The bridge slots that open every closed counter of ``body``."""
    if bridges not in BRIDGES:
        raise ValueError(
            f"stencil bridges must be one of {', '.join(map(repr, BRIDGES))}, "
            f"not {bridges!r}")
    stem = float(glyph.style.stem_width)
    found = _holes(body)
    if not found:
        return ()
    holes = [hole for _, hole in found]
    ink = [np.asarray(p, dtype=float)
           for p in flatten_contours(body, flatness=0.25)]

    # §2: each closed counter claims the hole its boundary walk holds; any
    # hole left unclaimed is opened all the same
    segments = {segment.id: segment for segment in glyph.segments}
    order: list[int] = []
    for counter in glyph.counters:
        if counter.type != "closed":
            continue
        walk = _walk(counter, segments)
        for index, hole in enumerate(holes):
            if index not in order and _inside(walk, hole.point):
                order.append(index)
                break
    order.extend(index for index in range(len(holes)) if index not in order)

    walls = (True, False) if bridges == "both" else ((bridges == "top"),)
    half = 0.5 * bridge * stem
    found_slots: list[tuple[Contour, tuple[int, ...], tuple[float, ...]]] = []
    shared: set[tuple[int, int]] = set()
    for index in order:
        hole = holes[index]
        middle = 0.5 * (hole.left + hole.right)
        for up in walls:
            first = _slot(hole, ink, middle, half, up, stem)
            if first is None:
                continue
            served: tuple[int, ...] = (index,)
            _, lo, hi = first
            beyond = hi + 1.0 if up else lo - 1.0
            # §5: a wall whose far side is another hole is shared, cut once
            # at the middle of the stretch the two holes have in common
            other = _owner(holes, (middle, beyond))
            if other is not None and other != index:
                key = (min(index, other), max(index, other))
                if key in shared:
                    continue
                shared.add(key)
                served = key
                common = (max(hole.left, holes[other].left),
                          min(hole.right, holes[other].right))
                if common[1] > common[0]:
                    middle_common = 0.5 * (common[0] + common[1])
                    again = _slot(hole, ink, middle_common, half, up, stem)
                    if again is not None:
                        first = again
            found_slots.append((first[0], served, _bounds(first[0])))

    # §7: a slot that lands on a junction -- an apex, a tee, a crossing --
    # splits the join into slivers, so it is left uncut wherever every hole
    # still reaches the outside through the slots that remain.  A `tangent`
    # junction is a smooth continuation, not a meeting in the ink.
    reach = _JUNCTION_STEMS * stem
    joins = [junction.position for junction in glyph.junctions
             if junction.kind not in _SMOOTH_JUNCTIONS]
    kept = list(range(len(found_slots)))
    for number, (_, served, box) in enumerate(found_slots):
        x0, y0, x1, y1 = box
        if not any(x0 - reach <= jx <= x1 + reach and y0 - reach <= jy <= y1 + reach
                   for jx, jy in joins):
            continue
        rest = [found_slots[k][1] for k in kept if k != number]
        if _all_open(len(holes), rest):
            kept.remove(number)
    return tuple(found_slots[k][0] for k in kept)


def _all_open(count: int, served: Sequence[tuple[int, ...]]) -> bool:
    """Whether every hole reaches the outside through ``served``'s slots.

    A slot serving one hole opens it to the outside; a slot serving two joins
    them, so a hole is open when a chain of slots leads from it outside.
    """
    open_ = {pair[0] for pair in served if len(pair) == 1}
    grew = True
    while grew:
        grew = False
        for pair in served:
            if len(pair) == 2 and (pair[0] in open_) != (pair[1] in open_):
                open_.update(pair)
                grew = True
    return len(open_) == count


def _bounds(contour: Contour) -> tuple[float, float, float, float]:
    xs = [point[0] for cubic in contour for point in cubic]
    ys = [point[1] for cubic in contour for point in cubic]
    return min(xs), min(ys), max(xs), max(ys)


def _bridge(value: object) -> float:
    return _options.number("stencil", "bridge", value,
                           minimum=BRIDGE_MIN_STEMS)


def _bridges(value: object) -> str:
    if not isinstance(value, str) or value not in BRIDGES:
        raise ValueError(
            f"stencil: bridges must be one of {', '.join(map(repr, BRIDGES))}, "
            f"not {value!r}")
    return value


def render(glyph: ResolvedGlyph, *, bridge: float | None = None,
           bridges: str | None = None,
           tolerance: float = grotesque.DEFAULT_TOLERANCE,
           band: Sequence[float] = DEFAULT_BAND) -> RenderedGlyph:
    """Render one resolved glyph as a stencil."""
    from phene_type import hygiene

    body = grotesque.render(glyph, tolerance=tolerance, band=band)
    if not any(counter.type == "closed" for counter in glyph.counters):
        return RenderedGlyph(name=body.name, contours=body.contours,
                             advance=body.advance, profiles=body.profiles,
                             closed_counters=0)
    raw = _options.read("stencil", {"bridge": bridge, "bridges": bridges},
                        glyph.style.renderer_params)
    width = _bridge(raw.get("bridge", BRIDGE_STEMS))
    which = _bridges(raw.get("bridges", "both"))
    cuts = slots(glyph, body.contours, bridge=width, bridges=which)
    contours = tuple(body.contours)
    if cuts:
        contours = geom.canonical_order(grotesque._substantial(
            hygiene.normalize_directions(hygiene.difference(
                geom.canonical_order(contours), geom.canonical_order(cuts)))))
    return RenderedGlyph(
        name=body.name,
        contours=contours,
        advance=body.advance,
        profiles=from_contours(contours, glyph.frame, band=band),
        closed_counters=0,
    )


class StencilRenderer(Renderer):
    """Grotesque cut by bridges so that no counter is closed (showcase)."""

    name = "stencil"
    tier = "showcase"
    #: the drawing deliberately encloses nothing where the description
    #: declares closed counters, and states 0 on every glyph
    relaxes = Relaxations(topology="declared")

    def __init__(self, *, bridge: float | None = None,
                 bridges: str | None = None,
                 tolerance: float = grotesque.DEFAULT_TOLERANCE,
                 band: Sequence[float] = DEFAULT_BAND,
                 **unknown: object) -> None:
        _options.check_keys("stencil", unknown, OPTIONS)
        self.bridge = None if bridge is None else _bridge(bridge)
        self.bridges = None if bridges is None else _bridges(bridges)
        self.tolerance = float(tolerance)
        self.band = (float(band[0]), float(band[1]))

    def render(self, glyph: ResolvedGlyph) -> RenderedGlyph:
        return render(glyph, bridge=self.bridge, bridges=self.bridges,
                      tolerance=self.tolerance, band=self.band)
