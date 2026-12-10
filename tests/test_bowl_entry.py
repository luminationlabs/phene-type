"""How a bowl enters its stem, read on the population.

``tools/measure_bowl_entry.py`` reads, at a b d's foot and p q's top, where
the bowl's centreline crosses its stem's edge, the angle it crosses at, how
thin it is there and over how long a stretch it comes back to its own
weight.  The sans classes cross a fifth to a third of the x-height up, steep
(about 50 to 65 degrees off the horizontal), at well under a stem's
thickness; the sans builds of 2026-11-26 cross at a tenth, at 23 degrees,
0.9 of a stem thick -- a bowl that leaves its stem along it.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import measure_bowl_entry as probe_mod  # noqa: E402

ROWS = probe_mod.LANDED
SANS = ("sans/geometric", "sans/grotesque", "sans/humanist")


@pytest.fixture(scope="module")
def rows():
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json").read_text("utf-8"))
    return {r["measure"]: r for r in data if r["measure"] in ROWS}


def test_the_rows_are_landed_by_class(rows):
    assert set(rows) == set(ROWS)
    for row in ROWS:
        assert rows[row]["n"] >= 50, row
        assert set(rows[row]["classes"]) == {
            "sans/geometric", "sans/grotesque", "sans/humanist", "serif"}


def _sites(what):
    return [row for row in ROWS if row.endswith(what)]


def test_every_sans_bowl_crosses_its_stem_steeply_and_thin(rows):
    """Every sans class crosses above a sixth of the x-height, steeper than
    45 degrees and thinner than three quarters of a stem, at every site."""
    for klass in SANS:
        for row in _sites("_v_over_x_height"):
            assert rows[row]["classes"][klass]["mean"] > 1 / 6, (row, klass)
        for row in _sites("_angle_deg"):
            assert rows[row]["classes"][klass]["mean"] > 45.0, (row, klass)
        for row in _sites("_weight_over_lc_stem"):
            assert rows[row]["classes"][klass]["mean"] < 0.75, (row, klass)


# ---------------------------------------------------------------------------
# the construction (2026-11-26): a band bowl branches off its stem's edge
# ---------------------------------------------------------------------------

GENOMES = ["neutral-grotesque", "humanist", "demo-contrast"]


def _glyph(genome, name):
    from phene_type import api

    return api.resolve(api.load_corpus(), api.load_genome(genome), seed=7,
                       glyphs=[name]).glyphs[name]


@pytest.mark.parametrize("genome", GENOMES)
def test_b_s_bowl_crosses_its_stem_s_edge_at_the_band(genome):
    """The band is where the bowl's centreline crosses the stem's EDGE
    (`$bowl.attach_inset`, the population's b_bowl_entry_v_over_x_height):
    the bowl reaches that height half a stem off the axis, and runs on into
    the stem to the junction, which stands on the axis ABOVE the band.
    Before, the junction stood on the axis at the band and the bowl crossed
    the edge at a tenth of the x-height."""
    from phene_type import api

    glyph = _glyph(genome, "b")
    genome_ = api.load_genome(genome)
    inset = float(genome_.roles["bowl"]["attach_inset"])
    frame = glyph.frame
    band = frame.baseline + inset * (frame.x_height - frame.baseline)
    stem = next(s for s in glyph.segments if s.id == "b.stem#2")
    axis = stem.centerline[0][0][0]
    edge = axis + 0.5 * glyph.style.stem_width
    bowl = next(s for s in glyph.segments if s.id == "b.bowl")
    # the bowl's centreline where it crosses x = edge, nearest its foot
    from phene_type.resolver.geometry import cubic_point
    points = [cubic_point(c, t / 200) for c in bowl.centerline for t in range(201)]
    crossing = min((p for p in points if abs(p[0] - edge) < 0.5 and p[1] < band + 40),
                   key=lambda p: abs(p[1] - band))
    assert crossing[1] == pytest.approx(band, abs=1.0)
    foot = next(j for j in glyph.junctions if j.id == "bowl.foot")
    assert foot.position[0] == pytest.approx(axis, abs=0.01)
    assert foot.position[1] > band + 0.25 * glyph.style.stem_width


@pytest.mark.parametrize("genome", GENOMES)
def test_only_band_junctions_carry_the_bowl_s_entry(genome):
    """The renderer's entry (grotesque._bowl_entries) reads the bowl's entry
    off the junction, and the resolver writes it on the nodes a band
    generates and on no other: b's two, not B's, P's or the at sign's."""
    for name, carries in (("b", {"bowl.top", "bowl.foot"}), ("B", set()),
                          ("P", set()), ("at", set())):
        glyph = _glyph(genome, name)
        marked = {j.id for j in glyph.junctions if "entry_weight" in j.style}
        assert marked == carries, (name, marked)


@pytest.mark.parametrize("genome", GENOMES)
def test_b_s_bowl_enters_its_stem_at_its_entry_weight(genome):
    """Where its centreline crosses the stem's edge the bowl is
    `$bowl.entry_weight` stems thick, in place of the junction relief."""
    from phene_type.render import grotesque

    glyph = _glyph(genome, "b")
    strokes = grotesque._build_strokes(glyph)
    bowl = strokes["b.bowl"]
    weight = float(next(j for j in glyph.junctions
                        if j.id == "bowl.foot").style["entry_weight"])
    u = bowl.blends["end"][0]
    thick = bowl.half(u, "left") + bowl.half(u, "right")
    assert thick == pytest.approx(min(weight * glyph.style.stem_width,
                                      bowl.nominal(u) * bowl.scale(u)), abs=0.5)


@pytest.mark.parametrize("genome", GENOMES)
def test_the_double_storey_a_s_foot_stays_on_its_stem_s_axis(genome):
    """The a's bowl rises past its far side's level to its lower band node,
    so that end is the bowl's own extreme: it stays on the stem's axis at
    the band and leaves along the stem, as before."""
    glyph = _glyph(genome, "a")
    bowl = next(s for s in glyph.segments if s.id == "a.bowl")
    end = bowl.centerline[-1]
    assert abs(end[3][0] - end[2][0]) < 1e-6          # vertical arrival
    foot = next(j for j in glyph.junctions if j.id == "bowl.foot")
    assert foot.position == pytest.approx(end[3], abs=0.01)


# ---------------------------------------------------------------------------
# the accepted ratchets (2026-11-26)
# ---------------------------------------------------------------------------

#: DECISIONS, 2026-11-26 (d, q, the single-storey g, the double-storey a's
#: soft IoU) and 2026-11-27 (the humanist a's inside-envelope, demo-contrast's
#: a and its g's inside-envelope; TEST-PLAN's tier-gate decisions).  Tier-2 readings
#: the bowl's entry lowered, each held as an accepted ratchet: it may come
#: CLOSER to its value before the entry (the third number), never move
#: further from it.  ``(glyph, column) -> (floor, prior)``, per build;
#: column ``soft`` is soft IoU, ``inside`` inside-envelope.  d and q fall on
#: the grotesque-class builds because the consensus map aligns every face at
#: its ink's left edge and our d is narrower than the population's (the d's
#: width was looked at on 2026-11-27 and is not the cause); the humanist's rise.
#:
#: DECISION, 2026-11-29 -- the a's foot spur stands on the baseline.  The
#: spur leaves the stem's foot as a corner, where it rooted part-way up the
#: stem at a fixed height and its lower edge sank below the stem's foot as
#: the weight rose.  Signed off on the numbers (renderer grotesque, seed 7): demo-contrast's a soft IoU 0.5519 -> 0.5515,
#: the humanist's a 0.4600 -> 0.4597 / 0.6145 -> 0.6140; the neutral
#: grotesque's and test-double-storey's rose (0.5708 -> 0.5709 /
#: 0.7617 -> 0.7624).  The three floors below moved to those readings and
#: nothing else did.
#:
#: DECISION, 2026-12-02 -- the single-storey g's tail turns off its stem
#: where its class turns it (`g_tail_turn_over_descender`).  The g's floors
#: moved to what the new drawing reads (renderer grotesque, seed 7): the
#: neutral grotesque and test-single-storey 0.4531 / 0.6811 -> 0.4452 /
#: 0.6695, demo-contrast's inside-envelope 0.7029 -> 0.6896 (the whole-
#: population map mixes double-storey g's and the geometric class's wider
#: g's).  Nothing else moved.
#:
#: DECISION, 2026-12-03 -- a tail runs horizontal at the round's weight
#: (`tools/measure_tail_weight.py`; ARCHITECTURE section 7.2).  The g's
#: floors moved to what the heavier tail bottom reads (renderer grotesque,
#: seed 7): the neutral grotesque and test-single-storey 0.4452 / 0.6695 ->
#: 0.4450 / 0.6679, demo-contrast's inside-envelope 0.6896 -> 0.6856.  Held
#: because the rows read on the g's tail itself stand at or toward their
#: class, the turn's depth all but unmoved: the bottom over the o's bottom
#: 0.972 -> 1.000 (demo-contrast 0.892 -> 0.993; grotesque 0.993, sd
#: 0.047), the 45-degree reading 0.964 -> 0.973 (0.902 -> 0.915; 0.993, sd
#: 0.045), `g_tail_turn_over_descender` -0.135 -> -0.140 (-0.144 -> -0.150;
#: -0.111, sd 0.148), the inset at half depth 0.124 -> 0.1235 (0.119 ->
#: 0.120; 0.111, sd 0.015), section b's g.turn 1.0705 -> 1.0640 (1.1705 ->
#: 1.1465).  Nothing else moved.
#:
#: DECISION, 2026-12-03 -- a cut end takes its declared swell
#: (`grotesque._set_cut_swell`; TEST-PLAN's decision of that date).  The
#: a's floors moved to what the swelled hook reads (renderer grotesque, seed
#: 7): the neutral grotesque's and test-double-storey's soft IoU 0.5708 ->
#: 0.5701, demo-contrast's 0.5515 / 0.7713 -> 0.5508 / 0.7626, the
#: humanist's 0.4597 / 0.6140 -> 0.4595 / 0.6120.  Held because the hook
#: reads on its class mean (0.830 -> 0.953 stems against the grotesque
#: class's 0.955, sd 0.063; the humanist's 0.810 -> 0.853 against 0.842,
#: sd 0.062); the score falls because the swell adds ink on
#: the hook's inner rail, where fewer than half of the population's faces
#: ink.  Nothing else moved.
ACCEPTED: dict[str, dict[tuple[str, str], tuple[float, float]]] = {
    build: {
        ("d", "soft"): (0.6153, 0.6281), ("d", "inside"): (0.8733, 0.8995),
        ("q", "soft"): (0.6151, 0.6291), ("q", "inside"): (0.8731, 0.9013),
        ("g", "soft"): (0.4450, 0.4588), ("g", "inside"): (0.6679, 0.6958),
        ("a", "soft"): (0.5701, 0.5861),
    }
    for build in ("neutral-grotesque", "test-single-storey")
}
ACCEPTED["test-double-storey"] = {
    ("d", "soft"): (0.6153, 0.6281), ("d", "inside"): (0.8733, 0.8995),
    ("q", "soft"): (0.6151, 0.6291), ("q", "inside"): (0.8731, 0.9013),
    ("a", "soft"): (0.5701, 0.5861),
}
ACCEPTED["test-single-storey"].pop(("a", "soft"))
ACCEPTED["demo-contrast"] = {
    ("d", "inside"): (0.8714, 0.8893), ("q", "inside"): (0.8705, 0.8910),
    ("g", "inside"): (0.6856, 0.7096),
    ("a", "soft"): (0.5508, 0.5629), ("a", "inside"): (0.7626, 0.7748),
}
ACCEPTED["humanist"] = {
    ("a", "soft"): (0.4595, 0.4764), ("a", "inside"): (0.6120, 0.6232),
}


@pytest.fixture(scope="module")
def tier_two():
    sys.path.insert(0, str(ROOT / "tools"))
    import record_population_gates as gates
    from phene_type import api
    from phene_type.evaluate import envelope

    faces, band = gates.load_faces()
    if faces is None:
        pytest.skip("refdata/wide/ has no font binaries")
    out = {}
    with gates._shared_consensus_maps():
        for name in sorted(ACCEPTED):
            glyphs = sorted({g for g, _c in ACCEPTED[name]})
            result = api.build(api.load_corpus(), api.load_genome(name),
                               renderer="grotesque", seed=7, glyphs=glyphs)
            report = envelope.evaluate(result, faces, band=band)
            out[name] = {g: {"soft": float(r["soft_iou"]),
                             "inside": float(r["inside_envelope"])}
                         for g, r in report.glyphs.items()}
    return out


@pytest.mark.slow
@pytest.mark.parametrize("name", sorted(ACCEPTED))
def test_an_accepted_fall_only_comes_closer_to_where_it_was(tier_two, name):
    for (glyph, column), (floor, prior) in sorted(ACCEPTED[name].items()):
        assert floor < prior, (name, glyph, column)
        value = round(tier_two[name][glyph][column], 4)
        assert value >= floor, (
            f"{name}: {glyph} {column} {value} moved further from {prior} "
            f"than the accepted {floor}")
