"""The weight law's stress angle (``weights.stress``, 2026-12-11).

Rule: the weight law reads a round's tangent against an axis tilted by the
genome's stress angle, positive where the thick strokes lean back (thick at
the lower left and upper right, ``tools/measure_bowl_modulation.py``'s sign);
the round's vertical keeps the role's reference weight, every other role
reads the untilted law, and at a stress of 0 the law is exactly what it was.

The instrument closes the loop: the probe that fitted the population's stress
(the o's, slab subclass 3.0 degrees) reads it back off our own build.  Read
2026-12-11 on ``serif-slab``, renderer ``serif``, seed 0: 0.0 at a stress of
0 (fit rms 0.0104 stems) and 3.0 at a stress of 3 (rms 0.0088, untilted rms
0.0148); the probe's grid is half a degree.
"""
from __future__ import annotations

import dataclasses
import math
import os
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

import numpy as np
import pytest

from phene_type import api
from phene_type.model.weight import ROLES, STRESSED_ROLES, WeightLaw
from phene_type.resolver import bridge
from phene_type.resolver.dump import glyph_dict

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

STYLE = "serif-slab"
RENDERER = "serif"
#: the glyphs the probe needs to read the o: the o itself, and what its
#: profile reads the x-height, the lowercase stem and the descenders from
GLYPHS = ("o", "x", "n", "l", "H", "I", "p", "g", "j", "q", "y", "d", "h",
          "k", "b")
#: the probe's own grid step on the stress angle, degrees
GRID = 0.5


def _law(stress: float) -> WeightLaw:
    return WeightLaw(stem=90.0, contrast=0.67, bowl_weight=1.03,
                     crossbar_weight=0.82, shoulder_taper=0.89,
                     shoulder_rise=0.55, shoulder_fall=1.04, stress=stress)


@lru_cache(maxsize=1)
def corpus():
    return api.load_corpus()


def _with_stress(genome, stress: float):
    return dataclasses.replace(genome, weights={**genome.weights,
                                                "stress": stress})


def test_a_stress_of_zero_is_the_law_unchanged():
    untilted = WeightLaw(stem=90.0, contrast=0.67, bowl_weight=1.03,
                         crossbar_weight=0.82, shoulder_taper=0.89,
                         shoulder_rise=0.55, shoulder_fall=1.04)
    for role in ROLES:
        for angle in range(-180, 361, 5):
            assert _law(0.0).weight(role, angle) == untilted.weight(role, angle)


def test_a_tilt_moves_only_the_rounds_and_keeps_their_vertical():
    flat, tilted = _law(0.0), _law(6.0)
    for role in ROLES:
        for angle in range(0, 360, 5):
            if role not in STRESSED_ROLES:
                assert tilted.weight(role, angle) == flat.weight(role, angle)
    for role in STRESSED_ROLES:
        # the vertical is the role's reference weight at any stress
        assert tilted.weight(role, 90.0) == pytest.approx(
            tilted.reference_weight(role))
        # the thick strokes lean back: heavier at the lower left / upper
        # right (an edge running up to the left) than at its mirror image
        assert tilted.weight(role, 135.0) > tilted.weight(role, 45.0)
        # the thinnest stroke turns with the axis
        thin = min(range(-90, 90), key=lambda a: tilted.weight(role, a))
        assert thin == 6


def test_a_genome_that_states_no_stress_draws_the_vertical_axis():
    genome = api.load_genome(STYLE)
    assert "stress" not in genome.weights
    assert bridge.stress(genome) == 0.0
    plain = api.build(corpus(), genome, renderer=RENDERER, seed=0, epoch=0,
                      glyphs=["o", "D"])
    stated = api.build(corpus(), _with_stress(genome, 0.0), renderer=RENDERER,
                       seed=0, epoch=0, glyphs=["o", "D"])
    assert plain.outlines == stated.outlines
    # a resolved glyph at the identity says nothing about a stress
    assert "stress" not in glyph_dict(plain.resolved["o"])["style"]


def _read_back(stress: float) -> dict:
    import measure_bowl_modulation as probe_module
    from measure_settling import SettlingProfile

    genome = _with_stress(api.load_genome(STYLE), stress)
    result = api.build(corpus(), genome, renderer=RENDERER, seed=0, epoch=0,
                       glyphs=GLYPHS)
    assert "stress" in glyph_dict(result.resolved["o"])["style"]
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "ours.otf")
        api.save_font(result.font, path)
        return probe_module.measure_face(SettlingProfile(path, STYLE,
                                                         "control"))


