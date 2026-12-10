#!/usr/bin/env python3
"""The plane each end of the tilde is cut on, over the population.

What it reads
-------------
For each end of a face's tilde: the **tilt of its face from square to the
stroke** (0 is a cut square across the stroke), the stroke's own direction
there from level, the face's angle from upright and from level, and the
face's length over the stroke's mean width.  It prints pooled statistics --
over the population, per style class and per band of the stroke's angle --
and nothing per face.

How
---
* **The two caps.**  An open stroke's outline turns through about half a
  turn at each end and much less anywhere else, so the two stretches of the
  outline that turn most over three stroke widths are the two caps.
* **The face.**  The two points of sharpest turning inside a cap are its
  corners; the chord between them is the face.  On a cut end that chord IS
  the face; on a rounded end it is the end's span.
* **The stroke's direction there** is read off the two rails just behind the
  corners (0.1 to 0.45 of a stroke width back along the outline), and is the
  mean of the two.  On a stroke that curves into its end this reads the
  direction slightly behind the face; on our own builds the bias is a few
  degrees toward the stroke's direction farther back (the control below).
* **The stroke width** is the ink's area over the length of its skeleton's
  longest path (`phene_type.evaluate.ridge`).

The control
-----------
``--ours`` reads our own builds' tildes, whose cuts are known: an end cut on
the body box's upright plane reads a face 0-2 degrees from upright, and
`humanist`'s, cut square to the stroke with a 14-degree tilt, reads 18-20.
An end the instrument cannot read (no two caps found) is left out and
counted.

    python tools/measure_tilde_ends.py           # the population, pooled
    python tools/measure_tilde_ends.py --ours    # the control, on our builds

An instrument: it lands no ledger row and is not one of ``probe.PROBES``.
"""
from __future__ import annotations

import argparse
import math
import sys
from typing import Dict, List, Optional, Sequence

import numpy as np
from PIL import Image, ImageChops, ImageDraw

import probe                                                   # noqa: E402,F401
from phene_type.evaluate.ridge import thin

#: the raster's long side, in pixels, for the stroke-width reading
SIZE = 700
#: the outline is resampled at this fraction of a stroke width
STEP = 0.02
#: a cap turns at least this far over CAP_SPAN stroke widths
CAP_TURN_DEG = 120.0
CAP_SPAN = 3.0
#: what counts as square, upright and level, in degrees
SQUARE_DEG = 15.0
CARDINAL_DEG = 10.0


