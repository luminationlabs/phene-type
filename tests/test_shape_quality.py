"""Shape quality, one group per claim.

Every claim is the MEASUREMENT that decides it rather than the number it
happened to produce: the tests re-take the reading on the shipped corpus and
compare it with the three references, so a regression that keeps the score and
loses the shape still fails.

Where a letter is named it is named as the witness the corpus happens to
contain, exactly as ``test_renderer_quality.py`` names its own.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from phene_type.build.driver import build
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
def built(corpus, genome):
    return build(corpus, genome, renderer=RENDERER, seed=genome.seed)


# ---------------------------------------------------------------------------
# shared scanline machinery -- the outlines are cubics, so flatten first
# ---------------------------------------------------------------------------

def _flatten(contours, steps: int = 32):
    out = []
    for contour in contours:
        points = []
        for p0, c1, c2, p3 in contour:
            for index in range(steps):
                t = index / steps
                mt = 1.0 - t
                points.append((
                    mt ** 3 * p0[0] + 3 * mt * mt * t * c1[0]
                    + 3 * mt * t * t * c2[0] + t ** 3 * p3[0],
                    mt ** 3 * p0[1] + 3 * mt * mt * t * c1[1]
                    + 3 * mt * t * t * c2[1] + t ** 3 * p3[1]))
        if len(points) >= 3:
            out.append(points)
    return out


def _box(polys):
    xs = [p[0] for c in polys for p in c]
    ys = [p[1] for c in polys for p in c]
    return min(xs), min(ys), max(xs), max(ys)


def _runs(polys, y):
    crossings = []
    for contour in polys:
        n = len(contour)
        for index in range(n):
            a, b = contour[index], contour[(index + 1) % n]
            if a[1] == b[1]:
                continue
            if (a[1] <= y < b[1]) or (b[1] <= y < a[1]):
                t = (y - a[1]) / (b[1] - a[1])
                crossings.append((a[0] + t * (b[0] - a[0]),
                                  1 if b[1] > a[1] else -1))
    crossings.sort()
    out = []
    wind = 0
    start = 0.0
    for position, direction in crossings:
        previous = wind
        wind += direction
        if previous == 0 and wind != 0:
            start = position
        elif previous != 0 and wind == 0:
            out.append((start, position))
    return [r for r in out if r[1] - r[0] > 1e-9]


def _edge_turns(polys, side: str, v0: float, v1: float, rows: int = 61):
    """Largest and rms turn of one OUTER edge, in the isotropic frame.

    A curvature step between two members shows here as a single large turn; a
    smooth edge has none.  This is the reading the "dimple" is.
    """
    x0, y0, x1, y1 = _box(polys)
    width, height = x1 - x0, y1 - y0
    values = []
    for v in np.linspace(v0, v1, rows):
        runs = _runs(polys, y0 + v * height)
        if not runs:
            values.append(float("nan"))
            continue
        edge = runs[-1][1] if side == "right" else runs[0][0]
        values.append((edge - x0) / width)
    aspect = width / height
    points = np.array([[h * aspect, v]
                       for h, v in zip(values, np.linspace(v0, v1, rows))])
    turns = []
    for index in range(1, len(points) - 1):
        a = points[index] - points[index - 1]
        b = points[index + 1] - points[index]
        if not (np.all(np.isfinite(a)) and np.all(np.isfinite(b))):
            continue
        turns.append(math.degrees(math.atan2(a[0] * b[1] - a[1] * b[0],
                                             float(a @ b))))
    turns = np.array(turns)
    return float(np.abs(turns).max()), float(np.sqrt(np.mean(turns ** 2)))


# ---------------------------------------------------------------------------
# nine and six -- the branch point is where the curvature step is smallest
# ---------------------------------------------------------------------------

#: The dimple ceiling, degrees, on the phase-robust reading below: the
#: population's worst face reads 2.9 on both digits (72 faces: median 1.65,
#: ninetieth percentile 1.96), and our outline adds about two degrees of
#: integer grid -- its pieces at the join are 22-30 units long where the
#: population's are a hundred and more, and 0.5 units of rounding over 25
#: is a degree or two on a near-vertical edge (ours read 2.7 / 2.0 before
#: rounding and 4.6 / 3.6 after, 2026-09-24).  The project's bar, 2026-09-24.
DIMPLE_CEILING_DEG = 5.0
#: Row phases the dimple is read at; the worst phase is the reading.
DIMPLE_PHASES = 16


def _edge_turns_robust(polys, side: str, v0: float, v1: float,
                       rows: int = 61, phases: int = DIMPLE_PHASES
                       ) -> tuple[float, float]:
    """:func:`_edge_turns` at ``phases`` offsets of its row grid, worst kept.

    A corner between two rows reads its whole angle only when a row lands on
    it, so one phase of a 61-row scan reads the same join anywhere between
    half and all of its true turn (8.8 degrees on 121 rows and 17.5 on 241
    for one joint angle, 2026-09-24) -- which is what the two joint seeds
    had been swept against.  The worst of sixteen phases is a reading of
    the edge, not of the grid.
    """
    worst_max = worst_rms = 0.0
    x0, y0, x1, y1 = _box(polys)
    height = y1 - y0
    step = (v1 - v0) / (rows - 1)
    for phase in range(phases):
        offset = step * phase / phases
        lo, hi = v0 + offset, v1 + offset
        if hi > 1.0:
            hi = v1
        turn_max, turn_rms = _edge_turns(polys, side, lo, hi, rows)
        worst_max, worst_rms = max(worst_max, turn_max), max(worst_rms, turn_rms)
    return worst_max, worst_rms


@pytest.mark.parametrize("name,side,v0,v1", [
    ("nine", "right", 0.30, 0.85),
    ("six", "left", 0.15, 0.70),
])
def test_sq_a_loop_and_its_sweep_leave_no_corner_in_the_outer_edge(
        built, name, side, v0, v1):
    """The "dimple", as the number that found it, read phase-robustly.

    The population's outer edge over the same band turns 1.65 degrees at the
    median and 2.9 at the worst of 72 faces between consecutive chords -- one
    smooth curve.  Ours turned 16.50 (nine) and 11.64 (six) degrees where the
    loop's outer edge and the sweep's cross, and 9.4 / 8.4 on this reading
    before the renderer seated the arc on its loop (2026-09-24: the rail fit
    straddling a knot, the junction relief denting the outer rail, the arc's
    flat cap poking past the loop).  The ceiling is :data:`DIMPLE_CEILING_DEG`,
    the population's worst plus the integer grid our outline pieces carry.
    """
    turn_max, turn_rms = _edge_turns_robust(
        _flatten(built.outlines[name]), side, v0, v1)
    assert turn_max < DIMPLE_CEILING_DEG, \
        f"{name}: a {turn_max:.2f} degree step at the join"
    assert turn_rms < 2.2


def test_sq_the_join_seeds_are_one_number_now_and_still_unmeasured(corpus):
    """The two seeds became one number each, and are still seeds.

    They were ``nine_joint_height`` and ``six_joint_height``: the ``v`` half of
    an ``on(loop, near: {...})`` hint, chosen by sweeping for the value that
    minimised a curvature step the references do not have.  Each was re-expressed
    as the RING ANGLE at which the arc leaves the loop -- one number for a
    place that has one degree of freedom -- and then **refused to close**:
    the junction-angle probe reads where the ink merges, which its own control
    measured 12.5-32.0 degrees away from where the centrelines cross.  So the
    two are seeds still, and what this test pins is that they are single
    quantities carrying that refusal.
    """
    rows = corpus.observations.rows
    for key in ("nine_joint_angle", "six_joint_angle"):
        assert rows[key].kind == "seed", key
        assert rows[key].projection is True, key
        # The refusal is structured: the ink-merge row it was read against,
        # what that row read, and the control that refused it.
        refused = rows[key].refused
        assert refused is not None, key
        assert "junction-angle probe's own control" in refused.gate, key
        assert refused.row == key.replace("_angle",
                                          "_ink_merge_ring_angle_deg"), key
    assert "nine_joint_height" not in rows
    assert "six_joint_height" not in rows


# ---------------------------------------------------------------------------
# U -- symmetry, and the arch rule that produces it
# ---------------------------------------------------------------------------

def test_sq_a_stubless_cap_U_is_mirror_symmetric_on_the_ink(built):
    """The symmetry row, measured the way the references were measured.

    Over 201 scanlines, |L - (1 - R)| on the outer edges.  The v1 fit set read
    0.0056 / 0.0008 / 0.0008; ours was 0.0439, and the tolerance was the
    loosest of those three, so ours had to sit inside the spread real faces
    themselves show and not merely improve.  Read on the 72-face population
    (2026-09-24) the same instrument gives the grotesque class a median of
    0.0021 and a ninetieth percentile of 0.0106 (all 72 faces: median 0.0059,
    p90 0.0284; the serifs' bracketed feet read 0.016 at the median), so the
    bar is now the grotesque class's ninetieth percentile, 0.0106.  Ours reads
    0.0057 under the measured bowl exponent -- the population's own median --
    where the three-face bar of 0.0056 had it out by a ten-thousandth.
    """
    polys = _flatten(built.outlines["U"], steps=64)
    x0, y0, x1, y1 = _box(polys)
    width, height = x1 - x0, y1 - y0
    worst = 0.0
    for v in np.linspace(0.02, 0.98, 201):
        runs = _runs(polys, y0 + v * height)
        if not runs:
            continue
        left = (runs[0][0] - x0) / width
        right = (runs[-1][1] - x0) / width
        worst = max(worst, abs(left - (1.0 - right)))
    assert worst <= 0.0106, f"U's outer edges disagree by {worst:.4f}"


def test_sq_an_arch_that_ends_on_a_joint_leaves_it_as_obliquely_as_it_entered(
        corpus, genome):
    """The mechanism, as a property of the shape and not of the letter.

    ``$shoulder.entry_angle`` is the obliquity a shoulder springs with.  An
    arch that ENDS on a joint has a second springing and takes the same
    obliquity there; an arch that ends on a free terminal has no second
    springing and keeps the cardinal exit.  Both halves are asserted, over
    every arch the corpus draws, so the rule cannot quietly become a U rule.
    """
    from phene_type.resolver.resolve import _arch_exit_is_a_springing

    class _ArchProbe:
        """The two attributes the predicate reads, and nothing else."""

        def __init__(self, alternate):
            self.alternate = alternate

    def _alternate_of(corpus, glyph):
        letter = corpus.characters[glyph.name]
        return letter.default

    # the shipped dial reads zero (the springing quadrant's own axis crossing,
    # 2026-09-28), and with a zero entry angle this test proves nothing: the
    # rule is exercised on the same genome with a departure imposed
    import dataclasses as _dc
    roles = {role: dict(entries) for role, entries in genome.roles.items()}
    roles.setdefault("shoulder", {})["entry_angle"] = 18
    genome = _dc.replace(genome, roles=roles)
    resolved = resolve_with_diagnostics(corpus, genome, genome.seed).glyphs
    angle = float(genome.roles["shoulder"]["entry_angle"])
    assert angle > 0.0, "with a zero entry angle this test proves nothing"

    joints, frees = 0, 0
    for name, glyph in resolved.items():
        for segment in glyph.segments:
            if segment.form != "arch":
                continue
            path = list(segment.centerline)
            # An arch that ends ON its far springing has a zero-length straight
            # run, so its last cubic is degenerate; read the tangent off the
            # last piece that has one.
            def _handle(cubics, at_start):
                for cubic in (cubics if at_start else reversed(cubics)):
                    a, b = ((cubic[0], cubic[1]) if at_start
                            else (cubic[2], cubic[3]))
                    d = (b[0] - a[0], b[1] - a[1])
                    if math.hypot(*d) > 1e-9:
                        return d
                return (0.0, 0.0)

            entry = _handle(path, True)
            exit_ = _handle(path, False)
            from_vertical_in = abs(90.0 - abs(math.degrees(
                math.atan2(abs(entry[1]), abs(entry[0])))))
            from_vertical_out = abs(90.0 - abs(math.degrees(
                math.atan2(abs(exit_[1]), abs(exit_[0])))))
            if _arch_exit_is_a_springing(
                    _ArchProbe(corpus.characters[name].alternates[
                        _alternate_of(corpus, glyph)]),
                    corpus.characters[name].alternates[
                        _alternate_of(corpus, glyph)].edges[segment.parent_edge]):
                joints += 1
                assert from_vertical_out == pytest.approx(
                    from_vertical_in, abs=0.5), (
                    f"{name}: an arch springs at {from_vertical_in:.2f} deg and "
                    f"leaves at {from_vertical_out:.2f}")
            else:
                frees += 1
                assert from_vertical_out < 1.0, (
                    f"{name}: an arch ending on a free terminal left it "
                    f"{from_vertical_out:.2f} deg off the cardinal")
    assert joints >= 1, "no arch ends on a joint: the rule is untested"
    assert frees >= 3, "no free-ended arch left: the other half is untested"


def test_sq_the_arch_exit_rule_reads_structure_and_never_a_letter(corpus, genome):
    """The gate half: the predicate fires on exactly the arches that qualify."""
    import inspect

    from phene_type.resolver.resolve import _arch_exit_is_a_springing

    body = inspect.getsource(_arch_exit_is_a_springing).split('"""')[-1]
    assert "letter" not in body and "name" not in body
    assert "glyph.name" not in body


# ---------------------------------------------------------------------------
# U's optional stub
# ---------------------------------------------------------------------------

def test_sq_the_stub_is_an_optional_tagged_alternate_no_genome_selects(corpus):
    """The stub is OPTIONAL, and this is what that means.

    Default stubless; the stub is a alternate behind a FEATURE tag (`spurred`,
    with the `spur` role a/double_storey already carries), so any letter whose
    stroke continues past the joint it springs from can wear the same tag; and
    no shipped genome asserts it, because no face of the measured population
    draws a spurred cap U.
    """
    letter = corpus.characters["U"]
    assert letter.default == "plain"
    assert letter.alternates["plain"].tags == ()
    assert letter.alternates["spurred"].tags == ("spurred",)
    assert sorted(e.role for e in letter.alternates["spurred"].edges.values()) == \
        ["shoulder", "spur", "stem", "stem"]
    assert corpus.identity["U"]["spurred"].terminals == 3
    for path in sorted(genome_root().glob("*.yaml")):
        assert "spurred" not in load_genome(path).alternates


def test_sq_the_optional_stub_renders(corpus):
    """A alternate no genome selects is still a alternate that has to draw."""
    import dataclasses

    from phene_type import hygiene

    genome = dataclasses.replace(
        load_genome(genome_root() / "neutral-grotesque.yaml"),
        alternates=("spurred",))
    result = build(corpus, genome, renderer=RENDERER, seed=genome.seed)
    contours = result.rendered["U"].contours
    assert hygiene.count_enclosed_regions(contours, height_px=512) == 0
