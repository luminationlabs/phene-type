"""Section b's density where only two strokes meet, read on the population by
``tools/measure_two_stroke_junctions.py``: its rows, and its validation on our
own build.

The probe locates a two-stroke site on a reference face's ridge with no
description -- the corner where two straight runs' fitted centrelines cross,
carried onto the ink along the bisector where a tip is cut short of it; the
point where a straight stem's ridge leaves its line -- and reads section b's
window there over each arm's plain run.  Its METHOD pre-registers that it is
trusted only while it finds, on our own outlines, the junctions the resolver
declares: corner sites within 0.1 stem, turn sites within 0.5.  This module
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
            declared[f"{name}.{junction.id}"] = (
                (junction.position[0] + shift, junction.position[1]),
                float(glyph.style.stem_width))
    profile = mw.WideProfile(str(path), "ours", "sans/grotesque", None)
    return probe_mod.read_face(profile), declared


def test_every_declared_two_stroke_junction_is_located(ours, probe_mod):
    """METHOD's validation, on the neutral grotesque: every site the list
    names is found, corners within 0.1 stem of the declared node and turns
    within 0.5."""
    readings, declared = ours
    how = {prefix: h for prefix, _c, _k, h, _w in probe_mod.SITES}
    for prefix, key in DECLARED.items():
        assert key in declared, key
        reading = readings.get(prefix)
        assert reading is not None and not reading.get("off_ink"), prefix
        (x, y), stem = declared[key]
        error = math.dist((x, y), reading["site"]) / stem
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
