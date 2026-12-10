"""Section b's density where only two strokes meet, read on the population by
``tools/measure_two_stroke_junctions.py``: its rows, and its validation on our
own build.

The probe locates a two-stroke site on a reference face's ridge with no
description -- the corner where two straight runs' fitted centrelines cross,
carried onto the ink along the bisector where a tip is cut short of it; the
point where a straight stem's ridge leaves its line -- and reads section b's
window there over each arm's plain run.  Its METHOD pre-registers that it is
trusted only while it finds, on our own outlines, the junctions the resolver
declares: corner sites within 0.1 stem of the declared node, turn sites
within 0.5 of where the declared centreline itself leaves its stem's line
by the turn rule's 0.05 stem (the second validation amendment, 2026-12-02).  This module
holds that on the neutral grotesque, and holds the landed rows to the
population bar.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pytest

from phene_type import api
from phene_type.build.otf import save

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

#: probe site -> the resolver's junction, ``glyph.id``
DECLARED = {
    "L_heel": "L.heel", "E_top": "E.top", "E_heel": "E.heel", "F_top": "F.top",
    "bracketleft_top": "bracketleft.top", "bracketleft_heel": "bracketleft.heel",
    "bracketright_top": "bracketright.top", "bracketright_heel": "bracketright.heel",
    "seven_corner": "seven.t.r", "five_corner": "five.corner", "one_top": "one.top",
    "Z_top": "Z.t.r", "Z_heel": "Z.b.l", "z_top": "z.top.right", "z_heel": "z.bot.left",
    "N_top": "N.l.top", "N_foot": "N.r.foot",
    "U_spring_left": "U.spring.l", "U_spring_right": "U.spring.r", "J_turn": "J.turn",
    "j_turn": "j.turn", "t_turn": "t.turn", "f_turn": "f.turn", "g_turn": "g.turn",
    "v_vertex": "v.bottom", "V_vertex": "V.bottom", "w_vertex_left": "w.v1",
    "w_vertex_right": "w.v2", "W_vertex_left": "W.v1", "W_vertex_right": "W.v2",
    "M_vertex": "M.mid", "less_vertex": "less.vertex", "greater_vertex": "greater.vertex",
    "A_apex": "A.apex", "w_apex": "w.apex", "W_apex": "W.apex",
    "asciicircum_apex": "asciicircum.apex",
    # the third amendment's sites (2026-12-02)
    "two_heel": "two.b.l", "four_bar_left": "four.bar.l", "four_stem_top": "four.stem.top",
    "five_shoulder": "five.shoulder", "G_spur": "G.spur", "a_stem_top": "a.stem.top",
    "question_tail_top": "question.tail.top", "ampersand_crown": "ampersand.crown",
}


#: how far a stroke leaves its stem's line where the probe calls it turned,
#: in stems -- the probe's own TURN_DEVIATION_STEMS
DEPARTURE_STEMS = 0.05


def _bezier(cubic, t):
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = cubic
    u = 1.0 - t
    return (u ** 3 * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t ** 3 * x3,
            u ** 3 * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t ** 3 * y3)


def declared_departure(glyph, junction, stem, samples=400):
    """Where the DECLARED centreline leaves its stem's line by
    ``DEPARTURE_STEMS`` stems, on the line, or ``None``.

    The stem is the straight piece ending at the junction; the curve is the
    curved piece ending there whose tangent at the junction runs nearest the
    stem's own direction (the stroke the stem runs on into).  The point is
    the first one along the curve, walked from the junction, that stands
    that far off the stem's line, carried square back onto the line: the
    probe's turn rule (METHOD, 'locating a turn') read on the description's
    own centreline instead of the ridge."""
    node = junction.position
    lines, curves = [], []
    for segment in glyph.segments:
        cubics = list(segment.centerline)
        if not cubics:
            continue
        if math.dist(cubics[0][0], node) < 0.5:
            path = cubics
        elif math.dist(cubics[-1][3], node) < 0.5:
            path = [tuple(reversed(c)) for c in reversed(cubics)]
        else:
            continue
        (lines if segment.form == "line" else curves).append(path)
    lines = [p for p in lines if math.dist(p[0][0], p[-1][3]) > 1e-6]
    if not lines or not curves:
        return None
    a, b = lines[0][0][0], lines[0][-1][3]
    length = math.dist(a, b)
    d = ((a[0] - b[0]) / length, (a[1] - b[1]) / length)   # out of the stem

    def onward(path):
        c = path[0]
        for q in c[1:]:
            if math.dist(q, c[0]) > 1e-6:
                t = (q[0] - c[0][0], q[1] - c[0][1])
                return (t[0] * d[0] + t[1] * d[1]) / math.hypot(*t)
        return -1.0
    curve = max(curves, key=onward)
    for cubic in curve:
        for i in range(samples + 1):
            p = _bezier(cubic, i / samples)
            off = abs((p[0] - a[0]) * d[1] - (p[1] - a[1]) * d[0])
            if off > DEPARTURE_STEMS * stem:
                along = (p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1]
                return (a[0] + along * d[0], a[1] + along * d[1])
    return None


@pytest.fixture(scope="module")
def probe_mod():
    import measure_two_stroke_junctions
    return measure_two_stroke_junctions


@pytest.fixture(scope="module")
def ours(tmp_path_factory, probe_mod):
    """The neutral grotesque read through the population's own reader, and
    its declared junction positions in the compiled font's frame."""
    import measure_wide as mw
    from fontTools.misc.bezierTools import calcCubicBounds
    from fontTools.pens.boundsPen import BoundsPen

    corpus = api.load_corpus()
    genome = api.load_genome("neutral-grotesque")
    result = api.build(corpus, genome, renderer="grotesque", seed=genome.seed)
    path = tmp_path_factory.mktemp("two-stroke") / "neutral-grotesque.otf"
    save(result.font, str(path))
    glyphs = result.font.getGlyphSet()
    cmap = result.font.getBestCmap()
    declared = {}
    for name, glyph in result.resolved.items():
        contours = result.outlines[name]
        if not contours or glyph.codepoint not in cmap:
            continue
        pen = BoundsPen(glyphs)
        glyphs[cmap[glyph.codepoint]].draw(pen)
        left = min(calcCubicBounds(*c)[0] for contour in contours for c in contour)
        shift = pen.bounds[0] - left
        for junction in glyph.junctions:
            stem = float(glyph.style.stem_width)
            departure = declared_departure(glyph, junction, stem)
            if departure is not None:
                departure = (departure[0] + shift, departure[1])
            declared[f"{name}.{junction.id}"] = (
                (junction.position[0] + shift, junction.position[1]),
                stem, departure)
    profile = mw.WideProfile(str(path), "ours", "sans/grotesque", None)
    return probe_mod.read_face(profile), declared