def _area(p: np.ndarray) -> float:
    x, y = p[:, 0], p[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def _dense(p: np.ndarray, step: float) -> np.ndarray:
    pts = []
    q = np.roll(p, -1, axis=0)
    for a, b in zip(p, q):
        n = max(1, int(math.hypot(*(b - a)) / step))
        for k in range(n):
            pts.append(a + (b - a) * k / n)
    return np.array(pts)


def _stroke_width(polys: Sequence[np.ndarray]) -> float:
    """Ink area over the length of the skeleton's longest path."""
    from collections import deque

    pts = np.vstack(polys)
    x0, y0 = pts.min(0)
    x1, y1 = pts.max(0)
    s = (SIZE - 20) / max(x1 - x0, y1 - y0)
    W, H = int((x1 - x0) * s) + 20, int((y1 - y0) * s) + 20
    mask = Image.new("1", (W, H), 0)
    for p in polys:
        one = Image.new("1", (W, H), 0)
        ImageDraw.Draw(one).polygon(
            [((x - x0) * s + 10, H - ((y - y0) * s + 10)) for x, y in p], fill=1)
        mask = ImageChops.logical_xor(mask, one)
    img = np.array(mask, dtype=np.uint8)
    skel = thin(img.copy())

    def farthest(start):
        prev = {start: None}
        queue, last = deque([start]), start
        while queue:
            cur = queue.popleft()
            last = cur
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    q = (cur[0] + dr, cur[1] + dc)
                    if q not in prev and 0 <= q[0] < H and 0 <= q[1] < W and skel[q]:
                        prev[q] = cur
                        queue.append(q)
        return last, prev

    a, _ = farthest(tuple(np.argwhere(skel)[0]))
    b, prev = farthest(a)
    path = [b]
    while prev[path[-1]] is not None:
        path.append(prev[path[-1]])
    steps = np.diff(np.array(path, float), axis=0)
    length = float(np.hypot(steps[:, 0], steps[:, 1]).sum()) / s
    return float(img.sum()) / (s * s) / length


def read_ends(polys: Sequence[np.ndarray]) -> Optional[List[Dict[str, float]]]:
    """The two ends' readings, or None where two caps are not found."""
    w = _stroke_width(polys)
    main = max(polys, key=lambda p: abs(_area(p)))
    step = STEP * w
    d = _dense(main, step)
    m = len(d)
    e = np.roll(d, -1, axis=0) - d
    theta = np.arctan2(e[:, 1], e[:, 0])
    turn = (np.roll(theta, -1) - theta + np.pi) % (2 * np.pi) - np.pi
    turn *= 1.0 if _area(main) > 0 else -1.0          # convex turns positive
    win = int(round(CAP_SPAN * w / step))
    csum = np.concatenate([[0.0], np.cumsum(np.concatenate([turn, turn]))])
    over = csum[win:win + m] - csum[:m]
    caps: List[int] = []
    for i in np.argsort(-over):
        if over[i] < math.radians(CAP_TURN_DEG):
            break
        if all(min((i - c) % m, (c - i) % m) > 2 * win for c in caps):
            caps.append(int(i))
        if len(caps) == 2:
            break
    if len(caps) != 2:
        return None
    small = max(1, int(round(0.08 * w / step)))
    apart = int(round(0.3 * w / step))
    near, far = int(round(0.1 * w / step)), int(round(0.45 * w / step))
    out = []
    for c in caps:
        idx = (c + np.arange(-win // 3, win + win // 3)) % m
        local = np.array([turn[(k + np.arange(-small, small + 1)) % m].sum()
                          for k in idx])
        k1 = int(np.argmax(local))
        masked = local.copy()
        masked[max(0, k1 - apart):k1 + apart + 1] = -1e9
        k2 = int(np.argmax(masked))
        ka, kb = sorted((k1, k2))
        ia, ib = idx[ka], idx[kb]
        A, B = d[ia], d[ib]
        face = (B - A) / np.linalg.norm(B - A)
        ra = d[(ia - near) % m] - d[(ia - far) % m]
        rb = d[(ib + near) % m] - d[(ib + far) % m]
        u = ra / np.linalg.norm(ra) + rb / np.linalg.norm(rb)
        u /= np.linalg.norm(u)
        across = np.array([-u[1], u[0]])
        angle = math.degrees(math.atan2(face[1], face[0]))
        out.append({
            "tilt": math.degrees(math.acos(min(1.0, abs(float(face @ across))))),
            "stroke": abs(math.degrees(math.atan2(u[1], abs(u[0])))),
            "from_upright": abs(((angle - 90.0 + 90.0) % 180.0) - 90.0),
            "from_level": abs(((angle + 90.0) % 180.0) - 90.0),
            "length": float(np.linalg.norm(B - A)) / w,
        })
    return out


def _face_polys(path: str, family: Optional[str]) -> Optional[List[np.ndarray]]:
    from fontTools.pens.basePen import BasePen
    from fontTools.ttLib import TTCollection, TTFont

    if path.lower().endswith(".ttc"):
        fonts = TTCollection(path).fonts
        font = fonts[0]
        for candidate in fonts:
            names = {r.toUnicode() for r in candidate["name"].names
                     if r.nameID in (1, 4, 16)}
            if family is None or family in names:
                font = candidate
                break
    else:
        font = TTFont(path)
    cmap = font.getBestCmap()
    if 0x7E not in cmap:
        return None

    class Flat(BasePen):
        def __init__(self, glyphs):
            super().__init__(glyphs)
            self.polys: List[np.ndarray] = []
            self.cur: List = []

        def _moveTo(self, p):
            self.cur = [p]

        def _lineTo(self, p):
            self.cur.append(p)

        def _curveToOne(self, a, b, c):
            p0 = self.cur[-1]
            for i in range(1, 17):
                t, v = i / 16, 1 - i / 16
                self.cur.append(tuple(v ** 3 * p0[k] + 3 * v * v * t * a[k]
                                      + 3 * v * t * t * b[k] + t ** 3 * c[k]
                                      for k in (0, 1)))

        def _qCurveToOne(self, a, b):
            p0 = self.cur[-1]
            for i in range(1, 17):
                t, v = i / 16, 1 - i / 16
                self.cur.append(tuple(v * v * p0[k] + 2 * v * t * a[k] + t * t * b[k]
                                      for k in (0, 1)))

        def _closePath(self):
            if len(self.cur) > 2:
                self.polys.append(np.array(self.cur, float))
            self.cur = []

        _endPath = _closePath

    glyphs = font.getGlyphSet()
    pen = Flat(glyphs)
    glyphs[cmap[0x7E]].draw(pen)
    return pen.polys


def summary(readings: Sequence[Dict[str, float]], label: str) -> None:
    if not readings:
        print(f"{label}: no readings")
        return
    t = np.array([r["tilt"] for r in readings])
    st = np.array([r["stroke"] for r in readings])
    up = np.array([r["from_upright"] for r in readings])
    lv = np.array([r["from_level"] for r in readings])
    ln = np.array([r["length"] for r in readings])
    square = t <= SQUARE_DEG
    upright = (up <= CARDINAL_DEG) & ~square
    level = (lv <= CARDINAL_DEG) & ~square
    print(f"{label}: {len(t)} ends")
    print(f"  tilt from square: median {np.median(t):.1f}, quartiles "
          f"{np.percentile(t, 25):.1f}-{np.percentile(t, 75):.1f}; "
          f"within {SQUARE_DEG:g}: {square.mean():.0%}, within 20: {np.mean(t <= 20):.0%}")
    print(f"  otherwise upright: {upright.mean():.0%}, otherwise level: "
          f"{level.mean():.0%}, neither: {np.mean(~square & ~upright & ~level):.0%}")
    print(f"  stroke at the end from level: median {np.median(st):.1f}, "
          f"quartiles {np.percentile(st, 25):.1f}-{np.percentile(st, 75):.1f}")
    print(f"  face over stroke width: median {np.median(ln):.2f}, 90th "
          f"percentile {np.percentile(ln, 90):.2f}, above 1.4: {np.mean(ln > 1.4):.0%}")
    for lo, hi in ((0, 30), (30, 60), (60, 91)):
        band = (st >= lo) & (st < hi)
        if band.any():
            print(f"  stroke {lo}-{min(hi, 90)} deg: {band.sum()} ends, square "
                  f"{np.mean(square[band]):.0%}, upright {np.mean(upright[band]):.0%}, "
                  f"level {np.mean(level[band]):.0%}, median tilt {np.median(t[band]):.1f}")


def population() -> int:
    readings: List[Dict[str, float]] = []
    by_class: Dict[str, List[Dict[str, float]]] = {}
    faces = probe.bound_population()
    unread = 0
    for _label, klass, path, family in faces:
        polys = _face_polys(path, family)
        ends = read_ends(polys) if polys else None
        if ends is None:
            unread += 1
            continue
        readings.extend(ends)
        by_class.setdefault(klass, []).extend(ends)
    print(f"faces read: {len(faces) - unread} of {len(faces)}")
    summary(readings, "population")
    for klass in sorted(by_class):
        summary(by_class[klass], klass)
    return 0


def ours() -> int:
    from phene_type import api
    from phene_type.evaluate.raster import flatten_contours
    from phene_type.schema.loader import genome_root

    corpus = api.load_corpus()
    for name in sorted(api.shipped_genomes()) + ["serif-transitional"]:
        path = genome_root() / f"{name}.yaml"
        if not path.exists():
            path = genome_root().parent / "draft" / f"{name}.yaml"
        genome = api.load_genome(path)
        result = api.build(corpus, genome, renderer=genome.renderer, seed=7,
                           epoch=0, glyphs=["asciitilde"])
        polys = [np.asarray(p, float) for p in
                 flatten_contours(result.outlines["asciitilde"], flatness=0.5)]
        ends = read_ends(polys)
        cuts = sorted(f"{t.shear_reference}{'' if not t.shear_angle_deg else f' +{t.shear_angle_deg:g}'}"
                      for t in result.resolved["asciitilde"].terminals)
        if ends is None:
            print(f"{name} ({genome.renderer}): not read")
            continue
        print(f"{name} ({genome.renderer}), cut {', '.join(cuts)}: " + "; ".join(
            f"tilt {r['tilt']:.1f}, from upright {r['from_upright']:.1f}, "
            f"face {r['length']:.2f} widths" for r in ends))
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ours", action="store_true",
                    help="read our own builds' tildes (the control)")
    args = ap.parse_args(argv)
    return ours() if args.ours else population()


if __name__ == "__main__":
    sys.exit(main())