def test_the_probe_reads_a_stated_stress_back_off_the_o():
    got = _read_back(3.0)
    assert abs(got["o_stress_deg"] - 3.0) <= GRID
    # and the tilt is what fits: the untilted law fits the o worse
    assert got["o_stress_fit_rms"] < got["o_stress_fit_rms0"]


#: the glyphs whose stem and bowl share a foot or a head on a line (the
#: bowl's level run ends where the stem does)
SHARED_ENDS = ("B", "D", "P", "R", "b", "d", "p", "q")
#: stresses either side of the population's: the two subclasses' (2.4, 3.0),
#: the old-style subclass's 10.8, and the sweep's ends
SWEEP = (-6.0, -2.4, 2.4, 3.0, 6.0, 10.8, 12.0)
#: how far a node may move per degree of stress: the half-weight a level
#: run gains as the tilt turns the thinnest stroke off it.  Read 2026-12-11
#: over -6..12 degrees in half-degree steps, the most is 0.27 (the B's head
#: on the transitional draft at 12); the heel that jumped moved 2.0 a degree
DRIFT_PER_DEGREE = 0.5


@pytest.mark.parametrize("style", (STYLE, "draft"))
def test_a_shared_heel_stays_on_its_line_under_any_stress(style):
    """A foot or head the stem and the bowl share stands where the bowl's
    level run does, whatever the stress: no anchor turns its run's end into
    a vertical extreme for want of a billionth of a unit (rule, 2026-12-11;
    ``curves._LEVEL_TOL``)."""
    genome = (api.load_genome(ROOT / "genomes" / "draft" / "serif-transitional.yaml")
              if style == "draft" else api.load_genome(style))
    genome = _with_stress(genome, 0.0)          # untilted, whatever it states
    base = api.resolve(corpus(), genome, glyphs=SHARED_ENDS)
    errors = {(d.code, d.where) for d in base.diagnostics if d.severity == "error"}
    where = {(name, junction.id): junction.position
             for name, glyph in base.glyphs.items() for junction in glyph.junctions}
    for stress in SWEEP:
        got = api.resolve(corpus(), _with_stress(genome, stress), glyphs=SHARED_ENDS)
        new = {(d.code, d.where) for d in got.diagnostics
               if d.severity == "error"} - errors
        assert not new, f"stress {stress}: {sorted(new)}"
        for name, glyph in got.glyphs.items():
            for junction in glyph.junctions:
                before = where[(name, junction.id)]
                moved = max(abs(a - b) for a, b in zip(junction.position, before))
                assert moved <= DRIFT_PER_DEGREE * abs(stress), (
                    f"stress {stress}: {name}'s {junction.id} moved {moved:.2f} "
                    f"units from where it stands untilted")


# ---------------------------------------------------------------------------
# the outline under a stress: no sliver, no stray contour
# ---------------------------------------------------------------------------

#: how narrow a run of white may be, in font units, between two points of
#: an outline at least :data:`SLIVER_RUN` apart along it, before it is read
#: as a sliver: two units across, twice the outline's grid
SLIVER_WIDTH = 2.0
SLIVER_RUN = 10.0


def _flatten(contour, step: float = 1.0):
    points = []
    for p0, p1, p2, p3 in contour:
        chord = math.dist(p0, p1) + math.dist(p1, p2) + math.dist(p2, p3)
        count = max(2, int(chord / step) + 1)
        for k in range(count):
            t = k / count
            m = 1.0 - t
            points.append(tuple(m ** 3 * a + 3 * m * m * t * b + 3 * m * t * t * c
                                + t ** 3 * d for a, b, c, d in zip(p0, p1, p2, p3)))
    return np.asarray(points)


def _winding(polygons, query):
    total = np.zeros(len(query), dtype=int)
    for polygon in polygons:
        ends = np.roll(polygon, -1, axis=0)
        for (x0, y0), (x1, y1) in zip(polygon, ends):
            up = (y0 <= query[:, 1]) & (y1 > query[:, 1])
            down = (y0 > query[:, 1]) & (y1 <= query[:, 1])
            side = (x1 - x0) * (query[:, 1] - y0) - (query[:, 0] - x0) * (y1 - y0)
            total += (up & (side > 0)).astype(int) - (down & (side < 0)).astype(int)
    return total


