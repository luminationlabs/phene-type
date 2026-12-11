"""The f keeps its ink off the letter after it, without a ligature.

No ``GSUB`` table is built and none is wanted: a standard ligature exists
only to keep the f's hook, bar or foot off the letter that follows it, and
the spacing and kerning are meant to do that on their own.  This file holds
them to it.

Rule (2026-12-11).  On every shipped style, built with its own renderer at
seed 7, the f and each follower below are set at the advance the shaper
applies with ``kern`` on (the f's advance plus whatever ``GPOS`` value the
build writes for the pair).  The two inks must not overlap (their
intersection has no area) and the least distance between the two outlines,
read in two dimensions, must be at least ``kerning.CLEARANCE_MARGIN`` --
the floor the kerning engine itself keeps between any two inks that share a
row (three integer roundings, half a unit each, rounded up to 2 units).

The followers are the ones an f meets in text where its hook, bar or foot
can reach: the ascender letters i j l b h k, the f and t (whose bars and
hooks face the f's), and the closing marks quoteright, quotedblright,
question, exclam, parenright, bracketright and braceright.  Read
2026-12-11 over every glyph the builds hold, seven, one, T, V, W, Y and
backslash came closer on some style than the nearest of those (the f's hook
over a cap arm or a figure's top: demo-contrast f7 3.0 units, humanist f7
13.0), so they are read too; no other glyph came closer.

The least distance is read by sampling both outlines every quarter unit and
taking the nearest pair of samples, so it is exact to within an eighth of a
unit; the overlap is read by intersecting the two outlines (skia-pathops).
"""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
import pathops
import pytest
from fontTools.pens.areaPen import AreaPen

from phene_type import api
from phene_type.evaluate.spacing_eval import ShapedFont
from phene_type.spacing.kerning import CLEARANCE_MARGIN

SEED = 7

#: What follows the f, as characters.
FOLLOWERS = ("i", "j", "l", "b", "h", "k", "f", "t",
             "’", "”", "?", "!", ")", "]", "}",
             "7", "1", "T", "V", "W", "Y", "\\")

#: Font units between samples along an outline.
STEP = 0.25


def _flatten(contours, dx: float = 0.0) -> np.ndarray:
    """Every outline sampled about every :data:`STEP` units, shifted by dx."""
    pieces = []
    for contour in contours:
        for segment in contour:
            a = np.asarray(segment, dtype=float)
            length = float(np.linalg.norm(np.diff(a, axis=0), axis=1).sum())
            n = max(2, math.ceil(length / STEP))
            t = np.linspace(0.0, 1.0, n, endpoint=False)[:, None]
            u = 1.0 - t
            pieces.append(u ** 3 * a[0] + 3 * u * u * t * a[1]
                          + 3 * u * t * t * a[2] + t ** 3 * a[3])
    points = np.concatenate(pieces)
    points[:, 0] += dx
    return points


def _path(contours, dx: float = 0.0) -> pathops.Path:
    path = pathops.Path()
    pen = path.getPen()
    for contour in contours:
        pen.moveTo((contour[0][0][0] + dx, contour[0][0][1]))
        for _, p1, p2, p3 in contour:
            pen.curveTo((p1[0] + dx, p1[1]), (p2[0] + dx, p2[1]),
                        (p3[0] + dx, p3[1]))
        pen.closePath()
    return path


def least_distance(a: np.ndarray, b: np.ndarray
                   ) -> tuple[float, tuple[float, float]]:
    """The least distance between two sampled outlines, and the point of
    ``a`` it is read at.  ``a`` is the left ink, ``b`` the right."""
    # a sample of a further than the nearest pair already found from b's
    # left edge cannot be nearer; one bound cuts most of the f away
    reach = float(np.min(np.abs(a[:, 0] - b[:, 0].min()))) + 1.0
    bound = float(np.hypot(*(a[np.argmax(a[:, 0])] - b[np.argmin(b[:, 0])])))
    window = max(reach, bound)
    a = a[a[:, 0] >= b[:, 0].min() - window]
    b = b[b[:, 0] <= a[:, 0].max() + window]
    best, where = math.inf, (math.nan, math.nan)
    for start in range(0, len(a), 1024):
        chunk = a[start:start + 1024]
        d = ((chunk[:, None, :] - b[None, :, :]) ** 2).sum(-1)
        i, j = np.unravel_index(int(np.argmin(d)), d.shape)
        if d[i, j] < best:
            best, where = float(d[i, j]), (float(chunk[i, 0]),
                                           float(chunk[i, 1]))
    return math.sqrt(best), where


def overlap_area(a: pathops.Path, b: pathops.Path) -> float:
    pen = AreaPen()
    pathops.op(a, b, pathops.PathOp.INTERSECTION).draw(pen)
    return abs(pen.value)


@lru_cache(maxsize=1)
def _corpus():
    return api.load_corpus()


def readings(genome) -> dict[str, dict]:
    """Per follower: the kern, the least distance, where on the f it is
    read, and the area the two inks share."""
    result = api.build(_corpus(), genome, renderer=genome.renderer, seed=SEED)
    font = ShapedFont.from_ttfont(result.font, label=genome.name)
    assert "GSUB" not in result.font, "a ligature table is built"
    f = font.contours(font.cmap[ord("f")])
    f_points, f_path = _flatten(f), _path(f)
    out = {}
    for char in FOLLOWERS:
        on = font.shape("f" + char, kern=True)
        off = font.shape("f" + char, kern=False)
        assert len(on) == 2, f"f{char} does not shape to two glyphs"
        dx = on[1].origin - on[0].origin
        other = font.contours(on[1].glyph)
        distance, where = least_distance(f_points, _flatten(other, dx))
        out[char] = {"kern": dx - (off[1].origin - off[0].origin),
                     "distance": distance, "at": where,
                     "overlap": overlap_area(f_path, _path(other, dx))}
    return out


#: Pairs that break the rule today, recorded rather than passed (read
#: 2026-12-11).  ``serif-slab`` (renderer ``serif``) f + bracketright: the
#: bracket's top arm reaches 49 units left of its origin, over the f's hook
#: terminal; the kerning guard read -18.7 units of room on its rows and
#: opened the pair by +21, but the hook's corner between two rows still runs
#: under the arm (least distance 0, overlap 5.3 units^2 at x 456-459,
#: y 725-729).  The test fails when this set is not exactly what breaks, so
#: a fix removes the entry.
KNOWN = {"serif-slab": {"]"}}


@pytest.mark.parametrize("style", api.shipped_genomes())
def test_the_f_clears_what_follows_it(style):
    genome = api.load_genome(style)
    found = readings(genome)
    breaking = {c for c, r in found.items()
                if r["overlap"] > 0.0 or r["distance"] < CLEARANCE_MARGIN}
    detail = {c: (round(found[c]["distance"], 2), round(found[c]["overlap"], 1))
              for c in sorted(breaking)}
    assert breaking == KNOWN.get(style, set()), (
        f"{style}: the f comes within {CLEARANCE_MARGIN} units of, or overlaps,"
        f" {detail} (distance, overlap area); recorded {KNOWN.get(style)}")