def test_every_declared_two_stroke_junction_is_located(ours, probe_mod):
    """METHOD's validation, on the neutral grotesque: every site the list
    names is found, corners within 0.1 stem of the declared node, turns
    within 0.5 of where the declared centreline leaves its stem's line by
    0.05 stem (amended 2026-12-02: the turn rule locates a departure, and a
    tangent node is where the departure begins), other sites within 0.5 of
    the declared node."""
    readings, declared = ours
    how = {prefix: h for prefix, _c, _k, h, _w in probe_mod.SITES}
    for prefix, key in DECLARED.items():
        assert key in declared, key
        reading = readings.get(prefix)
        assert reading is not None and not reading.get("off_ink"), prefix
        node, stem, departure = declared[key]
        if how[prefix] == "turn":
            assert departure is not None, prefix
            node = departure
        error = math.dist(node, reading["site"]) / stem
        limit = 0.1 if how[prefix] == "corner" else 0.5
        assert error <= limit, (prefix, round(error, 3))


@pytest.fixture(scope="module")
def rows():
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json").read_text("utf-8"))
    return {r["measure"]: r for r in data if r.get("batch") == "two-stroke-junctions"}


def test_every_landed_row_is_over_the_population_bar(rows, probe_mod):
    """Rows land under analyze_wide's bar (36 of 72); the single-storey g's
    turn, read on 23 faces, does not."""
    assert rows
    assert set(rows) <= set(probe_mod.LANDED)
    assert all(row["n"] >= 36 for row in rows.values())
    assert not any(m.startswith("g_turn_") for m in rows)


def test_the_mean_reference_is_the_tightest_rule(rows, probe_mod):
    """The pre-registered criterion, re-read off the landed rows: the summed
    pooled coefficient of variation over joint, tangent, vertex and apex is
    smallest under the mean of the two arms' references (the third run:
    0.423 against heavier 0.484; with the third amendment's sites, 0.449
    against 0.523)."""
    kind = {prefix: k for prefix, _c, k, *_ in probe_mod.SITES}
    totals = {}
    for rule in probe_mod.RULES:
        total = 0.0
        for k in ("joint", "tangent", "vertex", "apex"):
            sel = [rows[f"{p}_density_ratio_{rule}"] for p in kind
                   if kind[p] == k and p not in probe_mod.EXCLUDED
                   and f"{p}_density_ratio_{rule}" in rows]
            n = sum(r["n"] for r in sel)
            pooled_sd = sum(r["sd"] * r["n"] for r in sel) / n
            pooled_mean = sum(r["mean"] * r["n"] for r in sel) / n
            total += pooled_sd / pooled_mean
        totals[rule] = total
    ranked = sorted(totals, key=totals.get)
    assert ranked[0] == "mean", totals
    assert totals["mean"] <= 0.95 * totals[ranked[1]], totals