def slivers(contours) -> int:
    """How many pairs of an outline's points, :data:`SLIVER_RUN` or more
    apart along it, stand under :data:`SLIVER_WIDTH` apart across WHITE: a
    hairline notch, or a crack the union left between two edges."""
    polygons = [_flatten(contour) for contour in contours]
    found = 0
    for i, a in enumerate(polygons):
        steps = np.hypot(*np.diff(np.vstack([a, a[:1]]), axis=0).T)
        along = np.concatenate([[0.0], np.cumsum(steps)[:-1]])
        for j in range(i, len(polygons)):
            b = polygons[j]
            close = np.hypot(a[:, None, 0] - b[None, :, 0],
                             a[:, None, 1] - b[None, :, 1]) < SLIVER_WIDTH
            if i == j:
                gap = np.abs(along[:, None] - along[None, :])
                gap = np.minimum(gap, steps.sum() - gap)
                close &= (gap >= SLIVER_RUN) & np.triu(np.ones_like(close), 1)
            ii, jj = np.nonzero(close)
            if len(ii):
                found += int(np.sum(_winding(polygons, 0.5 * (a[ii] + b[jj])) == 0))
    return found


def _genome(style: str):
    return (api.load_genome(ROOT / "genomes" / "draft" / "serif-transitional.yaml")
            if style == "draft" else api.load_genome(style))


def _outline_moves(style: str, stresses, glyphs=None) -> list[str]:
    """What a stated stress does to the outline that stress 0 does not: a
    glyph whose contour count changes, a glyph with a sliver of white it
    does not draw untilted, a diagnostic that is new."""
    genome = _genome(style)
    genome = _with_stress(genome, 0.0)          # untilted, whatever it states
    base = api.build(corpus(), genome, renderer=RENDERER, seed=0, epoch=0,
                     glyphs=glyphs)
    known = {(d.code, d.where) for d in base.diagnostics}
    cracks: dict[str, int] = {}
    problems = []
    for stress in stresses:
        got = api.build(corpus(), _with_stress(genome, stress), renderer=RENDERER,
                        seed=0, epoch=0, glyphs=glyphs)
        for name, outline in got.outlines.items():
            before = base.outlines[name]
            if len(outline) != len(before):
                problems.append(f"{style} at {stress}: {name} draws {len(outline)} "
                                f"contours against {len(before)} untilted")
            if outline != before:
                if name not in cracks:
                    cracks[name] = slivers(before)
                if slivers(outline) > cracks[name]:
                    problems.append(f"{style} at {stress}: {name} opens a sliver "
                                    "of white it does not draw untilted")
        new = {(d.code, d.where) for d in got.diagnostics} - known
        problems += [f"{style} at {stress}: new diagnostic {item}"
                     for item in sorted(new)]
    return problems


@pytest.mark.parametrize("style", (STYLE, "draft"))
def test_the_at_signs_sweep_stays_whole_under_any_stress(style):
    """The at's sweep turns under its stem's foot tighter than its
    half-width; under a positive stress the fold's wings stopped crossing
    and the chord between them cut a notch 35 units deep (a contour of its
    own at 1.0, a hairline at 2.4 and 3.0, on the transitional draft) until
    the notch was bridged (rule, 2026-12-11; ``grotesque._bridged_spike``)."""
    assert _outline_moves(style, (1.0,) + SWEEP, glyphs=["at"]) == []


#: each style at its subclass's stress (``o_stress_deg``: slab 3.0,
#: transitional 2.4)
SUBCLASS = {STYLE: 3.0, "draft": 2.4}


@pytest.mark.parametrize("style", (STYLE, "draft"))
def test_every_glyph_stays_whole_at_the_subclass_stress(style):
    """Every glyph draws as many contours at its subclass's stress as
    untilted, opens no sliver of white and raises no new diagnostic."""
    assert _outline_moves(style, (SUBCLASS[style],)) == []


@pytest.mark.slow
@pytest.mark.parametrize("style", (STYLE, "draft"))
def test_every_glyph_stays_whole_across_the_sweep(style):
    """As above over the whole sweep (read 2026-12-11 from -6 to 12 degrees
    in whole steps and at 2.4 and 10.8, renderer `serif`, seed 0: nothing)."""
    assert _outline_moves(style, (1.0,) + SWEEP) == []
